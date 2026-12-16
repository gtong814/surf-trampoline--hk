import json
import os
from datetime import datetime, timezone, timedelta
import numpy as np
import pandas as pd
import yfinance as yf


def ema(series: pd.Series, span: int) -> pd.Series:
    return series.ewm(span=span, adjust=False).mean()


def sma(series: pd.Series, window: int) -> pd.Series:
    return series.rolling(window=window, min_periods=window).mean()


def fetch_close_series(ticker: str, period: str = "2y") -> dict:
    df = yf.Ticker(ticker).history(period=period, interval="1d", auto_adjust=False)
    if df is None or df.empty:
        return {}
    result = {}
    for idx, row in df.iterrows():
        d_str = idx.strftime("%Y-%m-%d")
        val = row.get("Close")
        if pd.notna(val) and float(val) > 0:
            result[d_str] = round(float(val), 3)
    return result


def fetch_stock_df(ticker: str, period: str = "2y") -> pd.DataFrame:
    df = yf.Ticker(ticker).history(period=period, interval="1d", auto_adjust=False)
    if df is None or df.empty:
        return pd.DataFrame()
    df = df.copy()
    df["date_str"] = df.index.strftime("%Y-%m-%d")
    df = df.dropna(subset=["Open", "High", "Low", "Close", "Volume"])
    df = df[df["Close"] > 0]
    return df.reset_index(drop=True)


def evaluate_stock(
    symbol: str,
    name: str,
    df: pd.DataFrame,
    hsi_map: dict,
    tech_map: dict,
    vol_mult: float = 1.4,
    ma_len: int = 21,
    mans_len: int = 200,
    nh_lookback: int = 60,
    scale_hsi: float = 10000.0,
    scale_tech: float = 2500.0,
):
    if df.empty or len(df) < 255:
        return None

    close = df["Close"].astype(float)
    high = df["High"].astype(float)
    low = df["Low"].astype(float)
    open_p = df["Open"].astype(float)
    vol = df["Volume"].astype(float)
    dates = df["date_str"].tolist()

    # 對齊 HSI 與 HSTECH 收盤價
    hsi_vals = [hsi_map.get(d) for d in dates]
    tech_vals = [tech_map.get(d) for d in dates]
    hsi_s = pd.Series(hsi_vals, dtype="float64")
    tech_s = pd.Series(tech_vals, dtype="float64")

    # 衝浪彈床均線與成交額
    u10 = ema(close, 10)
    u20 = ema(close, 20)
    m150 = sma(close, 150)
    m200 = sma(close, 200)
    m250 = sma(close, 250)

    hlc3 = (high + low + close) / 3.0
    turnover_val = vol * hlc3
    turnover_ma = sma(turnover_val, 20)
    rel_turnover = turnover_val / turnover_ma.clip(lower=1.0)
    is_turnover_surge = (rel_turnover >= vol_mult).fillna(False)

    is_ema_bull = (u10 > u20).fillna(False)
    is_macro_bull = ((m150 > m200) & (m200 > m250)).fillna(False)

    highest_macro = pd.concat([m150, m200, m250], axis=1).max(axis=1)
    lowest_macro = pd.concat([m150, m200, m250], axis=1).min(axis=1)
    is_above_macro = (close > highest_macro).fillna(False)
    is_below_macro = (close < lowest_macro).fillna(False)
    is_in_macro_zone = (~is_above_macro) & (~is_below_macro)

    touch_tol = 0.006
    macro_hit_tol = 0.008
    hit_memory = 8

    is_reclaiming = (close >= u10) & (close >= u20) & (~is_ema_bull)
    is_surf_touch = (
        (close >= u20)
        & ((low <= u10 * (1.0 + touch_tol)) | (low <= u20 * (1.0 + touch_tol)))
        & (close >= open_p)
    ).fillna(False)
    is_bull_surf = (is_ema_bull | is_reclaiming) & is_surf_touch

    def check_macro_hit(ma_s: pd.Series) -> pd.Series:
        return ((low <= ma_s * (1.0 + macro_hit_tol)) & (close >= ma_s * 0.985)).fillna(False)

    macro_touch_raw = check_macro_hit(m150) | check_macro_hit(m200) | check_macro_hit(m250)

    bars_since_hit = pd.Series(np.nan, index=df.index, dtype="float64")
    bars_since_vol = pd.Series(np.nan, index=df.index, dtype="float64")
    last_hit = None
    last_vol_hit = None

    for i in range(len(df)):
        if bool(macro_touch_raw.iloc[i]):
            last_hit = i
            if bool(is_turnover_surge.iloc[i]):
                last_vol_hit = i
        if last_hit is not None:
            bars_since_hit.iloc[i] = i - last_hit
        if last_vol_hit is not None:
            bars_since_vol.iloc[i] = i - last_vol_hit

    recent_macro_bounce = (
        bars_since_hit.notna()
        & (bars_since_hit <= hit_memory)
        & (is_above_macro | is_in_macro_zone)
    )
    recent_macro_vol_bounce = (
        bars_since_vol.notna()
        & (bars_since_vol <= hit_memory)
        & (is_above_macro | is_in_macro_zone)
    )

    prev_bull_surf = is_bull_surf.shift(1, fill_value=False)

    sig_holy_grail = recent_macro_vol_bounce & is_bull_surf & (~prev_bull_surf)
    sig_trampoline = (
        recent_macro_bounce & (~recent_macro_vol_bounce) & is_bull_surf & (~prev_bull_surf)
    )
    sig_pure_surf = (
        is_ema_bull & is_macro_bull & is_above_macro & is_surf_touch & (~recent_macro_bounce)
    )

    # 雙重 RS (HSI & HSTECH)
    raw_rs_hsi = np.where(hsi_s > 0, (close / hsi_s) * scale_hsi, np.nan)
    raw_rs_tech = np.where(tech_s > 0, (close / tech_s) * scale_tech, np.nan)
    raw_rs_hsi_s = pd.Series(raw_rs_hsi, dtype="float64")
    raw_rs_tech_s = pd.Series(raw_rs_tech, dtype="float64")

    base_hsi = sma(raw_rs_hsi_s, mans_len)
    base_tech = sma(raw_rs_tech_s, mans_len)

    mans_hsi = np.where(
        base_hsi.notna() & (base_hsi > 0),
        ((raw_rs_hsi_s / base_hsi) - 1.0) * 100.0,
        np.nan,
    )
    mans_tech = np.where(
        base_tech.notna() & (base_tech > 0),
        ((raw_rs_tech_s / base_tech) - 1.0) * 100.0,
        np.nan,
    )
    mans_hsi_s = pd.Series(mans_hsi, dtype="float64")
    mans_tech_s = pd.Series(mans_tech, dtype="float64")

    mans_hsi_ma = ema(mans_hsi_s.ffill().fillna(0.0), ma_len)
    mans_tech_ma = ema(mans_tech_s.ffill().fillna(0.0), ma_len)

    prev_rs_hsi_max = raw_rs_hsi_s.shift(1).rolling(nh_lookback, min_periods=nh_lookback).max()
    prev_rs_tech_max = raw_rs_tech_s.shift(1).rolling(nh_lookback, min_periods=nh_lookback).max()
    prev_px_high_max = high.shift(1).rolling(nh_lookback, min_periods=nh_lookback).max()

    last_idx = len(df) - 1

    if bool(sig_holy_grail.iloc[last_idx]):
        signal_type = "HOLY_GRAIL"
        signal_label = "🔥 強烈買入 (放量彈床轉勢)"
        signal_color = "#059669"
    elif bool(sig_trampoline.iloc[last_idx]):
        signal_type = "TRAMPOLINE"
        signal_label = "🟢 彈床企穩 (博轉勢買入)"
        signal_color = "#16a34a"
    elif bool(sig_pure_surf.iloc[last_idx]):
        signal_type = "PURE_SURF"
        signal_label = "🔵 順勢衝浪買入"
        signal_color = "#0284c7"
    else:
        signal_type = "NONE"
        signal_label = "觀察中"
        signal_color = "#64748b"

    cur_mans_hsi = float(mans_hsi_s.iloc[last_idx]) if pd.notna(mans_hsi_s.iloc[last_idx]) else 0.0
    cur_mans_tech = float(mans_tech_s.iloc[last_idx]) if pd.notna(mans_tech_s.iloc[last_idx]) else 0.0
    cur_mans_hsi_ma = float(mans_hsi_ma.iloc[last_idx]) if pd.notna(mans_hsi_ma.iloc[last_idx]) else 0.0
    cur_mans_tech_ma = float(mans_tech_ma.iloc[last_idx]) if pd.notna(mans_tech_ma.iloc[last_idx]) else 0.0

    hsi_above_ma = bool(cur_mans_hsi >= cur_mans_hsi_ma)
    tech_above_ma = bool(cur_mans_tech >= cur_mans_tech_ma)
    is_dual_bull = bool(hsi_above_ma and tech_above_ma)

    nh_hsi = bool(
        pd.notna(prev_rs_hsi_max.iloc[last_idx])
        and pd.notna(raw_rs_hsi_s.iloc[last_idx])
        and raw_rs_hsi_s.iloc[last_idx] > prev_rs_hsi_max.iloc[last_idx]
    )
    nh_tech = bool(
        pd.notna(prev_rs_tech_max.iloc[last_idx])
        and pd.notna(raw_rs_tech_s.iloc[last_idx])
        and raw_rs_tech_s.iloc[last_idx] > prev_rs_tech_max.iloc[last_idx]
    )
    is_leading_dual = bool(
        nh_hsi
        and nh_tech
        and pd.notna(prev_px_high_max.iloc[last_idx])
        and high.iloc[last_idx] <= prev_px_high_max.iloc[last_idx]
    )

    # 輸出最近 320 根 K 線供前端繪製主副圖
    start_bar = max(0, len(df) - 320)
    bars_out = []
    for i in range(start_bar, len(df)):
        bars_out.append({
            "time": dates[i],
            "open": round(float(open_p.iloc[i]), 3),
            "high": round(float(high.iloc[i]), 3),
            "low": round(float(low.iloc[i]), 3),
            "close": round(float(close.iloc[i]), 3),
            "turnover": round(float(turnover_val.iloc[i]), 0),
            "hsi_close": float(hsi_s.iloc[i]) if pd.notna(hsi_s.iloc[i]) else 20000.0,
            "tech_close": float(tech_s.iloc[i]) if pd.notna(tech_s.iloc[i]) else 4500.0,
        })

    return {
        "symbol": symbol,
        "name": name,
        "signal_type": signal_type,
        "signal_label": signal_label,
        "signal_color": signal_color,
        "latest": {
            "close": round(float(close.iloc[last_idx]), 3),
            "turnover": round(float(turnover_val.iloc[last_idx]), 0),
            "is_turnover_surge": bool(is_turnover_surge.iloc[last_idx]),
            "is_dual_bull": is_dual_bull,
            "is_leading_dual": is_leading_dual,
            "hsi_above_ma": hsi_above_ma,
            "tech_above_ma": tech_above_ma,
            "rs_hsi_val": round(cur_mans_hsi, 2),
            "rs_tech_val": round(cur_mans_tech, 2),
        },
        "bars": bars_out,
    }


def main():
    watchlist_path = "hk_connect_watchlist.json"
    out_path = "data/hk_connect_scan.json"

    with open(watchlist_path, "r", encoding="utf-8") as f:
        watchlist = json.load(f)

    hsi_map = fetch_close_series("^HSI", period="2y")
    tech_map = fetch_close_series("^HSTECH", period="2y")
    if not tech_map:
        tech_map = fetch_close_series("3032.HK", period="2y")

    stocks_out = []
    for item in watchlist:
        sym = item["symbol"].strip().upper()
        if not sym.endswith(".HK"):
            sym = f"{sym}.HK"
        name = item.get("name", sym)
        try:
            df = fetch_stock_df(sym, period="2y")
            parsed = evaluate_stock(sym, name, df, hsi_map, tech_map)
            if parsed:
                stocks_out.append(parsed)
        except Exception as exc:
            print(f"[WARN] {sym} 處理失敗: {exc}")

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    hkt_now = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M HKT")

    payload = {
        "updated_at": hkt_now,
        "stocks": stocks_out,
    }

    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    print(f"已輸出 {len(stocks_out)} 隻標的至 {out_path} ({hkt_now})")


if __name__ == "__main__":
    main()
