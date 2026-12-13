"""Cắt ảnh mẫu (assets/*.png) từ ảnh hiệu chỉnh trong calib/, đã thu về khung chuẩn BASE_W x BASE_H (rbsc.to_base).

Mẫu nào có ảnh chụp gốc 960x540 (đúng khung chuẩn, không phải thu nhỏ) thì cắt 1:1 từ ảnh đó: chủ yếu
calib/native_20261212 (Steam 12/12), riêng no_supporter / skip_btn từ ảnh gốc 960x540 của người dùng (xem ghi chú từng
mẫu). Mẫu chưa có ảnh gốc cắt từ ảnh cũ đã lưu ở khung 966x543, thu về 960x540 bằng INTER_AREA (thu nhỏ lần hai).
Mỗi mẫu (trừ stage_icons, xem ghi chú) giữ đúng cỡ mẫu cũ và cắt ở chỗ mẫu cũ khớp nhất trên ảnh nguồn, nên tâm nút /
dòng chữ suy ra từ mẫu (skip_point, tap_close_point) giữ đúng nghĩa.

Chạy lại sau khi thêm / thay ảnh hiệu chỉnh:  python build_assets.py
"""
from __future__ import annotations

import os

from rbsc import ASSETS, ROOT, imwrite, load_frame

CALIB = os.path.join(ROOT, 'calib')
NATIVE = 'native_20261212'           # ảnh chụp gốc ở 4 cỡ cửa sổ (Steam, 12/12/2026)
NATIVE_SIZES = ('960x540', '1280x720', '1440x810', '1920x1080')
N = f'{NATIVE}/'
R2 = 'record_20261125_162412/'       # bản ghi đoạn vào màn xếp đội từ màn thông tin bàn đánh 25/11 (khung cũ 966x543)

# tên mẫu: (ảnh nguồn, (x0, y0, x1, y1) trên khung chuẩn 960x540)
CROPS = {
    'ready_title': (N + 'ready_960x540.png', (10, 10, 110, 45)),          # mũi tên Back + chữ "Ready" góc trên trái
    # chữ "Start" trên nút xanh. Cắt ở màn Ready không có nút Quick Battling (nút Start rộng hơn, chữ lệch phải) vì mẫu
    # này khớp ảnh cũ có nút sấm sét tốt hơn mẫu cắt từ quick_battling_off (thấp nhất 0.77 so với 0.74)
    'start_btn': (N + 'ready_960x540.png', (826, 480, 901, 513)),
    # bàn cốt truyện chưa qua lần đầu (11/12): nút Start phát sáng vàng, ghi "Start Quest". Chưa có ảnh gốc: ảnh giả
    # lập cũ 966x543 thu về 960x540
    'start_quest_btn': ('emu_20261211/ready_start_quest.png', (815, 479, 911, 512)),
    'auto_on': (N + 'ready_960x540.png', (545, 397, 662, 421)),             # công tắc AUTO đang bật (xanh, núm bên phải)
    # ô Supporter trống (chưa chọn supporter): màn Ready khi đó không có công tắc AUTO. Ảnh người dùng 25/11 là ảnh
    # gốc 960x540 -> cắt 1:1
    'no_supporter': ('user_20261125/ready_no_supporter.png', (566, 331, 636, 393)),
    # dòng "You can purchase Energy with the following currencies.": chung cho popup "Purchase Energy" (bấm dấu +)
    # và "Insufficient Energy" (bấm Start khi thiếu Energy) - tiêu đề hai popup khác nhau
    'pe_subtitle': (N + 'purchase_energy_960x540.png', (292, 173, 672, 195)),
    'pe_leif': (N + 'purchase_energy_960x540.png', (295, 240, 354, 296)),   # icon Leif (lựa chọn trái)
    'pe_stone': (N + 'purchase_energy_960x540.png', (509, 240, 568, 296)),  # icon Skystone (lựa chọn phải), cùng cỡ
    'pe_buttons': (N + 'purchase_energy_960x540.png', (327, 393, 637, 435)),  # cặp nút Cancel / Buy
    'clear_text': (N + 'clear_960x540.png', (392, 320, 575, 348)),         # chữ "CLEAR" khi thắng (chạm để qua)
    # bàn không có Stage Mission / phần thưởng (Side Story Hard, 26/11): chữ CLEAR nhỏ hơn, nằm cao hơn. Chưa có ảnh
    # gốc: ảnh cũ 966x543 thu về 960x540
    'clear_text_top': ('live_20261126_hard/clear_top.png', (397, 195, 569, 233)),
    'result_confirm': (N + 'result_960x540.png', (817, 475, 935, 515)),     # nút Confirm màn MVP
    'result_details': (N + 'result_960x540.png', (700, 475, 805, 515)),     # nút Battle Results cạnh Confirm
    'try_again': (N + 'try_again_960x540.png', (857, 483, 920, 508)),       # chữ "Try again" sau màn MVP
    'leave_lobby': (N + 'try_again_960x540.png', (19, 473, 254, 519)),      # nút Leave / Lobby cùng màn
    'supporter_title': (N + 'select_supporter_960x540.png', (169, 60, 349, 90)),   # "Select Supporter"
    'select_team': (N + 'select_supporter_960x540.png', (761, 483, 864, 511)),     # chữ "Select Team"
    # màn thông tin bàn đánh (Episode ... -> chọn bàn): nút Ready xanh + 2 nút vuông bên trái nó (cân, danh sách). Hai
    # nút trong suốt, nền là ảnh của bàn: chỉ lấy phần biểu tượng (100x34, mẫu cũ 118x48 gồm cả viền nút) để ảnh nền
    # sáng của bàn trên ảnh gốc không làm mẫu lệch khỏi bàn nền tối (Episode 3: 0.83 thay vì 0.70)
    'stage_ready': (N + 'stage_info_story_960x540.png', (800, 482, 945, 512)),
    'stage_icons': (N + 'stage_info_story_960x540.png', (621, 481, 721, 515)),
    # màn Select Supporter đang tải danh sách (nút Select Team đã hiện nhưng chưa nên bấm). Chưa có ảnh gốc: ảnh cũ
    # 966x543 thu về 960x540
    'supporter_loading': (R2 + '0003_162418_screen.png', (332, 343, 527, 366)),
    # màn xếp đội ở chế độ Quick Battling: nút "Quick Battling" thay cho Start + nút sấm sét đang bật (nền trắng)
    'quick_btn': (N + 'quick_battling_960x540.png', (812, 475, 879, 517)),
    'quick_toggle_on': (N + 'quick_battling_960x540.png', (903, 472, 949, 520)),
    # popup "Friend" (gửi lời mời kết bạn tới supporter vừa giúp): tiêu đề + dòng giải thích + Cancel / Send
    'friend_title': (N + 'friend_request_960x540.png', (437, 114, 522, 146)),
    'friend_text': (N + 'friend_request_960x540.png', (332, 177, 627, 213)),
    'friend_buttons': (N + 'friend_request_960x540.png', (322, 373, 637, 420)),
    # dòng "Tap to close." + mũi tên của popup báo tin (25/11: Hero Friendship Level Increase đè lên màn MVP). Chưa có
    # ảnh gốc: ảnh cũ 966x543 thu về 960x540
    'tap_close': ('live_20261125_popups/friendship_level_up.png', (520, 366, 616, 408)),
    # cảnh truyện giữa lúc auto: nút "Skip >" góc trên phải; popup xác nhận bỏ qua. Nút Skip cắt 1:1 từ ảnh gốc
    # 960x540 của người dùng 26/11 (cảnh tối): mẫu cắt trên nền trời sáng của story_dialog 12/12 sáng hơn hẳn, cảnh tối
    # khi đó bị coi là đang bị popup phủ (độ sáng < COVERED_BRIGHT so với mẫu)
    'skip_btn': ('user_20261126_story/story.png', (887, 16, 946, 42)),
    'skip_text': (N + 'skip_popup_960x540.png', (342, 229, 617, 257)),
    'skip_buttons': (N + 'skip_popup_960x540.png', (319, 320, 642, 370)),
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
