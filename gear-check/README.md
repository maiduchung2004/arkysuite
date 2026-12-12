# Gear Check: is this Epic Seven item worth enhancing?

**English** | [Tiếng Việt](docs/README.vi.md)

Type the stats of an *Epic Seven* item. Gear Check gives the score the game shows for it (*Equipment Score*), the score after
reforge, and, if the item is not at +15 yet, simulates the remaining enhancements many times to tell you whether it is worth
enhancing further.
It does not touch the game: it only works with the numbers you type.

It is part of [Arkysuite](../README.md#install) (introduced in 1.4.0) and is available in English and **Vietnamese**.

## Use

1. In the game, open the item. In the **Item** card choose its gear level (85, 88 or 90), rarity, enhancement and main stat.
   The enhancement list has only +0, +3, +6, +9, +12 and +15: the substats change only at these steps. For an item between two
   steps (for example +10), choose the step below (+9): the rolls and the advice stay the same, but the main stat grows at every
   +1, so the tool shows the main stat of +9 and an Equipment Score up to 4 points lower than the game's. The tool works out the
   main stat value from the level, the main stat and the enhancement, and shows it next to the main stat.
2. Choose each substat and type its value as the game shows it (without the % sign). *Rolls* shows how many times each substat was
   rolled, worked out from its value.
3. The **Score** card updates as you type:
   - **Equipment Score** of the item now, the same number the game shows for an item at one of these steps, and **After
     reforge** for a level 85 item at +15.
     A smaller line gives the Fribbels gear score (substats only) to compare.
   - Below +15, **If you keep enhancing**: the usual score at +15 (after reforge for level 85), the chance to reach your
     **Target score** (85 by default) and the advice: *Keep enhancing*, *Borderline* or *Stop here*.
   - At +15: *Great*, *Good* or *Weak* against your target.

*Clear* empties the main stat, the substats and the enhancement, and keeps the level and rarity. The tool remembers the last item and
your target.

Wrong input gets a red border: a substat that repeats the main stat or another substat, more substats than the rarity and
enhancement allow, or a value that cannot belong to an item of that level, rarity and enhancement. The line under the substats
says what to check, for example *Speed 40 does not fit a level 85 Epic item at +15; check it.* Until you fix it, the Score card
shows *Check the values first.* instead of the chance, advice and verdict. If the problem is a value that does not fit, the card
still shows the scores. Check the enhancement first: it is the value most often left wrong, because *Clear* sets it back to +0.
When the values fit another enhancement, the red border is on *Enhancement*, not on the values. When they fit no enhancement at
all, the red border is on the values.

The bug button in the top right corner, *Report a problem or send feedback*, opens a menu with *Report a problem…* and
*Send feedback…*: they open a small window, and from there your browser on a GitHub form or the report page (to send privately, without an account).
*Report a problem* shows the technical details Arkysuite adds (version, Windows, your target score, the item's rarity, level and
enhancement, and the last error). It can also make a file to attach, with your settings (including the item's stats) and the error
log. Nothing is posted until you press the send button there; the technical details shown in the window travel in
the link your browser opens.

## How the score works

The score is the *Equipment Score* that the game shows for an item. The game does not publish how it is worked out. The
formula below was found from 208 items in screenshots of the game (levels 85, 88 and 90, from +0 to +15, every main stat), and
it gives the game's score for every one of them: each stat value times a weight, added up, without the fraction.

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

The main stat counts with its full value, while the game shows a whole number: it rounds a % main stat and drops the fraction of
Speed and flat main stats (Speed 17.6 shows as 17, Attack % 33.6 as 34).

The *Fribbels gear score* line is the gear score of the [Fribbels Epic 7 Optimizer](https://github.com/fribbels/Fribbels-Epic-7-Optimizer):
substats only, with the same weights except for flat stats (Attack 3.46/39, Defense 4.99/31, Health 3.09/174).

## The simulation and its limits

An item gets a roll at +3, +6, +9, +12 and +15. An item with fewer than 4 substats gets the missing ones at the last rolls: a
Heroic item its 4th substat at +12, a Rare item its 3rd at +9 and its 4th at +12, a Good item its 2nd, 3rd and 4th at +6, +9 and
+12, a Normal item one at each of +3, +6, +9 and +12. A new substat is never the main stat or a substat the item already has.
Every other roll raises one of the substats the item already has, each with the same chance. The tool simulates the remaining
rolls 5,000 times, with the roll values of the item's level and rarity and the chance of each value, then adds the reforge bonus
for level 85 items.

- **Keep enhancing**: the chance to reach your target is 50% or more. **Borderline**: 20 to 49%. **Stop here**: under 20%.
  The advice follows the whole percentage that the window shows.
- "Usually" is the middle result; "from … to" holds 8 in 10 results.
- The advice is a probability, not a promise. It does not count the cost of enhancing, and it does not know which stats your hero
  needs: a lower score can still be the right item.
- The roll values and their chances come from one source only, the item simulator of the Fribbels optimizer. It has no separate
  values for Good and Normal items, so the tool uses the Rare values for them, as Fribbels does. When Good items get their 2nd
  substat is less certain: one other source says +3.
- The tool does not know the item's slot, so a simulated new substat can be one that the slot never gets (for example Attack on
  armor).
- Substats changed by substat modification are not modelled: for such an item the rolls, the score after reforge and the red
  borders can be wrong.
- Level 90 items are reforged items at +15, so they get no simulation.

Reading the item from the game window is planned.

## For developers

| File | Purpose |
|---|---|
| `score.py` | Weights, main stat values, roll values and their chances, rolls per substat, reforge, simulation, advice (no window code) |
| `app.py`, `i18n.py` | Window and texts |
| `tests/fixtures/game_scores.json` | The 208 items from the game with their scores; the tests check the formula against every one |

Tests: `.venv\Scripts\python.exe tests\run_tests.py` (a few seconds).
