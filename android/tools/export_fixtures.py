"""Golden data for the Android port of Secret Shop (see android/SPEC.md, section 4).

Run with the Secret Shop venv (OpenCV + numpy + the PC code):
    secret-shop\\.venv\\Scripts\\python.exe android\\tools\\export_fixtures.py fixtures
    secret-shop\\.venv\\Scripts\\python.exe android\\tools\\export_fixtures.py assets
    secret-shop\\.venv\\Scripts\\python.exe android\\tools\\export_fixtures.py synthetic

Sub-commands (each takes --out DIR to write somewhere else, e.g. a scratch folder):
  fixtures   calib frames (secret-shop/calib + auto-repeat-battle/calib, with the shared screens of calib/game_common)
             + what the PC Vision reads on each one
             -> android/core/src/test/resources/fixtures/   (LOCAL ONLY: frames show other players' names; the folder
             gets its own .gitignore with '*', and the repo .gitignore must list it too)
  assets     secret-shop/assets converted for :core (raw E7IM images, digits.bin, glyphs.bin, manifest.json)
             -> android/core/src/main/resources/secretshop/   (committed: templates show no player data)
  synthetic  small generated cases for resize / gray / NCC parity (no game pixels)
             -> android/core/src/test/resources/parity/   (committed)

Binary formats (all little-endian) are documented in SPEC.md section 3. Nothing here touches a game, a phone or an
emulator: it only reads PNG files on disk.
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ANDROID = os.path.dirname(HERE)
REPO = os.path.dirname(ANDROID)
SS = os.path.join(REPO, 'secret-shop')
ARB = os.path.join(REPO, 'auto-repeat-battle')
SHARED = os.path.join(REPO, 'shared')
GAME_COMMON = os.path.join(REPO, 'calib', 'game_common', 'epic_seven_1.0.1053')
# Auto Repeat Battle frames moved to the common calib (19/12): still listed under 'arb' with their old name
ARB_COMMON = ('battle_auto_on_', 'battle_auto_off_', 'battle_auto_locked_', 'story_dialog_skip_', 'skip_popup_story_')
for p in (SS, SHARED):
    if p not in sys.path:
        sys.path.insert(0, p)

import cv2  # noqa: E402
import numpy as np  # noqa: E402

import e7bot  # noqa: E402
from build_assets import CALIB_TRUTH, LIVE_TRUTH  # noqa: E402
from ocr import segment_ex  # noqa: E402

GENERATOR_VERSION = 1
DEFAULT_FIXTURES = os.path.join(ANDROID, 'core', 'src', 'test', 'resources', 'fixtures')
DEFAULT_ASSETS = os.path.join(ANDROID, 'core', 'src', 'main', 'resources', 'secretshop')
DEFAULT_PARITY = os.path.join(ANDROID, 'core', 'src', 'test', 'resources', 'parity')

# Same truth tables the PC checks use (check_vision.py / tests/test_numbers.py), copied so this script does not import
# check_vision (it builds a ShopBot with a real GameWindow).
EXTRA_TRUTH = {
    'regressions/skystone_24414.png': (172656100, 24414),
    'regressions/gold_170080100.png': (170080100, 23811),
    'regressions/gold_141930375_partial.png': (141930375, 21169),
    'regressions/sky_19844_plus_sign.png': (None, 19844),
    'regressions/gold_137542415_sky_20714.png': (137542415, 20714),
    'regressions/gold_135974415_sky_20561.png': (135974415, 20561),
    'regressions/gold_133068415_sky_20093.png': (133068415, 20093),
}
ITEMS_SEEN = {
    'epic_seven_1.0.1053/shop_top_fp_covenant_960x540.png': {'covenant': True, 'friendship': True},
    'epic_seven_1.0.1053/shop_top_covenant_sold_960x540.png': {'covenant': False},
    'epic_seven_1.0.1053/shop_top_fp_covenant_sold_960x540.png': {'covenant': False, 'friendship': False},
    'epic_seven_1.0.1053/shop_top_mystic_960x540.png': {'mystic': True},
    'epic_seven_1.0.1053/shop_top_mystic_sold_960x540.png': {'mystic': False},
    'epic_seven_1.0.1053/shop_top_fp_960x540.png': {'friendship': True},
    'epic_seven_1.0.1053/shop_top_stone5_960x540.png': {'friendship': True},
}
POPUP_ITEM = {
    'epic_seven_1.0.1053/popup_buy_friendship_960x540.png': 'friendship',
    'epic_seven_1.0.1053/popup_buy_covenant_960x540.png': 'covenant',
    'epic_seven_1.0.1053/popup_buy_mystic_960x540.png': 'mystic',
}
CONNECTION_TRUTH = {     # tests/test_connection.py
    'steam_scaled_960x540/connection_error_countdown2_960x540.png': True,
    'steam_scaled_960x540/connection_error_countdown3_960x540.png': True,
    'steam_scaled_960x540/connection_error_retry_960x540.png': True,
    'steam_scaled_960x540/connection_loading_960x540.png': False,
    'epic_seven_1.0.1053/popup_refresh_960x540.png': False,
}
SKIP_DIRS = ('ui_icons',)        # transparent UI icons, not game frames


def r6(x):
    return None if x is None else round(float(x), 6)


def md5(arr):
    return hashlib.md5(np.ascontiguousarray(arr).tobytes()).hexdigest()


def imread(path):
    return cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)


def imwrite(path, img):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    ok, buf = cv2.imencode('.png', img)
    if not ok:
        raise IOError(path)
    buf.tofile(path)


def normalize(img):
    """Same as shared/adb_game.AdbGame.capture: any frame -> BASE_W x BASE_H (INTER_AREA when wider, else
    INTER_LINEAR)."""
    h, w = img.shape[:2]
    if (w, h) == (e7bot.BASE_W, e7bot.BASE_H):
        return img
    interp = cv2.INTER_AREA if w > e7bot.BASE_W else cv2.INTER_LINEAR
    return cv2.resize(img, (e7bot.BASE_W, e7bot.BASE_H), interpolation=interp)


# ---------------------------------------------------------------------------------------------------------- fixtures
def best_entry(v, img, tmpl, region):
    s, (x, y) = v.best(img, tmpl, region)
    return {'score': r6(s), 'x': int(x), 'y': int(y)}


def ocr_box(v, img, box, with_vectors):
    if box is None:
        return None
    tokens, extent = segment_ex(img, box)
    knn, sure, _ = v.numbers.read_knn_ex(img, box)
    out = {
        'box': [int(b) for b in box],
        'segment': {
            'kinds': ''.join(k for k, _ in tokens),
            'extent': None if extent is None else [int(e) for e in extent],
        },
        'knn': {'value': knn, 'sure': bool(sure)},
        'glyph': v.numbers.glyphs.read(img, box),
        'read': v.numbers.read(img, box),
    }
    if with_vectors:
        out['segment']['vectors'] = [[r6(x) for x in vec] for k, vec in tokens if k == 'd']
    return out


def vision_entry(v, img, with_vectors):
    e = {}
    score, bright = v._shop_mark(img)
    e['shop_mark'] = {**best_entry(v, img, v.shop_mark, e7bot.SHOP_MARK_REGION), 'bright': r6(bright)}
    e['is_shop'] = bool(v.is_shop(img))
    e['is_shop_covered'] = bool(v.is_shop_covered(img))
    e['buy_popup'] = best_entry(v, img, v.buy_popup, e7bot.BUY_POPUP_REGION)
    e['is_buy_popup'] = bool(v.is_buy_popup(img))
    e['refresh_popup'] = best_entry(v, img, v.refresh_popup, e7bot.REFRESH_POPUP_REGION)
    e['is_refresh_popup'] = bool(v.is_refresh_popup(img))
    e['conn_retry'] = best_entry(v, img, v.conn_retry, e7bot.CONN_RETRY_REGION)
    e['connection_band'] = bool(e7bot.connection_band(img))
    e['connection_plain'] = bool(e7bot.connection_plain(img))
    e['is_connection_error'] = bool(v.is_connection_error(img))

    def rmb(im):
        return im[:, :, 2].astype(np.float32) - im[:, :, 0].astype(np.float32)
    sg, (gx, gy) = v.best(rmb(img[:e7bot.TOPBAR_REGION[3]]), rmb(v.res_gold), e7bot.TOPBAR_REGION)
    e['res_gold_icon'] = {'score': r6(sg), 'x': int(gx), 'y': int(gy)}
    e['res_stone_icon'] = best_entry(v, img, v.res_stone, e7bot.TOPBAR_REGION)
    gold_box, stone_box = v.resource_boxes(img)
    e['resource_boxes'] = None if gold_box is None else {'gold': list(map(int, gold_box)),
                                                         'stone': list(map(int, stone_box))}
    e['ocr'] = {'gold': ocr_box(v, img, gold_box, with_vectors), 'stone': ocr_box(v, img, stone_box, with_vectors)}
    gold, stone = v.read_resources(img)
    e['read_resources'] = {'gold': gold, 'skystone': stone}

    e['items'] = {}
    for key in e7bot.ITEMS:
        raw = v.find_all(img, v.items[key], e7bot.ICON_REGION, e7bot.ITEM_THRESHOLD)
        e['items'][key] = {
            'find_all': [{'score': r6(s), 'x': int(x), 'y': int(y)} for s, x, y in raw],
            'find_item': [{'score': r6(s), 'buy_y': int(by), 'available': bool(a)} for s, by, a in v.find_item(img, key)],
            'popup_item_score': r6(v.popup_item_score(img, key)),
        }
    coins = v.find_all(img, v.coin, e7bot.COIN_REGION, 0.7, limit=8)
    e['coins'] = [{'score': r6(s), 'x': int(x), 'y': int(y)} for s, x, y in coins]
    e['list_position'] = v.list_position(img)
    states = {}
    for _, _, y in coins:
        by = y + e7bot.COIN_TO_BUY
        if by + 12 < e7bot.BASE_H:
            states[str(int(by))] = bool(v.buy_available(img, by))
    e['row_states'] = states
    e['row_icons'] = {str(int(y)): int(icon.sum()) for y, icon in v.row_icons(img).items()}
    small = e7bot.ShopBot._small(None, img)
    e['motion_small'] = {'shape': list(small.shape), 'sum': int(small.sum())}
    return e


def frame_list():
    """[(source, relative path, absolute path)] of every game frame in the calib folders."""
    out = []
    seen_ss = set()
    for source, root in (('ss', os.path.join(SS, 'calib')), ('arb', os.path.join(ARB, 'calib'))):
        found = {os.path.relpath(p, root): p for p in glob.glob(os.path.join(root, '**', '*.png'), recursive=True)}
        if source == 'arb' and os.path.isdir(GAME_COMMON):
            found.update({os.path.join(os.path.basename(GAME_COMMON), os.path.basename(p)): p
                          for p in glob.glob(os.path.join(GAME_COMMON, '*.png'))
                          if os.path.basename(p).startswith(ARB_COMMON)})
        for key in sorted(found):
            path = found[key]
            rel = key.replace('\\', '/')
            if rel.split('/')[0] in SKIP_DIRS:
                continue
            out.append((source, rel, path))
            if source == 'ss':
                seen_ss.add(rel)
                seen_ss.add(os.path.basename(rel))
        if source == 'ss' and os.path.isdir(GAME_COMMON):
            for pattern, prefix in (('connection_*.png', 'steam_scaled_960x540'),
                                    ('popup_date_changed_*.png', 'game_common')):
                for path in sorted(glob.glob(os.path.join(GAME_COMMON, pattern))):
                    name = os.path.basename(path)
                    rel = f'{prefix}/{name}'
                    if rel in seen_ss or name in seen_ss:
                        continue
                    seen_ss.add(rel)
                    seen_ss.add(name)
                    out.append(('ss', rel, path))
    return out


def truth_for(source, rel):
    if source != 'ss':
        return None
    t = {}
    res = CALIB_TRUTH.get(rel) or EXTRA_TRUTH.get(rel)
    if rel.startswith('epic_seven_1.0.1053/shop_bottom_drift_'):
        res = LIVE_TRUTH
    if res:
        t['gold'], t['skystone'] = res
    if rel in ITEMS_SEEN:
        t['items'] = ITEMS_SEEN[rel]
    if rel in POPUP_ITEM:
        t['popup_item'] = POPUP_ITEM[rel]
    if rel in CONNECTION_TRUTH:
        t['connection_error'] = CONNECTION_TRUTH[rel]
    return t or None


def phone_frames(base):
    """Synthetic phone screens built from one base-size shop frame: {name: (frame, expected geometry)}."""
    content = cv2.resize(base, (1920, 1080), interpolation=cv2.INTER_CUBIC)
    out = {}
    out['phone_169_1920x1080'] = (content, {'mode': 'FULL_16_9', 'rect': [0, 0, 1920, 1080]})
    f = np.zeros((1080, 2400, 3), np.uint8)
    f[:, 240:2160] = content
    out['phone_pillar_2400x1080'] = (f, {'mode': 'PILLARBOX', 'rect': [240, 0, 1920, 1080]})
    f = np.zeros((1080, 2400, 3), np.uint8)
    f[:, 100:2020] = content
    out['phone_cutout_2400x1080'] = (f, {'mode': 'PILLARBOX', 'rect': [100, 0, 1920, 1080]})
    small = cv2.resize(base, (1440, 810), interpolation=cv2.INTER_CUBIC)
    f = np.zeros((1080, 1440, 3), np.uint8)
    f[135:945] = small
    out['phone_letter_1440x1080'] = (f, {'mode': 'LETTERBOX', 'rect': [0, 135, 1440, 810]})
    # wide screen, game draws its background to the edges (real layout unknown: see SPEC 1.4) -> centre 16:9 crop
    f = np.zeros((1080, 2400, 3), np.uint8)
    f[:, 240:2160] = content
    f[:, :240] = cv2.flip(content[:, :240], 1)
    f[:, 2160:] = cv2.flip(content[:, -240:], 1)
    out['phone_wide_2400x1080'] = (f, {'mode': 'WIDE', 'rect': [240, 0, 1920, 1080]})
    return out


def cmd_fixtures(out_dir):
    v = e7bot.Vision()
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, '.gitignore'), 'w', encoding='utf-8') as f:
        f.write('# Local only: frames show other players\' names (SPEC.md 4). Never commit this folder.\n*\n')
    entries = []
    for source, rel, path in frame_list():
        raw = imread(path)
        if raw is None:
            continue
        base = normalize(raw)
        stem = f'images/{source}/{rel}'
        imwrite(os.path.join(out_dir, stem), raw)
        entry = {'source': source, 'name': rel, 'raw': stem, 'raw_size': [raw.shape[1], raw.shape[0]],
                 'raw_bgr_md5': md5(raw)}
        if base is not raw:
            bstem = stem[:-4] + '.base.png'
            imwrite(os.path.join(out_dir, bstem), base)
            entry['base'] = bstem
        else:
            entry['base'] = stem
        entry['base_bgr_md5'] = md5(base)
        entry['truth'] = truth_for(source, rel)
        entry['vision'] = vision_entry(v, base, with_vectors=(source == 'ss'))
        entries.append(entry)

    # epic_seven_1.0.1053/shop_bottom_drift_*: 12 s of the drifting light streak at the list bottom (check_vision: drift < STILL_DIFF)
    live = sorted((e for e in entries if e['source'] == 'ss' and e['name'].startswith('epic_seven_1.0.1053/shop_bottom_drift_')),
                  key=lambda e: e['name'])
    motion = []
    smalls = {e['name']: e7bot.ShopBot._small(None, imread(os.path.join(out_dir, e['base']))) for e in live}
    bases = {e['name']: e['base'] for e in live}
    names = [e['name'] for e in live]
    for a, b in zip(names, names[1:]):
        motion.append({'a': a, 'b': b, 'a_base': bases[a], 'b_base': bases[b],
                       'mean_abs_diff': r6(np.abs(smalls[a] - smalls[b]).mean())})

    geometry = []
    shop = imread(os.path.join(SS, 'calib', 'epic_seven_1.0.1053', 'shop_top_fp_covenant_960x540.png'))
    for name, (frame, want) in phone_frames(shop).items():
        stem = f'geometry/{name}.png'
        imwrite(os.path.join(out_dir, stem), frame)
        x, y, w, h = want['rect']
        norm = cv2.resize(frame[y:y + h, x:x + w], (e7bot.BASE_W, e7bot.BASE_H), interpolation=cv2.INTER_AREA)
        nstem = f'geometry/{name}.base.png'
        imwrite(os.path.join(out_dir, nstem), norm)
        geometry.append({'name': name, 'frame': stem, 'size': [frame.shape[1], frame.shape[0]], 'expected': want,
                         'cv2_base': nstem, 'cv2_base_bgr_md5': md5(norm),
                         'vision': vision_entry(v, norm, with_vectors=False)})

    doc = {
        'generator': 'android/tools/export_fixtures.py', 'version': GENERATOR_VERSION,
        'opencv': cv2.__version__, 'numpy': np.__version__,
        'base': [e7bot.BASE_W, e7bot.BASE_H],
        'personal': 'images/ and geometry/ show game screens (other players\' names): local only',
        'images': entries, 'motion_pairs': motion, 'geometry': geometry,
    }
    with open(os.path.join(out_dir, 'expected.json'), 'w', encoding='utf-8') as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
    shop_count = sum(1 for e in entries if e['vision']['is_shop'])
    print(f'fixtures: {len(entries)} frames ({sum(e["source"] == "ss" for e in entries)} secret-shop, '
          f'{sum(e["source"] == "arb" for e in entries)} auto-repeat-battle; {shop_count} read as shop), '
          f'{len(motion)} motion pairs, {len(geometry)} geometry frames -> {out_dir}')
    return len(entries), len(motion), len(geometry)


# ---------------------------------------------------------------------------------------------------------- assets
def write_e7im(path, img):
    img = np.ascontiguousarray(img)
    h, w = img.shape[:2]
    c = 1 if img.ndim == 2 else img.shape[2]
    with open(path, 'wb') as f:
        f.write(b'E7IM' + struct.pack('<BBHHH', 1, c, w, h, 0) + img.astype(np.uint8).tobytes())


def cmd_assets(out_dir):
    os.makedirs(out_dir, exist_ok=True)
    src = os.path.join(SS, 'assets')
    manifest = {'generator': 'android/tools/export_fixtures.py assets', 'version': GENERATOR_VERSION,
                'opencv': cv2.__version__, 'files': {}}

    def source_sha(name):
        with open(os.path.join(src, name), 'rb') as f:
            return hashlib.sha256(f.read()).hexdigest()

    names = ['coin', 'conn_retry', 'covenant', 'friendship', 'mystic', 'popup_buy', 'popup_refresh', 'res_gold',
             'res_stone', 'screen_shop']
    for n in names:
        img = imread(os.path.join(src, n + '.png'))
        write_e7im(os.path.join(out_dir, n + '.img'), img)
        manifest['files'][n + '.img'] = {'w': img.shape[1], 'h': img.shape[0], 'c': 3, 'bgr_md5': md5(img),
                                         'source': f'secret-shop/assets/{n}.png', 'source_sha256': source_sha(n + '.png')}
    # e7bot.Vision.popup_items: item icons at 96 / 100 / 104 % (cv2 INTER_AREA). Shipped pre-scaled so :core never
    # needs OpenCV's INTER_AREA enlarge path.
    for key in e7bot.ITEMS:
        icon = imread(os.path.join(src, key + '.png'))
        for s, tag in ((0.96, '096'), (1.0, '100'), (1.04, '104')):
            img = cv2.resize(icon, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
            name = f'popup_{key}_{tag}.img'
            write_e7im(os.path.join(out_dir, name), img)
            manifest['files'][name] = {'w': img.shape[1], 'h': img.shape[0], 'c': 3, 'bgr_md5': md5(img),
                                       'source': f'cv2.resize(secret-shop/assets/{key}.png, fx=fy={s}, INTER_AREA)'}
    d = np.load(os.path.join(src, 'digits.npz'))
    X, Y = d['X'].astype('<f4'), d['Y'].astype(np.int64)
    with open(os.path.join(out_dir, 'digits.bin'), 'wb') as f:
        f.write(b'E7KN' + struct.pack('<B3xii', 1, X.shape[0], X.shape[1]))
        f.write(Y.astype(np.uint8).tobytes())
        f.write(X.tobytes())
    manifest['files']['digits.bin'] = {'n': int(X.shape[0]), 'dim': int(X.shape[1]), 'x_md5': md5(X),
                                       'y_md5': md5(Y.astype(np.uint8)), 'source_sha256': source_sha('digits.npz')}
    g = np.load(os.path.join(src, 'glyphs.npz'))
    with open(os.path.join(out_dir, 'glyphs.bin'), 'wb') as f:
        f.write(b'E7GL' + struct.pack('<B3xi', 1, len(g['digits'])))
        off = 0
        for dgt, (h, w) in zip(g['digits'], g['sizes']):
            f.write(struct.pack('<iii', int(dgt), int(h), int(w)))
            f.write(g['pixels'][off:off + h * w].astype('<f4').tobytes())
            off += int(h * w)
    manifest['files']['glyphs.bin'] = {'count': int(len(g['digits'])), 'pixels_md5': md5(g['pixels'].astype('<f4')),
                                       'source_sha256': source_sha('glyphs.npz')}
    with open(os.path.join(out_dir, 'manifest.json'), 'w', encoding='utf-8') as f:
        json.dump(manifest, f, indent=1)
    print(f'assets: {len(manifest["files"])} files -> {out_dir}')
    return len(manifest['files'])


# ---------------------------------------------------------------------------------------------------------- synthetic
def cmd_synthetic(out_dir):
    os.makedirs(out_dir, exist_ok=True)
    rng = np.random.default_rng(20261209)
    doc = {'generator': 'android/tools/export_fixtures.py synthetic', 'version': GENERATOR_VERSION,
           'opencv': cv2.__version__}

    # ocr.segment_ex: float32 patch (w <= 13, h 9..20) -> cv2.resize(.., (12, 16), INTER_AREA): up, down and mixed
    cases = []
    for h in range(9, 21):
        for w in range(1, 14):
            src = rng.random((h, w), dtype=np.float32)
            dst = cv2.resize(src, (12, 16), interpolation=cv2.INTER_AREA)
            cases.append({'w': w, 'h': h, 'src': [r6(x) for x in src.ravel()], 'dst': [r6(x) for x in dst.ravel()]})
    doc['resize_float_area_12x16'] = cases

    # frame downscale (uint8 BGR, INTER_AREA, both scales >= 1): same scale factors as real captures, small sizes
    cases = []
    # (the full 1920x1080 -> BASE_W x BASE_H case lives in the local fixtures: geometry/*.base.png)
    for (sw, sh), (dw, dh) in (((191, 107), (96, 54)), ((150, 84), (75, 42)), ((131, 74), (66, 37)),
                               ((64, 36), (32, 18)), ((100, 60), (97, 58)), ((61, 35), (60, 34)), ((44, 25), (22, 12))):
        src = rng.integers(0, 256, (sh, sw, 3), dtype=np.uint8)
        dst = cv2.resize(src, (dw, dh), interpolation=cv2.INTER_AREA)
        cases.append({'src_w': sw, 'src_h': sh, 'dst_w': dw, 'dst_h': dh, 'src': src.ravel().tolist(),
                      'dst': dst.ravel().tolist()})
    doc['resize_u8_area'] = cases

    # cv2.cvtColor BGR2GRAY (uint8)
    src = rng.integers(0, 256, (20, 30, 3), dtype=np.uint8)
    doc['gray'] = {'w': 30, 'h': 20, 'src': src.ravel().tolist(),
                   'dst': cv2.cvtColor(src, cv2.COLOR_BGR2GRAY).ravel().tolist()}

    # cv2.matchTemplate TM_CCOEFF_NORMED: uint8 3-channel, float 1-channel, and a flat window (guard branch)
    ncc = []
    img = rng.integers(0, 256, (40, 60, 3), dtype=np.uint8)
    tmpl = img[12:21, 30:41].copy()
    tmpl = np.clip(tmpl.astype(np.int16) + rng.integers(-6, 7, tmpl.shape), 0, 255).astype(np.uint8)
    img[0:15, 0:20] = 77                                       # flat area: windows inside it have zero variance
    res = cv2.matchTemplate(img, tmpl, cv2.TM_CCOEFF_NORMED)
    ncc.append({'kind': 'u8c3', 'w': 60, 'h': 40, 'tw': 11, 'th': 9, 'img': img.ravel().tolist(),
                'tmpl': tmpl.ravel().tolist(), 'result': [r6(x) for x in res.ravel()],
                'result_w': res.shape[1], 'result_h': res.shape[0]})
    fimg = (rng.random((30, 50), dtype=np.float32) * 400 - 200).astype(np.float32)
    ftmpl = fimg[5:13, 20:28].copy() * 1.5 + 3
    res = cv2.matchTemplate(fimg, ftmpl, cv2.TM_CCOEFF_NORMED)
    ncc.append({'kind': 'f32c1', 'w': 50, 'h': 30, 'tw': 8, 'th': 8, 'img': [r6(x) for x in fimg.ravel()],
                'tmpl': [r6(x) for x in ftmpl.ravel()], 'result': [r6(x) for x in res.ravel()],
                'result_w': res.shape[1], 'result_h': res.shape[0]})
    doc['ncc'] = ncc
    with open(os.path.join(out_dir, 'synthetic.json'), 'w', encoding='utf-8') as f:
        json.dump(doc, f)
    n = len(doc['resize_float_area_12x16']) + len(doc['resize_u8_area']) + 1 + len(ncc)
    print(f'synthetic: {n} cases -> {out_dir}')
    return n


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('command', choices=('fixtures', 'assets', 'synthetic'))
    ap.add_argument('--out', help='output folder (default: the one in the module docstring)')
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding='utf-8')
    if a.command == 'fixtures':
        cmd_fixtures(a.out or DEFAULT_FIXTURES)
    elif a.command == 'assets':
        cmd_assets(a.out or DEFAULT_ASSETS)
    else:
        cmd_synthetic(a.out or DEFAULT_PARITY)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
