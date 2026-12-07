"""Append lines from a sample log to a target file over time, imitating the game writing Client.txt.

Exercises the live-tail path end to end:

    python tools/simulate_client_log.py samples/act1-act2-zh-tw.log %TEMP%\\Client.txt --speed 60
    python -m poe2_overlay --log %TEMP%\\Client.txt
"""

from __future__ import annotations

import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from poe2_overlay.sources import iter_replay_delays  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("sample")
    ap.add_argument("target")
    ap.add_argument("--speed", type=float, default=60.0)
    ap.add_argument("--max-gap", type=float, default=2.5)
    args = ap.parse_args()
    with open(args.sample, encoding="utf-8") as f:
        lines = f.read().splitlines()
    open(args.target, "a", encoding="utf-8").close()
    for delay, line in iter_replay_delays(lines, args.speed, args.max_gap, None):
        time.sleep(delay)
        with open(args.target, "a", encoding="utf-8", newline="\n") as out:
            out.write(line + "\n")
        if "Generating level" in line:
            print(line.split("] ", 1)[-1], flush=True)


if __name__ == "__main__":
    main()
