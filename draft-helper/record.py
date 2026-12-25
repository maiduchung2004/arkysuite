"""The official page keeps only the last 100 matches, so each load adds to data/my_matches.db (separate from
training data). Names are looked up in the downloaded list; only the account number is sent."""
import json
import os
import re
import time
import urllib.error
from collections import defaultdict

import art
import stove
from i18n import t

DB = os.path.join(stove.DATA, 'data', 'my_matches.db')
LIST_CACHE = os.path.join(stove.DATA, 'data', 'user_lists')
LIST_MAX_BYTES = 128 << 20
LIST_TTL = 24 * 3600
SERVERS = {'Foundry': 'world_steam', 'Global': 'world_global', 'Asia': 'world_asia', 'Europe': 'world_eu', 'Korea': 'world_kor',
           'Japan': 'world_jpn'}
LIST_URL = art.OFFICIAL + 'gameRecord/epic7/epic7_user_{}.json'
MIN_MET = 5


class AccountError(Exception):
    """Errors whose message can be shown to the user."""


def parse_account(text):
    """Returns (number or name, server or None). Also accepts the match history page URL."""
    text = text.strip()
    m = re.search(r'battlerecord/(world_[a-z]+)/(\d+)', text)
    if m:
        return int(m.group(2)), m.group(1)
    return (int(text), None) if text.isdigit() else (text, None)


def _load_users(world, server, fresh=False):
    """Prefers a fresh cached copy. Returns (users, from_cache)."""
    path = os.path.join(LIST_CACHE, f'{world}.json')
    if not fresh and os.path.exists(path):
        try:
            if time.time() - os.path.getmtime(path) < LIST_TTL:
                with open(path, encoding='utf-8') as f:
                    return json.load(f)['users'], True
        except (OSError, ValueError, KeyError, TypeError):
            pass
    try:
        raw = art.fetch(LIST_URL.format(world), 60, LIST_MAX_BYTES)
    except urllib.error.HTTPError:
        raise AccountError(t('err_no_list', server=server))
    except ValueError as e:
        key = 'err_list_too_large' if 'too large' in str(e) else 'err_list_failed'
        raise AccountError(t(key, server=server))
    except (urllib.error.URLError, OSError):
        raise AccountError(t('err_list_failed', server=server))
    data = raw.encode('utf-8') if isinstance(raw, str) else raw
    try:
        users = json.loads(data)['users']
    except (ValueError, KeyError, TypeError):
        raise AccountError(t('err_list_failed', server=server))
    try:
        os.makedirs(LIST_CACHE, exist_ok=True)
        with open(path + '.part', 'wb') as f:
            f.write(data)
        os.replace(path + '.part', path)
    except OSError:
        pass
    return users, False


def find_player(name, world):
    server = next(k for k, v in SERVERS.items() if v == world)
    users, cached = _load_users(world, server, fresh=False)
    found = [u for u in users if u['nick_nm'].lower() == name.lower()]
    if not found and cached:
        users, _ = _load_users(world, server, fresh=True)
        found = [u for u in users if u['nick_nm'].lower() == name.lower()]
    if not found:
        raise AccountError(t('err_no_player', name=name, server=server))
    return int(max(found, key=lambda u: u['nick_nm'] == name)['nick_no'])


def load(account, world, path=DB):
    """account: number or name. Returns {no, world, name, season}."""
    no = account if isinstance(account, int) else find_player(account, world)
    user = stove.result_body(stove.call('getUserInfo', nick_no=no, world_code=world))
    if not user:
        raise AccountError(t('err_unknown_account'))
    battles = stove.result_body(stove.call('getBattleList', nick_no=no, world_code=world, season_code='')).get('battle_list') or []
    store = stove.Store(path)
    store.add_matches(battles)
    store.db.close()
    season = None
    if user.get('season_code'):
        total = stove.result_body(stove.call('getUserInfoSeason', nick_no=no, world_code=world,
                                             season_code=user['season_code'])).get('battle_info')
        if total:
            season = {'name': user.get('season_name') or t('this_season'), 'won': total['win_score'], 'lost': total['lose_score']}
    return {'no': no, 'world': world, 'name': user.get('nickname') or str(no), 'season': season}


def verdict(won, n, average):
    """1 / -1: win rate above / below average by more than usual luck (1.5 standard errors); 0: can't tell yet."""
    gap = won / n - average
    return 0 if abs(gap) < 1.5 * (average * (1 - average) / n) ** 0.5 + 1e-9 else 1 if gap > 0 else -1


def summary(no, world, path=DB):
    """None if there are no matches. A hero's win rate counts only matches it fought (not banned after the draft),
    on both sides."""
    if not os.path.exists(path):
        return None
    store = stove.Store(path)
    rows = store.db.execute(
        'SELECT day, fp_no = ?1 AND fp_world = ?2, fp_win, fp_picks, sp_picks, fp_banned, sp_banned FROM matches '
        'WHERE (fp_no = ?1 AND fp_world = ?2) OR (sp_no = ?1 AND sp_world = ?2)', (no, world)).fetchall()
    store.db.close()
    if not rows:
        return None
    turn = {True: [0, 0], False: [0, 0]}
    mine, theirs = (defaultdict(lambda: {'picked': 0, 'fought': 0, 'won': 0}) for _ in range(2))
    for _, first, fp_win, *cards in rows:
        picks, banned, won = cards[:2], cards[2:], int(fp_win == first)
        turn[bool(first)][0] += 1
        turn[bool(first)][1] += won
        for table, side in ((mine, 1 - first), (theirs, first)):
            for hero in picks[side].split():
                h = table[hero]
                h['picked'] += 1
                if hero != banned[side]:
                    h['fought'] += 1
                    h['won'] += won
    games, won = (turn[True][i] + turn[False][i] for i in (0, 1))
    hard = lambda h: (h['won'] + MIN_MET * won / games) / (h['fought'] + MIN_MET)
    return {'games': games, 'won': won, 'first': turn[True], 'second': turn[False],
            'days': [min(r[0] for r in rows)[:10], max(r[0] for r in rows)[:10]],
            'heroes': [{'hero': c, **h} for c, h in sorted(mine.items(), key=lambda x: (-x[1]['picked'], -x[1]['won']))],
            'opponents': [{'hero': c, **h} for c, h in sorted(theirs.items(), key=lambda x: hard(x[1])) if h['fought'] >= MIN_MET]}
