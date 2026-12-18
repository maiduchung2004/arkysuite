# Gear Check: is this Epic Seven item worth enhancing?

**English** | [Tiếng Việt](docs/README.vi.md)

Type the stats of an *Epic Seven* item to get the score the game shows for it (*Equipment Score*), the score after reforge and,
below +15, whether it is worth enhancing further. It only works with the numbers you type and does not touch the game.
Part of [Arkysuite](../README.md#install) (introduced in 1.4.0), in English and Vietnamese.

## Use

1. In the **Item** card choose the item's gear level (85, 88 or 90), rarity, enhancement and main stat; the tool shows the main
   stat value. The enhancement list has only +0, +3, +6, +9, +12 and +15, the steps where substats change. Between two steps
   (for example +10) choose the step below (+9): rolls and advice stay the same, but the tool shows the main stat of +9, so the
   Equipment Score can be up to 4 points lower than the game's.
2. Choose each substat and type its value as the game shows it (without %). *Rolls* shows how many times each substat was rolled.
3. The **Score** card updates as you type:
   - **Equipment Score** now (the game's number at these steps), **After reforge** for a level 85 item at +15, and the
     Fribbels gear score (substats only) to compare.
   - Below +15, **If you keep enhancing**: the usual score at +15 (after reforge for level 85), the chance to reach your
     **Target score** (85 by default) and the advice: *Keep enhancing*, *Borderline* or *Stop here*.
   - At +15: *Great*, *Good* or *Weak* against your target.

*Clear* empties the main stat, substats and enhancement, and keeps level and rarity. The tool remembers the last item and your target.

A red border marks wrong input: a repeated stat, more substats than the rarity and enhancement allow, or a value that cannot belong
to that item. The line under the substats says what to check, for example *Speed 40 does not fit a level 85 Epic item at +15;
check it.* Until you fix it, the Score card shows *Check the values first.* instead of the chance, advice and verdict (a value
that does not fit still shows the scores). To fix it:

- Check the enhancement first: *Clear* sets it back to +0.
- When the values fit another enhancement, the red border is on *Enhancement*. When they fit no enhancement at all, the red
  border is on the values.

The bug button in the top right corner, *Report a problem or send feedback*, opens a menu with *Report a problem…* and
*Send feedback…*: they open a small window, and from there your browser on a GitHub form or the report page (to send privately,
without an account). *Report a problem* shows the technical details it adds (version, Windows, target score, the item's
rarity, level and enhancement, the last error) and can make a file to attach with your settings (item stats included) and the
error log. Nothing is posted until you press the send button there; the technical details shown in the window travel in the link your browser opens.
See [Problems and ideas](../SUPPORT.md).

## How the score works

The game does not publish how it works out the *Equipment Score*. This formula gives the game's score for all 208 items in game
screenshots (levels 85, 88 and 90, +0 to +15, every main stat): each stat value times its weight, added up, without the fraction.

| Substat | Weight |
|---|---|
| Attack %, Defense %, Health %, Effectiveness, Effect Resistance | 1 |
| Speed | 2 |
| Critical Hit Chance | 1.6 |
| Critical Hit Damage | 8/7 (about 1.14) |
| Attack (flat) | 0.095 |
| Defense (flat) | 2/15 (about 0.133) |
| Health (flat) | 0.02 |

| Main stat | Weight |
|---|---|
| Attack %, Defense %, Health %, Effectiveness, Effect Resistance | 0.4 |
| Critical Hit Chance | 26/60 (about 0.433) |
| Critical Hit Damage | 26/70 (about 0.371) |
| Defense | 26/310 (about 0.084) |
| Attack | 0.0498 |
| Health | 0.00928 |
| Speed | 0.586 |

The main stat counts with its full value, while the game rounds a % main stat and drops the fraction of Speed and flat main stats
(Attack % 33.6 shows as 34, Speed 17.6 as 17).

The *Fribbels gear score* line is the gear score of the [Fribbels Epic 7 Optimizer](https://github.com/fribbels/Fribbels-Epic-7-Optimizer):
substats only, with the same weights except for flat stats (Attack 3.46/39, Defense 4.99/31, Health 3.09/174).

## The simulation and its limits

An item gets a roll at +3, +6, +9, +12 and +15. Missing substats come at the last rolls: a Heroic item its 4th substat at +12, a
Rare item its 3rd at +9 and its 4th at +12, a Good item its 2nd, 3rd and 4th at +6, +9 and +12, a Normal item one at each of +3,
+6, +9 and +12. A new substat is never the main stat or a substat the item already has; every other roll raises one existing
substat, each with the same chance. The tool simulates the remaining rolls 5,000 times with the roll values and chances of the
item's level and rarity, then adds the reforge bonus for level 85.

- **Keep enhancing**: a chance of 50% or more. **Borderline**: 20 to 49%. **Stop here**: under 20%. The advice follows the whole
  percentage the window shows.
- "Usually" is the middle result; "from … to" holds 8 in 10 results.
- The advice is a probability, not a promise. It does not count the cost of enhancing or know which stats your hero needs.
- Roll values and chances come only from the item simulator of the Fribbels optimizer. It has no values for Good and Normal
  items, so the tool uses the Rare values for them, as Fribbels does. When Good items get their 2nd substat is less certain (one other source says +3).
- The tool does not know the item's slot, so a simulated new substat can be one the slot never gets (for example Attack on armor).
- Substat modification is not modelled: for such an item the rolls, the score after reforge and the red borders can be wrong.
- Level 90 items are reforged items at +15, so they get no simulation.

## For developers

`score.py` holds the formula, roll values, simulation and advice (no window code); `app.py` and `i18n.py` the window and texts;
`tests/fixtures/game_scores.json` the 208 game items the tests check the formula against. Tests:
`.venv\Scripts\python.exe tests\run_tests.py` (a few seconds).
