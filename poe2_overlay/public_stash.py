"""Import an exported public sale-tab snapshot. No account or trade requests."""
import csv
from dataclasses import dataclass
from pathlib import Path
import re
import unicodedata

from .holdings import Holdings


def key(value):
    return "".join(ch for ch in unicodedata.normalize("NFKC", value).casefold()
                   if ch.isalnum())


def _column(headers, labels):
    for label in labels:
        if key(label) in headers:
            return headers[key(label)]
    raise ValueError("缺少欄位：" + " / ".join(labels))


@dataclass(frozen=True)
class PublicRow:
    tab: str
    item: str
    quantity: int | None


def load_public_csv(path: Path) -> list[PublicRow]:
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        headers = {key(h): h for h in reader.fieldnames or () if h}
        tab = _column(headers, ("tab", "stash tab", "tab name", "stash tab name", "分頁", "倉庫分頁"))
        item = _column(headers, ("item id", "item name", "name", "item", "物品名稱", "物品"))
        qty = _column(headers, ("quantity", "qty", "stack size", "count", "數量"))
        result = []
        for row in reader:
            tab_name, label = ((row.get(k) or "").strip() for k in (tab, item))
            if not tab_name or not label:
                continue
            amount = unicodedata.normalize("NFKC", (row.get(qty) or "").strip())
            if re.fullmatch(r"\d{1,9}|\d{1,3}(?:,\d{3}){1,2}", amount):
                quantity = int(amount.replace(",", ""))
            else:
                quantity = None
            result.append(PublicRow(tab_name, label, quantity))
    if not result:
        raise ValueError("找不到有名稱的分頁與道具")
    return result


def from_tab(rows, tab, league, unit, market_item_ids):
    ids = set(market_item_ids)
    normalized = {}
    for item in ids:
        normalized.setdefault(key(item), set()).add(item)
    amounts, skipped = {}, set()
    for row in rows:
        if row.tab != tab:
            continue
        exact = row.item
        candidates = normalized.get(key(exact), set())
        matched = exact if exact in ids else next(iter(candidates)) if len(candidates) == 1 else None
        if not matched or row.quantity is None:
            skipped.add(row.item)
            continue
        if matched == unit:
            # Listed base currency is stock, not confirmation of spendable cash.
            continue
        if row.quantity > 0:
            amounts[matched] = (amounts.get(matched, (0, 0))[0] + row.quantity, 0)
    return Holdings(league, unit, amounts), sorted(skipped)
