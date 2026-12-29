# Draft Helper: Epic Seven RTA draft suggestions

**English** | [Tiếng Việt](docs/README.vi.md)

Follows a World Arena draft in the *Epic Seven* window (pre-bans, picks, final ban) and suggests what to pick and ban.
It only takes pictures of the window: it does not click and does not read the game's memory or network traffic. It is part of
[Arkysuite](../README.md#install) and is available in English and **Vietnamese**.

> Tested on recorded matches and used in a few live World Arena matches (see [How good is it?](#how-good-is-it)). Nobody has
> confirmed that the publisher allows tools like this. See the [disclaimer](../README.md#disclaimer).

## Use

Set the game language to English. Select **Steam / STOVE** or **Emulator** at the top of Draft Helper.
- **Steam / STOVE:** Keep the game window at 16:9 or wider and leave it open. Other windows may cover it.
- **Emulator:** Open Epic Seven in BlueStacks and enable Android Debug Bridge (ADB) in BlueStacks settings.
  Use a landscape screen. Tested with pictures at 16:9 and with a real draft recorded at 20:9 (2400x1080).
- **Android phone:** Use the [Android app](../README.md#install). It suggests picks and bans on a floating panel; the *Speed* and
  *My record* tabs are only on PC.

**Draft tab**

- **In a match** the board follows the game (a bright frame marks the current turn), and the list on the right changes with each step:
  - **Pre-ban:** the heroes strong players pre-ban most, as soon as the tool sees the VS screen or the *Select Pre-Ban Hero* window.
  - **Your turn:** up to five heroes, the best one in a large block, each with its strongest reason if there is one. Right-click a
    hero to see all reasons.
  - **Opponent's turn:** the heroes strong players would pick in their place and how big a threat each one is, and up to three of your
    heroes to answer with. The answers are an estimate of what strong players pick next, not a promise that you will win more.
  - **Final ban:** your estimated win chance after each ban, with a short reason when there is one.
  - **Before the battle** (after the final ban): the four opponent heroes that stay, whether each one usually moves before or after
    yours, and its usual gear sets and artifacts. It needs both banned heroes: if one was not read, click it in the list.
- **Clock and sounds:** the suggestions show the time left in each turn. It can differ from the game by one second, and it is hidden when
  the tool did not see the turn start, such as for the first pick. A sound plays when your turn or the final ban starts, and one more
  when 10 seconds are left and your picks are not complete (once per turn, and only while the clock shows). The bell button turns these
  sounds off. At your turn and at the final ban the taskbar button also flashes if another window is in front; the bell does not change
  that.
- **After a draft** you can switch between **Last match** and **Next pre-ban**. If you do not choose, the tool changes to
  **Next pre-ban** after 3 minutes. A new draft shows at once.
- The suggestions list heroes whose stats are missing. If automatic updates are off and the data is more than
  7 days old, a reminder points you to the **Data** tab.
- **Wrong or missing hero:** click the card and choose the right one (the closest guesses come first); the tool keeps your correction.
  *Clear* gives the card back, *Not banned* removes a wrong ban mark.
- **Who picks first:** click the button above the board to correct it. *Automatic (read from the game)* gives it back to the tool.
  The tool reads it from the *First Pick* label on the VS screen or in the pre-ban window. If it sees no label, or if the first turns
  show something else, the turns decide.
- **Without a match** fill the board yourself; click a suggestion to put it into the next turn.
- **Two-pick turns** also show three good pairs under the board. If the turn includes the third card (which cannot be banned),
  the hero banned more often goes there. After your first card, the tool shows up to three of your heroes that go best with it.
- **Your rank, Opp. rank and Warfare** (the special rule of some matches of Champion and higher) change only the pick suggestions, not the
  win chance or the final ban. Leave them on *Not set* when you do not know. After each draft the opponent's rank and the rule go back to
  *Not set*; your own rank stays. The tool fills in the opponent's rank only when it is sure. Today it can read only *Silver* (set as
  *Gold or lower*) and *Master*. Choose other ranks and the Warfare rule yourself; your choice always wins.
- **Win chance** at the top of the board counts the heroes on the board only, not players' skill, gear or speed. Once all ten
  heroes are picked, it also counts which heroes are likely to be banned.
- **"98% first"** on an opponent card: how often that hero moved first in real matches of the last 30 days (skills and artifacts
  that fill the turn bar at the start included).
- **Small window:** the *Show only the suggestions* button (top right) leaves the suggestions, the pre-bans, the win chance and the
  cards that were not read; click one to correct it. **Shrink when a draft starts** (off by default) does this for each draft and then
  goes back to the full window. If you change the size during a draft, the tool keeps your size. The **Steam / STOVE** / **Emulator** choice is
  only in the full window. Settings are saved right after each change.
- **Animations** are short and do not play when *Animation effects* is off in the Windows settings.

| Column | Meaning |
|---|---|
| Picked / Banned | Estimated share of strong players who would pick / ban it here |
| Win | On your turn: change in win chance, in percentage points, against an average choice |
| Threat | On the opponent's turn: how much easier the hero makes it for them to win, against their average choice. *High*: 5 percentage points or more, *Medium*: 1 to 5, *Low*: less than 1 |
| Win chance | At the final ban: your estimated chance to win if you ban this hero |
| Ban risk | How often it is banned when it is on a card that can be banned |
| *Few matches* | 30 to 99 matches with this hero in the data: trust its numbers less |
| *Not enough matches* | Fewer than 30 matches: the numbers are hidden |

**Right-click a hero** for its win rate, usual pick order, gear sets and artifacts (last 30 days), good allies and counters.

**Other tabs** (**Ctrl+Tab** and **Ctrl+Shift+Tab** move between tabs)

- **My heroes:** tick the heroes you own; only those are suggested for your turns. The funnel button beside the search box
  filters the list by element, class and grade (base stars), here and in the window that opens when you click a card. While you search or filter, the tick buttons change
  only the heroes shown. After a finished draft the heroes you picked are ticked for you, unless the list is still empty.
- **Speed:** type your speed and up to five enemy speeds to see your chance of moving first and the speed that always moves first.
  Each battle adds a random push of up to 5% combat readiness; skills, artifacts and exclusive equipment that add it at the start
  are not counted. On the right, compare which of two heroes starts ahead in real matches of the last 30 days.
- **My record:** enter your player name, account number or official match history address to see your win rate per hero and the
  heroes you struggle against. The tool adds new matches each time you open the tab (the official page keeps only 100).
  New matches can take a few days to appear there.
  **Tick the heroes you used** adds them to *My heroes*. Once your record is loaded, the suggestions also show your own wins with the
  best hero and mark pre-bans you often lose to.
- **Data:** each release ships with match data. **Update data** collects newer matches (about 40 minutes for 1,000 players; you can
  keep playing, an interrupted update continues later, the number of players is under *Advanced*). Automatic update is on by
  default and runs when the last update is more than 3 days old; it ends without a sound. **Open recorded drafts** opens the pictures of
  your last 30 drafts (up to 300 MB). They are on your PC and show both players' names.

**Bug icon** (top right, hidden while the window shows only the suggestions): **Report a problem…** or **Send feedback…**, see
[SUPPORT.md](../SUPPORT.md). Your account name and number are never added. If you tick *Add recorded draft pictures (both
players' names hidden)*, up to 6 of the newest pictures are added with the names covered. The file for a public GitHub report never has
draft pictures. Every report has the newest run logs: the time, the heroes read in each draft and how sure the tool was, never a
player's name.

**Pictures the tool was unsure about:** during a draft, the tool marks a recorded picture for something it was not sure about, something
you corrected or a Warfare rule you chose (up to 3 pictures per match, kept on your PC). About six minutes after the draft, one line in
the **Draft** tab may ask to send them. It does not show during a draft or in the small window. *Don't ask again*, or the switch
*After a match, ask to send pictures the tool was unsure about* in the **Data** tab, turns this off.

**Before you send pictures:** you see each picture with the names covered and can remove it; nothing is sent until you press **Send**. A
report with pictures is not anonymous: even with the names covered, the match can still be found by its heroes. The copy on the server is
deleted after 90 days; useful pictures may be kept as private samples. Once sent, it cannot be taken back. More:
[SUPPORT.md](../SUPPORT.md#draft-helper-pictures).

## How good is it?

**Reading the screen:** in 28 matches from seven videos not used to build it (1280×720, 81 different heroes), all 280 heroes and pick
numbers, 112 pre-bans, 56 final bans and 28 first picks matched the official match history.
In a few live matches the tool read the picks and final bans correctly, but not every pre-ban and not always who picks first. The causes
found have been fixed. Reading the VS screen, the pre-ban window and the opponent's rank has been tested only on a few saved pictures.
None of them shows the *First Pick* label on the opponent's side.

**Suggestions:** learned from 119,751 matches before 29 Nov 2026, tested on 30,288 later ones:

| | Draft Helper | Simple rule |
|---|---|---|
| The hero a strong player really picked is among the 5 suggestions | 59.9 % | 44.9 % (most popular heroes) |
| Right guess of the card that gets banned (first / second picker) | 59.4 % / 61.4 % | 46.1 % / 56.8 % |
| Right guess of the winner from the 10 heroes | 62.4 % | 57.7 % (each hero on its own) |

Players who picked the first suggestion won 53.9 % of those matches (46.7 % with none of the five), but good players also play
better, so following the suggestions will **not** raise your win rate that much.

Limits: the data comes from the top 100 players of each server except Foundry and their frequent opponents (other ranks and Foundry
may differ); the tool does not know your gear, speed or artifacts, or your opponent's; *Win* values above +10 are
usually one third to one half too high.

## For developers

| File | Purpose |
|---|---|
| `gamewin.py`, `vision.py`, `tracker.py` | Capture the window, read one picture, join the readings into one draft |
| `screens.py`, `mask.py` | Read the VS screen, the pre-ban window and the opponent's rank; hide both players' names before a picture can be sent |
| `doubts.py` | Remember which pictures show an unsure reading |
| `app.py`, `widgets.py`, `i18n.py` | Window, board, lists, data update; interface text in English and Vietnamese |
| `stove.py`, `train.py`, `advisor.py` | Collect matches; learn from them and write `data/model.npz`, `data/gear.json` and `data/speed.json` (`train.py --evaluate` repeats the test above); compute suggestions |
| `speed.py`, `art.py`, `record.py` | Speed tab; names and pictures; your own record |
| `watch.py`, `verify.py` | Run in the console; compare recorded drafts with the official history |
| `phone_export.py` | Write the model, label pictures and test cases as files for the Android app |
| `iphone_check.py` | Read a folder of iPhone pictures and show what the draft reader sees (in development) |

Hero pictures come from [CeciliaBot/E7Assets-Temp](https://github.com/CeciliaBot/E7Assets-Temp), which states no licence, so they
are downloaded on first use and are not in this repository (its element and class icons are in `assets/icons`, see `SOURCE.md`).
Names of other players are not stored in the match data. If you enter a player name in *My record*, the official player list of that
server, with names, is kept on your PC.

Tests: `.venv\Scripts\python.exe tests\run_tests.py` (several minutes; needs the downloaded pictures and `data/model.npz`).
