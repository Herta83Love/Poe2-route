"""Local market signals. No game input and no network in the overlay."""
from __future__ import annotations

import csv
import math
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from statistics import median

FIELDS = ("league", "start_utc", "day", "item", "unit", "price", "volume", "observed_utc")
WINDOW = 5
HORIZON = 2
MIN_SEASONS = 3
MIN_VOLUME = 50.0
COST = 0.05   # Estimated round-trip haircut, not a game fee.
MOVE = 0.10   # Minimum net change for the historical vote.


def utc(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("時間必須包含時區（例如 Z）")
    return parsed.astimezone(timezone.utc)


@dataclass(frozen=True)
class Quote:
    league: str
    start: datetime
    day: int
    item: str
    unit: str
    price: float
    volume: float
    observed: datetime

    @classmethod
    def read(cls, row):
        q = cls(row["league"].strip(), utc(row["start_utc"]), int(row["day"]),
                row["item"].strip(), row["unit"].strip(), float(row["price"]),
                float(row["volume"]), utc(row["observed_utc"]))
        if (not q.league or not q.item or not q.unit or q.day < 1
                or q.day != (q.observed - q.start).days + 1
                or not math.isfinite(q.price) or q.price <= 0
                or not math.isfinite(q.volume) or q.volume < 0):
            raise ValueError("賽季日、價格或成交金額不合法")
        return q


def load_csv(path: Path) -> list[Quote]:
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        if not set(FIELDS).issubset(reader.fieldnames or []):
            raise ValueError("CSV 欄位不全，請參考 MARKET.md")
        result = []
        for row in reader:
            try:
                result.append(Quote.read(row))
            except (TypeError, ValueError, KeyError) as exc:
                raise ValueError(f"CSV 第 {reader.line_num} 行：{exc}") from exc
        return result


class Market:
    def __init__(self, quotes: list[Quote]):
        self.prices = {}
        self.starts = {}
        for q in quotes:
            if self.starts.setdefault(q.league, q.start) != q.start:
                raise ValueError(f"賽季開門時間不一致：{q.league}")
            key = (q.league, q.item, q.unit, q.day)
            prior = self.prices.get(key)
            if prior is None or prior.observed < q.observed:
                self.prices[key] = q

    def get(self, q: Quote, league: str, day: int) -> Quote | None:
        return self.prices.get((league, q.item, q.unit, day))

    def ratio(self, q: Quote) -> float | None:
        previous = [self.get(q, q.league, d) for d in range(max(1, q.day - WINDOW), q.day)]
        prices = [p.price for p in previous if p and p.volume >= MIN_VOLUME]
        return q.price / median(prices) if len(prices) >= 3 else None

    def historical(self, q):
        ratios, returns = [], []
        for league, start in self.starts.items():
            if start >= q.start:
                continue
            entry = self.get(q, league, q.day)
            exit_ = self.get(q, league, q.day + HORIZON)
            if not entry or not exit_ or exit_.observed >= q.observed:
                continue
            if min(entry.volume, exit_.volume) < MIN_VOLUME:
                continue
            ratio = self.ratio(entry)
            if ratio is not None:
                ratios.append(ratio)
                returns.append(exit_.price / entry.price - 1.0)
        return ratios, returns

    def signal(self, q):
        ratio = self.ratio(q) if q.volume >= MIN_VOLUME else None
        ratios, returns = self.historical(q)
        n = len(returns)
        if ratio is None or n < MIN_SEASONS:
            return "樣本或成交金額不足", n, 0, None
        midpoint = median(returns)
        up = sum(r >= MOVE + COST for r in returns)
        down = sum(r <= -MOVE - COST for r in returns)
        if ratio <= min(0.95, median(ratios)) and midpoint >= MOVE + COST and up * 4 >= n * 3:
            return "偏低・留意買入", n, up, midpoint
        if ratio >= max(1.05, median(ratios)) and midpoint <= -MOVE - COST and down * 4 >= n * 3:
            return "偏高・留意賣出", n, down, midpoint
        return "觀望", n, 0, midpoint

    def latest(self, now=None):
        now = now or datetime.now(timezone.utc)
        latest = {}
        for q in self.prices.values():
            if q.observed <= now:
                key = (q.league, q.item, q.unit)
                if key not in latest or latest[key].observed < q.observed:
                    latest[key] = q
        return sorted(latest.values(), key=lambda q: (-q.start.timestamp(), q.item, q.unit))

    def backtest(self, league):
        """Chronological holdout: evaluate only a named league, never train on it."""
        if league not in self.starts:
            raise ValueError(f"未知賽季：{league}")
        games = {"偏低・留意買入": [], "偏高・留意賣出": []}
        for q in self.prices.values():
            if q.league != league:
                continue
            side, *_ = self.signal(q)
            exit_ = self.get(q, league, q.day + HORIZON)
            if side in games and exit_ and exit_.volume >= MIN_VOLUME:
                direction = 1 if side == "偏低・留意買入" else -1
                games[side].append(direction * (exit_.price / q.price - 1.0) - COST)
        return {k: (len(v), sum(x >= MOVE for x in v), median(v) if v else None)
                for k, v in games.items()}


def main():
    import argparse
    parser = argparse.ArgumentParser(description="PoE 2 市場歷史訊號回測")
    parser.add_argument("csv", type=Path)
    parser.add_argument("--holdout", required=True, help="整季保留，不能用來調參")
    args = parser.parse_args()
    for side, (total, hits, mid) in Market(load_csv(args.csv)).backtest(args.holdout).items():
        print(f"{side}: {hits}/{total}；方向調整後變動中位數："
              + (f"{mid:+.1%}" if mid is not None else "—"))


if __name__ == "__main__":
    main()
