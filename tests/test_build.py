import contextlib, io, json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import build as B


def mc(score, n=20):
    return {"mc": {"slug": "x", "score": score, "n": n}}


def steam(score, n=500):
    return {"steam": {"id": 7, "name": "X", "score": score, "n": n, "level": 8}}


def deal(id="1", title="Game", pct=80, regular=300.0, region="HK", **kw):
    cny = round(regular * (100 - pct) / 100, 1)
    return {"region": region, "id": id, "title": title, "regular": regular, "sale": cny, "pct": pct, "cny": cny,
            "cny_regular": regular, "publisher": "Nintendo", "is_low": False, "end": "2026-12-30", **kw}


class Score(unittest.TestCase):
    def test_weights(self):
        self.assertEqual(B.combine(90, 50), 74)
        self.assertEqual(B.combine(70, 90), 78)

    def test_bad_rating_cap(self):
        self.assertEqual(B.combine(59, 100), 40)
        self.assertEqual(B.combine(59.9, 100), 40)
        self.assertEqual(B.combine(60, 100), 76)
        self.assertLess(B.combine(20, 20), 40)

    def test_unrated_cap(self):
        d = deal(pct=90, regular=500.0)
        self.assertGreater(B.deal_score(d, 0), 65)
        self.assertEqual(B.score(d, 0), 65)
        self.assertEqual(B.score(deal(regular=39.0), 0), 0)

    def test_value_range(self):
        self.assertEqual(B.value(deal(pct=100, regular=5000.0, is_low=True), 14), 100)
        self.assertEqual(B.value(deal(pct=0, regular=10.0), 0), 0)
        d = deal(is_low=True)
        self.assertEqual(B.value(d, 13), B.value(deal(), 13))
        self.assertGreater(B.value(d, 14), B.value(d, 13))

    def test_min_reviews_and_priority(self):
        self.assertIsNone(B.web_rating(None))
        self.assertIsNone(B.web_rating({"mc": {"checked": "x"}, "steam": {"checked": "x"}}))
        self.assertIsNone(B.web_rating(mc(90, 3)))
        self.assertEqual(B.web_rating(mc(90, 4))[:2], (90, "mc"))
        self.assertIsNone(B.web_rating(steam(90, 49)))
        self.assertEqual(B.web_rating(steam(90, 50)), (90, "steam", 50, "7", 8))
        self.assertEqual(B.web_rating({**mc(70), **steam(95)})[1], "mc")
        self.assertEqual(B.web_rating({**mc(70, 3), **steam(95)})[1], "steam")


class Build(unittest.TestCase):
    def build(self, deals, ratings=None):
        """在临时目录跑完整的 main()，返回 data.json。"""
        old = B.D, B.SITE
        with tempfile.TemporaryDirectory() as t:
            def put(name, text):
                with open(os.path.join(t, name), "w", encoding="utf-8") as f:
                    f.write(text)
            put("deals.json", json.dumps({"updated": "2026-12-24 08:47", "fx": {"MYR_PER_CNY": 0.6}, "deals": deals}))
            put("history.json", "{}")
            if ratings is not None:
                put("ratings.json", ratings if isinstance(ratings, str) else json.dumps(ratings))
            B.D, B.SITE = t, os.path.join(t, "site")
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    B.main()
                with open(os.path.join(t, "site", "data.json"), encoding="utf-8") as f:
                    return json.load(f)
            finally:
                B.D, B.SITE = old

    def test_columns(self):
        out = self.build([deal("1", "A"), deal("2", "B")], {"HK:1": steam(97.4)})
        self.assertEqual(out["cols"][:16], ["region", "id", "title", "regular", "sale", "pct", "cny", "end", "publisher",
                                            "genre", "hard", "low", "score", "url", "orig", "img"])
        self.assertEqual(out["cols"][16:], ["web", "web_src", "web_n", "web_ref", "web_level"])
        self.assertTrue(all(len(r) == len(out["cols"]) for r in out["rows"]))
        rows = {r[1]: r for r in out["rows"]}
        self.assertEqual(rows["1"][16:], [97, "steam", 500, "7", 8])
        self.assertEqual(rows["2"][16:], [None, "", 0, "", 0])

    def test_picks_need_good_rating(self):
        ds = [deal(str(i), f"G{i}") for i in range(5)]
        out = self.build(ds, {"HK:0": mc(75), "HK:1": mc(74), "HK:2": steam(74.9), "HK:3": steam(80)})
        self.assertEqual({i["id"] for i in out["picks"]["items"]}, {"0", "3"})
        self.assertIn("Steam 好评率 80%", next(i["reason"] for i in out["picks"]["items"] if i["id"] == "3"))

    def test_picks_merge_regions(self):
        ds = [deal("1", "女神異聞錄５"), deal("2", "ペルソナ５", region="JP", pct=75)]
        items = self.build(ds, {"HK:1": mc(95), "JP:2": mc(95)})["picks"]["items"]
        self.assertEqual([i["id"] for i in items], ["1"])
        self.assertIn("日区", items[0]["alt"])

    def test_missing_or_broken_ratings(self):
        for bad in (None, "{broken", "[]"):
            out = self.build([deal()], bad)
            self.assertEqual((len(out["rows"]), out["picks"]["items"]), (1, []))


if __name__ == "__main__":
    unittest.main()
