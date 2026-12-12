"""Line sources: live tail of Client.txt, and replay of a recorded log."""

from __future__ import annotations

import os
import threading
import time
from typing import Callable, Iterator, Optional

from .logparse import parse_timestamp

LineCallback = Callable[[str], None]

# Client.txt can grow to hundreds of MB; only this much of its tail is scanned at startup.
CATCHUP_BYTES = 4 * 1024 * 1024


def read_tail_lines(path: str, max_bytes: int = CATCHUP_BYTES) -> list[str]:
    """Return the complete lines in the last max_bytes of the file."""
    with open(path, "rb") as f:
        f.seek(0, os.SEEK_END)
        size = f.tell()
        start = max(0, size - max_bytes)
        f.seek(start)
        data = f.read()
    text = data.decode("utf-8", errors="replace")
    lines = text.splitlines()
    if start > 0 and lines:
        lines = lines[1:]  # first line is probably cut in half
    return lines


class LogTailer:
    """Polls a file for appended lines. Opens it read-only and never locks or writes it."""

    def __init__(self, path: str, on_line: LineCallback, poll_interval: float = 0.25,
                 from_start: bool = False):
        self.path = path
        self.on_line = on_line
        self.poll_interval = poll_interval
        self._pos: Optional[int] = 0 if from_start else None
        self._buf = b""
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="LogTailer", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2)

    def poll_once(self) -> int:
        """Read any new complete lines; returns how many were emitted."""
        try:
            size = os.path.getsize(self.path)
        except OSError:
            return 0
        if self._pos is None:
            self._pos = size
            return 0
        if size < self._pos:  # file was truncated or replaced
            self._pos, self._buf = 0, b""
        if size == self._pos:
            return 0
        with open(self.path, "rb") as f:
            f.seek(self._pos)
            chunk = f.read(size - self._pos)
        self._pos += len(chunk)
        data = self._buf + chunk
        *complete, self._buf = data.split(b"\n")
        for raw in complete:
            self.on_line(raw.decode("utf-8", errors="replace").rstrip("\r"))
        return len(complete)

    def _run(self) -> None:
        while not self._stop.is_set():
            self.poll_once()
            self._stop.wait(self.poll_interval)


def iter_replay_delays(lines: list[str], speed: float, max_gap: float,
                       fixed_interval: Optional[float]) -> Iterator[tuple[float, str]]:
    """Yield (seconds to wait before this line, line)."""
    prev = None
    for line in lines:
        if fixed_interval is not None:
            delay = fixed_interval
        else:
            ts = parse_timestamp(line)
            delay = 0.0
            if ts is not None and prev is not None:
                delay = max(0.0, (ts - prev).total_seconds()) / max(speed, 1e-6)
            if ts is not None:
                prev = ts
            delay = min(delay, max_gap)
        yield delay, line


class ReplaySource:
    """Feeds a recorded log to the parser, for demos and tests without the game."""

    def __init__(self, path: str, on_line: LineCallback, speed: float = 20.0,
                 max_gap: float = 3.0, fixed_interval: Optional[float] = None,
                 on_done: Optional[Callable[[], None]] = None):
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            self.lines = f.read().splitlines()
        self.on_line = on_line
        self.speed = speed
        self.max_gap = max_gap
        self.fixed_interval = fixed_interval
        self.on_done = on_done
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self.run, name="Replay", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def run(self) -> None:
        for delay, line in iter_replay_delays(self.lines, self.speed, self.max_gap,
                                              self.fixed_interval):
            if delay and self._stop.wait(delay):
                return
            if self._stop.is_set():
                return
            self.on_line(line)
        if self.on_done:
            self.on_done()


def windows_game_exes(log: str) -> tuple[str, ...]:
    if os.name != "nt":
        return ()
    root = os.path.dirname(os.path.dirname(os.path.abspath(log)))
    names = ("PathOfExile.exe", "PathOfExileSteam.exe", "PathOfExile_x64.exe",
             "PathOfExile_x64Steam.exe", "PathOfExileEGS.exe", "PathOfExile_x64EGS.exe")
    return tuple(path for n in names if os.path.isfile(path := os.path.join(root, n)))


def default_client_txt_candidates() -> list[str]:
    candidates = []
    for base in (r"C:\Program Files (x86)", r"C:\Program Files", r"D:\\", r"E:\\"):
        candidates.append(os.path.join(base, "poe2", "logs", "Client.txt"))
        candidates.append(os.path.join(base, "Grinding Gear Games", "Path of Exile 2", "logs", "Client.txt"))
        candidates.append(os.path.join(base, "Steam", "steamapps", "common", "Path of Exile 2", "logs", "Client.txt"))
        candidates.append(os.path.join(base, "SteamLibrary", "steamapps", "common", "Path of Exile 2", "logs", "Client.txt"))
    home = os.path.expanduser("~")
    candidates.append(os.path.join(home, ".steam", "steam", "steamapps", "common", "Path of Exile 2", "logs", "Client.txt"))
    candidates.append(os.path.join(home, ".local", "share", "Steam", "steamapps", "common", "Path of Exile 2", "logs", "Client.txt"))
    return candidates


def find_client_txt() -> Optional[str]:
    for p in default_client_txt_candidates():
        if os.path.isfile(p):
            return p
    return None


def wait_until(predicate: Callable[[], bool], timeout: float, step: float = 0.05) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if predicate():
            return True
        time.sleep(step)
    return predicate()
