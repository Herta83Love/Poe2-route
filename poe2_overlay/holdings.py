"""Read a local stash snapshot and suggest one bounded, hypothetical rotation."""
import csv
import math
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

from .market import MIN_VOLUME

FIELDS = ("league", "unit", "item", "quantity", "keep")
DISCOUNT = Decimal("0.05")
CAP = Decimal("0.25")
MAX_SELL_LINES = 2


@dataclass(frozen=True)
class Holdings:
    league: str
    unit: str
    items: dict[str, tuple[int, int]]


def load_holdings(path: Path) -> Holdings:
    data = {}
    scope = None
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        if not set(FIELDS).issubset(reader.fieldnames or ()):
            raise ValueError("倉庫 CSV 欄位不全，請參考 MARKET.md")
        for row in reader:
            try:
                league, unit, item = (row[k].strip() for k in FIELDS[:3])
                qty, keep = (int(row[k]) for k in FIELDS[3:])
                if not league or not unit or not item or not (0 <= keep <= qty <= 10**9):
                    raise ValueError()
                if scope and scope != (league, unit):
                    raise ValueError()
            except (AttributeError, KeyError, TypeError, ValueError) as exc:
                raise ValueError(f"倉庫 CSV 第 {reader.line_num} 行不符格式或混合賽季／幣別") from exc
            scope = league, unit
            old_qty, old_keep = data.get(item, (0, 0))
            data[item] = (old_qty + qty, old_keep + keep)
    if scope is None:
        raise ValueError("倉庫 CSV 沒有資料")
    return Holdings(*scope, data)


def suggest(market, stash, now):
    """Conservative illustration; all prices and balances remain on-device."""
    cash, reserve = stash.items.get(stash.unit, (0, 0))
    quotes = {q.item: q for q in market.latest(now)
              if (q.league, q.unit) == (stash.league, stash.unit)
              and q.item != stash.unit and now-q.observed <= timedelta(hours=2)}
    if not quotes:
        return "持倉建議：沒有同賽季、同幣別的新鮮報價。"
    known = Decimal(cash)
    sells, buys = [], []
    skipped = 0
    for item, (qty, keep) in stash.items.items():
        if item == stash.unit:
            continue
        q = quotes.get(item)
        if not q or q.volume < MIN_VOLUME:
            skipped += qty > 0
            continue
        p = Decimal(str(q.price))
        known += p * qty
        action, n, hits, move = market.signal(q)
        if qty > keep and action.startswith("偏高"):
            sells.append((item, qty - keep, p * (1 - DISCOUNT), move, hits, n))
    for item, q in quotes.items():
        action, n, hits, move = market.signal(q)
        if q.volume >= MIN_VOLUME and action.startswith("偏低"):
            buys.append((item, Decimal(str(q.price)), move, hits, n))
    sells.sort(key=lambda s: (s[3], -(s[1]*s[2]), s[0]))
    buys.sort(key=lambda b: (-b[2], -b[3]/b[4], b[0]))
    cap = known * CAP
    out = [f"持倉建議：{stash.league}｜{stash.unit}",
           f"現金 {cash}，保留至少 {reserve}；單項最多約占已估值持倉 25%。"]
    if skipped:
        out.append(f"{skipped} 項持倉因報價缺失或流動性不足，不列入賣出或估值。")
    for item, price, move, hits, n in buys:
        qty = stash.items.get(item, (0, 0))[0]
        entry = price * (1 + DISCOUNT)
        room = int(max(Decimal(0), cap - qty*price) // entry)
        if room <= 0:
            continue
        max_outlay = room * entry
        budget = Decimal(cash-reserve)
        sale = []
        for s_item, free, net, *_ in sells[:MAX_SELL_LINES]:
            if budget >= max_outlay or net <= 0:
                break
            # Never sell more than what can be used for this rotation.
            take = min(free, max(0, math.ceil((max_outlay-budget) / net)))
            if take:
                sale.append((s_item, take, net))
                budget += take * net
        take = min(room, int(budget // entry))
        if take <= 0:
            continue
        cost = take * entry
        if sale:
            # A cash-only plan may buy the same amount; then avoid needless sales.
            cash_qty = int(Decimal(max(0, cash-reserve)) // entry)
            if min(room, cash_qty) >= take:
                sale = []
                budget = Decimal(max(0, cash-reserve))
        for i in range(len(sale)-1, -1, -1):
            label, sold, net = sale[i]
            excess = min(sold, int((budget-cost) // net))
            budget -= excess * net
            sale[i] = (label, sold-excess, net)
        sale = [(label, sold) for label, sold, _ in sale if sold]
        if sale:
            out.append("先確認能成交，再賣 " + "、".join(f"{x} ×{y}" for x,y in sale) + "。")
        out.append(f"{'加倉' if qty else '新買'} {item} ×{take}；估計支出 {cost:.2f} {stash.unit}。")
        out.append(f"換倉後約留 {budget - cost + reserve:.2f} {stash.unit}；"
                   f"歷史上漲訊號 {hits}/{n} 季，兩日變化中位數 {move:+.1%}。")
        return "\n".join(out)
    if sells:
        item, qty, _, _, hits, n = sells[0]
        out.append(f"{item} 有偏高訊號（{hits}/{n} 季）；最多可賣 {qty}，"
                   "但目前沒有符合預算及風險限制的買入組合，可先保留通貨。")
    else:
        out.append("目前沒有同時符合歷史訊號、價格與預算的換倉建議。")
    return "\n".join(out)
