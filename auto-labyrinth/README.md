# Auto Labyrinth for Epic Seven

**English** | [Tiếng Việt](docs/README.vi.md)

Explores the *Epic Seven* Labyrinth for you on **Steam / STOVE** or an **Android emulator** on PC (over ADB; tested with
BlueStacks 5): it turns Auto on, takes each junction of a fixed route or explores the whole map to 100%, fights the
battles on Auto and leaves through the Clear Portal. It clicks in the background: other windows may cover the game. It is part of
[Arkysuite](../README.md#install) and is available in English and **Vietnamese**. On a phone, use the
[Android app](../README.md#install) or the [iPhone app](../IPHONE.md).

**Work in progress:** this first version only clears **Tirel Castle in Chaos, Area 1 (Hall of Silence)**. Other
Labyrinths and Areas are not supported yet.

> **Use at your own risk.** Automating the game may break its Terms of Service and get your account banned.
> See the [disclaimer](../README.md#disclaimer).

## Use

1. Under **Game**, choose **Steam / STOVE** or **Emulator** (emulator: enable ADB and use any landscape resolution; 1920 × 1080
   or 1280 × 720 is still a good choice; see the [emulator guide](../secret-shop/README.md#emulators)). The game must be in English.
2. In the game, open **Tirel Castle in Chaos**, select **Area 1 (Hall of Silence)** and leave the game on the Area screen
   with the **Select Team** button, or on the team screen with the **Start** button.
3. Under **Exploration**, choose **Fixed route** (clears the Area) or **Explore 100%** (walks every tile of the map).
4. Press **Start**. The tool first reads the Labyrinth name and the Area name; if they are not Tirel Castle in Chaos,
   Area 1, it stops without clicking. Then it presses **Select Team** and **Start**. If the **Auto Assign** popup
   shows, set your team yourself: the tool waits.
5. The tool runs until it has left Area 1 (**Explore 100%**: until the map is explored), or until you press **Stop** or **F10**.

**Pause** stops at the next junction. To continue, bring the game back to a junction in the Labyrinth and press
**Resume**. If the game gets minimized, the tool waits until you open it again, or restores it by itself when
*Restore the game when minimized* is on. The *History* tab lists every run; select a row to see why it stopped or press **Report**. You can remove runs with **Delete** (Delete key or right-click), **Delete all** (asks first) and **Undo** (Ctrl+Z). Deleting is off while the tool runs and keeps logs and screenshots. **Open data folder** opens the tool's folder.

| Step | What the tool does |
|---|---|
| Walking | Turns Auto on and lets the game walk. **Fixed route:** at each junction it takes the next direction of the route. A junction that does not match the route stops the tool |
| Exploring | **Explore 100%:** opens the big map, drags it to see all of it, and walks to the nearest unexplored tiles. It uses a Waypoint (3 Morale) when that is shorter. Done at Explore Rate 100%. It also stops when nothing more can be reached |
| Aither | **Fixed route:** taps the "…" bubble to talk to Aither (at most 3 times, then goes on) |
| Battles | Auto stays on. A battle longer than **Max minutes per battle** stops the tool. Story scenes: **Skip**, then **Confirm**. Tutorial: **Skip Tutorial** |
| Camp | With **Camp once when Morale ≤** on (default −10), camps once when Morale is at this value or lower. Only topics that raise the Morale of all 3 heroes (3 up arrows) are chosen |
| End of the route | Taps the **Clear Portal**, then **Stop Exploring**, **CLEAR** and **Confirm**. Done when the game is back on the Area screen |
| Lost battle | First loss and **Retry** shows **Free**: presses **Retry**, then moves to the starting waypoint and leaves through the **Clear Portal** (Area 1 is not cleared). If **Retry** is not free, or on a second loss, it never presses **Retry**; it presses **Leave**. **Explore 100%** leaves by the Waypoint nearest to what is left, enters again and goes on, with no limit on entries. It stops after 3 entries in a row without a new tile |

| Setting | Meaning |
|---|---|
| Max minutes per battle | A battle longer than this stops the tool (default 10) |
| Camp once when Morale ≤ | Camps once when Morale is at this value or lower (on by default, −10) |
| Compact tracker while running | A small bar instead of the window while it runs |
| *Advanced:* ADB address *(Emulator)* | Manual ADB address (for example `127.0.0.1:5555`); blank = auto-detect |
| *Advanced:* Restore game when minimized or covered | Restores a minimized game in the background and brings a covered Steam / STOVE window up without taking focus if its picture freezes, and writes it in the log. Off by default: the tool waits until you open the game |
| Game window size *(Steam / STOVE)* | No setting: **Start** resizes the game window by itself when it is not 16:9 or too small |
| *Options:* Random tap delay / offset | Waits a little before each click / clicks a random point inside the button. This does **not** protect your account |

## Safety

- It clicks only on screens it recognises, checked on a screenshot taken just before each click. On an unknown popup or
  screen, it clicks nothing and waits up to 60 seconds for it to go away.
  Then it stops and saves the last screenshots to `logs\diag\`.
- If the game misses a click, the tool clicks the same button again after 2.5 seconds, at most 3 clicks in all, and only
  while that button is still on the screen.
- It checks the Labyrinth and Area names before the first click. It presses **Start** again only when
  the game missed the click: same names, same team, and the screen has not gone dim.
- It presses **Retry** only when it shows **Free**, and uses the free Retry at most once per entry. It never pays for a **Retry**.
- If the game loses its connection, it taps the message to reconnect, and stops if the game does not reconnect.
- It waits while your mouse moves over the game or emulator window, and stops if the mouse keeps moving, to avoid a
  wrong click.

## For developers

`python tests/run_tests.py` checks the recognition on game screenshots (not published; skipped when missing), the route
and the window. `python build_assets.py` cuts the templates in `assets/` from those screenshots.
`python laby.py --record` saves screenshots while you play (capture only, no clicks).
