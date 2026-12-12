# Draft Helper: Epic Seven RTA draft suggestions

**English** | [Tiếng Việt](docs/README.vi.md)

Follows a World Arena draft in the *Epic Seven* window (pre-bans, picks, final ban) and suggests what to pick and ban.
It only takes pictures of the window: it does not click and does not read the game's memory or network traffic.

> Tested only on recorded matches, not yet in a live World Arena match. Nobody has confirmed that the publisher allows tools like
> this. See the [disclaimer](../README.md#disclaimer).

It is part of [Arkysuite](../README.md#install) and is available in English and **Vietnamese**.

![Draft tab](docs/screenshot-draft.png)

## Use

The game must be in English, its window 16:9 or wider and not minimized. Other windows may cover it.

**Draft tab**

- **In a match** the board follows the game; the bright frame marks the current turn. The list on the right shows what fits the moment:
  pre-bans, your pick, the opponent's likely picks, the final ban.
- **Wrong or missing hero:** click the card and choose the right one; the tool keeps your correction. *Clear* gives the card back.
- **Without a match** fill the board yourself; click a suggestion to put it into the next turn.
- **Two-pick turns** also show three good pairs under the board. If the turn includes the third card (which cannot be banned), the hero
  banned more often goes there.
- **Your rank, Opp. rank and Warfare** above the board: players at each rank pick different heroes, and some heroes are picked
  more under a Warfare rule (the special rule of some matches of Champion and higher); the pick suggestions follow what you choose there. They do not
  change the win chance or the last-ban suggestions. Leave them on *Not set* / *No rule* when you do not know.
- **Win chance** at the top of the board: your chance to win with the heroes on the board, updated after each pick. It counts heroes
  only, not players' skill, gear or speed; with all 10 heroes it names the winner right in 62.4 % of matches (see below).
- **"98% first"** on an opponent card: how often that hero started with a full turn bar (moved first) in real matches of the last 30
  days. Skills and artifacts that fill the bar at the start are counted too.

| Column | Meaning |
|---|---|
| Picked / Banned | Estimated share of strong players who would pick / ban this hero here |
| Win | Change in the chance to win, in percentage points, against an average choice here |
| Ban risk | How often this hero is banned when it is on a card that can be banned |
| Matches | Matches with this hero in the data; few matches, less reliable numbers |

**Right-click a hero** for its win rate, usual pick order, gear sets and artifacts (last 30 days), good allies and counters.

![Hero details](docs/screenshot-hero.png)

**My heroes tab:** tick the heroes you own; only those are suggested for your turns. The element and class buttons under the search
box show only heroes of the chosen elements and classes, here and in the window that opens when you click a card.

**Speed tab** (introduced in 1.4.0): type your speed and up to five enemy speeds to see your chance of moving first and the speed
that always moves first (each battle adds a small random push of up to 5% combat readiness, so with close speeds either one may move
first; skills, artifacts or exclusive equipment that add combat readiness at the start are not counted). On the right, choose two
heroes to see how often each one starts ahead of the other in real World Arena matches of the last 30 days, and by how much; these
numbers come with each release and are refreshed by **Update data**.

**My record tab:** enter your player name, account number or the address of your official match history page to see your win rate
per hero and the heroes you struggle against. The official page keeps only 100 matches; the tool adds new ones each time you open the tab.

**Data tab:** each release ships with match data. **Update data** collects newer matches (about 40 minutes for 1,000 players; you can
keep playing, and an interrupted update continues later; the number of players is under *Advanced*). Automatic update is off by
default.

**Report a problem** and **Send feedback** (introduced in 1.4.0): the bug button at the top right opens a menu with **Report a
problem** and **Send feedback**. Each one opens a small window, and from there your browser on a GitHub form or the report page (to
send privately, without an account). The button is hidden while the window shows only the suggestions; see [Problems and ideas](../README.md#problems-and-ideas). Nothing is posted
until you press the send button there; the technical details shown in the window travel in the link your browser opens. Your
account name and number are never added, and recorded draft pictures, which show both players' names, go into the report file
only if you tick them.

## How good is it?

**Reading the screen:** on seven videos not used to build it (28 matches, 1280×720, 81 different heroes), compared with the official
match history, all 280 heroes and pick numbers, 112 pre-bans, 56 final bans and 28 first picks were right.

**Suggestions:** learned from 119,751 matches before 29 Nov 2026, tested on 30,288 later ones:

| | Draft Helper | Simple rule |
|---|---|---|
| The hero a strong player really picked is among the 5 suggestions | 59.9 % | 44.9 % (most popular heroes) |
| Right guess of the card that gets banned (first / second picker) | 59.4 % / 61.4 % | 46.1 % / 56.8 % |
| Right guess of the winner from the 10 heroes | 62.4 % | 57.7 % (each hero on its own) |

Players who picked the first suggestion won 53.9 % of those matches, and 46.7 % when they picked none of the five. That is a
correlation (good players also play better), so following the suggestions will **not** raise your win rate that much.

Limits:

- The data comes from the top 100 players of each server except Foundry and their frequent opponents. Other ranks and Foundry may differ.
- The tool does not know your gear, speed or artifacts, or your opponent's.
- Very large *Win* values are overstated by about a third.

## For developers

| File | Purpose |
|---|---|
| `gamewin.py`, `vision.py`, `tracker.py` | Capture the window, read one picture, join the readings into one draft |
| `app.py`, `widgets.py`, `i18n.py` | Window, board, lists, data update; interface text in English and Vietnamese |
| `stove.py`, `train.py`, `advisor.py` | Collect matches; learn from them and write `data/model.npz`, `data/gear.json` and `data/speed.json` (`train.py --evaluate` repeats the test above); compute suggestions |
| `speed.py` | Speed tab: chance of moving first, and two heroes compared in real matches (`data/speed.json`) |
| `art.py`, `record.py` | Names and pictures; your own record |
| `watch.py`, `verify.py` | Run in the console; compare recorded drafts with the official history |

Hero pictures come from the community project [CeciliaBot/E7Assets-Temp](https://github.com/CeciliaBot/E7Assets-Temp), because the official
page has no pictures of skins and pick cards. That project states no licence, so they are downloaded on first use and are not in this
repository. The element and class icons of the hero search come from the same project and are in `assets/icons` (see `SOURCE.md`
there). Names of other players are not stored.

Tests: `.venv\Scripts\python.exe tests\run_tests.py` (about 100 seconds; needs the downloaded pictures and `data/model.npz`).
