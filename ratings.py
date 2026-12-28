#!/usr/bin/env python3
"""给 deals.json 里的游戏查网上评分（Metacritic 媒体分、Steam 好评率），缓存到 ratings.json。

用法:
  python3 ratings.py               # 更新到时间上限为止（SD_RATING_MINUTES，默认 15 分钟）
ratings.json 只存原始结果；评测数门槛等规则在 build.py 里判断。
匹配不确定时一律当作没有评分。人工修正写在 ratings_override.json：
  {"HK:7001...": {"steam": 504230, "mc": "celeste"}, "JP:7001...": {"skip": true}}
"""
import difflib, html, http.client, json, os, re, sys, threading, time, unicodedata
import urllib.error, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone

D = os.path.dirname(os.path.abspath(__file__))
DEALS = os.path.join(D, "deals.json")
CACHE = os.path.join(D, "ratings.json")
OVERRIDE = os.path.join(D, "ratings_override.json")

DAYS_HIT, DAYS_MISS = 30, 60     # 有评分 / 没评分时的重查间隔
PAUSE = 1.0                      # 同一网站两次请求的最小间隔（秒）
MAX_FAILS = 10                   # 连续失败这么多次就停用该网站
SIMILAR = 0.9
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64)",
      "Cookie": "birthtime=0; lastagecheckage=1-0-1990; wants_mature_content=1"}


class Unavailable(Exception):
    """网站没给出可用回答（超时、限流、停用、页面改版），不能当作“没有评分”。"""


# ---------- 标题 ----------

NOT_GAME = re.compile(
    r"season pass|expansion pass|upgrade pass|upgrade pack|\bdlc\b|soundtrack|\bdemo\b|costume|add-?on|skin (?:set|pack)"
    r"|季票|通行[證证]|升[級级]包|追加|服[裝装]|原聲|原声|體驗版|体验版"
    r"|シーズンパス|アップグレードパス|パス[」』]?$|コンテンツ|衣装|コスチューム|サウンドトラック|スキン|体験版", re.I)
_ED = r"(?:digital |super |game of the year |goty |the )?"
EDITION = re.compile(
    r"\s*[-–—:：~～]?\s*[(（\[【]?\s*(?:"
    r"(?:for )?nintendo switch(?:\s*[™®])?(?:\s*2)?(?:\s*edition)?|switch\s*2\s*edition"
    r"|" + _ED + r"(?:deluxe|complete|definitive|ultimate|gold|premium|standard|collector'?s|goty|game of the year)\s*edition"
    r"|(?:數位|数位|数字)?(?:豪華|豪华|完全|完整|終極|终极|黃金|黄金|標準|标准)版"
    r"|(?:デジタル)?(?:デラックス|コンプリート|アルティメット|ゴールド|プレミアム|スタンダード|コレクターズ|スペシャル)[・\s]*(?:版|エディション)"
    r"|digital deluxe|デジタルデラックス|通常版"
    r")\s*[)）\]】]?\s*$", re.I)
CJK = r"\u3005-\u30ff\u3400-\u9fff\uac00-\ud7af\uff66-\uff9f"
ROMAN = {"ii": 2, "iii": 3, "iv": 4, "vi": 6, "vii": 7, "viii": 8, "ix": 9, "xi": 11, "xii": 12, "xiii": 13, "xiv": 14, "xv": 15}


def clean(t):
    """去掉商标符号和版本后缀。"""
    t = re.sub(r"[™®©]", "", t)
    t = unicodedata.normalize("NFKC", t).replace("’", "'").replace("‘", "'")
    t = re.sub(r"\s+", " ", t).strip()
    while True:
        s = EDITION.sub("", t).strip()
        if s == t or not s:
            return t
        t = s


def norm(t):
    t = unicodedata.normalize("NFKD", clean(t).lower().replace("&", " and "))
    t = "".join(c for c in t if not unicodedata.combining(c) or c in "\u3099\u309a")
    t = unicodedata.normalize("NFC", t)      # 浊音符号并回假名，否则会被当成标点丢掉
    words = [str(ROMAN.get(w, w)) for w in re.findall(r"[^\W_]+", t)]
    return "".join(words)


def numbers(t):
    return sorted(int(n) for n in re.findall(r"\d+", norm(t)))


def same(a, b):
    """两个标题是否指同一款游戏。编号必须一致；短标题必须完全相同。"""
    x, y = norm(a), norm(b)
    if not x or not y or numbers(a) != numbers(b):
        return False
    if x == y:
        return True
    if min(len(x), len(y)) < 10 or x.startswith(y) or y.startswith(x):
        return False             # 一方只是多一截，多半是续作、DLC 或外传
    return difflib.SequenceMatcher(None, x, y, autojunk=False).ratio() >= SIMILAR


def titles(t):
    """返回 [(候选标题, 是否可靠)]。从中外混排里截出的片段不可靠，要靠发行商佐证。"""
    t = clean(t)
    out = [(t, True)]
    m = re.fullmatch(r"(.+?)\s*[(\[【]([^()\[\]【】]+)[)\]】]", t) \
        or re.fullmatch(r"([ -~]{5,}?)\s*[-–—~|/]\s*([ァ-ヿ][ァ-ヿ\s・:!?0-9]+?)\s*[-–—~]?", t)   # Name-ネーム-
    if m:
        for s in (m[2], m[1]):
            # 括号内外一中（日）一英，才是同一个名字的两种写法
            if bool(re.search(f"[{CJK}]", m[1])) != bool(re.search(f"[{CJK}]", m[2])):
                out.append((clean(s), True))
    if re.search(f"[{CJK}]", t):
        for s in re.split(f"[{CJK}][{CJK}\\s・:!?~\\-/]*|[/|]", t):
            s = clean(s.strip(" -–—:~()[]【】《》「」『』"))
            if len(re.findall(r"[A-Za-z]", s)) >= 5:
                out.append((s, False))
    seen, res = set(), []
    for s, ok in out:
        if norm(s) and norm(s) not in seen:
            seen.add(norm(s))
            res.append((s, ok))
    return res


def is_latin(t):
    return not re.search(f"[{CJK}]", t) and len(re.findall(r"[A-Za-z]", t)) >= 2


def slugs(t):
    """标题对应的 Metacritic 网址写法，按可能性排序。"""
    t = unicodedata.normalize("NFKD", clean(t)).encode("ascii", "ignore").decode().lower()
    t = re.sub(r"['.]", "", t)
    out = [re.sub(r"[^a-z0-9]+", "-", x).strip("-") for x in (t, t.replace("&", " and "))]
    if re.search(r" -\w", t):     # Guilty Gear -Strive- → guilty-gear--strive-
        out.append(re.sub(r"\s", "-", re.sub(r"[^a-z0-9\s-]", "", t)))
    return [x for x in dict.fromkeys(out) if x.strip("-")]


COMPANY = re.compile(r"\b(?:co|ltd|inc|llc|gmbh|corp|corporation|limited|games?|studios?|entertainment|interactive|publishing"
                     r"|digital|software|international|the|japan|asia|europe|america)\b")


def same_publisher(a, names):
    def key(s):
        return re.sub(r"[\W_]+", "", COMPANY.sub(" ", unicodedata.normalize("NFKC", s or "").lower()))
    x = key(a)
    return len(x) >= 3 and any(len(y) >= 3 and (x in y or y in x) for y in map(key, names))


# ---------- 请求 ----------

class Site:
    """单个网站：串行、限速、连续失败后停用。"""

    def __init__(self, name, pause=PAUSE):
        self.name, self.pause = name, pause
        self.lock, self.last, self.fails, self.count, self.off = threading.Lock(), 0.0, 0, 0, False

    def get(self, url):
        """返回网页文本；页面不存在返回 None；其余失败抛 Unavailable。"""
        with self.lock:
            if self.off:
                raise Unavailable(self.name)
            time.sleep(max(0, self.last + self.pause - time.monotonic()))
            self.count += 1
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20) as r:
                    text = r.read().decode("utf-8", "replace")
                self.fails = 0
                return text
            except urllib.error.HTTPError as e:
                if e.code in (404, 410):
                    self.fails = 0
                    return None
                self._fail(e)
            except (OSError, http.client.HTTPException) as e:
                self._fail(e)
            finally:
                self.last = time.monotonic()

    def _fail(self, e):
        self.fails += 1
        if self.fails >= MAX_FAILS and not self.off:
            self.off = True
            print(f"::warning::{self.name} 连续失败 {self.fails} 次，本次停用（{e}）")
        raise Unavailable(f"{self.name}: {e}")


# ---------- 解析 ----------

def parse_steam(h):
    """Steam 商店页 → {name, pubs, score, n, level}；不是游戏本体返回 None。"""
    m = re.search(r'id="appHubAppName"[^>]*>([^<]+)<', h)
    if not m:
        return None              # 下架或锁区会跳回首页
    if re.search(r"game_area_(?:dlc|soundtrack)_bubble", h):
        return None
    out = {"name": html.unescape(m[1]).strip(), "pubs": [], "score": None, "n": 0, "level": 0}
    for label in ("Developer", "Publisher"):
        b = re.search(rf"<b>{label}:</b>(.*?)</div>", h, re.S)
        if b:
            out["pubs"] += [html.unescape(x).strip() for x in re.findall(r">([^<>]+)</a>", b[1])]
    p = re.search(r'data-featuretarget="appreviews" data-props="([^"]*)"', h)
    if not p:
        return out
    try:
        o = json.loads(html.unescape(p[1])).get("summary_options") or {}
    except ValueError:
        return out
    s = o.get("summaryGlobalNoOutliers") or o.get("summaryDisplayed") or {}   # 前者是全部语言
    n = s.get("nReviews") or 0
    if n:
        out.update(score=round(100 * (s.get("nReviewsPositive") or 0) / n, 1), n=n, level=s.get("eReviewScore") or 0)
    return out


def parse_mc(h):
    """Metacritic 游戏页 → {name, pubs, platforms, score, n}；解析不到返回 None。"""
    for b in re.findall(r"<script[^>]*ld\+json[^>]*>(.*?)</script>", h, re.S):
        try:
            d = json.loads(b)
        except ValueError:
            continue
        if not isinstance(d, dict) or d.get("@type") != "VideoGame":
            continue
        a = d.get("aggregateRating") or {}
        pubs = d.get("publisher") or []
        plats = d.get("gamePlatform") or []
        return {"name": html.unescape(d.get("name") or ""),
                "pubs": [p.get("name") or "" for p in (pubs if isinstance(pubs, list) else [pubs]) if isinstance(p, dict)],
                "platforms": plats if isinstance(plats, list) else [plats],
                "score": a.get("ratingValue"), "n": a.get("reviewCount") or 0}
    return None


# ---------- 查询 ----------

class Lookup:
    def __init__(self, steam=None, mc=None):
        self.steam, self.mc = steam or Site("Steam"), mc or Site("Metacritic")
        self.memo, self.guard = {}, threading.Lock()

    def _once(self, key, fn):
        """同一页面一次运行只请求一次；失败不记。"""
        with self.guard:
            lock = self.memo.setdefault(key, [threading.Lock(), False, None])
        with lock[0]:
            if not lock[1]:
                lock[2] = fn()
                lock[1] = True
            return lock[2]

    def steam_page(self, appid):
        def fn():
            h = self.steam.get(f"https://store.steampowered.com/app/{appid}/?l=english")
            return parse_steam(h) if h else None
        return self._once(("steam", appid), fn)

    def steam_search(self, term, region):
        lang, cc = ("japanese", "JP") if region == "JP" else ("tchinese", "HK")

        def fn():
            q = urllib.parse.urlencode({"term": term, "l": lang, "cc": cc})
            raw = self.steam.get("https://store.steampowered.com/api/storesearch/?" + q)
            try:
                return [i for i in json.loads(raw or "")["items"] if i.get("type") == "app"]
            except (ValueError, KeyError, TypeError):
                raise Unavailable("Steam 搜索返回格式不对")
        return self._once(("search", term, lang), fn)

    def mc_page(self, slug):
        def fn():
            h = self.mc.get(f"https://www.metacritic.com/game/{slug}/")
            if h is None:
                return None
            p = parse_mc(h)
            if p is None:
                raise Unavailable("Metacritic 页面解析不到游戏信息")
            return p
        return self._once(("mc", slug), fn)

    def find_steam(self, d):
        for t, sure in titles(d["title"]):
            hits = [i for i in self.steam_search(t, d["region"]) if not NOT_GAME.search(i["name"])
                    and any(same(t, n) for n, ok in titles(i["name"]) if ok)]
            hits.sort(key=lambda i: norm(i["name"]) != norm(t))
            for i in hits[:2]:
                p = self.steam_page(i["id"])
                if p and (sure or same_publisher(d.get("publisher"), p["pubs"])):
                    return i["id"], p
        return None

    def find_mc(self, d, english=None, pubs=()):
        """english、pubs 来自已匹配的 Steam 页面。"""
        cands = ([(english, True)] if english else []) + titles(d["title"])
        seen = set()
        for t, sure in cands:
            for slug in slugs(t) if is_latin(t) else ():
                if slug in seen:
                    continue
                seen.add(slug)
                p = self.mc_page(slug)
                if not p or not same(t, p["name"]):
                    continue
                pub_ok = any(same_publisher(x, p["pubs"]) for x in (d.get("publisher"), *pubs))
                # 平台没列 Switch 时可能只是漏登移植版，也可能是同名的另一款，靠发行商区分
                if pub_ok or (sure and any("Switch" in x for x in p["platforms"])):
                    return slug, p
        return None


def steam_rec(appid, p, today):
    return {"id": appid, "name": p["name"], "score": p["score"], "n": p["n"], "level": p["level"], "checked": today}


def mc_rec(slug, p, today):
    return {"slug": slug, "score": p["score"], "n": p["n"], "checked": today}


def update(d, old, ov, look, due, today):
    """查一款游戏，返回新的缓存条目。查询失败的来源保留旧值。"""
    rec, failed, pubs = dict(old or {}), False, ()
    if "steam" in due:
        try:
            if ov.get("steam"):
                p = look.steam_page(ov["steam"])
                hit = (ov["steam"], p) if p else None
            else:
                hit = look.find_steam(d)
            rec["steam"] = steam_rec(*hit, today) if hit else {"checked": today}
            pubs = hit[1]["pubs"] if hit else ()
        except Unavailable:
            failed = True
    if "mc" in due:
        try:
            if ov.get("mc"):
                p = look.mc_page(ov["mc"])
                hit = (ov["mc"], p) if p else None
            else:
                hit = look.find_mc(d, (rec.get("steam") or {}).get("name"), pubs)
            if hit or not failed:        # Steam 没查成时可能缺英文名，不能断定没有媒体分
                rec["mc"] = mc_rec(*hit, today) if hit else {"checked": today}
        except Unavailable:
            pass
    return rec


# ---------- 调度 ----------

def due_sources(rec, ov, today):
    """哪些来源该查了。人工指定与缓存不一致时立即重查。"""
    out = []
    for src, key in (("steam", "id"), ("mc", "slug")):
        r = (rec or {}).get(src)
        if not r or (ov.get(src) and r.get(key) != ov[src]):
            out.append(src)
            continue
        days = DAYS_HIT if r.get("score") is not None else DAYS_MISS
        if date.fromisoformat(r["checked"]) + timedelta(days=days) <= date.fromisoformat(today):
            out.append(src)
    return out


def plan(deals, cache, override, today, rank):
    """待查列表：没查过的按 rank 从高到低，然后是最早到期的。"""
    fresh, stale, seen = [], [], set()
    for d in deals:
        k = f"{d['region']}:{d['id']}"
        ov = override.get(k) or {}
        if k in seen or ov.get("skip"):
            continue
        seen.add(k)
        if NOT_GAME.search(d["title"]) and not ov:
            continue
        rec = cache.get(k)
        due = due_sources(rec, ov, today)
        if not due:
            continue
        if rec and not ov:
            stale.append((min((rec[s]["checked"] for s in due if s in rec), default=""), k, d, due))
        else:
            fresh.append((-rank(d), k, d, due))
    fresh.sort(key=lambda x: x[:2])
    stale.sort(key=lambda x: x[:2])
    return [x[1:] for x in fresh + stale]


def load(p, default):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default
    except ValueError as e:
        print(f"::warning::{os.path.basename(p)} 无法解析，按空处理（{e}）")
        return default


def save(cache):
    tmp = CACHE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:      # 一款一行，方便看 diff
        f.write("{\n" + ",\n".join(f"{json.dumps(k)}:{json.dumps(v, ensure_ascii=False, separators=(',', ':'))}"
                                   for k, v in sorted(cache.items())) + "\n}\n")
    os.replace(tmp, CACHE)


def self_check(look):
    """用固定样本确认两个网站还能解析；不行就停用，避免把改版当成“没有评分”。"""
    for site, fn, arg in ((look.steam, look.steam_page, 504230), (look.mc, look.mc_page, "celeste")):
        try:
            p = fn(arg)
            ok = bool(p and p["score"] and p["n"])
        except Unavailable:
            ok = False
        if not ok:
            site.off = True
            print(f"::warning::{site.name} 样本 Celeste 查不到评分，本次停用该来源")


def run(deals, cache, override, today, look, deadline, rank, workers=4, checkpoint=None):
    """按计划更新 cache，返回 (处理数, 计划总数)。"""
    for k, ov in override.items():
        if ov.get("skip"):
            cache.pop(k, None)       # 屏蔽要连已有的错误评分一起清掉
    todo = plan(deals, cache, override, today, rank)
    it, lock, done = iter(todo), threading.Lock(), [0]

    def work():
        while time.monotonic() < deadline and not (look.steam.off and look.mc.off):
            with lock:
                job = next(it, None)
            if job is None:
                return
            k, d, due = job
            rec = update(d, cache.get(k), override.get(k) or {}, look, due, today)
            with lock:
                if rec:
                    cache[k] = rec
                done[0] += 1
                if checkpoint and done[0] % 100 == 0:
                    checkpoint(cache)

    with ThreadPoolExecutor(workers) as ex:          # 每个网站仍是串行，多线程只为让两个网站并行
        for f in [ex.submit(work) for _ in range(workers)]:
            f.result()
    return done[0], len(todo)


def main():
    from build import deal_score
    deals = json.load(open(DEALS, encoding="utf-8"))["deals"]
    cache, override = load(CACHE, {}), load(OVERRIDE, {})
    today = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d")
    deadline = time.monotonic() + float(os.environ.get("SD_RATING_MINUTES", "15")) * 60
    look = Lookup()
    self_check(look)
    try:
        done, total = run(deals, cache, override, today, look, deadline, lambda d: deal_score(d, 0), checkpoint=save)
    finally:
        save(cache)
    has = lambda s: sum((r.get(s) or {}).get("score") is not None for r in cache.values())
    print(f"评分：本次 {done}/{total} 款，缓存 {len(cache)} 款（媒体分 {has('mc')}，Steam {has('steam')}）；"
          f"请求 Steam {look.steam.count} 次、Metacritic {look.mc.count} 次")


if __name__ == "__main__":
    main()
