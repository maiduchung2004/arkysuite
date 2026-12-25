"""No Tk. The game does not publish Equipment Score: SUB_WEIGHTS / MAIN_WEIGHTS were fitted on 208 items
(tests/fixtures/game_scores.json). Other numbers come from Fribbels Epic 7 Optimizer (itemSimulator.js,
reforge.js), unlicensed code: only game data was taken. subs: [('spd', 18), ...], keys from STATS."""
import functools
import itertools
import math

import numpy as np

STATS = ('atk_pct', 'def_pct', 'hp_pct', 'eff', 'res', 'spd', 'cc', 'cd', 'atk', 'def', 'hp')
NAMES = {'atk_pct': 'Attack %', 'def_pct': 'Defense %', 'hp_pct': 'Health %', 'eff': 'Effectiveness',
         'res': 'Effect Resistance', 'spd': 'Speed', 'cc': 'Critical Hit Chance', 'cd': 'Critical Hit Damage',
         'atk': 'Attack', 'def': 'Defense', 'hp': 'Health'}
PERCENT = ('atk_pct', 'def_pct', 'hp_pct', 'eff', 'res', 'cc', 'cd')
FLAT = ('atk', 'def', 'hp')
SUB_WEIGHTS = {'atk_pct': 1, 'def_pct': 1, 'hp_pct': 1, 'eff': 1, 'res': 1, 'spd': 2, 'cc': 1.6, 'cd': 8 / 7,
               'atk': 0.095, 'def': 2 / 15, 'hp': 0.02}
MAIN_WEIGHTS = {'atk_pct': 0.4, 'def_pct': 0.4, 'hp_pct': 0.4, 'eff': 0.4, 'res': 0.4, 'cc': 26 / 60, 'cd': 26 / 70,
                'def': 26 / 310, 'atk': 0.0498, 'hp': 0.00928, 'spd': 0.586}
FRIBBELS = {'atk_pct': 1, 'def_pct': 1, 'hp_pct': 1, 'eff': 1, 'res': 1, 'spd': 2, 'cc': 1.6, 'cd': 8 / 7,
            'atk': 3.46 / 39, 'def': 4.99 / 31, 'hp': 3.09 / 174}

RARITIES = ('Epic', 'Heroic', 'Rare', 'Good', 'Normal')
START_SUBS = {'Normal': 0, 'Good': 1, 'Rare': 2, 'Heroic': 3, 'Epic': 4}
TABLE_OF = {'Epic': 'Epic', 'Heroic': 'Heroic', 'Rare': 'Rare', 'Good': 'Rare', 'Normal': 'Rare'}
LEVELS = (85, 88, 90)
REFORGE_LEVEL, REFORGED_LEVEL = 85, 90
MAX_ENHANCE, ROLL_EVERY = 15, 3
ENHANCE_STEPS = tuple(range(0, MAX_ENHANCE + 1, ROLL_EVERY))
MAX_SUBS, MAX_ROLLS = 4, 6
MAIN_AT_15 = {85: {'pct': 60, 'cc': 55, 'cd': 65, 'spd': 40, 'atk': 500, 'hp': 2700, 'def': 300},
              88: {'pct': 65, 'cc': 60, 'cd': 70, 'spd': 45, 'atk': 515, 'hp': 2765, 'def': 310},
              90: {'pct': 65, 'cc': 60, 'cd': 70, 'spd': 45, 'atk': 525, 'hp': 2835, 'def': 310}}
MAIN_GROWTH = (1, 1.2, 1.4, 1.6, 1.8, 2, 2.2, 2.4, 2.6, 2.8, 3, 3.3, 3.6, 3.9, 4.25, 5)

ROLLS = {
    85: {
        'Epic': {'pct': {4: .2, 5: .2, 6: .2, 7: .2, 8: .2}, 'cc': {3: .33333, 4: .33333, 5: .33333},
                 'cd': {4: .25, 5: .25, 6: .25, 7: .25}, 'spd': {2: .33223, 3: .33223, 4: .33223, 5: .00332},
                 'atk': (33, 46), 'def': (28, 35), 'hp': (157, 202)},
        'Heroic': {'pct': {4: .2, 5: .2, 6: .2, 7: .2, 8: .2}, 'cc': {3: .33333, 4: .33333, 5: .33333},
                   'cd': {4: .25, 5: .25, 6: .25, 7: .25}, 'spd': {1: .03833, 2: .34843, 3: .34843, 4: .26481},
                   'atk': (31, 44), 'def': (26, 33), 'hp': (149, 192)},
        'Rare': {'pct': {4: .2, 5: .4, 6: .2, 7: .2}, 'cc': {3: .33333, 4: .33333, 5: .33333},
                 'cd': {4: .25, 5: .5, 6: .25}, 'spd': {1: .07721, 2: .36765, 3: .36765, 4: .1875},
                 'atk': (29, 42), 'def': (25, 31), 'hp': (141, 182)},
    },
    88: {
        'Epic': {'pct': {5: .2, 6: .2, 7: .2, 8: .2, 9: .2}, 'cc': {3: .25, 4: .25, 5: .25, 6: .25},
                 'cd': {4: .2, 5: .2, 6: .2, 7: .2, 8: .2}, 'spd': {3: .49751, 4: .49751, 5: .00498},
                 'atk': (37, 53), 'def': (32, 40), 'hp': (178, 229)},
        'Heroic': {'pct': {5: .2, 6: .2, 7: .2, 8: .2, 9: .2}, 'cc': {3: .25, 4: .25, 5: .25, 6: .25},
                   'cd': {4: .2, 5: .2, 6: .2, 7: .2, 8: .2}, 'spd': {2: .08333, 3: .52083, 4: .39583},
                   'atk': (36, 50), 'def': (30, 38), 'hp': (169, 218)},
        'Rare': {'pct': {5: .4, 6: .2, 7: .2, 8: .2}, 'cc': {3: .25, 4: .25, 5: .5},
                 'cd': {4: .2, 5: .4, 6: .2, 7: .2}, 'spd': {3: .17033, 4: .54945, 5: .28022},
                 'atk': (34, 48), 'def': (28, 36), 'hp': (160, 206)},
    },
}
REFORGE = {'pct': (1, 3, 4, 5, 7, 8), 'cd': (1, 2, 3, 4, 6, 7), 'cc': (1, 2, 3, 4, 5, 6), 'spd': (0, 1, 2, 3, 4, 4)}
REFORGE_PER_ROLL = {'atk': 11, 'def': 9, 'hp': 56}

KEEP, MAYBE, STOP = 'keep', 'maybe', 'stop'
KEEP_AT, MAYBE_AT = 50, 20


def kind(stat):
    return 'pct' if stat in ('atk_pct', 'def_pct', 'hp_pct', 'eff', 'res') else stat


@functools.lru_cache(maxsize=None)
def roll_table(stat, level, rarity='Epic'):
    """Returns (ascending values, probabilities summing to 1) for ONE roll.
    Level 90 is a reforged 85 item with no extra rolls: it uses the level 85 table."""
    table = ROLLS[REFORGE_LEVEL if level == REFORGED_LEVEL else level][TABLE_OF[rarity]][kind(stat)]
    if isinstance(table, tuple):
        table = dict.fromkeys(range(table[0], table[1] + 1), 1)
    values, total = sorted(table), sum(table.values())
    return tuple(values), tuple(table[v] / total for v in values)


def roll_range(stat, level, rarity='Epic'):
    values, _ = roll_table(stat, level, rarity)
    return values[0], values[-1]


def reforge_bonus(stat, rolls):
    rolls = min(max(rolls, 1), MAX_ROLLS)
    if stat in FLAT:
        return REFORGE_PER_ROLL[stat] * rolls
    return REFORGE[kind(stat)][rolls - 1]


def value_range(stat, rolls, level, rarity='Epic'):
    lo, hi = roll_range(stat, level, rarity)
    add = reforge_bonus(stat, rolls) if level == REFORGED_LEVEL else 0
    return rolls * lo + add, rolls * hi + add


@functools.lru_cache(maxsize=None)
def sum_table(stat, rolls, level, rarity='Epic'):
    """Returns (minimum total, probabilities of each total from there up)."""
    values, probs = roll_table(stat, level, rarity)
    one = np.zeros(values[-1] - values[0] + 1)
    one[np.array(values) - values[0]] = probs
    dist = np.ones(1)
    for _ in range(rolls):
        dist = np.convolve(dist, one)
    return rolls * values[0], tuple(dist)


def likelihood(stat, value, rolls, level, rarity='Epic'):
    """At level 90 `value` already includes the reforge bonus."""
    low, dist = sum_table(stat, rolls, level, rarity)
    i = value - low - (reforge_bonus(stat, rolls) if level == REFORGED_LEVEL else 0)
    return dist[i] if 0 <= i < len(dist) else 0.0


def main_value(main, level, enhance):
    if level == REFORGED_LEVEL:
        return MAIN_AT_15[level][kind(main)]
    return MAIN_AT_15[level][kind(main)] // 5 * MAIN_GROWTH[enhance]


def main_shown(main, level, enhance):
    """As the game shows it: % stats rounded, Speed and flat stats truncated (Speed 8 at +6 = 17.6, shown 17)."""
    value = round(main_value(main, level, enhance), 6)
    return math.floor(value + 0.5) if main in PERCENT else math.floor(value)


def game_score(main, subs, level, enhance):
    """Integer part of substats x SUB_WEIGHTS plus the real (unrounded) main value x MAIN_WEIGHTS.
    main None: substats only."""
    total = sum(SUB_WEIGHTS[stat] * value for stat, value in subs)
    if main:
        total += MAIN_WEIGHTS[main] * main_value(main, level, enhance)
    return math.floor(round(total, 6))


def fribbels_score(subs):
    """Rounded half up; the main stat is not counted."""
    return math.floor(sum(FRIBBELS[stat] * value for stat, value in subs) + 0.5)


def rolls_done(enhance):
    return min(enhance, MAX_ENHANCE) // ROLL_EVERY


def expected_subs(rarity, enhance):
    """Missing substats arrive on the LAST rolls: Heroic gets the 4th at +12; Rare 3rd at +9, 4th at +12; Good at
    +6, +9, +12; Normal at +3, +6, +9, +12 (Fribbels reforge.js, itemSimulator.js)."""
    return max(START_SUBS[rarity], min(MAX_SUBS, rolls_done(enhance)))


def upgrades_done(rarity, enhance):
    return rolls_done(enhance) - (expected_subs(rarity, enhance) - START_SUBS[rarity])


def infer_rolls(subs, rarity, enhance, level):
    """Returns (roll counts, odd); 1 = appeared, never upgraded. Picks the most likely split whose upgrades
    (n - 1) sum to upgrades_done; if none is valid, the least wrong one with odd = True."""
    if not subs:
        return [], False
    total = upgrades_done(rarity, MAX_ENHANCE if level == REFORGED_LEVEL else enhance)
    if total == 0 and all(value_range(s, 1, level, rarity)[0] <= v <= value_range(s, 1, level, rarity)[1] for s, v in subs):
        return [1] * len(subs), False
    options = []
    for stat, value in subs:
        values, probs = roll_table(stat, level, rarity)
        mean = sum(v * p for v, p in zip(values, probs))
        row = []
        for n in range(1, MAX_ROLLS + 1):
            lo, hi = value_range(stat, n, level, rarity)
            p = likelihood(stat, value, n, level, rarity)
            row.append((n, lo <= value <= hi, max(lo - value, value - hi, 0) / mean, -math.log(p) if p > 0 else 0.0))
        options.append(row)
    best = None
    for combo in itertools.product(*options):
        miss = abs(sum(n - 1 for n, _, _, _ in combo) - total)
        bad = sum(not ok for _, ok, _, _ in combo)
        key = (miss > 0 or bad > 0, miss, bad, sum(c[2] for c in combo), sum(c[3] for c in combo))
        if best is None or key < best[0]:
            best = key, [n for n, _, _, _ in combo]
    return best[1], best[0][0]


def misfits(subs, rarity, enhance, level):
    """Returns indices in `subs`. Empty while infer_rolls still says odd: each value is possible but the set does
    not fit the enhancement."""
    most = 1 + upgrades_done(rarity, MAX_ENHANCE if level == REFORGED_LEVEL else enhance)
    return [i for i, (stat, value) in enumerate(subs)
            if not any(lo <= value <= hi for lo, hi in (value_range(stat, n, level, rarity) for n in range(1, most + 1)))]


def reforge(subs, rolls):
    return [(stat, value + reforge_bonus(stat, n)) for (stat, value), n in zip(subs, rolls)]


def final_score(main, subs, rolls, level, enhance):
    if level == REFORGE_LEVEL and enhance >= MAX_ENHANCE:
        return game_score(main, reforge(subs, rolls), REFORGED_LEVEL, MAX_ENHANCE)
    return game_score(main, subs, level, enhance)


_ROLL_ARRAYS = {}
_REFORGE_TABLE = np.array([[reforge_bonus(s, n) for n in range(0, MAX_ROLLS + 1)] for s in STATS])
_SUB_WEIGHT_ARR = np.array([SUB_WEIGHTS[s] for s in STATS])


def _roll_arrays(stat, level, rarity):
    key = (stat, level, rarity)
    cached = _ROLL_ARRAYS.get(key)
    if cached is None:
        vals, probs = roll_table(stat, level, rarity)
        cached = (np.asarray(vals), np.asarray(probs))
        _ROLL_ARRAYS[key] = cached
    return cached


def roll_out(main, subs, rarity, enhance, level, trials=5000, seed=0, rolls=None):
    """No reforge applied. Returns 3 (trials x 4) arrays: stat (index in STATS, -1 = none), value, roll count.
    rolls: from infer_rolls, to avoid recomputing."""
    if rolls is None:
        rolls, _ = infer_rolls(subs, rarity, enhance, level)
    rng = np.random.default_rng(seed)
    every = np.arange(trials)
    stat = np.full((trials, MAX_SUBS), -1)
    value = np.zeros((trials, MAX_SUBS))
    count = np.zeros((trials, MAX_SUBS), int)
    for i, ((s, v), n) in enumerate(zip(subs[:MAX_SUBS], rolls)):
        stat[:, i], value[:, i], count[:, i] = STATS.index(s), v, n
    tables = [_roll_arrays(s, level, rarity) for s in STATS]

    def draw(picked):
        got = np.zeros(trials)
        for k in np.unique(picked):
            where = picked == k
            got[where] = rng.choice(tables[k][0], size=int(where.sum()), p=tables[k][1])
        return got

    have = min(len(subs), MAX_SUBS)
    for r in range(rolls_done(enhance) + 1, rolls_done(MAX_ENHANCE) + 1):
        if have < min(r, MAX_SUBS):
            allowed = np.ones((trials, len(STATS)), bool)
            if main in STATS:
                allowed[:, STATS.index(main)] = False
            if have:
                allowed[every[:, None], stat[:, :have]] = False
            pick = np.argmax(rng.random((trials, len(STATS))) * allowed, axis=1)
            stat[:, have], value[:, have], count[:, have] = pick, draw(pick), 1
            have += 1
        else:
            slot = rng.integers(0, have, trials)
            value[every, slot] += draw(stat[every, slot])
            count[every, slot] += 1
    return stat, value, count


def simulate(main, subs, rarity, enhance, level, trials=5000, seed=0, rolls=None):
    """Returns a sorted score array; level 85 items include reforge and the level 90 main stat."""
    if rolls is None:
        rolls, _ = infer_rolls(subs, rarity, enhance, level)
    if level == REFORGED_LEVEL or enhance >= MAX_ENHANCE:
        return np.array([final_score(main, subs, rolls, level, MAX_ENHANCE)], float)
    stat, value, count = roll_out(main, subs, rarity, enhance, level, trials, seed, rolls)
    used = stat >= 0
    safe = np.where(used, stat, 0)
    end = level
    if level == REFORGE_LEVEL:
        value = value + np.where(used, _REFORGE_TABLE[safe, np.clip(count, 0, MAX_ROLLS)], 0)
        end = REFORGED_LEVEL
    base = MAIN_WEIGHTS[main] * main_value(main, end, MAX_ENHANCE) if main in MAIN_WEIGHTS else 0.0
    return np.sort(np.floor(np.round((value * _SUB_WEIGHT_ARR[safe] * used).sum(axis=1) + base, 6)))


def percentile(scores, q):
    return int(round(float(np.percentile(scores, q))))


def chance(scores, target):
    """Computed as (n - k) / n so exactly 1000 of 5000 is 0.2."""
    n = len(scores)
    return (n - int(np.searchsorted(scores, target, side='left'))) / n


def advise(shown):
    """Uses the integer percent SHOWN on screen (0..100, rounded as numfmt.percent) so advice matches the note:
    '20%' is never STOP, '50%' is KEEP."""
    return KEEP if shown >= KEEP_AT else MAYBE if shown >= MAYBE_AT else STOP
