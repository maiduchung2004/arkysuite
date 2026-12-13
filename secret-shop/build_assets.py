"""Tạo ảnh mẫu (template) trong assets/ từ ảnh chụp hiệu chỉnh trong calib/.

Ảnh trong calib/ là ảnh vùng client của game: calib/native_20261212 chụp thẳng ở 960x540, 1280x720, 1440x810 và
1920x1080 (chưa chuẩn hoá); các ảnh cũ hơn đã được lưu ở khung chuẩn cũ 966x543. Mọi ảnh được thu về khung chuẩn
BASE_W x BASE_H (load_frame, INTER_AREA) trước khi cắt mẫu / đọc số, như bot làm với ảnh chụp.
Chạy lại script này nếu thay ảnh hiệu chỉnh:  python build_assets.py
"""
import os
import cv2
import numpy as np

from e7bot import BASE_H, BASE_W, find_resource_boxes   # e7bot (qua i18n) thêm shared/ vào sys.path

ROOT = os.path.dirname(os.path.abspath(__file__))
CALIB = os.path.join(ROOT, 'calib')
ASSETS = os.path.join(ROOT, 'assets')
NATIVE = 'native_20261212'                    # ảnh chụp gốc ở 4 cỡ cửa sổ (Steam, 12/12/2026)
NATIVE_SIZES = ('960x540', '1280x720', '1440x810', '1920x1080')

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
# Ảnh chụp gốc 12/12: danh sách ở đầu (shop_top, Friendship Points ở dòng 2) và ở cuối (shop_bottom), cùng số tài nguyên
NATIVE_TRUTH = {f'{NATIVE}/{n}_{s}.png': (206112730, 19065) for n in ('shop_top', 'shop_bottom') for s in NATIVE_SIZES}
# Cỡ 1440x810 không đưa vào mẫu chữ số (digits.npz, glyphs.npz): check_vision.py dùng nó để đo bộ đọc trên ảnh gốc chưa
# học; các cỡ còn lại là ảnh đã học, check_vision chỉ báo riêng.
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

    # Ảnh gốc 960x540 (đúng khung chuẩn, không phải thu nhỏ) cho mọi mẫu có trên đó. Toạ độ cắt = chỗ mẫu cũ (966x543)
    # khớp trên ảnh này, cùng cỡ mẫu cũ, nên các khoảng cách tính từ mẫu (COIN_TO_BUY, BUY_BTN_DY, +22 / -5 / +19 của
    # vùng số) giữ đúng nghĩa.
    top = load(f'{NATIVE}/shop_top_960x540.png')

    # Icon vật phẩm (phần bên trong khung icon, gồm cả số lượng 5 / 50): x = ICON_X, đỉnh = đồng vàng cùng dòng + 5.
    # Covenant / Mystic không có trong lượt hàng 12/12: cắt từ ảnh cũ 966x543 thu về 960x540 (INTER_AREA, thu nhỏ lần
    # hai), đồng vàng dòng 1 / dòng 2 ở y 71 / 180 trên ảnh đó.
    save('covenant.png', crop(load('shop_covenant.png'), 421, 76, 478, 133))
    save('mystic.png', crop(load('shop_mystic.png'), 421, 185, 478, 242))
    save('friendship.png', crop(top, 421, 185, 478, 242))                             # dòng 2, đồng vàng y=180

    # Nhận diện màn hình
    save('screen_shop.png', crop(top, 139, 479, 265, 511))                             # chữ "Refresh"
    save('popup_buy.png', crop(load(f'{NATIVE}/popup_buy_960x540.png'), 345, 167, 617, 193))  # "Would you like to purchase..."
    save('popup_refresh.png', crop(load(f'{NATIVE}/popup_refresh_960x540.png'), 395, 230, 565, 256))  # "Use Skystone to refresh?"
    # dải mất kết nối sau khi game tự thử lại không được: "Tap to retry" + mũi tên (30/11). Chỉ có ảnh cũ 966x543: thu
    # về 960x540 (INTER_AREA) rồi cắt
    save('conn_retry.png', crop(load('steam_scaled_960x540/connection_error_retry_960x540.png'), 437, 322, 523, 364))

    # Icon đồng vàng ở cột giá (dùng để biết danh sách đang ở đầu hay cuối): dòng 2
    save('coin.png', crop(top, 803, 180, 827, 204))

    # Icon vàng / Skystone trên thanh tài nguyên (để định vị số, vì thanh này dịch chuyển)
    save('res_gold.png', crop(top, 516, 18, 534, 36))
    save('res_stone.png', crop(top, 642, 18, 659, 37))

    # Mẫu chữ số cho bộ đọc k-NN của thanh tài nguyên (nhiều kích thước cửa sổ mô phỏng)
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
    # Thêm mẫu từ ảnh chụp thật ở cửa sổ nhỏ (901px): game vẽ chữ theo kích thước cửa sổ nên nét chữ khác
    # ảnh mô phỏng ở trên (calib/live_20261114b giữ riêng để kiểm tra trong check_vision.py)
    live = []
    for n in sorted(os.listdir(os.path.join(CALIB, 'live_20261114'))):
        img = load(os.path.join('live_20261114', n))
        live.append((img, LIVE_TRUTH, find_resource_boxes(img, gold_icon, stone_icon)))
    # ... và ảnh chụp gốc 12/12 (trừ cỡ giữ riêng NATIVE_HELD_OUT), thu về khung chuẩn như bot chụp (dùng nguyên ảnh,
    # không qua simulate_width)
    for n, v in NATIVE_TRAIN.items():
        img = load(n)
        live.append((img, v, find_resource_boxes(img, gold_icon, stone_icon)))
    # ... và cửa sổ các cỡ mô phỏng từ ảnh gốc 1920x1080 (nét chữ thật, chỉ một lần thu nhỏ về khung chuẩn như bot; ảnh
    # cũ 966x543 thu về khung chuẩn bị mờ thêm một lần nên nét số "1" mảnh có lúc tối dưới ngưỡng). Bỏ đúng chiều rộng
    # của cỡ giữ riêng để check_vision đo cỡ đó trên ảnh chưa học.
    held_w = int(NATIVE_HELD_OUT.split('x')[0])
    for n in ('shop_top', 'shop_bottom'):
        src = cv2.imdecode(np.fromfile(os.path.join(CALIB, NATIVE, f'{n}_1920x1080.png'), dtype=np.uint8),
                           cv2.IMREAD_COLOR)
        for W in (w for w in widths if w != held_w):
            img = simulate_window(src, W)
            live.append((img, NATIVE_TRUTH[f'{NATIVE}/{n}_1920x1080.png'], find_resource_boxes(img, gold_icon, stone_icon)))
    Xl, Yl = build_samples(live, [BASE_W])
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
# None = ảnh gốc (đã thu về khung chuẩn); còn lại: mô phỏng các cỡ cửa sổ. Cỡ bằng khung chuẩn chính là None nên không
# ghi lại; thay bằng 1366 (màn hình laptop hay gặp, giữa 1280 và 1600).
GLYPH_WIDTHS = (None, 1024, 1280, 1366, 1600, 1920)


def build_glyph_assets():
    """Ảnh mẫu nguyên chữ số cho bộ đọc thứ hai (ocr.GlyphReader) -> assets/glyphs.npz."""
    from ocr import build_glyphs
    gold_icon, stone_icon = load_asset('res_gold.png'), load_asset('res_stone.png')
    items = []
    for n, v in GLYPH_LIVE.items():
        img = load(n)
        items.append((img, v, find_resource_boxes(img, gold_icon, stone_icon)))
    # ảnh chụp gốc 12/12 (trừ cỡ giữ riêng): chỉ dùng đúng ảnh đã thu về khung chuẩn, không mô phỏng thêm cỡ khác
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
    # 'python build_assets.py ui': chỉ làm icon giao diện; 'glyphs': chỉ làm ảnh mẫu chữ số cho bộ đọc thứ hai
    {'ui': build_ui_icons, 'glyphs': build_glyph_assets}.get(' '.join(sys.argv[1:]), main)()
