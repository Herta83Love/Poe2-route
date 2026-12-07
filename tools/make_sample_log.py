"""Generate synthetic Client.txt files that walk the route, for replay demos and tests.

    python tools/make_sample_log.py            # writes samples/*.log
"""

from __future__ import annotations

import json
import os
import random
import sys
from datetime import datetime, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from poe2_overlay import data as guide_data  # noqa: E402

PID = 7048


class Writer:
    def __init__(self, start: datetime, seed: int):
        self.t = start
        self.ms = 18_000_000
        self.rng = random.Random(seed)
        self.lines: list[str] = []

    def emit(self, level: str, msg: str, dt: float = 0.0) -> None:
        self.t += timedelta(seconds=dt)
        self.ms += int(dt * 1000) + self.rng.randint(1, 40)
        tag = f"{self.rng.getrandbits(32):08x}"
        self.lines.append(f"{self.t:%Y/%m/%d %H:%M:%S} {self.ms} {tag} [{level} Client {PID}] {msg}")

    def enter(self, area_id: str, area_level: int, name: str, entered_fmt: str, dt: float) -> None:
        self.emit("DEBUG", "Got Instance Details from login server", dt)
        self.emit("INFO", f"Connecting to instance server at 185.41.141.{self.rng.randint(2, 250)}:6112")
        self.emit("DEBUG", f"Connect time to instance server was {self.rng.randint(20, 90)}ms")
        self.emit("DEBUG", f"Client-Safe Instance ID = {self.rng.randint(10**8, 4 * 10**9)}")
        self.emit("DEBUG", f'Generating level {area_level} area "{area_id}" with seed {self.rng.randint(1, 4 * 10**9)}')
        self.emit("INFO", f"Tile hash: {self.rng.randint(10**8, 4 * 10**9)}")
        self.emit("INFO", "[SCENE] Set Source [(null)]")
        self.emit("INFO", f"[SCENE] Set Source [{name}]")
        self.emit("INFO", f"[LOADING SCREEN] ({name}) Duration = {self.rng.uniform(1, 4):.2f} s", 1)
        self.emit("INFO", entered_fmt.format(name=name))


def build(lang: str, entered_fmt: str, char: str, cls: str, max_act: int, seed: int) -> list[str]:
    gd = guide_data.load()
    with open(os.path.join(guide_data.DATA_DIR, "zones.json"), encoding="utf-8") as f:
        raw_ids = {k.upper(): k for k in json.load(f)["zones"]}
    w = Writer(datetime(2026, 12, 7, 20, 0, 0), seed)
    w.emit("INFO", "***** LOG FILE OPENING *****")
    w.emit("INFO", "[HTTP2] User agent: PoE poe2_production Windows x64")
    char_level = 1
    for i, step in enumerate(gd.steps):
        if step.act > max_act:
            break
        zone = gd.zones[step.area]
        lvl = zone.level or {1: 15, 2: 32, 3: 44, 4: 53}.get(step.act, 64)
        w.enter(raw_ids[step.area], lvl, zone.name(lang), entered_fmt, dt=w.rng.randint(60, 240))
        if i == 3:
            w.emit("INFO", ": Kalandra has joined the area.", 20)
            w.emit("INFO", ": Kalandra (Witch) is now level 9", 15)
        if not zone.town and char_level < 40:
            char_level += 1
            w.emit("INFO", f": {char} ({cls}) is now level {char_level}", w.rng.randint(30, 120))
            w.emit("INFO", "#Global chat: hello exiles", 5)
        if step.id == "a1-05":
            # unplanned trip to town to sell; must not skip route steps
            town = gd.zones["G1_TOWN"]
            w.enter("G1_town", 15, town.name(lang), entered_fmt, dt=90)
            w.enter("G1_4", 4, zone.name(lang), entered_fmt, dt=40)
        if step.id == "a3-18":
            # optional side zone that is not a route step
            vault = gd.zones["G3_9"]
            w.enter("G3_9", vault.level, vault.name(lang), entered_fmt, dt=60)
            w.enter("G3_town", 44, zone.name(lang), entered_fmt, dt=200)
    return w.lines


def main() -> None:
    out = os.path.join(ROOT, "samples")
    os.makedirs(out, exist_ok=True)
    variants = {
        "campaign-en.log": build("en", ": You have entered {name}.", "Jackie", "Monk", 99, 1),
        "campaign-zh-tw.log": build("zh-TW", ": 你已進入：{name}。", "Jackie", "武僧", 99, 2),
    }
    for fn, lines in variants.items():
        with open(os.path.join(out, fn), "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(lines) + "\n")
        print(f"wrote samples/{fn} ({len(lines)} lines)")


if __name__ == "__main__":
    main()
