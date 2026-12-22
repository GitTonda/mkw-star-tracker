"""Decode every course's collision mesh from your own disc and check it against your history.

    python tools/check_course3d.py [disc image or folder] [history.db]

For each course id: the .szs named in course3d.COURSE_FILES must exist and decode, and the
driving lines you recorded there (race_traces) must fall inside the mesh's x/z box. A line
outside its mesh means the course table maps that id to the wrong file. Reads only.
"""
from __future__ import annotations

import json
import sqlite3
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mkw_star_tracker import config, course3d, dolphincfg, launcher   # noqa: E402
from mkw_star_tracker.disc import open_disc                           # noqa: E402
from mkw_star_tracker.krt import course_name                          # noqa: E402


def main() -> int:
    if len(sys.argv) > 1:
        disc_path = Path(sys.argv[1])
    else:
        found = launcher.scan(launcher.game_folders(dolphincfg.paths()))
        disc_path = launcher.pick(found)
        if disc_path is None:
            print("no disc found in Dolphin's game folders")
            return 1
    db_path = Path(sys.argv[2]) if len(sys.argv) > 2 else config.data_dir() / "history.db"
    print("disc:", disc_path)
    d = open_disc(disc_path)
    print("game:", d.game_id)
    lines = {}
    if db_path.is_file():
        db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        for c, p in db.execute("SELECT course, path FROM race_traces WHERE mirror = 0"):
            lines.setdefault(c, []).extend(json.loads(p))
    bad = 0
    for cid, name in enumerate(course3d.COURSE_FILES):
        t = time.time()
        try:
            m = course3d.course_mesh(d.file(f"Race/Course/{name}.szs"))
        except Exception as e:
            print(f"{cid:2} {name:20} FAIL {e}")
            bad += 1
            continue
        x0, _, z0, x1, _, z1 = m["bounds"]
        pts = lines.get(cid, [])
        out = sum(1 for x, z in pts if not (x0 - 500 <= x <= x1 + 500 and z0 - 500 <= z <= z1 + 500))
        ok = not pts or out <= len(pts) * 0.01
        bad += not ok
        print(f"{cid:2} {name:20} {m['count']:6} tris {time.time() - t:4.1f}s  "
              f"line points {len(pts):5} outside {out:4}  {'ok' if ok else 'MISMATCH'}  {course_name(cid)}")
    d.close()
    print("all good" if not bad else f"{bad} problem(s)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
