"""Parse Path of Exile 2 Client.txt lines into events.

Typical lines (English client):

    2026/12/07 10:00:01 79781 1186a8e1 [DEBUG Client 7048] Generating level 1 area "G1_1" with seed 2083242639
    2026/12/07 10:00:01 80109 e0345484 [INFO Client 7048] [SCENE] Set Source [The Riverbank]
    2026/12/07 10:00:02 80937 cff945bb [INFO Client 7048] : You have entered The Riverbank.
    2026/12/07 10:05:12 99999 cff945bb [INFO Client 7048] : Jackie (Monk) is now level 2

The "Generating level" line carries the internal area ID, which does not depend on
the client language, so it is the primary signal. The other lines are localized and
are only used as fallbacks (name -> area ID lookup) and for character level/class.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Iterable, Optional, Union

_PREFIX = re.compile(
    r"^(?P<ts>\d{4}/\d{2}/\d{2} \d{2}:\d{2}:\d{2})\s+\d+\s+[0-9a-fA-F]+\s+\[(?P<lvl>[A-Z]+)[^\]]*\]\s?(?P<msg>.*)$"
)
_GENERATING = re.compile(r'Generating level (?P<level>\d+) area "(?P<area>[^"]+)"')
_SCENE = re.compile(r"^\[SCENE\] Set Source \[(?P<name>.+)\]\s*$")
_LEVEL_UP = re.compile(r"^: (?P<char>[^\s(]+) \((?P<cls>[^)]+)\) is now level (?P<level>\d+)")
_JOINED = re.compile(r"^: (?P<char>\S+) has joined the area")

# "You have entered X." in each client language. Only the English one is confirmed
# from real logs; the others are candidates and can be extended in settings.
DEFAULT_ENTERED_PATTERNS = [
    r"^: You have entered (?P<name>.+?)\.?$",
    r"^: 你已進入[：:\s]*(?P<name>.+?)[。.]?$",
    r"^: 已進入[：:\s]*(?P<name>.+?)[。.]?$",
    r"^: 你进入了[：:\s]*(?P<name>.+?)[。.]?$",
]


@dataclass(frozen=True)
class AreaGenerated:
    area_id: str
    area_level: int
    ts: Optional[datetime] = None


@dataclass(frozen=True)
class SceneSource:
    name: str
    ts: Optional[datetime] = None


@dataclass(frozen=True)
class AreaEntered:
    name: str
    ts: Optional[datetime] = None


@dataclass(frozen=True)
class LevelUp:
    character: str
    char_class: str
    level: int
    ts: Optional[datetime] = None


@dataclass(frozen=True)
class PartyJoined:
    character: str
    ts: Optional[datetime] = None


Event = Union[AreaGenerated, SceneSource, AreaEntered, LevelUp, PartyJoined]


def parse_timestamp(line: str) -> Optional[datetime]:
    m = _PREFIX.match(line)
    if not m:
        return None
    try:
        return datetime.strptime(m.group("ts"), "%Y/%m/%d %H:%M:%S")
    except ValueError:
        return None


class LineParser:
    def __init__(self, entered_patterns: Optional[Iterable[str]] = None):
        pats = list(entered_patterns) if entered_patterns else DEFAULT_ENTERED_PATTERNS
        self._entered = [re.compile(p) for p in pats]

    def parse(self, line: str) -> Optional[Event]:
        line = line.rstrip("\r\n")
        m = _PREFIX.match(line)
        if m:
            msg = m.group("msg")
            try:
                ts = datetime.strptime(m.group("ts"), "%Y/%m/%d %H:%M:%S")
            except ValueError:
                ts = None
        else:
            msg, ts = line, None

        g = _GENERATING.search(msg)
        if g:
            return AreaGenerated(g.group("area"), int(g.group("level")), ts)

        s = _SCENE.match(msg)
        if s:
            name = s.group("name").strip()
            if name and name != "(null)":
                return SceneSource(name, ts)
            return None

        lv = _LEVEL_UP.match(msg)
        if lv:
            return LevelUp(lv.group("char"), lv.group("cls"), int(lv.group("level")), ts)

        j = _JOINED.match(msg)
        if j:
            return PartyJoined(j.group("char"), ts)

        for pat in self._entered:
            e = pat.match(msg)
            if e:
                return AreaEntered(e.group("name").strip(), ts)
        return None
