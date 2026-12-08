import unittest
from datetime import datetime, timedelta, timezone

from poe2_overlay.market import COST, Market, Quote
from tools.collect_market import rows_for


class MarketTests(unittest.TestCase):
    def fixture(self, current=90, direction=1):
        base = datetime(2025, 1, 1, tzinfo=timezone.utc)
        quotes = []
        for i in range(5):
            start = base + timedelta(days=i * 30)
            entry = current if i == 4 else (90 if direction > 0 else 110)
            future = entry * (1.25 if direction > 0 else .75)
            for day, price in [(1, 100), (2, 100), (3, 100), (4, entry), (6, future)]:
                quotes.append(Quote(f"L{i}", start, day, "item", "chaos", price, 100,
                                    start + timedelta(days=day-1)))
        return quotes

    def test_alerts_and_holdout(self):
        for current, direction, side in [(88, 1, "偏低・留意買入"), (115, -1, "偏高・留意賣出")]:
            quotes = self.fixture(current, direction)
            m = Market(quotes)
            self.assertEqual(m.signal(quotes[-2])[:3], (side, 4, 4))
            self.assertEqual(m.backtest("L4")[side][:2], (1, 1))
            self.assertAlmostEqual(m.backtest("L4")[side][2], .25 - COST)
            self.assertEqual(m.signal(quotes[3])[0], "樣本或成交金額不足")

    def test_no_target_league_leak_and_currency_mismatch(self):
        quotes = self.fixture()
        m = Market(quotes)
        self.assertEqual(m.signal(quotes[-2])[1], 4)
        replaced = Quote(**(vars(quotes[-2]) | {"unit": "divine"}))
        self.assertEqual(m.signal(replaced)[0], "樣本或成交金額不足")

    def test_collector_expected_schema(self):
        now = datetime.now(timezone.utc)
        payload = {"core": {"primary": "chaos"}, "lines": [
            {"id": "orb", "primaryValue": 1.4, "volumePrimaryValue": 200}]}
        row, = rows_for(payload, "L", now - timedelta(days=3), now)
        q = Quote.read(row)
        self.assertEqual((q.day, q.price, q.unit), (4, 1.4, "chaos"))
