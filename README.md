# Star Tracker

**Get 3 stars on every Mario Kart Wii cup.** Star Tracker shows the score the game hides from you while you race in Dolphin, so you know right away whether a run can still get 3 stars or whether to restart.

To get 3 stars, Mario Kart Wii wants you to **win every race and score 250 on its hidden score in each one**. Walls, falls, off-road and slow laps all cost points, and the game never shows them. Star Tracker shows that score inside the game's own race HUD. It also keeps a history of your cups and shows which cup to go for next.

- **Score in the game's HUD**: the *Star Tracker Score* add-on (Shop) shows your hidden score at your current pace as one coloured number, and flashes what you just lost (walls, hits, falls).
- **Speedometer and Mini-turbo meter**: two more Shop add-ons drawn in the game's HUD. The mini-turbo meter counts to the next mini-turbo while you drift (white, then blue, then orange).
- **60 FPS with 3 or 4 players**: a Shop add-on that keeps split-screen as smooth as playing alone.
- **Stats window**: your 3-star progress across all 32 cups (from your save file), recent cups and what cost you the stars, your weakest courses, and the next cup to aim for.
- **Move your save** to another PC over Wi-Fi (a 6-digit code) or as a file, with your history merged and Undo.
- **Garage**: what's still locked (characters, karts, bikes, cups, Mirror) and exactly how to unlock each, with your progress.
- **Run better**: measures how fast the game really runs and fixes Dolphin's settings for Mario Kart Wii in one click (with Undo).
- **Course maps**: click a course to see where on the track you hit walls, fall, go off-road or lose 1st, with the worst spots ranked.
- **Updates itself** with one click, and can go back to the previous version.
- Light on your PC: about 1–2% of one CPU core while you race, and about 44 MB of memory when idle. It never changes your save. The only thing it writes to the game is the small mailbox of its own HUD add-on.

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
It checks what's missing (Python 3.10+; WebKitGTK is an optional extra for a native stats window), shows you the one command that installs it, and asks before running it. Then **Star Tracker** is in your app menu. No root needed for the app itself.

To remove it later (your history is kept):
```bash
curl -fsSL https://github.com/GitTonda/mkw-star-tracker/releases/latest/download/install.sh | sh -s -- --uninstall
```

## First run
1. Open **Star Tracker**. A *Getting started* checklist shows what it has found so far.
2. Start **Dolphin** and **Mario Kart Wii** (US, PAL, Japanese or Korean).
3. Press **Play** in the stats window the first time. It switches on the *Star Tracker Score* add-on for you.
4. Start any **Grand Prix**. The score appears in the game's race HUD.

Reading the score:
- **The number** is how many points you have to spare (or are short of) against 250 at your current pace. 250 or more (and finishing 1st) keeps 3 stars alive.
- **The colour** says it at a glance: green is fine, yellow is tight (one more mistake loses it), red is behind.
- **A brief flash** shows what you just lost: wall −20, hit −30, fall −70.
- **On the results** it shows the race score. **3★** in gold means the cup is won with 3 stars.
- **In Time Trials** it shows your margin against the target time.

The speedometer and mini-turbo meter are separate add-ons. With all three on, they stack from the bottom: speed, score, mini-turbo.

## Updates
When a new version is out, a banner appears in the stats window. Press **Update now**, then **Restart now**. Your history and settings stay. If the new version doesn't start, Star Tracker goes back to the one you had. You can also go back yourself in **Settings** (the gear, top right).

Star Tracker checks for updates once a day by asking GitHub for the latest version number. Nothing about you or your games is sent. You can turn this off in Settings.

## Questions

**The score doesn't show in the game.**
Press **Play** in the stats window once: that switches on the *Star Tracker Score* add-on. Then start the game from there. You can check the add-on in the Shop.

**It says "Waiting for Dolphin" while Dolphin is open.**
Start the game, not just Dolphin. On Windows, if you run Dolphin as administrator, run Star Tracker as administrator too.

**My cups and stars don't show.**
Star Tracker reads them from the game's save file. Play once so the game creates it. If your Dolphin keeps its files somewhere unusual (a portable install), the Progress section has a field for the save file's path.

**Does it slow the game down?**
No. It reads the game's memory about 10 times a second during races (twice a second otherwise) without pausing it, at low priority, and uses around 1% of one CPU core. It writes only into its HUD add-on's own small mailbox in the code area, never into game memory.

**Something's wrong.**
Open **Settings → Report a problem**. It opens a GitHub issue with your app and system versions filled in (no names, friend codes or file paths). Or press **Copy diagnostics** and send that to whoever gave you the app.

## Support
Star Tracker is free. If you like it, you can [buy me a coffee on Ko-fi](https://ko-fi.com/tonders), also from **Settings → Support on Ko-fi**.

## More
- [How it works](docs/how-it-works.md): how the game scores a cup, what the in-game score shows, the command line.
- [Maintaining](docs/maintaining.md): running from source and making a release.
- [Changelog](CHANGELOG.md)

MIT licensed.
