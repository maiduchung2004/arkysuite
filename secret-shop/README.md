# Epic Seven Secret Shop auto refresh (Steam or Android emulator, PC)

**English** | [Tiếng Việt](docs/README.vi.md)

Refreshes the **Secret Shop** in *Epic Seven* (Steam PC client, or the Android game in an [emulator](#emulators)) and buys **Covenant Bookmarks**, **Mystic Medals** and
**Friendship Points** within the limits you set. It works in the background: your mouse and keyboard stay free, and other windows
may cover the game.

> **Use at your own risk.** Automating the game may break its Terms of Service and get your account banned.
> See the [disclaimer](../README.md#disclaimer).

It is part of [Arkysuite](../README.md#install) and is available in English and **Vietnamese**.

![Screenshot](docs/screenshot-en.png)

## Features

- Buys Covenant Bookmarks (184,000 gold), Mystic Medals (280,000 gold) and Friendship Points (18,000 gold).
- Limits on refreshes / Skystone and on purchases per item.
- Checks every purchase and refresh against the gold and Skystone really spent; anything unexpected stops it and saves a screenshot.
- About 4 seconds per refresh (1280×720 game window).
- Live progress, history of every run, pause and resume, stop hotkey (**Ctrl+Alt+End** by default).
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

Secret Shop also works with the Android version of the game in an emulator on your PC: BlueStacks 5, MuMu Player 12,
LDPlayer 9, NoxPlayer or MEmu. It talks to the emulator through ADB (Android Debug Bridge), the same way the emulators'
own tools do, so the emulator window can be covered by other windows.

1. Turn on ADB in the emulator:

   | Emulator | Where |
   |---|---|
   | BlueStacks 5 | In the tool, press **Turn on ADB for me**, close BlueStacks when asked, then open it again. By hand: Settings → Advanced → **Android Debug Bridge (ADB)** on → Save changes |
   | LDPlayer 9 | Settings → Other settings → ADB debugging → **Open local connection** |
   | MuMu Player 12, NoxPlayer, MEmu | Usually on already |

2. In the emulator settings, choose a 16:9 landscape resolution: **1280 × 720** or **1920 × 1080**. In MuMu Player 12, also turn
   off *Keep running in the background* (Settings → Other), or the tool cannot see the game.
3. Open the game in English on the Secret Shop, then choose **Emulator** in the tool. The *Game* box shows the emulator's name
   and screen size.

If the tool cannot find the emulator (for example BlueStacks with Hyper-V, or an emulator in bridged network mode), type the
ADB address the emulator shows in *Advanced → ADB address* (for example `127.0.0.1:5555`). With several emulators running, pick
one in the list under the status line. Google Play Games for PC has no ADB, so the tool cannot use it.

**Speed:** the tool uses the fastest way it knows for each emulator. In LDPlayer 9 and MuMu Player 12, it can read the screen
straight from the emulator; in the others, it takes screenshots through ADB, which is slower. Taps and swipes go through
MaaTouch, a small program the tool copies into the emulator. When you press **Start**, the log says which ways the tool uses.
If a fast way stops working during a run, the tool switches to a slower one by itself and writes a line in the log.

## Settings

| Setting | Meaning |
|---|---|
| Steam / Emulator | Where the game runs. The tool remembers your choice; the first time it picks the one it finds |
| Buttons at the top right | Sound at the end (another one on an error); keep the game on top (turning it off or closing the tool restores the previous state); show the small bar (while running); light / dark; then, set apart, Arkysuite on GitHub and *Support Arkysuite* (coming soon) |
| Max buys (next to each item) | Purchases per item in one run; the tool stops when every ticked item reaches its limit |
| Max refreshes | 1 refresh = 3 Skystone; the Skystone total is shown next to it |
| Empty field (*no limit*) | No limit. With no refresh limit, the tool asks before it starts |
| Compact tracker while running | A small always-on-top bar instead of the window while it runs |
| *Advanced:* Size + Apply | Steam only. Game window size (16:9). **Start** and **Test scan** also resize it when it is not 16:9 or narrower than 960 px |
| *Advanced:* Restore the game when minimized | Steam only. Restores the game in the background without taking focus, and writes a line in the log each time |
| *Advanced:* ADB address | Emulator only. Empty: the tool finds the emulator itself |
| *Advanced:* Random tap delay / offset | Waits 0.1–0.2 s before each click / clicks a random point inside the button. Off by default. They do **not** protect your account |
| *Advanced:* Save diagnostic images | Saves screenshots around every purchase and refresh in `logs/diag/` for bug reports. Off by default |
| *Advanced:* Stop hotkey | Click the box and press the keys: Ctrl or Alt with a key, or F1–F24 / Scroll Lock alone |

## Safety checks

- Before it confirms a purchase, the item in the popup must be the target item; otherwise it cancels and stops.
- After a purchase, gold must drop by exactly the price. After a refresh, Skystone must drop by exactly 3 and the list must change.
  **Confirm** of a refresh is pressed only once, so a slow server cannot cause a double refresh.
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
| Could not read gold / Skystone | Choose 1280 × 720 or larger and press **Apply** |
| The game window is too small / minimized / off-screen | Make it at least 720 px wide, restore it or move it onto the screen (the tool waits up to 5 minutes) |
| The game is in fullscreen mode | Switch the game to windowed mode |

**Report a problem:** press **Create bug report** (*History* tab) and attach the zip it shows. For a better report, tick
*Save diagnostic images* and make the problem happen again first.

Everything the tool saves (settings, history, logs, screenshots, bug reports) is in `%LOCALAPPDATA%\E7SecretShop`
(**Open data folder** in the *History* tab).

## For developers

Needs Python 3.12 on Windows. `run.bat` sets up `.venv` and starts the tool; `.venv\Scripts\python.exe tests\run_tests.py` runs the
offline tests; `app.py --selftest` writes `selftest.txt` without clicking. The download is built from the main folder (see the main README).

With Steam, the tool captures the game with `PrintWindow` (works while it is covered) and sends mouse messages to the game window (the
real mouse does not move). In an emulator, `shared/adb_game.py` sends screenshots and taps through the adb server's socket; it runs the
emulator's adb.exe only to find devices, to check that the game is open, or when the server does not answer. Screenshots come from the
emulator's own DLL (`ldopengl` in LDPlayer, `nemu_ipc` in MuMu, see `shared/emu_capture.py`) when it has one and the DLL's frames match
those from `screencap`; otherwise they come from `screencap`. Taps and swipes go through the bundled
[MaaTouch](../shared/maatouch/README.md) (`shared/maatouch.py`), otherwise through `input`. The tool tells the devices apart by the
program that listens on each device's ADB port, so it finds the right emulator even when BlueStacks and LDPlayer both use port 5555.
Either way, it recognises screens and items by template matching.

| File | Purpose |
|---|---|
| `app.py` | Interface (Tkinter) |
| `e7bot.py` | Engine: capture, clicks, recognition, main loop, limits |
| `ocr.py` | Reads gold / Skystone with two independent digit readers; a number counts only when both agree |
| `i18n.py` | Interface text in English and Vietnamese |
| `build_assets.py` | Builds the templates in `assets/` from the screenshots in `calib/` |
| `check_vision.py`, `tests/` | Offline checks on the screenshots in `calib/` |

**When the game's look changes:** put new shop screenshots in `calib/`, adjust the crops in `build_assets.py` if needed, run it, then
`check_vision.py` and the tests.

## License

MIT, see [LICENSE](../LICENSE). The bundled MaaTouch (taps in emulators) is under the Apache License 2.0: see
[shared/maatouch](../shared/maatouch/README.md).
