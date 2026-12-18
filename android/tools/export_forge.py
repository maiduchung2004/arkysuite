"""Idle Forge data for the Android port (android/core, package forge). Reads PNG files only: it never touches a game, a
phone, adb or an emulator, and it never builds forge.GameWindow / forge.ForgeBot (only forge.Vision and constants).

Run with the Idle Forge venv (OpenCV + numpy + forge.py):
    idle-forge\\.venv\\Scripts\\python.exe android\\tools\\export_forge.py assets
    idle-forge\\.venv\\Scripts\\python.exe android\\tools\\export_forge.py synthetic
    idle-forge\\.venv\\Scripts\\python.exe android\\tools\\export_forge.py expected
    idle-forge\\.venv\\Scripts\\python.exe android\\tools\\export_forge.py digits

Sub-commands (each takes --out FILE_OR_DIR to write somewhere else):
  assets     idle-forge/assets/*.png (forge.Vision.NAMES + the Android-only upgrade_button / mission_word of
             build_assets.ANDROID_ONLY) -> android/core/src/main/resources/idleforge/*.img + manifest.json (committed:
             the templates show only event UI, no player data). Same E7IM format and manifest as export_fixtures.py.
             Plus mission_word_wide (Android only, see WIDE_CROPS): "Mission" cut from a 2400 x 1080 BlueStacks frame,
             because the game draws frames 2400 px wide and wider a little softer and mission_word (cut from a PC
             frame) scores only 0.67 there; the lock takes the better of the two.
             Also storage_digits.png (the digit samples of the storage line "N/cap", forge.load_digit_samples), kept
             3-channel like cv2.imread gives it; ForgeAssets loads it apart from the templates.
  synthetic  generated cases (no game pixels): BGR -> HSV saturation for the Challenge button style; the 3x3 Gaussian
             kernel, a blurred float window and an NCC of the storage digit reader; storage lines built from the digit
             samples, read by forge.read_storage_count (the oracle; it fails when a line meant to read does not)
             -> android/core/src/test/resources/parity/forge_synthetic.json (committed)
  expected   what forge.Vision reads on the local calib frames, after shifting forge.py's constants by layout group
             exactly like core/forge/ForgeLayout.kt (and the offsets locked like ForgeVision.lock), every frame brought
             to the base height with build_assets.to_base (cv2 INTER_AREA like FrameNormalizer):
               the 'phone_expected' frames of idle-forge/tests/calib_sets.json (calib/regressions, 2400x1080 ->
               1200x540) and its 'user' frames (old 966x543 frames -> BASE_W x BASE_H, layout = PC), in that order.
             -> android/core/src/test/resources/fixtures/forge_expected.json (LOCAL ONLY: the fixtures folder is
             git-ignored; ForgeParityTest skips when the file or calib/ is missing)
  digits     forge.read_storage_count on many more calib frames (x_off = (W - BASE_W) // 2, the centre group), each
             brought to the base height with build_assets.to_base like the PC tool:
               in calib/regressions the recordings rec_c (1206x543 -> 1199x540) and rec_a (966x543 -> 960x540), the
               'user' frames (966x543), every 8th rec_b frame (index % 8 == 0) and the 'user_1280' / 'challenge_1280'
               frames (1280x720 -> 960x540), the 'request_phone' frames (2400x1080 -> 1200x540); then every frame of
               calib/epic_seven_1.0.1053 (BlueStacks and Steam; not the 4:3 / 16:10 frames, which :app crops to 16:9
               and to_base stretches). The sets are the ordered lists of idle-forge/tests/calib_sets.json
             -> android/core/src/test/resources/fixtures/forge_digits_expected.json (LOCAL ONLY, git-ignored;
             ForgeDigitsParityTest skips when the file or calib/ is missing)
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
FORGE_DIR = os.path.join(REPO, 'idle-forge')
if FORGE_DIR not in sys.path:
    sys.path.insert(0, FORGE_DIR)

import cv2  # noqa: E402
import numpy as np  # noqa: E402

import forge  # noqa: E402   (Vision and constants only)
from build_assets import ANDROID_ONLY, to_base  # noqa: E402

GENERATOR_VERSION = 1
DEFAULT_ASSETS = os.path.join(ANDROID, 'core', 'src', 'main', 'resources', 'idleforge')
DEFAULT_SYNTHETIC = os.path.join(ANDROID, 'core', 'src', 'test', 'resources', 'parity', 'forge_synthetic.json')
DEFAULT_EXPECTED = os.path.join(ANDROID, 'core', 'src', 'test', 'resources', 'fixtures', 'forge_expected.json')
DEFAULT_DIGITS = os.path.join(ANDROID, 'core', 'src', 'test', 'resources', 'fixtures', 'forge_digits_expected.json')
DIGITS_NAME = 'storage_digits'
CALIB = os.path.join(FORGE_DIR, 'calib')
with open(os.path.join(FORGE_DIR, 'tests', 'calib_sets.json'), encoding='utf-8') as _f:
    SETS = json.load(_f)                            # ordered sets of calib/regressions (names only)
NATIVE, REG = SETS['folders']['native'], SETS['folders']['regressions']
PC_W, PC_H = forge.BASE_W, forge.BASE_H             # the base frame (shared/base_frame.py; ForgeLayout.PC_W / PC_H)

# ForgeLayout.kt lock constants (spec section 2; template x / y on the Steam frames calib/epic_seven_1.0.1053/main_*)
TITLE_X, UPGRADE_BUTTON_X, MISSION_WORD_X, CRAFTING_LABEL_X = 51, 18, 791, 233
LOCK_THRESHOLD, CRAFTING_TOL = 0.75, 4

# Android-only templates cut here (not by build_assets): name -> (calib frame, (x0, y0, x1, y1) on it after to_base).
# mission_word_wide: "Mission" on a 2400 x 1080 frame (1200 x 540: x 1023 = MISSION_WORD_X + r 232); the game draws
# frames 2400 px wide and wider softer than 16:9 ones, where mission_word scores 0.67 (this one 0.73 on 16:9 frames,
# which never lock: the lock uses the better of the two).
WIDE_CROPS = {'mission_word_wide': ('epic_seven_1.0.1053/main_exchange_fever_locked_2400x1080.png', (1023, 57, 1059, 71))}

# Layout group of each forge.py region (ForgeLayout.kt); WIDE = whole width when the frame is wider than PC_W
GROUP = {
    'TITLE_REGION': 'TL', 'CRAFTING_LABEL_REGION': 'C', 'UPGRADE_HEADER_REGION': 'WIDE', 'TAP_CLOSE_REGION': 'C',
    'STORAGE_TITLE_REGION': 'C', 'SELL_ALL_REGION': 'C', 'LEVELUP_TITLE_REGION': 'C', 'CRAFTING_TITLE_REGION': 'C',
    'REQUEST_TAB_REGION': 'C', 'REQUEST_FOOTER_REGION': 'C', 'CHALLENGE_TITLE_REGION': 'C', 'CHALLENGE_BTN_BAND': 'C',
    'CHALLENGE_BTN_TEXT': 'C',
    'FULL_BADGE_REGION': 'C', 'FEVER_TEXT_REGION': 'C', 'UPGRADE_BADGE_BOX': 'COL', 'RETRY_REGION': 'COL',
    'RESULT_TITLE_REGION': 'C', 'MISSION_CARD': 'R', 'STAMINA_REGION': 'C', 'PRICE_ROW_REGION': 'WIDE',
    'PANEL_REGION': 'WIDE', 'RETRY_ASK_REGION': 'C',
}
# x spans of the Upgrade panel read by forge.Vision.upgrades_left at call time: on a wide frame both are the locked
# panel span of ForgeLayout.UPGRADE_PANEL_X (COL + 18 .. R + 941, inside the frame), see apply_layout
PANEL_SPANS = ('UPGRADE_PANEL_X', 'UPGRADE_PANEL_INNER_X')
ORIG = {k: getattr(forge, k) for k in list(GROUP) + ['FEVER_GLOW_X', 'CHALLENGE_DOTS', 'MISSION_RING'] + list(PANEL_SPANS)}
# Vision._POPUPS holds the region tuples taken at import, so apply_layout rebuilds it from the shifted constants
ORIG_POPUPS = forge.Vision._POPUPS
POPUP_KEYS = tuple(next(k for k in GROUP if ORIG[k] is reg) for _, _, reg in ORIG_POPUPS)


def reg_set(key):
    """Absolute paths of the frames of calib_sets.json set `key` (calib/regressions), in the order listed there."""
    return [os.path.join(CALIB, REG, n) for n in SETS[key]]


def rec(series, step=1):
    """Absolute paths of the calib/regressions recording rec_<series> frames whose number (the index in the full
    recording, part of the name) is a multiple of `step`, in order (dropping frames later picks the same ones)."""
    paths = sorted(glob.glob(os.path.join(CALIB, REG, f'rec_{series}_*.png')))
    return [p for p in paths if int(os.path.basename(p).split('_')[2]) % step == 0]


def r6(x):
    return None if x is None else round(float(x), 6)


def md5(arr):
    return hashlib.md5(np.ascontiguousarray(arr).tobytes()).hexdigest()


def imread(path):
    return cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)


def sha256(path):
    with open(path, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()


# ---------------------------------------------------------------------------------------------------------- assets
def write_e7im(path, img):
    img = np.ascontiguousarray(img)
    h, w = img.shape[:2]
    c = 1 if img.ndim == 2 else img.shape[2]
    with open(path, 'wb') as f:
        f.write(b'E7IM' + struct.pack('<BBHHH', 1, c, w, h, 0) + img.astype(np.uint8).tobytes())


def cmd_assets(out_dir):
    os.makedirs(out_dir, exist_ok=True)
    src = os.path.join(FORGE_DIR, 'assets')
    manifest = {'generator': 'android/tools/export_forge.py assets', 'version': GENERATOR_VERSION,
                'opencv': cv2.__version__, 'files': {}}
    for n in list(forge.Vision.NAMES) + list(ANDROID_ONLY):
        path = os.path.join(src, n + '.png')
        img = imread(path)
        if img is None:
            raise FileNotFoundError(path)
        write_e7im(os.path.join(out_dir, n + '.img'), img)
        manifest['files'][n + '.img'] = {'w': img.shape[1], 'h': img.shape[0], 'c': 3, 'bgr_md5': md5(img),
                                         'source': f'idle-forge/assets/{n}.png', 'source_sha256': sha256(path)}
    for n, (rel, (x0, y0, x1, y1)) in WIDE_CROPS.items():
        path = os.path.join(CALIB, rel)
        full = imread(path)
        if full is None:
            raise FileNotFoundError(path)
        img = np.ascontiguousarray(to_base(full)[y0:y1, x0:x1])
        write_e7im(os.path.join(out_dir, n + '.img'), img)
        manifest['files'][n + '.img'] = {'w': img.shape[1], 'h': img.shape[0], 'c': 3, 'bgr_md5': md5(img),
                                         'source': f'build_assets.to_base(idle-forge/calib/{rel})[{y0}:{y1}, {x0}:{x1}]',
                                         'source_sha256': sha256(path)}
    path = os.path.join(src, DIGITS_NAME + '.png')
    img = imread(path)                              # 3 identical channels; load_digit_samples reads channel 1
    if img is None:
        raise FileNotFoundError(path)
    write_e7im(os.path.join(out_dir, DIGITS_NAME + '.img'), img)
    manifest['files'][DIGITS_NAME + '.img'] = {'w': img.shape[1], 'h': img.shape[0], 'c': 3, 'bgr_md5': md5(img),
                                               'source': f'idle-forge/assets/{DIGITS_NAME}.png',
                                               'source_sha256': sha256(path), 'digit_chars': forge.DIGIT_CHARS,
                                               'digit_w': forge.DIGIT_W, 'digit_rows': list(forge.DIGIT_ROWS)}
    with open(os.path.join(out_dir, 'manifest.json'), 'w', encoding='utf-8') as f:
        json.dump(manifest, f, indent=1)
    print(f'assets: {len(manifest["files"])} files -> {out_dir}')
    return len(manifest['files'])


# ---------------------------------------------------------------------------------------------------------- synthetic
def cmd_synthetic(out_file):
    os.makedirs(os.path.dirname(out_file), exist_ok=True)
    rng = np.random.default_rng(20261212)
    src = rng.integers(0, 256, (24, 40, 3), dtype=np.uint8)
    src[0, :8] = [[0, 0, 0], [255, 255, 255], [7, 7, 7], [0, 0, 1], [1, 0, 0], [255, 0, 0], [0, 255, 0], [10, 20, 30]]
    hsv = cv2.cvtColor(src, cv2.COLOR_BGR2HSV)
    doc = {'generator': 'android/tools/export_forge.py synthetic', 'version': GENERATOR_VERSION,
           'opencv': cv2.__version__,
           'hsv_s': {'w': 40, 'h': 24, 'src': src.ravel().tolist(), 's': hsv[..., 1].ravel().tolist()}}
    doc.update(digit_cases(rng))
    with open(out_file, 'w', encoding='utf-8') as f:
        json.dump(doc, f)
    print(f'synthetic: {2 + len(doc["storage_lines"])} cases -> {out_file}')


# storage lines: (text, frame width); the line is built from the digit samples at an 11 px pitch
STORAGE_LINES = (('85/380', PC_W), ('0/300', PC_W), ('300/300', PC_W), ('99/1000', PC_W), ('999/1280', PC_W), ('47/120', 1200),
                 ('9/96', 1201), ('12/', PC_W), ('1/2/3', PC_W), ('50/40', PC_W), ('', PC_W))
STORAGE_BG = 230                                    # light background: ink 25, under DIGIT_INK


def glyph_cells():
    """One clean ink cell per character: the first sample of each row of storage_digits.png, with every column outside
    the span that holds the centre column cleared (the 11-wide cells may carry slivers of the next character)."""
    sheet = imread(os.path.join(FORGE_DIR, 'assets', DIGITS_NAME + '.png'))[..., 1].astype(np.float32)
    h = forge.DIGIT_ROWS[1] - forge.DIGIT_ROWS[0]
    out = {}
    for i, ch in enumerate(forge.DIGIT_CHARS):
        cell = sheet[i * h:(i + 1) * h, :forge.DIGIT_W].copy()
        cols = (cell > forge.DIGIT_INK).any(axis=0)
        mid = forge.DIGIT_W // 2
        a = b = mid
        while a > 0 and cols[a - 1]:
            a -= 1
        while b < forge.DIGIT_W and cols[b]:
            b += 1
        cell[:, :a] = 0
        cell[:, b:] = 0
        out[ch] = cell
    return out


def storage_frame(text, W, cells):
    """A W x PC_H BGR frame of STORAGE_BG with the line drawn (green = 255 - ink) in the centre-group region."""
    x0, y0, x1, y1 = forge.STORAGE_COUNT_REGION
    ink = np.zeros((y1 - y0, x1 - x0), np.float32)
    x = 2
    for ch in text:
        r0, r1 = forge.DIGIT_ROWS
        ink[r0:r1, x:x + forge.DIGIT_W] = np.maximum(ink[r0:r1, x:x + forge.DIGIT_W], cells[ch])
        x += 11
    img = np.full((PC_H, W, 3), STORAGE_BG, np.uint8)
    off = (W - PC_W) // 2
    img[y0:y1, x0 + off:x1 + off, 1] = np.clip(np.round(255 - np.maximum(ink, 255 - STORAGE_BG)), 0, 255).astype(np.uint8)
    return img, off


def digit_cases(rng):
    """Gaussian kernel, one blurred window, one NCC and the storage lines (see STORAGE_LINES)."""
    h = forge.DIGIT_ROWS[1] - forge.DIGIT_ROWS[0]
    win = (rng.random((h, forge.DIGIT_W)) * 255).astype(np.float32)
    other = (rng.random((h, forge.DIGIT_W)) * 255).astype(np.float32)
    samples = forge.load_digit_samples()
    cells = glyph_cells()
    lines = []
    for text, W in STORAGE_LINES:
        img, off = storage_frame(text, W, cells)
        got = forge.read_storage_count(img, samples, off)
        want = None
        if '/' in text and text.count('/') == 1:
            n, cap = text.split('/')
            if n and cap and int(n) <= int(cap):
                want = (int(n), int(cap))
        if got != want:
            raise SystemExit(f'storage line {text!r} at W={W}: forge.read_storage_count gives {got}, meant {want}')
        x0, y0, x1, y1 = forge.STORAGE_COUNT_REGION
        lines.append({'text': text, 'w': W, 'bg': STORAGE_BG, 'x_off': off,
                      'g': img[y0:y1, x0 + off:x1 + off, 1].ravel().tolist(), 'count': list(got) if got else None})
    return {
        'gauss_kernel': [float(v) for v in cv2.getGaussianKernel(3, 0.8, ktype=cv2.CV_32F).ravel()],
        'digit_blur': {'w': forge.DIGIT_W, 'h': h, 'src': [float(v) for v in win.ravel()],
                       'out': [float(v) for v in forge._digit_blur(win).ravel()]},
        'digit_ncc': {'a': [float(v) for v in win.ravel()], 'b': [float(v) for v in other.ravel()],
                      'ncc': forge._ncc(forge._digit_blur(win), forge._digit_blur(other))},
        'storage_lines': lines,
    }


# ---------------------------------------------------------------------------------------------------------- expected
# price-arrow x positions for card_changed: inside 0..PC_W on every layout (ax 30 checks the left clamp)
PAIR_AX = (30, 120, 300, 500, 700, 900)


def apply_layout(W, tl, col, r):
    """Shift forge.py's constants like ForgeLayout.of(W, tl, col, r); a PC_W-wide frame keeps the PC values."""
    for k, v in ORIG.items():
        setattr(forge, k, v)
    forge.Vision._POPUPS = ORIG_POPUPS
    if W == PC_W:
        return
    off = {'TL': tl, 'COL': col, 'C': (W - PC_W) // 2, 'R': r}
    for k, g in GROUP.items():
        x0, y0, x1, y1 = ORIG[k]
        setattr(forge, k, (0, y0, W, y1) if g == 'WIDE' else (x0 + off[g], y0, x1 + off[g], y1))
    forge.FEVER_GLOW_X = tuple(x + off['C'] for x in ORIG['FEVER_GLOW_X'])
    forge.CHALLENGE_DOTS = tuple((x + off['C'], y) for x, y in ORIG['CHALLENGE_DOTS'])
    forge.MISSION_RING = tuple((q[0] + off['R'], q[1], q[2] + off['R'], q[3]) for q in ORIG['MISSION_RING'])
    inner0, inner1 = ORIG['UPGRADE_PANEL_INNER_X']
    span = (max(0, col + inner0), min(W, r + inner1))
    for k in PANEL_SPANS:
        setattr(forge, k, span)
    forge.Vision._POPUPS = tuple((n, t, getattr(forge, k)) for (n, t, _), k in zip(ORIG_POPUPS, POPUP_KEYS))


def lock(v, im):
    """ForgeVision.lock: ('locked', tl, col, r) / ('not_forge', ...) / ('unsupported', ...) plus the raw matches."""
    W = im.shape[1]
    if W == PC_W:
        return {'status': 'locked', 'tl': 0, 'col': 0, 'r': 0, 'c': 0}
    if W < PC_W:
        return {'status': 'unsupported'}
    m = {}
    for key, names, region in (('title', ('title',), (0, 0, int(W * 0.4), 60)),
                               ('upgrade_button', ('upgrade_button',), (0, 248, int(W * 0.3), 418)),
                               ('mission_word', ('mission_word', 'mission_word_wide'), (int(W * 0.6), 29, W, 100)),
                               ('crafting_label', ('crafting_label',), (0, 452, W, 498))):
        s, (x, y) = max((v.best(im, v.t[n], region) for n in names), key=lambda b: b[0])
        m[key] = {'score': r6(s), 'x': int(x), 'y': int(y)}
    out = {'matches': m, 'c': (W - PC_W) // 2}
    if min(e['score'] for e in m.values()) < LOCK_THRESHOLD:
        out['status'] = 'not_forge'
    elif abs(m['crafting_label']['x'] - CRAFTING_LABEL_X - out['c']) > CRAFTING_TOL:
        out['status'] = 'unsupported'
    else:
        out.update(status='locked', tl=m['title']['x'] - TITLE_X, col=m['upgrade_button']['x'] - UPGRADE_BUTTON_X,
                   r=m['mission_word']['x'] - MISSION_WORD_X)
    return out


def read_all(v, im):
    """Every forge.Vision answer the bot uses, on the current (shifted) constants."""
    def score(name, region):
        return r6(v.best(im, v.t[name], region)[0])
    s = v.screen(im)
    mean, sat, white = v.button_style(im)
    tc = v.tap_close_point(im)
    title = v._locate(im, 'title', forge.TITLE_REGION)
    return {
        'screen': s, 'popup': v.popup(im), 'tap_close': list(tc) if tc else None,
        'connection': bool(v.is_connection_error(im)),
        'forge_state': v.forge_state(im), 'title_score': r6(title[0]), 'title_bright': r6(title[1]),
        'storage_full': bool(v.storage_full(im)), 'fever_active': bool(v.fever_active(im)),
        'fever_ready': bool(v.fever_ready(im)), 'stamina': int(v.stamina(im)), 'tired': bool(v.artena_tired(im)),
        'badge': bool(v.upgrade_badge(im)), 'dots': int(v.challenge_dots(im)),
        'mission_glow': r6(v.mission_glow(im)), 'mission_claimable': bool(v.mission_claimable(im)),
        'sell_all_ready': bool(v.sell_all_ready(im)),
        'storage_count': (lambda n: list(n) if n else None)(
            forge.read_storage_count(im, v.digits, (im.shape[1] - PC_W) // 2)),
        'button_style': [r6(mean), r6(sat), int(white)], 'challenge_button': v.challenge_button(im),
        'price_arrows': [list(map(int, p)) for p in v.price_arrows(im)],
        'upgrades_left': v.upgrades_left(im), 'retry_confirm': v.retry_confirm(im),
        'scores': {
            'crafting_label': score('crafting_label', forge.CRAFTING_LABEL_REGION),
            'upgrade_header': score('upgrade_header', forge.UPGRADE_HEADER_REGION),
            'tap_close': score('tap_close', forge.TAP_CLOSE_REGION),
            'retry_button': score('retry_button', forge.RETRY_REGION),
            'full_badge': score('full_badge', forge.FULL_BADGE_REGION),
            'fever_100': score('fever_100', forge.FEVER_TEXT_REGION),
        },
    }


def cmd_expected(out_file):
    v = forge.Vision()
    for n in ANDROID_ONLY:
        v.t[n] = imread(os.path.join(FORGE_DIR, 'assets', n + '.png'))
    for n, (rel, (x0, y0, x1, y1)) in WIDE_CROPS.items():
        v.t[n] = np.ascontiguousarray(to_base(imread(os.path.join(CALIB, rel)))[y0:y1, x0:x1])
    frames = []
    phone = [p for p in reg_set('phone_expected') if os.path.isfile(p)]
    user = [p for p in reg_set('user') if os.path.isfile(p)]
    if not phone and not user:
        raise SystemExit(f'no calib frames under {CALIB}')
    session = None                                  # phone: the lock of the first main frame, used for every frame
    loaded = []
    for p in phone + user:
        full = imread(p)
        im = to_base(full)
        loaded.append((p, full, im))
        if p in phone:
            apply_layout(PC_W, 0, 0, 0)
            lk = lock(v, im)
            if session is None and lk['status'] == 'locked':
                session = lk
    for p, full, im in loaded:
        W = im.shape[1]
        apply_layout(PC_W, 0, 0, 0)
        lk = lock(v, im)
        if W == PC_W:
            used = {'tl': 0, 'col': 0, 'r': 0}
        else:
            if session is None:
                raise SystemExit("no phone frame locks (no forge main screen among the 'phone_expected' frames)")
            used = {k: session[k] for k in ('tl', 'col', 'r')}
        apply_layout(W, used['tl'], used['col'], used['r'])
        rel = os.path.relpath(p, FORGE_DIR).replace('\\', '/')
        frames.append({'file': rel, 'full_w': full.shape[1], 'full_h': full.shape[0], 'w': W, 'h': im.shape[0],
                       'md5_full': md5(full), 'md5': md5(im), 'lock': lk, 'layout': used, 'vision': read_all(v, im)})
        print(f'{rel}: {frames[-1]["vision"]["screen"]} lock={lk["status"]} used={used}')
    pairs = []                                      # change detectors (mission_changed / card_changed) on frame pairs
    for group in (phone, user):
        ims = [(p, im) for p, _, im in loaded if p in group]
        for (pa, a), (pb, b) in [(x, x) for x in ims[:1]] + list(zip(ims, ims[1:])):
            W = a.shape[1]
            used = {'tl': 0, 'col': 0, 'r': 0} if W == PC_W else {k: session[k] for k in ('tl', 'col', 'r')}
            apply_layout(W, used['tl'], used['col'], used['r'])

            def diff(region):
                return r6(float(np.abs(forge.small_gray(b, region) - forge.small_gray(a, region)).mean()))
            cards = []
            for ax in PAIR_AX:
                cards.append({'ax': ax, 'region': diff(forge.card_region(ax)),
                              'strips': [diff((max(0, ax + x0), y0, min(forge.BASE_W, ax + x1), y1))
                                         for x0, y0, x1, y1 in forge.CARD_STRIPS],
                              'changed': bool(forge.card_changed(a, b, ax))})
            pairs.append({'before': os.path.relpath(pa, FORGE_DIR).replace('\\', '/'),
                          'after': os.path.relpath(pb, FORGE_DIR).replace('\\', '/'), 'layout': used,
                          'mission_diff': diff(forge.MISSION_CARD), 'mission_changed': bool(forge.mission_changed(a, b)),
                          'small_gray_md5': md5(forge.small_gray(a, forge.MISSION_CARD).astype(np.uint8)),
                          'cards': cards})
    apply_layout(PC_W, 0, 0, 0)
    doc = {'generator': 'android/tools/export_forge.py expected', 'version': GENERATOR_VERSION,
           'opencv': cv2.__version__, 'personal': 'derived from idle-forge/calib (local only)', 'frames': frames,
           'pairs': pairs}
    os.makedirs(os.path.dirname(out_file), exist_ok=True)
    with open(out_file, 'w', encoding='utf-8') as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
    print(f'expected: {len(frames)} frames, {len(pairs)} pairs -> {out_file}')
    return len(frames)


# ---------------------------------------------------------------------------------------------------------- digits
def cmd_digits(out_file):
    samples = forge.load_digit_samples()
    sets = [rec('c'), rec('a'), reg_set('user'), rec('b', 8), reg_set('user_1280'), reg_set('challenge_1280'),
            reg_set('request_phone'),      # 2400x1080 shots, two with a 4-digit line (1080/1370)
            sorted(glob.glob(os.path.join(CALIB, NATIVE, '*.png')))]
    frames = []
    for paths in sets:
        for p in (p for p in paths if os.path.isfile(p)):
            full = imread(p)
            h, w = full.shape[:2]
            if w / h < PC_W / PC_H - 0.01:
                continue                            # 4:3 / 16:10 (bars top and bottom): :app crops, to_base stretches
            im = to_base(full)                      # like the PC tool (16:9 -> PC_W x PC_H, wider: height PC_H)
            off = (im.shape[1] - PC_W) // 2
            got = forge.read_storage_count(im, samples, off)
            frames.append({'file': os.path.relpath(p, FORGE_DIR).replace('\\', '/'), 'w': im.shape[1],
                           'resized': im is not full, 'md5': md5(im), 'count': list(got) if got else None})
    if not frames:
        raise SystemExit(f'no calib frames under {CALIB}')
    read = sum(1 for f in frames if f['count'])
    doc = {'generator': 'android/tools/export_forge.py digits', 'version': GENERATOR_VERSION,
           'opencv': cv2.__version__, 'personal': 'derived from idle-forge/calib (local only)', 'frames': frames}
    os.makedirs(os.path.dirname(out_file), exist_ok=True)
    with open(out_file, 'w', encoding='utf-8') as f:
        json.dump(doc, f, ensure_ascii=False, indent=0)
    print(f'digits: {len(frames)} frames ({read} read) -> {out_file}')
    return len(frames)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('command', choices=('assets', 'synthetic', 'expected', 'digits'))
    ap.add_argument('--out', help='output folder (assets) or file (synthetic, expected, digits)')
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding='utf-8')
    if a.command == 'assets':
        cmd_assets(a.out or DEFAULT_ASSETS)
    elif a.command == 'synthetic':
        cmd_synthetic(a.out or DEFAULT_SYNTHETIC)
    elif a.command == 'expected':
        cmd_expected(a.out or DEFAULT_EXPECTED)
    else:
        cmd_digits(a.out or DEFAULT_DIGITS)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
