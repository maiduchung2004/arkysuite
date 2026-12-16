# Artena's Idle Forge for Epic Seven

**English** | [Tiếng Việt](docs/README.vi.md)

Plays the *Epic Seven* event of the same name for you on **Steam** or an **Android emulator** on PC (BlueStacks, MuMu,
LDPlayer, NoxPlayer, MEmu over ADB): it sells the
storage when it is full (or when it holds the number of items you set), buys upgrades, starts **FEVER**, plays the **Challenge** when it is ready and claims Mission
and Request rewards.
It clicks in the background: other windows may cover the game, and your mouse stays free.

On a phone, use the Android app: see [Install](../README.md#install).

> **Use at your own risk.** Automating the game may break its Terms of Service and get your account banned.
> See the [disclaimer](../README.md#disclaimer).

It is part of [Arkysuite](../README.md#install) and is available in English and **Vietnamese**.

![Screenshot](docs/screenshot-en.png)

## Use

Before you start, get the **Auto Forging** upgrade in the event: the tool does not tap **Strike** or the three skills on
the right.

1. Choose **Steam** or **Emulator** under **Game** (for emulators, enable ADB and use a 16:9 landscape resolution; see the
   [emulator guide](../secret-shop/README.md#emulators)), then open the **Artena's Idle Forge** event screen in the game.
2. Under **Tasks**, choose your **Server** first (default Global): the tool uses it to know when Requests start again
   each day. Then turn on what the tool should do (all are on by default).
   Optional: **Sell at (items)**, below the task switches, sells as soon as the storage holds that many items (default 30;
   blank = only when it is full; it works only while **Sell items** is on).
3. Optional: **Check every (seconds)** (default 5) and **Stop after (minutes)** (blank = no limit).
4. Press **Start**. The tool keeps working until you press **Stop** or **F9**.

**Stop** lets the tool finish the current step (for example the purchase in progress, or closing the panel it opened) and
then stops; the button then reads **Stop now (F9)**: press it again to stop at once. **Pause** waits for the current step
too; press **Resume** to continue. If the game gets minimized, the tool waits until you open it again and calls you once
(the taskbar button flashes, with a short sound when the sound is on), or restores it itself with *Restore the game when
minimized*. When a run ends by itself, the tool plays a sound and flashes its taskbar button; when you stop it yourself, it
stays quiet. The progress bar shows only when **Stop after (minutes)** is set. The *History* tab lists every run.

| Task | What the tool does |
|---|---|
| Sell items | When the storage box at the bottom right shows **Full**, it opens Storage, presses **Sell All** and closes the popup. If the game ignores the tap on the storage box or on **Sell All** (nothing changes), the tool taps it again (see *Safety*) |
| Sell at (items) | Also sells when the count on the storage box (for example *100/380*) reaches this number (default 30). Blank or 0: only when the storage is full. While flying numbers cover the count, the tool cannot read it and simply looks again later |
| Buy upgrades | When the **Upgrade** button shows the orange arrow, it opens the panel and buys the first card with an orange arrow, waits for the list to settle, and repeats until no card has one; then it closes the panel |
| Challenge | When the 4 dots under **Challenge** are green and all upgrades are bought (no orange arrow on **Upgrade**, or **Buy upgrades** is off), it opens the popup and presses **Challenge** only if the button is lit; otherwise it closes the popup and looks again later. During the Challenge it clicks nothing. If the Challenge is won, it presses **Confirm**; if it is lost, it presses **Back** (never **Retry**) and tries again after 1 minute, once all upgrades are bought |
| FEVER | Presses the **FEVER** ring when it shows 100% and Artena still has at least about a quarter of her stamina (the game ignores FEVER while she is tired) |
| Claim Missions | When the Mission card at the top right glows (the mission is done), it clicks the card once to claim the reward |
| Requests | When the **Request** button shows an orange dot (a *Daily Delivery* request is finished), it opens the popup and clicks the leftmost finished card once: the game gives the rewards of every finished request at once. Then it closes the popup. A claimed card shows a green *Complete* stamp and moves to the end of the list. While some cards are not finished yet, the tool claims again each time the button shows the dot (it waits at least 5 minutes between two looks). When every card shows the *Complete* stamp, every request of the day is claimed: the tool does not open Request again until the daily reset of the chosen **Server**, even after a restart. If there is nothing to claim, it looks again after 5 minutes. If the button keeps its dot and there is still nothing to claim, it waits longer each time (10, 20, then 30 minutes). It never opens the *Special Delivery* tab, and it claims nothing if the popup shows that tab |

It also closes the *Forge Level Up*, *Crafting Info*, *Storage* and *Request* popups with *Tap to close.*

| Setting | Meaning |
|---|---|
| Buttons at the top right | Sound at the end; keep the game on top (turning it off or closing the tool restores the previous state); show the small bar (while running); light / dark; then, set apart, Arkysuite on GitHub, *Report a problem or send feedback* (one bug button with a menu) and *Support Arkysuite* (coming soon) |
| Compact tracker while running | A small bar instead of the window while it runs |
| *Advanced:* Game size + Set *(Steam)* | Game window size (16:9). **Start** resizes it when it is not 16:9 or narrower than 960 px |
| *Advanced:* ADB address *(Emulator)* | Optional manual ADB address (for example `127.0.0.1:5555`); leave blank for auto-detection |
| *Advanced:* Restore the game when minimized | Restores the game in the background without taking focus. Off by default: the tool waits until you open the game again |
| *Advanced:* Random tap delay / offset | Waits a little before each click / clicks a random point inside the button. This does **not** protect your account |

## Safety

- It clicks only on screens it recognises. If the game ignores a press (nothing changes), the tool presses again, but
  only while the screen is exactly the same as before the first press; at most 5 presses per step, then it stops.
  **Retry** is never pressed.
- It never clicks **Exchange** (it spends Gold coins), the back arrow, the **?** button, **Retry**, the skill circles or
  **Strike** / **Auto Forging**. It clicks the Mission card only to claim a reward, and **Request** only to claim
  finished Requests (never the *Special Delivery* tab). Every click is checked against these areas first.
- It stops after a few seconds, without clicking, on an unknown popup, an unknown screen, a game warning or a lost connection, and
  saves the last screenshots to `logs\diag\`.
- On Steam, it waits while you move your mouse over the game (on an emulator it taps over ADB, so your mouse does not matter).

## For developers

`python tests/run_tests.py` checks the recognition on game screenshots (`calib/`, not published; skipped when missing),
runs the loop on a fake game window and checks the window. `python build_assets.py` cuts the templates in `assets/` from
`calib/`.
