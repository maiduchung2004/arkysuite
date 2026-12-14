"""Cắt ảnh mẫu (assets/*.png) từ ảnh hiệu chỉnh trong calib/, đã thu về khung chuẩn BASE_W x BASE_H (rbsc.to_base).

Mẫu nào có ảnh chụp gốc 960x540 (đúng khung chuẩn, không phải thu nhỏ) thì cắt 1:1 từ ảnh đó: chủ yếu
calib/native_bs_20261213 (BlueStacks 13/12), riêng clear_text_top / supporter_loading / tap_close giữ từ ảnh cũ (xem ghi chú từng
mẫu). Mẫu chưa có ảnh gốc cắt từ ảnh cũ đã lưu ở khung 966x543, thu về 960x540 bằng INTER_AREA (thu nhỏ lần hai).
Mỗi mẫu (trừ stage_icons, xem ghi chú) giữ đúng cỡ mẫu cũ và cắt ở chỗ mẫu cũ khớp nhất trên ảnh nguồn, nên tâm nút /
dòng chữ suy ra từ mẫu (skip_point, tap_close_point) giữ đúng nghĩa.

Chạy lại sau khi thêm / thay ảnh hiệu chỉnh:  python build_assets.py
"""
from __future__ import annotations

import os

from rbsc import ASSETS, ROOT, imwrite, load_frame

CALIB = os.path.join(ROOT, 'calib')
NATIVE = 'native_bs_20261213'        # ảnh chụp gốc trên BlueStacks (13/12/2026)
NATIVE_SIZES = ('960x540', '1280x720', '1440x810', '1600x900', '1920x1080')
ALL_NATIVE_SIZES = (
    '960x540', '1280x720', '1440x810', '1600x900', '1920x1080',
    '1440x1080', '1512x1080', '1620x1080', '1726x1080', '1728x1080', '1800x1080',
    '2160x1080', '2340x1080', '2400x1080', '2520x1080',
)
N = f'{NATIVE}/'
R2 = 'record_20261125_162412/'       # bản ghi đoạn vào màn xếp đội từ màn thông tin bàn đánh 25/11 (khung cũ 966x543)

# tên mẫu: (ảnh nguồn, (x0, y0, x1, y1) trên khung chuẩn 960x540)
CROPS = {
    'ready_title': (N + 'ready_story_background_battling_cleared_960x540.png', (10, 10, 110, 45)),          # mũi tên Back + chữ "Ready" góc trên trái
    # chữ "Start" trên nút xanh.
    'start_btn': (N + 'ready_story_background_battling_cleared_960x540.png', (812, 477, 887, 510)),
    # bàn cốt truyện chưa qua lần đầu: nút Start phát sáng vàng, ghi "Start Quest".
    'start_quest_btn': (N + 'ready_start_quest_story_boss_uncleared_960x540.png', (817, 478, 913, 511)),
    'auto_on': (N + 'ready_story_background_battling_cleared_960x540.png', (543, 394, 660, 418)),             # công tắc AUTO đang bật (xanh, núm bên phải)
    # ô Supporter trống (chưa chọn supporter): màn Ready khi đó không có công tắc AUTO
    'no_supporter': (N + 'ready_no_supporter_960x540.png', (563, 335, 633, 397)),
    # dòng "You can purchase Energy with the following currencies.": chung cho popup "Purchase Energy" (bấm dấu +)
    # và "Insufficient Energy" (bấm Start khi thiếu Energy) - tiêu đề hai popup khác nhau
    'pe_subtitle': (N + 'purchase_energy_960x540.png', (292, 173, 672, 195)),
    'pe_leif': (N + 'purchase_energy_960x540.png', (295, 240, 354, 296)),   # icon Leif (lựa chọn trái)
    'pe_stone': (N + 'purchase_energy_960x540.png', (509, 240, 568, 296)),  # icon Skystone (lựa chọn phải), cùng cỡ
    'pe_buttons': (N + 'purchase_energy_960x540.png', (327, 393, 637, 435)),  # cặp nút Cancel / Buy
    'clear_text': (N + 'clear_story_missions_done_960x540.png', (392, 320, 575, 348)),         # chữ "CLEAR" khi thắng (chạm để qua)
    # bàn không có Stage Mission / phần thưởng (Side Story Hard, 26/11): chữ CLEAR nhỏ hơn, nằm cao hơn. Chưa có ảnh
    # gốc: ảnh cũ 966x543 thu về 960x540
    'clear_text_top': ('live_20261126_hard/clear_top.png', (397, 195, 569, 233)),
    'result_confirm': (N + 'result_story_960x540.png', (817, 475, 935, 515)),     # nút Confirm màn MVP
    'result_details': (N + 'result_story_960x540.png', (700, 475, 805, 515)),     # nút Battle Results cạnh Confirm
    'try_again': (N + 'try_again_960x540.png', (857, 483, 920, 508)),       # chữ "Try again" sau màn MVP
    'leave_lobby': (N + 'try_again_960x540.png', (19, 473, 254, 519)),      # nút Leave / Lobby cùng màn
    'supporter_title': (N + 'select_supporter_story_background_battling_cleared_960x540.png', (165, 61, 345, 91)),   # "Select Supporter"
    'select_team': (N + 'select_supporter_story_background_battling_cleared_960x540.png', (757, 484, 860, 512)),     # chữ "Select Team"
    # màn thông tin bàn đánh (Episode ... -> chọn bàn): nút Ready xanh + 2 nút vuông bên trái nó (cân, danh sách). Hai
    # nút trong suốt, nền là ảnh của bàn: chỉ lấy phần biểu tượng (100x34, mẫu cũ 118x48 gồm cả viền nút) để ảnh nền
    # sáng của bàn trên ảnh gốc không làm mẫu lệch khỏi bàn nền tối (Episode 3: 0.83 thay vì 0.70)
    'stage_ready': (N + 'stage_info_story_background_battling_cleared_960x540.png', (800, 482, 945, 512)),
    'stage_icons': (N + 'stage_info_story_background_battling_cleared_960x540.png', (621, 481, 721, 515)),
    # màn Select Supporter đang tải danh sách (nút Select Team đã hiện nhưng chưa nên bấm). Chưa có ảnh gốc: ảnh cũ
    # 966x543 thu về 960x540
    'supporter_loading': (R2 + '0003_162418_screen.png', (332, 343, 527, 366)),
    # màn xếp đội ở chế độ Quick Battling: nút "Quick Battling" thay cho Start + nút sấm sét đang bật (nền trắng)
    'quick_btn': (N + 'quick_battling_960x540.png', (813, 474, 880, 516)),
    'quick_toggle_on': (N + 'quick_battling_960x540.png', (904, 471, 950, 519)),
    # popup "Friend" (gửi lời mời kết bạn tới supporter vừa giúp): tiêu đề + dòng giải thích + Cancel / Send
    'friend_title': (N + 'friend_request_960x540.png', (437, 114, 522, 146)),
    'friend_text': (N + 'friend_request_960x540.png', (332, 177, 627, 213)),
    'friend_buttons': (N + 'friend_request_960x540.png', (322, 373, 637, 420)),
    # dòng "Tap to close." + mũi tên của popup báo tin (Hero Friendship Level Increase đè lên màn MVP)
    'tap_close': (N + 'friendship_level_up_960x540.png', (519, 410, 615, 452)),
    # cảnh truyện giữa lúc auto: nút "Skip >" góc trên phải; popup xác nhận bỏ qua.
    'skip_btn': (N + 'story_dialog_skip_960x540.png', (887, 16, 946, 42)),
    'skip_text': (N + 'skip_popup_story_960x540.png', (342, 229, 617, 257)),
    'skip_buttons': (N + 'skip_popup_story_960x540.png', (319, 320, 642, 370)),
    # bàn chỉ có cốt truyện: nút "View Story" thay cho Ready
    'stage_view_story': (N + 'stage_info_story_scroll_cleared_960x540.png', (800, 482, 945, 512)),
    # Friendly Stage: cổng Clear Portal, popup xác nhận Stop Exploring và 4 nút hướng N / W / E / S
    'clear_portal': (N + 'friendly_stage_clear_portal_960x540.png', (443, 168, 512, 235)),
    'clear_portal_title': (N + 'friendly_stage_stop_exploring_popup_960x540.png', (415, 148, 545, 178)),
    'clear_portal_buttons': (N + 'friendly_stage_stop_exploring_popup_960x540.png', (319, 346, 642, 395)),
    'dir_n': (N + 'friendly_stage_junction_4way_960x540.png', (76, 170, 114, 208)),
    'dir_w': (N + 'friendly_stage_junction_4way_960x540.png', (76, 364, 114, 402)),
    'dir_e': (N + 'friendly_stage_junction_4way_960x540.png', (845, 170, 883, 208)),
    'dir_s': (N + 'friendly_stage_junction_4way_960x540.png', (845, 364, 883, 402)),
    # bàn không cho phép Supporter (Hunt / Spirit Altar): ghi "Supporters cannot participate."
    'no_supporter_allowed': (N + 'ready_hunt_960x540.png', (568, 264, 642, 340)),
    # popup chật kho (Hero / Artifact / Equipment): tiêu đề "Insufficient Inventory" + 3 nút Cancel / Arrange / Expand
    'inv_title': (N + 'ready_insufficient_hero_inventory_960x540.png', (365, 152, 597, 185)),
    'inv_buttons': (N + 'ready_insufficient_hero_inventory_960x540.png', (244, 348, 718, 398)),
    # popup mở khoá Connection (tài khoản mới): tiêu đề "Connection Unlocked" + nút OK
    'conn_unlock_title': (N + 'connection_unlocked_960x540.png', (365, 131, 596, 162)),
    'conn_unlock_ok': (N + 'connection_unlocked_960x540.png', (404, 362, 556, 414)),
    # màn Ready kiểu Story Team (phải tự xếp tướng): nhãn xanh "Story Team"
    'story_team_badge': (N + 'ready_story_team_960x540.png', (120, 62, 232, 86)),
    # chữ "AUTO" trên màn Ready (định vị công tắc dù đang tắt) và nút AUTO đang tắt trong trận
    'ready_auto_label': (N + 'ready_story_background_battling_cleared_960x540.png', (543, 394, 600, 418)),
    'battle_auto_off': (N + 'battle_auto_off_960x540.png', (829, 14, 861, 42)),
}


def normalized(name):
    img = load_frame(os.path.join(CALIB, name))
    if img is None:
        raise FileNotFoundError(name)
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
