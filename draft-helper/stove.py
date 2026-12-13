"""Thu thập trận World Arena từ trang lịch sử đấu chính thức (epic7.onstove.com/gg) vào data/matches.db.

Trang này cho 100 người xếp hạng đầu mỗi server và tối đa 100 trận gần nhất của một người. Bộ thu thập đi từ bảng xếp
hạng, rồi lan sang các đối thủ gặp nhiều nhất. Mỗi lần chỉ một yêu cầu, có nghỉ giữa các lần. Không lưu tên người chơi,
chỉ lưu mã số để tách dữ liệu theo người khi đánh giá.

    python stove.py                  # cập nhật: bảng xếp hạng + đủ 1000 người
    python stove.py --players 300    # ít người hơn
    python stove.py --world world_steam     # chỉ server Foundry

Người đã lấy sau mốc --since (mặc định 20 giờ trước) được tính là xong, nên chạy lại sau khi bị ngắt thì làm tiếp phần còn lại.
"""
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
WORLDS = ('world_steam', 'world_global', 'world_kor', 'world_asia', 'world_jpn', 'world_eu')    # world_steam = Foundry
PAUSE = 0.8               # giây nghỉ giữa hai yêu cầu
REFRESH_HOURS = 20        # người đã lấy trong khoảng này thì coi như xong
MAX_BYTES = 32 << 20      # câu trả lời lớn nhất chấp nhận, cả trước và sau khi giải nén
MAX_FAILS = 5             # số lỗi liên tiếp thì dừng hẳn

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
    from urllib import request   # chỉ nạp khi gọi API (~50 ms lúc mở tool)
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
    """Một trận trong getBattleList -> dòng của bảng matches; None nếu trận không đủ 5-5 và 1 ban mỗi bên."""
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
    """Vài trường của trang chính thức là một đoạn JSON thiếu cặp ngoặc ngoài: '"my_team":[...]'."""
    try:
        return json.loads('{' + (text or '') + '}').get(key) or []
    except (ValueError, AttributeError):
        return []


def parse_builds(b):
    """Đồ của một trận -> (mã trận, pick trước, pick sau). Mỗi bên là 5 mục theo thứ tự pick, cách nhau dấu cách:
    'artifact:set+set:thanh lượt đầu trận (0-100)'; tướng bị ban là '::'. None nếu trận không ghi đồ."""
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
        """Người kế tiếp: trong bảng xếp hạng trước, rồi tới đối thủ xuất hiện nhiều nhất; bỏ người đã lấy sau mốc `since`."""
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


def ranked_players(world, seasons):
    """100 người đầu của mùa gần nhất có bảng xếp hạng ở server này."""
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
    """Mốc --since mặc định."""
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
    a = ap.parse_args()
    collect(a.world or WORLDS, a.players, a.since)
