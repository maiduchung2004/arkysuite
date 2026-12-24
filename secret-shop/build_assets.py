"""Tạo ảnh mẫu (template) trong assets/ từ ảnh chụp hiệu chỉnh trong calib/.

Ảnh trong calib/ là ảnh vùng client của game: calib/epic_seven_1.0.1053 chụp thẳng ở 960x540, 1280x720, 1440x810, 1600x900 và
1920x1080 (chưa chuẩn hoá); các ảnh cũ hơn đã được lưu ở khung chuẩn cũ 966x543. Mọi ảnh được thu về khung chuẩn
BASE_W x BASE_H (load_frame, INTER_AREA) trước khi cắt mẫu / đọc số, như bot làm với ảnh chụp.
Chạy lại script này nếu thay ảnh hiệu chỉnh:  python build_assets.py
"""
import os
import cv2
import numpy as np

from e7bot import BASE_H, BASE_W, find_resource_boxes

ROOT = os.path.dirname(os.path.abspath(__file__))
CALIB = os.path.join(ROOT, 'calib')
GAME_COMMON_CALIB = os.path.join(os.path.dirname(ROOT), 'calib', 'game_common', 'epic_seven_1.0.1053')
ASSETS = os.path.join(ROOT, 'assets')
NATIVE = 'epic_seven_1.0.1053'
NATIVE_SIZES = ('960x540', '1280x720', '1440x810', '1920x1080')

CALIB_TRUTH = {
    f'{NATIVE}/shop_top_fp_960x540.png': (210685606, 19342),
    f'{NATIVE}/shop_top_fp_covenant_960x540.png': (209799606, 19216),
    f'{NATIVE}/shop_top_covenant_sold_960x540.png': (210465606, 19288),
    f'{NATIVE}/shop_top_fp_covenant_sold_960x540.png': (209597606, 19216),
    f'{NATIVE}/shop_top_mystic_960x540.png': (210281606, 19264),
    f'{NATIVE}/shop_top_mystic_sold_960x540.png': (210001606, 19264),
    f'{NATIVE}/shop_top_stone5_960x540.png': (206554924, 19065),
    f'{NATIVE}/shop_top_covenant_sold_1600x900.png': (210465606, 19288),
    f'{NATIVE}/shop_top_after_refresh_1920x1080.png': (205452924, 18984),
}
LIVE_TRUTH = (210685606, 19342)
NATIVE_TRUTH = {f'{NATIVE}/{n}_{s}.png': (210685606, 19342) for n in ('shop_top_fp', 'shop_bottom') for s in NATIVE_SIZES}
NATIVE_HELD_OUT = '1440x810'
NATIVE_TRAIN = {n: v for n, v in NATIVE_TRUTH.items() if not n.endswith(f'_{NATIVE_HELD_OUT}.png')}


def to_base(img):
    """Thu ảnh về khung chuẩn như bot (INTER_AREA; ảnh rộng hơn 16:9 giữ tỉ lệ, cao BASE_H). Đúng cỡ rồi thì giữ nguyên."""
    h, w = img.shape[:2]
    if (w, h) == (BASE_W, BASE_H):
        return img
    size = (round(w * BASE_H / h), BASE_H) if w / h > BASE_W / BASE_H + 0.01 else (BASE_W, BASE_H)
    return cv2.resize(img, size, interpolation=cv2.INTER_AREA)


def simulate_window(src, W):
    """Ảnh gốc lớn `src` như khi cửa sổ game rộng W px (16:9) rồi bot chụp và thu về khung chuẩn (steam_window: thu nhỏ
    INTER_AREA, phóng to INTER_LINEAR)."""
    win = cv2.resize(src, (W, round(W * src.shape[0] / src.shape[1])), interpolation=cv2.INTER_AREA)
    return cv2.resize(win, (BASE_W, BASE_H), interpolation=cv2.INTER_AREA if W > BASE_W else cv2.INTER_LINEAR)


def load_frame(path):
    """Ảnh hiệu chỉnh (đường dẫn đầy đủ) đã thu về khung chuẩn, hoặc None nếu không đọc được."""
    img = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)
    return None if img is None else to_base(img)


def load(name):
    img = load_frame(os.path.join(CALIB, name))
    if img is None:
        raise FileNotFoundError(name)
    return img


def load_asset(name):
    return cv2.imdecode(np.fromfile(os.path.join(ASSETS, name), dtype=np.uint8), cv2.IMREAD_COLOR)


def save(name, img):
    cv2.imencode('.png', img)[1].tofile(os.path.join(ASSETS, name))
    print('saved', name, img.shape[1::-1])


def crop(img, x0, y0, x1, y1):
    return img[y0:y1, x0:x1].copy()


UI_ICONS = {'covenant': 'covenant_bookmark.png', 'mystic': 'mystic_medal.png', 'friendship': 'friendship_point.png',
            'skystone': 'skystone.png', 'gold': 'gold.png'}
ARB_UI_ICONS = {'leif': 'leif.png'}
ARB_ASSETS = os.path.join(os.path.dirname(ROOT), 'auto-repeat-battle', 'assets')
UI_SIZES = (16, 20, 24, 32, 40, 48)
PHONE_SIZES = (32, 40, 48, 60, 72)
PHONE_ICONS = os.path.join(os.path.dirname(ROOT), 'android', 'app', 'src', 'main', 'res', 'drawable-nodpi')


def ui_icon(src):
    img = cv2.imdecode(np.fromfile(os.path.join(CALIB, 'ui_icons', src), dtype=np.uint8), cv2.IMREAD_UNCHANGED)
    if img is None or img.ndim != 3 or img.shape[2] != 4:
        raise ValueError(f'{src}: cần ảnh PNG có nền trong suốt')
    ys, xs = np.nonzero(img[:, :, 3] > 8)
    premul = img[ys.min():ys.max() + 1, xs.min():xs.max() + 1].astype(np.float32)
    premul[:, :, :3] *= premul[:, :, 3:] / 255
    return premul


def save_ui_icon(premul, height, path):
    h, w = premul.shape[:2]
    small = cv2.resize(premul, (max(1, round(w * height / h)), height), interpolation=cv2.INTER_AREA)
    alpha = small[:, :, 3:]
    small[:, :, :3] = np.where(alpha > 0, small[:, :, :3] * 255 / np.maximum(alpha, 1e-6), 0)
    cv2.imencode('.png', np.clip(small, 0, 255).astype(np.uint8))[1].tofile(path)


def build_ui_icons(icons=UI_ICONS, assets=None):
    """Icon tài nguyên cho giao diện (calib/ui_icons, PNG nền trong suốt): cắt sát phần có hình, thu nhỏ sẵn ra
    assets/ui/<tên>_<cỡ>.png (cao đúng <cỡ>, rộng theo tỉ lệ: không đệm khoảng trong suốt hai bên, nên chữ đứng sau icon
    luôn cách đều) để giao diện khỏi phải xử lý ảnh lúc chạy."""
    out = os.path.join(assets or ASSETS, 'ui')
    os.makedirs(out, exist_ok=True)
    for name, src in icons.items():
        premul = ui_icon(src)
        for size in UI_SIZES:
            save_ui_icon(premul, size, os.path.join(out, f'{name}_{size}.png'))
        print('saved ui icon', name, UI_SIZES)


def build_phone_icons(folder=PHONE_ICONS):
    for name, src in {**UI_ICONS, **ARB_UI_ICONS}.items():
        premul = ui_icon(src)
        for size in PHONE_SIZES:
            save_ui_icon(premul, size, os.path.join(folder, f'ic_item_{name}_{size}.png'))
    print('saved phone icons', PHONE_SIZES)


def build_all_ui_icons():
    build_ui_icons()
    build_ui_icons(ARB_UI_ICONS, ARB_ASSETS)
    build_phone_icons()


def main():
    build_ui_icons()

    top = load(f'{NATIVE}/shop_top_fp_960x540.png')

    save('covenant.png', crop(load(f'{NATIVE}/shop_top_fp_covenant_960x540.png'), 421, 403, 478, 460))
    save('mystic.png', crop(load(f'{NATIVE}/shop_top_mystic_960x540.png'), 421, 185, 478, 242))
    save('friendship.png', crop(top, 421, 185, 478, 242))

    save('screen_shop.png', crop(top, 139, 479, 265, 511))
    save('popup_buy.png', crop(load(f'{NATIVE}/popup_buy_friendship_960x540.png'), 345, 167, 617, 193))
    save('popup_refresh.png', crop(load(f'{NATIVE}/popup_refresh_960x540.png'), 395, 230, 565, 256))
    save('conn_retry.png', crop(load(os.path.join(GAME_COMMON_CALIB, 'connection_error_retry_960x540.png')),
                                437, 322, 523, 364))

    save('coin.png', crop(top, 803, 180, 827, 204))

    save('res_gold.png', crop(top, 516, 18, 534, 36))
    save('res_stone.png', crop(top, 642, 18, 659, 37))

    from ocr import build_samples
    gold_icon, stone_icon = load_asset('res_gold.png'), load_asset('res_stone.png')
    widths = sorted(set(range(600, 1801, 60)) | {BASE_W})
    items = []
    for n, v in CALIB_TRUTH.items():
        img = load(n)
        boxes = find_resource_boxes(img, gold_icon, stone_icon)
        if boxes[0] is None:
            raise RuntimeError(f'{n}: không tìm thấy icon vàng / Skystone')
        items.append((img, v, boxes))
    X, Y = build_samples(items, widths)
    live = []
    for n, v in NATIVE_TRAIN.items():
        img = load(n)
        live.append((img, v, find_resource_boxes(img, gold_icon, stone_icon)))
    held_w = int(NATIVE_HELD_OUT.split('x')[0])
    for n in ('shop_top_fp', 'shop_bottom', 'shop_top_after_refresh'):
        src = cv2.imdecode(np.fromfile(os.path.join(CALIB, NATIVE, f'{n}_1920x1080.png'), dtype=np.uint8),
                           cv2.IMREAD_COLOR)
        truth_v = CALIB_TRUTH.get(f'{NATIVE}/{n}_1920x1080.png') or NATIVE_TRUTH[f'{NATIVE}/{n}_1920x1080.png']
        for W in (w for w in widths if w != held_w):
            img = simulate_window(src, W)
            live.append((img, truth_v, find_resource_boxes(img, gold_icon, stone_icon)))
    Xl, Yl = build_samples(live, [BASE_W])
    X, Y = np.vstack([X, Xl]), np.concatenate([Y, Yl])
    missing = sorted(set(range(10)) - set(Y.tolist()))
    if missing:
        raise RuntimeError(f'thiếu mẫu chữ số {missing}')
    np.savez_compressed(os.path.join(ASSETS, 'digits.npz'), X=X, Y=Y)
    print('saved digits.npz', len(Y), 'samples')
    build_glyph_assets()


GLYPH_LIVE = {
    **CALIB_TRUTH,
    f'{NATIVE}/shop_top_fp_1280x720.png': (210685606, 19342),
    f'{NATIVE}/shop_top_stone5_1280x720.png': (206554924, 19065),
    f'{NATIVE}/shop_top_covenant_sold_1280x720.png': (210465606, 19288),
    f'{NATIVE}/shop_top_fp_covenant_1280x720.png': (209799606, 19216),
    f'{NATIVE}/shop_top_fp_1920x1080.png': (210685606, 19342),
    f'{NATIVE}/shop_top_stone5_1920x1080.png': (206554924, 19065),
    f'{NATIVE}/shop_top_covenant_sold_1920x1080.png': (210465606, 19288),
    f'{NATIVE}/shop_top_covenant_sold_1600x900.png': (210465606, 19288),
    f'{NATIVE}/shop_top_covenant_sold_1440x810.png': (210465606, 19288),
    f'{NATIVE}/shop_top_1600x900.png': (8364924, 3955),
    f'{NATIVE}/shop_top_mystic_1600x900.png': (210281606, 19264),
    'regressions/gold_170080100.png': (170080100, 23811),
}
GLYPH_WIDTHS = (None, 1024, 1280, 1366, 1600, 1920)


def build_glyph_assets():
    """Ảnh mẫu nguyên chữ số cho bộ đọc thứ hai (ocr.GlyphReader) -> assets/glyphs.npz."""
    from ocr import build_glyphs
    gold_icon, stone_icon = load_asset('res_gold.png'), load_asset('res_stone.png')
    items = []
    for n, v in GLYPH_LIVE.items():
        img = load(n)
        items.append((img, v, find_resource_boxes(img, gold_icon, stone_icon)))
    for n, v in NATIVE_TRAIN.items():
        img = load(n)
        items.append((img, v, find_resource_boxes(img, gold_icon, stone_icon), (None,)))
    digits, sizes, pixels = build_glyphs(items, GLYPH_WIDTHS)
    missing = sorted(set(range(10)) - set(digits.tolist()))
    if missing:
        raise RuntimeError(f'thiếu mẫu chữ số {missing}')
    np.savez_compressed(os.path.join(ASSETS, 'glyphs.npz'), digits=digits, sizes=sizes, pixels=pixels)
    print('saved glyphs.npz', len(digits), 'templates')


if __name__ == '__main__':
    import sys
    {'ui': build_all_ui_icons, 'glyphs': build_glyph_assets}.get(' '.join(sys.argv[1:]), main)()
