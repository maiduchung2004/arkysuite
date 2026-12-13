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
# số thật trên ảnh (một chỗ duy nhất) và cách thu ảnh calib về khung chuẩn như bot chụp
from build_assets import (CALIB_TRUTH as TRUTH, LIVE_TRUTH, NATIVE, NATIVE_SIZES, NATIVE_TRAIN, NATIVE_TRUTH,
                          load_frame)

CALIB = os.path.join(e7bot.ROOT, 'calib')
# Nền shop mới có vệt sáng trôi (14/11/2026): f*.png = 12 giây ở cuối danh sách, top_*.png = đầu danh sách
LIVE = os.path.join(CALIB, 'live_20261114')
LIVE_B = os.path.join(CALIB, 'live_20261114b')   # cùng ngày, ánh nền khác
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
    **{f'shop_top_{s}.png': {'friendship': True} for s in NATIVE_SIZES},
}
POPUP_ITEM = {'popup_buy.png': 'friendship',      # popup Mua đang hiện vật phẩm nào
              **{f'{NATIVE}/popup_buy_{s}.png': 'friendship' for s in NATIVE_SIZES}}


def read_counts(v, cases):
    """Đếm số lần đọc đúng / không đọc được / SAI trên các ảnh (đường dẫn, (vàng, Skystone))."""
    counts = {'đúng': 0, 'không đọc được': 0, 'SAI': 0}
    for path, truth in cases:
        for got, want in zip(v.read_resources(load_frame(path)), truth):
            key = 'đúng' if got == want else ('không đọc được' if got is None else 'SAI')
            counts[key] += 1
            if key == 'SAI':
                print(f'  SAI: {os.path.basename(path)} đọc {got:,}, đúng là {want:,}')
    return counts


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    v = e7bot.Vision()
    bot = e7bot.ShopBot(e7bot.GameWindow(), e7bot.Limits(), {})
    ok = True

    cases = [(os.path.join(CALIB, n), t) for n, t in TRUTH.items()]
    cases += [(f, LIVE_TRUTH) for f in sorted(glob.glob(os.path.join(LIVE, '*.png')))]
    cases += [(f, LIVE_B_TRUTH) for f in sorted(glob.glob(os.path.join(LIVE_B, '*.png')))]
    # ảnh gốc 12/12: chỉ cỡ giữ riêng (build_assets.NATIVE_HELD_OUT) tính vào kết quả chính; các cỡ còn lại đã nằm trong
    # mẫu chữ số nên chỉ báo riêng và chỉ yêu cầu không đọc sai
    cases += [(os.path.join(CALIB, n), t) for n, t in NATIVE_TRUTH.items() if n not in NATIVE_TRAIN]
    learned = [(os.path.join(CALIB, n), t) for n, t in NATIVE_TRAIN.items()]
    counts, learned_counts = read_counts(v, cases), read_counts(v, learned)
    total = sum(counts.values())
    print(f'Đọc số ({total} lần): {counts}')
    print(f'Đọc số trên ảnh gốc đã học ({sum(learned_counts.values())} lần, không tính ở trên): {learned_counts}')
    if counts['SAI'] or learned_counts['SAI'] or counts['đúng'] < 0.7 * total:
        ok = False

    shops = sorted(glob.glob(os.path.join(CALIB, 'shop_*.png')) + glob.glob(os.path.join(LIVE, '*.png'))
                   + glob.glob(os.path.join(LIVE_B, '*.png'))
                   + glob.glob(os.path.join(CALIB, NATIVE, 'shop_*.png')))
    item_errors = 0
    for path in shops:
        img = load_frame(path)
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
        img = load_frame(os.path.join(CALIB, name))
        for k in e7bot.ITEMS:
            if (v.popup_item_score(img, k) >= e7bot.POPUP_ITEM_THRESHOLD) != (k == key):
                item_errors += 1
                print(f'  SAI popup: {name} điểm {k} = {v.popup_item_score(img, k):.2f}')
    print(f'Nhận diện vật phẩm ({len(shops)} ảnh shop + {len(POPUP_ITEM)} popup): {item_errors} lỗi')
    if item_errors:
        ok = False

    bottoms = [bot._small(load_frame(f)) for f in sorted(glob.glob(os.path.join(LIVE, 'f*.png')))]
    top = load_frame(os.path.join(LIVE, 'top_live0.png'))
    drift = max(np.abs(a - b).mean() for a, b in itertools.combinations(bottoms, 2))
    moved = load_frame(sorted(glob.glob(os.path.join(LIVE, 'f*.png')))[0])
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
