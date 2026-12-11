"""Cắt ảnh mẫu (assets/*.png) từ ảnh hiệu chỉnh trong calib/ (đã chuẩn hoá về khung 966x543).

Chạy lại sau khi thêm / thay ảnh hiệu chỉnh:  python build_assets.py
"""
from __future__ import annotations

import os

import cv2

from rbsc import ASSETS, BASE_H, BASE_W, ROOT, imread, imwrite

CALIB = os.path.join(ROOT, 'calib')
U = 'user_20261125/'                  # ảnh người dùng gửi 25/11
R = 'record_20261125_085053/'        # bản ghi một trận thắng 25/11 (khung 966x543)
R2 = 'record_20261125_162412/'       # bản ghi đoạn vào màn xếp đội từ màn thông tin bàn đánh 25/11

# tên mẫu: (ảnh nguồn, (x0, y0, x1, y1) trên khung 966x543)
CROPS = {
    'ready_title': (U + 'ready.png', (10, 10, 110, 45)),            # mũi tên Back + chữ "Ready" góc trên trái
    'start_btn': (U + 'ready.png', (815, 482, 890, 515)),           # chữ "Start" trên nút xanh
    # bàn cốt truyện chưa qua lần đầu (11/12): nút Start phát sáng vàng, ghi "Start Quest"
    'start_quest_btn': ('emu_20261211/ready_start_quest.png', (820, 482, 916, 515)),
    'auto_on': (U + 'ready.png', (545, 398, 662, 422)),             # công tắc AUTO đang bật (xanh, núm bên phải)
    # ô Supporter trống (chưa chọn supporter): màn Ready khi đó không có công tắc AUTO
    'no_supporter': (U + 'ready_no_supporter.png', (570, 333, 640, 395)),
    # dòng "You can purchase Energy with the following currencies.": chung cho popup "Purchase Energy" (bấm dấu +)
    # và "Insufficient Energy" (bấm Start khi thiếu Energy) - tiêu đề hai popup khác nhau
    'pe_subtitle': (U + 'purchase_energy.png', (295, 174, 675, 196)),
    'pe_leif': (U + 'purchase_energy.png', (297, 242, 356, 298)),   # icon Leif (lựa chọn trái)
    'pe_stone': (U + 'purchase_energy.png', (512, 242, 571, 298)),  # icon Skystone (lựa chọn phải)
    'pe_buttons': (U + 'purchase_energy.png', (330, 395, 640, 437)),  # cặp nút Cancel / Buy
    'clear_text': (R + '0038_085458_screen.png', (395, 322, 578, 350)),   # chữ "CLEAR" khi thắng (chạm để qua)
    # bàn không có Stage Mission / phần thưởng (Side Story Hard, 26/11): chữ CLEAR nhỏ hơn, nằm cao hơn
    'clear_text_top': ('live_20261126_hard/clear_top.png', (400, 196, 572, 234)),
    'result_confirm': (R + '0041_085809_screen.png', (822, 478, 940, 518)),  # nút Confirm màn MVP
    'result_details': (R + '0041_085809_screen.png', (705, 478, 810, 518)),  # nút Battle Results cạnh Confirm
    'try_again': (R + '0043_085810_screen.png', (862, 486, 925, 511)),    # chữ "Try again" sau màn MVP
    'leave_lobby': (R + '0043_085810_screen.png', (20, 476, 255, 522)),   # nút Leave / Lobby cùng màn
    'supporter_title': (R + '0045_085813_click_834_499.png', (170, 62, 350, 92)),  # "Select Supporter"
    'select_team': (R + '0045_085813_click_834_499.png', (765, 488, 868, 516)),    # chữ "Select Team"
    # màn thông tin bàn đánh (Episode ... -> chọn bàn): nút Ready xanh + 2 nút tròn bên trái nó
    'stage_ready': (R2 + '0001_162412_screen.png', (805, 485, 950, 515)),
    'stage_icons': (R2 + '0001_162412_screen.png', (618, 476, 736, 524)),
    # màn Select Supporter đang tải danh sách (nút Select Team đã hiện nhưng chưa nên bấm)
    'supporter_loading': (R2 + '0003_162418_screen.png', (335, 345, 530, 368)),
    # màn xếp đội ở chế độ Quick Battling (25/11): nút "Quick Battling" thay cho Start + nút sấm sét đang bật (nền trắng)
    'quick_btn': ('live_20261125_popups/quick_battling.png', (818, 480, 885, 522)),
    'quick_toggle_on': ('live_20261125_popups/quick_battling.png', (909, 477, 955, 525)),
    # popup "Friend" (gửi lời mời kết bạn tới supporter vừa giúp, 25/11): tiêu đề + dòng giải thích + Cancel / Send
    'friend_title': ('live_20261125_popups/friend_request.png', (440, 115, 525, 147)),
    'friend_text': ('live_20261125_popups/friend_request.png', (335, 178, 630, 214)),
    'friend_buttons': ('live_20261125_popups/friend_request.png', (325, 375, 640, 422)),
    # dòng "Tap to close." + mũi tên của popup báo tin (25/11: Hero Friendship Level Increase đè lên màn MVP)
    'tap_close': ('live_20261125_popups/friendship_level_up.png', (524, 368, 620, 410)),
    # cảnh truyện giữa lúc auto (26/11): nút tự chạy + nhật ký thoại và "Skip >" góc trên phải; popup xác nhận bỏ qua
    'skip_btn': ('user_20261126_story/story.png', (893, 16, 952, 42)),
    'skip_text': ('user_20261126_story/skip_popup.png', (345, 230, 620, 258)),
    'skip_buttons': ('user_20261126_story/skip_popup.png', (322, 322, 645, 372)),
}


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


if __name__ == '__main__':
    main()
