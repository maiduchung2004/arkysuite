"""One request at a time with pauses; player names are not stored, only account numbers. Players fetched
after --since (default 20 h ago) count as done, so a rerun continues an interrupted run."""
import argparse
import datetime
import gzip
import io
import json
import os
import sqlite3
import sys
import time
import urllib.error
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get('ARKYSUITE_DATA') or HERE
DB = os.path.join(DATA, 'data', 'matches.db')
API = 'https://e7api.onstove.com/gameApi/'
WORLDS = ('world_steam', 'world_global', 'world_kor', 'world_asia', 'world_jpn', 'world_eu')
PAUSE = 0.8
REFRESH_HOURS = 20
MAX_BYTES = 32 << 20
MAX_FAILS = 5

SCHEMA = '''
CREATE TABLE IF NOT EXISTS matches(
  seq INTEGER PRIMARY KEY, day TEXT, season TEXT, rule TEXT,
  fp_no INTEGER, fp_world TEXT, fp_grade TEXT, sp_no INTEGER, sp_world TEXT, sp_grade TEXT,
  fp_win INTEGER, fp_picks TEXT, sp_picks TEXT, fp_prebans TEXT, sp_prebans TEXT, fp_banned TEXT, sp_banned TEXT,
  turns INTEGER, seconds INTEGER);
CREATE TABLE IF NOT EXISTS builds(
  seq INTEGER PRIMARY KEY, fp TEXT, sp TEXT);
CREATE TABLE IF NOT EXISTS players(
  no INTEGER, world TEXT, rank INTEGER, fetched TEXT, PRIMARY KEY(no, world));
CREATE INDEX IF NOT EXISTS matches_day ON matches(day);
'''


class ApiError(Exception):
    pass


def call(method, **query):
    from urllib import request
    req = request.Request(API + method + '?' + urllib.parse.urlencode({'lang': 'en', **query}), method='POST',
                                 data=b'', headers={'Content-Type': 'application/json;charset=UTF-8',
                                                    'Accept-Encoding': 'gzip', 'User-Agent': 'Mozilla/5.0'})
    for attempt in range(3):
        try:
            with request.urlopen(req, timeout=40) as r:
                raw = r.read(MAX_BYTES + 1)
                if r.headers.get('Content-Encoding') == 'gzip':
                    with gzip.GzipFile(fileobj=io.BytesIO(raw)) as z:
                        raw = z.read(MAX_BYTES + 1)
            if len(raw) > MAX_BYTES:
                raise ValueError('answer too large')
            data = json.loads(raw)
            time.sleep(PAUSE)
            return data
        except (urllib.error.URLError, TimeoutError, ConnectionError, ValueError, EOFError) as e:
            error = e
            time.sleep(5 * (attempt + 1))
    raise ApiError(f'{method}: {error}')


def result_body(data):
    return (data.get('value') or {}).get('result_body') or {}


def parse_battle(b):
    decks = {'my': b['my_deck'], 'enemy': b['enemy_deck']}
    side = {}
    for who, deck in decks.items():
        heroes = deck.get('hero_list') or []
        banned = [h['hero_code'] for h in heroes if h['ban']]
        if len(heroes) != 5 or len(banned) != 1:
            return None
        side[who] = {'picks': ' '.join(h['hero_code'] for h in heroes), 'banned': banned[0],
                     'prebans': ' '.join(deck.get('preban_list') or []), 'first': any(h['first_pick'] for h in heroes)}
    if side['my']['first'] == side['enemy']['first'] or b['iswin'] not in (1, 2):
        return None
    side['my'].update(no=b['nicknameno'], world=b['worldCode'], grade=b['grade_code'])
    side['enemy'].update(no=b['matchPlayerNicknameno'], world=b['enemy_world_code'], grade=b['enemy_grade_code'])
    f, s = ('my', 'enemy') if side['my']['first'] else ('enemy', 'my')
    fp, sp = side[f], side[s]
    rule = b.get('opening_rule_desc_tid') or ''
    return (b['battle_seq'], b['battle_day'][:19], b['season_code'], '' if rule == '_' else rule,
            fp['no'], fp['world'], fp['grade'], sp['no'], sp['world'], sp['grade'],
            int((b['iswin'] == 1) == (f == 'my')), fp['picks'], sp['picks'], fp['prebans'], sp['prebans'],
            fp['banned'], sp['banned'], b.get('turn'), b.get('battle_time'))


def _section(text, key):
    """Some fields of the official page are JSON fragments without the outer braces: '"my_team":[...]'."""
    try:
        return json.loads('{' + (text or '') + '}').get(key) or []
    except (ValueError, AttributeError):
        return []


def parse_builds(b):
    """Returns (match id, first pick, second pick). Each side is 5 space-separated items in pick order,
    'artifact:set+set:opening CR (0-100)'; a banned hero is '::'. None if the match has no builds."""
    bar = {(x['team'], x['hero_code']): x['energy'] for x in _section(b.get('energyGauge'), 'energy_gauge')}
    out = {}
    for team, deck, key in (('1', 'my_deck', 'teamBettleInfo'), ('2', 'enemy_deck', 'teamBettleInfoenemy')):
        gear = {h['hero_code']: h for h in _section(b.get(key), 'my_team')}
        heroes = b[deck]['hero_list']
        if not bar or any(h['hero_code'] not in gear for h in heroes):
            return None
        side = 'fp' if any(h['first_pick'] for h in heroes) else 'sp'
        out[side] = ' '.join('::' if h['ban'] else '{}:{}:{}'.format(
            gear[h['hero_code']].get('artifact') or '', '+'.join(sorted(gear[h['hero_code']].get('equip') or [])),
            bar.get((team, h['hero_code']), '')) for h in heroes)
    return (b['battle_seq'], out['fp'], out['sp']) if len(out) == 2 else None


class Store:
    def __init__(self, path=DB):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self.db = sqlite3.connect(path, timeout=30)
        self.db.executescript(SCHEMA)

    def add_matches(self, battles):
        parsed = [(b, row) for b in battles if (row := parse_battle(b))]
        good = [b for b, _ in parsed]
        rows = [row for _, row in parsed]
        before = self.db.total_changes
        self.db.executemany(f'INSERT OR IGNORE INTO matches VALUES({",".join("?" * 19)})', rows)
        new = self.db.total_changes - before
        self.db.executemany('INSERT OR IGNORE INTO builds VALUES(?,?,?)', filter(None, map(parse_builds, good)))
        self.db.commit()
        return len(rows), new

    def add_ranked(self, rows):
        self.db.executemany('INSERT INTO players(no, world, rank) VALUES(?,?,?) '
                            'ON CONFLICT(no, world) DO UPDATE SET rank = excluded.rank', rows)
        self.db.commit()

    def fetched(self, no, world):
        now = datetime.datetime.now().isoformat(timespec='seconds')
        self.db.execute('INSERT INTO players(no, world, fetched) VALUES(?,?,?) '
                        'ON CONFLICT(no, world) DO UPDATE SET fetched = excluded.fetched', (no, world, now))
        self.db.commit()

    def count_fetched(self, worlds, since):
        return self.db.execute(f'SELECT COUNT(*) FROM players WHERE fetched >= ? AND world IN ({",".join("?" * len(worlds))})',
                               (since, *worlds)).fetchone()[0]

    def next_player(self, worlds, since):
        marks = ','.join('?' * len(worlds))
        row = self.db.execute(f'SELECT no, world FROM players WHERE rank IS NOT NULL AND world IN ({marks}) '
                              'AND (fetched IS NULL OR fetched < ?) ORDER BY rank LIMIT 1', (*worlds, since)).fetchone()
        if row:
            return row
        return self.db.execute(
            'SELECT m.no, m.world FROM (SELECT fp_no no, fp_world world FROM matches UNION ALL '
            f'SELECT sp_no, sp_world FROM matches) m LEFT JOIN players p USING(no, world) WHERE m.world IN ({marks}) '
            'AND (p.fetched IS NULL OR p.fetched < ?) GROUP BY m.no, m.world ORDER BY COUNT(*) DESC LIMIT 1',
            (*worlds, since)).fetchone()

    def count(self):
        return self.db.execute('SELECT COUNT(*) FROM matches').fetchone()[0]

    def prune(self, keep_days):
        if keep_days <= 0:
            return 0
        cutoff = self.db.execute('SELECT date(max(day), ?) FROM matches', (f'-{keep_days} days',)).fetchone()[0]
        if not cutoff:
            return 0
        before = self.db.total_changes
        self.db.execute('DELETE FROM matches WHERE day < ?', (cutoff,))
        deleted = self.db.total_changes - before
        if deleted:
            self.db.execute('DELETE FROM builds WHERE seq NOT IN (SELECT seq FROM matches)')
            self.db.commit()
            self.db.execute('VACUUM')
        return deleted


def ranked_players(world, seasons):
    for season in seasons:
        out = []
        for page in range(1, 11):
            body = result_body(call('getWorldUserRankingDetail', season_code=season, world_code=world,
                                    current_page=page))
            if not body:
                break
            out += [(u['nick_no'], u['world_code'], u['season_rank']) for u in body]
        if out:
            return season, out
    return None, []


def recent():
    return (datetime.datetime.now() - datetime.timedelta(hours=REFRESH_HOURS)).isoformat(timespec='seconds')


def collect(worlds, max_players, since, log=print, path=DB):
    store = Store(path)
    seasons = [s['season_code'] for s in result_body(call('getSeasonList'))][:2]
    for world in worlds:
        season, rows = ranked_players(world, seasons)
        store.add_ranked(rows)
        log(f'{world}: {len(rows)} ranked players ({season})')
    fails, start, done = 0, time.time(), store.count_fetched(worlds, since)
    if done:
        log(f'{done} players are already up to date')
    for n in range(done + 1, max_players + 1):
        player = store.next_player(worlds, since)
        if player is None:
            break
        try:
            body = result_body(call('getBattleList', nick_no=player[0], world_code=player[1], season_code=''))
            fails = 0
        except ApiError as e:
            fails += 1
            log(f'failed {fails}/{MAX_FAILS}: {e}')
            if fails >= MAX_FAILS:
                raise
            continue
        store.add_matches(body.get('battle_list') or [])
        store.fetched(*player)
        if n % 50 == 0:
            log(f'{n} players, {store.count()} matches, {(time.time() - start) / 60:.0f} min')
    log(f'done: {store.count()} matches')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8', line_buffering=True)
    ap = argparse.ArgumentParser()
    ap.add_argument('--players', type=int, default=1000)
    ap.add_argument('--since', default=recent(), help='ISO time; players fetched after it count as done')
    ap.add_argument('--world', choices=WORLDS, action='append')
    ap.add_argument('--keep-days', type=int, default=0,
                    help='drop matches older than N days before the newest match (0 = keep all)')
    a = ap.parse_args()
    collect(a.world or WORLDS, a.players, a.since)
    if a.keep_days > 0:
        pruned = Store().prune(a.keep_days)
        if pruned:
            print(f'pruned {pruned} matches older than {a.keep_days} days')
