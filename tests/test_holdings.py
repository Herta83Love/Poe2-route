import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from poe2_overlay.holdings import Holdings, load_holdings, suggest
from poe2_overlay.market import Quote


class FakeMarket:
    def __init__(self, now, stale=False, mismatch=False):
        t = now - timedelta(hours=3) if stale else now
        self.quotes = [
            Quote("other" if mismatch else "L", now, 1, i, "coin", p, 200, t)
            for i,p in [("A", 4), ("B", 2), ("C", 3.5), ("F", 5)]]

    def latest(self, now):
        return self.quotes

    def signal(self, quote):
        if quote.item in ("A", "F"):
            return "偏低・留意買入", 4, 4, .25
        return "偏高・留意賣出", 4, 4, (-.30 if quote.item == "B" else -.25)


class HoldingsTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime.now(timezone.utc)
        self.stash = Holdings("L", "coin", {"coin": (10, 10), "A": (1, 0),
                                           "B": (3, 2), "C": (10, 4)})

    def test_protects_reserve_and_proposes_rotation(self):
        result = suggest(FakeMarket(self.now), self.stash, self.now)
        self.assertIn("賣 B ×1、C ×2", result)
        self.assertIn("加倉 A ×2", result)
        self.assertIn("留 10.15", result)

    def test_never_invents_reserve_shortfall(self):
        empty = Holdings('L', 'coin', {'coin': (8, 8), 'A': (100, 100)})
        self.assertNotIn('估計支出', suggest(FakeMarket(self.now), empty, self.now))

    def test_stale_or_wrong_league(self):
        for m in (FakeMarket(self.now, stale=True), FakeMarket(self.now, mismatch=True)):
            self.assertIn("沒有同賽季", suggest(m, self.stash, self.now))

    def test_import_protects_quantities(self):
        with TemporaryDirectory() as d:
            p = Path(d)/"holdings.csv"
            p.write_text("league,unit,item,quantity,keep\nL,coin,B,10,1\nL,coin,B,6,2\n")
            self.assertEqual(load_holdings(p).items["B"], (16, 3))
            with p.open("a") as f:
                f.write("other,coin,B,4,2\n")
            with self.assertRaises(ValueError):
                load_holdings(p)
