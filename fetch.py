#!/usr/bin/env python3
"""每日抓取港区 / 日区 Nintendo eShop 折扣，输出 deals.json。

用法:
  python3 fetch.py                 # 日常更新（刷新已知港区游戏价格 + 扫描新 ID + 日区折扣列表）
  python3 fetch.py --scan A B      # 扫描港区 nsuid 区间 [A, B) 建立目录（首次使用）
数据文件都放在脚本所在目录。
"""
import json, os, re, sys, time, html, urllib.request, urllib.parse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta

D = os.path.dirname(os.path.abspath(__file__))
CAT = os.path.join(D, "catalog_hk.json")      # {nsuid: regular_price}
META = os.path.join(D, "meta_hk.json")        # {nsuid: {title,img,publisher,genre}}
HIST = os.path.join(D, "history.json")        # {"HK:nsuid": {"low": x, "first": date}}
OUT = os.path.join(D, "deals.json")
UA = {"User-Agent": "Mozilla/5.0 (switch-deals personal script)"}
TZ8 = timezone(timedelta(hours=8))


def load(p, default):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default


def save(p, obj):
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, p)


def get(url, tries=6):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=40) as r:
                return r.read()
        except Exception as e:
            if i == tries - 1:
                raise
            limited = getattr(e, "code", 0) in (403, 429)
            time.sleep((20 if limited else 3) * (i + 1))


def hk_prices(ids):
    time.sleep(PAUSE)
    url = "https://api.ec.nintendo.com/v1/price?country=HK&lang=zh&ids=" + ",".join(map(str, ids))
    return json.loads(get(url))["prices"]


PAUSE = float(os.environ.get("SD_PAUSE", "0"))
WORKERS = int(os.environ.get("SD_WORKERS", "4"))


def batched_prices(ids, workers=None):
    workers = workers or WORKERS
    chunks = [ids[i:i + 50] for i in range(0, len(ids), 50)]
    out = []
    with ThreadPoolExecutor(workers) as ex:
        for res in ex.map(hk_prices, chunks):
            out.extend(res)
    return out


def scan(a, b):
    cat = load(CAT, {})
    n0 = len(cat)
    for p in batched_prices(list(range(a, b))):
        if p["sales_status"] != "not_found" and "regular_price" in p:
            cat[str(p["title_id"])] = float(p["regular_price"]["raw_value"])
    save(CAT, cat)
    print(f"scan {a}-{b}: catalog {n0} -> {len(cat)}")


def hk_meta(nsuid):
    raw = get(f"https://ec.nintendo.com/HK/zh/titles/{nsuid}").decode("utf-8", "ignore")
    def m(pat):
        r = re.search(pat, raw)
        return html.unescape(r.group(1)).strip() if r else ""
    title = m(r'<meta property="og:title" content="([^"]*)"')
    title = re.sub(r"｜.*$", "", title)
    return {
        "title": title,
        "img": m(r'<meta property="og:image" content="([^"]*)"'),
        "publisher": m(r'publisher\\?":\{\\?"name\\?":\\?"([^"\\]*)'),
        "genre": m(r'"genre":"([^"]*)"'),
    }


def fetch_hk(today):
    cat = load(CAT, {})
    if not cat:
        print("HK catalog empty, run --scan first", file=sys.stderr)
        return []
    # 扫描最新 ID 区间，发现新游戏
    top = max(int(k) for k in cat)
    scan(top + 1, top + 3001)
    cat = load(CAT, {})
    ids = sorted(int(k) for k in cat)
    prices = batched_prices(ids)
    meta = load(META, {})
    deals = []
    for p in prices:
        dp = p.get("discount_price")
        if p["sales_status"] != "onsale" or not dp:
            continue
        nid = str(p["title_id"])
        reg = float(p["regular_price"]["raw_value"])
        sale = float(dp["raw_value"])
        if reg <= 0:
            continue
        deals.append({"id": nid, "regular": reg, "sale": sale,
                      "start": dp.get("start_datetime", ""), "end": dp.get("end_datetime", "")})
    need = [d["id"] for d in deals if d["id"] not in meta]
    print(f"HK on sale: {len(deals)}, new meta to fetch: {len(need)}")
    def fm(n):
        try:
            return n, hk_meta(n)
        except Exception as e:
            return n, None
    with ThreadPoolExecutor(4) as ex:
        for n, mm in ex.map(fm, need):
            if mm and mm["title"]:
                meta[n] = mm
    save(META, meta)
    out = []
    for d in deals:
        mm = meta.get(d["id"])
        if not mm:
            continue
        out.append({**d, **mm, "region": "HK", "cur": "HKD",
                    "url": f"https://ec.nintendo.com/HK/zh/titles/{d['id']}"})
    return out


def fetch_jp():
    out, page = [], 1
    while True:
        q = urllib.parse.urlencode({"limit": 300, "page": page, "opt_sshow": 1, "fq": "sale_flg_s:1"})
        r = json.loads(get("https://search.nintendo.jp/nintendo_soft/search.json?" + q))["result"]
        items = r["items"]
        for i in items:
            if i.get("sctg") not in ("dl_soft", "bundle"):
                continue
            reg, sale = i.get("price"), i.get("sprice")
            if not reg or sale is None or sale >= reg:
                continue
            out.append({
                "id": i["nsuid"] or i["id"], "region": "JP", "cur": "JPY",
                "title": i["title"], "regular": float(reg), "sale": float(sale),
                "start": i.get("ssdate") or "", "end": i.get("sedate") or "",
                "img": f"https://img-eshop.cdn.nintendo.net/i/{i['iurl']}.jpg" if i.get("iurl") else "",
                "publisher": i.get("maker") or "", "genre": " / ".join(i.get("genre") or []),
                "hard": "Switch 2" if str(i.get("hard", "")).endswith("BEE") else "Switch",
                "langs": i.get("lang") or [],
                "url": f"https://store-jp.nintendo.com/item/software/D{i['nsuid']}" if i.get("nsuid") else "",
            })
        if len(items) < 300 or page * 300 >= r["total"]:
            break
        page += 1
    print(f"JP on sale: {len(out)}")
    return out


def fx():
    r = json.loads(get("https://open.er-api.com/v6/latest/CNY"))["rates"]
    return {"HKD": 1 / r["HKD"], "JPY": 1 / r["JPY"], "MYR_PER_CNY": r["MYR"]}  # 1 单位外币 = ? CNY；1 CNY = ? MYR


def main():
    if len(sys.argv) == 4 and sys.argv[1] == "--scan":
        scan(int(sys.argv[2]), int(sys.argv[3]))
        return
    now = datetime.now(TZ8)
    today = now.strftime("%Y-%m-%d")
    rates = fx()
    deals = fetch_hk(today) + fetch_jp()
    hist = load(HIST, {})
    for d in deals:
        k = f"{d['region']}:{d['id']}"
        d["pct"] = round((1 - d["sale"] / d["regular"]) * 100)
        d["cny"] = round(d["sale"] * rates[d["cur"]], 1)
        d["cny_regular"] = round(d["regular"] * rates[d["cur"]], 1)
        h = hist.get(k)
        prev_low = h["low"] if h else None
        d["is_low"] = prev_low is None or d["sale"] <= prev_low
        d["new_today"] = h is None or h.get("last") != (now - timedelta(days=1)).strftime("%Y-%m-%d") and h.get("last") != today
        if h is None:
            hist[k] = {"low": d["sale"], "first": today, "last": today}
        else:
            h["low"] = min(h["low"], d["sale"])
            h["last"] = today
    save(HIST, hist)
    save(OUT, {"updated": now.strftime("%Y-%m-%d %H:%M"), "fx": rates, "deals": deals})
    print(f"wrote {len(deals)} deals -> {OUT}")


if __name__ == "__main__":
    main()
