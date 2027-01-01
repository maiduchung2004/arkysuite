"""1440x810 is not in build_assets.DIGIT_SOURCES, so its storage count is read from an unseen image.
BlueStacks images are checked at every calib size, 4:3 to 21:9, prepared like BaseEmuWindow does."""
import os
import sys

import _common as c  # noqa: E402
import build_assets  # noqa: E402
import cv2  # noqa: E402
import forge  # noqa: E402
import numpy as np  # noqa: E402
from base_layout import BaseEmuWindow, to_base  # noqa: E402

NATIVE_BS = build_assets.NATIVE
WANT = {
    'main': {'screen': 'main', 'storage_count': (1079, 1415), 'challenge_dots': 3, 'upgrade_badge': False},
    'main_upgrade_arrow': {'screen': 'main', 'storage_count': (1306, 1415), 'challenge_dots': 3, 'upgrade_badge': True},
    'level_up': {'screen': 'levelup'},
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
    'upgrade_affordable': {'screen': 'upgrade', 'arrows': 5, 'left': True},
    'upgrade_mixed': {'screen': 'upgrade', 'arrows': 2, 'left': True},
    'upgrade_locked_complete': {'screen': 'upgrade', 'arrows': 0, 'left': False},
    'upgrade_all_locked': {'screen': 'upgrade', 'arrows': 0, 'left': False},
    'upgrade_unaffordable': {'screen': 'upgrade', 'arrows': 0, 'left': True},
    'request_daily_scrolled': {'screen': 'request', 'request_daily_tab': True, 'request_dots': []},
    'request_special': {'screen': 'request', 'request_daily_tab': False, 'request_dots': [],
                        'request_complete': False},
    'request_daily_claimable': {'screen': 'request', 'request_daily_tab': True,
                                'request_dots': [161, 319, 477, 635, 794]},
    'request_daily_all_complete': {'screen': 'request', 'request_daily_tab': True, 'request_dots': []},
    'main_fever_charging': {'screen': 'main', 'challenge_dots': 1, 'upgrade_badge': False},
    'main_artena_tired': {'screen': 'main', 'fever_ready': True, 'tired': True, 'mission_claimable': True},
    'main_mission_sell': {'screen': 'main', 'mission_claimable': True, 'upgrade_badge': False},
    'main_arrow_mission': {'screen': 'main', 'challenge_dots': 3, 'upgrade_badge': True,
                                                   'mission_claimable': True},
    'main_request_fever': {'screen': 'main', 'challenge_dots': 3, 'fever_ready': True,
                                                           'mission_claimable': True, 'request_dot': True,
                                                           'upgrade_badge': False},
    'main_full_fever_arrow': {'screen': 'main', 'storage_full': True,
                                                                            'upgrade_badge': True, 'fever_ready': True,
                                                                            'mission_claimable': True},
    'main_full_toast': {'screen': 'main', 'storage_full': True, 'upgrade_badge': True,
                                         'mission_claimable': True, 'challenge_dots': 3},
    'main_fever_active': {'screen': 'main', 'fever_active': True, 'mission_claimable': True},
    'main_challenge_full': {
        'screen': 'main', 'storage_count': (1970, 1970), 'storage_full': True, 'challenge_dots': 4,
        'mission_claimable': True, 'upgrade_new': True, 'upgrade_badge': False},
    'storage_full_many_items': {'screen': 'storage', 'sell_all_ready': True, 'tap_close': (479, 520)},
}
BS_TIRED = {
    'main_request_fever': {'960x540': False, '1280x720': False, '1440x810': True,
                                                           '1600x900': False, '1920x1080': False},
    'main_full_fever_arrow':
        dict.fromkeys(('960x540', '1280x720', '1440x810', '1600x900', '1920x1080'), True),
    'main_fever_charging': {'960x540': False, '1280x720': True, '1440x810': False, '1600x900': False,
                            '1920x1080': False},
}
# Pictures that differ from the other sizes of their kind: a card more on the wide panel, a pulse of the Mission border
# just under MISSION_GLOW, a toast over Crafting Info, and FEVER at 100% only there.
BS_ONLY = {
    ('upgrade_affordable', '2160x1080'): {'arrows': 6}, ('upgrade_affordable', '2340x1080'): {'arrows': 6},
    ('upgrade_affordable', '2400x1080'): {'arrows': 6}, ('upgrade_affordable', '2520x1080'): {'arrows': 6},
    ('upgrade_mixed', '2340x1080'): {'arrows': 3}, ('upgrade_mixed', '2400x1080'): {'arrows': 3},
    ('upgrade_mixed', '2520x1080'): {'arrows': 3},
    ('main_request_fever', '2160x1080'): {'mission_claimable': False},
    ('main_mission_sell', '2520x1080'): {'mission_claimable': False},
    ('main_fever_active', '2340x1080'): {'mission_claimable': False},
    ('main_fever_active', '2400x1080'): {'mission_claimable': False},
    ('main_challenge_full', '2400x1080'): {'mission_claimable': False},
    ('main_full_toast', '1620x1080'): {'screen': None},
    ('main_full_toast', '2520x1080'): {'fever_ready': True},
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
            out[size] = os.path.join(NATIVE_BS, f)
    return out


def pc_frame(rel):
    return to_base(forge.imread(os.path.join(c.CALIB, rel)))


def on_pc(d, img):
    """Decisions with the points of the middle group as a 16:9 picture shows them."""
    mid = c.WIDE_SHIFTS.get(img.shape[1], (0, 0, 0))[1]
    return {**d, 'tap_close': d['tap_close'] and (d['tap_close'][0] - mid, d['tap_close'][1]),
            'request_dots': [x - mid for x in d['request_dots']]}


def fits(d, k, want):
    return len(d[k]) == want if k == 'arrows' else close(d[k], want) if k in POINTS else d[k] == want


def count_sizes(got):
    return f'{len(got)} sizes ({", ".join(got)})'


def check_bs_groups(v):
    results = []
    for kind, want in BS_GROUPS.items():
        got = {}
        for size, rel in bs_files(kind).items():
            img = pc_frame(rel)
            got[size] = {**on_pc(decisions(v, img), img), 'tired': v.artena_tired(img), 'upgrade_new': v.upgrade_new(img)}
        if not got:
            print(f'SKIP calib/{NATIVE_BS}/{kind}_*.png: not found')
            continue
        taps = [k for k in TAP_FLAGS if not (k == 'fever_ready' and kind in BS_POPUP_FEVER)]
        ok = all(all(fits(d, k, n) for k, n in {**dict.fromkeys(taps, False), **want, **BS_ONLY.get((kind, s), {})}.items())
                 for s, d in got.items())
        tired = {s: (t, got[s]['tired']) for s, t in BS_TIRED.get(kind, {}).items() if s in got}
        if tired:
            ok &= all(t == r for t, r in tired.values())
            want = {**want, 'tired': {s: t for s, (t, _) in tired.items()}}
        results.append((f'BlueStacks {kind}: {count_sizes(got)} -> {want}', ok,
                        '' if ok else ' | '.join(f'{s}: {d}' for s, d in got.items())))
    pairs = {}
    for size in bs_files(UPGRADE_IDLE[0]):
        a, b = (pc_frame(f'{NATIVE_BS}/{k}_{size}.png') for k in UPGRADE_IDLE)
        pairs[size] = (v.screen(a), v.screen(b),
                       [ax for ax in range(60, a.shape[1] - 40, 24) if forge.card_changed(a, b, ax)])
    if not pairs:
        print(f'SKIP calib/{NATIVE_BS}/{UPGRADE_IDLE[0]}_*.png not found')
    else:
        results.append((f'BlueStacks still Upgrade panel 1 s apart ({", ".join(pairs)}): no card counts as changed',
                        all(p == ('upgrade', 'upgrade', []) for p in pairs.values()), str(pairs)))
    for kind in BS_TRANSITIONS:
        got = {size: decisions(v, pc_frame(rel)) for size, rel in bs_files(kind).items()}
        if not got:
            print(f'SKIP calib/{NATIVE_BS}/{kind}_*.png: not found')
            continue
        ok = all(not any(d[k] for k in TAP_FLAGS) and d['challenge_button'] is None
                 and d['screen'] in (None, 'covered') for d in got.values())
        results.append((f'BlueStacks {kind} (animation / unknown popup): {count_sizes(got)}, no screen, nothing to '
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
    d['left'] = v.upgrades_left(img) if scr == 'upgrade' else None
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


POINTS = ('tap_close', 'arrows', 'request_dots')


def same(ds):
    first = ds[0]
    return all(all(close(d[k], first[k]) if k in POINTS else d[k] == first[k] for k in first) for d in ds[1:])


def corners(point, spread):
    (x, y), (sx, sy) = point, spread
    return [(x + dx, y + dy) for dx in (-sx, 0, sx) for dy in (-sy, 0, sy)]


class Screen(BaseEmuWindow):
    def __init__(self, size):
        self.size = size


# Taps whose place is read from the picture.
FOUND = {
    'price': lambda v, img: (v.price_arrows(img)[0][0] + forge.PRICE_TAP_DX, forge.PRICE_TAP_Y),
    'request card': lambda v, img: forge.request_card_tap(img, v.request_claimable_dots(img)[0]),
    'tap close': lambda v, img: v.tap_close_point(img),
}
# Picture, button on its 1920x1080 copy (base pixels), the tap point, found tap or no-tap zone of that button.
BUTTONS = (
    ('main_mission_sell', (18, 340, 80, 380), 'UPGRADE_BTN'), ('main_mission_sell', (20, 395, 88, 455), 'REQUEST_TAP'),
    ('main_mission_sell', (605, 460, 632, 484), 'STORAGE_TAP'), ('main_mission_sell', (420, 84, 540, 110), 'CHALLENGE_LABEL'),
    ('main_mission_sell', (791, 57, 827, 71), 'MISSION_TAP'), ('main_request_fever', (743, 487, 807, 507), 'FEVER_TAP'),
    ('storage', (376, 444, 584, 489), 'SELL_ALL'), ('challenge_popup_ready', (398, 450, 562, 497), 'CHALLENGE_BTN'),
    ('challenge_failed', (393, 370, 482, 410), 'BACK_BTN'), ('challenge_failed', (497, 370, 561, 410), 'RETRY_BTN'),
    ('challenge_success', (422, 370, 538, 406), 'CONFIRM_BTN'),
    ('challenge_retry_confirm', (500, 325, 620, 365), 'RETRY_CONFIRM_BTN'),
    ('upgrade_affordable', (437, 204, 517, 229), 'UPGRADE_CLOSE'),
    ('upgrade_affordable', (40, 300, 175, 490), 'price'), ('request_daily_claimable', (111, 179, 255, 298), 'request card'),
    ('storage', (434, 510, 524, 530), 'tap close'), ('level_up_new_crafting', (434, 510, 524, 530), 'tap close'),
    ('main_mission_sell', (8, 8, 42, 42), 'back'), ('main_mission_sell', (218, 8, 250, 40), 'help'),
    ('main_mission_sell', (791, 57, 827, 71), 'mission'), ('main_mission_sell', (60, 460, 118, 520), 'exchange'),
    ('main_mission_sell', (20, 395, 88, 455), 'request'), ('main_mission_sell', (868, 232, 912, 276), 'skills'),
    ('main_mission_sell', (850, 420, 930, 500), 'strike'), ('challenge_popup', (95, 250, 140, 305), 'popup_prev'),
    ('challenge_popup', (820, 250, 865, 305), 'popup_next'), ('challenge_failed', (497, 370, 561, 410), 'retry_popup'),
)
LANDS = 1.5
PRICE_LANDS = 4.0  # follows its arrow, found at x 158 to 160 on the same card; the button is 120 wide


def landing_checks(v):
    """The button is searched in the untouched picture, so this does not depend on layout() or to_base()."""
    results, raws = [], {}
    for kind, (x0, y0, x1, y1), name in BUTTONS:
        files = bs_files(kind)
        if '1920x1080' not in files:
            print(f'SKIP calib/{NATIVE_BS}/{kind}_1920x1080.png not found')
            continue
        for rel in files.values():
            raws.setdefault(rel, forge.imread(os.path.join(c.CALIB, rel)))
        button = raws[files['1920x1080']][y0 * 2:y1 * 2, x0 * 2:x1 * 2]
        fixed = None if name in FOUND else forge.FORBIDDEN_ZONES.get(name) or getattr(forge, name)
        spot = fixed or FOUND[name](v, to_base(raws[files['1920x1080']]))
        off, worst = {}, 1.0
        for size, rel in files.items():
            raw = raws[rel]
            h, w = raw.shape[:2]
            zoom = min(w / 1920, h / 1080)
            look = cv2.resize(button, None, fx=zoom, fy=zoom, interpolation=cv2.INTER_AREA)
            _, score, _, (bx, by) = cv2.minMaxLoc(cv2.matchTemplate(raw, look, cv2.TM_CCOEFF_NORMED))
            screen = Screen((w, h))
            img = screen._scale(raw)
            tx, ty = screen._to_device(*(forge.place(img, fixed)[:2] if fixed else FOUND[name](v, img)))
            off[size] = max(abs((tx - bx) / zoom / 2 + x0 - spot[0]), abs((ty - by) / zoom / 2 + y0 - spot[1]))
            worst = min(worst, score)
        limit = PRICE_LANDS if name == 'price' else LANDS
        results.append((f'{name} on {kind}: at the same place of the button on {count_sizes(off)}',
                        len(off) > 1 and max(off.values()) <= limit, f'off by at most {max(off.values()):.1f}, {worst:.2f}'))
    return results


TAPS_ON = (
    ('main', 'storage', forge.STORAGE_TAP, ()), ('main', 'upgrade_btn', forge.UPGRADE_BTN, ()),
    ('main', 'challenge_label', forge.CHALLENGE_LABEL, ()), ('main', 'fever', forge.FEVER_TAP, ()),
    ('main', 'mission', forge.MISSION_TAP, ('mission',)), ('main', 'request_btn', forge.REQUEST_TAP, ('request',)),
    ('storage', 'sell_all', forge.SELL_ALL, ()), ('storage', 'tap_close', forge.Placed(forge.CENTRE_GROUP, 479, 520), ()),
    ('challenge', 'challenge_btn', forge.CHALLENGE_BTN, ()), ('challenge_failed', 'back_btn', forge.BACK_BTN, ()),
    ('challenge_failed', 'retry_btn', forge.RETRY_BTN, ('retry_popup',)),
    ('challenge_success', 'confirm_btn', forge.CONFIRM_BTN, ()), ('covered', 'retry_confirm', forge.RETRY_CONFIRM_BTN, ()),
    ('connection', 'connection', forge.RECONNECT_TAP, ()),
    ('upgrade', 'close_upgrade', forge.UPGRADE_CLOSE, ()),
)


def width_checks(v):
    """Every width from 16:9 to 32:9: the whole area a tap can hit is on the picture and in no no-tap zone."""
    bad, zones = [], []
    for width in range(forge.BASE_W, 1921):
        img = np.empty((forge.BASE_H, width, 3), np.uint8)
        for screen, name, point, allow in TAPS_ON:
            for x, y in corners(forge.place(img, point), forge.SPREAD[name]):
                if not (0 <= x < width and 0 <= y < forge.BASE_H) or forge.forbidden_zone((x, y), screen, allow, img):
                    bad.append((width, name, (x, y)))
        x0, x1 = forge.upgrade_panel_x(img)
        if width > forge.BASE_W and (forge.forbidden_zone((x0 - 1, 470), 'upgrade', (), img) != 'outside_panel'
                                     or forge.forbidden_zone((x1, 470), 'upgrade', (), img) != 'outside_panel'
                                     or forge.forbidden_zone((x0, 470), 'upgrade', (), img) is not None):
            zones.append(width)
        arrows = [ax for ax in range(11, width - 11) if forge.price_tap_fits(img, ax)]
        if width > forge.BASE_W and any(forge.forbidden_zone(p, 'upgrade', (), img) for ax in (arrows[0], arrows[-1])
                                        for p in corners((ax + forge.PRICE_TAP_DX, forge.PRICE_TAP_Y), forge.SPREAD['price'])):
            zones.append(width)
    results = [('base width 960 to 1920: no tap leaves the picture or touches a no-tap zone', not bad, str(bad[:5])),
               ('base width 961 to 1920: outside the Upgrade panel is a no-tap zone, a price tap never reaches it',
                not zones, str(zones[:5]))]
    for width in c.WIDE_SHIFTS:
        img = c.widen(c.connection_frame(), width, 'connection')
        a = c.widen(c.upgrade_frame([(i, False) for i in range(6)]), width, 'upgrade')
        b = a.copy()
        last = c.WIDE_SHIFTS[width][0] + c.CARD_X0 + 5 * c.CARD_PITCH + 46
        b[290:430, last - 110:last - 40] = 255 - b[290:430, last - 110:last - 40]
        results.append((f'base width {width}: connection message read; only the last card (arrow {last}) counts as changed',
                        v.screen(img) == 'connection' and v.screen(a) == 'upgrade' and forge.card_changed(a, b, last)
                        and not forge.card_changed(a, b, last - 2 * c.CARD_PITCH), f'{v.screen(img)} {v.screen(a)}'))
    return results


def main():
    results = []
    native = os.path.join(c.CALIB, build_assets.NATIVE)
    paths = {(s, z): f'{build_assets.NATIVE}/{s}_{z}.png' for s in WANT for z in build_assets.NATIVE_SIZES}
    if os.environ.get('IF_TEST_NO_CALIB') or not all(os.path.isfile(os.path.join(c.CALIB, p)) for p in paths.values()):
        print(f'SKIP calib/{os.path.basename(native)} not found: multi-size checks skipped')
        return True
    v = forge.Vision()
    results += width_checks(v) + landing_checks(v)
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

    early = os.path.join(NATIVE_BS, 'main_fever_locked_1280x720.png')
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
            print(f'SKIP calib/{NATIVE_BS}/{kind}_*.png: not found')
            continue
        results.append((f'BlueStacks {kind}: {count_sizes(got)} -> Request popup, leftmost "Complete" = {want}',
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
