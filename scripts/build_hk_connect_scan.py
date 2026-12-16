import json
import os
import random
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone, timedelta
import numpy as np
import pandas as pd
import yfinance as yf

MIN_AVG_TURNOVER_20D = 5_000_000.0  # 20日均成交額下限 (已調低至 HK$500萬)


def ema(series: pd.Series, span: int) -> pd.Series:
    return series.ewm(span=span, adjust=False).mean()


def sma(series: pd.Series, window: int) -> pd.Series:
    return series.rolling(window=window, min_periods=window).mean()


def fetch_stock_df(sym: str, cache_dir: str, today_hkt: str, period: str = "2y") -> pd.DataFrame:
    os.makedirs(cache_dir, exist_ok=True)
    cache_file = os.path.join(cache_dir, f"{sym}.json")

    if os.path.exists(cache_file):
        try:
            cached = pd.read_json(cache_file)
            if not cached.empty and "date_str" in cached.columns:
                if str(cached["date_str"].max()) >= today_hkt:
                    return cached.dropna(subset=["Open", "High", "Low", "Close", "Volume"]).reset_index(drop=True)
        except Exception:
            pass

    for attempt in range(3):
        try:
            time.sleep(random.uniform(0.35, 0.9))
            df = yf.Ticker(sym).history(period=period, interval="1d", auto_adjust=False)
            if df is not None and not df.empty:
                df = df.copy()
                df["date_str"] = df.index.strftime("%Y-%m-%d")
                df = df.dropna(subset=["Open", "High", "Low", "Close", "Volume"])
                df = df[df["Close"] > 0].reset_index(drop=True)
                if not df.empty:
                    df.to_json(cache_file, orient="records")
                    return df
        except Exception as exc:
            msg = str(exc)
            is_429 = "429" in msg or "Too Many Requests" in msg
            wait = (5 * (2 ** attempt)) + random.uniform(0.5, 1.5) if is_429 else (1.5 * (attempt + 1))
            time.sleep(wait)

    return pd.DataFrame()


def evaluate_stock(symbol: str, name: str, df: pd.DataFrame, vol_mult: float = 1.4):
    if df.empty or len(df) < 255:
        return None

    close = df["Close"].astype(float)
    high = df["High"].astype(float)
    low = df["Low"].astype(float)
    open_p = df["Open"].astype(float)
    vol = df["Volume"].astype(float)
    dates = df["date_str"].tolist()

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

    last_idx = len(df) - 1

    latest_turnover = float(turnover_val.iloc[last_idx])
    avg_turnover_20 = float(turnover_ma.iloc[last_idx]) if pd.notna(turnover_ma.iloc[last_idx]) else 0.0
    if latest_turnover <= 0 or avg_turnover_20 < MIN_AVG_TURNOVER_20D:
        return None

    if bool(sig_holy_grail.iloc[last_idx]):
        signal_type, signal_label, signal_color = "HOLY_GRAIL", "🔥 強烈買入 (放量彈床轉勢)", "#059669"
    elif bool(sig_trampoline.iloc[last_idx]):
        signal_type, signal_label, signal_color = "TRAMPOLINE", "🟢 彈床企穩 (博轉勢買入)", "#16a34a"
    elif bool(sig_pure_surf.iloc[last_idx]):
        signal_type, signal_label, signal_color = "PURE_SURF", "🔵 順勢衝浪買入", "#0284c7"
    else:
        signal_type, signal_label, signal_color = "NONE", "觀察中", "#64748b"

    start_bar = max(0, len(df) - 260)
    bars_out = [
        {
            "time": dates[i],
            "open": round(float(open_p.iloc[i]), 3),
            "high": round(float(high.iloc[i]), 3),
            "low": round(float(low.iloc[i]), 3),
            "close": round(float(close.iloc[i]), 3),
            "turnover": round(float(turnover_val.iloc[i]), 0),
        }
        for i in range(start_bar, len(df))
    ]

    return {
        "symbol": symbol,
        "name": name,
        "signal_type": signal_type,
        "signal_label": signal_label,
        "signal_color": signal_color,
        "latest": {
            "close": round(float(close.iloc[last_idx]), 3),
            "turnover": round(latest_turnover, 0),
            "avg_turnover_20d": round(avg_turnover_20, 0),
            "is_turnover_surge": bool(is_turnover_surge.iloc[last_idx]),
        },
        "bars": bars_out,
    }


def main():
    watchlist_path = "hk_connect_watchlist.json"
    out_path = "data/hk_connect_scan.json"
    cache_dir = "cache/hk_daily"

    with open(watchlist_path, "r", encoding="utf-8") as f:
        watchlist = json.load(f)[:500]

    hkt_tz = timezone(timedelta(hours=8))
    now_hkt = datetime.now(hkt_tz)
    today_hkt = now_hkt.strftime("%Y-%m-%d")

    stocks_out = []
    with ThreadPoolExecutor(max_workers=4) as executor:
        futures = {}
        for idx, item in enumerate(watchlist):
            sym = item["symbol"].strip().upper()
            if not sym.endswith(".HK"):
                sym = f"{sym}.HK"
            name = item.get("name", sym)
            if idx > 0 and idx % 40 == 0:
                time.sleep(3.0)
            fut = executor.submit(fetch_stock_df, sym, cache_dir, today_hkt, "2y")
            futures[fut] = (sym, name)

        for fut in as_completed(futures):
            sym, name = futures[fut]
            try:
                df = fut.result()
                parsed = evaluate_stock(sym, name, df)
                if parsed:
                    stocks_out.append(parsed)
            except Exception as exc:
                print(f"[WARN] {sym}: {exc}")

    order_map = {x["symbol"].strip().upper(): i for i, x in enumerate(watchlist)}
    stocks_out.sort(key=lambda x: order_map.get(x["symbol"], 999999))

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    payload = {
        "updated_at": now_hkt.strftime("%Y-%m-%d %H:%M HKT"),
        "stocks": stocks_out,
    }
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False)

    print(f"已完成 {len(stocks_out)}/{len(watchlist)} 隻標的掃描並輸出至 {out_path}")


if __name__ == "__main__":
    main()
