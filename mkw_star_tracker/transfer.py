"""Move your save between PCs: the game's rksys.dat plus Star Tracker's history, as one
.stsave file or straight over the local network with a one-time 6-digit code.

This is the one place Star Tracker writes the game's save, so it is careful:
  - only when Dolphin is closed (it keeps the save open and writes it back on exit);
  - the incoming save must be a real Mario Kart Wii save (size, header, parses);
  - the current save is copied aside first, and Undo puts it back;
  - history is merged, never replaced: races from both PCs end up together.

Wire format (.stsave): a zip with manifest.json, rksys.dat and history.db.
Network: the sender listens for a UDP question on port 47811 ("which of you has the code
whose hash is X?"), answers with its TCP port, and serves the bundle once, to whoever
sends the right code, for two minutes; five wrong codes close it.
"""
from __future__ import annotations

import hashlib
import hmac
import io
import json
import logging
import os
import platform
import secrets
import shutil
import socket
import sqlite3
import sys
import tempfile
import threading
import time
import zipfile
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import __version__, savefile
from .config import data_dir

log = logging.getLogger(__name__)
SUFFIX = ".stsave"
DISCOVERY_PORT = 47811
SHARE_S = 120
MAX_TRIES = 5
MAX_BUNDLE = 64 * 1024 * 1024
REGION_OF = {v: k for k, v in savefile.TITLE_HEX.items()}  # hex folder -> RMCE...


class TransferError(Exception):
    pass


@dataclass
class Bundle:
    manifest: dict
    save: bytes
    history: bytes | None = None
    licenses: list = field(default_factory=list)

    @property
    def title_hex(self) -> str:
        return self.manifest.get("title_hex", "524d4345")

    def preview(self) -> dict:
        return {"from": self.manifest.get("device", "another PC"), "created": self.manifest.get("created"),
                "version": self.manifest.get("app_version"), "region": REGION_OF.get(self.title_hex, ""),
                "licenses": [{"name": l.name, "three_stars": l.three_star_count, "races": l.races}
                             for l in self.licenses],
                "history": bool(self.history)}


# ---------- pack and check ----------
def pack(save_path: Path, history_db: Path | None) -> bytes:
    save = Path(save_path).read_bytes()
    savefile.parse(save)  # refuse to send something broken
    hexid = next((h for h in savefile.TITLE_HEX.values() if h in Path(save_path).parts), "524d4345")
    manifest = {"kind": "star-tracker-save", "format": 1, "app_version": __version__, "title_hex": hexid,
                "created": time.strftime("%Y-%m-%d %H:%M"), "device": platform.node() or "another PC",
                "save_sha256": hashlib.sha256(save).hexdigest()}
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("manifest.json", json.dumps(manifest, indent=1))
        z.writestr("rksys.dat", save)
        if history_db and Path(history_db).exists():
            z.writestr("history.db", _snapshot_db(Path(history_db)))
    return buf.getvalue()


def _snapshot_db(path: Path) -> bytes:
    """A consistent copy of a live SQLite file (the app keeps it open)."""
    with tempfile.TemporaryDirectory() as t:
        out = Path(t) / "h.db"
        src, dst = sqlite3.connect(f"file:{path}?mode=ro", uri=True), sqlite3.connect(out)
        try:
            src.backup(dst)
        finally:
            src.close()
            dst.close()
        return out.read_bytes()


def unpack(data: bytes) -> Bundle:
    if len(data) > MAX_BUNDLE:
        raise TransferError("that file is too big to be a Star Tracker save")
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        names = set(z.namelist())
        if not {"manifest.json", "rksys.dat"} <= names or any("/" in n or ".." in n for n in names):
            raise TransferError("that isn't a Star Tracker save file")
        manifest = json.loads(z.read("manifest.json"))
        save = z.read("rksys.dat")
        history = z.read("history.db") if "history.db" in names else None
    except (zipfile.BadZipFile, ValueError, KeyError) as e:
        raise TransferError("that isn't a Star Tracker save file") from e
    if manifest.get("kind") != "star-tracker-save":
        raise TransferError("that isn't a Star Tracker save file")
    if manifest.get("title_hex") not in savefile.TITLE_HEX.values():
        raise TransferError("unknown game region in that file")
    if manifest.get("save_sha256") and manifest["save_sha256"] != hashlib.sha256(save).hexdigest():
        raise TransferError("the save in that file is damaged")
    try:
        parsed = savefile.parse(save)
    except savefile.SaveError as e:
        raise TransferError(f"the save in that file can't be read: {e}") from e
    if history is not None and not history.startswith(b"SQLite format 3\0"):
        history = None
    return Bundle(manifest, save, history, parsed.licenses)


# ---------- where the save goes ----------
def target_path(title_hex: str, wii_root: Path | None = None) -> Path:
    """The receiving Dolphin's save for this region: the one it already has, else where it would be."""
    for p in savefile.find_saves():
        if title_hex in p.parts:
            return p
    if wii_root is None:
        from . import dolphincfg
        paths = dolphincfg.paths()
        if paths is None:
            raise TransferError("Dolphin's folder wasn't found. Start Dolphin once on this PC, then try again.")
        wii_root = paths.game_settings.parent / "Wii"
    return Path(wii_root) / "title" / "00010004" / title_hex / "data" / "rksys.dat"


def dolphin_running() -> bool:
    try:
        if sys.platform == "win32":
            from .dolphin import windows
            return bool(windows.find_dolphin_pids(windows._k32()))
        if sys.platform == "darwin":
            from .dolphin import macos
            return bool(macos.find_dolphin_pids())
        from .dolphin import linux
        return bool(linux.find_dolphin_pids())
    except Exception:
        return False


# ---------- install and undo ----------
def _backups() -> Path:
    return data_dir() / "save-backups"


def install(b: Bundle, target: Path, history=None) -> dict:
    """Replace the save with the bundle's (keeping the old one), and merge its history."""
    if dolphin_running():
        raise TransferError("Close Dolphin first: it keeps the save open and would write over it.")
    target = Path(target)
    _backups().mkdir(parents=True, exist_ok=True)
    rec = {"file": str(target), "existed": target.exists(), "time": time.strftime("%Y%m%d-%H%M%S")}
    if target.exists():
        backup = _backups() / f"rksys.{rec['time']}.dat"
        shutil.copy2(target, backup)
        rec["backup"] = str(backup)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".dat.tmp")
    tmp.write_bytes(b.save)
    os.replace(tmp, target)
    log_ = _undo_log()
    log_.append(rec)
    (_backups() / "undo.json").write_text(json.dumps(log_[-10:], indent=1))
    merged = merge_history(history, b.history) if history is not None and b.history else 0
    log.info("installed a save from %s into %s (%d races merged)", b.manifest.get("device"), target, merged)
    return {"target": str(target), "races_merged": merged}


def _undo_log() -> list:
    try:
        return json.loads((_backups() / "undo.json").read_text())
    except (OSError, ValueError):
        return []


def can_undo() -> bool:
    return bool(_undo_log())


def undo() -> str | None:
    if dolphin_running():
        raise TransferError("Close Dolphin first.")
    log_ = _undo_log()
    if not log_:
        return None
    rec = log_.pop()
    target = Path(rec["file"])
    if rec.get("backup"):
        shutil.copy2(rec["backup"], target)
    elif not rec.get("existed"):
        target.unlink(missing_ok=True)
    (_backups() / "undo.json").write_text(json.dumps(log_, indent=1))
    return str(target)


# ---------- history: merge, never replace ----------
def merge_history(history, incoming: bytes) -> int:
    """Add the other PC's cups, races, maps, racing lines and speeds that this one doesn't have.
    Returns races added."""
    with tempfile.TemporaryDirectory() as t:
        p = Path(t) / "in.db"
        p.write_bytes(incoming)
        src = sqlite3.connect(p)
        try:
            return _merge(src, history.db)
        finally:
            src.close()  # before the temporary folder goes (Windows keeps open files locked)


def _merge(src, db) -> int:
    src.row_factory = sqlite3.Row
    tables = {r[0] for r in src.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    added = 0
    ids = {}
    for c in src.execute("SELECT * FROM cups ORDER BY id") if "cups" in tables else []:
        same = db.execute("SELECT id FROM cups WHERE started_at = ? AND cup = ? AND engine_class = ? AND mirror = ?",
                          (c["started_at"], c["cup"], c["engine_class"], c["mirror"])).fetchone()
        if same:
            ids[c["id"]] = None  # already here: skip its races too
            continue
        cur = db.execute("INSERT INTO cups (started_at, ended_at, game_id, license_name, cup, engine_class, mirror, "
                         "status, hidden_total, points_total, final_rank) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                         (c["started_at"], c["ended_at"], c["game_id"], c["license_name"], c["cup"],
                          c["engine_class"], c["mirror"], c["status"], c["hidden_total"], c["points_total"],
                          c["final_rank"]))
        ids[c["id"]] = cur.lastrowid
    cols = ("race_number", "course", "finished_at", "position", "points", "hidden_calc", "hidden_game",
            "race_frames", "frames_in_first", "walls", "hits", "falls", "offroad_frames", "mini_turbos",
            "item_hits", "rocket", "ai_bonus")
    for r in src.execute("SELECT * FROM races") if "races" in tables else []:
        new = ids.get(r["cup_id"])
        if new is None:
            continue
        db.execute(f"INSERT OR IGNORE INTO races (cup_id, {', '.join(cols)}) VALUES (?{', ?' * len(cols)})",
                   (new, *(r[c] for c in cols)))
        added += 1
    for r in src.execute("SELECT * FROM race_traces") if "race_traces" in tables else []:
        new = ids.get(r["cup_id"])
        if new is not None:
            db.execute("INSERT OR IGNORE INTO race_traces (cup_id, race_number, course, engine_class, mirror, "
                       "finished_at, path, events) VALUES (?,?,?,?,?,?,?,?)",
                       (new, r["race_number"], r["course"], r["engine_class"], r["mirror"], r["finished_at"],
                        r["path"], r["events"]))
    for r in src.execute("SELECT * FROM tt_lines") if "tt_lines" in tables else []:   # 3D map: faster wins
        have = db.execute("SELECT finish_ms, path FROM tt_lines WHERE course = ? AND mirror = ? AND kind = ?",
                          (r["course"], r["mirror"], r["kind"])).fetchone()
        if have is None or r["finish_ms"] < have[0] or (
                r["finish_ms"] == have[0] and len(json.loads(r["path"])) > len(json.loads(have[1]))):
            db.execute("INSERT OR REPLACE INTO tt_lines VALUES (?,?,?,?,?,?)",
                       (r["course"], r["mirror"], r["kind"], r["finish_ms"], r["recorded_at"], r["path"]))
    if "race_speed" in tables:
        for r in src.execute("SELECT * FROM race_speed"):
            if not db.execute("SELECT 1 FROM race_speed WHERE finished_at = ?", (r["finished_at"],)).fetchone():
                db.execute("INSERT INTO race_speed VALUES (?,?,?,?,?,?,?,?)", tuple(r))
    db.commit()
    return added


# ---------- over the network ----------
def new_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def _tag(code: str) -> str:
    return hashlib.sha256(b"star-tracker:" + code.encode()).hexdigest()[:16]


class Share:
    """Offer one bundle on the local network for SHARE_S seconds, to one receiver with the code."""

    def __init__(self, data: bytes, code: str | None = None, seconds: float = SHARE_S) -> None:
        self.data, self.code = data, code or new_code()
        self.until = time.time() + seconds
        self.tries = 0
        self.sent = False
        self.closed = False
        share = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                if self.path != "/stsave" or share.closed:
                    self.send_error(404)
                    return
                if not hmac.compare_digest(self.headers.get("X-Code", ""), share.code):
                    share.tries += 1
                    self.send_error(403)
                    if share.tries >= MAX_TRIES:
                        share.close()
                    return
                self.send_response(200)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Content-Length", str(len(share.data)))
                self.end_headers()
                self.wfile.write(share.data)
                share.sent = True
                threading.Thread(target=share.close, daemon=True).start()

        self.http = ThreadingHTTPServer(("0.0.0.0", 0), Handler)
        self.port = self.http.server_address[1]
        self.udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.udp.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            self.udp.bind(("", DISCOVERY_PORT))
        except OSError as e:
            self.http.server_close()
            raise TransferError(f"can't listen on the network (port {DISCOVERY_PORT} is busy): {e}") from e
        self.udp.settimeout(0.5)
        threading.Thread(target=self.http.serve_forever, name="share-http", daemon=True).start()
        threading.Thread(target=self._answer, name="share-udp", daemon=True).start()

    def _answer(self) -> None:
        want = f"STARTRACKER?{_tag(self.code)}".encode()
        while not self.closed and time.time() < self.until:
            try:
                msg, addr = self.udp.recvfrom(256)
            except OSError:
                continue
            if msg == want:
                self.udp.sendto(f"STARTRACKER!{self.port}".encode(), addr)
        self.close()

    def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        try:
            self.http.shutdown()
            self.http.server_close()
        except Exception:
            pass
        try:
            self.udp.close()
        except OSError:
            pass

    @property
    def status(self) -> dict:
        left = max(0, round(self.until - time.time()))
        return {"code": self.code, "seconds_left": left, "sent": self.sent,
                "closed": self.closed or not left, "tries": self.tries}


def receive(code: str, timeout: float = 6.0) -> bytes:
    """Find the PC offering this code on the local network and download its bundle."""
    code = "".join(ch for ch in code if ch.isdigit())
    if len(code) != 6:
        raise TransferError("the code has 6 digits")
    ask = f"STARTRACKER?{_tag(code)}".encode()
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    s.settimeout(0.7)
    found = None
    deadline = time.time() + timeout
    try:
        while time.time() < deadline and not found:
            for dest in ("255.255.255.255", "127.0.0.1"):
                try:
                    s.sendto(ask, (dest, DISCOVERY_PORT))
                except OSError:
                    pass
            try:
                msg, addr = s.recvfrom(64)
                if msg.startswith(b"STARTRACKER!"):
                    found = (addr[0], int(msg[12:]))
            except (OSError, ValueError):
                continue
    finally:
        s.close()
    if not found:
        raise TransferError("No PC with that code answered. Check both are on the same Wi-Fi, the code is still "
                            "showing on the other PC, and its firewall lets Star Tracker in.")
    import urllib.error
    import urllib.request
    req = urllib.request.Request(f"http://{found[0]}:{found[1]}/stsave", headers={"X-Code": code})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.read(MAX_BUNDLE + 1)
    except urllib.error.HTTPError as e:
        raise TransferError("wrong code" if e.code == 403 else f"the other PC said no ({e.code})") from e
    except OSError as e:
        raise TransferError(f"couldn't download from the other PC: {e}") from e
