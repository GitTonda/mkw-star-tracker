"""Live check for the 3D map's ghost line: start a Time Trial against a ghost in Dolphin, then run

    python tools/check_ghost.py

Twice a second it prints each racer's player type (0 you, 3 ghost), your kart's and the ghost
kart's positions, and what the two RKG buffers in RaceConfig say (type, finish time). Expected in a
Time Trial against the staff ghost: one type 3, a ghost position that moves, and a buffer with
type 0x25 (0x26 for the expert ghost) and the staff time. Reads memory only. Ctrl+C to stop.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mkw_star_tracker import game as g                          # noqa: E402
from mkw_star_tracker.dolphin import Dolphin, DolphinError      # noqa: E402


def main() -> int:
    d = Dolphin()
    try:
        d.hook()
    except DolphinError as e:
        print("Dolphin:", e)
        return 1
    reader = g.Game(d)
    while True:
        try:
            s = reader.snapshot()
            gid = s.game_id
            rc = d.ptr(g.RACE_CONFIG[gid])
            race = rc + g.RC_RACE_SCENARIO
            n = min(d.u8(race + g.SCN_PLAYER_COUNT), 12)
            types = [d.u32(race + g.SCN_PLAYERS + i * g.SCN_PLAYER_SIZE + g.P_TYPE) for i in range(n)]
            bufs = []
            for k in range(2):
                h = d.read(rc + g.RC_GHOSTS + k * g.RKG_SIZE, 0x10)
                bufs.append(f"{h[:4]!r} " + ("type 0x%02X %d ms" % g.parse_rkg_header(h) if h[:4] == b"RKGD" else "-"))
            fmt = lambda p: "-" if p is None else "(%.0f, %.0f, %.0f)" % p   # noqa: E731
            print(f"tt={s.in_tt} stage={s.stage} types={types} you={fmt(s.pos)} ghost={fmt(s.ghost_pos)} "
                  f"seen=0x{s.ghost_type:02X}/{s.ghost_ms} | {' | '.join(bufs)}")
        except (DolphinError, KeyError) as e:
            print("not in a race:", e)
        except KeyboardInterrupt:
            return 0
        time.sleep(0.5)


if __name__ == "__main__":
    sys.exit(main())
