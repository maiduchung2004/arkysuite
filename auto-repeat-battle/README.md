# Auto Repeat Battle for Epic Seven

**English** | [Tiếng Việt](docs/README.vi.md)

Replays one *Epic Seven* stage or advances through **Story** stages automatically on **Steam / STOVE** or an **Android emulator**
(over ADB; tested with BlueStacks 5), for example for Specialty Change quests or clearing Episode chapters.
It clicks in the background: other windows may cover the game, and your mouse stays free.

> **Use at your own risk.** Automating the game may break its Terms of Service and get your account banned.
> See the [disclaimer](../README.md#disclaimer).

It is part of [Arkysuite](../README.md#install) and is available in English and **Vietnamese**. On a phone, use the Android or iPhone app: see [Install](../README.md#install).

## Use

1. Choose **Steam / STOVE** or **Emulator** under **Game** (for emulators, enable ADB and use any landscape resolution; 1920 × 1080 or
   1280 × 720 is still a good choice; see the [emulator guide](../secret-shop/README.md#emulators)).
2. Choose **Repeat stage** (replay the same stage) or **Story** (advance to the next stage after each clear, skipping story scenes
   and closing *Story Clear* popups). Full-screen cutscenes without a Skip button are skipped in both modes by holding the screen.
   In a Friendly Stage the tool talks to the NPC first, then follows the red direction.
3. Open the stage: its info screen (**Ready**), the team screen (**Start** / **Start Quest**) or the **Try again** screen. **AUTO** must already be on in battle, or turn on *Auto always on*.
4. Enter the number of battles / stages (leave blank for unlimited). Optional limits: **Buy Energy with Leif** (with **Max Leif**: 1 by default, blank = no limit), **Stop after (minutes)**, and **Max minutes per battle** (blank = no limit). The Energy amount beside **Max Leif** updates as you type (80 Energy per Leif) and disappears when the field is blank.
5. Press **Start**. Stop with **Stop** or **F8**.

**Pause** waits until the current battle ends; use the game, go back to the stage and press **Resume**. If the game gets minimized,
the tool waits until you open it again and calls you once (its taskbar button flashes, with a short sound if the sound is on), or
restores the game itself with *Restore the game when minimized*. The progress bar shows only when the number of battles /
stages or **Stop after (minutes)** is set. The *History* tab lists every run: select a run to press **Report**, or delete runs with **Delete** (Delete key or right-click), **Delete all** (asks first) and **Undo** (Ctrl+Z). Deleting is off while the tool runs and keeps logs and screenshots. **Open data folder** opens the tool's folder.

| Setting | Meaning |
|---|---|
| Buttons at the top right | Sound at the end; keep the game on top (turning it off or closing the tool restores the previous state); show the small bar (while running); light / dark; then Arkysuite on GitHub, *Report a problem or send feedback* and *Support Arkysuite* (bank transfer QR or GitHub Sponsors) |
| *Modes:* Auto always on | Turns the **AUTO** button in battle back on when it is off. Off by default: **AUTO** must already be on in battle. The AUTO switch under the Supporter on the team screen is left as you set it |
| Compact tracker while running | A small bar replaces the window while it runs |
| *Advanced:* Game window *(Steam / STOVE)* | No size setting: **Start** resizes the game window by itself when it is not 16:9 or narrower than 960 px (to 960 × 540 at the smallest) |
| *Advanced:* ADB address *(Emulator)* | Manual ADB address (for example `127.0.0.1:5555`); blank = auto-detect |
| *Limits:* Max minutes per battle | A longer battle stops the run |
| *Advanced:* Restore game when minimized or covered | Restores a minimized game in the background and brings a covered Steam / STOVE window up without taking focus if its picture freezes, and writes it in the log. Off by default: the tool waits until you open the game |
| *Options:* Random tap delay / offset | Waits an extra 150–450 ms before each click / clicks a random point near the button centre. This does **not** protect your account |

To report a problem or send feedback, use the bug button at the top right. A problem report shows you first what it adds (game window
size, run settings, why the last run stopped) and can attach the logs of the last three runs; nothing is sent until you press
**Send**. Details: [SUPPORT.md](../SUPPORT.md).

## Safety

- It clicks only on screens it recognises. One exception: on a moving full-screen scene it touches an empty spot up to three times,
  because the game shows only then that the scene can be skipped. An unknown screen that stays still (a defeat, a new popup) or a battle longer than the time
  you set stops the run and saves screenshots.
- After a defeat it stops and does not press *Try again*.
- It **never spends Skystone**: it buys Energy only when Leif is selected, checks again right before the click, and otherwise cancels
  and stops.
- If the game loses its connection, it taps the message every 5 s so the game reconnects, and stops after one minute.
- It waits while you move your mouse over the game.

## For developers

`python arb.py --selftest` checks the recognition on game screenshots (`calib/`, not published). `python tests/test_loop.py` runs the
loop on a fake game window; `python tests/test_stop_key.py` checks the Stop button when F8 is taken. **Record** (only with `--dev` or
`ARKYSUITE_DEV=1`) saves screenshots and your own clicks to `calib\record_*\` without clicking in the game; use it for a new screen,
then run `build_assets.py`.
