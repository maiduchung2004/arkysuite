# E7 Secret Shop Refresh (Steam)

A small Windows tool that refreshes the **Secret Shop** in *Epic Seven* (Steam PC client) and buys
**Covenant Bookmarks**, **Mystic Medals** and **Friendship Points** for you, within the Skystone and gold limits you set.

> **Use at your own risk.** Automating a game may break its Terms of Service and can get your account
> suspended or banned. This project is not affiliated with Smilegate or Super Creative.
> Read the [disclaimer](#disclaimer) before using it.

![Screenshot](docs/screenshot-en.png)

## Features

- Runs in the background: it does not take over your mouse or keyboard, and the game window may be covered by other windows.
  If you move your mouse over the game while it runs, the tool pauses until the mouse stays still or leaves the game.
- Buys Covenant Bookmarks (184,000 gold), Mystic Medals (280,000 gold) and Friendship Points (18,000 gold).
- Limits: max refreshes / Skystone and max purchases per item.
- Checks every step: the item in the purchase popup, the gold and Skystone actually deducted, the list really refreshed.
  Anything unexpected stops the tool and saves a screenshot.
- Sets the game window to 16:9 by itself (960×540, 1024×576, 1280×720, 1600×900 or 1920×1080) when you start.
- Live progress: purchases, Skystone spent, refreshes, estimated time left; a history of every run with lifetime
  totals (how many Skystone one Covenant / Mystic purchase cost you on average).
- Pause and resume a run (to use the game for a moment) without losing its progress or limits.
- Keeps the PC from sleeping or turning off the screen while it runs.
- Only one copy of the tool runs at a time (opening it again brings the running one to the front).
- Optional compact tracker bar while running, option to keep the game window on top, sound when a run ends.
- About 4 seconds per refresh (measured with a 1280×720 game window).
- English / Vietnamese interface, light / dark theme. Stop at any time with a hotkey (default **Ctrl+Alt+S**, changeable).

## Requirements

- Windows 10 (version 2004 or later) or Windows 11.
- *Epic Seven* from **Steam**, with the game language set to **English**, in **windowed** mode.

## Install

Secret Shop is part of **[Arkysuite](../README.md#install)**: install that, start it and choose *Secret Shop* on the left.

It can also be built as a program of its own, `E7SecretShop.exe` (see [Run from source](#run-from-source)); the rest of this
page uses that name. In Arkysuite everything works the same.

A Vietnamese guide is in [docs/README.vi.md](docs/README.vi.md).

The program is not code-signed, so Windows SmartScreen may show *"Windows protected your PC"*:
click **More info → Run anyway**. Some antivirus programs flag tools that send clicks to other windows;
you can check the source code in this repository and build the program yourself (see [Run from source](#run-from-source)).

**Updating:** extract the new version anywhere (you can delete the old folder). Your settings and history are kept in
`%LOCALAPPDATA%\E7SecretShop`, not in the program folder. Versions before this one kept them next to the program;
they are copied over automatically the first time.

## Quick start

1. Open the game and go to the **Secret Shop**. Close all popups.
2. Start `E7SecretShop.exe`. Under **Game window** it should say *Found*.
3. Press **Test scan** (no clicks). The tool only scrolls the list and reports the gold / Skystone it reads and the
   target items it sees. Check that the numbers are right.
4. Tick the items to buy, set your limits, press **Start**. If the game window is not 16:9 (or is too small), the tool
   resizes it to the size you chose (1280 × 720 by default) first. Your settings are saved when you press Start.
5. Stop with **Stop** or the stop hotkey. The tool finishes the current action, then stops. **Pause** waits until the
   current step is done, then lets you use the game; go back to the Secret Shop and press **Resume** to continue
   with the same limits.

You can keep using your PC while it runs. If you move your mouse over the game window, the tool waits until the mouse
stays still for a second or leaves the game; if it keeps moving for 10 seconds, the tool stops so it never clicks
something you opened yourself.

## Settings

| Setting | Meaning |
|---|---|
| Size + Apply | Game window size (16:9). **Apply** resizes now; **Start** / **Test scan** resize automatically when the game window is not 16:9 or is narrower than 960 px. On a small screen the tool uses the largest 16:9 size that fits. |
| Keep game on top | Keeps the game window above other windows. Unticking it (or closing the tool) restores the previous state. |
| Restore the game when minimized | If the game gets minimized, the tool restores it in the background without taking focus. |
| Items to buy | Items the tool buys when it sees them in stock. |
| Max refreshes / Max Skystone | Two ways to set the same limit (each refresh costs 3 Skystone). Fill one and the other is locked and shows the matching number; clear it to unlock both. |
| Max Covenant / Mystic / Friendship buys | Purchases per item in one run. The tool stops when all selected items reach their limit. |
| Blank field | No limit. Numbers may use thousands separators (`1,000`). The **?** button explains every limit. |
| Random tap delay | Waits a random 0.1–0.2 s before each click and varies how long the click is held. Off by default; makes each refresh a little slower. |
| Random tap offset | Clicks a random point in a box around the centre of each button that is 80% of the button's width and height, so always inside the button. Off by default. The **i** button next to *Options* explains both random tap options. |
| Sound when done | Windows sound when a run ends (a different one when it stops on an error). |
| Save diagnostic images | Saves screenshots around every purchase and refresh in `logs/diag/` (newest 300 per run, last 5 runs). Off by default; turn it on when you want to report a problem. Screenshots of the seconds before an error are always saved. |
| Compact tracker while running | Replaces the main window with a small always-on-top bar (purchases, Skystone, elapsed time, Pause, Stop). The expand button brings the main window back. |
| Stop hotkey | Click the box and press the new keys (Esc cancels). Needs Ctrl or Alt, or F1–F24 / Scroll Lock on its own. |
| ☾ / ☀, language | Light or dark theme; English or Vietnamese. |

The random tap options make clicks less uniform. They do **not** make the tool undetectable and do not protect your
account (see the [disclaimer](#disclaimer)).

The tool asks for confirmation when no Skystone or refresh limit is set.

## How it works

The tool captures the game window with `PrintWindow` (works while it is covered) and sends mouse messages directly to
the game window (your real mouse is not moved). It recognises the shop, popups and items by template matching, and
reads gold / Skystone with two independent readers of its own (per-digit templates, and whole-digit image matching);
a number is only trusted when both agree. No Windows OCR language pack is needed.

Safety checks:

- Before confirming a purchase, the item icon in the popup must match the target item; otherwise the tool presses
  Cancel and stops.
- After each purchase: gold must drop by exactly the price and the Buy button must turn to sold.
- After each refresh: Skystone must drop by exactly 3 and the list must change. The refresh **Confirm** button is
  pressed only once, so a slow server cannot cause a double refresh.
- If the tool had to wait for your mouse, it checks the screen again right before clicking; if a popup was closed or
  another screen opened meanwhile, it stops instead of clicking.
- If the game loses its connection, the tool taps the message so the game reconnects and waits for the result; any
  other unexpected screen (error popup, …) stops the tool and saves a screenshot to `logs/`.

## Troubleshooting

| Message | What to do |
|---|---|
| Secret Shop screen not found | Open the Secret Shop, close all popups, make sure the game language is English. |
| Several Epic Seven windows are open | Close the extra game windows: the tool only controls one. |
| Could not scroll the list | Keep your mouse off the game window while the tool runs, then start again. |
| The mouse kept moving over the game window … stopped | Move your mouse away from the game (or leave it still) while the tool runs. |
| The game lost its connection to the server | A network / server problem of the game. The tool taps the "connection error" message so the game reconnects and waits up to 60 s for the result; it never clicks Refresh / Buy again. If no result comes back it stops: check the shop (gold / Skystone, list) and start again. |
| The game screen changed while waiting for the mouse | You opened or closed something in the game during a pause. Go back to the Secret Shop and start again. |
| Administrator rights needed / Windows blocks the tool from clicking the game | The game runs as administrator, so the tool must too: answer **Yes** to reopen it as administrator, or right-click `E7SecretShop.exe` → **Run as administrator**. |
| Could not read gold / Skystone | Choose a window size of 1280 × 720 or larger and press Apply. |
| The game window is too small / minimized / off-screen | Make the window at least 720 px wide, restore it, or move it fully onto the screen. The tool waits up to 5 minutes. |
| The game is in fullscreen mode | Switch the game to windowed mode so the tool can resize it. |

**Self-test:** run `E7SecretShop.exe --selftest`. It writes `selftest.txt` to `%LOCALAPPDATA%\E7SecretShop` with the
version, whether the templates load, whether the game needs administrator rights, and (if the game is
open on the Secret Shop) the gold / Skystone it reads. It does not click anything.

**Reporting a problem:** press **Create bug report** (History tab). The tool runs the self-test and packs the settings,
history, recent logs and screenshots into one zip in `%LOCALAPPDATA%\E7SecretShop\reports` and shows it in Explorer;
attach that file. For the most useful report, tick *Save diagnostic images* and reproduce the problem first.

## Files

Everything the tool writes is in `%LOCALAPPDATA%\E7SecretShop` (paste that into the Explorer address bar, or use
**Open data folder** in the History tab):

| File | Content |
|---|---|
| `settings.json` | Your settings, saved when you press Start and when you close the tool. |
| `logs/history.csv` | One line per run: refreshes, Skystone / gold spent, items bought, stop reason (shown in the History tab). |
| `logs/run_*.log` | Detailed log of each run. |
| `logs/*.png` | Screenshots saved when the tool stopped on an unexpected screen. |
| `logs/diag/run_*/` | Screenshots of the seconds before an error, and diagnostic images (last 5 runs). |
| `reports/*.zip` | Bug reports made with **Create bug report**. |
| `selftest.txt` | Result of `--selftest`. |

## Run from source

Requires Python 3.12 on Windows.

```bat
run.bat                                     :: first run creates .venv and installs requirements.txt
.venv\Scripts\python.exe tests\run_tests.py :: offline tests (do not touch the game)
build_exe.bat                               :: builds dist\E7SecretShop.zip
```

| File | Purpose |
|---|---|
| `app.py` | User interface (Tkinter). |
| `e7bot.py` | Engine: capture, clicks, recognition, main loop, limits. |
| `ocr.py` | Reading gold / Skystone (two independent digit readers). |
| `i18n.py` | All interface text in English and Vietnamese. |
| `build_assets.py` | Builds the templates in `assets/` from the screenshots in `calib/`, and the interface icons in `assets/ui/` from `calib/ui_icons/` (`build_assets.py ui` rebuilds only the icons, `build_assets.py glyphs` only the whole-digit images). |
| `check_vision.py`, `tests/` | Offline checks on the screenshots in `calib/`. |

**When the game's look changes** (new shop background, new icons): take new screenshots of the shop into `calib/`,
update the crop coordinates in `build_assets.py` if needed, run `build_assets.py`, then `check_vision.py` and
`tests\run_tests.py`.

## Disclaimer

- This is an unofficial, fan-made tool. It is **not affiliated with, endorsed by or supported by** Smilegate,
  Super Creative or Steam. *Epic Seven* and all related names and images belong to their owners.
- Using automation tools may violate the game's **Terms of Service**. The publisher may **suspend or permanently ban**
  accounts that use such tools. **You alone decide whether to use this tool and accept that risk.**
- The software is provided **"as is", without warranty of any kind**. The authors are **not liable** for any loss or
  damage, including account suspension or ban, loss of Skystone, gold, items or other in-game resources, or any
  other consequence of using or being unable to use it.
- The game can change at any time and make the tool misbehave. Watch the first runs, keep limits on what it may spend,
  and stop the tool if anything looks wrong.
- You are responsible for complying with the game's terms and the laws of your country.

## License

MIT — see [LICENSE](LICENSE).
