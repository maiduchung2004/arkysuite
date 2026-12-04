"""Đối chiếu các trận đã ghi (logs/drafts/) với lịch sử đấu chính thức của một người chơi.

    python verify.py --no 123456789 --world world_steam

--no là mã số tài khoản: mở trang lịch sử đấu của mình trên epic7.onstove.com/gg, mã nằm trong địa chỉ trang.
Trang chính thức chỉ giữ 100 trận gần nhất. Kết quả chính thức được ghi thêm vào từng trận thành official.json.
"""
import argparse
import json
import os
import sys

import stove
from watch import OUT


def official(battle):
    """Trận chính thức theo cùng cách viết với draft.json (me = người chơi được tra)."""
    out = {'first_pick': None, 'picks': {}, 'prebans': {}, 'banned': {}, 'win': battle['iswin'] == 1,
           'seq': battle['battle_seq'], 'day': battle['battle_day'][:19]}
    for side, key in (('me', 'my_deck'), ('opp', 'enemy_deck')):
        heroes = battle[key]['hero_list']
        out['picks'][side] = [h['hero_code'] for h in heroes]
        out['prebans'][side] = battle[key].get('preban_list') or []
        out['banned'][side] = next((h['hero_code'] for h in heroes if h['ban']), None)
        if any(h['first_pick'] for h in heroes):
            out['first_pick'] = side
    return out


def overlap(a, b):
    return sum(h in b['picks'][s] for s in ('me', 'opp') for h in a['picks'][s] if h)


def compare(got, want):
    """Danh sách chỗ khác nhau, và số mục đã so (10 pick, 4 pre-ban, 2 ban, 1 bên pick trước)."""
    diff = []
    for s in ('me', 'opp'):
        diff += [f'{s} card {i + 1}: {g} != {w}' for i, (g, w) in enumerate(zip(got['picks'][s], want['picks'][s])) if g != w]
        diff += [f'{s} pre-ban missing: {w}' for w in want['prebans'][s] if w not in got['prebans'][s]]
        if got['banned'][s] != want['banned'][s]:
            diff.append(f"{s} banned: {got['banned'][s]} != {want['banned'][s]}")
    if got['first_pick'] != want['first_pick']:
        diff.append(f"first pick: {got['first_pick']} != {want['first_pick']}")
    return diff, 17


def main(folder, battles, log=print):
    truth = [official(b) for b in battles if len(b['my_deck']['hero_list']) == len(b['enemy_deck']['hero_list']) == 5]
    right = total = found = 0
    for name in sorted(os.listdir(folder) if os.path.isdir(folder) else []):
        path = os.path.join(folder, name, 'draft.json')
        if not os.path.exists(path):
            continue
        with open(path, encoding='utf-8') as f:
            got = json.load(f)
        picks = sum(h is not None for s in ('me', 'opp') for h in got['picks'][s])
        best = max(truth, key=lambda w: overlap(got, w), default=None)
        if picks < 6 or best is None or overlap(got, best) < 0.7 * picks:
            log(f'{name}: no official match ({picks} picks read)')
            continue
        diff, n = compare(got, best)
        found, right, total = found + 1, right + n - len(diff), total + n
        with open(os.path.join(folder, name, 'official.json'), 'w', encoding='utf-8') as f:
            json.dump(best, f, ensure_ascii=False, indent=1)
        log(f"{name}: {best['day']} {'WIN ' if best['win'] else 'LOSS'} {'all correct' if not diff else diff}"
            + (f" ({len(got['corrected'])} corrected by hand)" if got.get('corrected') else ''))
    log(f'{found} drafts checked, {right}/{total} items correct')
    return right, total


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    ap = argparse.ArgumentParser()
    ap.add_argument('--no', type=int, required=True)
    ap.add_argument('--world', choices=stove.WORLDS, default='world_steam')
    ap.add_argument('--folder', default=OUT)
    a = ap.parse_args()
    body = stove.result_body(stove.call('getBattleList', nick_no=a.no, world_code=a.world, season_code=''))
    main(a.folder, body.get('battle_list') or [])
