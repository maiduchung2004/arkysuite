"""Kiểm tra nhận diện offline trên ảnh trong calib/ (không cần mở game):
  - đọc số vàng / Skystone: không được đọc sai lần nào, phần lớn phải đọc được;
  - phát hiện chuyển động: nền trôi = "đứng yên", danh sách cuộn / đổi = "thay đổi".
Chạy:  .venv\\Scripts\\python.exe check_vision.py
"""
import glob
import itertools
import os
import sys

import numpy as np

import e7bot

CALIB = os.path.join(e7bot.ROOT, 'calib')
TRUTH = {
    'shop_1.png': (138489818, 20568),
    'shop_fp_sold.png': (138471818, 20568),
    'shop_mystic.png': (138471818, 20562),
    'shop_mystic_sold.png': (138191818, 20562),
    'shop_covenant.png': (138191818, 20541),
    'shop_covenant_sold.png': (138007818, 20541),
    'live_1090.png': (143902235, 20566),
}
# Nền shop mới có vệt sáng trôi (14/11/2026): f*.png = 12 giây ở cuối danh sách, top_*.png = đầu danh sách
LIVE = os.path.join(CALIB, 'live_20261114')
LIVE_TRUTH = (169820513, 24761)
LIVE_B = os.path.join(CALIB, 'live_20261114b')   # cùng ngày, ánh nền khác (OCR Windows từng không đọc được)
LIVE_B_TRUTH = (169820513, 24743)
# Vật phẩm mục tiêu có trên từng ảnh: {key: còn_hàng}; ảnh không liệt kê ở đây = không có mục tiêu nào
ITEMS_SEEN = {
    'shop_covenant.png': {'covenant': True},
    'shop_covenant_sold.png': {'covenant': False},
    'shop_mystic.png': {'mystic': True},
    'shop_mystic_sold.png': {'mystic': False},
    'shop_fp_sold.png': {'friendship': False},
    'shop_friendship.png': {'friendship': True},
    'top_141611.png': {'friendship': True},
    'top_142239.png': {'friendship': True},
    'top_live0.png': {'friendship': True},
    **{f'b{i:03d}.png': {'friendship': True} for i in range(8, 40, 4)},   # live_20261114b: từ b008 ở đầu danh sách
}
POPUP_ITEM = {'popup_buy.png': 'friendship'}     # popup Mua đang hiện vật phẩm nào


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    v = e7bot.Vision()
    bot = e7bot.ShopBot(e7bot.GameWindow(), e7bot.Limits(), {})
    ok = True

    cases = [(os.path.join(CALIB, n), t) for n, t in TRUTH.items()]
    cases += [(f, LIVE_TRUTH) for f in sorted(glob.glob(os.path.join(LIVE, '*.png')))]
    cases += [(f, LIVE_B_TRUTH) for f in sorted(glob.glob(os.path.join(LIVE_B, '*.png')))]
    counts = {'đúng': 0, 'không đọc được': 0, 'SAI': 0}
    for path, truth in cases:
        img = e7bot.imread(path)
        for got, want in zip(v.read_resources(img), truth):
            key = 'đúng' if got == want else ('không đọc được' if got is None else 'SAI')
            counts[key] += 1
            if key == 'SAI':
                print(f'  SAI: {os.path.basename(path)} đọc {got:,}, đúng là {want:,}')
    total = sum(counts.values())
    print(f'Đọc số ({total} lần): {counts}')
    if counts['SAI'] or counts['đúng'] < 0.7 * total:
        ok = False

    shops = sorted(glob.glob(os.path.join(CALIB, 'shop_*.png')) + glob.glob(os.path.join(LIVE, '*.png'))
                   + glob.glob(os.path.join(LIVE_B, '*.png')))
    item_errors = 0
    for path in shops:
        img = e7bot.imread(path)
        want = ITEMS_SEEN.get(os.path.basename(path), {})
        got = {}
        for key in e7bot.ITEMS:
            hits = v.find_item(img, key)
            if hits:
                got[key] = bool(hits[0][2]) if len(hits) == 1 else None
        if got != want:
            item_errors += 1
            print(f'  SAI vật phẩm: {os.path.basename(path)} thấy {got}, cần {want}')
    for name, key in POPUP_ITEM.items():
        img = e7bot.imread(os.path.join(CALIB, name))
        for k in e7bot.ITEMS:
            if (v.popup_item_score(img, k) >= e7bot.POPUP_ITEM_THRESHOLD) != (k == key):
                item_errors += 1
                print(f'  SAI popup: {name} điểm {k} = {v.popup_item_score(img, k):.2f}')
    print(f'Nhận diện vật phẩm ({len(shops)} ảnh shop + {len(POPUP_ITEM)} popup): {item_errors} lỗi')
    if item_errors:
        ok = False

    bottoms = [bot._small(e7bot.imread(f)) for f in sorted(glob.glob(os.path.join(LIVE, 'f*.png')))]
    top = e7bot.imread(os.path.join(LIVE, 'top_live0.png'))
    drift = max(np.abs(a - b).mean() for a, b in itertools.combinations(bottoms, 2))
    moved = e7bot.imread(sorted(glob.glob(os.path.join(LIVE, 'f*.png')))[0])
    shifted = moved.copy()
    shifted[50:, 330:] = np.roll(moved[50:, 330:], 2, axis=0)      # danh sách lệch 2px
    shift_diff = np.abs(bot._small(shifted) - bot._small(moved)).mean()
    list_diff = np.abs(bot._small(top) - bot._small(moved)).mean()
    still = e7bot.STILL_DIFF
    print(f'Chuyển động: nền trôi 12s = {drift:.2f} (cần < {still}) | lệch 2px = {shift_diff:.2f} (cần > 5) | '
          f'đầu vs cuối danh sách = {list_diff:.2f} (cần > 5)')
    if not (drift < still and shift_diff > 5 and list_diff > 5):
        ok = False

    print('KẾT QUẢ:', 'ĐẠT' if ok else 'KHÔNG ĐẠT')
    return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(main())
