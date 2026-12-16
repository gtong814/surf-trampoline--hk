import json
import re
import akshare as ak
import pandas as pd

EXTRA_MUST_HAVE = [
    ("6693.HK", "赤峰黃金"),
]


def normalize_hk_symbol(raw_code: str) -> str:
    digits = re.sub(r"\D", "", str(raw_code or "").strip())
    if not digits:
        return ""
    num = int(digits)
    if num <= 0 or num > 99999:
        return ""
    return f"{num:04d}.HK" if num < 10000 else f"{num:05d}.HK"


def generate_real_hk_connect_watchlist(
    out_path: str = "hk_connect_watchlist.json",
    target_count: int = 500,
):
    df = ak.stock_hk_ggt_components_em()
    if df is None or df.empty:
        raise RuntimeError("無法從東方財富獲取港股通成分股名單")

    # 依成交額由高至低排序（若欄位存在），優先保留流動性高的前 500 隻
    turnover_col = next((c for c in df.columns if "成交額" in c or "成交额" in c), None)
    if turnover_col:
        df[turnover_col] = pd.to_numeric(df[turnover_col], errors="coerce").fillna(0)
        df = df.sort_values(by=turnover_col, ascending=False)

    code_col = next((c for c in df.columns if "代碼" in c or "代码" in c), df.columns[1])
    name_col = next((c for c in df.columns if "名稱" in c or "名称" in c), df.columns[2])

    items = []
    seen = set()

    def add_item(sym: str, name: str):
        s = normalize_hk_symbol(sym)
        clean_name = str(name or "").strip()
        if not s or not clean_name or s in seen or len(items) >= target_count:
            return
        seen.add(s)
        items.append({"symbol": s, "name": clean_name})

    # 1. 先加入指定必選股（如 6693.HK 赤峰黃金）
    for sym, name in EXTRA_MUST_HAVE:
        add_item(sym, name)

    # 2. 填入真實港股通成分股與中文名稱
    for _, row in df.iterrows():
        if len(items) >= target_count:
            break
        add_item(row[code_col], row[name_col])

    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False, indent=2)

    print(f"已成功生成 {len(items)} 隻附帶真實中文名稱的港股通標的至 {out_path}")


if __name__ == "__main__":
    generate_real_hk_connect_watchlist()
