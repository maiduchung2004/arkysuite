"""Cắt ảnh mẫu (assets/*.png) từ ảnh hiệu chỉnh trong calib/ (đã chuẩn hoá về khung 966x543).
Chỉ cắt phần giao diện của sự kiện (chữ, nút, huy hiệu), không có tên người chơi.

Chạy lại sau khi thêm / thay ảnh hiệu chỉnh:  python build_assets.py
"""
from __future__ import annotations

import os

import cv2
import numpy as np

from forge import (ASSETS, BASE_H, BASE_W, DIGIT_CHARS, DIGIT_W, ROOT, digit_ink, digit_spans, digit_window, imread,
                   imwrite)

CALIB = os.path.join(ROOT, 'calib')
R = 'rec1/'          # bản ghi chỉ chụp 11/12 (Lv. 36, 966x543)
U = 'user/'          # ảnh người dùng tự chụp 11/12 (đã chuẩn hoá về 966x543)
C = 'challenge1280/'  # bản ghi lượt Challenge 12/12 (1280x720, thu về 966x543 khi cắt)

# tên mẫu: (ảnh nguồn, (x0, y0, x1, y1) trên khung 966x543)
CROPS = {
    'title': (R + '0013_0019s.png', (45, 12, 210, 38)),               # chữ "Artena's Idle Forge" góc trên trái
    'crafting_label': (R + '0013_0019s.png', (235, 467, 315, 487)),   # nhãn "Crafting Info" ở đáy màn Rèn
    'upgrade_header': (R + '0001_0000s.png', (440, 205, 520, 230)),   # chữ "Upgrade" đầu bảng Upgrade
    'tap_close': (U + 'u12.png', (437, 513, 528, 533)),               # dòng "Tap to close." dưới popup
    'storage_title': (U + 'u12.png', (445, 65, 520, 90)),             # tiêu đề popup "Storage"
    'sell_all': (U + 'u12.png', (445, 455, 525, 485)),                # chữ "Sell All" trên nút
    'levelup_title': (U + 'u09.png', (410, 103, 556, 133)),           # popup "Forge Level Up"
    'crafting_title': (R + '0158_0186s.png', (440, 114, 528, 136)),   # popup "Crafting Info"
    'request_tab': (U + 'u10.png', (335, 78, 435, 100)),              # tab "Daily Delivery" của popup Request
    'challenge_title': (R + '0012_0016s.png', (415, 114, 552, 135)),  # "Promotion Rewards" (popup Challenge)
    'full_badge': (U + 'u01.png', (665, 430, 743, 454)),              # huy hiệu đỏ "Full" trên ô kho
    'fever_100': (R + '0170_0200s.png', (748, 490, 812, 510)),        # chữ "100%" trên vòng FEVER
    'price_arrow': (R + '0001_0000s.png', (140, 450, 162, 478)),      # mũi tên cam trên nút giá (thẻ mua được)
    'retry_button': (C + 'running_mid.png', (62, 462, 122, 527)),     # nút tròn "Retry" góc dưới trái màn Challenge
    'failed_title': (C + 'failed_popup.png', (588, 138, 700, 178)),   # chữ "Failed" của "Promotion Challenge Failed"
    'success_title': (C + 'success_popup.png', (580, 138, 720, 178)), # chữ "Success" của "Promotion Challenge Success"
    'upgrade_button': (U + 'u17.png', (18, 342, 80, 382)),            # nửa dưới nút Upgrade + chữ (bản Android dò cột trái)
    'mission_word': (U + 'u17.png', (796, 57, 832, 71)),              # chữ "Mission" trên thẻ Mission (bản Android dò mép phải)
}

# Mẫu chỉ bản Android dùng (dò vị trí cột nút trái / mép phải trên màn điện thoại rộng hơn 16:9); forge.py không đọc
ANDROID_ONLY = ('upgrade_button', 'mission_word')


# Mẫu chữ số của dòng "N/cap" trên ô kho (assets/storage_digits.png): ảnh nguồn -> chữ trên dòng đó. Ảnh giữ tỉ lệ khi
# thu về cao 543 (điện thoại rộng 1206: nhóm giữa dời (rộng - 966) // 2), để có mẫu của cả PC lẫn điện thoại.
DIGIT_SOURCES = {
    'rec1280/001755_070.png': '551/560', 'rec1280/002429_144.png': '71/560', 'rec1280/003121_138.png': '167/605',
    'rec1280/003841_927.png': '263/605', 'rec1280/004513_742.png': '363/605', 'rec1280/005144_985.png': '471/605',
    'rec1280/005817_207.png': '575/605', 'rec1280/002805_278.png': '124/560', 'rec1280/003459_529.png': '208/605',
    'rec1280/004107_176.png': '300/605', 'rec1280/004620_712.png': '381/605', 'rec1280/005111_341.png': '463/605',
    'rec1280/005603_189.png': '540/605', 'rec1/0026_0033s.png': '87/380', 'rec1/0076_0086s.png': '105/380',
    'rec1/0101_0113s.png': '110/380', 'user1280/u04.png': '0/1',
    'phone_rec/022157_237.png': '81/695', 'phone_rec/022606_382.png': '32/695', 'phone_rec/023023_230.png': '82/695',
    'phone_rec/023452_326.png': '146/695', 'phone_rec/023922_591.png': '206/695', 'phone_rec/024352_109.png': '267/695',
}


def keep_aspect(name):
    img = imread(os.path.join(CALIB, name))
    if img is None:
        raise FileNotFoundError(name)
    w = img.shape[1] * BASE_H // img.shape[0]
    return cv2.resize(img, (w, BASE_H), interpolation=cv2.INTER_AREA if img.shape[0] > BASE_H else cv2.INTER_LINEAR)


def digit_sheet():
    """Lưới mẫu: hàng i = DIGIT_CHARS[i], mỗi ô một cửa sổ độ đậm (0..255, ảnh xám)."""
    rows = {ch: [] for ch in DIGIT_CHARS}
    for src, text in DIGIT_SOURCES.items():
        img = keep_aspect(src)
        ink = digit_ink(img, (img.shape[1] - BASE_W) // 2)
        spans = digit_spans(ink)
        if len(spans) != len(text):
            raise ValueError(f'{src}: {len(spans)} ký tự, cần {text}')
        for ch, (a, b) in zip(text, spans):
            rows[ch].append(digit_window(ink, a, b))
    h = rows['0'][0].shape[0]
    cols = max(len(v) for v in rows.values())
    sheet = np.zeros((h * len(DIGIT_CHARS), DIGIT_W * cols), np.uint8)
    for i, ch in enumerate(DIGIT_CHARS):
        for j, w in enumerate(rows[ch]):
            sheet[i * h:(i + 1) * h, j * DIGIT_W:(j + 1) * DIGIT_W] = np.clip(w, 1, 255).astype(np.uint8)
    return sheet, {ch: len(v) for ch, v in rows.items()}


def normalized(name):
    img = imread(os.path.join(CALIB, name))
    if img is None:
        raise FileNotFoundError(name)
    if img.shape[1] != BASE_W:
        interp = cv2.INTER_AREA if img.shape[1] > BASE_W else cv2.INTER_LINEAR
        img = cv2.resize(img, (BASE_W, BASE_H), interpolation=interp)
    return img


def main():
    os.makedirs(ASSETS, exist_ok=True)
    cache = {}
    for key, (src, (x0, y0, x1, y1)) in CROPS.items():
        img = cache.setdefault(src, normalized(src))
        imwrite(os.path.join(ASSETS, f'{key}.png'), img[y0:y1, x0:x1])
        print(f'{key}: {src} {x1 - x0}x{y1 - y0}')
    sheet, counts = digit_sheet()
    imwrite(os.path.join(ASSETS, 'storage_digits.png'), sheet)
    print(f'storage_digits: {sheet.shape[1]}x{sheet.shape[0]} {counts}')


if __name__ == '__main__':
    main()
