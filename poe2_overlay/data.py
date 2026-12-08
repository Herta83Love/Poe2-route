"""Load and validate guide data (zones, route steps, class layers)."""

from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass, field
from typing import Optional


def _bundled_data_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.join(getattr(sys, "_MEIPASS", os.path.dirname(sys.executable)), "data")
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")


def _default_data_dir() -> str:
    if getattr(sys, "frozen", False):
        # A data folder next to the exe overrides the bundled copy, so route edits need no rebuild.
        beside = os.path.join(os.path.dirname(sys.executable), "data")
        if os.path.isfile(os.path.join(beside, "route.json")):
            return beside
    return _bundled_data_dir()


BUNDLED_DATA_DIR = _bundled_data_dir()
DATA_DIR = _default_data_dir()
ZONE_MAPS_FILE = "zone_maps.json"
MAP_NODE_KINDS = ("entrance", "exit", "waypoint", "boss", "boss_optional", "quest", "poi")
LABEL_SIDES = ("below", "above", "left", "right")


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


# ---- per-zone guide map cards (static, hand-authored typical layouts) ----
@dataclass
class MapBoss:
    name: str
    name_en: str
    where: str
    arena: str
    optional: bool
    src: list[str]
    verified: bool


@dataclass
class MapItem:
    item: str
    where: str
    src: list[str]
    verified: bool


@dataclass
class MapTip:
    text: str
    src: list[str]
    verified: bool


@dataclass
class MapNode:
    id: str
    kind: str
    x: float
    y: float
    label: str
    label_at: str = "below"


@dataclass
class MapDiagram:
    nodes: list[MapNode]
    edges: list[tuple[str, str]]
    src: list[str]
    verified: bool
    note: str = ""


@dataclass
class ZoneMap:
    area: str
    bosses: list[MapBoss] = field(default_factory=list)
    quest_items: list[MapItem] = field(default_factory=list)
    layout_tips: list[MapTip] = field(default_factory=list)
    diagram: Optional[MapDiagram] = None
    variants: Optional[int] = None

    def entries(self) -> list:
        out: list = [*self.bosses, *self.quest_items, *self.layout_tips]
        if self.diagram:
            out.append(self.diagram)
        return out

    def sources(self) -> list[str]:
        seen: list[str] = []
        for e in self.entries():
            for s in e.src:
                if s not in seen:
                    seen.append(s)
        return seen


@dataclass
class ZoneMaps:
    version: str
    game_version: str
    sources: dict[str, dict]
    zones: dict[str, ZoneMap]
    path: str = ""
    # True when an override data folder has no zone_maps.json and the bundled copy is used instead.
    fallback: bool = False


def _bool(v) -> bool:
    return v if isinstance(v, bool) else False


def _dicts(v) -> list[dict]:
    # Hand-edited files: a malformed entry becomes an empty one so --validate reports it instead of crashing.
    return [x if isinstance(x, dict) else {} for x in v] if isinstance(v, list) else []


def _src(e: dict) -> list[str]:
    v = e.get("src", [])
    return [v] if isinstance(v, str) else [str(x) for x in v] if isinstance(v, list) else []


def _parse_zone_map(area: str, z: dict) -> ZoneMap:
    bosses = [MapBoss(name=b.get("name", ""), name_en=b.get("name_en", ""), where=b.get("where", ""),
                      arena=b.get("arena", ""), optional=_bool(b.get("optional", False)),
                      src=_src(b), verified=_bool(b.get("verified")))
              for b in _dicts(z.get("bosses"))]
    items = [MapItem(item=q.get("item", ""), where=q.get("where", ""), src=_src(q),
                     verified=_bool(q.get("verified")))
             for q in _dicts(z.get("quest_items"))]
    tips = [MapTip(text=t.get("text", ""), src=_src(t), verified=_bool(t.get("verified")))
            for t in _dicts(z.get("layout_tips"))]
    diagram = None
    d = z.get("diagram")
    if isinstance(d, dict):
        nodes = [MapNode(id=str(n.get("id", "")), kind=n.get("kind", ""), x=n.get("x", -1), y=n.get("y", -1),
                         label=n.get("label", ""), label_at=n.get("label_at", "below"))
                 for n in _dicts(d.get("nodes"))]
        edges = [tuple(e) for e in d.get("edges", []) if isinstance(e, (list, tuple))]
        diagram = MapDiagram(nodes=nodes, edges=edges, src=_src(d),
                             verified=_bool(d.get("verified")), note=d.get("note", ""))
    return ZoneMap(area=area, bosses=bosses, quest_items=items, layout_tips=tips, diagram=diagram,
                   variants=z.get("variants"))


def zone_maps_path(data_dir: str) -> Optional[str]:
    """zone_maps.json from data_dir, else the bundled copy (an older override folder may lack it)."""
    for d in (data_dir, BUNDLED_DATA_DIR):
        p = os.path.join(d, ZONE_MAPS_FILE)
        if os.path.isfile(p):
            return p
    return None


def load_zone_maps(path: Optional[str]) -> Optional[ZoneMaps]:
    if not path:
        return None
    with open(path, encoding="utf-8") as f:
        mj = json.load(f)
    zones = {normalize_area_id(k): _parse_zone_map(normalize_area_id(k), v if isinstance(v, dict) else {})
             for k, v in mj.get("zones", {}).items()}
    return ZoneMaps(version=mj.get("version", ""), game_version=mj.get("game_version", ""),
                    sources=mj.get("sources", {}), zones=zones, path=path)


@dataclass
class GuideData:
    version: str
    game_version: str
    zones: dict[str, Zone]
    steps: list[Step]
    classes: dict[str, ClassLayer]
    name_index: dict[str, str]
    acts: dict[int, str] = field(default_factory=dict)
    maps: Optional[ZoneMaps] = None

    def zone_map(self, area_id: Optional[str]) -> Optional[ZoneMap]:
        if not area_id or not self.maps:
            return None
        return self.maps.zones.get(normalize_area_id(area_id))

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

    maps_path = zone_maps_path(data_dir)
    maps = load_zone_maps(maps_path)
    if maps is not None:
        maps.fallback = os.path.abspath(os.path.dirname(maps_path)) != os.path.abspath(data_dir)
    return GuideData(version=rj.get("version", ""), game_version=rj.get("game_version", ""),
                     zones=zones, steps=steps, classes=classes, name_index=name_index,
                     acts={int(k): v for k, v in rj.get("acts", {}).items()}, maps=maps)


def _validate_zone_maps(data: GuideData) -> list[str]:
    maps = data.maps
    if maps is None:
        return []
    problems = []

    def check_src(where: str, entry) -> None:
        if not entry.src:
            problems.append(f"zone_maps {where}: no source")
        for s in entry.src:
            if s not in maps.sources:
                problems.append(f"zone_maps {where}: unknown source {s}")

    for key, meta in maps.sources.items():
        if not isinstance(meta, dict) or not meta.get("name"):
            problems.append(f"zone_maps source {key}: missing name")
    for zid, zm in maps.zones.items():
        if zid not in data.zones and not maps.fallback:
            problems.append(f"zone_maps {zid}: unknown area")
        if not zm.entries():
            problems.append(f"zone_maps {zid}: empty card")
        for i, b in enumerate(zm.bosses):
            if not b.name or not b.where:
                problems.append(f"zone_maps {zid} boss {i}: name and where are required")
            check_src(f"{zid} boss {b.name or i}", b)
        for i, q in enumerate(zm.quest_items):
            if not q.item or not q.where:
                problems.append(f"zone_maps {zid} quest_item {i}: item and where are required")
            check_src(f"{zid} quest_item {q.item or i}", q)
        for i, t in enumerate(zm.layout_tips):
            if not t.text:
                problems.append(f"zone_maps {zid} tip {i}: empty text")
            check_src(f"{zid} tip {i}", t)
        d = zm.diagram
        if d is None:
            continue
        check_src(f"{zid} diagram", d)
        ids = set()
        for n in d.nodes:
            if not n.id or n.id in ids:
                problems.append(f"zone_maps {zid} diagram: missing or duplicate node id {n.id!r}")
            ids.add(n.id)
            if n.kind not in MAP_NODE_KINDS:
                problems.append(f"zone_maps {zid} diagram node {n.id}: unknown kind {n.kind!r}")
            if n.label_at not in LABEL_SIDES:
                problems.append(f"zone_maps {zid} diagram node {n.id}: unknown label_at {n.label_at!r}")
            for c in (n.x, n.y):
                if not isinstance(c, (int, float)) or isinstance(c, bool) or not 0 <= c <= 100:
                    problems.append(f"zone_maps {zid} diagram node {n.id}: x/y must be 0-100")
                    break
        if not any(n.kind == "entrance" for n in d.nodes):
            problems.append(f"zone_maps {zid} diagram: no entrance node")
        for e in d.edges:
            if len(e) != 2 or e[0] not in ids or e[1] not in ids:
                problems.append(f"zone_maps {zid} diagram: bad edge {list(e)}")
    return problems


def map_coverage(data: GuideData) -> dict:
    """Counts used by --validate and the README coverage table."""
    campaign = [z for z in data.zones.values() if not z.town and z.act <= 5]
    maps = data.maps.zones if data.maps else {}
    cards = [maps[z.id] for z in campaign if z.id in maps]
    entries = [e for zm in maps.values() for e in zm.entries()]
    return {
        "zones": len(campaign),
        "cards": len(cards),
        "diagrams": sum(1 for zm in cards if zm.diagram),
        "bosses": sum(len(zm.bosses) for zm in cards),
        "quest_items": sum(len(zm.quest_items) for zm in cards),
        "tips": sum(len(zm.layout_tips) for zm in cards),
        "entries": len(entries),
        "unverified": sum(1 for e in entries if not e.verified),
        "missing": [z.id for z in campaign if z.id not in maps],
    }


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
    return problems + _validate_zone_maps(data)
