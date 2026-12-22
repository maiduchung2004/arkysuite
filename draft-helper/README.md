# Draft Helper: Epic Seven RTA draft suggestions

**English** | [Tiếng Việt](docs/README.vi.md)

Follows a World Arena draft in the *Epic Seven* window (pre-bans, picks, final ban) and suggests what to pick and ban.
It only takes pictures of the window: it does not click and does not read the game's memory or network traffic. It is part of
[Arkysuite](../README.md#install) and is available in English and **Vietnamese**.

> Tested on recorded matches and in live World Arena matches. Nobody has confirmed that the publisher allows tools like
> this. See the [disclaimer](../README.md#disclaimer).

## Use

Set the game language to English. Select **Steam** or **Emulator** at the top of Draft Helper.
- **Steam:** Keep the game window at 16:9 or wider and leave it open. Other windows may cover it.
- **Emulator:** Open Epic Seven in BlueStacks and enable Android Debug Bridge (ADB) in BlueStacks settings.
  Use a landscape screen. The first image tests cover 16:9 and 20:9.

**Draft tab**

- **In a match** the board follows the game (a bright frame marks the current turn), and the list on the right suggests pre-bans,
  your pick, the opponent's likely picks or the final ban.
- The suggestions list heroes whose stats are missing. If automatic updates are off and the data is more than
  7 days old, a reminder points you to the **Data** tab.
- **Wrong or missing hero:** click the card and choose the right one; the tool keeps your correction. *Clear* gives the card back.
- **Without a match** fill the board yourself; click a suggestion to put it into the next turn.
- **Two-pick turns** also show three good pairs under the board. If the turn includes the third card (which cannot be banned),
  the hero banned more often goes there.
- **Your rank, Opp. rank and Warfare** (the special rule of some matches of Champion and higher) change only the pick suggestions.
  Leave them on *Not set* / *No rule* when you do not know.
- **Win chance** at the top of the board counts the heroes on the board only, not players' skill, gear or speed.
- **"98% first"** on an opponent card: how often that hero moved first in real matches of the last 30 days (skills and artifacts
  that fill the turn bar at the start included).

| Column | Meaning |
|---|---|
| Picked / Banned | Estimated share of strong players who would pick / ban it here |
| Win | Change in win chance, in percentage points, against an average choice |
| Ban risk | How often it is banned when it is on a card that can be banned |
| Matches | Matches with this hero in the data; fewer matches, less reliable |

**Right-click a hero** for its win rate, usual pick order, gear sets and artifacts (last 30 days), good allies and counters.

**Other tabs**

- **My heroes:** tick the heroes you own; only those are suggested for your turns. The element and class buttons under the search
  box filter the list here and in the window that opens when you click a card.
- **Speed:** type your speed and up to five enemy speeds to see your chance of moving first and the speed that always moves first.
  Each battle adds a random push of up to 5% combat readiness; skills, artifacts and exclusive equipment that add it at the start
  are not counted. On the right, compare which of two heroes starts ahead in real matches of the last 30 days.
- **My record:** enter your player name, account number or official match history address to see your win rate per hero and the
  heroes you struggle against. The tool adds new matches each time you open the tab (the official page keeps only 100).
- **Data:** each release ships with match data. **Update data** collects newer matches (about 40 minutes for 1,000 players; you can
  keep playing, an interrupted update continues later, the number of players is under *Advanced*). Automatic update is on by
  default and runs when the last update is more than 3 days old.

**Bug icon** (top right, hidden while the window shows only the suggestions): **Report a problem…** or **Send feedback…**, see
[SUPPORT.md](../SUPPORT.md). Your account name and number are never added; recorded draft pictures, which show both players'
names, go into the report file only if you tick them (key frames from up to the last 5 matches, resized to fit).

## How good is it?

**Reading the screen:** in 28 matches from seven videos not used to build it (1280×720, 81 different heroes), all 280 heroes and pick
numbers, 112 pre-bans, 56 final bans and 28 first picks matched the official match history.

**Suggestions:** learned from 119,751 matches before 29 Nov 2026, tested on 30,288 later ones:

| | Draft Helper | Simple rule |
|---|---|---|
| The hero a strong player really picked is among the 5 suggestions | 59.9 % | 44.9 % (most popular heroes) |
| Right guess of the card that gets banned (first / second picker) | 59.4 % / 61.4 % | 46.1 % / 56.8 % |
| Right guess of the winner from the 10 heroes | 62.4 % | 57.7 % (each hero on its own) |

Players who picked the first suggestion won 53.9 % of those matches (46.7 % with none of the five), but good players also play
better, so following the suggestions will **not** raise your win rate that much.

Limits: the data comes from the top 100 players of each server except Foundry and their frequent opponents (other ranks and Foundry
may differ); the tool does not know your gear, speed or artifacts, or your opponent's; very large *Win* values are overstated by
about a third.

## For developers

| File | Purpose |
|---|---|
| `gamewin.py`, `vision.py`, `tracker.py` | Capture the window, read one picture, join the readings into one draft |
| `app.py`, `widgets.py`, `i18n.py` | Window, board, lists, data update; interface text in English and Vietnamese |
| `stove.py`, `train.py`, `advisor.py` | Collect matches; learn from them and write `data/model.npz`, `data/gear.json` and `data/speed.json` (`train.py --evaluate` repeats the test above); compute suggestions |
| `speed.py`, `art.py`, `record.py` | Speed tab; names and pictures; your own record |
| `watch.py`, `verify.py` | Run in the console; compare recorded drafts with the official history |

Hero pictures come from [CeciliaBot/E7Assets-Temp](https://github.com/CeciliaBot/E7Assets-Temp), which states no licence, so they
are downloaded on first use and are not in this repository (its element and class icons are in `assets/icons`, see `SOURCE.md`).
Names of other players are not stored.

Tests: `.venv\Scripts\python.exe tests\run_tests.py` (about 100 seconds; needs the downloaded pictures and `data/model.npz`).
