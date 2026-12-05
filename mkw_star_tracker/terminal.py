"""Terminal view (ANSI). Works in any terminal, including Windows Terminal."""
from __future__ import annotations

import os
import sys
import time

from .view import BEHIND, DONE, OK, WARN, Session, View

R = "\033[0m"
BOLD, DIM = "\033[1m", "\033[2m"
COL = {OK: "\033[32m", DONE: "\033[32m", WARN: "\033[33m", BEHIND: "\033[31m"}
MARK = {"ok": "\033[32m", "fail": "\033[31m", "current": "\033[33m", "unknown": DIM, "pending": DIM}


def render(v: View) -> list[str]:
    c = COL.get(v.status, DIM)
    out = [f"{DIM}{v.header}  {v.course}{R}" if v.header else f"{DIM}MKWii 3-star tracker{R}", ""]
    out.append(f"{c}{BOLD}{v.headline}{R} {DIM}{v.headline_label}{R}  {v.sub}")
    loss = "  ".join(f"{n} {p:+d}" for n, p in v.losses)
    if loss or v.bonus_total:
        out.append(f"\033[31m{loss}{R}   {DIM}bonus {v.bonus_total:+d}{R}")
    if v.rank_line:
        out.append(f"\033[31m☆{R} {v.rank_line}")
    if v.header:
        strip = "  ".join(f"{MARK[st]}{(sc or '·'):>4}{R}" for st, sc in v.cup)
        out.append(f"{strip}   {DIM}{v.cup_line}{R}")
    out.append("")
    out += [f"{DIM}{line}{R}" for line in v.details]
    if v.source:
        out.append(f"{DIM}{v.source}{R}")
    return out


def run(session: Session, interval: float = 0.1) -> None:
    if os.name == "nt":
        os.system("")  # enable ANSI escape handling in the Windows console
    sys.stdout.write("\033[?25l")
    try:
        while True:
            lines = render(session.poll())
            sys.stdout.write("\033[H\033[2J" + "\n".join(lines) + "\n")
            sys.stdout.flush()
            time.sleep(interval)
    except KeyboardInterrupt:
        pass
    finally:
        sys.stdout.write("\033[?25h\n")
