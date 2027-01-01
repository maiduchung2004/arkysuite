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
SUB_WEIGHTS = {'atk_pct': 1, 'def_pct': 1, 'hp_pct': 1, 'eff': 1, 'res': 1, 'spd': 2, 'cc': 1.6, 'cd': 1.1424,
               'atk': 2 / 21, 'def': 0.134, 'hp': 0.02}
MAIN_WEIGHTS = {'atk_pct': 0.4, 'def_pct': 0.4, 'hp_pct': 0.4, 'eff': 0.4, 'res': 0.4, 'cc': 26 / 60, 'cd': 26 / 70,
                'def': 26 / 310, 'atk': 0.0498, 'hp': 0.00928, 'spd': 0.586}
FRIBBELS = {'atk_pct': 1, 'def_pct': 1, 'hp_pct': 1, 'eff': 1, 'res': 1, 'spd': 2, 'cc': 1.6, 'cd': 8 / 7,
            'atk': 3.46 / 39, 'def': 4.99 / 31, 'hp': 3.09 / 174}

RARITIES = ('Epic', 'Heroic', 'Rare', 'Good', 'Normal')
UI_RARITIES = ('Epic', 'Heroic', 'Rare')
START_SUBS = {'Normal': 0, 'Good': 1, 'Rare': 2, 'Heroic': 3, 'Epic': 4}
TABLE_OF = {'Epic': 'Epic', 'Heroic': 'Heroic', 'Rare': 'Rare', 'Good': 'Rare', 'Normal': 'Rare'}
LEVELS = (85, 88, 90)
SIM_LEVELS = (85, 88)
MIN_LEVEL, MAX_LEVEL = 1, 90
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
SPEED_CHECK_AT = 5
SPEED_CHASE_RARITIES = ('Epic', 'Heroic')
SPEED_MIN_START = 2
SPEED_LOW_AVG = 2.5
DEFAULT_SPEED_TARGET = 17
TARGET_PRESETS = (('early', 78), ('mid', 85), ('late', 92))
SPEED_PRESETS = (('casual', 15), ('std', 17), ('high', 20))

SLOTS = ('weapon', 'helmet', 'armor', 'necklace', 'ring', 'boots')
SLOT_NAMES = {'weapon': 'Weapon', 'helmet': 'Helmet', 'armor': 'Armor',
              'necklace': 'Necklace', 'ring': 'Ring', 'boots': 'Boots'}
RIGHT_SLOTS = ('necklace', 'ring', 'boots')
SLOT_MAINS = {
    'weapon': ('atk',),
    'helmet': ('hp',),
    'armor': ('def',),
    'necklace': ('atk_pct', 'def_pct', 'hp_pct', 'cc', 'cd', 'atk', 'def', 'hp'),
    'ring': ('atk_pct', 'def_pct', 'hp_pct', 'eff', 'res', 'atk', 'def', 'hp'),
    'boots': ('atk_pct', 'def_pct', 'hp_pct', 'spd', 'atk', 'def', 'hp'),
}
SLOT_FORBIDDEN_SUBS = {
    'weapon': ('def', 'def_pct'),
    'helmet': (),
    'armor': ('atk', 'atk_pct'),
    'necklace': (),
    'ring': (),
    'boots': (),
}

SETS = ('Speed', 'Destruction', 'Counter', 'Lifesteal', 'Immunity', 'Penetration', 'Torrent', 'Health', 'Defense',
        'Attack', 'Critical', 'Hit', 'Resist', 'Injury', 'Protection', 'Revenge', 'Rage', 'Unity', 'Reversal',
        'Riposte', 'Fervor', 'Weakening', 'Pursuit', 'Warfare')
ARCHETYPES = ('dps', 'bruiser', 'support', 'opener')
ARCHETYPE_STATS = {
    'dps': ('atk_pct', 'cc', 'cd', 'spd'),
    'bruiser': ('hp_pct', 'def_pct', 'cc', 'cd', 'spd'),
    'support': ('hp_pct', 'def_pct', 'res', 'spd'),
    'opener': ('spd', 'eff', 'hp_pct', 'def_pct'),
}
MAIN_COMPAT = {
    'cc': ('dps', 'bruiser'),
    'cd': ('dps', 'bruiser'),
    'eff': ('opener',),
    'res': ('support',),
    'atk_pct': ('dps', 'bruiser', 'opener'),
    'hp_pct': ('bruiser', 'support', 'opener'),
    'def_pct': ('bruiser', 'support', 'opener'),
    'spd': ARCHETYPES,
    'atk': ARCHETYPES,
    'def': ARCHETYPES,
    'hp': ARCHETYPES,
    None: ARCHETYPES,
}
SLOT_MAIN_COMPAT = {
    ('necklace', 'cd'): ('dps', 'bruiser'),
    ('necklace', 'cc'): ('dps', 'bruiser'),
    ('necklace', 'atk_pct'): ('dps', 'opener'),
    ('necklace', 'hp_pct'): ('bruiser', 'support', 'opener'),
    ('necklace', 'def_pct'): ('bruiser', 'support', 'opener'),
    ('ring', 'atk_pct'): ('dps', 'bruiser'),
    ('ring', 'hp_pct'): ('bruiser', 'support', 'opener'),
    ('ring', 'def_pct'): ('bruiser', 'support'),
    ('ring', 'res'): ('support',),
    ('ring', 'eff'): ('opener',),
    ('boots', 'spd'): ARCHETYPES,
    ('boots', 'atk_pct'): ('dps',),
    ('boots', 'hp_pct'): ('bruiser', 'support'),
    ('boots', 'def_pct'): ('bruiser', 'support'),
}
NICHE_SETS = frozenset(('Attack', 'Critical', 'Health', 'Defense', 'Hit', 'Resist', 'Unity', 'Revenge', 'Injury', 'Rage'))
_ALL_ARCH = frozenset(ARCHETYPES)
_OFF_ARCH = frozenset(('dps', 'bruiser'))
_COUNTER_ARCH = frozenset(('bruiser', 'support', 'dps'))
_DEF_ARCH = frozenset(('support', 'bruiser', 'opener'))
_RES_ARCH = frozenset(('support', 'bruiser'))
_HIT_ARCH = frozenset(('opener', 'dps', 'bruiser'))
SET_ARCHETYPES = {
    'Speed': _ALL_ARCH, 'Immunity': _ALL_ARCH, 'Revenge': _ALL_ARCH, 'Unity': _ALL_ARCH, 'Warfare': _ALL_ARCH,
    'Destruction': _OFF_ARCH, 'Critical': _OFF_ARCH, 'Penetration': _OFF_ARCH, 'Torrent': _OFF_ARCH,
    'Attack': _OFF_ARCH, 'Rage': _OFF_ARCH, 'Lifesteal': _OFF_ARCH, 'Injury': _OFF_ARCH, 'Riposte': _OFF_ARCH,
    'Fervor': _OFF_ARCH, 'Pursuit': _OFF_ARCH,
    'Counter': _COUNTER_ARCH,
    'Health': _DEF_ARCH, 'Defense': _DEF_ARCH, 'Protection': _DEF_ARCH, 'Reversal': _DEF_ARCH,
    'Resist': _RES_ARCH,
    'Hit': _HIT_ARCH, 'Weakening': _HIT_ARCH,
}

# Indexed by upgrade count u = rolls - 1 (0..5); exact Fribbels constants.js bounds.
MOD_UNREFORGED = {
    'lesser': {
        'spd': ((2, 3), (2, 4), (3, 5), (4, 6), (5, 7), (6, 8)),
        'hp': ((134, 172), (200, 285), (274, 359), (321, 392), (370, 491), (477, 560)),
        'def': ((24, 30), (27, 52), (43, 65), (51, 68), (62, 82), (80, 94)),
        'atk': ((28, 40), (42, 65), (58, 86), (67, 93), (80, 110), (109, 128)),
        'cc': ((2, 3), (2, 4), (3, 5), (4, 7), (6, 8), (7, 9)),
        'cd': ((3, 4), (4, 6), (6, 9), (9, 12), (11, 13), (12, 14)),
        'pct': ((3, 5), (5, 8), (8, 11), (11, 14), (13, 15), (14, 16)),
    },
    'greater': {
        'spd': ((2, 4), (3, 5), (4, 6), (5, 8), (6, 9), (7, 10)),
        'hp': ((158, 203), (235, 336), (322, 422), (378, 461), (435, 578), (561, 659)),
        'def': ((28, 35), (32, 61), (51, 76), (60, 80), (73, 97), (94, 111)),
        'atk': ((33, 47), (50, 77), (68, 101), (79, 109), (94, 129), (128, 151)),
        'cc': ((2, 4), (3, 6), (5, 8), (7, 10), (9, 11), (10, 12)),
        'cd': ((4, 7), (6, 9), (8, 12), (11, 15), (13, 16), (14, 17)),
        'pct': ((4, 8), (7, 11), (10, 14), (13, 17), (15, 18), (16, 19)),
    },
}
MOD_REFORGED = {
    'lesser': {
        'spd': ((2, 3), (3, 5), (5, 7), (7, 9), (9, 11), (10, 12)),
        'hp': ((190, 228), (312, 397), (442, 527), (545, 616), (650, 771), (813, 896)),
        'def': ((33, 39), (45, 70), (70, 92), (87, 104), (107, 127), (134, 148)),
        'atk': ((39, 51), (64, 87), (91, 119), (111, 137), (135, 165), (175, 194)),
        'cc': ((3, 4), (4, 6), (6, 8), (8, 11), (11, 13), (13, 15)),
        'cd': ((4, 5), (6, 8), (9, 12), (13, 16), (17, 19), (19, 21)),
        'pct': ((4, 6), (8, 11), (12, 15), (16, 19), (20, 22), (22, 24)),
    },
    'greater': {
        'spd': ((2, 4), (4, 6), (6, 8), (8, 11), (10, 13), (11, 14)),
        'hp': ((214, 259), (347, 448), (490, 590), (602, 685), (715, 858), (897, 995)),
        'def': ((37, 44), (50, 79), (78, 103), (96, 116), (118, 142), (148, 165)),
        'atk': ((44, 58), (72, 99), (101, 134), (123, 153), (149, 184), (194, 217)),
        'cc': ((3, 5), (5, 8), (8, 11), (11, 14), (14, 16), (16, 18)),
        'cd': ((5, 8), (8, 11), (11, 15), (15, 19), (19, 22), (21, 24)),
        'pct': ((5, 9), (10, 14), (14, 18), (18, 22), (22, 25), (24, 27)),
    },
}
MOD_MIN_GAIN = 4.0
EARLY_START_SCORE = 26


def slot_main_valid(slot, main):
    return not slot or not main or main in SLOT_MAINS[slot]


def slot_sub_valid(slot, stat):
    return not slot or not stat or stat not in SLOT_FORBIDDEN_SUBS[slot]


def is_flat_right_main(slot, main):
    return slot in RIGHT_SLOTS and main in FLAT


def _mod_range(stat, rolls, level):
    k = kind(stat)
    u = min(max(rolls - 1, 0), 5)
    lo = MOD_UNREFORGED['lesser'][k][u][0]
    if level == REFORGED_LEVEL:
        hi = MOD_REFORGED['greater'][k][u][1]
    elif level == 88:
        hi = math.ceil(MOD_UNREFORGED['greater'][k][u][1] * 1.1)
    else:
        hi = MOD_UNREFORGED['greater'][k][u][1]
    return lo, hi


def mod_gem_ranges(stat, rolls, level):
    """Exact Lesser and Greater Modification Gem bounds for a stat with `rolls` total rolls."""
    k = kind(stat)
    u = min(max(rolls - 1, 0), 5)
    if level == REFORGED_LEVEL:
        return {'lesser': MOD_REFORGED['lesser'][k][u], 'greater': MOD_REFORGED['greater'][k][u]}
    if level == 88:
        return {grade: tuple(int(round(v * 1.1)) for v in MOD_UNREFORGED[grade][k][u])
                for grade in ('lesser', 'greater')}
    return {'lesser': MOD_UNREFORGED['lesser'][k][u], 'greater': MOD_UNREFORGED['greater'][k][u]}


def mod_preview(main, subs, rolls, level, enhance, sub_idx, new_stat):
    """Preview Lesser/Greater Modification Gem output and resulting Equipment Score range."""
    if level not in LEVELS or not (0 <= sub_idx < len(subs)) or new_stat not in STATS:
        return None
    if new_stat == main or any(i != sub_idx and s == new_stat for i, (s, _) in enumerate(subs)):
        return None
    n = rolls[sub_idx]
    ranges = mod_gem_ranges(new_stat, n, level)

    def _scores(lo_hi):
        s_lo = [(new_stat, lo_hi[0]) if i == sub_idx else pair for i, pair in enumerate(subs)]
        s_hi = [(new_stat, lo_hi[1]) if i == sub_idx else pair for i, pair in enumerate(subs)]
        return game_score(main, s_lo, level, enhance), game_score(main, s_hi, level, enhance)

    out = {
        'stat': new_stat,
        'rolls': n,
        'lesser': ranges['lesser'],
        'greater': ranges['greater'],
        'score_lesser': _scores(ranges['lesser']),
        'score_greater': _scores(ranges['greater']),
        'heavy_penalty': n >= 3,
    }
    if level == REFORGE_LEVEL and enhance >= MAX_ENHANCE:
        ref_g = MOD_REFORGED['greater'][kind(new_stat)][min(max(n - 1, 0), 5)]
        out['reforged_greater'] = ref_g
    return out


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


def game_score_from_shown(main, shown, subs):
    """Equipment Score from an observed main-stat value (for levels without a MAIN_AT_15 table)."""
    total = sum(SUB_WEIGHTS[stat] * value for stat, value in subs)
    if main and shown is not None:
        total += MAIN_WEIGHTS[main] * shown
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


def infer_rolls(subs, rarity, enhance, level, mod_index=None):
    """Returns (roll counts, odd); 1 = appeared, never upgraded. Picks the most likely split whose upgrades
    (n - 1) sum to upgrades_done; if none is valid, the least wrong one with odd = True."""
    if not subs:
        return [], False
    total = upgrades_done(rarity, MAX_ENHANCE if level == REFORGED_LEVEL else enhance)
    if mod_index is None and total == 0 and all(
            value_range(s, 1, level, rarity)[0] <= v <= value_range(s, 1, level, rarity)[1] for s, v in subs):
        return [1] * len(subs), False
    options = []
    for i, (stat, value) in enumerate(subs):
        values, probs = roll_table(stat, level, rarity)
        mean = sum(v * p for v, p in zip(values, probs))
        row = []
        is_mod = mod_index is not None and i == mod_index
        for n in range(1, MAX_ROLLS + 1):
            if is_mod:
                lo, hi = _mod_range(stat, n, level)
                ok = lo <= value <= hi
                p = 1.0 / (hi - lo + 1) if ok else 0.0
            else:
                lo, hi = value_range(stat, n, level, rarity)
                ok = lo <= value <= hi
                p = likelihood(stat, value, n, level, rarity)
            row.append((n, ok, max(lo - value, value - hi, 0) / mean, -math.log(p) if p > 0 else 0.0))
        options.append(row)
    best = None
    for combo in itertools.product(*options):
        miss = abs(sum(n - 1 for n, _, _, _ in combo) - total)
        bad = sum(not ok for _, ok, _, _ in combo)
        key = (miss > 0 or bad > 0, miss, bad, sum(c[2] for c in combo), sum(c[3] for c in combo))
        if best is None or key < best[0]:
            best = key, [n for n, _, _, _ in combo]
    return best[1], best[0][0]


def misfits(subs, rarity, enhance, level, mod_index=None):
    """Returns indices in `subs`. Empty while infer_rolls still says odd: each value is possible but the set does
    not fit the enhancement."""
    most = 1 + upgrades_done(rarity, MAX_ENHANCE if level == REFORGED_LEVEL else enhance)
    out = []
    for i, (stat, value) in enumerate(subs):
        rng_fn = _mod_range if (mod_index is not None and i == mod_index) else (
            lambda s, n, lv: value_range(s, n, lv, rarity))
        if not any(lo <= value <= hi for lo, hi in (rng_fn(stat, n, level) for n in range(1, most + 1))):
            out.append(i)
    return out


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


def roll_out(main, subs, rarity, enhance, level, trials=5000, seed=0, rolls=None, slot=None):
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
    forbidden = [STATS.index(s) for s in SLOT_FORBIDDEN_SUBS.get(slot, ())]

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
            for idx in forbidden:
                allowed[:, idx] = False
            if have:
                allowed[every[:, None], stat[:, :have]] = False
            pick = np.argmax(rng.random((trials, len(STATS))) * allowed, axis=1)
            stat[:, have], value[:, have], count[:, have] = pick, draw(pick), 1
            have += 1
        else:
            slot_pick = rng.integers(0, have, trials)
            value[every, slot_pick] += draw(stat[every, slot_pick])
            count[every, slot_pick] += 1
    return stat, value, count


def simulate(main, subs, rarity, enhance, level, trials=5000, seed=0, rolls=None, slot=None):
    """Returns a sorted score array; level 85 items include reforge and the level 90 main stat."""
    if rolls is None:
        rolls, _ = infer_rolls(subs, rarity, enhance, level)
    if level == REFORGED_LEVEL or enhance >= MAX_ENHANCE:
        return np.array([final_score(main, subs, rolls, level, MAX_ENHANCE)], float)
    stat, value, count = roll_out(main, subs, rarity, enhance, level, trials, seed, rolls, slot=slot)
    used = stat >= 0
    safe = np.where(used, stat, 0)
    end = level
    if level == REFORGE_LEVEL:
        value = value + np.where(used, _REFORGE_TABLE[safe, np.clip(count, 0, MAX_ROLLS)], 0)
        end = REFORGED_LEVEL
    base = MAIN_WEIGHTS[main] * main_value(main, end, MAX_ENHANCE) if main in MAIN_WEIGHTS else 0.0
    return np.sort(np.floor(np.round((value * _SUB_WEIGHT_ARR[safe] * used).sum(axis=1) + base, 6)))


def simulate_speed(main, subs, rarity, enhance, level, target_speed=DEFAULT_SPEED_TARGET,
                   trials=5000, seed=0, rolls=None, slot=None):
    """Speed Check for an item with Speed substat below +15. Uses practical max 4/roll for max_speed."""
    spd_idx = next((i for i, (s, _) in enumerate(subs) if s == 'spd'), None)
    if spd_idx is None or level == REFORGED_LEVEL or enhance >= MAX_ENHANCE:
        return None
    if rolls is None:
        rolls, _ = infer_rolls(subs, rarity, enhance, level)
    cur_spd = subs[spd_idx][1]
    cur_rolls = rolls[spd_idx]
    rem_total = rolls_done(MAX_ENHANCE) - rolls_done(enhance)
    new_subs_needed = MAX_SUBS - expected_subs(rarity, enhance)
    rem_upgrades = max(0, rem_total - new_subs_needed)
    max_speed = cur_spd + rem_upgrades * 4
    if level == REFORGE_LEVEL:
        max_speed += reforge_bonus('spd', cur_rolls + rem_upgrades)
    stat, value, count = roll_out(main, subs, rarity, enhance, level, trials, seed, rolls, slot=slot)
    final_spd = value[:, spd_idx].copy()
    if level == REFORGE_LEVEL:
        final_spd += _REFORGE_TABLE[STATS.index('spd'), np.clip(count[:, spd_idx], 0, MAX_ROLLS)]
    return {'chance': float((final_spd >= target_speed).mean()),
            'max_speed': int(max_speed),
            'reforged': level == REFORGE_LEVEL}


def speed_chase_eval(main, subs, rolls, rarity, enhance, level, target_speed=DEFAULT_SPEED_TARGET):
    """Evaluate Speed-gear chasing rules for Lv85/88 Epic and Heroic items below +15.

    Heroic: requires Speed >= 2 and 0 missed upgrades (4/4 hits; +12 adds the 4th sub).
    Epic: requires Speed >= 2 and at most 1 missed upgrade (>= 4/5 hits).
    Returns None when outside scope (non-85/88, +15, Rare/below, main Speed, or Epic without Speed).
    """
    if level not in SIM_LEVELS or enhance >= MAX_ENHANCE or rarity not in SPEED_CHASE_RARITIES or main == 'spd':
        return None
    spd_idx = next((i for i, (s, _) in enumerate(subs) if s == 'spd'), None)
    if spd_idx is None:
        if rarity == 'Heroic':
            return {'status': 'stop', 'reason': 'heroic_no_speed', 'rarity': 'Heroic', 'force_stop': True}
        return None
    cur_spd = subs[spd_idx][1]
    cur_rolls = rolls[spd_idx]
    spd_upgrades = max(0, cur_rolls - 1)
    done_upgrades = upgrades_done(rarity, enhance)
    misses = max(0, done_upgrades - spd_upgrades)
    allowed_misses = 0 if rarity == 'Heroic' else 1
    rem_total = rolls_done(MAX_ENHANCE) - rolls_done(enhance)
    new_subs_needed = MAX_SUBS - expected_subs(rarity, enhance)
    rem_upgrades = max(0, rem_total - new_subs_needed)
    max_speed = cur_spd + rem_upgrades * 4 + (
        reforge_bonus('spd', cur_rolls + rem_upgrades) if level == REFORGE_LEVEL else 0)
    raw_avg = cur_spd / cur_rolls
    avg_roll = round(raw_avg, 1)
    low_roll = (spd_upgrades >= 1) and (raw_avg <= SPEED_LOW_AVG)
    if rarity == 'Heroic':
        next_step = 3 if enhance < 3 else 6 if enhance < 6 else 9 if enhance < 9 else 15
    else:
        next_step = 6 if enhance < 6 else 9 if enhance < 9 else 12 if enhance < 12 else 15
    if cur_rolls == 1 and cur_spd < SPEED_MIN_START:
        status, reason, force_stop = 'stop', 'low_start', (rarity == 'Heroic')
    elif misses > allowed_misses:
        status, reason, force_stop = 'stop', 'missed', (rarity == 'Heroic')
    elif target_speed is not None and max_speed < target_speed:
        status, reason, force_stop = 'stop', 'below_target', (rarity == 'Heroic')
    else:
        status, reason, force_stop = 'chase', ('low_roll' if low_roll else 'ok'), False
    return {
        'status': status,
        'reason': reason,
        'rarity': rarity,
        'force_stop': force_stop,
        'cur_spd': int(cur_spd),
        'cur_rolls': int(cur_rolls),
        'spd_upgrades': int(spd_upgrades),
        'done_upgrades': int(done_upgrades),
        'misses': int(misses),
        'allowed_misses': int(allowed_misses),
        'max_speed': int(max_speed),
        'avg_roll': avg_roll,
        'low_roll': low_roll,
        'next_step': int(next_step),
        'target': target_speed,
        'reforged': level == REFORGE_LEVEL,
    }


def roll_efficiency(subs, rolls, rarity, level, mod_index=None):
    """0..100 efficiency of current rolls against min-max bounds (practical Speed cap 4); skips modified substat."""
    actual = lo_sum = hi_sum = 0.0
    used = 0
    for i, ((stat, value), n) in enumerate(zip(subs, rolls)):
        if mod_index is not None and i == mod_index:
            continue
        lo, hi = value_range(stat, n, level, rarity)
        if stat == 'spd' and TABLE_OF[rarity] == 'Epic':
            hi = n * 4 + (reforge_bonus('spd', n) if level == REFORGED_LEVEL else 0)
        w = FRIBBELS[stat]
        actual += w * value
        lo_sum += w * lo
        hi_sum += w * hi
        used += 1
    if not used or hi_sum <= lo_sum:
        return None
    pct = 100.0 * (actual - lo_sum) / (hi_sum - lo_sum)
    return max(0, min(100, int(round(pct))))


def _roll_tier(value, lo, hi):
    if value <= lo:
        return 'min'
    if value >= hi:
        return 'max'
    pct = (value - lo) / (hi - lo) if hi > lo else 0.5
    return 'low' if pct < 0.35 else 'mid' if pct < 0.65 else 'high'


def roll_quality(stat, value, rolls, level, rarity, mod=False):
    """Bounds and quality tier for a substat's total value across `rolls` rolls."""
    if mod or level not in LEVELS or rolls < 1:
        return None
    lo, hi = value_range(stat, rolls, level, rarity)
    return {'lo': lo, 'hi': hi, 'tier': _roll_tier(value, lo, hi)}


def single_roll_quality(stat, delta, level, rarity):
    """Bounds and quality tier for a single roll delta on levels 85/88."""
    if level not in SIM_LEVELS or delta <= 0:
        return None
    lo, hi = roll_range(stat, level, rarity)
    if not lo <= delta <= hi:
        return None
    return {'stat': stat, 'delta': delta, 'lo': lo, 'hi': hi, 'tier': _roll_tier(delta, lo, hi)}


def detect_last_roll(prev_item, curr_item):
    """Compare two consecutive snapshots of the same item to identify the last roll upgrade."""
    if not prev_item or not curr_item:
        return None
    if (prev_item.get('level') != curr_item.get('level')
            or prev_item.get('rarity') != curr_item.get('rarity')
            or prev_item.get('main') != curr_item.get('main')):
        return None
    if prev_item.get('slot') and curr_item.get('slot') and prev_item['slot'] != curr_item['slot']:
        return None
    if prev_item.get('set') and curr_item.get('set') and prev_item['set'] != curr_item['set']:
        return None
    level, rarity = curr_item['level'], curr_item['rarity']
    if level not in SIM_LEVELS:
        return None
    prev_e = prev_item.get('enhance', 0)
    curr_e = curr_item.get('enhance', 0)
    if curr_e // ROLL_EVERY != prev_e // ROLL_EVERY + 1:
        return None
    prev_subs = {s: v for s, v in prev_item.get('subs', ()) if s and v}
    curr_subs = [(s, v) for s, v in curr_item.get('subs', ()) if s and v]
    diffs = []
    for stat, val in curr_subs:
        if stat not in prev_subs:
            diffs.append((stat, val, True))
        elif val > prev_subs[stat]:
            diffs.append((stat, val - prev_subs[stat], False))
        elif val < prev_subs[stat]:
            return None
    if len(diffs) != 1:
        return None
    stat, delta, added = diffs[0]
    info = single_roll_quality(stat, delta, level, rarity)
    if info is None:
        return None
    info['added'] = added
    return info


def archetype_analysis(main, subs, slot=None, gear_set=None):
    """Scores item across DPS/Bruiser/Support/Opener archetypes (Fribbels weights) and checks synergy."""
    scores = {a: int(round(sum(FRIBBELS[s] * v for s, v in subs if s in ARCHETYPE_STATS[a])))
              for a in ARCHETYPES}
    combat = int(round(sum(FRIBBELS[s] * v for s, v in subs if s not in ('eff', 'res'))))
    compat = SLOT_MAIN_COMPAT.get((slot, main), MAIN_COMPAT.get(main, ARCHETYPES))
    best = max(compat, key=lambda a: (scores[a],
                                      1 if (gear_set and a in SET_ARCHETYPES.get(gear_set, ())) else 0,
                                      -ARCHETYPES.index(a)))
    total_gs = sum(FRIBBELS[s] * v for s, v in subs)
    useful = sum(FRIBBELS[s] * v for s, v in subs if s in ARCHETYPE_STATS[best])
    useful_count = sum(1 for s, _ in subs if s in ARCHETYPE_STATS[best])
    flat_subs = sum(1 for s, _ in subs if s in FLAT)
    ratio = (useful / total_gs) if total_gs > 0 else 0.0
    set_clash = gear_set in SET_ARCHETYPES and best not in SET_ARCHETYPES[gear_set]
    synergy = 'low' if (ratio < 0.65 or set_clash) else 'mid' if ratio < 0.85 else 'high'
    return {
        'best': best,
        'scores': scores,
        'combat': combat,
        'synergy': synergy,
        'ratio': ratio,
        'useful_count': useful_count,
        'total_subs': len(subs),
        'flat_subs': flat_subs,
        'set_clash': set_clash,
        'flat_right': is_flat_right_main(slot, main),
        'non_spd_boots': bool(slot == 'boots' and main and main not in ('spd', None) and main not in FLAT),
        'niche_set': bool(gear_set in NICHE_SETS),
    }


def newbie_notes(item, view, limit=3):
    """Return at most `limit` short ordered (i18n_key, params) warnings/tips for new players."""
    notes = []
    level = item.get('level', 85)
    rarity = item.get('rarity', 'Epic')
    enhance = view.get('enhance', item.get('enhance', 0))
    gear_set = item.get('set')
    arch = view.get('archetype') or {}
    subs = [(r['stat'], r['value']) for r in item.get('subs', ()) if r.get('stat') and r.get('value')]
    spd_val = next((v for s, v in subs if s == 'spd'), 0)

    sc = view.get('speed_chase')
    if arch.get('flat_right'):
        notes.append(('note_flat_right', {}))
    if (sc is None and enhance == 0 and rarity == 'Heroic' and level in SIM_LEVELS
            and not (gear_set == 'Speed' and spd_val >= 4)
            and arch.get('useful_count', 0) < 3):
        notes.append(('note_purple_rule', {}))
    if enhance == 0 and rarity == 'Epic' and level in SIM_LEVELS and view.get('score', 99) < EARLY_START_SCORE and spd_val < 4:
        notes.append(('note_low_start', {'score': view.get('score', 0), 'min_score': EARLY_START_SCORE}))
    if arch.get('non_spd_boots'):
        notes.append(('note_non_spd_boots', {}))
    if arch.get('set_clash') and gear_set:
        notes.append(('note_set_clash', {'arch': arch['best'], 'gear_set': gear_set}))
    if arch and (arch.get('useful_count', 4) < min(3, arch.get('total_subs', 4)) or arch.get('flat_subs', 0) >= 2):
        notes.append(('note_low_synergy', {'useful': arch.get('useful_count', 0), 'total': arch.get('total_subs', 0)}))
    if arch.get('niche_set') and enhance < MAX_ENHANCE and gear_set:
        notes.append(('note_niche_set', {'gear_set': gear_set}))
    advice = view.get('advice')
    verdict = view.get('verdict')
    sp = view.get('speed_check')
    chasing = bool(sc and sc.get('status') == 'chase')
    if not chasing and enhance < 9 and (advice in (KEEP, MAYBE) or (sp and sp.get('worth'))):
        next_step = enhance - enhance % ROLL_EVERY + ROLL_EVERY
        notes.append(('note_check_step', {'step': next_step}))
    if not chasing and (advice == STOP or verdict == 'weak'):
        notes.append(('note_stop_action', {}))
    return notes[:limit]


def suggest_mod(main, subs, rolls, level, slot=None, gear_set=None, mod_index=None):
    """At +15, suggests replacing a 1-2 roll off-stat or flat stat using a Greater Mod Gem."""
    if mod_index is not None or not subs or len(subs) != len(rolls):
        return None
    eval_subs = reforge(subs, rolls) if level == REFORGE_LEVEL else list(subs)
    arch = archetype_analysis(main, eval_subs, slot=slot, gear_set=gear_set)['best']
    wanted = ARCHETYPE_STATS[arch]
    present = {s for s, _ in eval_subs}
    best = None
    for i, ((stat, _), n) in enumerate(zip(eval_subs, rolls)):
        if n > 2:
            continue
        if stat in wanted and stat not in FLAT:
            continue
        for cand in wanted:
            if cand == main or cand in present or not slot_sub_valid(slot, cand):
                continue
            lo, hi = (MOD_REFORGED['greater'][kind(cand)][min(max(n - 1, 0), 5)]
                      if level in (REFORGE_LEVEL, REFORGED_LEVEL)
                      else mod_gem_ranges(cand, n, level)['greater'])
            gain = FRIBBELS[cand] * ((lo + hi) / 2.0)
            if gain >= MOD_MIN_GAIN and (best is None or gain > best['gain_raw']):
                best = {
                    'index': i,
                    'old_stat': stat,
                    'rolls': n,
                    'new_stat': cand,
                    'lo': lo,
                    'hi': hi,
                    'archetype': arch,
                    'gain': int(round(gain)),
                    'gain_raw': gain,
                }
    if best is None:
        return None
    best.pop('gain_raw', None)
    return best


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
