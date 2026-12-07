"""Load and validate guide data (zones, route steps, class layers)."""

from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass, field
from typing import Optional


def _default_data_dir() -> str:
    if getattr(sys, "frozen", False):
        # A data folder next to the exe overrides the bundled copy, so route edits need no rebuild.
        beside = os.path.join(os.path.dirname(sys.executable), "data")
        if os.path.isfile(os.path.join(beside, "route.json")):
            return beside
        return os.path.join(getattr(sys, "_MEIPASS", os.path.dirname(sys.executable)), "data")
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")


DATA_DIR = _default_data_dir()


@dataclass
class Zone:
    id: str
    act: int
    names: dict[str, str]
    town: bool = False
    level: Optional[int] = None
    hints: list[str] = field(default_factory=list)
    npcs: list[str] = field(default_factory=list)

    def name(self, lang: str) -> str:
        return self.names.get(lang) or self.names.get("en") or self.id


@dataclass
class Step:
    id: str
    act: int
    area: str
    title: str
    tasks: list[str]
    optional: list[str] = field(default_factory=list)
    next: Optional[str] = None
    note: Optional[str] = None


@dataclass
class ClassLayer:
    id: str
    names: dict[str, str]
    build: str
    sources: list[str]
    game_version: str
    tips: dict[str, list[str]]  # keys: step id, or "area:<AREA_ID>"

    def tips_for(self, step: Optional[Step], area_id: Optional[str]) -> list[str]:
        out: list[str] = []
        if step is not None:
            out += self.tips.get(step.id, [])
        if area_id:
            out += self.tips.get(f"area:{normalize_area_id(area_id)}", [])
        return out


def normalize_area_id(area_id: str) -> str:
    return area_id.strip().upper()


@dataclass
class GuideData:
    version: str
    game_version: str
    zones: dict[str, Zone]
    steps: list[Step]
    classes: dict[str, ClassLayer]
    name_index: dict[str, str]
    acts: dict[int, str] = field(default_factory=dict)

    def act_label(self, act: Optional[int]) -> str:
        if act is None:
            return ""
        return self.acts.get(act, f"第 {act} 章")

    def zone(self, area_id: Optional[str]) -> Optional[Zone]:
        if not area_id:
            return None
        return self.zones.get(normalize_area_id(area_id))

    def area_id_for_name(self, name: str) -> Optional[str]:
        return self.name_index.get(_norm_name(name))


def _norm_name(name: str) -> str:
    n = name.strip().lower()
    if n.startswith("the "):
        n = n[4:]
    return n


def load(data_dir: str = DATA_DIR) -> GuideData:
    with open(os.path.join(data_dir, "zones.json"), encoding="utf-8") as f:
        zj = json.load(f)
    with open(os.path.join(data_dir, "route.json"), encoding="utf-8") as f:
        rj = json.load(f)

    zones: dict[str, Zone] = {}
    for zid, z in zj["zones"].items():
        zid = normalize_area_id(zid)
        zones[zid] = Zone(id=zid, act=z["act"], names=z["name"], town=z.get("town", False),
                          level=z.get("level"), hints=z.get("hints", []), npcs=z.get("npcs", []))

    # Several areas share a display name (e.g. both Halani Gates variants); the first
    # listed wins, which is why the name fallback is only used without an area ID.
    name_index: dict[str, str] = {}
    for zid, z in zj["zones"].items():
        for n in list(z["name"].values()) + z.get("aliases", []):
            name_index.setdefault(_norm_name(n), normalize_area_id(zid))

    steps = [Step(id=s["id"], act=s["act"], area=normalize_area_id(s["area"]), title=s["title"],
                  tasks=s.get("tasks", []), optional=s.get("optional", []),
                  next=normalize_area_id(s["next"]) if s.get("next") else None, note=s.get("note"))
             for s in rj["steps"]]

    classes: dict[str, ClassLayer] = {}
    cdir = os.path.join(data_dir, "classes")
    if os.path.isdir(cdir):
        for fn in sorted(os.listdir(cdir)):
            if not fn.endswith(".json"):
                continue
            with open(os.path.join(cdir, fn), encoding="utf-8") as f:
                cj = json.load(f)
            classes[cj["id"]] = ClassLayer(id=cj["id"], names=cj["name"], build=cj.get("build", ""),
                                           sources=cj.get("sources", []),
                                           game_version=cj.get("game_version", ""),
                                           tips=cj.get("tips", {}))

    return GuideData(version=rj.get("version", ""), game_version=rj.get("game_version", ""),
                     zones=zones, steps=steps, classes=classes, name_index=name_index,
                     acts={int(k): v for k, v in rj.get("acts", {}).items()})


def validate(data: GuideData) -> list[str]:
    """Return a list of problems; empty means the data is consistent."""
    problems = []
    seen = set()
    step_ids = {s.id for s in data.steps}
    for s in data.steps:
        if s.id in seen:
            problems.append(f"duplicate step id {s.id}")
        seen.add(s.id)
        if s.area not in data.zones:
            problems.append(f"step {s.id}: unknown area {s.area}")
        if s.next and s.next not in data.zones:
            problems.append(f"step {s.id}: unknown next area {s.next}")
        if not s.tasks:
            problems.append(f"step {s.id}: no tasks")
    for c in data.classes.values():
        for key in c.tips:
            if key.startswith("area:"):
                if normalize_area_id(key[5:]) not in data.zones:
                    problems.append(f"class {c.id}: unknown area key {key}")
            elif key not in step_ids:
                problems.append(f"class {c.id}: unknown step key {key}")
    return problems
