"""Auto Labyrinth data for the Android port (android/core, package labyrinth). Reads PNG files only: it never touches a
game, a phone, adb or an emulator, and it never builds laby.GameWindow, laby.EmuWindow or laby.LabyrinthBot.

Run with the Auto Repeat Battle venv (OpenCV, numpy and the pywin32 that laby.py imports):
    auto-repeat-battle\\.venv\\Scripts\\python.exe android\\tools\\export_labyrinth.py names
    auto-repeat-battle\\.venv\\Scripts\\python.exe android\\tools\\export_labyrinth.py synthetic
    auto-repeat-battle\\.venv\\Scripts\\python.exe android\\tools\\export_labyrinth.py expected

Sub-commands (each takes --out FILE_OR_DIR to write somewhere else):
  names      the eight pictures of the Labyrinth and Area names (NAME_CROPS), cut from the area_select_tirel and
             team_setup_tirel captures -> android/core/src/main/resources/labyrinth/*.img (committed)
  synthetic  the constants of laby.py and generated cases without game pictures (white mask match, camp bubbles, topic
             arrows, Morale glyphs) with the answers of laby.Vision, and the MD5 of the eight name pictures
             -> android/core/src/test/resources/parity/labyrinth_synthetic.json (committed)
  expected   every answer of laby.Vision and the name scores on the stored calibration captures
             (auto-labyrinth/calib and calib/game_common), each brought to the base height with the crop of
             GeometryDetector.kt. pc_differences lists the captures where the crop of shared/base_layout.to_base
             (one row apart at 1512x1080 and 1800x1080) changes an answer.
             -> android/core/src/test/resources/fixtures/labyrinth_expected.json (LOCAL ONLY: git-ignored)
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import math
import multiprocessing
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ANDROID = os.path.dirname(HERE)
REPO = os.path.dirname(ANDROID)
LABY_DIR = os.path.join(REPO, 'auto-labyrinth')
if LABY_DIR not in sys.path:
    sys.path.insert(0, LABY_DIR)

import cv2  # noqa: E402
import numpy as np  # noqa: E402

import laby  # noqa: E402
from base_layout import to_base  # noqa: E402

GENERATOR_VERSION = 1
WORKERS = 4
NATIVE = 'epic_seven_1.0.1057'
CALIB = os.path.join(LABY_DIR, 'calib', NATIVE)
COMMON = os.path.join(REPO, 'calib', 'game_common', NATIVE)
DEFAULT_NAMES = os.path.join(ANDROID, 'core', 'src', 'main', 'resources', 'labyrinth')
DEFAULT_SYNTHETIC = os.path.join(ANDROID, 'core', 'src', 'test', 'resources', 'parity', 'labyrinth_synthetic.json')
DEFAULT_EXPECTED = os.path.join(ANDROID, 'core', 'src', 'test', 'resources', 'fixtures', 'labyrinth_expected.json')
PC_W, PC_H = laby.BASE_W, laby.BASE_H
RATIO_TOL = 0.01

NAME_CROPS = {
    'area_title_a': ('area_select_tirel_960x540.png', (747, 62, 888, 82)),
    'area_title_b': ('area_select_tirel_2400x1080.png', (979, 62, 1120, 82)),
    'area_name_a': ('area_select_tirel_960x540.png', (752, 84, 886, 107)),
    'area_name_b': ('area_select_tirel_2400x1080.png', (985, 84, 1119, 107)),
    'team_title_a': ('team_setup_tirel_960x540.png', (693, 60, 831, 77)),
    'team_title_b': ('team_setup_tirel_2400x1080.png', (925, 60, 1063, 77)),
    'team_name_a': ('team_setup_tirel_960x540.png', (694, 91, 782, 107)),
    'team_name_b': ('team_setup_tirel_2400x1080.png', (927, 91, 1015, 107)),
}
NAME_MATCH = 0.85
NAME_PREFIX = {'area_select': 'area', 'team': 'team'}

MARKS = {
    'skip_text': laby.SKIP_TEXT_REGION, 'skip_buttons': laby.SKIP_BUTTONS_REGION, 'skip_btn': laby.SKIP_CORNER_REGION,
    'retry_title': laby.RETRY_TITLE_REGION, 'retry_pop_cancel': laby.RETRY_POP_CANCEL_REGION,
    'auto_assign_title': laby.AUTO_ASSIGN_REGION, 'pop_cancel': laby.POPUP_CANCEL_REGION,
    'pop_camping': laby.POPUP_TITLE_REGION, 'pop_waypoint': laby.POPUP_TITLE_REGION,
    'pop_portal': laby.POPUP_TITLE_REGION, 'skip_tutorial': laby.SKIP_TUTORIAL_REGION,
    'tap_close': laby.TAP_CLOSE_REGION, 'map_close': laby.MAP_CLOSE_REGION,
    'camp_topic_title': laby.CAMP_TOPIC_REGION, 'camp_back': laby.CAMP_BACK_REGION,
    'camp_left': laby.CAMP_LEFT_REGION, 'dialog_mark': laby.DIALOG_MARK_REGION, 'hud_potion': laby.HUD_POTION_REGION,
    'defeat_failed': laby.FAILED_REGION, 'retry_btn': laby.RETRY_REGION, 'leave_btn': laby.LEAVE_REGION,
    'battle_glass': laby.BATTLE_GLASS_REGION, 'mvp_results': laby.MVP_RESULTS_REGION,
    'team_start': laby.TEAM_START_REGION, 'team_title': laby.TEAM_TITLE_REGION,
    'area_select_team': laby.SELECT_TEAM_REGION, 'clear_text': laby.CLEAR_REGION,
    'lbl_portal': laby.LBL_PORTAL_REGION, 'npc_bubble': laby.NPC_BUBBLE_REGION,
    'map_area2_label': laby.MAP_LABEL_REGION, 'pop_confirm': laby.POP_CONFIRM_REGION,
    'retry_free': laby.RETRY_FREE_REGION, 'retry_pop_free': laby.RETRY_POP_FREE_REGION,
}

SCALARS = (
    'TEAM_POWER_DIFF', 'COMPASS_HALF', 'COMPASS_PAD', 'COMPASS_THRESHOLD', 'MORALE_DIGIT_X0', 'NPC_BUBBLE_MATCH', 'NPC_TAP_DX', 'NPC_TAP_DY',
    'LABEL_TAP_DY', 'MAP_LABEL_MATCH', 'AREA2_PIN_DX', 'AREA2_PIN_DY', 'START_PIN_DX', 'START_PIN_DY', 'START_PIN_MATCH',
    'PIN_SEARCH', 'PIN_BRIGHT', 'PIN_COVER', 'TOPBAR_MATCH', 'TOPBAR_WHITE', 'BATTLE_AUTO_THRESHOLD', 'BATTLE_AUTO_WHITE',
    'CAMP_BUBBLE_DY', 'TOPIC_ARROW_DY', 'TOPIC_ARROW_MIN', 'SCREEN_THRESHOLD', 'COVERED_BRIGHT')
SPREADS = ('COMPASS_SPREAD', 'BATTLE_AUTO_SPREAD', 'LEAVE_SPREAD', 'RETRY_SPREAD', 'RETRY_POP_CONFIRM_SPREAD',
           'RETRY_POP_CANCEL_SPREAD', 'STORY_SPREAD', 'TAP_OFFSET')


def r6(x):
    return round(float(x), 6)


def ints(p):
    return None if p is None else [int(v) for v in p]


def md5(arr):
    return hashlib.md5(np.ascontiguousarray(arr).tobytes()).hexdigest()


def imread(path):
    img = laby.imread(path)
    if img is None:
        raise FileNotFoundError(path)
    return img


def write_e7im(path, img):
    img = np.ascontiguousarray(img)
    h, w = img.shape[:2]
    c = 1 if img.ndim == 2 else img.shape[2]
    with open(path, 'wb') as f:
        f.write(b'E7IM' + struct.pack('<BBHHH', 1, c, w, h, 0) + img.astype(np.uint8).tobytes())


def read_e7im(path):
    with open(path, 'rb') as f:
        data = f.read()
    _, c, w, h, _ = struct.unpack('<BBHHH', data[4:12])
    return np.frombuffer(data, np.uint8, w * h * c, 12).reshape(h, w, c)


def half_up(x):
    return math.floor(x + 0.5)


def android_content(w, h):
    a = w / h
    if abs(a - PC_W / PC_H) <= RATIO_TOL:
        return (0, 0, w, h), PC_W
    if a > PC_W / PC_H:
        return (0, 0, w, h), half_up(w * PC_H / h)
    ch = half_up(w / (16 / 9))
    return (0, (h - ch) // 2, w, ch), PC_W


def android_frame(img):
    h, w = img.shape[:2]
    (x, y, cw, ch), base_w = android_content(w, h)
    crop = img[y:y + ch, x:x + cw]
    return crop if (cw, ch) == (base_w, PC_H) else cv2.resize(crop, (base_w, PC_H), interpolation=cv2.INTER_AREA)


def cut_names():
    return {name: np.ascontiguousarray(android_frame(imread(os.path.join(CALIB, src)))[y0:y1, x0:x1])
            for name, (src, (x0, y0, x1, y1)) in NAME_CROPS.items()}


def name_scores(img, screen, pictures):
    out = {}
    for part, regions in (('title', laby.LABYRINTH_TITLE_REGIONS), ('name', laby.AREA_NAME_REGIONS)):
        reg = laby.region(img, regions[screen])
        out[part] = [r6(laby.Vision.best(img, pictures[f'{NAME_PREFIX[screen]}_{part}_{k}'], reg)[0]) for k in 'ab']
    out['confirmed'] = min(max(out['title']), max(out['name'])) >= NAME_MATCH
    return out


def answers(v, img, pictures):
    a2 = v.area2_label_pin(img)
    pin = None if a2 is None else v.pin_reached(img, (a2[0] + laby.START_PIN_DX, a2[1] + laby.START_PIN_DY),
                                                laby.START_PIN_MATCH)
    topics = [laby.point(img, topic) for topic in laby.CAMP_TOPICS]
    return {
        'screen': v.screen(img), 'connection': bool(v.is_connection_error(img)), 'popup': v.popup(img),
        'compass': {d: ints(p) for d, p in v.compass(img).items()}, 'npc_bubble': ints(v.npc_bubble(img)),
        'portal_label': ints(v.portal_label(img)), 'morale': v.morale(img), 'topbar_ok': bool(v.topbar_ok(img)),
        'battle_auto_off': ints(v.battle_auto_off_point(img)), 'pin_reached': ints(pin),
        'pin_covered': None if pin is None else bool(v.pin_covered(img, pin)), 'start_pin': ints(v.start_pin(img)),
        'waypoint_confirm': bool(v.waypoint_confirm(img)), 'camp_bubbles': [ints(p) for p in v.camp_bubbles(img)],
        'up_arrows': [int(v.up_arrows(img, p)) for p in topics], 'camp_topic': ints(v.camp_topic(img)),
        'skip': ints(v.skip_point(img)), 'skip_tutorial': ints(v.skip_tutorial_point(img)),
        'tap_close': ints(v.tap_close_point(img)), 'retry_free': bool(v.retry_free(img)),
        'retry_pop_free': bool(v.retry_pop_free(img)), 'leave_ok': bool(v.leave_ok(img)),
        'auto_icon': int(v.auto_icon(img).sum()),
        'small_gray_md5': md5(laby.LabyrinthBot._small(img).astype(np.uint8)),
        'names': {s: name_scores(img, s, pictures) for s in NAME_PREFIX},
    }


def marks(v, img):
    out = {}
    for name, spec in MARKS.items():
        score, bright, (x, y) = v._mark(img, name, spec)
        out[name] = [r6(score), r6(bright), int(x), int(y)]
    reach = laby.COMPASS_HALF + laby.COMPASS_PAD
    for d, (cx, cy) in laby.COMPASS.items():
        score, bright, (x, y) = v._mark(img, 'cmp_' + d.lower(), ((cx - reach, cy - reach, cx + reach, cy + reach), 'C'))
        out['cmp_' + d.lower()] = [r6(score), r6(bright), int(x), int(y)]
    return out


def battle_auto(v, img):
    score, white, at = v.battle_auto_icon.locate(img, laby.region(img, laby.BATTLE_AUTO_REGION))
    return [r6(score), r6(white), *ints(at)]


_worker = {}


def init_worker(names_dir):
    cv2.setNumThreads(1)
    _worker['vision'] = laby.Vision()
    _worker['pictures'] = {n: read_e7im(os.path.join(names_dir, n + '.img')) for n in NAME_CROPS}


def read_capture(path):
    v, pictures = _worker['vision'], _worker['pictures']
    full = imread(path)
    h, w = full.shape[:2]
    img = android_frame(full)
    row = {'file': os.path.relpath(path, REPO).replace('\\', '/'), 'size': f'{w}x{h}', 'w': img.shape[1],
           'md5_full': md5(full), 'md5': md5(img)}
    row.update(answers(v, img, pictures))
    row['marks'] = marks(v, img)
    row['battle_auto'] = battle_auto(v, img)
    pc = to_base(full)
    diff = None
    if pc.shape != img.shape or md5(pc) != row['md5']:
        other = answers(v, pc, pictures)
        changed = {k: [row[k], other[k]] for k in other if k not in ('small_gray_md5', 'names') and row[k] != other[k]}
        changed.update({f'names.{s}': [row['names'][s], other['names'][s]] for s in NAME_PREFIX
                        if row['names'][s]['confirmed'] != other['names'][s]['confirmed']})
        diff = {'file': row['file'], 'android_pc': changed}
    return row, diff


def cmd_names(out_dir):
    os.makedirs(out_dir, exist_ok=True)
    for name, img in cut_names().items():
        write_e7im(os.path.join(out_dir, name + '.img'), img)
        print(f'{name}: {img.shape[1]}x{img.shape[0]} {md5(img)}')


def cmd_expected(out_file):
    paths = sorted(glob.glob(os.path.join(CALIB, '*.png'))) + sorted(glob.glob(os.path.join(COMMON, '*.png')))
    if not paths:
        raise SystemExit(f'no captures under {CALIB}')
    with multiprocessing.Pool(WORKERS, init_worker, (DEFAULT_NAMES,)) as pool:
        rows = pool.map(read_capture, paths, chunksize=8)
    frames = [r for r, _ in rows]
    other = [d for _, d in rows if d]
    sizes = {}
    for f in frames:
        w, h = map(int, f['size'].split('x'))
        content, base_w = android_content(w, h)
        sizes[f['size']] = {'content': list(content), 'base_w': base_w}
    doc = {'generator': 'android/tools/export_labyrinth.py expected', 'version': GENERATOR_VERSION,
           'opencv': cv2.__version__, 'personal': 'derived from the calib folders (local only)', 'sizes': sizes,
           'other_crop_on_pc': len(other), 'pc_differences': [d for d in other if d['android_pc']], 'frames': frames}
    os.makedirs(os.path.dirname(out_file), exist_ok=True)
    with open(out_file, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(doc, f, ensure_ascii=False)
    print(f'expected: {len(frames)} captures -> {out_file}')
    print(f'cropped otherwise on PC: {len(other)}, with another answer: {len(doc["pc_differences"])}')
    for d in doc['pc_differences']:
        print(f'  {d["file"]}: {d["android_pc"]}')


def paint(recipe):
    img = np.empty((recipe['h'], recipe['w'], 3), np.uint8)
    img[:] = recipe['bg']
    for x0, y0, x1, y1, b, g, r in recipe['rects']:
        img[y0:y1, x0:x1] = (b, g, r)
    return img


def picture(w, h, bg, rects):
    return {'w': w, 'h': h, 'bg': list(bg), 'rects': [list(map(int, r)) for r in rects]}


def moved(recipe, x, y):
    rects = [(x, y, x + recipe['w'], y + recipe['h'], *recipe['bg'])]
    return rects + [(x + r[0], y + r[1], x + r[2], y + r[3], *r[4:]) for r in recipe['rects']]


def dx_of(w, anchor):
    return laby.layout(np.empty((1, w), np.uint8))[laby.ANCHORS[anchor]]


def constant_values():
    regions, points = {}, {}
    for name, value in vars(laby).items():
        if name.isupper() and isinstance(value, tuple) and len(value) == 2 and value[1] in laby.ANCHORS \
                and isinstance(value[0], tuple):
            (regions if len(value[0]) == 4 else points)[name] = [*value[0], value[1]]
    for name in ('LABYRINTH_TITLE_REGIONS', 'AREA_NAME_REGIONS'):
        for screen, (reg, anchor) in getattr(laby, name).items():
            regions[f'{name}.{screen}'] = [*reg, anchor]
    return {'regions': regions, 'points': points, 'scalars': {n: getattr(laby, n) for n in SCALARS},
            'spreads': {n: list(getattr(laby, n)) for n in SPREADS},
            'compass': {d: list(p) for d, p in laby.COMPASS.items()},
            'camp_topics': [[*p, anchor] for p, anchor in laby.CAMP_TOPICS], 'topic_arrow_x': list(laby.TOPIC_ARROW_X),
            'connection_tap': list(laby.CONNECTION_TAP),
            'layout': {str(w): list(laby.layout(np.empty((1, w), np.uint8))) for w in range(PC_W, 1401)}}


BAR_BG = (70, 60, 50)


def bar_template(white):
    c = (white, white, white + 10)
    return picture(77, 34, BAR_BG, [
        (4, 4, 30, 7, *c), (4, 27, 30, 30, *c), (4, 4, 7, 30, *c), (27, 4, 30, 30, *c), (14, 10, 20, 14, *c),
        (16, 14, 19, 20, *c), (16, 22, 19, 25, *c), (40, 8, 44, 26, *c), (44, 15, 52, 19, *c), (52, 8, 56, 26, *c),
        (60, 8, 72, 11, *c), (69, 11, 72, 17, *c), (60, 17, 72, 20, *c), (60, 20, 63, 26, *c), (60, 26, 72, 29, *c)])


def topbar_cases(v):
    cases = []
    base = bar_template(230)
    v.t['topbar'] = paint(base)
    for name, w, dx, dy, white, cover in (
            ('pc', PC_W, 0, 0, 230, None), ('wide', 1200, 0, 0, 230, None), ('side_bars', 1260, 0, 0, 230, None),
            ('three_off', 1200, 3, -3, 230, None), ('four_right', 1200, 4, 0, 230, None), ('four_down', PC_W, 0, 4, 230, None),
            ('just_white', PC_W, 0, 0, 186, None), ('not_white', PC_W, 0, 0, 185, None),
            ('little_hidden', 1200, 0, 0, 230, (62, 22, 77, 34)), ('third_hidden', 1200, 0, 0, 230, (52, 0, 77, 34)),
            ('missing', 1200, 200, 200, 230, None)):
        x, y = laby.TOPBAR_AT[0][0] + dx_of(w, 'R') + dx, laby.TOPBAR_AT[0][1] + dy
        rects = moved(bar_template(white), x, y) if name != 'missing' else []
        if cover:
            rects.append((x + cover[0], y + cover[1], x + cover[2], y + cover[3], *BAR_BG))
        icon = laby.AUTO_ICON[0][0] + dx_of(w, 'R')
        rects += [(icon + 20, 12, icon + 34, 20, white, white, white), (icon + 36, 30, icon + 50, 44, 240, white, 240)]
        recipe = picture(w, PC_H, (40, 30, 90), rects)
        img = paint(recipe)
        cases.append({'name': name, 'picture': recipe, 'md5': md5(img), 'ok': bool(v.topbar_ok(img)),
                      'auto_icon': int(v.auto_icon(img).sum())})
    return {'template': base, 'cases': cases}


def bubble_cases(v, rng):
    blocks = [(x, y, x + 7, y + 7, *map(int, rng.integers(0, 256, 3))) for y in range(0, 28, 7) for x in range(0, 42, 7)]
    base = picture(42, 28, (0, 0, 0), blocks)
    v.t['camp_bubble'] = paint(base)
    covered = {0: None, 1: (0, 0, 7, 7), 2: (0, 0, 14, 7), 3: (0, 0, 14, 14), 4: (0, 0, 21, 14), 9: (0, 0, 42, 21)}
    cases = []
    for name, w, spots in (
            ('none', PC_W, []), ('four', PC_W, [(400, 200, 0), (200, 260, 1), (620, 180, 2), (520, 300, 3)]),
            ('wide', 1200, [(300, 230, 1), (500, 200, 0), (760, 390, 2)]),
            ('under_a_width_apart', 1200, [(435, 250, 0), (400, 250, 0)]), ('over_a_width_apart', 1200, [(400, 250, 0), (443, 250, 1)]),
            ('under_a_height_apart', PC_W, [(400, 272, 0), (400, 250, 0)]), ('over_a_height_apart', PC_W, [(400, 250, 0), (405, 279, 1)]),
            ('hidden', PC_W, [(300, 200, 9), (500, 200, 1)]),
            ('eight', 1260, [(320, 200, 0), (420, 200, 1), (520, 200, 2), (620, 200, 3), (720, 200, 4), (320, 320, 1),
                             (420, 320, 2), (520, 320, 3)]),
            ('outside', PC_W, [(100, 200, 0), (300, 100, 0), (300, 430, 0)])):
        rects = []
        for x, y, c in spots:
            rects += moved(base, x, y)
            if covered[c]:
                a, b, e, f = covered[c]
                rects.append((x + a, y + b, x + e, y + f, 90, 90, 90))
        recipe = picture(w, PC_H, (90, 90, 90), rects)
        img = paint(recipe)
        cases.append({'name': name, 'picture': recipe, 'md5': md5(img), 'points': [ints(p) for p in v.camp_bubbles(img)]})
    return {'template': base, 'cases': cases}


ORANGE = (40, 130, 230)
SHAPES = {
    'up': [(4, 1), (3, 3), (2, 5), (1, 7), (0, 9)], 'down': [(0, 9), (1, 7), (2, 5), (3, 3), (4, 1)],
    'bar': [(0, 9)] * 5, 'small': [(3, 3), (2, 5), (1, 6)], 'just': [(3, 3), (2, 5), (1, 7)], 'none': [],
}


def arrow_rects(cx, cy, shape, colour):
    return [(cx - 4 + x, cy - 3 + i, cx - 4 + x + n, cy - 2 + i, *colour) for i, (x, n) in enumerate(SHAPES[shape])]


def arrow_cases(v):
    cases = []
    for name, w, first, second, colour in (
            ('both_up', PC_W, ('up',) * 3, ('up',) * 3, ORANGE), ('second_up', 1200, ('up', 'down', 'up'), ('up',) * 3, ORANGE),
            ('none_good', 1200, ('up', 'none', 'up'), ('down',) * 3, ORANGE), ('bars', 1260, ('bar',) * 3, ('up', 'up', 'bar'), ORANGE),
            ('fourteen_points', PC_W, ('small',) * 3, ('just',) * 3, ORANGE), ('empty', PC_W, ('none',) * 3, ('none',) * 3, ORANGE),
            ('red_180', PC_W, ('up',) * 3, ('up',) * 3, (40, 130, 180)), ('red_181', PC_W, ('up',) * 3, ('up',) * 3, (40, 130, 181)),
            ('green_70', PC_W, ('up',) * 3, ('up',) * 3, (40, 70, 230)), ('green_71', PC_W, ('up',) * 3, ('up',) * 3, (40, 71, 230)),
            ('green_189', PC_W, ('up',) * 3, ('up',) * 3, (40, 189, 230)), ('green_190', PC_W, ('up',) * 3, ('up',) * 3, (40, 190, 230)),
            ('blue_89', PC_W, ('up',) * 3, ('up',) * 3, (89, 130, 230)), ('blue_90', PC_W, ('up',) * 3, ('up',) * 3, (90, 130, 230))):
        rects = []
        for ((_, ty), anchor), shapes in zip(laby.CAMP_TOPICS, (first, second)):
            for x, shape in zip(laby.TOPIC_ARROW_X, shapes):
                rects += arrow_rects(x + dx_of(w, anchor), ty + laby.TOPIC_ARROW_DY, shape, colour)
        recipe = picture(w, PC_H, (60, 50, 45), rects)
        img = paint(recipe)
        cases.append({'name': name, 'picture': recipe, 'md5': md5(img),
                      'up_arrows': [int(v.up_arrows(img, laby.point(img, topic))) for topic in laby.CAMP_TOPICS],
                      'camp_topic': ints(v.camp_topic(img))})
    return cases


WHITE = (238, 240, 244)


def digit_rects(sheet, ch, x, y, w, h, colour=WHITE):
    gw = laby.MoraleReader.GW
    cell = sheet[:, int(ch) * gw:(int(ch) + 1) * gw]
    ink = cv2.resize(cell, (w, h), interpolation=cv2.INTER_LINEAR) > 127
    rects = []
    for row in range(h):
        col = 0
        while col < w:
            start = col
            while col < w and ink[row, col]:
                col += 1
            if col > start:
                rects.append((x + start, y + row, x + col, y + row + 1, *colour))
            col += 1
    return rects


def morale_cases(v, sheet):
    def number(text, x=48, y=8, w=9, h=13, colour=WHITE):
        rects = []
        for ch in text:
            if ch == '-':
                rects.append((x, y + 6, x + 6, y + 8, *colour))
                x += 8
            else:
                rects += digit_rects(sheet, ch, x, y, w, h, colour)
                x += w + 2
        return rects

    def box(x, y, w, h):
        return [(x, y, x + w, y + h, *WHITE)]

    specs = [(f'number_{t}', t, PC_W, number(t)) for t in
             ('0', '1', '2', '3', '4', '5', '6', '7', '8', '9', '-7', '42', '-50', '50', '51', '-51', '99', '05', '-0', '123')]
    specs += [
        ('empty', None, PC_W, []), ('wide_38', '38', 1200, number('38')), ('side_bars_-16', '-16', 1260, number('-16')),
        ('tall_27', '27', 1200, number('27', w=11, h=16)), ('short_64', '64', PC_W, number('64', w=7, h=9)),
        ('icon_ignored', '38', PC_W, box(6, 6, 24, 16) + number('38')), ('icon_over_40', None, PC_W, box(20, 6, 26, 13) + number('38')),
        ('specks', '29', PC_W, box(44, 20, 1, 1) + box(80, 4, 2, 1) + number('29')),
        ('grey', None, PC_W, number('38', colour=(160, 170, 175))), ('grey_161', '38', PC_W, number('38', colour=(161, 170, 175))),
        ('tinted_70', None, PC_W, number('38', colour=(180, 200, 250))), ('tinted_69', '38', PC_W, number('38', colour=(181, 200, 250))),
        ('row_3', None, PC_W, number('38', y=3)), ('row_4', '38', PC_W, number('38', y=4)),
        ('height_8', None, PC_W, box(50, 8, 3, 8)), ('height_9', None, PC_W, box(50, 8, 3, 9)),
        ('height_16', None, PC_W, box(50, 8, 3, 16)), ('height_17', None, PC_W, box(50, 8, 3, 17)),
        ('width_14', None, PC_W, box(50, 8, 14, 13)), ('width_15', None, PC_W, box(50, 8, 15, 13)),
        ('diagonal', None, PC_W, box(50, 8, 3, 6) + box(53, 14, 3, 6)), ('one_wide', None, PC_W, box(50, 8, 1, 12)),
    ]
    for name, x, y, w, h in (('gap_6', 46, 14, 6, 2), ('gap_7', 45, 14, 6, 2), ('gap_1', 51, 14, 6, 2),
                             ('touching', 52, 14, 6, 2), ('high_3', 48, 14, 6, 3), ('high_4', 48, 14, 6, 4), ('wide_2', 53, 14, 2, 2), ('wide_3', 52, 14, 3, 2), ('wide_9', 46, 14, 9, 2),
                             ('wide_10', 45, 14, 10, 2), ('middle_14_5', 48, 13, 6, 3), ('middle_15', 48, 14, 6, 2),
                             ('middle_22', 48, 21, 6, 2), ('middle_22_5', 48, 21, 6, 3), ('middle_14', 48, 13, 6, 2)):
        specs.append(('minus_' + name, None, PC_W, box(x, y, w, h) + number('8', x=58)))
    cases = []
    for name, _, w, rects in specs:
        x0, y0 = laby.MORALE_REGION[0][:2]
        x0 += dx_of(w, 'L')
        recipe = picture(w, PC_H, (60, 40, 35), [(r[0] + x0, r[1] + y0, r[2] + x0, r[3] + y0, *r[4:]) for r in rects])
        img = paint(recipe)
        a, b, c, d = laby.region(img, laby.MORALE_REGION)
        glyphs = v.morale_reader.glyphs(img[b:d, a:c])
        cases.append({'name': name, 'picture': recipe, 'md5': md5(img), 'value': v.morale(img),
                      'glyphs': [{'x': int(x), 'kind': k, 'cells': None if g is None else [r6(p) for p in g.ravel()]}
                                 for x, k, g in glyphs]})
    for name, text, *_ in specs:
        got = next(c['value'] for c in cases if c['name'] == name)
        if text is not None and got != (int(text) if len(text.strip('-')) < 3 and abs(int(text)) <= 50 else None):
            raise SystemExit(f'Morale case {name}: laby reads {got}')
    return cases


def cmd_synthetic(out_file):
    rng = np.random.default_rng(20261223)
    v = laby.Vision()
    sheet = laby.imread(os.path.join(laby.ASSETS, 'digits.png'), cv2.IMREAD_GRAYSCALE)
    names = {n: {'w': im.shape[1], 'h': im.shape[0], 'md5': md5(im)} for n, im in cut_names().items()}
    doc = {'generator': 'android/tools/export_labyrinth.py synthetic', 'version': GENERATOR_VERSION,
           'opencv': cv2.__version__, 'constants': constant_values(), 'names': names,
           'digits': {'sum': int(sheet.sum()), 'md5': md5(sheet), 'w': sheet.shape[1], 'h': sheet.shape[0]},
           'topbar': topbar_cases(v), 'bubbles': bubble_cases(v, rng), 'arrows': arrow_cases(v),
           'morale': morale_cases(v, sheet)}
    os.makedirs(os.path.dirname(out_file), exist_ok=True)
    with open(out_file, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(doc, f)
    print(f'synthetic: {len(doc["topbar"]["cases"])} bars, {len(doc["bubbles"]["cases"])} bubbles, '
          f'{len(doc["arrows"])} arrows, {len(doc["morale"])} Morale -> {out_file}')


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('command', choices=('names', 'synthetic', 'expected'))
    ap.add_argument('--out', help='output folder (names) or file (synthetic, expected)')
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding='utf-8')
    if a.command == 'names':
        cmd_names(a.out or DEFAULT_NAMES)
    elif a.command == 'synthetic':
        cmd_synthetic(a.out or DEFAULT_SYNTHETIC)
    else:
        cmd_expected(a.out or DEFAULT_EXPECTED)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
