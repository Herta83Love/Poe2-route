"""Route progress state machine: turns parsed log events into what the overlay shows."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from .data import GuideData, Step, ZoneMap, normalize_area_id
from .logparse import AreaEntered, AreaGenerated, Event, LevelUp, PartyJoined, SceneSource

# How far ahead a zone change may jump the route. Towns get a short window because
# players often pop into town to sell, which must not skip several steps.
LOOKAHEAD_ZONE = 8
LOOKAHEAD_TOWN = 1


@dataclass
class View:
    area_id: Optional[str]
    zone_name: str
    act: Optional[int]
    act_label: str
    is_town: bool
    area_level: Optional[int]
    char_level: Optional[int]
    char_class: Optional[str]
    on_route: bool
    step: Optional[Step]
    step_index: int
    step_count: int
    next_zone_name: Optional[str]
    zone_hints: list[str] = field(default_factory=list)
    npcs: list[str] = field(default_factory=list)
    class_name: Optional[str] = None
    class_tips: list[str] = field(default_factory=list)
    zone_map: Optional[ZoneMap] = None


MAP_DISCLAIMER = "典型佈局參考：PoE2 每次進入區域的地形都是隨機產生，請以遊戲內小地圖為準。"
UNVERIFIED = "（未驗證）"


def map_summary(zm: ZoneMap) -> str:
    parts = []
    if zm.bosses:
        parts.append(f"頭目 {len(zm.bosses)}")
    if zm.quest_items:
        parts.append(f"任務物品 {len(zm.quest_items)}")
    if zm.layout_tips:
        parts.append(f"地形提示 {len(zm.layout_tips)}")
    return "・".join(parts)


def boss_line(b) -> str:
    name = b.name + (f"（{b.name_en}）" if b.name_en else "")
    if b.optional:
        name += "［選打］"
    s = f"{name}：{b.where}"
    if b.arena:
        s += f"；場地：{b.arena}"
    return s


class GuideState:
    def __init__(self, data: GuideData, lang: str = "zh-TW", class_id: Optional[str] = None):
        self.data = data
        self.lang = lang
        self.class_id = class_id
        self.cursor = 0
        self.area_id: Optional[str] = None
        self.area_level: Optional[int] = None
        self.char_level: Optional[int] = None
        self.char_class: Optional[str] = None
        self.character: Optional[str] = None
        self._awaiting_name_confirm = False
        self._party_in_area = False

    # ---- persistence -------------------------------------------------
    def to_dict(self) -> dict:
        return {"cursor": self.cursor, "class_id": self.class_id, "area_id": self.area_id,
                "char_level": self.char_level, "character": self.character}

    def load_dict(self, d: dict) -> None:
        self.cursor = max(0, min(int(d.get("cursor", 0)), len(self.data.steps) - 1))
        self.class_id = d.get("class_id", self.class_id)
        self.area_id = d.get("area_id")
        self.char_level = d.get("char_level")
        self.character = d.get("character")

    # ---- event handling ----------------------------------------------
    def feed(self, event: Optional[Event]) -> bool:
        """Apply one event; returns True if the view may have changed."""
        if event is None:
            return False
        if isinstance(event, AreaGenerated):
            self.area_level = event.area_level
            self._awaiting_name_confirm = True
            self._party_in_area = False
            self.enter(event.area_id)
            return True
        if isinstance(event, (SceneSource, AreaEntered)):
            if self._awaiting_name_confirm:
                if isinstance(event, AreaEntered):
                    self._awaiting_name_confirm = False
                return False
            area_id = self.data.area_id_for_name(event.name)
            if area_id and area_id != self.area_id:
                self.area_level = None
                self.enter(area_id)
                return True
            return False
        if isinstance(event, PartyJoined):
            self._party_in_area = True
            return False
        if isinstance(event, LevelUp):
            if self.character and event.character != self.character:
                return False  # party member
            if not self.character and self._party_in_area:
                return False  # can't tell whose level-up this is yet
            self.character = self.character or event.character
            self.char_level = event.level
            self.char_class = event.char_class
            return True
        return False

    def enter(self, area_id: str) -> None:
        area_id = normalize_area_id(area_id)
        self.area_id = area_id
        steps = self.data.steps
        if not steps or steps[self.cursor].area == area_id:
            return
        zone = self.data.zone(area_id)
        window = LOOKAHEAD_TOWN if zone and zone.town else LOOKAHEAD_ZONE
        for j in range(self.cursor + 1, min(len(steps), self.cursor + 1 + window)):
            if steps[j].area == area_id:
                self.cursor = j
                return

    def jump_to_area(self, area_id: str) -> bool:
        """Manually move the cursor to the first step for an area (e.g. resuming mid-campaign)."""
        area_id = normalize_area_id(area_id)
        for j, s in enumerate(self.data.steps):
            if s.area == area_id:
                self.cursor = j
                return True
        return False

    def jump_to_step(self, step_id: str) -> bool:
        for j, s in enumerate(self.data.steps):
            if s.id == step_id:
                self.cursor = j
                return True
        return False

    def step_forward(self) -> None:
        self.cursor = min(self.cursor + 1, len(self.data.steps) - 1)

    def step_back(self) -> None:
        self.cursor = max(self.cursor - 1, 0)

    def reset(self) -> None:
        self.cursor = 0

    # ---- view ----------------------------------------------------------
    def view(self) -> View:
        steps = self.data.steps
        step = steps[self.cursor] if steps else None
        zone = self.data.zone(self.area_id)
        on_route = step is not None and (self.area_id is None or step.area == self.area_id)
        next_zone = self.data.zone(step.next) if step and step.next else None
        layer = self.data.classes.get(self.class_id) if self.class_id else None
        act = zone.act if zone else (step.act if step else None)
        return View(
            area_id=self.area_id,
            zone_name=zone.name(self.lang) if zone else (self.area_id or "等待進入區域…"),
            act=act,
            act_label=self.data.act_label(act),
            is_town=bool(zone and zone.town),
            area_level=self.area_level,
            char_level=self.char_level,
            char_class=self.char_class,
            on_route=on_route,
            step=step,
            step_index=self.cursor,
            step_count=len(steps),
            next_zone_name=next_zone.name(self.lang) if next_zone else None,
            zone_hints=zone.hints if zone else [],
            npcs=zone.npcs if zone else [],
            class_name=layer.names.get(self.lang, layer.id) if layer else None,
            class_tips=layer.tips_for(step if on_route else None, self.area_id) if layer else [],
            zone_map=self.data.zone_map(self.area_id),
        )


def render_map_text(zm: ZoneMap) -> list[str]:
    def mark(e) -> str:
        return "" if e.verified else UNVERIFIED

    out = [f"  [區域地圖卡] {MAP_DISCLAIMER}"]
    out += [f"   ☠ {boss_line(b)}{mark(b)}" for b in zm.bosses]
    out += [f"   ★ {q.item}：{q.where}{mark(q)}" for q in zm.quest_items]
    out += [f"   ▹ {t.text}{mark(t)}" for t in zm.layout_tips]
    if zm.diagram:
        d = zm.diagram
        stops = " → ".join(n.label for n in sorted(d.nodes, key=lambda n: n.x) if n.kind != "poi")
        out.append(f"   示意（由入口往深處）：{stops}{mark(d)}")
    return out


def render_text(v: View, map_card: bool = True) -> str:
    """Plain-text rendering, used by headless mode and tests."""
    out = []
    head = f"[{v.act_label}] {v.zone_name}" if v.act_label else v.zone_name
    if v.area_level is not None:
        head += f"  區域等級 {v.area_level}"
    if v.char_level is not None:
        head += f"  角色等級 {v.char_level}"
    out.append(head)
    if v.step:
        tag = "城鎮" if v.is_town else "區域"
        if not v.on_route:
            out.append(f"  ! 不在路線上，目前路線步驟在其他區域（{v.step.title}）")
        out.append(f"  ({v.step_index + 1}/{v.step_count}) {tag}：{v.step.title}")
        if v.on_route:
            out += [f"   • {t}" for t in v.step.tasks]
            out += [f"   ○ 選做：{t}" for t in v.step.optional]
            if v.next_zone_name:
                out.append(f"   → 下一站：{v.next_zone_name}")
    if v.is_town and v.npcs:
        out.append("  NPC：" + "、".join(v.npcs))
    out += [f"  ※ {h}" for h in v.zone_hints]
    if v.class_tips:
        out.append(f"  [{v.class_name}]")
        out += [f"   ◆ {t}" for t in v.class_tips]
    if map_card and v.zone_map:
        out += render_map_text(v.zone_map)
    return "\n".join(out)
