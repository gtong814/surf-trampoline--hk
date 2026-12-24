import json
import numpy as np
import pandas as pd
import yfinance as yf

EXTRA_BIO_STOCKS = [
    "1548.HK", "6821.HK", "3759.HK", "6127.HK", "3347.HK",
    "6160.HK", "6990.HK", "1801.HK", "1093.HK", "9995.HK",
    "9926.HK", "1276.HK", "1530.HK", "2268.HK", "6855.HK",
    "2228.HK",
]


def norm_hk_symbol(sym: str) -> str:
    digits = "".join(ch for ch in str(sym) if ch.isdigit()).lstrip("0")
    return f"{(digits or '0').zfill(4)}.HK"


def load_tickers(tickers_file: str, watchlist_file: str = "hk_connect_watchlist.json") -> list[str]:
    merged: list[str] = []
    seen: set[str] = set()

    def add_sym(raw: str):
        s = norm_hk_symbol(raw)
        if s not in seen:
            seen.add(s)
            merged.append(s)

    try:
        with open(tickers_file, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    add_sym(line)
    except FileNotFoundError:
        pass

    try:
        with open(watchlist_file, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, list):
                for row in data:
                    if isinstance(row, dict) and row.get("symbol"):
                        add_sym(row["symbol"])
    except FileNotFoundError:
        pass

    for sym in EXTRA_BIO_STOCKS:
        add_sym(sym)

    return merged


def ema(series: pd.Series, span: int) -> pd.Series:
    return series.ewm(span=span, adjust=False).mean()


def sma(series: pd.Series, window: int) -> pd.Series:
    return series.rolling(window=window, min_periods=window).mean()


def evaluate_signals(df: pd.DataFrame, vol_mult: float = 1.4):
    if df is None or df.empty or len(df) < 260:
        return None

    if isinstance(df.columns, pd.MultiIndex):
        df = df.copy()
        df.columns = df.columns.get_level_values(0)

    required = {"Close", "High", "Low", "Open", "Volume"}
    if not required.issubset(df.columns):
        return None

    close = df["Close"]
    high = df["High"]
    low = df["Low"]
    open_p = df["Open"]
    vol = df["Volume"]
    hlc3 = (high + low + close) / 3.0

    u10 = ema(close, 10)
    u20 = ema(close, 20)
    m150 = sma(close, 150)
    m200 = sma(close, 200)
    m250 = sma(close, 250)

    turnover_val = vol * hlc3
    turnover_ma = sma(turnover_val, 20)
    rel_turnover = turnover_val / turnover_ma.clip(lower=1.0)
    is_turnover_surge = (rel_turnover >= vol_mult).fillna(False)

    is_ema_bull = (u10 > u20).fillna(False)
    is_macro_bull = ((m150 > m200) & (m200 > m250)).fillna(False)

    highest_macro = pd.concat([m150, m200, m250], axis=1).max(axis=1)
    is_above_macro = (close > highest_macro).fillna(False)
    lowest_macro = pd.concat([m150, m200, m250], axis=1).min(axis=1)
    is_below_macro = (close < lowest_macro).fillna(False)
    is_in_macro_zone = (~is_above_macro) & (~is_below_macro)

    touch_tol = 0.006
    macro_hit_tol = 0.008
    hit_memory = 8

    is_reclaiming = ((close >= u10) & (close >= u20) & (~is_ema_bull)).fillna(False)
    is_surf_touch = (
        (close >= u20)
        & ((low <= u10 * (1.0 + touch_tol)) | (low <= u20 * (1.0 + touch_tol)))
        & (close >= open_p)
    ).fillna(False)
    is_bull_surf = (is_ema_bull | is_reclaiming) & is_surf_touch

    def check_macro_hit(ma_s: pd.Series) -> pd.Series:
        return ((low <= ma_s * (1.0 + macro_hit_tol)) & (close >= ma_s * 0.985)).fillna(False)

    macro_touch_raw = (
        check_macro_hit(m150) | check_macro_hit(m200) | check_macro_hit(m250)
    ).fillna(False)

    bars_since_hit = pd.Series(np.nan, index=df.index)
    bars_since_vol = pd.Series(np.nan, index=df.index)
    last_hit = None
    last_vol_hit = None

    for i in range(len(df)):
        if bool(macro_touch_raw.iloc[i]):
            last_hit = i
        if last_hit is not None and (i - last_hit) <= hit_memory and bool(is_turnover_surge.iloc[i]):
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
    signals = []
    if bool(sig_holy_grail.iloc[last_idx]):
        signals.append("強烈買入 (放量彈床轉勢)")
    if bool(sig_trampoline.iloc[last_idx]):
        signals.append("彈床企穩 (博轉勢買入)")
    if bool(sig_pure_surf.iloc[last_idx]):
        signals.append("順勢衝浪買入")

    return {
        "close": round(float(close.iloc[last_idx]), 3),
        "rel_turnover": round(float(rel_turnover.iloc[last_idx]), 2),
        "signals": signals,
    }


def main(tickers_file="hk_connect_tickers.txt", output_json="hk_connect_signals.json"):
    tickers = load_tickers(tickers_file)

    results = {
        "強烈買入 (放量彈床轉勢)": [],
        "彈床企穩 (博轉勢買入)": [],
        "順勢衝浪買入": [],
    }

    for sym in tickers:
        try:
            df = yf.Ticker(sym).history(period="2y", interval="1d", auto_adjust=False)
            info = evaluate_signals(df, vol_mult=1.4)
            if not info or not info["signals"]:
                continue
            for sig in info["signals"]:
                results[sig].append({
                    "ticker": sym,
                    "close": info["close"],
                    "rel_turnover": info["rel_turnover"],
                })
        except Exception as e:
            print(f"跳過 {sym}: {e}")

    with open(output_json, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    for k, items in results.items():
        print(f"=== {k} ({len(items)} 隻) ===")
        for item in items:
            print(f"  {item['ticker']} | 現價: {item['close']} | 量比: {item['rel_turnover']}x")


if __name__ == "__main__":
    main()
