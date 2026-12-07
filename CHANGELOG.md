# Changelog

## 1.2.4

- Windows: the overlay is much lighter on the game. It repaints a few times a second instead of over 20 (no sliding numbers or breathing star on Windows), and it no longer re-stacks itself on top every few seconds unless something actually covered it. Both could make the game stutter, especially in fullscreen.
- Windows: if the overlay ever ends up with the keyboard, it hands it straight back to Dolphin. The log (Settings, Copy diagnostics) now notes who has the keyboard and how often the overlay repaints, to track down any lag that's left.

## 1.2.3

- Fixed (Windows): Star Tracker closed itself right after starting, leaving Edge showing "refused to connect". It took Edge handing its window over to an Edge that was already running as you closing the stats window. Now it closes when the stats page itself has been closed.

## 1.2.2

- Fixed (Windows): Star Tracker crashed as soon as it started ("cannot import name 'webview_gtk'"). If you have 1.2.1 on Windows, download and run `StarTracker-1.2.2-setup.exe` once: the broken version can't update itself.

## 1.2.1

- Course maps: click a course in the stats window to see where you lose points. Your own driving line draws the track, and every wall, obstacle hit, fall, trip off-road and lost 1st place is marked where it happened. The spots where mistakes pile up are numbered and listed worst first. Maps fill in from races played with this version.
- Fixed: the overlay no longer takes the focus away from Dolphin when it appears at the start of a race, so your controller keeps working (Dolphin ignores it while its window isn't focused).
- Fixed (Linux): after you stopped and restarted the game, or restarted Dolphin, the overlay never came back until you restarted Star Tracker.
- The overlay follows the game properly: if you'd ever moved it while the game window wasn't found, it got stuck in that spot of the screen. Where you put it on the game is now kept when the game goes fullscreen or changes size. On Hyprland and sway it hides while the game's workspace is off screen and comes back there.
- Windows: a proper installer (`StarTracker-1.2.1-setup.exe`). No Python or anything else needed, no administrator rights, and you can remove it from Settings → Apps. The overlay is sharp on screens scaled to 125-150 %.
- Linux: the installer and the `star-tracker` command always run the installed version.

## 1.1.0

- The overlay now follows the game: it sits at the top of Dolphin's game window, on whichever screen and desktop that is, fullscreen or windowed. If you move the overlay, it keeps that spot on the game.
- Fixed: the overlay never appeared if Star Tracker was opened before Mario Kart Wii had finished booting.
- The Getting started checklist now spots the game reliably.

## 1.0.0

First public release.

- Live hidden star-rank score in a small overlay during Grand Prix races, with what it will take to keep 3 stars.
- Stats window: your save file's cups and stars, race history, per-course leaks, and the next cup to go for.
- Colours follow your desktop (Material You).
- One-click updates from inside the app, with a way back to the previous version.
