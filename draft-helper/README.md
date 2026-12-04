# Draft Helper: Epic Seven RTA draft suggestions

**English** | [Tiếng Việt](docs/README.vi.md)

Watches a World Arena draft in the *Epic Seven* window (pre-bans, every pick, the card banned at the end) and suggests what to pick and ban.
It only takes pictures of the window: it does not click for you and does not read the game's memory or network traffic.

> It has not been tried in a live World Arena match yet, only on recorded matches.
> Nobody has confirmed that the publisher allows tools like this. See the [disclaimer](../README.md#disclaimer).

It is part of [Arkysuite](../README.md#install).

![Draft tab](docs/screenshot-draft.png)

## Use

The game must be in English, its window 16:9 or wider and not minimized. Other windows may cover it.

**Draft tab**

- **During a match** the board follows the game. The bright frame marks the turn in progress. The list below changes with the situation:
  pre-bans, your pick, what the opponent may pick, the final ban.
- **Wrong or missing hero:** click the card and choose the right one. The tool does not overwrite your correction. *Clear* gives the card back.
- **Without a match** you can fill the board yourself; click a suggestion to put it into the next turn.
- **Turns with two picks** also show three pairs that go well together. If the third card, which cannot be banned, is part of the turn, the hero
  that is banned more often goes there.

| Column | Meaning |
|---|---|
| Picked / Banned | How many strong players would pick / ban this hero in this position (estimate) |
| Win | Change of the chance to win, in percentage points, against an average choice in this position |
| Ban risk | How often this hero is banned when it is on a card that can be banned |
| Matches | Matches with this hero in the data. With few matches, trust the numbers less |

**Right-click any hero** for its win rate, usual pick order, gear sets and artifacts of the last 30 days, good allies and counters.

![Hero details](docs/screenshot-hero.png)

**My heroes tab:** tick the heroes you own, and only those are suggested for your turns.

**My record tab:** enter your player name or account number, or paste the address of your official match history page, to see your win rate per hero and the
heroes you struggle against. The official page keeps only your last 100 matches; the tool adds new ones every time you open the tab.

**Data tab:** each Arkysuite release ships with match data. Press **Update data** to collect newer matches yourself (1,000 players take about
40 minutes; you can keep playing, and an interrupted update continues later). The switch for automatic updates is off by default.

## How good is it?

**Reading the screen.** Tested on seven videos of one player (28 matches, 1280×720) that were not used to build it, compared with the
official match history: 280/280 heroes and pick numbers, 112/112 pre-bans, 56/56 final bans and 28/28 first picks were right. 81 different heroes
appeared in all the videos.

**Suggestions.** Learned from 119,751 matches before 29 Nov 2026, tested on 30,288 later ones:

| | Draft Helper | Simple rule |
|---|---|---|
| The hero a strong player really picked is among the 5 suggestions | 59.9 % | 44.9 % (most popular heroes) |
| Right guess of the card that gets banned (first / second picker) | 59.4 % / 61.4 % | 46.1 % / 56.8 % |
| Right guess of the winner from the 10 heroes | 62.4 % | 57.7 % (each hero on its own) |

Players who picked the first suggestion won 53.9 % of those matches, and 46.7 % when they picked none of the five. That is a correlation: good
players also play better, so following the suggestions will **not** raise your win rate by that much.

Limits:

- The data comes from the top 100 players of each server except Foundry and their frequent opponents. Other ranks and Foundry may differ.
- The tool does not know your gear, speed or artifacts, or your opponent's.
- Very large *Win* values are overstated by about a third.

## For developers

| File | Purpose |
|---|---|
| `gamewin.py`, `vision.py`, `tracker.py` | Capture the window, read one picture, join the readings into one draft |
| `app.py`, `widgets.py` | Window, board, lists, data update |
| `stove.py`, `train.py`, `advisor.py` | Collect matches, learn from them (`train.py --evaluate` repeats the test above), compute suggestions |
| `art.py`, `record.py` | Names and pictures; your own record |
| `watch.py`, `verify.py` | Run in the console; compare recorded drafts with the official history |

The hero pictures come from the community project [CeciliaBot/E7Assets-Temp](https://github.com/CeciliaBot/E7Assets-Temp) because the official page
has no pictures of skins and pick cards. That project states no licence, so the pictures are downloaded on first use and are not part of this
repository. Names of other players are not stored.

Tests: `.venv\Scripts\python.exe tests\run_tests.py` (about 100 seconds; needs the downloaded pictures and `data/model.npz`).
