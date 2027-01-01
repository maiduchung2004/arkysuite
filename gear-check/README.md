# Gear Check: is this Epic Seven item worth enhancing?

**English** | [Tiếng Việt](docs/README.vi.md)

Type the stats of an *Epic Seven* item to get the score the game shows for it (*Equipment Score*), the score after reforge and,
below +15, whether it is worth enhancing further. You can also read items from Steam / STOVE and BlueStacks 5 (Enhance Equipment, Substat Modification, Bulk Enhancement 4×4 and Inventory).
Part of [Arkysuite](../README.md#install) (introduced in 1.4.0), in English and Vietnamese.

## Use

In the English Steam / STOVE or BlueStacks client (switch **Steam / STOVE** ↔ **BlueStacks** at the top right), open **Inventory**, select an item and press **Read from game**.
You can also switch between **Single item** and **Bulk Enhancement** at the top left (the reader switches modes automatically when it detects the other screen).
**Bulk Enhancement (4×4)** lets you filter allowed gear levels (**85**, **88**), see a summary bar and **Best slot** highlight (★ on the top pick, shaded Keep/Great and Speed-chase tiles), inspect each slot's set icon, exact rolls, score, simulation and Speed check, and press **Open in Single** to load the selected eligible slot into **Single item** mode. Both Bulk Enhancement (4×4) and Enhance Equipment readers are active (`bulk.npz`, `enhance.npz`, verified at 1280 × 720 to 2520 × 1080 with 0 wrong fields; rare upscaled cells may be skipped safely). Inventory covers levels 85, 88 and 90; Bulk Enhancement and Enhance Equipment cover levels 85 and 88 (other levels in Bulk are shown as filtered), and all 3 readers match all 24 official set icons.
**Auto-read** (on screen or item change) starts off. Editing the form stops it.
Gear Check compares two pictures about 150 ms apart. It never clicks, resizes the game or saves the pictures.
On Steam / STOVE, use a 16:9 window at least 960 × 540 for Inventory, Enhance Equipment and Substat Modification (1280 × 720 or larger for Bulk Enhancement). On BlueStacks, any landscape resolution from those sizes up works; 1920 × 1080 or 1280 × 720 is still a good choice. On BlueStacks, use Enhance Equipment or Substat Modification: Inventory there cannot read every item. Substat Modification also ticks **Mod** for a substat that was already modified. Recognition covers Rare, Heroic and Epic items, all 24 official set icons, and levels 85, 88 and 90 (85 and 88 for Bulk Enhancement and Enhance Equipment).
If verification fails, the previous values stay on screen. Enter the item manually in that case.
Between roll steps the reader checks the actual enhancement and shows the step below it.

1. In the **Item** card choose the item's gear level (85, 88 or 90), rarity, enhancement, optional slot and set, and main stat;
   the tool shows the main stat value (and fills it automatically for Weapon, Helmet and Armor). The enhancement list has only +0,
   +3, +6, +9, +12 and +15, the steps where substats change. Between two steps (for example +10) choose the step below (+9): rolls
   and advice stay the same, but the tool shows the main stat of +9, so the Equipment Score can be up to 4 points lower than the
   game's.
2. Choose each substat and type its value as the game shows it (without %). *Rolls* shows how many times each substat was rolled.
   Tick *Mod* on a substat replaced with a Modification Gem so the roll check allows its gem range.
3. The right side updates as you type:
   - Three summary tiles: **Equipment Score** (the game's number, plus *Reforged* at level 85 +15), **At +15** / **Final score**
     (with its 80% range), and **Hit {target}** / **Rating** (*Keep enhancing*, *Borderline*, *Stop here*, or *Great* / *Good* / *Weak*).
   - **Quick verdict**: *Last roll* (when enhancing step by step), best-fit role with matching substat count (`X/4`), up to 3 short
     newbie tips, a Speed-chase alert when worth rolling, and a Greater Mod Gem suggestion at +15 (when gain is +4 or more).
   - **Substat rolls**: each substat's roll count (`×n`), visual Min → Max bar, and tier (`Min/Low/Mid/High/Max`).
   - **Details & Mod Gem** (collapsed by default): Fribbels gear score, roll efficiency %, role score, full Speed check,
     simulation summary, and the interactive **Mod Gem preview** (exact Lesser/Greater ranges, new Equipment Score range, and heavy-loss warning).

The **Target** card under **Item** holds **Target score** (85 by default, with presets **Early 78**, **Mid 85**, **Late 92**),
the **Speed chase** switch (on by default, shared with Bulk 4×4) with **Speed** target (17 by default, presets **15 / 17 / 20**),
and the evenly spaced color legend (`≥50% Keep` · `20–49% Borderline` · `<20% Stop`).
The **Slot** and **Set** pickers show icons inside both the picker box and dropdown (the **Set** dropdown uses a 2-column grid matching the game, without checkboxes).
When **Speed chase** is on, Lv85/88 Heroic items with ≥2 Speed recommend rolling to +3 (4/4 hits required; no Speed or any miss recommends Stop),
and Epic items with ≥2 Speed recommend rolling to +6 (≥4/5 hits required; high Equipment Score stays Keep if missed). Low Speed rolls (avg ≤ 2.5/roll) warn in yellow, and items whose max Speed falls below your target stop.

Use the **ⓘ** button next to **Item**, **Target** or **Quick verdict** for a quick summary of the rules and formulas.

The broom icon button at the top right of **Item** clears the slot, set, main stat, substats, mod mark and enhancement, and keeps level, rarity and your targets. The tool
remembers the last item and your targets.

A red border marks wrong input: a repeated stat, more substats than the rarity and enhancement allow, or a value that cannot belong
to that item. The line under the substats says what to check, for example *Speed 40 does not fit a level 85 Epic item at +15;
check it.* Until you fix it, **Quick verdict** shows *Check the values first.* instead of the chance, advice and verdict (a value
that does not fit still shows the scores). To fix it:

- Check the enhancement first: *Clear* sets it back to +0.
- When the values fit another enhancement, the red border is on *Enhancement*. When they fit no enhancement at all, the red
  border is on the values.

The bug button in the top right corner, *Report a problem or send feedback*, opens a menu with *Report a problem…* and
*Send feedback…*: they open a small window where you write and press **Send** (it goes straight to the developer, not public), or
use the link to report publicly on GitHub. *Report a problem* shows the technical details it adds (version, Windows, target score, the item's
rarity, level and enhancement, the last error) and can make a file to attach with your settings (item stats included) and the
error log. Nothing is sent until you press **Send**.
See [Problems and ideas](../SUPPORT.md).

## How the score works

The game does not publish how it works out the *Equipment Score*. This formula gives the game's score for all 208 items in game
screenshots (levels 85, 88 and 90, +0 to +15, every main stat): each stat value times its weight, added up, without the fraction.

| Substat | Weight |
|---|---|
| Attack %, Defense %, Health %, Effectiveness, Effect Resistance | 1 |
| Speed | 2 |
| Critical Hit Chance | 1.6 |
| Critical Hit Damage | 1.1424 |
| Attack (flat) | 2/21 |
| Defense (flat) | 0.134 |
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
- When you pick a slot, the simulation excludes substats that slot cannot roll (Defense / Defense % on Weapon, Attack / Attack % on
  Armor). Without a slot, any substat not matching the main stat can be drawn.
- Ticking *Mod* lets roll checks accept the Lesser–Greater Modification Gem range for that line; modifying a substat at +15 is
  suggested only for 1–2 roll off-stats or flat stats when the archetype gain is at least +4.
- Level 90 items are reforged items at +15, so they get no simulation.

## For developers

`score.py` holds the formula, roll values, simulation and advice (no window code); `app.py` and `i18n.py` the window and texts;
`tests/fixtures/game_scores.json` the 208 game items the tests check the formula against. Tests:
`.venv\Scripts\python.exe tests\run_tests.py` (a few seconds).
