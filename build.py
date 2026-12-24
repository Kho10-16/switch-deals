#!/usr/bin/env python3
"""把 deals.json + ratings.json + picks.json 压缩成网页用的 site/data.json，并给每款打推荐分。

推荐分：有网上评分的 = 口碑 60% + 划算 40%；没有的沿用只看折扣的旧算法并封顶。规则见 spec.md 第 5 节。
"""
import json, math, os, re, subprocess, sys
try:
    import opencc
except ImportError:
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "opencc-python-reimplemented"], check=False)
    import opencc
CC_HK = opencc.OpenCC("hk2s")
CC_T = opencc.OpenCC("t2s")
KANA = re.compile(r"[\u3040-\u30ff]")
IMG = re.compile(r"^https://img-eshop\.cdn\.nintendo\.net/i/([0-9a-f]+)\.jpg$")  # 只存哈希，省体积
from datetime import datetime, timedelta

D = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.join(D, "site")

# 口碑较稳的发行商（命中加分，非绝对）
GOOD = ["nintendo", "任天堂", "capcom", "カプコン", "sega", "セガ", "atlus", "アトラス", "square enix",
        "スクウェア・エニックス", "bandai namco", "バンダイナムコ", "koei tecmo", "コーエーテクモ", "konami", "コナミ",
        "ubisoft", "ユービーアイ", "electronic arts", "spike chunsoft", "スパイク・チュンソフト", "日本一",
        "nippon ichi", "marvelous", "マーベラス", "level-5", "レベルファイブ", "annapurna", "devolver",
        "team17", "playism", "arc system works", "アークシステムワークス", "falcom", "ファルコム", "nis america",
        "aksys", "focus", "thq nordic", "2k", "bethesda", "warner", "ワーナー", "cygames", "intelligent systems",
        "game freak", "pokémon", "ポケモン", "supergiant", "motion twin", "team cherry", "chucklefish",
        "humble", "raw fury", "finji", "dotemu", "limited run", "インティ・クリエイツ", "inti creates",
        "スクウェア", "taito", "タイトー", "snk", "hamster", "ハムスター", "kadokawa", "角川", "d3 publisher",
        "ディースリー", "フリュー", "furyu", "idea factory", "アイディアファクトリー", "compile heart", "テイクツー",
        "take-two", "activision", "アクティビジョン", "505 games", "curve", "kemco", "ケムコ", "acquire", "アクワイア",
        "game source", "gamera", "rayark", "pqube", "binary haze", "電撃", "fuRyu"]
GOOD = [g.lower() for g in GOOD]


W_WEB, W_VALUE = 0.6, 0.4        # 口碑、划算的权重
MIN_MC, MIN_STEAM = 4, 50        # 至少这么多评测才采用
BAD_WEB, BAD_CAP = 60, 40        # 网上评分低于 60：推荐分最高 40
NO_WEB_CAP = 65                  # 暂无评分：推荐分最高 65
PICK_WEB = 75                    # 今日精选的网上评分下限


def web_rating(rec):
    """缓存条目 → (评分, 来源, 评测数, 链接标识, Steam 评级)；没有可用评分返回 None。媒体分优先。"""
    rec = rec or {}
    m, s = rec.get("mc") or {}, rec.get("steam") or {}
    if m.get("score") is not None and m.get("n", 0) >= MIN_MC:
        return m["score"], "mc", m["n"], m["slug"], 0
    if s.get("score") is not None and s.get("n", 0) >= MIN_STEAM:
        return s["score"], "steam", s["n"], str(s["id"]), s.get("level", 0)
    return None


def value(d, hist_days):
    """划算程度，0–100：折扣 50 + 原价档位 25 + 史低 10，再折算成百分制。"""
    s = d["pct"] * 0.5
    s += min(25, max(0, 8 * math.log2(max(d["cny_regular"], 1) / 40)))
    if d.get("is_low") and hist_days >= 14:
        s += 10
    return s / 85 * 100


def combine(web, val):
    s = web * W_WEB + val * W_VALUE
    return round(min(BAD_CAP, s) if web < BAD_WEB else s, 1)


def score(d, hist_days, web=None):
    """最终推荐分。web 是 web_rating() 的结果。"""
    if web:
        return combine(web[0], value(d, hist_days))
    return min(NO_WEB_CAP, deal_score(d, hist_days))


def deal_score(d, hist_days):
    """只看折扣、原价、厂商和史低的旧算法；用于暂无评分的游戏，也决定先查谁的评分。"""
    reg_cny = d["cny_regular"]
    if reg_cny < 40:
        return 0
    s = d["pct"] * 0.5                         # 折扣力度
    s += min(25, 8 * math.log2(max(reg_cny, 1) / 40))  # 原价越高越像正经大作
    pub = (d.get("publisher") or "").lower()
    if any(g in pub for g in GOOD):
        s += 25
    if d.get("is_low") and hist_days >= 14:
        s += 10                                # 有足够历史后才算“史低”
    if d["cny"] < 1:
        s -= 20
    return round(s, 1)


def auto_picks(rows, today, fx):
    """无 AI 时按规则自动挑今日精选：口碑好、推荐分高、原价够高、折扣够大，并做跨区同名比价。"""
    myr = fx.get("MYR_PER_CNY") or 0

    def same_game(r):
        """同一款的归并键：匹配到同一个评分页就算同一款，港日区译名不同也能认出。"""
        return (r[17], r[19]) if r[17] else r[2].strip().lower()

    by_game = {}
    for r in rows:
        by_game.setdefault(same_game(r), []).append(r)
    items, used = [], set()
    for r in rows:
        key = same_game(r)
        if key in used or r[5] < 50 or r[3] * (r[6] / r[4] if r[4] else 0) < 80:
            continue
        if not r[17] or r[16] < PICK_WEB:
            continue
        if any(w in r[2] for w in ("季票", "DLC", "服装", "套装", "Season Pass", "通行证")):
            continue
        used.add(key)
        rating = f"媒体均分 {math.floor(r[16])}" if r[17] == "mc" else f"Steam 好评率 {math.floor(r[16])}%"
        reg_name = "港区" if r[0] == "HK" else "日区"
        cur = f"{int(r[4])} 港币" if r[0] == "HK" else f"{int(r[4])} 円"
        rm = f" / RM{r[6] * myr:.0f}" if myr else ""
        reason = f"{rating}。{reg_name} {cur} ≈ ¥{r[6]:.0f}{rm}，{(100 - r[5]) / 10:g} 折" + (f"，至 {r[7][5:].replace('-', '/')}" if r[7] else "") + "。"
        alt = ""
        others = [o for o in by_game[key] if o[0] != r[0]]
        if others:
            o = min(others, key=lambda x: x[6])
            cheaper = "更便宜" if o[6] < r[6] else "更贵"
            alt = f"{'港区' if o[0] == 'HK' else '日区'} ≈ ¥{o[6]:.0f}（{cheaper}）"
        if r[0] == "JP":
            reason += "日版语言请在商店页确认。"
        items.append({"region": r[0], "id": r[1], "reason": reason, **({"alt": alt} if alt else {})})
        if len(items) >= 10:
            break
    return {"date": today, "summary": "今日精选由规则自动挑选：网上评分 75 以上、原价 80 元以上、5 折以下，按推荐分排序。", "items": items}


def load_ratings():
    """评分缓存缺失或损坏时按全部暂无评分继续，不影响每日发布。"""
    try:
        with open(os.path.join(D, "ratings.json"), encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            return data
        print("::warning::ratings.json 格式不对，按全部暂无评分处理")
    except FileNotFoundError:
        pass
    except ValueError as e:
        print(f"::warning::ratings.json 无法解析，按全部暂无评分处理（{e}）")
    return {}


def main():
    deals = json.load(open(os.path.join(D, "deals.json"), encoding="utf-8"))
    try:
        picks = json.load(open(os.path.join(D, "picks.json"), encoding="utf-8"))
    except FileNotFoundError:
        picks = {"date": "", "summary": "", "items": []}
    hist = json.load(open(os.path.join(D, "history.json"), encoding="utf-8"))
    firsts = [v["first"] for v in hist.values()]
    first_day = min(firsts) if firsts else deals["updated"][:10]
    hist_days = (datetime.strptime(deals["updated"][:10], "%Y-%m-%d") - datetime.strptime(first_day, "%Y-%m-%d")).days

    try:
        names = json.load(open(os.path.join(D, "names_zh.json"), encoding="utf-8"))
    except FileNotFoundError:
        names = {}

    ratings = load_ratings()

    def zh(d):
        t = d["title"]
        if d["region"] == "HK":
            return CC_HK.convert(t)
        if d["id"] in names:
            return names[d["id"]]
        return t if KANA.search(t) else CC_T.convert(t)

    rows, seen = [], set()
    for d in deals["deals"]:
        if (d["region"], d["id"]) in seen:
            continue
        seen.add((d["region"], d["id"]))
        end = (d.get("end") or "")[:10].replace("T", " ")
        web = web_rating(ratings.get(f"{d['region']}:{d['id']}"))
        rows.append([
            d["region"], d["id"], zh(d), d["regular"], d["sale"], d["pct"], d["cny"],
            end, d.get("publisher") or "", d.get("genre") or "", d.get("hard") or "Switch",
            1 if (d.get("is_low") and hist_days >= 14) else 0, score(d, hist_days, web), d.get("url") or "", d["title"],
            IMG.sub(r"\1", d.get("img") or ""), *(web or (None, "", 0, "", 0)),
        ])
    rows.sort(key=lambda r: -r[12])
    if picks.get("date") != deals["updated"][:10]:
        picks = auto_picks(rows, deals["updated"][:10], deals["fx"])
    for r in rows:
        if r[16] is not None:
            r[16] = math.floor(r[16])    # 只影响显示；向下取整，避免 59.6 显示成 60 却按口碑差处理
    out = {
        "updated": deals["updated"], "fx": deals["fx"], "hist_days": hist_days,
        "cols": ["region", "id", "title", "regular", "sale", "pct", "cny", "end", "publisher", "genre",
                 "hard", "low", "score", "url", "orig", "img",
                 "web", "web_src", "web_n", "web_ref", "web_level"],
        "rows": rows, "picks": picks,
    }
    os.makedirs(SITE, exist_ok=True)
    with open(os.path.join(SITE, "data.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    print(f"site/data.json: {len(rows)} rows, hist_days={hist_days}, 有网上评分 {sum(bool(r[17]) for r in rows)}")


if __name__ == "__main__":
    main()
