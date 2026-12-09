"""Tạo ảnh mẫu (template) trong assets/ từ ảnh chụp hiệu chỉnh trong calib/.

Mọi ảnh trong calib/ là ảnh vùng client của game ở kích thước chuẩn 966x543.
Chạy lại script này nếu thay ảnh hiệu chỉnh:  python build_assets.py
"""
import os
import cv2
import numpy as np

ROOT = os.path.dirname(os.path.abspath(__file__))
CALIB = os.path.join(ROOT, 'calib')
ASSETS = os.path.join(ROOT, 'assets')

# Số vàng / Skystone thật trên ảnh hiệu chỉnh (check_vision.py dùng lại để kiểm tra bộ đọc)
CALIB_TRUTH = {
    'shop_1.png': (138489818, 20568),
    'shop_fp_sold.png': (138471818, 20568),
    'shop_mystic.png': (138471818, 20562),
    'shop_mystic_sold.png': (138191818, 20562),
    'shop_covenant.png': (138191818, 20541),
    'shop_covenant_sold.png': (138007818, 20541),
    'live_1090.png': (143902235, 20566),      # ảnh chụp thật ở cửa sổ 1090x613
}
LIVE_TRUTH = (169820513, 24761)               # calib/live_20261114 (cửa sổ 901px)


def load(name):
    img = cv2.imdecode(np.fromfile(os.path.join(CALIB, name), dtype=np.uint8), cv2.IMREAD_COLOR)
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
UI_SIZES = (16, 20, 24, 28, 32, 40, 48)     # cỡ hiển thị ở 100% / 125% / 150% / 200% (giao diện chọn cỡ gần nhất)


def build_ui_icons():
    """Icon tài nguyên cho giao diện (calib/ui_icons, PNG nền trong suốt): cắt sát phần có hình, thu nhỏ sẵn ra
    assets/ui/<tên>_<cỡ>.png (cao đúng <cỡ>, rộng theo tỉ lệ: không đệm khoảng trong suốt hai bên, nên chữ đứng sau icon
    luôn cách đều) để giao diện khỏi phải xử lý ảnh lúc chạy."""
    out = os.path.join(ASSETS, 'ui')
    os.makedirs(out, exist_ok=True)
    for name, src in UI_ICONS.items():
        img = cv2.imdecode(np.fromfile(os.path.join(CALIB, 'ui_icons', src), dtype=np.uint8), cv2.IMREAD_UNCHANGED)
        if img is None or img.ndim != 3 or img.shape[2] != 4:
            raise ValueError(f'{src}: cần ảnh PNG có nền trong suốt')
        ys, xs = np.nonzero(img[:, :, 3] > 8)
        img = img[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
        h, w = img.shape[:2]
        # thu nhỏ trên ảnh nhân sẵn độ trong suốt để viền không bị quầng tối / sáng
        premul = img.astype(np.float32)
        premul[:, :, :3] *= premul[:, :, 3:] / 255
        for size in UI_SIZES:
            small = cv2.resize(premul, (max(1, round(w * size / h)), size), interpolation=cv2.INTER_AREA)
            alpha = small[:, :, 3:]
            small[:, :, :3] = np.where(alpha > 0, small[:, :, :3] * 255 / np.maximum(alpha, 1e-6), 0)
            cv2.imencode('.png', np.clip(small, 0, 255).astype(np.uint8))[1].tofile(
                os.path.join(out, f'{name}_{size}.png'))
        print('saved ui icon', name, UI_SIZES)


def main():
    build_ui_icons()

    # Icon vật phẩm (phần bên trong khung icon, gồm cả số lượng 5 / 50)
    save('covenant.png', crop(load('shop_covenant.png'), 424, 77, 481, 134))
    save('mystic.png', crop(load('shop_mystic.png'), 424, 185, 481, 242))
    save('friendship.png', crop(load('shop_friendship.png'), 424, 77, 481, 134))

    # Nhận diện màn hình
    save('screen_shop.png', crop(load('shop_covenant.png'), 140, 482, 266, 514))      # chữ "Refresh"
    save('popup_buy.png', crop(load('popup_buy.png'), 348, 168, 620, 194))            # "Would you like to purchase..."
    save('popup_refresh.png', crop(load('popup_refresh.png'), 398, 231, 568, 257))    # "Use Skystone to refresh?"
    # dải mất kết nối sau khi game tự thử lại không được: "Tap to retry" + mũi tên (30/11)
    save('conn_retry.png', crop(load('live_20261130_conn/connection_error_retry.png'), 440, 324, 526, 366))

    # Icon đồng vàng ở cột giá (dùng để biết danh sách đang ở đầu hay cuối)
    save('coin.png', crop(load('shop_covenant.png'), 808, 181, 832, 205))

    # Icon vàng / Skystone trên thanh tài nguyên (để định vị số, vì thanh này dịch chuyển)
    save('res_gold.png', crop(load('shop_covenant.png'), 481, 18, 499, 36))
    save('res_stone.png', crop(load('shop_covenant.png'), 607, 18, 624, 37))

    # Mẫu chữ số cho bộ đọc k-NN của thanh tài nguyên (nhiều kích thước cửa sổ mô phỏng)
    from e7bot import find_resource_boxes
    from ocr import build_samples
    gold_icon, stone_icon = load_asset('res_gold.png'), load_asset('res_stone.png')
    widths = list(range(600, 1801, 60)) + [966]
    items = []
    for n, v in CALIB_TRUTH.items():
        img = load(n)
        boxes = find_resource_boxes(img, gold_icon, stone_icon)
        if boxes[0] is None:
            raise RuntimeError(f'{n}: không tìm thấy icon vàng / Skystone')
        items.append((img, v, boxes))
    X, Y = build_samples(items, widths)
    # Thêm mẫu từ ảnh chụp thật ở cửa sổ nhỏ (901px): game vẽ chữ theo kích thước cửa sổ nên nét chữ khác
    # ảnh mô phỏng ở trên (calib/live_20261114b giữ riêng để kiểm tra trong check_vision.py)
    live = []
    for n in sorted(os.listdir(os.path.join(CALIB, 'live_20261114'))):
        img = load(os.path.join('live_20261114', n))
        live.append((img, LIVE_TRUTH, find_resource_boxes(img, gold_icon, stone_icon)))
    Xl, Yl = build_samples(live, [img.shape[1]])
    X, Y = np.vstack([X, Xl]), np.concatenate([Y, Yl])
    missing = sorted(set(range(10)) - set(Y.tolist()))
    if missing:
        raise RuntimeError(f'thiếu mẫu chữ số {missing}')
    np.savez_compressed(os.path.join(ASSETS, 'digits.npz'), X=X, Y=Y)
    print('saved digits.npz', len(Y), 'samples')
    build_glyph_assets()


# Ảnh chụp thật ở nhiều cỡ cửa sổ (game vẽ chữ theo cỡ cửa sổ) và số vàng / Skystone trên ảnh
GLYPH_LIVE = {
    **{n: CALIB_TRUTH[n] for n in ('shop_1.png', 'shop_covenant.png', 'shop_covenant_sold.png',
                                   'shop_mystic_sold.png', 'live_1090.png')},       # live_1090: 1090 px
    'live_20261114/f000_00.02.png': LIVE_TRUTH,                                      # 901 px
    'live_20261115_960/skystone_24414.png': (172656100, 24414),                      # 960 px
    'live_20261115_1280/gold_141930375_partial.png': (141930375, 21169),             # 1159 px
    'live_20261115_1280/gold_170080100.png': (170080100, 23811),                     # 1280 px
}
# Ảnh chụp thật ở cửa sổ 1024px (17/11), đủ chữ số 0-9, cho bộ đọc 2 (glyphs.npz). Không thêm vào k-NN: đo trên 2,168
# lần đọc, thêm vào k-NN làm k-NN đọc được ít đi 2 lần, cả hai bộ cùng đọc được 2,125 so với 2,127 khi chỉ thêm vào bộ 2.
LIVE_1024 = {
    'live_20261117_1024/gold_137542415_sky_20714.png': (137542415, 20714),
    'live_20261117_1024/gold_135974415_sky_20561.png': (135974415, 20561),
    'live_20261117_1024/gold_133068415_sky_20093.png': (133068415, 20093),
}
GLYPH_LIVE.update(LIVE_1024)
GLYPH_WIDTHS = (None, 960, 1024, 1280, 1600, 1920)     # None = ảnh gốc; còn lại: mô phỏng các cỡ cửa sổ của tool


def build_glyph_assets():
    """Ảnh mẫu nguyên chữ số cho bộ đọc thứ hai (ocr.GlyphReader) -> assets/glyphs.npz."""
    from e7bot import find_resource_boxes
    from ocr import build_glyphs
    gold_icon, stone_icon = load_asset('res_gold.png'), load_asset('res_stone.png')
    items = []
    for n, v in GLYPH_LIVE.items():
        img = load(n)
        items.append((img, v, find_resource_boxes(img, gold_icon, stone_icon)))
    digits, sizes, pixels = build_glyphs(items, GLYPH_WIDTHS)
    missing = sorted(set(range(10)) - set(digits.tolist()))
    if missing:
        raise RuntimeError(f'thiếu mẫu chữ số {missing}')
    np.savez_compressed(os.path.join(ASSETS, 'glyphs.npz'), digits=digits, sizes=sizes, pixels=pixels)
    print('saved glyphs.npz', len(digits), 'templates')


if __name__ == '__main__':
    import sys
    # 'python build_assets.py ui': chỉ làm icon giao diện; 'glyphs': chỉ làm ảnh mẫu chữ số cho bộ đọc thứ hai
    {'ui': build_ui_icons, 'glyphs': build_glyph_assets}.get(' '.join(sys.argv[1:]), main)()
