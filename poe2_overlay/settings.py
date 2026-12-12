"""User settings and saved progress (JSON in the user's config folder)."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from typing import Optional


def default_settings_path() -> str:
    base = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "poe2-leveling-overlay", "settings.json")


@dataclass
class Settings:
    client_txt: Optional[str] = None
    lang: str = "zh-TW"
    class_id: Optional[str] = None
    x: int = 40
    y: int = 120
    width: int = 420
    auto_update: bool = True
    height: int = 0  # auto-fit when zero
    opacity: float = 0.88
    font_size: int = 14
    click_through: bool = True
    panel_collapsed: bool = False
    map_card: str = "expanded"  # expanded | collapsed | hidden
    entered_patterns: list[str] = field(default_factory=list)
    progress: dict = field(default_factory=dict)

    @classmethod
    def load(cls, path: str) -> "Settings":
        try:
            with open(path, encoding="utf-8") as f:
                raw = json.load(f)
        except (OSError, ValueError):
            return cls()
        known = {k: v for k, v in raw.items() if k in cls.__dataclass_fields__}
        return cls(**known)

    def save(self, path: str) -> None:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(asdict(self), f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
