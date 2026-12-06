"""One-click updates from GitHub Releases, with a way back.

Installed copies live side by side in versions/<version>/ (Windows: under
%LOCALAPPDATA%\\StarTracker, Linux: under the data folder). The launcher (Start
Menu shortcut or ~/.local/bin/star-tracker) points at one of them. Updating:

  1. ask the GitHub API for the latest release (anonymous, no personal data);
  2. download this platform's zip and SHA256SUMS, only from this repo's release URLs;
  3. check the hash, unpack to versions/<new>/, point the launcher at it;
  4. quit, start the new version and wait up to 30 s for it to say it started.
     If it doesn't, the launcher goes back to the old version, which restarts.

The previous version is kept so Settings can go back to it; older ones are removed.
A plain source checkout (a developer's) is never changed: it only gets told.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import shutil
import subprocess
import sys
import time
import urllib.request
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from . import REPO, __version__
from .config import data_dir

log = logging.getLogger(__name__)

API_LATEST = f"https://api.github.com/repos/{REPO}/releases/latest"
DOWNLOAD_PREFIX = f"https://github.com/{REPO}/releases/download/"
RELEASES_PAGE = f"https://github.com/{REPO}/releases"
CHECK_EVERY_S = 24 * 3600
START_TIMEOUT_S = 30
USER_AGENT = f"StarTracker/{__version__}"


# ---------- where things live ----------
def install_root() -> Path:
    if sys.platform == "win32":
        return Path((os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")) / "StarTracker"
    return data_dir()


def versions_dir() -> Path:
    return install_root() / "versions"


def _state_path() -> Path:
    return versions_dir() / "state.json"


def load_state() -> dict:
    try:
        return json.loads(_state_path().read_text())
    except (OSError, ValueError):
        return {}


def save_state(state: dict) -> None:
    p = _state_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2))
    os.replace(tmp, p)


def install_kind() -> str:
    """windows: the installed exe; managed: installed by install.sh; portable: an exe not
    installed yet (first run); source: anything else, e.g. a git checkout."""
    vd = versions_dir().resolve()
    if getattr(sys, "frozen", False):
        return "windows" if vd in Path(sys.executable).resolve().parents else "portable"
    pkg = Path(__file__).resolve().parent.parent
    return "managed" if vd in pkg.parents else "source"


def can_self_update(kind: str | None = None) -> bool:
    return (kind or install_kind()) in ("windows", "managed")


# ---------- versions ----------
def parse_version(v: str) -> tuple:
    """'v1.2.3' -> (1, 2, 3, 1, ''); a pre-release ('1.2.3-rc1') sorts before the release."""
    v = v.strip().lstrip("vV")
    core, _, pre = v.partition("-")
    nums = []
    for part in core.split("."):
        digits = "".join(ch for ch in part if ch.isdigit())
        nums.append(int(digits) if digits else 0)
    while len(nums) < 3:
        nums.append(0)
    return (*nums[:3], 0 if pre else 1, pre)


def is_newer(candidate: str, current: str = __version__) -> bool:
    return parse_version(candidate) > parse_version(current)


def asset_name(kind: str, version: str) -> str:
    version = version.lstrip("vV")
    if kind in ("windows", "portable"):
        return f"StarTracker-{version}-windows.zip"
    return f"mkw-star-tracker-{version}.zip"


@dataclass
class Release:
    version: str
    notes: str
    page: str
    assets: dict = field(default_factory=dict)  # name -> download URL


def parse_release(data: dict) -> Release | None:
    tag = data.get("tag_name") or ""
    if not tag or data.get("draft") or data.get("prerelease"):
        return None
    assets = {}
    for a in data.get("assets") or []:
        url = a.get("browser_download_url") or ""
        if a.get("name") and url.startswith(DOWNLOAD_PREFIX):  # never follow a link elsewhere
            assets[a["name"]] = url
    page = data.get("html_url") or RELEASES_PAGE
    if not page.startswith(f"https://github.com/{REPO}/"):
        page = RELEASES_PAGE
    return Release(tag.lstrip("vV"), (data.get("body") or "").strip()[:8000], page, assets)


def _get(url: str, timeout: float = 15) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT,
                                               "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def fetch_latest(get=_get) -> Release | None:
    return parse_release(json.loads(get(API_LATEST)))


# ---------- download, verify, unpack ----------
class UpdateError(Exception):
    pass


def expected_hash(sums: str, name: str) -> str:
    for line in sums.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[-1].lstrip("*") == name:
            return parts[0].lower()
    raise UpdateError(f"{name} is not listed in SHA256SUMS")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def download(url: str, dest: Path, progress=None, timeout: float = 30) -> None:
    if not url.startswith(DOWNLOAD_PREFIX):
        raise UpdateError("refusing to download from outside the project's releases")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as r, open(dest, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        done = 0
        while True:
            block = r.read(1 << 16)
            if not block:
                break
            f.write(block)
            done += len(block)
            if progress and total:
                progress(done / total)


def safe_extract(zip_path: Path, dest: Path) -> None:
    """Unpack, refusing any entry that would land outside dest."""
    dest = dest.resolve()
    with zipfile.ZipFile(zip_path) as z:
        for info in z.infolist():
            target = (dest / info.filename).resolve()
            if target != dest and dest not in target.parents:
                raise UpdateError(f"unsafe path in the download: {info.filename}")
        z.extractall(dest)


def unpack(zip_path: Path, version: str) -> Path:
    vd = versions_dir()
    final = vd / version
    tmp = vd / f".{version}.partial"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    try:
        safe_extract(zip_path, tmp)
        shutil.rmtree(final, ignore_errors=True)
        os.replace(tmp, final)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    return final


def fetch_and_unpack(release: Release, kind: str, progress=None) -> Path:
    name = asset_name(kind, release.version)
    if name not in release.assets or "SHA256SUMS" not in release.assets:
        raise UpdateError(f"this release has no {name}")
    vd = versions_dir()
    vd.mkdir(parents=True, exist_ok=True)
    zpath = vd / f".{name}.download"
    try:
        sums = _get(release.assets["SHA256SUMS"]).decode("utf-8", "replace")
        want = expected_hash(sums, name)
        download(release.assets[name], zpath, progress)
        if sha256(zpath) != want:
            raise UpdateError("the download is damaged (checksum mismatch); nothing was changed")
        return unpack(zpath, release.version)
    finally:
        try:
            zpath.unlink()
        except OSError:
            pass


# ---------- switching versions ----------
def entry_point(kind: str, vdir: Path) -> Path:
    """What the launcher runs for an installed version."""
    if kind == "windows":
        return vdir / "StarTracker" / "StarTracker.exe"
    return vdir  # managed: put on PYTHONPATH


def launch_command(kind: str, vdir: Path) -> tuple[list[str], dict]:
    if kind == "windows":
        return [str(entry_point(kind, vdir))], {}
    env = dict(os.environ, PYTHONPATH=str(vdir))
    return [sys.executable, "-m", "mkw_star_tracker"], env


def switch_to(kind: str, version: str, point=None) -> dict:
    """Point the launcher at versions/<version>; remember where we came from."""
    vdir = versions_dir() / version
    if not vdir.is_dir():
        raise UpdateError(f"version {version} is not installed")
    if point is None:
        from .install import point_launcher as point
    point(kind, vdir)
    state = load_state()
    if state.get("current") != version:
        state["previous"], state["current"] = state.get("current") or __version__, version
    state.pop("healthy", None)
    save_state(state)
    return state


def prune() -> None:
    """Keep only the current and previous versions."""
    vd = versions_dir()
    state = load_state()
    keep = {state.get("current"), state.get("previous")}
    if not vd.is_dir():
        return
    for d in vd.iterdir():
        if d.is_dir() and d.name not in keep and not d.name.startswith("."):
            shutil.rmtree(d, ignore_errors=True)


def mark_started() -> None:
    """Called once the app is up: tells a waiting updater the new version works."""
    kind = install_kind()
    if kind not in ("windows", "managed"):
        return
    state = load_state()
    if kind == "managed" and state.get("current") == __version__:
        from .install import refresh_launcher
        refresh_launcher(Path(__file__).resolve().parent.parent)
    if state.get("current") == __version__ and state.get("healthy") != __version__:
        state["healthy"] = __version__
        try:
            save_state(state)
        except OSError:
            pass


def hand_over(kind: str, version: str, fallback: str, timeout: float = START_TIMEOUT_S) -> bool:
    """Start versions/<version> and wait for it to report in. If it doesn't, go back to
    <fallback> and start that instead. Runs after the old app has shut down."""
    vdir = versions_dir() / version
    cmd, env = launch_command(kind, vdir)
    log.info("starting %s", version)
    try:
        proc = _spawn(cmd, env, vdir)
    except OSError as e:
        log.error("could not start %s: %s", version, e)
        proc = None
    deadline = time.monotonic() + timeout
    while proc is not None and time.monotonic() < deadline:
        if load_state().get("healthy") == version:
            prune()
            return True
        if proc.poll() is not None and proc.returncode != 0:
            break
        time.sleep(0.5)
    log.error("version %s did not start; going back to %s", version, fallback)
    if proc is not None and proc.poll() is None:
        proc.terminate()
    state = switch_to(kind, fallback)
    state["bad"] = version
    save_state(state)
    cmd, env = launch_command(kind, versions_dir() / fallback)
    try:
        _spawn(cmd, env, versions_dir() / fallback)
    except OSError as e:
        log.error("could not restart %s: %s", fallback, e)
    return False


def _spawn(cmd: list[str], env: dict, cwd: Path) -> subprocess.Popen:
    kw: dict = {"cwd": str(cwd), "env": env or None, "stdin": subprocess.DEVNULL,
                "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    if sys.platform == "win32":
        kw["creationflags"] = 0x00000008 | 0x00000200  # DETACHED_PROCESS | NEW_PROCESS_GROUP
    else:
        kw["start_new_session"] = True
    return subprocess.Popen(cmd, **kw)


# ---------- the app's view of it ----------
class Updater:
    """Holds the update state shown in the stats window. Network work runs on a
    background thread; the Tk thread only reads .status() and calls the actions."""

    def __init__(self, cfg: dict) -> None:
        self.cfg = cfg
        self.kind = install_kind()
        self.release: Release | None = None
        self.state = "idle"        # idle | checking | available | downloading | ready | error | current
        self.progress = 0.0
        self.error = ""
        self.checked_at = 0.0
        self.ready_version = ""
        self._busy = False

    def enabled(self) -> bool:
        return bool(self.cfg.get("update_checks", True))

    def due(self) -> bool:
        return self.enabled() and not self._busy and time.time() - self.checked_at > CHECK_EVERY_S

    def check(self) -> None:
        self._run(self._check)

    def _check(self) -> None:
        self.state, self.error = "checking", ""
        try:
            rel = fetch_latest()
        except Exception as e:  # offline, rate-limited, no releases yet: try again tomorrow
            log.info("update check failed: %s", e)
            if getattr(e, "code", None) == 404:  # no release published yet
                self.release, self.state, self.checked_at = None, "current", time.time()
                return
            self.state, self.error = "idle", "Couldn't reach GitHub. Check your connection."
            self.checked_at = time.time()
            return
        self.checked_at = time.time()
        bad = load_state().get("bad")
        if rel and is_newer(rel.version) and rel.version != bad:
            self.release, self.state = rel, "available"
            log.info("update available: %s", rel.version)
        else:
            self.release, self.state = None, "current"

    def download(self) -> None:
        if self.release and can_self_update(self.kind):
            self._run(self._download)

    def _download(self) -> None:
        rel = self.release
        self.state, self.progress, self.error = "downloading", 0.0, ""
        try:
            fetch_and_unpack(rel, self.kind, lambda f: setattr(self, "progress", f))
            switch_to(self.kind, rel.version)
            self.ready_version, self.state = rel.version, "ready"
            log.info("update %s unpacked and selected", rel.version)
        except Exception as e:
            log.exception("update failed")
            self.state = "error"
            self.error = str(e) if isinstance(e, UpdateError) else "The download failed. Try again later."

    def _run(self, fn) -> None:
        import threading
        if self._busy:
            return
        self._busy = True

        def go():
            try:
                fn()
            finally:
                self._busy = False
        threading.Thread(target=go, name="updater", daemon=True).start()

    def previous(self) -> str | None:
        if not can_self_update(self.kind):
            return None
        prev = load_state().get("previous")
        return prev if prev and prev != __version__ and (versions_dir() / prev).is_dir() else None

    def status(self) -> dict:
        rel = self.release
        skipped = self.cfg.get("skip_version")
        return {
            "version": __version__,
            "kind": self.kind,
            "can_update": can_self_update(self.kind),
            "enabled": self.enabled(),
            "state": self.state,
            "progress": round(self.progress, 3),
            "error": self.error,
            "latest": rel.version if rel else None,
            "notes": rel.notes if rel else "",
            "skipped": bool(rel and skipped == rel.version),
            "previous": self.previous(),
        }
