import json
import os
import re
import time

EXTRA_MUST_HAVE = [
    ("6693.HK", "赤峰黃金"),
    ("1548.HK", "金斯瑞生物"),
    ("6821.HK", "凱萊英"),
    ("3759.HK", "康龍化成"),
    ("6127.HK", "昭衍新藥"),
    ("3347.HK", "泰格醫藥"),
    ("6160.HK", "百濟神州"),
    ("6990.HK", "科倫博泰生物"),
    ("1801.HK", "信達生物"),
    ("1093.HK", "石藥集團"),
    ("9995.HK", "榮昌生物"),
    ("9926.HK", "康方生物"),
    ("1276.HK", "恆瑞醫藥"),
    ("1530.HK", "三生製藥"),
    ("2268.HK", "藥明合聯"),
    ("6855.HK", "亞盛醫藥"),
    ("2228.HK", "晶泰控股"),
]

KNOWN_NAMES = {
    "0001.HK": "長和", "0002.HK": "中電控股", "0003.HK": "香港中華煤氣",
    "0005.HK": "匯豐控股", "0006.HK": "電能實業", "0011.HK": "恒生銀行",
    "0012.HK": "恒基地產", "0016.HK": "新鴻基地產", "0019.HK": "太古股份公司A",
    "0020.HK": "商湯-W", "0027.HK": "銀河娛樂", "0066.HK": "港鐵公司",
    "0075.HK": "渝太地產", "0083.HK": "信和置業", "0135.HK": "崑崙能源",
    "0142.HK": "第一太平", "0151.HK": "中國旺旺", "0175.HK": "吉利汽車",
    "0241.HK": "阿里健康", "0267.HK": "中信股份", "0291.HK": "華潤啤酒",
    "0293.HK": "國泰航空", "0316.HK": "東方海外國際", "0322.HK": "康師傅控股",
    "0386.HK": "中國石油化工股份", "0388.HK": "香港交易所", "0522.HK": "ASMPT",
    "0669.HK": "創科實業", "0688.HK": "中國海外發展", "0697.HK": "首程控股",
    "0700.HK": "騰訊控股", "0728.HK": "中國電信", "0762.HK": "中國聯通",
    "0788.HK": "中國鐵塔", "0823.HK": "領展房產基金", "0836.HK": "華潤電力",
    "0857.HK": "中國石油股份", "0883.HK": "中國海洋石油", "0902.HK": "華能國際電力股份",
    "0939.HK": "建設銀行", "0941.HK": "中國移動", "0992.HK": "聯想集團",
    "1024.HK": "快手-W", "1044.HK": "恒安國際", "1088.HK": "中國神華",
    "1093.HK": "石藥集團", "1109.HK": "華潤置地", "1113.HK": "長實集團",
    "1177.HK": "中國生物製藥", "1211.HK": "比亞迪股份", "1299.HK": "友邦保險",
    "1336.HK": "新華保險", "1398.HK": "工商銀行", "1658.HK": "郵儲銀行",
    "1787.HK": "山東黃金", "1810.HK": "小米集團-W", "1818.HK": "招金礦業",
    "1919.HK": "中遠海控", "1928.HK": "金沙中國有限公司", "1929.HK": "周大福",
    "1992.HK": "復星國際", "2015.HK": "理想汽車-W", "2020.HK": "安踏體育",
    "2202.HK": "萬科企業", "2269.HK": "藥明生物", "2318.HK": "中國平安",
    "2319.HK": "蒙牛乳業", "2333.HK": "長城汽車", "2359.HK": "藥明康德",
    "2380.HK": "中國電力", "2382.HK": "舜宇光學科技", "2388.HK": "中銀香港",
    "2601.HK": "中國太保", "2628.HK": "中國人壽", "2888.HK": "渣打集團",
    "2899.HK": "紫金礦業", "3396.HK": "聯想控股", "3690.HK": "美團-W",
    "3692.HK": "翰森製藥", "3800.HK": "協鑫科技", "3908.HK": "中金公司",
    "3968.HK": "招商銀行", "3988.HK": "中國銀行", "6030.HK": "中信証券",
    "6690.HK": "海爾智家", "6693.HK": "赤峰黃金", "6862.HK": "海底撈",
    "9618.HK": "京東集團-SW", "9626.HK": "嗶哩嗶哩-W", "9633.HK": "農夫山泉",
    "9660.HK": "地平線機器人-W", "9866.HK": "蔚來-SW", "9868.HK": "小鵬汽車-W",
    "9880.HK": "優必選", "9888.HK": "百度集團-SW", "9922.HK": "九毛九",
    "9987.HK": "百勝中國", "9988.HK": "阿里巴巴-W", "9999.HK": "網易-S",
    "1548.HK": "金斯瑞生物", "6821.HK": "凱萊英", "3759.HK": "康龍化成",
    "6127.HK": "昭衍新藥", "3347.HK": "泰格醫藥", "6160.HK": "百濟神州",
    "6990.HK": "科倫博泰生物", "1801.HK": "信達生物", "9995.HK": "榮昌生物",
    "9926.HK": "康方生物", "1276.HK": "恆瑞醫藥", "1530.HK": "三生製藥",
    "2268.HK": "藥明合聯", "6855.HK": "亞盛醫藥", "2228.HK": "晶泰控股",
}


def normalize_hk_symbol(raw_code: str) -> str:
    digits = re.sub(r"\D", "", str(raw_code or "").strip())
    if not digits:
        return ""
    num = int(digits)
    if num <= 0 or num > 99999:
        return ""
    return f"{num:04d}.HK" if num < 10000 else f"{num:05d}.HK"


def resolve_stock_name(sym: str, raw_name: str) -> str:
    clean_name = str(raw_name or "").strip()
    if not clean_name or clean_name.startswith(("港股通 ", "港股 ")) or clean_name == sym:
        return KNOWN_NAMES.get(sym, clean_name or sym)
    return clean_name


def try_fetch_akshare_ggt():
    try:
        import akshare as ak
        import pandas as pd
        time.sleep(1.5)
        df = ak.stock_hk_ggt_components_em()
        if df is not None and not df.empty:
            turnover_col = next((c for c in df.columns if "成交額" in c or "成交额" in c), None)
            if turnover_col:
                df[turnover_col] = pd.to_numeric(df[turnover_col], errors="coerce").fillna(0)
                df = df.sort_values(by=turnover_col, ascending=False)
            code_col = next((c for c in df.columns if "代碼" in c or "代码" in c), df.columns[1])
            name_col = next((c for c in df.columns if "名稱" in c or "名称" in c), df.columns[2])
            return [(row[code_col], row[name_col]) for _, row in df.iterrows()]
    except Exception as exc:
        print(f"[INFO] akshare 名單抓取略過（改用內建/現有名單）: {exc}")
    return []


def ensure_500_watchlist(out_path: str = "hk_connect_watchlist.json", target_count: int = 500):
    items = []
    seen = set()

    def add_item(sym: str, name: str):
        s = normalize_hk_symbol(sym)
        if not s or s in seen or len(items) >= target_count:
            return
        seen.add(s)
        items.append({"symbol": s, "name": resolve_stock_name(s, name)})

    # 1. 優先加入指定必選股與已知中文名稱龍頭股
    for sym, name in EXTRA_MUST_HAVE:
        add_item(sym, name)
    for sym, name in KNOWN_NAMES.items():
        add_item(sym, name)

    # 2. 讀取現有名單並自動清洗舊佔位名稱（不直接跳過寫入）
    if os.path.exists(out_path):
        try:
            with open(out_path, "r", encoding="utf-8") as f:
                existing = json.load(f)
            if isinstance(existing, list):
                for row in existing:
                    if isinstance(row, dict):
                        add_item(row.get("symbol", ""), row.get("name", ""))
        except Exception:
            pass

    # 3. 若仍不足 500 隻，嘗試透過 akshare 補齊真實港股通成分股名稱
    if len(items) < target_count:
        for raw_code, raw_name in try_fetch_akshare_ggt():
            add_item(raw_code, raw_name)
            if len(items) >= target_count:
                break

    # 4. 最後以主板號段補齊至剛好 500 隻（防限流保底）
    ranges = [range(1, 1000), range(1000, 4000), range(6000, 7000), range(9600, 10000)]
    for r in ranges:
        for num in r:
            if len(items) >= target_count:
                break
            sym = f"{num:04d}.HK"
            add_item(sym, sym)

    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(items[:target_count], f, ensure_ascii=False, indent=2)

    print(f"已更新並輸出 {len(items[:target_count])} 隻港股通名單至 {out_path}")


if __name__ == "__main__":
    ensure_500_watchlist()
