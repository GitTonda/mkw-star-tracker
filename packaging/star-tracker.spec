# PyInstaller spec for the Windows app. Build with:  pyinstaller packaging/star-tracker.spec --noconfirm
# Output: dist/StarTracker/StarTracker.exe (one folder: starts faster and trips antivirus less than one-file).
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH).parent
sys.path.insert(0, str(ROOT))
from mkw_star_tracker.install import _ico, _png  # noqa: E402

icon = Path(workpath) / "star.ico"
icon.parent.mkdir(parents=True, exist_ok=True)
icon.write_bytes(_ico(_png()))

a = Analysis(
    [str(ROOT / "packaging" / "entry.py")],
    pathex=[str(ROOT)],
    datas=[(str(ROOT / "mkw_star_tracker" / "webui"), "mkw_star_tracker/webui"),
           (str(ROOT / "mkw_star_tracker" / "fonts"), "mkw_star_tracker/fonts")],
    hiddenimports=collect_submodules("mkw_star_tracker"),
    # Not used on Windows; keep the build small. (Tk's own test/demo files aren't collected anyway.)
    excludes=["gi", "mkw_star_tracker.webview_gtk", "PIL", "numpy", "unittest", "pydoc", "doctest",
              "lib2to3", "pdb", "difflib", "tkinter.test", "test", "xmlrpc", "pydoc_data", "distutils",
              "setuptools", "pkg_resources", "multiprocessing", "concurrent", "asyncio"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="StarTracker", console=False,
          icon=str(icon), upx=False)
coll = COLLECT(exe, a.binaries, a.datas, name="StarTracker", upx=False)
