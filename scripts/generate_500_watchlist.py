import json
import os
import re
import time

EXTRA_MUST_HAVE = [
    ("6693.HK", "赤峰黃金"),
]

CORE_HK_CONNECT = [
    ("0700.HK", "騰訊控股"), ("9988.HK", "阿里巴巴-W"), ("3690.HK", "美團-W"),
    ("1810.HK", "小米集團-W"), ("0005.HK", "匯豐控股"), ("0941.HK", "中國移動"),
    ("1211.HK", "比亞迪股份"), ("2020.HK", "安踏體育"), ("9618.HK", "京東集團-SW"),
    ("2318.HK", "中國平安"), ("9999.HK", "網易-S"), ("0883.HK", "中國海洋石油"),
    ("0388.HK", "香港交易所"), ("2899.HK", "紫金礦業"), ("1818.HK", "招金礦業"),
    ("1787.HK", "山東黃金"), ("6693.HK", "赤峰黃金"), ("9880.HK", "優必選"),
    ("9660.HK", "地平線機器人-W"), ("0020.HK", "商湯-W"), ("0697.HK", "首程控股"),
    ("0522.HK", "ASMPT"), ("3800.HK", "協鑫科技"), ("3396.HK", "聯想控股"),
    ("1658.HK", "郵儲銀行"), ("9888.HK", "百度集團-SW"), ("9987.HK", "百勝中國"),
    ("1177.HK", "中國生物製藥"), ("1093.HK", "石藥集團"), ("3692.HK", "翰森製藥"),
    ("1299.HK", "友邦保險"), ("2333.HK", "長城汽車"), ("2269.HK", "藥明生物"),
    ("2359.HK", "藥明康德"), ("1024.HK", "快手-W"), ("9626.HK", "嗶哩嗶哩-W"),
    ("0762.HK", "中國聯通"), ("0728.HK", "中國電信"), ("2628.HK", "中國人壽"),
    ("0939.HK", "建設銀行"), ("1398.HK", "工商銀行"), ("3988.HK", "中國銀行"),
    ("0001.HK", "長和"), ("0016.HK", "新鴻基地產"), ("0002.HK", "中電控股"),
    ("0003.HK", "香港中華煤氣"), ("0006.HK", "電能實業"), ("0011.HK", "恒生銀行"),
    ("0066.HK", "港鐵公司"), ("0267.HK", "中信股份"), ("0688.HK", "中國海外發展"),
    ("1109.HK", "華潤置地"), ("1928.HK", "金沙中國有限公司"), ("0027.HK", "銀河娛樂"),
    ("2382.HK", "舜宇光學科技"), ("0241.HK", "阿里健康"), ("6690.HK", "海爾智家"),
    ("9633.HK", "農夫山泉"), ("1992.HK", "復星國際"), ("0175.HK", "吉利汽車"),
    ("9868.HK", "小鵬汽車-W"), ("9866.HK", "蔚來-SW"), ("2015.HK", "理想汽車-W"),
    ("6862.HK", "海底撈"), ("9922.HK", "九毛九"), ("0992.HK", "聯想集團"),
    ("2388.HK", "中銀香港"), ("0012.HK", "恒基地產"), ("0083.HK", "信和置業"),
    ("0823.HK", "領展房產基金"), ("0019.HK", "太古股份公司A"), ("1044.HK", "恒安國際"),
    ("0291.HK", "華潤啤酒"), ("2319.HK", "蒙牛乳業"), ("0669.HK", "創科實業"),
    ("0142.HK", "第一太平"), ("0322.HK", "康師傅控股"), ("0151.HK", "中國旺旺"),
    ("1113.HK", "長實集團"), ("0857.HK", "中國石油股份"), ("0386.HK", "中國石油化工股份"),
    ("1088.HK", "中國神華"), ("0902.HK", "華能國際電力股份"), ("2380.HK", "中國電力"),
    ("0836.HK", "華潤電力"), ("2202.HK", "萬科企業"), ("1919.HK", "中遠海控"),
    ("0316.HK", "東方海外國際"), ("2888.HK", "渣打集團"), ("1336.HK", "新華保險"),
    ("2601.HK", "中國太保"), ("6030.HK", "中信証券"), ("3908.HK", "中金公司"),
    ("0788.HK", "中國鐵塔"), ("3968.HK", "招商銀行"), ("1929.HK", "周大福"),
]


def normalize_hk_symbol(raw_code: str) -> str:
    digits = re.sub(r"\D", "", str(raw_code or "").strip())
    if not digits:
        return ""
    num = int(digits)
    if num <= 0 or num > 99999:
        return ""
    return f"{num:04d}.HK" if num < 10000 else f"{num:05d}.HK"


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
        clean_name = str(name or "").strip()
        if not s or not clean_name or s in seen or len(items) >= target_count:
            return
        seen.add(s)
        items.append({"symbol": s, "name": clean_name})

    # 1. 優先加入必選股與核心港股通標的
    for sym, name in EXTRA_MUST_HAVE:
        add_item(sym, name)
    for sym, name in CORE_HK_CONNECT:
        add_item(sym, name)

    # 2. 若已存在合法的 500 隻名單，直接沿用（避免每次觸發 Push2RateLimitError）
    if os.path.exists(out_path):
        try:
            with open(out_path, "r", encoding="utf-8") as f:
                existing = json.load(f)
            if isinstance(existing, list) and len(existing) >= target_count:
                for row in existing:
                    if isinstance(row, dict):
                        add_item(row.get("symbol", ""), row.get("name", ""))
                if len(items) >= target_count:
                    with open(out_path, "w", encoding="utf-8") as f:
                        json.dump(items[:target_count], f, ensure_ascii=False, indent=2)
                    print(f"沿用現有 {len(items[:target_count])} 隻港股通名單於 {out_path}")
                    return
        except Exception:
            pass

    # 3. 嘗試補抓 akshare 名單（失敗時自動退回號段補齊，不中斷流程）
    for raw_code, raw_name in try_fetch_akshare_ggt():
        add_item(raw_code, raw_name)
        if len(items) >= target_count:
            break

    ranges = [range(1, 1000), range(1000, 4000), range(6000, 7000), range(9600, 10000)]
    for r in ranges:
        for num in r:
            if len(items) >= target_count:
                break
            sym = f"{num:04d}.HK"
            add_item(sym, f"港股 {sym}")

    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(items[:target_count], f, ensure_ascii=False, indent=2)

    print(f"已產出 {len(items[:target_count])} 隻港股通股票至 {out_path}")


if __name__ == "__main__":
    ensure_500_watchlist()
