"""Opt-in single-machine collector; the packaged overlay never calls poe.ninja."""
import argparse
import csv
import json
import os
from pathlib import Path
import sys
import tempfile
import time
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from poe2_overlay.market import FIELDS, Quote, load_csv, utc

API = "https://poe.ninja/poe2/api/economy/exchange/current/overview"
MAX_BYTES = 4 * 1024 * 1024


def rows_for(data, league, start, now):
    if now < start:
        raise ValueError("賽季尚未開始")
    unit = data["core"]["primary"]
    if not isinstance(unit, str) or not unit:
        raise ValueError("基準幣別無效")
    day = (now - start).days + 1
    for item in data["lines"]:
        row = dict(league=league, start_utc=start.isoformat(), day=day, item=item["id"],
                   unit=unit, price=item["primaryValue"], volume=item["volumePrimaryValue"],
                   observed_utc=now.isoformat())
        try:
            Quote.read(row)
        except (ValueError, TypeError, AttributeError):
            continue
        yield row


def merge(path, rows):
    # Validate the existing file, then replace atomically. Use only one writer.
    existing = load_csv(path) if path.exists() else []
    merged = {(q.league, q.item, q.unit, q.day):
              dict(league=q.league, start_utc=q.start.isoformat(), day=q.day, item=q.item,
                   unit=q.unit, price=q.price, volume=q.volume, observed_utc=q.observed.isoformat())
              for q in existing}
    for row in rows:
        key = tuple(row[k] for k in ("league", "item", "unit", "day"))
        if key in merged:
            previous = merged[key]
            if utc(previous["start_utc"]) != utc(row["start_utc"]):
                raise ValueError("開季時間與既有檔案不符")
            if utc(previous["observed_utc"]) >= utc(row["observed_utc"]):
                continue
        merged[key] = row
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, encoding="utf-8",
                                     newline="", delete=False) as file:
        tmp = Path(file.name)
        try:
            w = csv.DictWriter(file, fieldnames=FIELDS)
            w.writeheader()
            w.writerows(merged.values())
            file.close()
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)


def main():
    p = argparse.ArgumentParser(description="唯讀抓取 PoE 2 通貨行情，寫入本機 CSV")
    p.add_argument("--league", required=True, help="poe.ninja 已公開的賽季 ID")
    p.add_argument("--start", required=True, type=utc, help="賽季開始時間，含時區")
    p.add_argument("--contact", required=True, help="提供給 poe.ninja 的聯絡方式，會放在 User-Agent")
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--once", action="store_true")
    args = p.parse_args()
    url = API + "?" + urlencode({"league": args.league, "type": "Currency"})
    headers = {"User-Agent": f"Poe2-route market collector/0.1 ({args.contact})",
               "Accept": "application/json"}
    backoff = 3600
    while True:
        delay = 3600
        try:
            with urlopen(Request(url, headers=headers), timeout=20) as r:
                raw = r.read(MAX_BYTES + 1)
                if len(raw) > MAX_BYTES:
                    raise ValueError("行情回應超過大小限制")
                rows = list(rows_for(json.loads(raw), args.league, args.start, datetime.now(timezone.utc)))
                if not rows:
                    raise ValueError("無可用行情")
                merge(args.output, rows)
                if r.headers.get("ETag"):
                    headers["If-None-Match"] = r.headers["ETag"]
                print(f"已更新 {len(rows)} 項通貨", flush=True)
            backoff = 3600
        except HTTPError as exc:
            if exc.code != 304:
                if args.once or 400 <= exc.code < 500 and exc.code != 429:
                    p.exit(1, f"行情服務回應 HTTP {exc.code}\n")
                retry_after = exc.headers.get("Retry-After", "")
                delay = max(backoff, int(retry_after) if retry_after.isdigit() else backoff)
                backoff = min(backoff * 2, 86400)
        except (OSError, URLError, KeyError, TypeError, ValueError) as exc:
            if args.once:
                p.exit(1, f"無法更新行情：{exc}\n")
            print(f"無法更新行情：{exc}（保留舊資料）", file=sys.stderr, flush=True)
            delay, backoff = backoff, min(backoff * 2, 86400)
        if args.once:
            return
        time.sleep(delay)


if __name__ == "__main__":
    main()
