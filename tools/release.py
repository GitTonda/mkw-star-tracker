"""Cut a release: python tools/release.py 1.1.0

1. Checks the working tree is clean and the tests pass.
2. Sets __version__ and makes sure CHANGELOG.md has a "## 1.1.0" section
   (if it doesn't, adds an empty one and stops so you can fill it in).
3. Commits "Release v1.1.0" and creates the tag v1.1.0.

Then `git push --follow-tags` and GitHub Actions builds and publishes it.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INIT = ROOT / "mkw_star_tracker" / "__init__.py"
CHANGELOG = ROOT / "CHANGELOG.md"


def git(*args: str, check: bool = True) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, check=check, capture_output=True, text=True).stdout.strip()


def main() -> int:
    if len(sys.argv) != 2 or not re.fullmatch(r"\d+\.\d+\.\d+(-[0-9A-Za-z.]+)?", sys.argv[1]):
        print(__doc__)
        return 2
    v = sys.argv[1]
    if git("tag", "-l", f"v{v}"):
        print(f"v{v} already exists.")
        return 1
    log = CHANGELOG.read_text()
    if not re.search(rf"^## {re.escape(v)}\s*$", log, re.M):
        CHANGELOG.write_text(log.replace("# Changelog\n", f"# Changelog\n\n## {v}\n\n- \n", 1))
        print(f"Added a '## {v}' section to CHANGELOG.md. Write what changed (friends read it in the app), then run this again.")
        return 1
    dirty = [l for l in git("status", "--porcelain").splitlines() if not l.endswith(("CHANGELOG.md", "__init__.py"))]
    if dirty:
        print("Commit or stash these first:\n" + "\n".join(dirty))
        return 1
    if subprocess.run([sys.executable, "-m", "unittest", "-q"], cwd=ROOT).returncode:
        print("Tests failed; not releasing.")
        return 1
    INIT.write_text(re.sub(r'__version__ = "[^"]*"', f'__version__ = "{v}"', INIT.read_text()))
    git("add", str(INIT), str(CHANGELOG))
    git("commit", "-m", f"Release v{v}")
    git("tag", "-a", f"v{v}", "-m", f"Star Tracker {v}")
    print(f"Tagged v{v}. Publish it with:\n  git push --follow-tags")
    return 0


if __name__ == "__main__":
    sys.exit(main())
