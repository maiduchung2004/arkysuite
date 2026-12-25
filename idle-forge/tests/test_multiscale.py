"""1440x810 is not in build_assets.DIGIT_SOURCES, so its storage count is read from an unseen image.
BlueStacks images are checked at 16:9 only; the Android NativeBsFramesTest.kt covers 4:3, 16:10 and wider."""
import os
import sys

import _common as c  # noqa: E402
import build_assets  # noqa: E402
import forge  # noqa: E402

NATIVE_BS = build_assets.NATIVE
WANT = {
    'main': {'screen': 'main', 'storage_count': (1079, 1415), 'challenge_dots': 3, 'upgrade_badge': False},
    'main_upgrade_arrow': {'screen': 'main', 'storage_count': (1306, 1415), 'challenge_dots': 3, 'upgrade_badge': True},
    'level_up': {'screen': 'levelup'},
    'main_challenge_open_mission_done_full': {'screen': 'main', 'storage_full': True, 'challenge_dots': 4,
                                              'mission_claimable': True, 'upgrade_badge': True},
}
TAP_FLAGS = ('fever_ready', 'mission_claimable', 'request_dot', 'storage_full')
LOCKS = {'exchange': (89, 488), 'fever': (773, 482), 'skill 1': (890, 254), 'skill 2': (890, 307)}
LOCK_R = 30


REQUEST_KINDS = {'request_daily_all_complete': True,
                 'request_daily_claimable': False, 'request_daily_claimed': False, 'request_daily_locked': False,
                 'request_daily_scrolled': False}

BS_GROUPS = {
    'challenge_failed': {'screen': 'challenge_failed'},
    'challenge_success': {'screen': 'challenge_success'},
    'challenge_popup_ready': {'screen': 'challenge', 'challenge_button': 'lit'},
    'level_up_new_crafting': {'screen': 'levelup'},
    'challenge_battle': {'screen': 'challenge_run'},
    'challenge_popup': {'screen': 'challenge', 'challenge_button': 'off'},
    'storage': {'screen': 'storage', 'sell_all_ready': True},
    'crafting_info': {'screen': 'crafting'},
    'upgrade_affordable': {'screen': 'upgrade', 'arrows': 5},
    'upgrade_affordable_locked_complete': {'screen': 'upgrade', 'arrows': 2},
    'upgrade_locked_complete': {'screen': 'upgrade', 'arrows': 0},
    'upgrade_all_locked': {'screen': 'upgrade', 'arrows': 0},
    'upgrade_unaffordable': {'screen': 'upgrade', 'arrows': 0},
    'upgrade_unaffordable_locked': {'screen': 'upgrade', 'arrows': 0},
    'request_daily_scrolled': {'screen': 'request', 'request_daily_tab': True, 'request_dots': []},
    'request_special': {'screen': 'request', 'request_daily_tab': False, 'request_dots': [],
                        'request_complete': False},
    'request_daily_claimable': {'screen': 'request', 'request_daily_tab': True,
                                'request_dots': [161, 319, 477, 635, 794]},
    'request_daily_all_complete': {'screen': 'request', 'request_daily_tab': True, 'request_dots': []},
    'main_fever_charging': {'screen': 'main', 'challenge_dots': 1, 'upgrade_badge': False},
    'main_artena_tired': {'screen': 'main', 'fever_ready': True, 'tired': True, 'mission_claimable': True},
    'main_exchange_n_mission_done': {'screen': 'main', 'mission_claimable': True, 'upgrade_badge': False},
    'main_upgrade_arrow_exchange_n_mission_done': {'screen': 'main', 'challenge_dots': 3, 'upgrade_badge': True,
                                                   'mission_claimable': True},
    'main_n_badges_request_dot_fever_ready_mission_done': {'screen': 'main', 'challenge_dots': 3, 'fever_ready': True,
                                                           'mission_claimable': True, 'request_dot': True,
                                                           'upgrade_badge': False},
    'main_upgrade_arrow_exchange_n_storage_full_fever_ready_mission_done': {'screen': 'main', 'storage_full': True,
                                                                            'upgrade_badge': True, 'fever_ready': True,
                                                                            'mission_claimable': True},
    'main_storage_full_toast_no_space': {'screen': 'main', 'storage_full': True, 'upgrade_badge': True,
                                         'mission_claimable': True, 'challenge_dots': 3},
    'main_fever_active': {'screen': 'main', 'fever_active': True, 'mission_claimable': True},
    'main_n_badges_challenge_open_storage_full_many_items_mission_gold': {
        'screen': 'main', 'storage_count': (1970, 1970), 'storage_full': True, 'challenge_dots': 4,
        'mission_claimable': True, 'upgrade_new': True, 'upgrade_badge': False},
    'storage_full_many_items': {'screen': 'storage', 'sell_all_ready': True, 'tap_close': (479, 520)},
}
BS_TIRED = {
    'main_n_badges_request_dot_fever_ready_mission_done': {'960x540': False, '1280x720': False, '1440x810': True,
                                                           '1600x900': False, '1920x1080': False},
    'main_upgrade_arrow_exchange_n_storage_full_fever_ready_mission_done':
        dict.fromkeys(('960x540', '1280x720', '1440x810', '1600x900', '1920x1080'), True),
    'main_fever_charging': {'960x540': False, '1280x720': True, '1440x810': False, '1600x900': False,
                            '1920x1080': False},
}
BS_POPUP_FEVER = ('challenge_popup', 'storage')
BS_TRANSITIONS = ('challenge_countdown', 'challenge_retry_confirm')
UPGRADE_IDLE = ('upgrade_idle_00', 'upgrade_idle_01')
MISSION_GOLD = 'main_mission_done_gold'


def bs_files(kind):
    folder = os.path.join(c.CALIB, NATIVE_BS)
    out = {}
    for f in sorted(os.listdir(folder)):
        size = f[len(kind) + 1:-4]
        if f.startswith(kind + '_') and f.endswith('.png') and size.count('x') == 1 and size.replace('x', '').isdigit():
            w, h = (int(n) for n in size.split('x'))
            if w * 9 == h * 16:
                out[size] = os.path.join(NATIVE_BS, f)
    return out


def pc_frame(rel):
    return build_assets.to_base(forge.imread(os.path.join(c.CALIB, rel)))


def check_bs_groups(v):
    results = []
    for kind, want in BS_GROUPS.items():
        got = {}
        for size, rel in bs_files(kind).items():
            img = pc_frame(rel)
            got[size] = {**decisions(v, img), 'tired': v.artena_tired(img), 'upgrade_new': v.upgrade_new(img)}
        if not got:
            print(f'SKIP calib/{NATIVE_BS}/{kind}_*.png: no 16:9 frame (other sizes: Android test only)')
            continue
        taps = [k for k in TAP_FLAGS if not (k == 'fever_ready' and kind in BS_POPUP_FEVER)]
        ok = all(all(len(d[k]) == n if k == 'arrows' else d[k] == n for k, n in want.items())
                 and all(d[k] == want.get(k, False) for k in taps) for d in got.values())
        tired = {s: (t, got[s]['tired']) for s, t in BS_TIRED.get(kind, {}).items() if s in got}
        if tired:
            ok &= all(t == r for t, r in tired.values())
            want = {**want, 'tired': {s: t for s, (t, _) in tired.items()}}
        results.append((f'BlueStacks {kind}: {len(got)} sizes (16:9) -> {want}', ok,
                        '' if ok else ' | '.join(f'{s}: {d}' for s, d in got.items())))
    pairs = {}
    for size in bs_files(UPGRADE_IDLE[0]):
        a, b = (pc_frame(f'{NATIVE_BS}/{k}_{size}.png') for k in UPGRADE_IDLE)
        pairs[size] = (v.screen(a), v.screen(b),
                       [ax for ax in range(60, forge.BASE_W - 40, 24) if forge.card_changed(a, b, ax)])
    if not pairs:
        print(f'SKIP calib/{NATIVE_BS}/{UPGRADE_IDLE[0]}_*.png not found')
    else:
        results.append((f'BlueStacks still Upgrade panel 1 s apart ({", ".join(pairs)}): no card counts as changed',
                        all(p == ('upgrade', 'upgrade', []) for p in pairs.values()), str(pairs)))
    for kind in BS_TRANSITIONS:
        got = {size: decisions(v, pc_frame(rel)) for size, rel in bs_files(kind).items()}
        if not got:
            print(f'SKIP calib/{NATIVE_BS}/{kind}_*.png: no 16:9 frame (other sizes: Android test only)')
            continue
        ok = all(not any(d[k] for k in TAP_FLAGS) and d['challenge_button'] is None
                 and d['screen'] in (None, 'covered') for d in got.values())
        results.append((f'BlueStacks {kind} (animation / unknown popup): {len(got)} sizes (16:9), no screen, nothing to '
                        'tap', ok, '' if ok else ' | '.join(f'{s}: {d}' for s, d in got.items())))
    return results


def decisions(v, img):
    scr = v.screen(img)
    d = {'screen': scr, 'popup': v.popup(img), 'storage_count': v.storage_count(img),
         'storage_full': v.storage_full(img), 'challenge_dots': v.challenge_dots(img),
         'upgrade_badge': v.upgrade_badge(img), 'fever_ready': v.fever_ready(img), 'fever_active': v.fever_active(img),
         'mission_claimable': v.mission_claimable(img), 'request_dot': v.request_dot(img),
         'sell_all_ready': v.sell_all_ready(img), 'request_daily_tab': v.request_daily_tab(img),
         'request_complete': v.request_leftmost_complete(img),
         'tap_close': v.tap_close_point(img)}
    d['arrows'] = v.price_arrows(img) if scr == 'upgrade' else []
    d['request_dots'] = v.request_claimable_dots(img) if scr == 'request' else []
    d['challenge_button'] = v.challenge_button(img) if scr == 'challenge' else None
    return d


def close(a, b):
    if a is None or b is None:
        return a is b
    if isinstance(a, list):
        return len(a) == len(b) and all(close(x, y) for x, y in zip(a, b))
    if isinstance(a, int):
        return abs(a - b) <= 2
    return all(abs(x - y) <= 2 for x, y in zip(a, b))


def same(ds):
    points = ('tap_close', 'arrows', 'request_dots')
    first = ds[0]
    return all(all(close(d[k], first[k]) if k in points else d[k] == first[k] for k in first) for d in ds[1:])


def corners(point, spread):
    (x, y), (sx, sy) = point, spread
    return [(x + dx, y + dy) for dx in (-sx, 0, sx) for dy in (-sy, 0, sy)]


def main():
    results = []
    native = os.path.join(c.CALIB, build_assets.NATIVE)
    paths = {(s, z): f'{build_assets.NATIVE}/{s}_{z}.png' for s in WANT for z in build_assets.NATIVE_SIZES}
    if os.environ.get('IF_TEST_NO_CALIB') or not all(os.path.isfile(os.path.join(c.CALIB, p)) for p in paths.values()):
        print(f'SKIP calib/{os.path.basename(native)} not found: multi-size checks skipped')
        return True
    v = forge.Vision()
    held_out = [p for p in paths.values() if p in build_assets.DIGIT_SOURCES and '1440x810' in p]
    results.append(('1440x810 frames are not digit samples (read as unseen frames)', not held_out, str(held_out)))
    for screen, want in WANT.items():
        frames = [build_assets.keep_aspect(paths[screen, z]) for z in build_assets.NATIVE_SIZES]
        sizes = all(img.shape[:2] == (forge.BASE_H, forge.BASE_W) for img in frames)
        ds = [decisions(v, img) for img in frames]
        d = ds[0]
        ok = all(len(d[k]) == n if k == 'arrows' else d[k] == n for k, n in want.items())
        ok &= all(d[k] == want.get(k, False) for k in TAP_FLAGS)
        results.append((f'{screen}: {len(frames)} window sizes -> same decisions, right screen', sizes and ok and same(ds),
                        '' if ok and same(ds) else ' | '.join(str(x) for x in ds)))

    early = os.path.join(NATIVE_BS, 'main_exchange_fever_locked_1280x720.png')
    request = os.path.join(NATIVE_BS, 'request_daily_locked_1280x720.png')
    if not all(os.path.isfile(os.path.join(c.CALIB, p)) for p in (early, request)):
        print(f'SKIP calib/{NATIVE_BS} not found: BlueStacks checks skipped')
        return c.report(results)
    img = build_assets.keep_aspect(early)
    d = decisions(v, img)
    results.append(('BlueStacks Lv. 5 main (Exchange / FEVER / skills locked): main screen, nothing to tap',
                    d['screen'] == 'main' and d['storage_count'] in ((2, 4), None) and d['challenge_dots'] == 0
                    and not (d['fever_ready'] or d['mission_claimable'] or d['request_dot'] or d['storage_full']),
                    str(d)))
    taps = {'storage': forge.STORAGE_TAP, 'upgrade_btn': forge.UPGRADE_BTN, 'challenge_label': forge.CHALLENGE_LABEL,
            'fever': forge.FEVER_TAP, 'mission': forge.MISSION_TAP, 'request_btn': forge.REQUEST_TAP}
    hit = [(name, lock) for name, point in taps.items() if name != 'fever'
           for p in corners(point, forge.SPREAD[name]) for lock, (lx, ly) in LOCKS.items()
           if (p[0] - lx) ** 2 + (p[1] - ly) ** 2 <= LOCK_R ** 2]
    zones = {lock: forge.forbidden_zone(p, 'main') for lock, p in LOCKS.items()}
    results.append(('BlueStacks Lv. 5 main: no tap point on a locked button; locked Exchange / skills are no-click areas',
                    not hit and zones['exchange'] == 'exchange' and zones['skill 1'] == zones['skill 2'] == 'skills'
                    and not d['fever_ready'], f'{hit} {zones}'))
    img = build_assets.keep_aspect(request)
    d = decisions(v, img)
    results.append(('BlueStacks Request (locked "Unlocks at Lv." cards, unfinished 0/12): no card to claim',
                    d['screen'] == 'request' and d['request_daily_tab'] and d['request_dots'] == [], str(d)))

    for kind, want in REQUEST_KINDS.items():
        got = {}
        for size, rel in bs_files(kind).items():
            img = pc_frame(rel)
            got[size] = (v.screen(img), v.request_leftmost_complete(img))
        if not got:
            print(f'SKIP calib/{NATIVE_BS}/{kind}_*.png: no 16:9 frame (other sizes: Android test only)')
            continue
        results.append((f'BlueStacks {kind}: {len(got)} sizes (16:9) -> Request popup, leftmost "Complete" = {want}',
                        all(g == ('request', want) for g in got.values()), str(got)))
    results += check_bs_groups(v)

    gold = {z: f'{build_assets.NATIVE}/{MISSION_GOLD}_{z}.png' for z in build_assets.NATIVE_SIZES}
    if all(os.path.isfile(os.path.join(c.CALIB, p)) for p in gold.values()):
        ds = {z: decisions(v, build_assets.keep_aspect(p)) for z, p in gold.items()}
        ok = all(d['screen'] == 'main' and d['mission_claimable'] and d['challenge_dots'] == 4
                 and d['storage_count'] in ((901, 1415), (902, 1415))
                 and not (d['fever_ready'] or d['request_dot'] or d['storage_full']) for d in ds.values())
        results.append((f'{MISSION_GOLD}: {len(ds)} window sizes -> main, Mission claimable, nothing else to tap', ok,
                        '' if ok else ' | '.join(f'{z}: {d}' for z, d in ds.items())))
    else:
        print(f'SKIP calib/{build_assets.NATIVE}/{MISSION_GOLD}_*.png not found')
    return c.report(results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
