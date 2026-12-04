# Auto Repeat Battle for Epic Seven

**English** | [Tiếng Việt](docs/README.vi.md)

Plays one *Epic Seven* stage again and again (Steam client), for example for the Specialty Change quest "Eliminate 350 Wild Plants".
It looks at the game window and sends clicks to it in the background: other windows may cover the game, and your mouse stays free.

> **Use at your own risk.** Automating the game may break its Terms of Service and get your account suspended or banned.
> See the [disclaimer](../README.md#disclaimer).

It is part of [Arkysuite](../README.md#install).

## Use

1. Open the stage you want: its info screen (green **Ready** button), the team screen (**Start** button, with **AUTO** on), or the
   **Try again** screen after a battle.
2. Enter the number of battles. If you want, turn on **Buy Energy with Leif** and set the most Leif it may use (empty = no limit).
   **Stop after (minutes)** ends the run after the battle in progress.
3. Press **Start**. Stop with **Stop** or **F8**.

**Pause** finishes the battle in progress and waits between two battles. You can use the game, then go back to the stage and press **Resume**.
If the game gets minimized, the tool waits and continues when you open it again.

The interface is in English or Vietnamese, with a light and a dark theme. Every run has a log, and the *History* tab lists all runs.

| Setting | Meaning |
|---|---|
| Size + Apply | Game window size (16:9). **Start** resizes the window by itself when it is not 16:9 or is narrower than 960 px |
| Keep game on top | Turning it off or closing the tool restores the previous state |
| Random tap delay / offset | Waits 0.1–0.2 s before each click / clicks a random point inside the button. This does **not** protect your account |
| Sound when done, compact tracker | A sound at the end; a small bar instead of the window while it runs |

## Safety

- It clicks only on screens it recognises. An unknown screen that does not change for a while (a defeat, a new popup) or a battle that takes
  longer than the time you set stops the run and saves screenshots.
- After a defeat it stops and does not press *Try again*.
- It **never spends Skystone**. It presses *Buy* for Energy only when Leif is in its usual place and selected, and checks again right before
  the click. Otherwise it cancels and stops.
- If the game loses its connection, it taps the message so that the game reconnects, and stops when that takes more than two minutes.
- While you move your mouse over the game, it waits.

## For developers

`python rbsc.py --selftest` checks the recognition on game screenshots (`calib/`, not published). `python tests/test_loop.py` runs the loop on
a fake game window. **Record** saves screenshots and your own clicks to `calib\record_*\` without sending anything to the game; use it to get
pictures of a new screen, then run `build_assets.py`.
