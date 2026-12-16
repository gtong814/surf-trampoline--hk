import csv
import json
import os
import re

CORE_HK_CONNECT = [
    ("0700.HK", "騰訊控股"), ("9988.HK", "阿里巴巴-W"), ("3690.HK", "美團-W"),
    ("1810.HK", "小米集團-W"), ("0005.HK", "匯豐控股"), ("0941.HK", "中國移動"),
    ("1211.HK", "比亞迪股份"), ("2020.HK", "安踏體育"), ("9618.HK", "京東集團-SW"),
    ("2318.HK", "中國平安"), ("9999.HK", "網易-S"), ("0883.HK", "中國海洋石油"),
    ("0388.HK", "香港交易所"), ("2899.HK", "紫金礦業"), ("1818.HK", "招金礦業"),
    ("1787.HK", "山東黃金"), ("06693.HK", "赤峰黃金"), ("9880.HK", "優必選"),
    ("9660.HK", "地平線機器人-W"), ("0020.HK", "商湯-W"), ("0697.HK", "首程控股"),
    ("9988.HK", "阿里巴巴-W"), ("0522.HK", "ASMPT"), ("3800.HK", "協鑫科技"),
    ("3396.HK", "聯想控股"), ("1658.HK", "郵儲銀行"), ("9888.HK", "百度集團-SW"),
    ("9987.HK", "百勝中國"), ("1177.HK", "中國生物製藥"), ("1093.HK", "石藥集團"),
    ("3692.HK", "翰森製藥"), ("1299.HK", "友邦保險"), ("2333.HK", "長城汽車"),
    ("2269.HK", "藥明生物"), ("2359.HK", "藥明康德"), ("1024.HK", "快手-W"),
    ("9626.HK", "嗶哩嗶哩-W"), ("0762.HK", "中國聯通"), ("0728.HK", "中國電信"),
    ("2628.HK", "中國人壽"), ("0939.HK", "建設銀行"), ("1398.HK", "工商銀行"),
    ("3988.HK", "中國銀行"), ("0001.HK", "長和"), ("0016.HK", "新地"),
    ("0002.HK", "中電控股"), ("0003.HK", "香港中華煤氣"), ("0006.HK", "電能實業"),
    ("0011.HK", "恒生銀行"), ("0066.HK", "港鐵公司"), ("0267.HK", "中信股份"),
    ("0688.HK", "中國海外發展"), ("1109.HK", "華潤置地"), ("1928.HK", "金沙中國有限公司"),
    ("0027.HK", "銀河娛樂"), ("2382.HK", "舜宇光學科技"), ("0241.HK", "阿里健康"),
    ("6690.HK", "海爾智家"), ("9633.HK", "農夫山泉"), ("1992.HK", "復星國際"),
    ("0175.HK", "吉利汽車"), ("9868.HK", "小鵬汽車-W"), ("9866.HK", "蔚來-SW"),
    ("2015.HK", "理想汽車-W"), ("6862.HK", "海底撈"), ("9922.HK", "九毛九"),
    ("0992.HK", "聯想集團"), ("2388.HK", "中銀香港"), ("0012.HK", "恒基地產"),
    ("0083.HK", "信和置業"), ("0823.HK", "領展房產基金"), ("0019.HK", "太電A"),
    ("0019.HK", "太古股份公司A"), ("1044.HK", "恒安國際"), ("0291.HK", "華潤啤酒"),
    ("2319.HK", "蒙牛乳業"), ("0669.HK", "創科實業"), ("0142.HK", "第一太平"),
    ("0322.HK", "康師傅控股"), ("0151.HK", "中國旺旺"), ("1113.HK", "長實集團"),
    ("0857.HK", "中國石油股份"), ("0386.HK", "中國石油化工股份"), ("1088.HK", "中國神華"),
    ("0902.HK", "華能國際電力股份"), ("2380.HK", "中國電力"), ("0836.HK", "華潤電力"),
    ("2202.HK", "萬科企業"), ("1919.HK", "中遠海控"), ("0316.HK", "東方海外國際"),
    ("2888.HK", "渣打集團"), ("1336.HK", "新華保險"), ("2601.HK", "中國太保"),
    ("6030.HK", "中信証券"), ("6837.HK", "海通證券"), ("3908.HK", "中金公司"),
    ("0788.HK", "中國鐵塔"), ("3968.HK", "招商銀行"), ("1929.HK", "周大福"),
]


def normalize_sym(raw: str) -> str:
    digits = re.sub(r"\D", "", str(raw))
    if not digits:
        return ""
    num = int(digits)
    if num <= 0 or num > 99999:
        return ""
    return f"{num:04d}.HK" if num < 10000 else f"{num:05d}.HK"


def build_500_watchlist(
    out_path: str = "hk_connect_watchlist.json",
    csv_path: str = "raw_hk_connect.csv",
    target_count: int = 500,
):
    items = []
    seen = set()

    def add_item(sym: str, name: str):
        s = normalize_sym(sym)
        if not s or s in seen or len(items) >= target_count:
            return
        seen.add(s)
        items.append({"symbol": s, "name": name.strip() or s})

    # 1. 先加入核心觀察名單
    for sym, name in CORE_HK_CONNECT:
        add_item(sym, name)

    # 2. 若有匯出 CSV，優先讀取
    if os.path.exists(csv_path):
        with open(csv_path, "r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            for row in reader:
                code_val = row.get("symbol") or row.get("code") or row.get("股票代碼") or ""
                name_val = row.get("name") or row.get("名稱") or code_val
                add_item(code_val, name_val)

    # 3. 補齊常見港股通 4 位數主板號段至 500 隻
    candidate_nums = (
        list(range(1, 1000))
        + list(range(1000, 4000))
        + list(range(6000, 7000))
        + list(range(9600, 10000))
    )
    for num in candidate_nums:
        if len(items) >= target_count:
            break
        sym = f"{num:04d}.HK"
        add_item(sym, f"港股通 {sym}")

    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False, indent=2)

    print(f"已產生 {len(items)} 隻港股通股票至 {out_path}")


if __name__ == "__main__":
    build_500_watchlist()
