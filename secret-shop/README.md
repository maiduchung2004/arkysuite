# Epic Seven Secret Shop auto refresh (Steam or Android emulator, PC)

**English** | [Tiếng Việt](docs/README.vi.md)

Refreshes the **Secret Shop** in *Epic Seven* (Steam PC client, or the Android game in an [emulator](#emulators)) and buys **Covenant Bookmarks**, **Mystic Medals** and
**Friendship Points** within the limits you set. It works in the background: your mouse and keyboard stay free, and other windows
may cover the game.

On a phone, use the Android app: see [Install](../README.md#install).

> **Use at your own risk.** Automating the game may break its Terms of Service and get your account banned.
> See the [disclaimer](../README.md#disclaimer).

It is part of [Arkysuite](../README.md#install) and is available in English and **Vietnamese**.

![Screenshot](docs/screenshot-en.png)

## Features

- Buys Covenant Bookmarks (184,000 gold), Mystic Medals (280,000 gold) and Friendship Points (18,000 gold).
- Limits on refreshes / Skystone and on purchases per item.
- Checks every purchase and refresh against the gold and Skystone really spent; anything unexpected stops it and saves a screenshot.
- About 4 seconds per refresh with Steam (1280×720 game window); in an emulator about 5 to 6 seconds in LDPlayer 9, MuMu Player
  and MEmu, and about 11 seconds in BlueStacks.
- Live progress, history of every run, pause and resume, stop hotkey (**Ctrl+Alt+End** by default).
- **Summon Planner** tab (introduced in 1.4.0): estimates how many refreshes, how much Skystone and how much gold a summon goal
  takes. It only calculates and never clicks; see [Summon Planner](#summon-planner).
- English / Vietnamese interface, light / dark theme.

## Use

The game must be in English and in windowed mode. On an emulator, first see [Emulators](#emulators).

1. In the game, open the **Secret Shop** and close all popups.
2. Choose *Secret Shop* in Arkysuite, then **Steam** or **Emulator** at the top of the *Game* box. It should say *Found*
   (Steam) or the emulator's name and screen size.
3. Press **Test scan**: it does not click, it only scrolls the list and shows the gold / Skystone and items it reads. Check the numbers.
4. Tick the items, set your limits, press **Start**. If needed, the tool first resizes the game to 16:9 (1280 × 720 by default).
5. **Stop** (or the hotkey) stops after the current action. **Pause** lets you use the game; go back to the shop and press **Resume**.

If you move your mouse over the game, the tool waits; if the mouse keeps moving for 10 seconds, it stops, so it never clicks
something you opened yourself.

## Emulators

Secret Shop, Auto Repeat Battle and Artena's Idle Forge also work with the Android version of the game in an emulator on
your PC: BlueStacks 5, MuMu Player 12, LDPlayer 9, NoxPlayer or MEmu. The steps below are the same for all three tools. The
tool talks to the emulator through ADB (Android Debug Bridge), the same way the emulators'
own tools do, so the emulator window can be covered by other windows.

1. Turn on ADB in the emulator:

   | Emulator | Where |
   |---|---|
   | BlueStacks 5 | In the tool, press **Turn on ADB for me**, close BlueStacks when asked, then open it again. By hand: Settings → Advanced → **Android Debug Bridge (ADB)** on → Save changes |
   | LDPlayer 9 | Settings → Other settings → ADB debugging → **Open local connection** |
   | MuMu Player 12, NoxPlayer, MEmu | Usually on already |

2. In the emulator settings, choose a 16:9 landscape resolution: **1280 × 720** or **1920 × 1080**. In MuMu Player 12, also turn
   off *Keep running in the background* (Settings → Other), or the tool cannot see the game.
3. Open the game in English on the screen of the tool you use (the Secret Shop, the stage for Auto Repeat Battle, or the
   Artena's Idle Forge event screen), then choose **Emulator** in the tool. The *Game* box shows the emulator's name
   and screen size.

If the tool cannot find the emulator (for example BlueStacks with Hyper-V, or an emulator in bridged network mode), type the
ADB address the emulator shows in *Advanced → ADB address* (for example `127.0.0.1:5555`). Use **Choose emulator** under
*Game* to select a specific device, or leave it on **Automatic**. The tool remembers a specific selection and asks you to
reconnect it or pick another device if it goes offline. Google Play Games for PC has no ADB, so the tool cannot use it.

**Speed:** the tool uses the fastest way it knows for each emulator. In LDPlayer 9 and MuMu Player 12, it can read the screen
straight from the emulator, and in MEmu from the emulator window; in the others, it takes screenshots through ADB, which is
slower. Taps and swipes go through MaaTouch, a small program the tool copies into the emulator. When you press **Start**, the log
says which ways the tool uses. If a fast way stops working during a run, the tool switches to a slower one by itself and writes
a line in the log.

**MEmu** (introduced in 1.4.0): MEmu's ADB screenshots often come out blank, so the tool reads the game from the MEmu window
instead. The window can be covered, but keep the game picture inside it at least 720 pixels wide (the window itself is a little
wider because of MEmu's toolbar) and do not minimize the window. If it is minimized, the tool opens it again in the background
while *Advanced → Restore the game when minimized* is on (this switch shows when MEmu is connected). Run only one MEmu instance
at a time: with two or more, the tool cannot tell their windows apart and cannot read the game.

## Summon Planner

The **Summon Planner** tab (introduced in 1.4.0) estimates how many refreshes a summon goal takes. Enter the Covenant Bookmarks,
Mystic Medals, Skystone and gold you have, and the bookmarks and medals you want. Next to each *Want* field the tab shows how
many pulls that is (5 bookmarks or 50 medals per pull). The Gold field also takes K / M / B, for example 25M. The goal presets
fill in **Limited guarantee (121 pulls)**, which is 605 bookmarks (a limited banner gives its hero on pull 121 at the latest),
and **Mystic guarantee (201 pulls)**, which is 10,050 medals; **10 Covenant pulls** and **10 Mystic pulls** fill in 50 bookmarks
and 500 medals.

The plan shows:

- about how many refreshes the goal takes, and how many are enough in 9 of 10 cases;
- the Skystone for those refreshes (3 per refresh), and in how many cases the Skystone you have is enough;
- the gold for the purchases, and whether you have enough. When Friendship Points are ticked under *Items to buy*, the gold
  also includes the Friendship Points the tool is likely to buy during those refreshes (18,000 gold each);
- a warning when the goal needs an item that is not ticked under *Items to buy*, because the tool buys only ticked items.

**Rates:** the plan uses the Secret Shop Lv.13 rate table that the game publishes. The table gives each item a share:
Friendship Points 19.18%, Covenant Bookmarks 0.66%, Mystic Medals 0.17%, each of 150 heroes 0.2%, and equipment the rest.
Each refresh shows 6 different items, drawn one after another by these shares, so the chance that a refresh shows an item is
higher than its share: Covenant Bookmarks show up in 4.28% of refreshes (about 70 Skystone per purchase), Mystic Medals in
1.12% (about 268 Skystone per purchase) and Friendship Points in 72.5%. The last line of the plan names the rates and their
source: "Rates: Covenant 4.28%, Mystic 1.12% per refresh, from the Secret Shop Lv.13 rate table in the game". Your own
history does not change them.

## Settings

| Setting | Meaning |
|---|---|
| Steam / Emulator | Where the game runs. The tool remembers your choice; the first time it picks the one it finds |
| Buttons at the top right | Sound at the end (another one on an error; a short one, with the taskbar icon flashing, when a run waits for you to fix the game window); keep the game on top (turning it off or closing the tool restores the previous state); show the small bar (while running); light / dark; then, set apart, Arkysuite on GitHub, *Report a problem or send feedback* (one bug button with a menu) and *Support Arkysuite* (coming soon) |
| Max buys (next to each item) | Purchases per item in one run; the tool stops when every ticked item reaches its limit |
| Max refreshes | 1 refresh = 3 Skystone; the Skystone total is shown next to it |
| Empty field (*no limit*) | No limit. With no refresh limit, the tool asks before it starts |
| Compact tracker while running | A small always-on-top bar instead of the window while it runs |
| *Advanced:* Game size + Set | Steam only. Game window size (16:9). **Start** and **Test scan** also resize it when it is not 16:9 or narrower than 960 px |
| *Advanced:* Restore the game when minimized | Steam, and MEmu (read from its window). Restores the game in the background without taking focus, and writes a line in the log each time |
| *Advanced:* ADB address | Emulator only. Empty: the tool finds the emulator itself |
| *Advanced:* Random tap delay / offset | Waits 0.1–0.2 s before each click / clicks a random point inside the button. Off by default. They do **not** protect your account |
| *Advanced:* Stop hotkey | Click the box and press the keys: Ctrl or Alt with a key, or F1–F24 / Scroll Lock alone |

## Safety checks

- Before it confirms a purchase, the item in the popup must be the target item; otherwise it cancels and stops.
- After a purchase, gold must drop by exactly the price. After a refresh, Skystone must drop by exactly 3 and the list must change.
  **Confirm** of a refresh is pressed only once, so a slow server cannot cause a double refresh.
- If you press **Stop** while the refresh popup is open, the tool presses *Cancel*, so no Skystone is spent (introduced in 1.4.0).
- After waiting for your mouse, it checks the screen again before it clicks.
- If the game loses its connection, it taps the message so the game reconnects. Any other unknown screen stops it and saves a screenshot.

## Troubleshooting

| Message | What to do |
|---|---|
| Secret Shop screen not found | Open the Secret Shop, close all popups, set the game language to English, then press **Start** again |
| Several Epic Seven windows are open | Close the extra game windows |
| ADB is off in BlueStacks | Press **Turn on ADB for me** under *Game*, close BlueStacks, open it again on the Secret Shop, then press **Find again** |
| Cannot connect over ADB / The emulator blocks ADB | Turn on ADB in the emulator (see [Emulators](#emulators)), then press **Find again** |
| Epic Seven is not open in the emulator | Open the game on the Secret Shop, then press **Start** again |
| The emulator screen is W × H | Choose 1280 × 720 or 1920 × 1080 (16:9, landscape) in the emulator settings |
| Could not scroll the list / The mouse kept moving over the game window | Keep your mouse off the game while the tool runs, then start again |
| The game lost its connection to the server | The tool waits up to 60 s for the game to reconnect and never clicks Refresh / Buy again. If it stops, check the shop and start again |
| The game screen changed while waiting for the mouse | Go back to the Secret Shop and start again |
| Administrator rights needed / Windows blocks the tool from clicking the game | The game runs as administrator: answer **Yes** to reopen the tool as administrator |
| Could not read gold / Skystone | Choose 1280 × 720 or larger and press **Set** |
| The game window is too small / minimized / off-screen | Make it at least 720 px wide, restore it or move it onto the screen (**Start** waits up to 5 minutes; **Test scan** stops at once). In MEmu, the game picture inside the window must be at least 720 px wide, so make the window a little wider |
| The game is in fullscreen mode | Switch the game to windowed mode |

**Report a problem** and **Send feedback** (introduced in 1.4.0): the bug button at the top right opens a menu with *Report a problem…* and *Send feedback…*. Each one opens a small window where **Show** opens the technical details Arkysuite adds before anything
is sent: game window or emulator screen size, how the tool takes screenshots and clicks, and why the last run stopped. **Create file**
makes a zip to attach to the form: a new self-test, your settings, the history and the logs of the last five runs. Game screenshots go
in only if you tick them, because they can show your in-game name. Then choose **Continue on GitHub** (public, needs a free GitHub
account) or **Send privately** (no account needed). Your browser opens the form. Nothing is posted until you press the
send button there; the technical details shown in the window travel in the link your browser opens. The serial number of a real phone connected over ADB is replaced by `<device>`. See
[Problems and ideas](../README.md#problems-and-ideas). The tool always saves screenshots around each purchase and
refresh, and the last seconds before an error, in `logs/diag/` (last 5 runs); tick *Add game screenshots* to add the newest of them to the report file.

**Delete runs from the history** (introduced in 1.4.0): in the *History* tab, select one or more runs (Ctrl+click or Shift+click,
Ctrl+A for every run in the table, which shows the 200 newest) and press **Delete**, the Delete key, or right-click and choose
**Delete** (**Delete N runs** when several are selected). The runs are removed at once, and the
totals are recalculated. **Delete all** asks first. To bring the runs back, press **Undo** next to
"Deleted … runs" (or Ctrl+Z) before you select another run, start the tool again or close it. **Delete** and **Delete all** are off
while the tool runs. If `history.csv` is open in Excel, close it first.

Everything the tool saves (settings, history, logs, screenshots, bug reports) is in `%LOCALAPPDATA%\Arkysuite\secret-shop`
(**Open data folder** in the *History* tab). Up to version 1.3.0 it was in `%LOCALAPPDATA%\E7SecretShop`; the first start of a newer version
moves it there and says so in the log.

## For developers

Needs Python 3.12 on Windows. `run.bat` sets up `.venv` and starts the tool; `.venv\Scripts\python.exe tests\run_tests.py` runs the
offline tests; `app.py --selftest` writes `selftest.txt` without clicking. The download is built from the main folder (see the main README).

With Steam, the tool captures the game with `PrintWindow` (works while it is covered) and sends mouse messages to the game window (the
real mouse does not move). In an emulator, `shared/adb_game.py` sends screenshots and taps through the adb server's socket; it runs the
emulator's adb.exe only to find devices, to check that the game is open, or when the server does not answer. Screenshots come from the
emulator's own DLL (`ldopengl` in LDPlayer, `nemu_ipc` in MuMu, see `shared/emu_capture.py`) when it has one and the DLL's frames match
those from `screencap`; otherwise they come from `screencap`. MEmu, whose `screencap` frames are mostly white, is read from its
render window with `PrintWindow` (`WindowCapture` in `shared/emu_capture.py`). Taps and swipes go through the bundled
[MaaTouch](../shared/maatouch/README.md) (`shared/maatouch.py`), otherwise through `input`. The tool tells the devices apart by the
program that listens on each device's ADB port, so it finds the right emulator even when BlueStacks and LDPlayer both use port 5555.
Either way, it recognises screens and items by template matching.

| File | Purpose |
|---|---|
| `app.py` | Interface (Tkinter) |
| `e7bot.py` | Engine: capture, clicks, recognition, main loop, limits |
| `ocr.py` | Reads gold / Skystone with two independent digit readers; a number counts only when both agree |
| `i18n.py` | Interface text in English and Vietnamese (except the Summon Planner tab) |
| `planner.py` | Summon Planner tab: rates from the game's Secret Shop Lv.13 table, estimates of refreshes / Skystone / gold (with its own English and Vietnamese text) |
| `build_assets.py` | Builds the templates in `assets/` from the screenshots in `calib/` |
| `check_vision.py`, `tests/` | Offline checks on the screenshots in `calib/` |

**When the game's look changes:** put new shop screenshots in `calib/`, adjust the crops in `build_assets.py` if needed, run it, then
`check_vision.py` and the tests.

## License

GPLv3, see [LICENSE](../LICENSE). The bundled MaaTouch (taps in emulators) is under the Apache License 2.0: see
[shared/maatouch](../shared/maatouch/README.md).
