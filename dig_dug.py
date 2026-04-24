#!/usr/bin/env python3
"""Entry point for burrow-pop-tui."""

from __future__ import annotations

import argparse
import sys

from burrow_pop_tui.app import run
from burrow_pop_tui.rounds import ROUNDS


def main() -> int:
    ap = argparse.ArgumentParser(
        prog="burrow-pop-tui",
        description="Terminal Dig Dug — clean-room reimplementation (1982).",
    )
    ap.add_argument("--round", "-r", type=int, default=1,
                    help="1-based round number to start at (default 1)")
    ap.add_argument("--tick", type=float, default=0.12,
                    help="tick rate in seconds (default 0.12 ≈ 8 Hz)")
    ap.add_argument("--list", action="store_true",
                    help="list bundled round layouts and exit")
    args = ap.parse_args()
    if args.list:
        for r in ROUNDS:
            print(f"  round {r.number}: {r.title} ({r.width}×{r.height})")
        return 0
    run(round_number=args.round, tick_rate=args.tick)
    return 0


if __name__ == "__main__":
    sys.exit(main())
