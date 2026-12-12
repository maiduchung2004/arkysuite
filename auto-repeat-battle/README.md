# Auto Repeat Battle for Epic Seven

**English** | [Tiếng Việt](docs/README.vi.md)

Replays one *Epic Seven* stage or advances through **Story** stages automatically on **Steam** or an **Android emulator**
(BlueStacks, LDPlayer, MuMu, MEmu over ADB), for example for Specialty Change quests or clearing Episode chapters.
It clicks in the background: other windows may cover the game, and your mouse stays free.

> **Use at your own risk.** Automating the game may break its Terms of Service and get your account banned.
> See the [disclaimer](../README.md#disclaimer).

It is part of [Arkysuite](../README.md#install) and is available in English and **Vietnamese**.

## Use

1. Choose **Steam** or **Emulator** under **Game** (for emulators, enable ADB and use a 16:9 landscape resolution; see the
   [emulator guide](../secret-shop/README.md#emulators)).
2. Choose **Repeat stage** (replay the same stage) or **Story** (advance to the next stage after each clear, skipping story scenes
   and closing *Story Clear* popups).
3. Open the stage: its info screen (**Ready**), the team screen (**Start** / **Start Quest**, with **AUTO** on) or the **Try again** screen.
4. Enter the number of battles / stages (leave blank for unlimited). Optional limits: **Use Leif** (with a max Leif limit), **Stop after (minutes)**, and **Max minutes per battle** (blank = no limit).
5. Press **Start**. Stop with **Stop** or **F8**.

**Pause** waits until the current battle ends; use the game, go back to the stage and press **Resume**. If the game gets minimized, the
tool waits until you open it again and calls you once: its taskbar button flashes, with a short sound if the sound is on (or it
restores the game itself with *Restore the game when minimized*). The progress bar shows only when the number of battles / stages or
**Stop after (minutes)** is set. The *History* tab lists every run.

| Setting | Meaning |
|---|---|
| Buttons at the top right | Sound at the end; keep the game on top (turning it off or closing the tool restores the previous state); show the small bar (while running); light / dark; then, set apart, Arkysuite on GitHub, *Report a problem or send feedback* and *Support Arkysuite* (coming soon) |
| Compact tracker while running | A small bar instead of the window while it runs |
| *Advanced:* Game size + Set *(Steam)* | Game window size (16:9). **Start** resizes it when it is not 16:9 or narrower than 960 px |
| *Advanced:* ADB address *(Emulator)* | Optional manual ADB address (for example `127.0.0.1:5555`); leave blank for auto-detection |
| *Limits:* Max minutes per battle | A battle that takes longer stops the run |
| *Advanced:* Restore the game when minimized | Restores the game in the background without taking focus, and writes a line in the log each time. Off by default: the tool waits until you open the game again |
| *Advanced:* Random tap delay / offset | Waits 0.1–0.2 s before each click / clicks a random point inside the button. This does **not** protect your account |

The bug button at the top right, *Report a problem or send feedback* (introduced in 1.4.0), opens a menu: **Report a problem…** or
**Send feedback…**. Each opens a small window, and from there your browser on a GitHub form or on the [report page](https://maiduchung2004.github.io/arkysuite/report/)
(to send privately, without an account). A problem report adds technical details that you see first (game window
size, run settings, why the last run stopped) and can include a file with the logs of the last three runs. Nothing is posted until
you press the send button there; the technical details shown in the window travel in the link your browser opens.

## Safety

- It clicks only on screens it recognises. An unknown screen that stays still (a defeat, a new popup) or a battle longer than the time
  you set stops the run and saves screenshots.
- After a defeat it stops and does not press *Try again*.
- It **never spends Skystone**: it buys Energy only when Leif is selected, checks again right before the click, and otherwise cancels
  and stops.
- If the game loses its connection, it taps the message so the game reconnects, and stops after two minutes.
- It waits while you move your mouse over the game.

## For developers

`python rbsc.py --selftest` checks the recognition on game screenshots (`calib/`, not published). `python tests/test_loop.py` runs the
loop on a fake game window; `python tests/test_stop_key.py` checks the Stop button when F8 is taken. **Record** (shown only when the tool runs with `--dev` or `ARKYSUITE_DEV=1`) saves screenshots and your own clicks to `calib\record_*\` without clicking in the game; use it
for a new screen, then run `build_assets.py`.
