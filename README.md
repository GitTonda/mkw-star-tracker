# Star Tracker

**Get 3 stars on every Mario Kart Wii cup.** Star Tracker shows the score the game hides from you while you race in Dolphin, so you know right away whether a run can still get 3 stars or whether to restart.

To get 3 stars, Mario Kart Wii wants you to **win every race and score 250 on its hidden score in each one**. Walls, falls, off-road and slow laps all cost points, and the game never shows them. Star Tracker puts that score in a small overlay at the top of your screen during Grand Prix races. It also keeps a history of your cups and shows which cup to go for next.

- **Live overlay during races**: your hidden score at your current pace, how much time you have to spare, and what you've lost (walls, off-road, falls).
- **Mini-turbo meter**: an add-on in the Shop puts a number in the game's own HUD while you drift, counting to the next mini-turbo (white, then blue, then orange). The overlay can show a bar instead.
- **Stats window**: your 3-star progress across all 32 cups (from your save file), recent cups and what cost you the stars, your weakest courses, and the next cup to aim for.
- **Move your save** to another PC over Wi-Fi (a 6-digit code) or as a file, with your history merged and Undo.
- **Garage**: what's still locked (characters, karts, bikes, cups, Mirror) and exactly how to unlock each, with your progress.
- **Run better**: measures how fast the game really runs and fixes Dolphin's settings for Mario Kart Wii in one click (with Undo).
- **Course maps**: click a course to see where on the track you hit walls, fall, go off-road or lose 1st, with the worst spots ranked.
- **Updates itself** with one click, and can go back to the previous version.
- Light on your PC: about 1–2% of one CPU core while you race, and the overlay only repaints when something changes. Reads the game only; it never changes your save or the game.

Not affiliated with Nintendo. No game files are included: you need your own copy of Mario Kart Wii running in [Dolphin](https://dolphin-emu.org).

## Install

### Windows
1. Go to the [latest release](https://github.com/GitTonda/mkw-star-tracker/releases/latest) and download **`StarTracker-…-setup.exe`**.
2. Run it. Windows may say *"Windows protected your PC"*, because the app isn't signed by a paid publisher certificate. Click **More info → Run anyway**.

You don't need Python or anything else: everything is included. It installs for your user only (no administrator rights), adds **Star Tracker** to your Start Menu, and can start it with Windows. Remove it from **Settings → Apps** like any other app; your race history is kept.

Prefer no installer? Download **`StarTracker-…-windows.zip`** instead, unzip it and double-click **`StarTracker.exe`**: it installs itself the same way.

### Linux
Paste this into a terminal:
```bash
curl -fsSL https://github.com/GitTonda/mkw-star-tracker/releases/latest/download/install.sh | sh
```
It checks what's missing (Python 3.10+ and Tk; WebKitGTK is an optional extra), shows you the one command that installs it, and asks before running it. Then **Star Tracker** is in your app menu. No root needed for the app itself.

To remove it later (your history is kept):
```bash
curl -fsSL https://github.com/GitTonda/mkw-star-tracker/releases/latest/download/install.sh | sh -s -- --uninstall
```

## First run
1. Open **Star Tracker**. A *Getting started* checklist shows what it has found so far.
2. Start **Dolphin** and **Mario Kart Wii** (US, PAL, Japanese or Korean).
3. Start any **Grand Prix**. The overlay appears at the top of the screen when the race begins.

Reading the overlay:
- **The number** is how far this race's hidden score is above or below 250 at your current pace: **+34 spare** or **−22 short**. 250 or more (and finishing 1st) keeps 3 stars alive.
- **The colour block** on the left says it at a glance: green is fine, amber is tight (one more mistake loses it), red is short.
- **The four marks** on the right are the cup's races: gold is secured, red failed, the outlined one is this race.
- **A flash** beside it for two seconds when a mistake costs points (*Wall −20*), and the result when the race ends.
- When 3 stars can't happen any more, it shows the best rank still possible (*1★ 3★ gone*) so you know to restart.

The overlay goes wherever the game is: the same screen and desktop, fullscreen or windowed. Drag it to move it, drag its bottom-right corner to resize it, right-click it for more.

## Updates
When a new version is out, a banner appears in the stats window. Press **Update now**, then **Restart now**. Your history and settings stay. If the new version doesn't start, Star Tracker goes back to the one you had. You can also go back yourself in **Settings** (the gear, top right).

Star Tracker checks for updates once a day by asking GitHub for the latest version number. Nothing about you or your games is sent. You can turn this off in Settings.

## Questions

**The overlay doesn't show up.**
It appears during Grand Prix races. Check the *Overlay during races* switch at the top of the stats window. On Windows, keep Dolphin's *Use Exclusive Fullscreen* setting off (it's off by default): exclusive fullscreen hides every other window. If you moved it off-screen, open Settings and press *Reset size and position*.

**It says "Waiting for Dolphin" while Dolphin is open.**
Start the game, not just Dolphin. On Windows, if you run Dolphin as administrator, run Star Tracker as administrator too.

**My cups and stars don't show.**
Star Tracker reads them from the game's save file. Play once so the game creates it. If your Dolphin keeps its files somewhere unusual (a portable install), the Progress section has a field for the save file's path.

**Does it slow the game down?**
No. It reads the game's memory about 10 times a second without pausing it, at low priority, and uses around 1% of one CPU core. If you switch on the overlay's mini-turbo bar, it also reads 6 bytes about 30 times a second during races, and redraws only when the bar moves a step.

**Something's wrong.**
Open **Settings → Report a problem**. It opens a GitHub issue with your app and system versions filled in (no names, friend codes or file paths). Or press **Copy diagnostics** and send that to whoever gave you the app.

## Support
Star Tracker is free. If you like it, you can [buy me a coffee on Ko-fi](https://ko-fi.com/tonders), also from **Settings → Support on Ko-fi**.

## More
- [How it works](docs/how-it-works.md): how the game scores a cup, what every part of the overlay means, window manager rules, the command line.
- [Maintaining](docs/maintaining.md): running from source and making a release.
- [Changelog](CHANGELOG.md)

MIT licensed.
