# Artena's Idle Forge for Epic Seven

**English** | [Tiếng Việt](docs/README.vi.md)

Plays the *Epic Seven* event of the same name for you on **Steam / STOVE** or an **Android emulator** on PC (over ADB; tested
with BlueStacks 5): it sells the storage, buys upgrades, starts **FEVER**, plays the **Challenge** and claims Mission and
Request rewards. It clicks in the background: other windows may cover the game, and your mouse stays free. It is part of
[Arkysuite](../README.md#install) and is available in English and **Vietnamese**. On a phone, use the Android or iPhone app.

> **Use at your own risk.** Automating the game may break its Terms of Service and get your account banned.
> See the [disclaimer](../README.md#disclaimer).

## Use

1. In the event, get the **Auto Forging** upgrade first: the tool does not tap **Strike** or the three skills on the right.
2. Under **Game**, choose **Steam / STOVE** or **Emulator** (emulator: enable ADB and use any landscape resolution; 1920 × 1080
   or 1280 × 720 is still a good choice; see the [emulator guide](../secret-shop/README.md#emulators)), then open the
   **Artena's Idle Forge** event screen.
3. Under **Tasks**, choose your **Server** (default Global; it sets the daily reset of Requests) and the tasks to run
   (all on by default).
4. Press **Start**. The tool runs until you press **Stop** or **F9**, or until **Stop after (minutes)** is over.

**Stop** and **Pause** first finish the current step. After **Stop** the button reads **Stop now (F9)**: press it to stop at
once. **Resume** continues after a pause. If the game gets minimized, the tool waits until you open it again and calls you
once (the taskbar button flashes, with a short sound if the sound is on), or restores it itself with
*Restore the game when minimized*. The *History* tab lists every run: select a run to press **Report**, or delete runs with **Delete** (Delete key or right-click), **Delete all** (asks first) and **Undo** (Ctrl+Z). Deleting is off while the tool runs and keeps logs and screenshots. **Open data folder** opens the tool's folder.

| Task | What the tool does |
|---|---|
| Sell items | Sells everything (**Sell All**) when the storage box at the bottom right shows **Full** |
| Sell at (items) | Also sells when the storage count (for example *100/380*) reaches this number (flying numbers can hide the count). Default 30; blank or 0 = only when full; needs **Sell items** |
| Buy upgrades | When **Upgrade** shows the orange arrow or the orange **N** badge, buys every card with an orange arrow, one at a time |
| Challenge | When the 4 dots under **Challenge** are green, all upgrades are bought (or **Buy upgrades** is off) and the button is lit, it fights and clicks nothing until the result. Won: **Confirm**. Lost: **Back**, buy the remaining upgrades if there is enough money, fight again 1 minute later at the earliest. Once every card is *Upgrade Complete* or *Unlocks at Lv. …*, a loss is answered with **Retry** (then **Confirm** if asked); with **Buy upgrades** off, always **Back**. Stops after 10 losses in a row |
| FEVER | Presses the **FEVER** ring at 100% while Artena has at least about 1/4 of her stamina (the game ignores FEVER while she is tired) |
| Claim Missions | Clicks the Mission card at the top right once when it glows (mission done) |
| Requests | When **Request** shows an orange dot or the orange **N** badge, clicks the leftmost finished *Daily Delivery* card once (this claims every finished request). With nothing to claim, it looks again after 5 minutes, then waits longer (10, 20, then 30 minutes) while the dot stays. When every card shows *Complete*, it waits for the daily reset of the chosen **Server**, even after a restart. It claims nothing while the popup shows the *Special Delivery* tab |

It also closes the *Forge Level Up*, *Crafting Info*, *Storage* and *Request* popups. When several tasks are due, the
order is: sell, FEVER, Missions, Requests, upgrades, Challenge.

| Setting | Meaning |
|---|---|
| Check every (seconds) | How often the tool looks at the game (default 5) |
| Stop after (minutes) | Stops after this time and shows a progress bar (blank = no limit) |
| Buttons at the top right | Sound at the end; keep the game on top; show the small bar; light / dark; Arkysuite on GitHub; *Report a problem or send feedback*; *Support Arkysuite* (bank transfer QR or GitHub Sponsors). Help: [SUPPORT.md](../SUPPORT.md) |
| Compact tracker while running | A small bar instead of the window while it runs |
| *Game window* *(Steam / STOVE)* | **Start** resizes the game window by itself when it is not 16:9 or narrower than 960 px (a window that is too small becomes 960 × 540) |
| *Advanced:* ADB address *(Emulator)* | Manual ADB address (for example `127.0.0.1:5555`); blank = auto-detect |
| *Advanced:* Restore game when minimized or covered | Restores a minimized game in the background and brings a covered Steam / STOVE window up without taking focus if its picture freezes. Off by default |
| *Options:* Random tap delay / offset | Waits a little before each click / clicks a random point inside the button. This does **not** protect your account |

## Safety

- It clicks only on screens it recognises. If the game does not answer a press within 2.5 seconds, it presses again only
  while the screen is exactly the same; at most 3 presses per step, then it stops.
- It never clicks **Exchange** (it spends Gold coins), the back arrow, the **?** button, the skill circles, **Strike** /
  **Auto Forging**, the **Retry** on the battle screen or the *Special Delivery* tab. It presses **Retry** on the
  lost-Challenge popup only when every upgrade is bought, and clicks the Mission card and **Request** only to claim
  rewards. Every click is checked against these areas first.
- It closes a popup only by its *Tap to close.* line. It never clicks any other unknown popup, an unknown screen or a
  game warning: it waits up to 60 seconds for the game to come back, then stops and saves the last screenshots to `logs\diag\`.
- When the game loses its connection, it clicks the game's message every 5 seconds for up to 60 seconds and then goes on;
  if the connection does not come back, it stops.
- On Steam / STOVE, it waits while your mouse is over the game (on an emulator it taps over ADB, so the mouse does not matter).

## For developers

`python tests/run_tests.py` checks the recognition on game screenshots (`calib/`, not published; skipped when missing),
the loop on a fake game window and the window itself. `python build_assets.py` cuts the templates in `assets/` from `calib/`.
