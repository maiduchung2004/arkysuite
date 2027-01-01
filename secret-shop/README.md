# Epic Seven Secret Shop auto refresh (Steam / STOVE or Android emulator, PC)

**English** | [Tiếng Việt](docs/README.vi.md)

Refreshes the **Secret Shop** in *Epic Seven* (Steam / STOVE PC client, or the Android game in an [emulator](#emulators)) and buys **Covenant Bookmarks**, **Mystic Medals** and
**Friendship Points** within the limits you set. It works in the background: your mouse and keyboard stay free, and other windows
may cover the game. It is part of [Arkysuite](../README.md#install), in English and **Vietnamese**. On a phone, use the Android
or iPhone app: see [Install](../README.md#install).

> **Use at your own risk.** Automating the game may break its Terms of Service and get your account banned.
> See the [disclaimer](../README.md#disclaimer).

## Features

- Buys Covenant Bookmarks (184,000 gold), Mystic Medals (280,000 gold) and Friendship Points (18,000 gold), with limits on
  refreshes and on purchases per item.
- Checks every purchase and refresh against the gold and Skystone really spent (see [Safety checks](#safety-checks)).
- About 4 seconds per refresh with Steam / STOVE (1280×720 window), about 5 seconds in BlueStacks 5.
- Live progress, history, pause and resume, stop hotkey (**Ctrl+Alt+End** by default), light / dark theme.
- [Summon Planner](#summon-planner) tab: estimates the refreshes, Skystone and gold a summon goal takes. It never clicks.

## Use

The game must be in English and in windowed mode. On an emulator, first see [Emulators](#emulators).

1. In the game, open the **Secret Shop** and close all popups.
2. Choose *Secret Shop* in Arkysuite, then **Steam / STOVE** or **Emulator** at the top of the *Game* box. It should say *Found*
   (Steam / STOVE) or the emulator's name and screen size.
3. Press **Test scan**: it does not click, it only scrolls the list and shows the gold / Skystone and items it reads. Check the numbers.
4. Tick the items, set your limits, press **Start**. If needed, the tool first resizes the game to 16:9 (1280 × 720 by default).
5. **Stop** (or the hotkey) stops after the current action. **Pause** lets you use the game; go back to the shop and press **Resume**.

If you move your mouse over the game, the tool waits; if the mouse keeps moving for 10 seconds, it stops, so it never clicks
something you opened yourself.

## Emulators

Secret Shop, Auto Repeat Battle and Artena's Idle Forge also work with the Android game in an emulator on your PC: BlueStacks 5,
MuMu Player 12, LDPlayer 9 or MEmu. The steps are the same for all three tools. All three were tested with BlueStacks 5; the other
emulators use the same code but were not tested for this version. The tool talks to the
emulator through ADB (Android Debug Bridge), so other windows may cover the emulator.

1. Turn on ADB in the emulator:

   | Emulator | Where |
   |---|---|
   | BlueStacks 5 | In the tool, press **Turn on ADB for me**, close BlueStacks when asked, then open it again. By hand: Settings → Advanced → **Android Debug Bridge (ADB)** on → Save changes |
   | LDPlayer 9 | Settings → Other settings → ADB debugging → **Open local connection** |
   | MuMu Player 12, MEmu | Usually on already |

2. In the emulator settings, choose a landscape resolution. Any landscape shape works; **1920 × 1080** or **1280 × 720** is still
   a good choice. In MuMu Player 12, also turn off *Keep running in the background* (Settings → Other), or the tool cannot see the game.
3. Open the game in English on the tool's screen (the Secret Shop, the stage for Auto Repeat Battle, or the Artena's Idle Forge
   event screen), then choose **Emulator** in the tool. The *Game* box shows the emulator's name and screen size.

If the tool cannot find the emulator (for example BlueStacks with Hyper-V, or bridged network mode), type the ADB address the
emulator shows in *Advanced → ADB address* (for example `127.0.0.1:5555`). The **Emulator** list under *Game* selects a
specific device (or **Automatic**); the tool remembers it and asks you to reconnect it or pick another if it goes offline.
Google Play Games for PC has no ADB, so the tool cannot use it.

**Speed:** LDPlayer 9 and MuMu Player 12 are read straight from the emulator, MEmu from its window, the others through ADB
screenshots (slower). Taps and swipes go through MaaTouch, a small program the tool copies into the emulator. At **Start** the
log says which ways are used; if a fast way stops working, the tool switches to a slower one and writes it in the log.

**MEmu:** its ADB screenshots are often blank, so the tool reads the MEmu window. It may be covered, but keep the game picture at
least 720 px wide (the window is a little wider because of the toolbar) and do not minimize it. If it is minimized, the tool
restores it in the background while *Advanced → Restore the game when minimized* is on (shown when MEmu is connected). Run only one MEmu
instance: with two or more, the tool cannot tell their windows apart and cannot read the game.

## Summon Planner

Enter the Covenant Bookmarks, Mystic Medals, Skystone and gold you have, and the bookmarks and medals you want. Next to each
*Want* field the tab shows the pulls (5 bookmarks or 50 medals per pull); Gold also takes K / M / B, for example 25M. Presets:
**Limited guarantee (121 pulls)** = 605 bookmarks, **Mystic guarantee (201 pulls)** = 10,050 medals, **10 Covenant pulls** = 50
bookmarks, **10 Mystic pulls** = 500 medals. The plan shows:

- the refreshes the goal takes, and how many are enough in 9 of 10 cases;
- the Skystone for them (3 per refresh), and in how many cases your Skystone is enough;
- the gold for the purchases and whether you have it, including the likely Friendship Points (18,000 gold each) if they are ticked;
- a warning when the goal needs an item that is not ticked under *Items to buy*, because the tool buys only ticked items.

**Rates:** from the game's Secret Shop Lv.13 rate table. Each refresh shows 6 different items, so an item shows up more often than
its table share: Covenant Bookmarks (0.66%) in 4.28% of refreshes (about 70 Skystone per purchase), Mystic Medals (0.17%) in 1.12%
(about 268 Skystone per purchase), Friendship Points (19.18%) in 72.5%. Your own history does not change them.

## Settings

| Setting | Meaning |
|---|---|
| Steam / STOVE or Emulator | Where the game runs; remembered (the first time, the one the tool finds) |
| Buttons at the top right | End sound (another on an error; a short one with a flashing taskbar icon when the game window needs you); keep the game on top; small bar (while running); light / dark; Arkysuite on GitHub, *Report a problem or send feedback* (bug button with a menu), *Support Arkysuite* (bank transfer QR or GitHub Sponsors) |
| Max buys (next to each item) | Purchases per item in one run; the tool stops when every ticked item reaches its limit |
| Max refreshes | 1 refresh = 3 Skystone (total shown left of the field) |
| Stop after (minutes) | Run time limit, pauses not counted; an unconfirmed buy or refresh popup is cancelled, so nothing is spent. Blank or 0 = off |
| Empty field (*no limit*) | No limit. With no refresh limit, the tool asks before it starts |
| Compact tracker while running | A small always-on-top bar instead of the window |
| *Advanced:* Game window size | Steam / STOVE only, no setting: **Start** and **Test scan** resize the game window by themselves when it is not 16:9 or narrower than 960 px (a narrower window becomes 960 x 540) |
| *Advanced:* Restore game when minimized or covered | Steam / STOVE and MEmu. Restores a minimized game in the background and brings a covered Steam / STOVE window up without taking focus if its picture freezes; writes a log line each time |
| *Advanced:* ADB address | Emulator only. Empty: the tool finds the emulator |
| *Options:* Random tap delay / offset | 80–260 ms wait before each click / a random point near the button centre. Off by default. They do **not** protect your account |
| *Advanced:* Stop hotkey | Click the box, then press Ctrl or Alt with a key, or F1–F24 / Scroll Lock alone |

## Safety checks

- The item in the buy popup must be the target item; otherwise the tool cancels and stops.
- After a purchase the item must show as sold; after a refresh the list must change. The tool also checks that gold dropped by the
  price and Skystone by 3. A number it cannot read, or a different one, does not stop the run: it goes on with the number it
  worked out, writes that in the log and offers a problem report at the end.
- A button that gets no answer is pressed again: at most 3 times, 2.5 s apart. **Confirm** is pressed again only when a new picture
  still shows the same popup and your gold / Skystone did not change. If the game lags and takes two presses, it can still spend twice.
- **Stop** while the refresh popup is open presses *Cancel*, so no Skystone is spent.
- Right before **Confirm**, and after waiting for your mouse, it checks the screen again before it clicks.
- If the game loses its connection, it taps the message so the game reconnects.
- If a window covers the shop or another screen opens, it does not click: it waits for the shop (at most 60 s), then scans the list again. If the shop does not come back, it stops and saves a screenshot.

## Troubleshooting

| Message | What to do |
|---|---|
| Secret Shop screen not found | Open the Secret Shop, close all popups, set the game language to English, then press **Start** again |
| Several Epic Seven windows are open | Close the extra game windows |
| ADB is off in BlueStacks | Press **Turn on ADB for me** under *Game*, close BlueStacks, open it again on the Secret Shop, then press **Find again** |
| Cannot connect over ADB / The emulator blocks ADB | Turn on ADB in the emulator (see [Emulators](#emulators)), then press **Find again** |
| Epic Seven is not open in the emulator | Open the game on the Secret Shop, then press **Start** again |
| The emulator screen is W × H | Choose a landscape resolution in the emulator settings, for example 1920 × 1080 |
| Could not scroll the list / The mouse kept moving over the game window | Keep your mouse off the game while the tool runs, then start again |
| The game lost its connection to the server | The tool waits up to 60 s for the game to reconnect, then goes on where it was. If it stops, check the shop and start again |
| Clicked Confirm but the popup did not close | The purchase or refresh may have gone through or not: check the shop, your gold and Skystone, then start again |
| The game screen changed right before a click | Go back to the Secret Shop and start again |
| Administrator rights needed / Windows blocks the tool from clicking the game | The game runs as administrator: answer **Yes** to reopen the tool as administrator |
| Could not read gold / Skystone, or read it wrong | The run goes on with the number the tool worked out. When it ends, please press **Report** in the window that asks |
| The game window is too small / minimized / off-screen | Make it at least 720 px wide, restore it or move it onto the screen (**Start** waits until it can see the window; **Test scan** stops at once). In MEmu, the game picture inside the window must be at least 720 px wide, so make the window a little wider |
| The game is in fullscreen mode | Switch the game to windowed mode |

**Report a problem:** use the bug button at the top right ([SUPPORT.md](../SUPPORT.md)). Secret Shop adds the game window or
emulator screen size, how it takes screenshots and clicks, and why the last run stopped; the report file adds a self-test, your
settings, the history and the logs of the last three runs and of the last one that failed. The serial number of a real phone connected over ADB is replaced by
`<device>`. The tool always saves screenshots around each purchase and refresh, and before an error, in `logs/diag/` (last 5
good runs and last 5 failed ones). *Add game screenshots* is ticked, so a report includes pictures from around the stop. They can show your in-game name and
other players' names: untick it to leave them out.

**Delete runs:** in the *History* tab, select runs (Ctrl+click, Shift+click or Ctrl+A; the table shows the 200 newest) and press
**Delete**, the Delete key or right-click → **Delete** (**Delete N runs** for several); totals are recalculated. **Delete all** asks
first. **Undo** (or Ctrl+Z) brings them back until you select another run, start the tool again or close it. **Delete** and
**Delete all** are off while the tool runs; close `history.csv` in Excel first.

Everything the tool saves (settings, history, logs, screenshots, bug reports) is in `%LOCALAPPDATA%\Arkysuite\secret-shop`
(**Open data folder** in the *History* tab). Up to 1.3.0 it was in `%LOCALAPPDATA%\E7SecretShop`; a newer version moves it on
its first start.

## For developers

Needs Python 3.12 on Windows. `run.bat` sets up `.venv` and starts the tool; `.venv\Scripts\python.exe tests\run_tests.py` runs the
offline tests; `app.py --selftest` writes `selftest.txt` without clicking. The download is built from the main folder
([Run from source](../README.md#run-from-source)).

With Steam / STOVE, the tool captures the game window with `PrintWindow` (works while it is covered) and sends mouse messages to it (the real
mouse does not move). In an emulator, `shared/adb_game.py` talks to the adb server's socket. Screenshots come from the emulator's DLL
when it has one (`ldopengl` in LDPlayer, `nemu_ipc` in MuMu), from the MEmu render window, or from `screencap` (`shared/emu_capture.py`);
taps go through the bundled [MaaTouch](../shared/maatouch/README.md) (`shared/maatouch.py`) or `input`. Devices are told apart by the
program that listens on each ADB port. Screens and items are recognised by template matching.

Files: `app.py` (Tkinter interface), `shop.py` (engine: capture, clicks, recognition, limits), `ocr.py` (gold / Skystone, read by
two digit readers that must agree), `i18n.py` (interface text), `planner.py` (Summon Planner, with its own text), `build_assets.py`
(templates in `assets/` from the screenshots in `calib/`), `check_vision.py` and `tests/` (offline checks on `calib/`). **When the
game's look changes:** put new shop screenshots in `calib/`, adjust the crops in `build_assets.py` if needed, run it, then
`check_vision.py` and the tests.

## License

GPLv3, see [LICENSE](../LICENSE). The bundled MaaTouch (taps in emulators) is under the Apache License 2.0: see
[shared/maatouch](../shared/maatouch/README.md).
