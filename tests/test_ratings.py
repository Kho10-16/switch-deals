import html, json, os, sys, time, unittest
from unittest import mock
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import ratings as R

T = "2026-12-24"


def steam_html(name="Celeste", glob=(136057, 132540), shown=(26228, 25583), pub="Maddy Makes Games", extra=""):
    o = {"summaryDisplayed": {"nReviews": shown[0], "nReviewsPositive": shown[1], "eReviewScore": 9}}
    if glob:
        o["summaryGlobalNoOutliers"] = {"nReviews": glob[0], "nReviewsPositive": glob[1], "eReviewScore": 9}
    props = html.escape(json.dumps({"summary_options": o}))
    return (f'<div id="appHubAppName" class="x">{html.escape(name)}</div>{extra}<b>Publisher:</b> <a href="#">{pub}</a></div>'
            f'<div data-featuretarget="appreviews" data-props="{props}"></div>')


def mc_html(name="Celeste", rating=(92, 37), plats=("PC", "Nintendo Switch"), pub="Maddy Makes Games"):
    d = {"@type": "VideoGame", "name": name, "gamePlatform": list(plats), "publisher": [{"name": pub}]}
    if rating:
        d["aggregateRating"] = {"ratingValue": rating[0], "reviewCount": rating[1]}
    return f'<script type="application/ld+json">{json.dumps(d)}</script>'


class Fake(R.Site):
    """按网址片段返回预设内容；值为异常则抛出，未预设则 404。"""
    def __init__(self, name, pages):
        super().__init__(name, 0)
        self.pages, self.urls = pages, []

    def get(self, url):
        self.urls.append(url)
        if self.off:
            raise R.Unavailable(self.name)
        for k, v in self.pages.items():
            if k in url:
                if isinstance(v, Exception):
                    raise v
                return v
        return None


def search(*items):
    return json.dumps({"items": [{"type": "app", "id": i, "name": n} for i, n in items]})


def look(steam=None, mc=None):
    return R.Lookup(Fake("Steam", {**(steam or {}), "storesearch": (steam or {}).get("storesearch", search())}), Fake("Metacritic", mc or {}))


def game(title="Celeste", region="HK", id="1", publisher=""):
    return {"region": region, "id": id, "title": title, "publisher": publisher}


BOTH = ["steam", "mc"]


class Titles(unittest.TestCase):
    def test_same(self):
        for a, b, want in [
            ("戰國無雙５", "戰國無雙 5", True), ("戰國無雙５", "戰國無雙4", False),
            ("DRAGON QUEST III", "Dragon Quest 3", True), ("Hades", "Hades II", False),
            ("Pokémon Café", "Pokemon Cafe", True), ("ガンダム", "カンダム", False),
            ("Hollow Knight", "Hollow Knight: Silksong", False), ("Flat Hero", "Flat Heroes", False),
            ("Wo Long: Fallen Dynasty Complete Edition", "Wo Long: Fallen Dynasty Complete Edition Demo", False),
            ("DOOM™ Nintendo Switch 2 Edition", "DOOM", True), ("!!!", "???", False),
        ]:
            self.assertEqual(R.same(a, b), want, (a, b))

    def test_candidates(self):
        self.assertIn(("The Legend of Tianding", True), R.titles("廖添丁(The Legend of Tianding)"))
        self.assertIn(("Little Nightmares", True), R.titles("Little Nightmares-リトルナイトメア- Complete Edition"))
        self.assertIn(("Capes", False), R.titles("正義英雄 Capes"))
        self.assertEqual(len(R.titles("LEGO® 侏羅紀世界")), 1)

    def test_not_game(self):
        for t in ("空の軌跡 シーズンパス", "Stuff DLC", "某遊戲 季票", "X Soundtrack"):
            self.assertTrue(R.NOT_GAME.search(t), t)

    def test_slug(self):
        self.assertEqual(R.slugs("Thank Goodness You're Here!"), ["thank-goodness-youre-here"])
        self.assertEqual(R.slugs("Dragon Quest I & II"), ["dragon-quest-i-ii", "dragon-quest-i-and-ii"])
        self.assertIn("guilty-gear--strive-", R.slugs("GUILTY GEAR -STRIVE-"))


class Parse(unittest.TestCase):
    def test_steam_uses_all_languages(self):
        p = R.parse_steam(steam_html())
        self.assertEqual((p["score"], p["n"], p["level"]), (97.4, 136057, 9))
        self.assertEqual(R.parse_steam(steam_html(glob=None))["n"], 26228)

    def test_steam_not_game(self):
        self.assertIsNone(R.parse_steam("<html>Welcome to Steam</html>"))
        self.assertIsNone(R.parse_steam(steam_html(extra='<div class="game_area_dlc_bubble">')))

    def test_mc(self):
        self.assertEqual(R.parse_mc(mc_html())["score"], 92)
        self.assertIsNone(R.parse_mc(mc_html(rating=None))["score"])
        self.assertIsNone(R.parse_mc("<html>redesigned</html>"))


class Update(unittest.TestCase):
    def test_localized_title_reaches_mc_by_steam_name(self):
        lk = look({"storesearch": search((7, "蔚藍山")), "/app/7/": steam_html()}, {"/celeste/": mc_html()})
        r = R.update(game("蔚藍山"), None, {}, lk, BOTH, T)
        self.assertEqual((r["steam"]["id"], r["mc"]["slug"], r["mc"]["score"]), (7, "celeste", 92))

    def test_mc_needs_switch_platform(self):
        lk = look(mc={"/celeste/": mc_html(plats=["PC"])})
        self.assertEqual(R.update(game(), None, {}, lk, BOTH, T)["mc"], {"checked": T})
        self.assertEqual(R.update(game(publisher="Maddy Makes Games"), None, {}, lk, BOTH, T)["mc"]["score"], 92)

    def test_steam_name_with_kana(self):
        lk = look({"storesearch": search((7, "Little Nightmares II -リトルナイトメア２-")), "/app/7/": steam_html("Little Nightmares II")})
        self.assertEqual(R.update(game("リトルナイトメア2 スペシャルエディション", "JP"), None, {}, lk, BOTH, T)["steam"]["id"], 7)

    def test_fragment_needs_publisher(self):
        pages = {"/capes/": mc_html("Capes", pub="Daedalic Entertainment")}
        self.assertNotIn("score", R.update(game("正義英雄 Capes", publisher="Other"), None, {}, look(mc=pages), BOTH, T)["mc"])
        self.assertIn("score", R.update(game("正義英雄 Capes", publisher="Daedalic"), None, {}, look(mc=pages), BOTH, T)["mc"])

    def test_failure_keeps_old(self):
        old = {"steam": {"id": 1, "name": "Celeste", "score": 90.0, "n": 99, "checked": "2026-01-01"},
               "mc": {"slug": "celeste", "score": 92, "n": 37, "checked": "2026-01-01"}}
        lk = look({"storesearch": R.Unavailable()}, {"celeste": R.Unavailable()})
        self.assertEqual(R.update(game(), old, {}, lk, BOTH, T), old)

    def test_steam_down_does_not_record_mc_miss(self):
        self.assertEqual(R.update(game("蔚藍山"), None, {}, look({"storesearch": R.Unavailable()}), BOTH, T), {})

    def test_mc_redesign_is_failure(self):
        self.assertNotIn("mc", R.update(game(), None, {}, look(mc={"celeste": "<html>new</html>"}), BOTH, T))

    def test_override(self):
        lk = look({"/app/9/": steam_html("Other")}, {"/other/": mc_html("Other")})
        r = R.update(game(), None, {"steam": 9, "mc": "other"}, lk, BOTH, T)
        self.assertEqual((r["steam"]["id"], r["mc"]["slug"]), (9, "other"))


class Schedule(unittest.TestCase):
    def rec(self, day, score=None):
        r = {"checked": day, **({"score": score, "id": 1, "slug": "x"} if score else {})}
        return {"steam": r, "mc": r}

    def test_due(self):
        self.assertEqual(R.due_sources(None, {}, T), BOTH)
        self.assertEqual(R.due_sources(self.rec("2026-11-25", 90), {}, T), [])       # 29 天
        self.assertEqual(R.due_sources(self.rec("2026-11-24", 90), {}, T), BOTH)     # 30 天
        self.assertEqual(R.due_sources(self.rec("2026-11-24"), {}, T), [])
        self.assertEqual(R.due_sources(self.rec("2026-10-25"), {}, T), BOTH)         # 60 天
        self.assertEqual(R.due_sources(self.rec(T, 90), {"mc": "y"}, T), ["mc"])

    def test_order(self):
        ds = [game(id=i) for i in "abcde"] + [game("X DLC", id="f")]
        cache = {"HK:a": self.rec("2026-02-01", 90), "HK:b": self.rec("2026-01-01", 90), "HK:c": self.rec(T, 90)}
        got = [k for k, *_ in R.plan(ds, cache, {"HK:zz": {"skip": True}}, T, lambda d: ord(d["id"]))]
        self.assertEqual(got, ["HK:e", "HK:d", "HK:b", "HK:a"])
        self.assertNotIn("HK:e", [k for k, *_ in R.plan(ds, cache, {"HK:e": {"skip": True}}, T, lambda d: 0)])

    def test_shared_page_requested_once(self):
        lk = look({"storesearch": search((7, "Celeste")), "/app/7/": steam_html()}, {"/celeste/": mc_html()})
        cache = {}
        R.run([game(id="1"), game(region="JP", id="2")], cache, {}, T, lk, time.monotonic() + 9, lambda d: 0)
        self.assertEqual(len(cache), 2)
        self.assertEqual(len(lk.mc.urls), 1)
        self.assertEqual(sum("/app/7/" in u for u in lk.steam.urls), 1)

    def test_skip_clears_cached(self):
        cache = {"HK:1": self.rec(T, 90)}
        R.run([game()], cache, {"HK:1": {"skip": True}}, T, look(), time.monotonic() + 9, lambda d: 0)
        self.assertEqual(cache, {})

    def test_deadline(self):
        cache = {}
        R.run([game()], cache, {}, T, look(), time.monotonic() - 1, lambda d: 0)
        self.assertEqual(cache, {})

    def test_self_check_disables_changed_site(self):
        lk = look({"/app/504230/": steam_html()}, {"celeste": "<html>new</html>"})
        with mock.patch("builtins.print"):
            R.self_check(lk)
        self.assertEqual((lk.steam.off, lk.mc.off), (False, True))


class Net(unittest.TestCase):
    def test_breaker(self):
        s = R.Site("X", 0)
        with mock.patch("urllib.request.urlopen", side_effect=TimeoutError()) as u, mock.patch("builtins.print"):
            for _ in range(R.MAX_FAILS + 5):
                with self.assertRaises(R.Unavailable):
                    s.get("https://x")
        self.assertEqual(u.call_count, R.MAX_FAILS)

    def test_404_is_answer(self):
        s = R.Site("X", 0)
        e = R.urllib.error.HTTPError("u", 404, "", {}, None)
        with mock.patch("urllib.request.urlopen", side_effect=e):
            self.assertIsNone(s.get("https://x"))


if __name__ == "__main__":
    unittest.main()
