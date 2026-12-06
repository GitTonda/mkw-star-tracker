# Maintaining Star Tracker

## Run from source
```bash
git clone https://github.com/GitTonda/mkw-star-tracker
cd mkw-star-tracker
python3 -m mkw_star_tracker            # the app
python3 -m mkw_star_tracker install    # add this checkout to your app menu
python3 -m unittest                    # tests
```
Python 3.10+ and Tk. Pillow (smoother overlay) and WebKitGTK (native stats window on Linux) are optional. A source checkout never updates itself: it shows that an update exists, and you `git pull`.

## Make a release
1. Write what changed under a new heading in `CHANGELOG.md`, for example `## 1.1.0`. Friends read this in the app's *What's new*, so write it for them.
2. Run:
   ```bash
   python tools/release.py 1.1.0
   git push --follow-tags
   ```
   `release.py` checks the tree is clean and the tests pass, sets `__version__`, commits and tags `v1.1.0`. If the changelog section is missing it adds an empty one and stops.
3. GitHub Actions (`.github/workflows/release.yml`) then:
   - runs the tests and checks the tag matches `__version__`;
   - builds `StarTracker-1.1.0-windows.zip` with PyInstaller (`packaging/star-tracker.spec`), smoke-tests the exe (`--version`, `--selftest`), and wraps it in `StarTracker-1.1.0-setup.exe` with Inno Setup (`packaging/star-tracker.iss`);
   - zips the source as `mkw-star-tracker-1.1.0.zip` (what Linux installs);
   - writes `SHA256SUMS`, attaches `install.sh`, and publishes the release with the changelog section as notes.
4. Within a day, everyone's app shows the update banner.

A tag with a suffix (`v1.1.0-rc1`) is published as a pre-release. The app ignores pre-releases, so use one to try a build before everyone gets it.

## Release assets
| File | Used by |
|---|---|
| `StarTracker-<v>-setup.exe` | Windows installer (per user, no admin); installs into the same `versions\<v>` folder the updater uses |
| `StarTracker-<v>-windows.zip` | Windows in-app updates and the no-installer download (contains `StarTracker/StarTracker.exe`) |
| `mkw-star-tracker-<v>.zip` | `install.sh` and Linux in-app updates (the `mkw_star_tracker` package) |
| `install.sh` | `curl … /releases/latest/download/install.sh \| sh` |
| `SHA256SUMS` | checked by the installer and the updater before anything is unpacked |

Don't rename these: the updater looks for them by name.

## Where things are installed
- Windows: `%LOCALAPPDATA%\StarTracker\versions\<v>\StarTracker\StarTracker.exe`, Start Menu shortcut, optional Startup shortcut. Setup.exe adds its uninstaller (`unins000.exe`) and the Settings → Apps entry in `%LOCALAPPDATA%\StarTracker`.
- Every push to `main` and every pull request also builds the Windows app and Setup.exe, installs and uninstalls it on the runner, and keeps the Setup.exe as a run artifact (`windows-build`) to try on a real PC.
- Linux: `~/.local/share/mkw-star-tracker/versions/<v>/`, launcher `~/.local/bin/star-tracker`, menu entry `~/.local/share/applications/mkw-star-tracker.desktop`.
- `versions/state.json` records the current and previous version; the updater keeps those two and removes older ones.
