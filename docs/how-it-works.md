# How Star Tracker works

The technical side: how the game scores a cup, what the in-game score shows, how it reads Dolphin, and how the code is laid out. For installing and using it, see the [README](../README.md).

## The stats window
The stats window is a local web page, served only on 127.0.0.1 and accepting only requests from itself, shown in an app window. The window comes from, in order:
1. **WebKitGTK** (Linux): a native app window.
2. **Chrome, Chromium, Brave, Edge or Vivaldi**: a borderless `--app` window. Edge is always there on Windows.
3. **Your default browser**: a normal tab with a Quit button.

**Look ("Delta")**: one dark palette and the Barlow / Barlow Condensed fonts (OFL, bundled in `mkw_star_tracker/fonts/`, loaded for the app only, nothing installed), used by the page only (`:root` in `webui/index.html`). Course art is your own driving line: `/api/outlines` gives one lap of your latest race on each course, 64 points.

**Run better**: the game's race timer advances one frame per emulated frame, so frames per real second against 59.94 (or 50 for a PAL game in 50 Hz mode, worked out from the race) is the real game speed; a frozen timer is a pause, not a slowdown (`perf.py`). Dolphin's settings are read in its own layer order (defaults, `Config/Dolphin.ini` and `GFX.ini`, then `GameSettings/RMC.ini` and `RMCE01.ini`), and its window title says what the running game uses ("JIT64 SC | OpenGL"). Changes go only into the game's own `GameSettings/<id>.ini` (read at game boot), keeping every other line, with a backup in the app's data folder for Undo (`dolphincfg.py`). What gets recommended is only what's known to be safe for Mario Kart Wii (`tweaks.py`).

**Garage**: unlocks are two big-endian u32 at RKPD+0x30 (absolute bit N in word N>>5, mask 1<<(N&31)): characters and Mii outfits in bits 0-13, cups won that open the next one (Flower, Star, Banana, Leaf; one bit per class) in 14-29, 50cc bikes and 100cc karts in 30-31, the 18 vehicles in 34-51, Mirror in 52. Bit map from Pulsar `RKPD.hpp`/`LicenseMgr.hpp` and mkw-sp `SaveManager` (its unlock-all value `FFFFFFFF 031FFFFC` matches), checked on a real save; conditions from MarioWiki. Progress uses the cup trophies and ranks, time-trial records, total races, the staff ghosts beaten (popcount of RKPD+0x0C) and, for the online alternatives, RKPD+0x98/0x9C and 0xA8/0xAC (unverified). `unlocks.py`.

**Move your save** (`transfer.py`): a `.stsave` is a zip of `manifest.json` (region, app version, device, the save's SHA-256), `rksys.dat` and a consistent copy of `history.db`. Importing checks it's a real Mario Kart Wii save (size, header, parses, hash matches), refuses while Dolphin runs, copies the current save to `save-backups/` (Undo restores it) and merges the history: cups, races, maps and speeds this PC doesn't have, never replacing anything. Over the network the sender answers a UDP question on port 47811 carrying a hash of the code with its TCP port, and serves the bundle once to whoever sends the right 6-digit code, for two minutes; five wrong codes close it. Exporting a transfer file writes it straight to `~/Downloads` and opens the folder. Importing a save (and, on Windows or without a file picker, a texture-pack `.zip`) uses an upload button in the page (`/api/upload/<kind>`). On Windows the firewall may ask to allow Star Tracker on private networks the first time you send.

**Save file**: the license data comes from `rksys.dat` in Dolphin's Wii NAND. The app finds it on Linux (including Flatpak), Windows and macOS, and only ever reads it.

**History** is a SQLite file, written only when a race or cup ends:
- Linux: `~/.local/share/mkw-star-tracker/history.db`
- Windows: `%APPDATA%\mkw-star-tracker\`
- macOS: `~/Library/Application Support/mkw-star-tracker/`

Settings live in `~/.config/mkw-star-tracker/`, `%APPDATA%\mkw-star-tracker\` or `~/Library/Application Support/mkw-star-tracker/`. A log (`star-tracker.log`) sits next to the history.

## Updates
Installed copies live side by side in a `versions` folder (`%LOCALAPPDATA%\StarTracker\versions` on Windows, `~/.local/share/mkw-star-tracker/versions` on Linux), and the Start Menu shortcut or `~/.local/bin/star-tracker` points at one of them.

Once a day the app asks GitHub's API for the latest release. The request is anonymous and carries only `StarTracker/<version>` as its user agent. When you press *Update now* it downloads the zip for your system and the release's `SHA256SUMS`, only from this repository's release URLs, checks the hash, unpacks the new version next to the old one and points the launcher at it. On restart, the old copy waits up to 30 seconds for the new one to report that it started. If it doesn't, the launcher goes back to the old version, which starts again. Settings has *Go back to <previous version>* for the last version you had. A copy run from a git checkout is never changed; it only shows that an update exists.

## Command line
```bash
python3 -m mkw_star_tracker              # the app: stats window + in-game score
python3 -m mkw_star_tracker --probe      # one snapshot of game state, for debugging
python3 -m mkw_star_tracker --save PATH  # use a specific rksys.dat (portable Dolphin)
python3 -m mkw_star_tracker --verbose    # also print the log to the console
python3 -m mkw_star_tracker install      # app-menu launcher for this copy
```
The Wii Wheel and auto-drift bonuses are detected after your first race; `--wheel` / `--auto-drift` force them.

## How the game scores a cup (from the decompiled game)
Every Grand Prix gives two scores:
1. **GP points**, the visible ones: 15 for 1st, then 12, 10, 8, 7, 6, 5, 4, 3, 2, 1, 0.
2. **Hidden score**: worked out at the end of each race, **clamped to −50…250**, and added up over the 4 races (max 1000).

Hidden score for one race:
```
1000 × (target − your time) / target       time: the big one
+ 150 × (time in 1st) / target             leading early pays
+ 25 rocket start, + 2 per mini-turbo, + 5 per item hit on a rival
− 20 per wall bonk (only hard hits that make the bonk sound)
− 30 per obstacle hit (Chain Chomp, Goomba, cars…)
− 70 per fall (Lakitu rescue)
− 20 per second off-road (not while boosting or invincible)
+ 10 Wii Wheel, + 25 automatic drift, + a small AI bonus (100cc/150cc only)
```
"Target" is a fixed per-course, per-class time from the game file `ranktimeGP.krt` (150cc and Mirror share it). Times are counted from the start of the countdown, which the tracker accounts for.

**Final rank** (the game's `computeGpRank`):
- hidden ≥1000 → a = 0, ≥700 → 1, ≥400 → 2, ≥200 → 3, otherwise 4
- points ≥60 → b = 0, ≥52 → 1, ≥40 → 2, ≥20 → 3, otherwise 4
- **rank = a + b** (capped at 7): 0 = 3 stars, 1 = 2 stars, 2 = 1 star, 3…7 = A…E

So **3 stars needs a = 0 and b = 0: win all 4 races and score 250 in every one of them**. Because each race is capped at 250, a great race can't make up for a weak one. Nearly 3 stars (a 2-star cup) means either one race below 250, or one race not won.

## Reading the in-game score
The score is drawn by the **Star Tracker Score** add-on (Shop) inside the game's own race HUD. The first time you press Play, Star Tracker switches it on. What it shows is worked out in `hud.py` (pure, tested) and written to the add-on by `ingame.py`.

It is one coloured number:
- **Pace**: this race's hidden score at your current pace, as points to spare or short of 250. It projects your finish time from how far through the race you are, assuming you stay in 1st and pick up no more bonuses or penalties. Early in lap 1 it shows the time to **finish by** instead.
- **Colour**: green-ish = OK, yellow = tight (under +15) or not in 1st, red = behind.
- **3★**: in gold when the cup is won with 3 stars.
- **Results**: the race score, once the race ends.
- **Flashes**: brief, for what you just lost: wall −20, hit −30, fall −70.
- **Time Trials**: the margin against the target time.
- **Out of reach**: once an earlier race failed or 250 can't be reached this race, it shows the best rank still possible (game's own formula, perfect races from here).

**Speedometer and Mini-turbo meter** are separate Shop add-ons, also drawn in the game HUD. They stack from the bottom: speed, score, mini-turbo. The mini-turbo charge grows 2 units a frame, 5 with the stick held into the turn (the game's `KartMove::calcMtCharge`, read at `KartMove+0xFC`). Codes are in `tools/hudcodes.py`.

**Mailbox**: Star Tracker writes only inside the score add-on's own small mailbox in the code area, never game memory. The add-on reads it and draws.

The stats window shows the same numbers with the loss breakdown.

## Performance
- **Memory reads**: it reads Dolphin's memory without pausing it. It resolves the pointer chain once per race and fetches each struct in one read, so about 9 small reads per update.
- **Polling**: a plain loop (no GUI toolkit) that polls about 10 times a second during races and 2 times a second otherwise. While Dolphin or the game isn't running, it checks again only every 2 seconds.
- **Priority**: it runs at lowered CPU priority (`nice 10` / below-normal on Windows).
- **Measured**: about 1.3% of one CPU core during a race, and about 44 MB of memory when idle.

## Course maps
While you race, the app also reads the kart's position (KartObject → KartBody → VehicleDynamics, from TASLabz/mkw-scripts). It keeps a thinned driving line and, whenever one of the game's penalty counters goes up, saves where it happened: a wall bonk (−20), an obstacle hit (−30), a fall (−70, placed where you were just before dropping), each stretch off-road (−1 per 3 frames) and the moment you lost 1st. These go in the `race_traces` table, one row per race.

A course's map is drawn top-down from the game's x and z coordinates. The line is your latest race there, so no game art is used. Mistakes within about 1,500 units of each other (roughly a corner) from up to your last 30 races are grouped into hot spots, ranked by points lost. 50cc, 100cc and 150cc share a map; Mirror has its own.

**3D map.** The course itself comes from your own disc, never from the app: `disc.py` opens the image Dolphin's game list points at (read-only) and `course3d.py` takes `Race/Course/<name>.szs` (Yaz0 → U8 archive → `course.kcl`) and turns the collision prisms into triangles, coloured by surface (road, off-road, boost, wall; invisible walls and triggers left out). Formats from mkwiiki.org (formerly wiki.tockdom.com) and Dolphin's `docs/WiaAndRvz.md`. Only images that keep the game data decrypted can be read without Nintendo's keys, which the app doesn't ship: NKit ISO and RVZ/WIA (Zstandard chunks, Dolphin's default, need Python 3.14, which the Windows app bundles); the tools also take an extracted folder (`files/Race/Course`). The mesh is quantised to 16 bits and cached in `courses/` in the data folder, so the disc is read once per course (about a second). `/api/mesh?course=N` serves it; `webui/map3d.js` draws it with plain WebGL (no library). `tools/check_course3d.py` decodes all 32 courses and checks that your recorded lines fall on them.

The finish line and start position come from the course's `course.kmp` (KTPT start point, and the CKPT checkpoint of type 0, whose left and right ends are the finish line); the mesh cache is versioned, so meshes cached by an older version are read again.

The runs on it come from Time Trials (`ttlines.py`, table `tt_runs`: every one of your runs, pruned to the last 20 plus your fastest, and the longest recording of each ghost). Each point keeps the race clock in frames, and each run keeps where its mini-turbos fired: the drift state at KartMove + 0xFC (0 none, 1 drifting, 2 blue charge, 3 orange) dropping from 2 or 3 is a blue or orange mini-turbo. Rows from 1.13.0's `tt_lines` table are moved into `tt_runs` at start. The page works the rest out from the line and the mesh: jumps (points well above the ground under them), boost panels (the surface under the line), laps (crossings of the finish line), and plays the runs back by their clocks. An RKG ghost holds only controller inputs (0x88-byte header, then inputs), so a line can't be read from a ghost file without the game's physics. Instead the app reads the ghost's kart while you race it: the racer whose RaceConfig player type is 3, through the same KartObject chain as yours. What the ghost is comes from the RKG headers the game keeps after RaceConfig's three scenarios (RaceConfig + 0x23F0, two 0x2800-byte buffers): type 0x25 staff, 0x26 expert staff, 2 world record, 1 your best; otherwise its finish time is matched against the staff times. The line is saved when you finish, and again at the next run if the ghost drove on further. The map shows your best, the fastest staff ghost and the fastest other ghost. `tools/check_ghost.py` prints all of this live.

## Permissions
- **Linux**: it reads through Dolphin's own shared-memory file descriptor, so it runs as your normal user. Only if that fails does it fall back to `/proc/<pid>/mem`, which needs `sudo sysctl kernel.yama.ptrace_scope=0` or `sudo`.
- **Windows**: none, as long as Dolphin and the tracker run as the same user.
- **macOS**: run with `sudo`.

## Accuracy
- **Same code as the game**: the per-race formula and the rank thresholds are taken from the decompiled game (`RaceManagerPlayer::updateGpRankScore`, `RaceConfig::Player::computeGpRank`).
- **Checked against the game's machine code**: `tools/check_rank.py` runs the game's `updateGpRankScore` time code in a PowerPC emulator (`uv run --with unicorn python tools/check_rank.py`). The time term uses single precision like the Wii, and the counters are 16-bit as the game reads them. The rank thresholds (1000/700/400/200 hidden, 60/52/40/20 points) and `ranktimeGP.krt` were checked against a memory dump.
- **Checked live**: a 50cc race the tracker scored 197 was recorded by the game as exactly 197.
- **Wheel and auto-drift**: those two bonuses aren't readable from memory. After each race the tracker compares its number with the game's; an exact gap of 10, 25 or 35 tells it which one you use.
- **Projection limits**: the pace number is a projection. It assumes you stay in 1st and earn nothing more, so mini-turbos still to come only make it better.

## Layout
```
mkw_star_tracker/
  rank.py, krt.py      scoring math, rank formula, pace projection, course target times (pure)
  game.py              MKWii memory layout -> Snapshot (cached, bulk reads)
  view.py              Tracker (+ race/cup events), best-rank -> View (UI-independent)
  ttview.py            Time Trial view (margin against the target time)
  savefile.py          rksys.dat reader: licenses, cup ranks, time trials
  history.py           SQLite history + Recorder
  app.py               app shell: main loop, snapshot for the page, commands
  web.py, webui/       local server (also /api/upload/<kind>, /api/mesh) + the stats page (HTML/CSS/JS), art.js track maps and cup icons, map3d.js 3D course map
  disc.py, course3d.py read course meshes from your own disc image (NKit, RVZ/WIA, folder)
  ttlines.py           Time Trial runs: yours and the ghost's, with the race clock and mini-turbos
  fonts/               Barlow fonts (bundled, used by the web page only)
  coach.py             next target + milestones
  webview_gtk.py       native window for the page (WebKitGTK)
  hud.py               what the in-game score shows (pure): number, state, flashes
  ingame.py            writes it to the in-game mailbox
  install.py           launchers (app menu, Start Menu, autostart) + generated icon
  updater.py           update check, verified download, version switch and rollback
  dolphin/             memory backends: linux.py, windows.py, macos.py
```

## Sources
- Scoring and rank code: doldecomp/mkw (`RaceManager.cpp`, `RaceConfig.cpp`), MiniBandit/MKW-3DS
- Pointers and struct offsets: TASLabz/mkw-scripts, SeekyCt/mkw-structures
- Mini-turbo charge rules: vabold/Kinoko (`KartMove::calcMtCharge`, `KartMoveBike::calcMtCharge`)
- Memory scanning approach: aldelaro5/dolphin-memory-engine
- Save file format: mkwiiki.org/wiki/Rksys.dat, TeamWheelWizard/WheelWitch

## Tests
```bash
python3 -m unittest
```
See [maintaining.md](maintaining.md) for releases.
