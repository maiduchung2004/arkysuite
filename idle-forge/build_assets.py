"""Cắt ảnh mẫu (assets/*.png) từ ảnh hiệu chỉnh trong calib/, thu về khung chuẩn BASE_W x BASE_H như bot chụp.
Chỉ cắt phần giao diện của sự kiện (chữ, nút, huy hiệu), không có tên người chơi.

Nguồn đều là ảnh chụp gốc chưa chuẩn hoá: ảnh 960x540 trong calib/epic_seven_1.0.1053 (Steam 13/12 hoặc BlueStacks
17/12, đúng khung chuẩn), ảnh 1280x720 và ảnh điện thoại 2400x1080 trong calib/regressions (1280x720 thu về đúng
x0.75; điện thoại giữ tỉ lệ, cao BASE_H: đúng x0.5); request_complete, request_footer cắt từ ảnh BlueStacks 1920x1080
(calib/epic_seven_1.0.1053, đúng x0.5); challenge_intro cắt từ ảnh BlueStacks 1440x1080 (4:3: bỏ dải đen trên / dưới, còn
1440x810, thu đúng x2/3). Toạ độ cắt =
chỗ mẫu cũ (cắt trên khung chuẩn cũ) khớp nhất trên ảnh nguồn đã thu về khung chuẩn, cỡ = cỡ mẫu cũ theo tỉ lệ hai khung.

Chạy lại sau khi thêm / thay ảnh hiệu chỉnh:  python build_assets.py
"""
from __future__ import annotations

import os

import cv2
import numpy as np

from forge import (ASSETS, BASE_H, BASE_W, DIGIT_CHARS, DIGIT_W, ROOT, digit_ink, digit_spans, digit_window, imread,
                   imwrite)

CALIB = os.path.join(ROOT, 'calib')
NATIVE = 'epic_seven_1.0.1053'      # ảnh gốc theo phiên bản game (CALIB.md mục 4): BlueStacks 13/12 và Steam 13/12
NATIVE_SIZES = ('960x540', '1280x720', '1440x810', '1920x1080')     # 4 cỡ cửa sổ của bộ Steam (tests/test_multiscale.py)
N = NATIVE + '/'
R = 'regressions/'  # ảnh cũ / không chuẩn ở đúng cỡ thật (Challenge 12/12 1280x720, ảnh điện thoại) và các bản ghi rec_*

# tên mẫu: (ảnh nguồn, (x0, y0, x1, y1) trên khung chuẩn)
CROPS = {
    'title': (N + 'main_960x540.png', (51, 12, 215, 38)),                 # chữ "Artena's Idle Forge" góc trên trái
    'crafting_label': (N + 'main_960x540.png', (233, 464, 313, 484)),     # nhãn "Crafting Info" ở đáy màn Rèn
    'upgrade_header': (N + 'upgrade_affordable_960x540.png', (437, 204, 517, 229)),  # chữ "Upgrade" đầu bảng Upgrade
    # popup Storage kho đầy lưới 12 món (BlueStacks 17/12, Lv. 70)
    'tap_close': (N + 'storage_full_many_items_960x540.png', (434, 510, 524, 530)),  # dòng "Tap to close." dưới popup
    'storage_title': (N + 'storage_full_many_items_960x540.png', (442, 65, 517, 90)),  # tiêu đề popup "Storage"
    'sell_all': (N + 'storage_full_many_items_960x540.png', (442, 452, 522, 482)),     # chữ "Sell All" trên nút
    'levelup_title': (N + 'level_up_960x540.png', (407, 102, 552, 132)),  # popup "Forge Level Up"
    'crafting_title': (N + 'crafting_info_960x540.png', (437, 113, 524, 135)),  # popup "Crafting Info"
    'request_tab': (N + 'request_daily_all_complete_960x540.png', (332, 78, 431, 100)),  # tab "Daily Delivery" (popup Request)
    # chữ "Complete" trên nhãn xanh của thẻ 1 (popup Request, mọi thẻ đã nhận): BlueStacks 1920x1080 (thu đúng x0.5),
    # khớp đều hơn trên các cỡ khác so với ảnh 960x540 (bộ đủ 15 cỡ 17/12; cắt ra giống từng điểm ảnh với ảnh 13/12 cũ)
    'request_complete': (N + 'request_daily_all_complete_1920x1080.png', (141, 259, 225, 278)),
    # nửa trái dòng chân popup Request "The Daily Delivery list resets daily" (banner phần thưởng sau khi nhận che hai tab
    # nhưng không che dòng này): BlueStacks 1920x1080 (thu đúng x0.5)
    'request_footer': (N + 'request_daily_locked_1920x1080.png', (302, 428, 520, 447)),
    'challenge_title': (N + 'challenge_popup_960x540.png', (412, 113, 548, 134)),  # "Promotion Rewards" (popup Challenge)
    # cái đe hồng giữa màn mở đầu Challenge (đe + búa, trước / xen giữa đếm ngược 3-2-1); búa bay quanh nên không lấy
    'challenge_intro': (N + 'challenge_intro_1440x1080.png', (450, 272, 504, 302)),
    # huy hiệu đỏ "Full" trên ô kho
    'full_badge': (R + 'main_n_badges_storage_full_fever_ready_1280x720.png', (661, 428, 739, 452)),
    'fever_100': (R + 'rec_b_6336_1280x720.png', (743, 487, 807, 507)),   # chữ "100%" trên vòng FEVER (chưa có ảnh gốc)
    'price_arrow': (R + 'upgrade_affordable_2_1280x720.png', (139, 447, 161, 475)),  # mũi tên cam trên nút giá (thẻ mua được; mũi tên nhạt nhất, khớp mũi tên mờ tốt hơn)
    'retry_button': (R + 'challenge_battle_2_1280x720.png', (61, 459, 121, 524)),  # nút tròn "Retry" góc dưới trái màn Challenge
    'failed_title': (R + 'challenge_failed_1280x720.png', (584, 137, 695, 177)),   # chữ "Failed" của "Promotion Challenge Failed"
    'success_title': (R + 'challenge_success_1280x720.png', (576, 137, 715, 177)),  # chữ "Success" của "Promotion Challenge Success"
    'upgrade_button': (N + 'main_960x540.png', (18, 340, 80, 380)),       # nửa dưới nút Upgrade + chữ (bản Android dò cột trái)
    'mission_word': (N + 'main_960x540.png', (791, 57, 827, 71)),         # chữ "Mission" trên thẻ Mission (bản Android dò mép phải)
    # bảng Upgrade (Vision.upgrades_left, BlueStacks 1920x1080 thu đúng x0.5): đồng xu bạc đầu trái nút giá (thẻ có giá,
    # vàng hay đỏ), ổ khoá trắng của thẻ "Unlocks at Lv. N", chữ "Complete" của thẻ "Upgrade Complete"
    'price_coin': (N + 'upgrade_affordable_1920x1080.png', (54, 460, 78, 484)),
    'upgrade_lock': (N + 'upgrade_all_locked_1920x1080.png', (59, 461, 77, 479)),
    'upgrade_complete': (N + 'upgrade_locked_complete_1920x1080.png', (852, 462, 908, 480)),
    # chữ "Promotion Challenge again?" của hộp thoại hỏi lại sau Retry (Vision.retry_confirm): ảnh 2340x1080 giữ tỉ lệ
    # (1170x540, cột giữa dời c = 105); chưa có ảnh 16:9 của hộp thoại, có thì cắt lại từ ảnh 16:9
    'retry_ask': (N + 'challenge_retry_confirm_2340x1080.png', (571, 234, 759, 254)),
}

# Mẫu chỉ bản Android dùng (dò vị trí cột nút trái / mép phải trên màn điện thoại rộng hơn 16:9); forge.py không đọc
ANDROID_ONLY = ('upgrade_button', 'mission_word')


# Mẫu chữ số của dòng "N/cap" trên ô kho (assets/storage_digits.png): ảnh nguồn -> chữ trên dòng đó. Ảnh giữ tỉ lệ khi
# thu về cao BASE_H (điện thoại 2400x1080 -> 1200x540: nhóm giữa dời (rộng - BASE_W) // 2), để có mẫu của cả PC lẫn điện
# thoại. Cỡ 1440x810 của NATIVE không đưa vào mẫu: tests/test_multiscale.py đọc nó như ảnh chưa học.
DIGIT_SOURCES = {
    R + 'rec_b_0000_1280x720.png': '551/560', R + 'rec_b_0700_1280x720.png': '71/560',
    R + 'rec_b_1400_1280x720.png': '167/605', R + 'rec_b_2100_1280x720.png': '263/605',
    R + 'rec_b_2800_1280x720.png': '363/605', R + 'rec_b_3500_1280x720.png': '471/605',
    R + 'rec_b_4200_1280x720.png': '575/605', R + 'rec_b_1080_1280x720.png': '124/560',
    R + 'rec_b_1720_1280x720.png': '208/605', R + 'rec_b_2360_1280x720.png': '300/605',
    R + 'rec_b_2920_1280x720.png': '381/605', R + 'rec_b_3440_1280x720.png': '463/605',
    R + 'rec_b_3960_1280x720.png': '540/605', R + 'main_upgrade_badge_mission_done_1280x720.png': '0/1',
    N + 'main_960x540.png': '1079/1415', N + 'main_1280x720.png': '1079/1415',
    N + 'main_upgrade_arrow_960x540.png': '1306/1415', N + 'main_upgrade_arrow_1920x1080.png': '1306/1415',
    R + 'main_2400x1080.png': '53/695', R + 'main_2_2400x1080.png': '66/695', R + 'main_3_2400x1080.png': '68/695',
    R + 'main_4_2400x1080.png': '71/695', R + 'main_upgrade_badge_2400x1080.png': '378/695',
    R + 'main_5_2400x1080.png': '380/695',
    R + 'main_request_dot_2400x1080.png': '10/1280',
}


def to_base(img):
    """Ảnh thu về khung chuẩn như bot: khoảng 16:9 -> BASE_W x BASE_H; rộng hơn 16:9 (điện thoại) giữ tỉ lệ, cao BASE_H;
    hẹp hơn 16:9 (BlueStacks 4:3 / 16:10: game 16:9 giữa hai dải đen trên / dưới) bỏ hai dải đen rồi thu như 16:9.
    Thu nhỏ INTER_AREA, phóng to INTER_LINEAR; đúng cỡ rồi thì giữ nguyên."""
    h, w = img.shape[:2]
    if w / h < BASE_W / BASE_H - 0.02:
        band = round(w * BASE_H / BASE_W)
        img = img[(h - band) // 2:(h - band) // 2 + band]
        h = band
    size = (round(w * BASE_H / h), BASE_H) if w / h > BASE_W / BASE_H + 0.02 else (BASE_W, BASE_H)
    if (w, h) == size:
        return img
    return cv2.resize(img, size, interpolation=cv2.INTER_AREA if h > BASE_H else cv2.INTER_LINEAR)


def keep_aspect(name):
    """Ảnh calib/<name> thu về khung chuẩn (to_base). Ảnh đã lưu ở khung chuẩn cũ (regressions/*_966x543 và
    *_1206x543: rec_a, rec_c, nhóm 'user', bản sao điện thoại, request *_base) bị thu nhỏ thêm lần hai: chỉ dùng để
    kiểm, không cắt mẫu."""
    img = imread(os.path.join(CALIB, name))
    if img is None:
        raise FileNotFoundError(name)
    return to_base(img)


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


def main():
    os.makedirs(ASSETS, exist_ok=True)
    cache = {}
    for key, (src, (x0, y0, x1, y1)) in CROPS.items():
        img = cache.setdefault(src, keep_aspect(src))
        imwrite(os.path.join(ASSETS, f'{key}.png'), img[y0:y1, x0:x1])
        print(f'{key}: {src} {x1 - x0}x{y1 - y0}')
    sheet, counts = digit_sheet()
    imwrite(os.path.join(ASSETS, 'storage_digits.png'), sheet)
    print(f'storage_digits: {sheet.shape[1]}x{sheet.shape[0]} {counts}')


if __name__ == '__main__':
    main()
