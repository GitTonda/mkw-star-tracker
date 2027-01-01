# Changelog

## 1.15.0

- **60 FPS with 3 or 4 players.** A new add-on in the Shop (Race). Mario Kart Wii drops to 30 pictures a second in 3 and 4 player split-screen; with this it stays at 60. Races run at the same speed, only smoother. It's more work for your PC, so if the game slows down, press Remove. It can't be on together with Dolphin's "Force 30 FPS" code: switching one on takes the other off. The code is published for PAL and USA discs; the Japanese and Korean versions are worked out from the same author's work and not tried yet. Get it, then restart the game in Dolphin.

## 1.14.1

- **The 3D map reads Dolphin's default RVZ files on Windows.** The Windows app came with a Python too old for their Zstandard compression, so the map asked for "Python 3.14 or newer" whatever you had installed. It now comes with 3.14; nothing to install or convert.

## 1.14.0

- **A better-looking 3D map.** Lit, shaded course with fog and a floor grid, a checkered finish line read from the course's own data, ramps and jump pads in their own colour, and glowing lines.
- **Every Time Trial run is kept**, not only your best: your last 20 plus your fastest, each with the race clock along its line and where your mini-turbos fired. Lines from 1.13.0 are moved over (without the clock, so they don't play back).
- **Focal points of a run.** Pick a run to see its laps with split times, jumps and airtime, blue and orange mini-turbos and boost panels, as pins on the course and as a list; click a moment to jump to it. "Speed colours" paints the line from slow (red) to fast (green).
- **Show or hide each run, and play them back.** Tick the runs you want on the map; play them together at ½×–4×, scrub, and let the camera follow the run you picked.
- **Cups in a row are one card.** Playing the same cup again and again shows one card with a strip of tries (rank or how far you got, and the score); pick one to see its races.

## 1.13.0

- **3D course map with racing lines.** The Map shows the course in 3D (drag to turn, scroll to zoom), read from your own game disc the first time you open it, with up to three lines on it: your best Time Trial, the fastest staff ghost you've raced and the fastest other ghost (a world record when the game says so). A ghost file only stores button presses, so a ghost's line is recorded the first time you race it in a Time Trial. Works with NKit ISO and RVZ/WIA images; a plain ISO or WBFS is encrypted, and the page asks you to convert it to RVZ in Dolphin. Every Time Trial card has a 3D map button. The 2D map of mistakes is still there under "Mistakes".
- **Lighter.** The window overlay and the terminal view are gone: your score lives in the game's own race HUD (the Star Tracker Score add-on, switched on the first time you press Play). Star Tracker no longer needs Tk, uses about a fifth less memory, and reads less from the game each update (no more menu or kart reads it only needed for the overlay).
- **Score math checked against the game's own code**, and it was already right. It now also matches the game bit for bit in cases no real race reaches: the time part uses the Wii's single-precision arithmetic, and the counters are read as the 16-bit numbers the game scores. The rank thresholds and the target times match the game's memory. `tools/check_rank.py` runs the game's code in an emulator and compares.
- Export saves the transfer file to Downloads and opens the folder. Import, and texture packs where there's no file picker, use an upload button in the page.
- On Windows, Dolphin is no longer started with borderless fullscreen forced on.

## 1.12.2

- **Restart in a Grand Prix loads the first race's track.** In 1.12.1 it went back to race 1 with no points, but the track you were on stayed loaded, so you raced it again. Restart now reloads the race the way the game does between races. It takes a couple of seconds longer.

## 1.12.1

- **Restart really starts the Grand Prix over.** In 1.12.0 it restarted the race you were in; now it goes back to the cup's first race with no points.
- The race HUD stacks speed, then your score, then the mini-turbo charge on top. Switch one off and the others close the gap.
- Shop add-ons you've switched on are brought up to date when Star Tracker starts and when you press Play, so fixes like these reach you without switching anything off and on.

## 1.12.0

- **Restart a Grand Prix from the pause menu.** A new Shop add-on (Race) adds Restart to the Grand Prix pause menu, between Continue and Quit. It starts the cup over from its first race with no points, as if you'd just picked it. Star Tracker counts the cup you left as abandoned and the restart as a new one.

## 1.11.0

- **Your star score inside the game.** A new Shop add-on (Race) draws what the overlay shows straight into the race HUD, in the game's own lettering: how far ahead or behind 3 stars you are, in green, yellow or red, and what a wall or a hit just cost you. Star Tracker must be running; it vanishes on its own when Star Tracker closes.
- **Speedometer, Mini-turbo Meter and score together.** Tick any of the three in the Shop and they stack in the race HUD's corner: speed, the mini-turbo charge just above it, your score above that. Star Tracker writes them as one code, since they hook the same spots in the game.
- The Shop won't switch on an add-on when your add-ons together would no longer fit in the space Dolphin has for game codes (about 400 lines); it says so instead of letting Dolphin quietly drop some.
- Shop, Play online: a new "play with friends on your own server" box. Type the address of a private WiiLink server and Star Tracker installs that server's code in place of WiiLink's. On such a server Dolphin needs no console keys.
- **Shop add-ons land in the right game.** With the game closed, Star Tracker assumed the American disc, so on a European disc the add-ons you got looked switched off once the game started. It now remembers your disc, or reads it from your save.
- **Online play shows its missing step.** Dolphin needs the Wii's system files to connect (without them the game stops with error 20100). The online card now checks for them and tells you how to get them: Tools → Perform Online System Update in Dolphin. It also says up front that WiiLink needs keys dumped from your own Wii or Wii U on Dolphin. When your BootMii backup is in Downloads, the card finds it and shows how to import it into Dolphin, and turns green once Dolphin has your console's keys.
- The Shop no longer shows a price.

## 1.10.0

- **Mini-turbo meter inside the game.** A new add-on in the Shop (Race): while you drift, a number in the game's own HUD lettering counts to the next mini-turbo. It is white up to the blue mini-turbo, then blue up to the orange one (karts), and turns orange when that's ready. Bikes stop at blue. It's built on the Pretty Speedometer and sits in the same spot, so getting one takes the other off. Meant for offline play. Get it, then restart the game in Dolphin.
- The mini-turbo bar on the overlay is now off unless you switch it on (Overlay, What it shows).

## 1.9.0

- **Mini-turbo meter.** While you drift, a thin bar along the bottom of the overlay shows the charge: it fills blue up to the mini-turbo, then orange up to the super mini-turbo (karts), and lights up the moment a boost is ready. Bikes stop at blue. Holding the stick into the turn charges it faster, and you'll see it. Switch it off in Overlay, What it shows. It doesn't show with auto drift, which has no mini-turbos.

## 1.8.2

- **The Shop.** A new tab with free add-ons for the game, made by the Mario Kart Wii modding community. Press Get, restart the game in Dolphin, and it's in. None of them changes races, items or your scores.
  - Look: no sun filter, no sun glare, sharp backgrounds, no fog, no lightning flash, no camera shake, and HD texture packs.
  - Sound: no music, keeping sound effects and voices.
  - Race: the speedometer, and skipping the course fly-over before each race.
  - Online: play online on WiiLink WFC, the free community server that works in Dolphin. Get downloads WiiLink's current code for your disc.
- **Run better catches Dolphin's "Auto" resolution.** If races slow down and Dolphin draws the game above the Wii's own size, it suggests going back to 1x.

## 1.8.1

- **Picture sharpness is no longer ticked by default** in Run better. 2x resolution is too much for many laptops, so it's now only applied if you tick it.

## 1.8.0

- **Game patches in Run better.** A new group with add-ons for the game itself. None of them changes races, items or the hidden score.
  - **Speedometer in the race HUD:** your speed in a corner of the screen, in the game's own lettering (Pretty Speedometer by stebler). One switch, for every disc region; Star Tracker turns on Dolphin's cheats setting for you.
  - **HD textures:** install a texture pack you downloaded, as a .zip or an unzipped folder, and Star Tracker puts it in the folder Dolphin reads and switches custom textures on. Packs already in your Downloads folder show up with an Install button. Textures you had there before are kept aside, not deleted, and Remove pack takes it out again.
- **Picture sharpness.** If your races run at full speed at the Wii's own resolution, Run better offers 2x resolution and sharper textures at an angle. If the game slows down after, Undo puts it back.
- File pickers on Linux are now your desktop's own, and the app keeps working while one is open.

## 1.7.0

- **The overlay follows you into the menus.** Quitting a Grand Prix no longer leaves the last race stuck on screen.
  - It first shows how the cup you left went (its rank, or how many races you played), then your next target: the next cup to 3-star in the class you're picking, with the character and kart or bike to take. If your pick is different, it says what to switch to.
  - In Time Trials it shows the ghost closest to beating.
  - It can be turned off in the Overlay tab.
- **Game names in your language.** Characters, karts and bikes, courses and cups use the names your game shows: the Spear is the Torpedo on European discs, the courses are in Italian on an Italian Wii, and so on. Choose another language in Settings → Look.
- **The overlay works over fullscreen on Windows.** Play now starts Dolphin in borderless fullscreen. If you start Dolphin yourself, Run better offers the same change.
- **The score stops changing at the finish line.** The number shown when you cross it stays until the next race.
- **No more wild jumps in the projection.** On courses like Bowser's Castle the projection could jump between −1500 and +700. It now ignores impossible readings and smooths the rest.
- **Cups:** every race shows its time, time in 1st, points, hidden score, and each mistake and bonus. Tap a course to open its map.
- **Courses:** all 32, grouped by cup like the game (4 Nitro cups, then 4 Retro cups), each with its setup.
- **Time Trials:** the world record target is gone; three targets per course, laid out like the game. Beaten expert ghosts turn holographic, and so do finished cups and full counters.
- **Now:** the milestones are gone, and the current race in "This cup" sweeps as one row.
- **Wider pages.** Everything uses more of the window.
- **Time Trials moved under Progress,** laid out like the Progress table: a row per cup, the four courses across.
- **Points to spare.** The game counts at most 250 a race; Courses and Cups now show what you had beyond it (for example 250 +34).
- **A cup you quit says so** instead of staying "in progress".
- **Progress shows how far you are.** A counter per class, finished cups and classes turn holographic, the next cup to 3-star pulses, and a banner appears when all 32 are done.
- **Courses and Time Trials feel alive.** Maps redraw under the pointer, the next target pulses, courses at 250 and beaten expert ghosts go holographic.
- **Garage:** tiles fill the window, locked items show how close they are, the next unlocks pulse, and full weight classes turn holographic.

## 1.6.9

- **Hours on the home page:** "Hours" is Dolphin's own play-time count for Mario Kart Wii, and "h racing" is the time spent in races Star Tracker has logged.
- **VR is hidden until you race online.** Every license starts at 5000 and it only changes online, so offline it told you nothing.

## 1.6.8

- **The star cursor now shows in the stats window on Linux**, where it used to fall back to the normal arrow.
  - It's redrawn, and changes with what's under it: a holographic star over anything you can click, a squashed one while you press, a gold I-beam in text fields, and a grey star over buttons you can't use.
  - Turn it off in Settings → Look.

## 1.6.7

- **Star cursor:** the stats window has a gold star for a cursor, which glows over anything you can click. Clicking sends out a little burst of stars. You can turn it off in Settings → Look, and the burst stays off if your system asks for reduced motion.

## 1.6.6

- **Play Mario Kart Wii from Star Tracker.** While Dolphin is closed, a Play button on the home page and in the header starts Dolphin straight into the game.
  - Star Tracker finds the game in Dolphin's game folders, by the disc's game ID (ISO, WBFS, RVZ, WIA, CISO, GCZ). If it can't, pick the file in Settings → Game.
  - Dolphin closes on its own when you stop the game.
- **3-star cups stand out:** their badges have a holographic shimmer, so they no longer look like the other golds.
- The home page's text sits level with the card beside it.
- The highlight under the page tabs no longer leaves thin white lines at its edges.

## 1.6.5

- **Overlay page:** a new Overlay tab, with a live preview, to make the overlay your own.
  - **Look:** colour themes (Delta, Colour-blind, High contrast, Mono), your own colours, plain or condensed lettering, slant, colour-bar width, border, size and opacity.
  - **What it shows:** the Grand Prix number as points, seconds or finish time, and the Time Trial number as margin or finish time. You can also hide the word, the second line or the cup's races, and turn each kind of flash on or off.
  - **When it shows:** in Grand Prix, in Time Trials, or both. You can also set how long it stays after a race, how long flashes last, when it turns yellow, and whether it animates.
  - **Layout:** a row, the number only, or stacked. It can sit top, top left, top right or bottom, or wherever you drag it.
  - **Profiles:** save your setups as profiles, or start from built-in ones. **Try it on the game** shows sample states on the real overlay.
  - Right-click the overlay and choose **Customize overlay…** to open the tab.
- Time Trial lap flashes that are close to the target are now yellow instead of red.

## 1.6.4

- **Support Star Tracker:** Settings has a link to tip on Ko-fi, if you'd like to. The app stays free, with nothing locked.

## 1.6.3

- **Overlay in Time Trials.** While you race, it shows how many seconds you're ahead of or behind your next target on that course (staff ghost, the time that unlocks the expert ghost, the expert ghost, then the world record), from your projected finish. Each lap flashes its time and how it compares with the pace you need, and how far ahead or behind the target you are at that point. At the finish it shows your time and what it achieved: new best, staff beaten, expert unlocked and so on.

## 1.6.2

- Fix: Time Trial times on most courses still showed up on the wrong one (a GCN Peach Beach time appeared as DS Desert Hills, marked faster than the world record). The save uses the game's own course numbering for them; Star Tracker now reads it that way.

## 1.6.1

- Fix: Time Trial times showed up on the wrong course (a Luigi Circuit time appeared as Mario Circuit). The save lists them in cup order, not by course id.

## 1.6.0

- **Time trials page:** your best time on all 32 courses against four targets: the staff ghost, the time that unlocks the expert ghost, the expert ghost and the world record. It shows the closest next targets, how many expert ghosts you've unlocked and what the next ones give you (Funky Kong at 4, and so on), plus the setup to take on each course.
- Expert ghosts in the Garage now count courses where you beat the unlock time, matching the game.

## 1.5.6

- **A cleaner Garage with pictures.** Drivers get a racing helmet in their colour, in rows by weight class; karts and bikes get a drawing shaped by their stats (faster ones are longer, heavier ones have bigger wheels), and each says what it's best at.
- Locked ones show how to get them first; hidden stats fold away. Each driver and vehicle also says on how many courses the world record uses it.
- **Which kart where:** the Courses page has a guide for all 32 courses: the driver and vehicle the world record uses (from mkwrs.com), or the closest setup you own when that's still locked. It follows the class rules (karts in 50cc, bikes in 100cc) and gives one setup per cup, since a Grand Prix makes you pick once.
- Your weakest-courses list and the Next target card on Now tell you what to take, too.

## 1.5.4

- The Garage looks like the game's select screens now: drivers as a grid by weight class, karts and bikes as lists by size. Every driver and vehicle is there, including the ones you start with.
- Pick one to see its stat bars, its hidden stats (top speed, mini-turbo length, off-road speed, acceleration curve and more) and, if it's locked, how to unlock it with your progress.

## 1.5.3

- The overlay keeps showing your score when 3 stars can't happen any more: the race still counts, so you see +12 spare or −30 short, with the best rank you can still get written small underneath.
- Tighter, more even overlay: a narrower plate with a small two-line label next to the number (SECURED / race 2, SPARE / best 1 star).
- Windows: the star in the overlay is drawn properly now instead of a blurry stand-in character.

## 1.5.2

- **Move your save** to another PC (Settings → Move your save). Over Wi-Fi: press Send on one PC, type the 6-digit code on the other, done. Or export it as a file and import it anywhere.
- Your Star Tracker history comes along and is merged: races from both PCs end up together.
- Safe by design: it only replaces the save with Dolphin closed, shows you what you're getting first, keeps your old save, and Undo brings it back.

## 1.5.1

- The stats window is tidier: every tab is its own page now (Now, Progress, Cups, Courses, Garage, Run better) instead of one long scroll. It remembers the page you were on, and the Now tab blinks while you race.
- Cups and Courses get their own class filters, and twice the room.

## 1.5.0

- **Garage**, a new tab: every character, kart, bike and mode Mario Kart Wii keeps locked, which ones you have, and exactly how to get the rest, with how far along you are ("1★ or better in all four 50cc Retro cups: 2 of 4", "or play 750 races: 70 of 750").
- **Next up** picks the three you're closest to, like a cup you've already opened and only need to win.
- The locked cups too: which are open in each class, and which win opens the next.
- When the game saves a new unlock, Star Tracker cheers with a flag.

## 1.4.0

- **Run better**, a new section in the stats window. Star Tracker now measures how fast the game really runs in every race (100% is full speed) and tells you when it slowed down.
- It checks Dolphin's settings for Mario Kart Wii and fixes them in one click: Dual Core (off by default since Dolphin 2509, and the biggest speed-up), shaders prepared before the race (no stutter at the start), and a faster graphics backend. Only Mario Kart Wii's own settings change, a copy of the old ones is kept, and Undo puts them back. Restart the game to use them.
- Tips for your PC too: power mode, gamemode on Linux, the fast graphics chip on Windows laptops, and a Hyprland rule so the desktop doesn't blur the game.

## 1.3.1

- The game no longer slows down because of the overlay. It was see-through, so some desktops (Hyprland, KDE) blurred the game behind it on every frame, and Windows re-blended it over the game. It's solid now, doesn't resize or fade, and stays up through the loading screens instead of popping in and out each race.
- The overlay has a cleaner shape: a plate with the coloured bar inside, the number right next to it, and mistakes flashing over the word instead of beside it. No more clipped corners or empty gap.
- Tip: if the game still stutters, turn on Dolphin's Config → General → Enable Dual Core.

## 1.3.0

- A new look for the whole app, built for racing: dark plates, a colour block that tells you how the race is going, big condensed numbers. The same on every PC (it no longer follows your desktop colours).
- The overlay is one row now: the number, *spare* or *short*, and your cup's four races. A mistake that costs points flashes beside it for two seconds (*Wall −20*), and when 3 stars can't happen any more it shows the best rank you can still get, so you know to restart.
- The stats window comes alive: numbers roll, your track maps draw themselves and a kart laps them, rows slide in like a TV graphic, and a 3-star cup gets a chequered flag.
- Your courses are drawn from your own driving line, on the course list, the race panel and the next target.
- Much lighter: the overlay redraws only when something changes and animates only for a moment when something happens, Star Tracker uses about 1–2% of one CPU core while you race, and the app is smaller (no image library any more, fonts trimmed to what's used).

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
