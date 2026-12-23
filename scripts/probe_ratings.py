"""试跑：确认 GitHub Actions 机房 IP 能否访问 Steam 和 Metacritic。只读，不写任何数据。"""
import collections, html, json, os, random, re, sys, time, urllib.error, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor

UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64)",
      "Cookie": "birthtime=0; lastagecheckage=1-0-1990; wants_mature_content=1"}
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
N = 40


def get(url, stat):
    time.sleep(1)
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=15) as r:
            stat[r.status] += 1
            return r.read().decode("utf-8", "ignore")
    except urllib.error.HTTPError as e:
        stat[e.code] += 1
    except Exception as e:
        stat[type(e).__name__] += 1
    return ""


def mc_score(h):
    m = re.search(r'"aggregateRating":\{[^}]*?"ratingValue":(\d+),"reviewCount":(\d+)', h)
    return m and (int(m[1]), int(m[2]))


def steam_score(h):
    m = re.search(r'data-featuretarget="appreviews" data-props="([^"]*)"', h)
    if not m:
        return None
    o = json.loads(html.unescape(m[1])).get("summary_options") or {}
    s = o.get("summaryGlobalNoOutliers") or o.get("summaryDisplayed") or {}
    n = s.get("nReviews") or 0
    return (round(100 * s["nReviewsPositive"] / n, 1), n) if n else None


def run_mc(titles):
    st = collections.Counter()
    base = mc_score(get("https://www.metacritic.com/game/celeste/", st))
    hits = 0
    for t in titles:
        slug = re.sub(r"[^a-z0-9]+", "-", re.sub(r"['™®©]", "", t.lower())).strip("-")
        hits += bool(mc_score(get(f"https://www.metacritic.com/game/{slug}/", st)))
    return "Metacritic", base, hits, st


def run_steam(titles):
    st = collections.Counter()
    base = steam_score(get("https://store.steampowered.com/app/504230/?l=english", st))
    hits = 0
    for t in titles[:N // 2]:  # 每款两次请求
        q = urllib.parse.urlencode({"term": t, "l": "english", "cc": "HK"})
        raw = get("https://store.steampowered.com/api/storesearch/?" + q, st)
        items = json.loads(raw)["items"] if raw.startswith("{") else []
        same = [i for i in items if i["name"].strip().lower() == t.strip().lower()]
        if same:
            hits += bool(steam_score(get(f"https://store.steampowered.com/app/{same[0]['id']}/?l=english", st)))
    return "Steam", base, hits, st


meta = json.load(open(os.path.join(ROOT, "meta_hk.json"), encoding="utf-8"))
pool = sorted({v["title"] for v in meta.values() if re.fullmatch(r"[ -~™®©’]{5,}", v["title"])})
titles = random.Random(3).sample(pool, N)
with ThreadPoolExecutor(2) as p:
    res = [f.result() for f in (p.submit(run_mc, titles), p.submit(run_steam, titles))]
ok = True
for name, base, hits, st in res:
    print(f"{name}: 样本 Celeste={base} 命中={hits} 状态码={dict(st)}")
    ok &= bool(base)
sys.exit(0 if ok else 1)
