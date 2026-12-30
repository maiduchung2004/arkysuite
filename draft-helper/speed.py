"""Opening CR pair stats built by train.py (pair_stats) and shipped in data/speed.json for Before the battle order."""
import datetime
import json
import os
import sqlite3
from array import array

import numpy as np

import stove

MIN_PAIR = 30
SPEED_DAYS = 30
SPEED = os.path.join(stove.DATA, 'data', 'speed.json')


def pair_stats(db_path, min_n=MIN_PAIR, days=SPEED_DAYS):
    """Counts back `days` from the newest match (like gear.json). Returns {'matches': n, 'days': [first, last] or [],
    'heroes': [code], 'pairs': [[i, j, n, i higher, j higher, median CR j / CR i (3 decimals) or None]]},
    i < j index heroes; only pairs with at least min_n matches."""
    db = sqlite3.connect(f'file:{db_path}?mode=ro', uri=True, timeout=30)
    try:
        rows = db.execute('SELECT m.day, m.fp_picks, m.sp_picks, b.fp, b.sp FROM matches m JOIN builds b USING(seq) '
                          'WHERE m.day >= (SELECT date(max(day), ?) FROM matches)', (f'-{days} days',)).fetchall()
    finally:
        db.close()
    ids, keys = {}, []
    pid, order, ratio = array('i'), array('b'), array('f')
    for _, fp, sp, fp_gear, sp_gear in rows:
        bars = {}
        for picks, gear in ((fp, fp_gear), (sp, sp_gear)):
            for hero, item in zip(picks.split(), gear.split()):
                bar = item.rsplit(':', 1)[-1]
                if item != '::' and bar.isdigit():
                    bars[hero] = int(bar)
        fought = sorted(bars.items())
        for k, (a, x) in enumerate(fought):
            for b, y in fought[k + 1:]:
                key = ids.get((a, b))
                if key is None:
                    key = ids[(a, b)] = len(keys)
                    keys.append((a, b))
                pid.append(key)
                order.append(1 if x > y else 2 if y > x else 0)
                ratio.append(y / x if x else np.nan)
    pid, order, ratio = np.frombuffer(pid, np.int32), np.frombuffer(order, np.int8), np.frombuffer(ratio, np.float32)
    n = np.bincount(pid, minlength=len(keys))
    ahead = [np.bincount(pid[order == side], minlength=len(keys)) for side in (1, 2)]
    sort = np.lexsort((ratio, pid))
    start = np.concatenate([[0], np.cumsum(n)[:-1]])
    valid = np.bincount(pid[~np.isnan(ratio)], minlength=len(keys))
    heroes = sorted({h for pair in keys for h in pair})
    index = {h: i for i, h in enumerate(heroes)}
    pairs = []
    for key, (a, b) in enumerate(keys):
        if n[key] < min_n:
            continue
        c, first = valid[key], start[key]
        median = None if not c else round(float(ratio[sort[first + (c - 1) // 2]] + ratio[sort[first + c // 2]]) / 2, 3)
        pairs.append([index[a], index[b], int(n[key]), int(ahead[0][key]), int(ahead[1][key]), median])
    return {'matches': len(rows), 'days': [min(r[0] for r in rows)[:10], max(r[0] for r in rows)[:10]] if rows else [],
            'heroes': heroes, 'pairs': sorted(pairs)}


def save_table(db_path, path=SPEED, min_n=MIN_PAIR):
    table = pair_stats(db_path, min_n)
    with open(path + '.part', 'w', encoding='utf-8') as f:
        json.dump(table, f, separators=(',', ':'))
    os.replace(path + '.part', path)
    return len(table['pairs'])


def load_table(path=SPEED):
    """Returns {'matches': n, 'days': [first, last] 'YYYY-MM-DD' ([] in old speed.json), 'pairs':
    {(a, b): (n, a higher, b higher, CR b / CR a)}} with a < b. A bad date raises ValueError like a bad file."""
    with open(path, encoding='utf-8') as f:
        got = json.load(f)
    heroes = got['heroes']
    days = [datetime.date.fromisoformat(day).isoformat() for day in got.get('days') or []]
    return {'matches': got['matches'], 'days': days,
            'pairs': {(heroes[i], heroes[j]): (n, x, y, r) for i, j, n, x, y, r in got['pairs']}}


def head_to_head(table, a, b):
    """Returns {'n', 'a_ahead', 'b_ahead', 'ties', 'ratio': median CR b / CR a (speed of b vs a) or None}.
    Pairs with fewer than MIN_PAIR matches are not in the table: n = 0."""
    got = table['pairs'].get((a, b))
    if got:
        n, x, y, r = got
    elif (b, a) in table['pairs']:
        n, y, x, r = table['pairs'][(b, a)]
        r = 1 / r if r else None
    else:
        return {'n': 0, 'a_ahead': 0, 'b_ahead': 0, 'ties': 0, 'ratio': None}
    return {'n': n, 'a_ahead': x, 'b_ahead': y, 'ties': n - x - y, 'ratio': r}
