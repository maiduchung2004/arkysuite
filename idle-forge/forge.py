"""Idle Forge - engine tự chơi sự kiện "Artena's Idle Forge" của Epic Seven bản Steam (PC client).

- Chụp màn hình ngầm bằng PrintWindow, click ngầm bằng PostMessage (shared/steam_window.py, giống Auto Repeat Battle).
- Mọi tọa độ tính trên khung chuẩn BASE_W x BASE_H (shared/base_frame.py) rồi quy đổi theo kích thước cửa sổ hiện tại.
- Việc làm (theo thứ tự ưu tiên; mỗi việc có công tắc trong Settings, mặc định bật):
    bán đồ khi kho đầy (huy hiệu "Full") hoặc số đồ đạt ngưỡng sell_at (dòng "N/cap" trên ô kho) -> mở kho -> Sell All,
    bấm vòng FEVER khi đủ 100% và Artena còn thể lực, nhận thưởng Mission khi thẻ sáng viền,
    nhận thưởng Request (tab Daily Delivery) khi nút Request có chấm cam: mở popup, bấm vào thẻ đã xong (chấm cam)
    trái nhất (game nhận hết các thẻ đã xong cùng lúc), đóng popup. Không bao giờ bấm tab Special Delivery. Thẻ đã nhận
    có dấu "Complete" xanh và bị dời về cuối danh sách: chỉ khi thẻ trái nhất cũng "Complete" (mọi thẻ trong ngày đã
    nhận) mới nhớ ngày (request_day) và không mở lại tới giờ reset của máy chủ; chưa thì nút có chấm lại là nhận tiếp
    (mở mà không có gì để nhận trong khi chấm trên nút vẫn còn: chờ lâu dần 5 / 10 / 20 / 30 phút). Banner phần thưởng
    của game đè lên hai tab sau khi nhận: vẫn là popup Request (dòng chân popup), không bấm gì tới khi thấy lại tab,
    nâng cấp thẻ có mũi tên cam tới khi hết,
    bấm Challenge khi đủ 4/4 điều kiện, đã mua hết nâng cấp và nút sáng (từ lúc bấm tới khi có kết quả không bấm gì,
    kể cả FEVER). Thắng -> Confirm. Thua (Đại ca chọn 17/12) -> Back, mở bảng Upgrade xem còn thẻ có giá không (kể cả
    khi nút Upgrade không có mũi tên): còn thì chờ đủ tiền mua nốt rồi mới đánh lại; mọi thẻ đã "Complete" / "Unlocks at
    Lv. N" thì lần thua sau bấm Retry (và Confirm nếu game hỏi lại) tới khi thắng. Lần thua đầu sau một trận thắng luôn
    bấm Back. Thua LOSS_STREAK_MAX lần liên tiếp: bấm Back rồi dừng báo lỗi.
- Nguyên tắc an toàn (AGENTS.md mục 2): chỉ bấm khi nhận ra đúng màn hình; gặp popup lạ, mất kết nối, cảnh báo của game
  hay bấm mà kết quả khác dự kiến thì dừng ngay (lưu ảnh vào logs/).
- Bấm tới khi được (Đại ca chọn 13/12): game bỏ qua một cú bấm (hết thời gian chờ của bước mà chưa thấy tác dụng) thì
  chụp ảnh mới và chỉ bấm lại khi ảnh đó vẫn qua đúng phép kiểm của cú bấm đầu (cùng màn, nút vẫn sẵn sàng, chưa có gì
  cú bấm đầu làm đổi đã đổi); thấy gì khác thì không bấm, để vòng chính / phần xử lý sẵn có lo. Mỗi bước tối đa
  MAX_TAP_TRIES cú bấm (kể cả cú đầu), cú thứ MAX_TAP_TRIES vẫn bị bỏ qua mới dừng báo lỗi. Ảnh ngay trước cú bấm đầu
  sai phép kiểm thì nhìn thêm tối đa LOOK_AGAIN giây trước khi báo "màn hình đã đổi" (về màn Rèn / popup đã biết: để
  sau, không lỗi). Vùng cấm được kiểm trước mọi cú bấm, kể cả cú bấm lại.
  Có danh sách vùng cấm bấm (FORBIDDEN_ZONES: Exchange, nút quay lại, "?", Retry trừ bước bấm Retry khi thua mà đã mua hết nâng cấp, thẻ Mission trừ bước nhận thưởng, nút Request trừ bước mở popup để nhận thưởng...) kiểm trong click().
"""
from __future__ import annotations

import collections
import csv
import ctypes
import json
import os
import random
import sys
import threading
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone

import cv2
import numpy as np
import win32api
import win32con

from i18n import t      # i18n.py tự thêm shared/ vào sys.path
import steam_window
from adb_game import restore_emulator     # giả lập (adb_game.AdbGame): mở lại cửa sổ bị thu nhỏ
from bot_base import DiagBuffer, VisionMixin, prepare_emulator
from checklist import SERVERS, period    # giờ reset hằng ngày của từng máy chủ (dùng chung với Checklist của hub)
from usage_stats import RETRY_COOLDOWN as ACTIVITY_RETRY    # báo mốc thống kê sử dụng lại sau 15 phút
# app.py, build_assets.py, tests nhập các tên này từ forge
from steam_window import BASE_H, BASE_W, imread, imwrite, keep_awake  # noqa: F401

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get('ARKYSUITE_DATA') or ROOT         # bản .exe của Arkysuite: %LOCALAPPDATA%\Arkysuite\idle-forge
ASSETS = os.path.join(ROOT, 'assets')
LOGS = os.path.join(DATA, 'logs')
SETTINGS = os.path.join(DATA, 'settings.json')
HISTORY = os.path.join(LOGS, 'history.csv')
DIAG = os.path.join(LOGS, 'diag')

# ---------------------------------------------------------------- Bố cục (khung chuẩn BASE_W x BASE_H, đo 11/12 trên calib/;
# đổi sang khung chuẩn mới 13/12: vùng tìm mẫu nới ra ngoài, điểm bấm làm tròn, vùng cấm không thu nhỏ, các mốc đo lại trên
# ảnh chụp gốc Steam 13/12, nay trong calib/epic_seven_1.0.1053)
# Màn Rèn: chữ "Artena's Idle Forge" góc trên trái + nhãn "Crafting Info" ở đáy (bảng Upgrade che nhãn này)
TITLE_REGION = (24, 0, 234, 50)
CRAFTING_LABEL_REGION = (213, 452, 333, 498)
# Bảng Upgrade (trượt lên từ đáy, phần trên màn Rèn vẫn sáng): chữ "Upgrade" giữa đầu bảng
UPGRADE_HEADER_REGION = (397, 193, 557, 239)
# Popup có dòng "Tap to close." dưới đáy: tiêu đề từng loại
TAP_CLOSE_REGION = (377, 492, 587, BASE_H)
STORAGE_TITLE_REGION = (417, 54, 542, 100)
SELL_ALL_REGION = (417, 442, 547, 493)
LEVELUP_TITLE_REGION = (377, 89, 587, 145)
CRAFTING_TITLE_REGION = (412, 104, 552, 145)
REQUEST_TAB_REGION = (298, 67, 468, 110)
# Popup Request: nửa trái dòng chân popup "The Daily Delivery list resets daily..." (mẫu request_footer 218x19 ở x 302
# y 428). Ngay sau khi nhận, banner phần thưởng của game nằm đè lên hai tab vài giây (chạy thật 13/12: request_tab 0.15)
# nhưng không che dòng này. Đo 13/12 trên mọi ảnh calib (8200 ảnh): mọi ảnh popup Request (11 cỡ, cả thẻ khoá / đã nhận /
# hết thẻ và ảnh có banner) >= 0.94, sáng 1.0 lần mẫu; ảnh khác sáng <= 0.30; popup Request bị hộp thoại đổi ngày phủ
# tối 0.99 nhưng độ sáng 0.15 (không tính)
REQUEST_FOOTER_REGION = (277, 408, 545, 467)
CHALLENGE_TITLE_REGION = (387, 104, 577, 145)
# Nút Challenge trong popup: nửa trên nút (nền) và vùng chữ
CHALLENGE_BTN_BAND = (398, 450, 562, 465)
CHALLENGE_BTN_TEXT = (437, 463, 523, 487)
# Huy hiệu đỏ "Full" trên ô kho (góc dưới phải)
FULL_BADGE_REGION = (636, 417, 766, 463)
# Dòng số đồ trong kho "N/cap" trên ô kho (canh phải, chữ tối trên nền kem; kho đầy thì N đỏ). Đo trên ảnh gốc 13/12
# (4 cỡ cửa sổ + điện thoại): biểu tượng kho hết ở 631, dòng dài nhất "1079/1415" bắt đầu ở 637-638 nên mép trái 633 (cửa sổ
# chữ đầu cần thêm 4 điểm bên trái); chữ số ở hàng 462-475, viền ô kho ở 453 và 487, vật khác bên phải ở 732. Mép trên
# 459: mũi nhọn của huy hiệu "Full" (kho đầy) chạm xuống tới hàng 458
STORAGE_COUNT_REGION = (633, 459, 729, 486)
# Vòng FEVER: chữ "100%" (khoá hoặc < 100% thì không khớp)
FEVER_TEXT_REGION = (730, 475, 820, 518)
# Đang Fever: viền lửa cam dọc đáy màn hình (đo 11/12: tỉ lệ điểm cam ở hàng đáy)
FEVER_GLOW_ROWS = (530, BASE_H)
FEVER_GLOW_X = (298, 616)
# Mũi tên cam trên nút Upgrade bên trái (có thứ mua được); nhấp nháy và nhảy lên xuống vài px
UPGRADE_BADGE_BOX = (50, 283, 81, 326)
UPGRADE_NEW_BOX = (12, 310, 38, 336)
# 4 chấm điều kiện Challenge dưới chữ "Challenge" (xanh lá = đã đạt). Đo 13/12 (ảnh gốc 4 cỡ, ảnh Challenge 1280x720 4/4): tâm
# 452.5 / 470.5 / 488.5 / 506.6, hàng 114, cách nhau 18
CHALLENGE_DOTS = ((452, 114), (470, 114), (489, 114), (507, 114))
RETRY_REGION = (39, 442, 145, BASE_H)       # nút tròn "Retry" góc dưới trái màn đang đánh Challenge
RESULT_TITLE_REGION = (536, 114, 766, 199)  # chữ "Failed" / "Success" của popup kết quả Challenge
RESULT_BUTTONS_REGION = (377, 358, 587, 428)  # hàng nút Back / Retry / Confirm của popup kết quả (so khung: nút đã hiện xong)
# Hộp thoại hỏi lại "Promotion Challenge again?" (Cancel / Confirm, dải xanh giữa màn): mẫu retry_ask (chữ câu hỏi, 188x20
# ở x 466 y 234 tính theo cột giữa). Nhóm giữa: khung rộng hơn BASE_W dời + c. screen() vẫn đọc 'covered'; chỉ vòng chính
# đọc hộp thoại này trong khoảng chờ sau cú bấm Retry. Đo 17/12 (cột giữa của ảnh 2340 / 2400x1080, ảnh duy nhất có hộp
# thoại): 1.000 sáng 1.00 / 0.995 sáng 0.64 (đang mờ dần); mọi ảnh calib khác (~8500, cả lỗi kết nối) <= 0.553
RETRY_ASK_REGION = (436, 214, 684, 274)
RETRY_ASK_THRESHOLD = 0.80
# Màn mở đầu Challenge (cái đe hồng + búa giữa màn Rèn phủ tối, trước / xen giữa đếm ngược 3-2-1): mẫu challenge_intro
# (cái đe, 54x30 ở x 450 y 272). Đo 13/12 (BlueStacks 4:3 / 16:10 và bản ghi rec_b): màn mở đầu 0.70-1.00, độ sáng
# 0.85-1.20 lần mẫu; mọi ảnh calib khác <= 0.56 và độ sáng <= 0.61
CHALLENGE_INTRO_REGION = (425, 245, 530, 330)
INTRO_THRESHOLD = 0.75
# Nút Request bên trái: chấm cam tròn ở góc trên trái nút khi có thẻ Daily Delivery đã xong (huy hiệu "N" cam có chữ
# trắng là thứ khác: không tính)
REQUEST_DOT_BOX = (16, 390, 42, 414)
# Popup Request, tab Daily Delivery: thẻ đã xong (N/N) có chấm cam ở góc trên trái ô thưởng, chấm nằm trên dải này
# (danh sách có thể đã bị kéo ngang nên dò chấm trên cả dải); thẻ chưa xong / đã nhận ("Complete") không có chấm
REQUEST_BAND = (99, 325, 863, 346)
# Popup Request: tab đang chọn có nền trắng trung tính, tab còn lại nền be (đỏ hơn xanh dương). Đo 12/12 (PC và điện
# thoại, tab Daily Delivery đang chọn): ô trong tab Daily Delivery R-B 0-2, ô trong tab Special Delivery R-B 14. Chỉ đọc
# chấm thẻ khi tab Special Delivery "ấm" hơn tab Daily Delivery ít nhất REQUEST_TAB_WARM_GAP (tab Daily Delivery đang chọn)
REQUEST_DAILY_PATCH = (437, 85, 467, 94)      # nền tab Daily Delivery, bên phải chữ
REQUEST_SPECIAL_PATCH = (641, 85, 666, 94)    # nền tab Special Delivery, bên phải chữ
REQUEST_TAB_WARM_GAP = 6
# Popup Request: thẻ đã nhận có dấu "Complete" (nhãn xanh lá dưới hình tròn) và bị dời về cuối danh sách, nên thẻ trái
# nhất "Complete" = mọi thẻ Daily Delivery trong ngày đã nhận. Mẫu request_complete (84x19, chữ "Complete" trên nhãn
# của thẻ 1, x 141 y 259) dò quanh đúng chỗ của thẻ 1 khi danh sách chưa kéo ngang (+-6 px), và cả thẻ 2-4 (dời đúng
# khoảng cách giữa các tâm thẻ 182 / 341 / 499 / 657; thẻ 5 bị mép popup cắt ở 2400 / 2520 nên bỏ): cả 4 phải
# "Complete", nên thẻ vừa nhận hiện dấu tại chỗ trước khi dời về cuối mà thẻ bên cạnh chưa xong thì không khoá ngày.
# Danh sách kéo ngang (thẻ 1 chưa xong bị đẩy khuất) thì không thấy, không khoá ngày (an toàn). Chưa kiểm chứng: game
# đưa danh sách về đầu mỗi lần mở popup (tool không bao giờ kéo; người chơi kéo đúng bội số bề rộng thẻ +-6 px rồi game
# giữ chỗ kéo khi mở lại mới có thể khoá nhầm). Đo 13/12 (BlueStacks 11 cỡ, Steam 4 cỡ, u08 / u10): thẻ Complete 0.78-1.00
# (điểm tuỳ thẻ và chỗ, chỗ khớp vẫn đúng tâm), thẻ chưa xong / khoá / có chấm / danh sách kéo ngang trên popup <= 0.06
REQUEST_COMPLETE_REGION = (135, 253, 231, 284)
REQUEST_COMPLETE_SLOTS = (0, 159, 317, 475)    # độ dời của REQUEST_COMPLETE_REGION tới thẻ 1, 2, 3, 4
REQUEST_COMPLETE_THRESHOLD = 0.5
REQUEST_CARDS_REGION = (99, 160, 863, 415)    # các thẻ của popup Request (so khung hình để biết danh sách đã đứng yên)
# thẻ Mission góc trên phải: (x0, y0, x1, y1) của thẻ, và dải viền sáng bên ngoài thẻ (ngoài, trong)
# (mép dưới phía trong 135 chứ không 134: hàng 134 là viền sáng của chính thẻ trên ảnh thu nhỏ hai lần, vd. u07 của nhóm 'user')
MISSION_CARD = (740, 55, 939, 129)
MISSION_RING = ((725, 42, 951, 141), (732, 49, 944, 135))
DOT_R = 3
# Bảng Upgrade: hàng nút giá của các thẻ; thẻ mua được có mũi tên cam ở mép phải nút giá
PRICE_ROW_REGION = (0, 437, BASE_W, 493)
CARD_HALF_W = 80                           # thẻ rộng ~145 px, cách nhau ~169 px
CARD_ROWS = (273, 497)
PANEL_REGION = (0, 239, BASE_W, 507)          # vùng các thẻ (so khung hình để biết danh sách đã đứng yên)
# Còn thẻ nâng cấp chưa mua không (upgrades_left): trên hàng nút giá, thẻ có giá (vàng hay đỏ) có đồng xu bạc ở đầu
# trái nút giá (mẫu price_coin, tâm = mốc a của thẻ), thẻ chờ lên cấp có ổ khoá trắng ở a + 2 ("Unlocks at Lv. N", mẫu
# upgrade_lock), thẻ đã xong có chữ "Complete" ở a + 75 (mẫu upgrade_complete), mũi tên cam ở a + 91. Các thẻ cách nhau
# CARD_PITCH ở mọi cỡ. Đo 17/12 (mọi ảnh bảng Upgrade của calib, 15 cỡ, cả bản ghi rec_a / rec_b / rec_c): đỉnh khớp xu
# >= 0.92 hoặc <= 0.69; ổ khoá >= 0.855 hoặc <= 0.73 (thẻ loé sáng lúc mua, bản ghi rec_b); "Complete" >= 0.835 (2400 /
# 2520 mờ hơn, 16:9 >= 0.96) hoặc <= 0.62
PRICE_COIN_THRESHOLD = 0.80
UPGRADE_LOCK_THRESHOLD = 0.80
UPGRADE_COMPLETE_THRESHOLD = 0.70
PRICE_PEAK_GAP = 60                         # hai chỗ khớp trên hàng nút giá cách nhau ít nhất ngần ấy (bỏ quanh chỗ đã thấy)
CARD_PITCH = 168.75
CARD_ANCHOR_DX = {'coin': 0, 'lock': 2, 'complete': 75, 'arrow': 91}    # tâm mẫu - mốc a của thẻ
CARD_SLOT_TOL = 6                           # mốc lệch chỗ thẻ tối đa ngần ấy px vẫn tính là của thẻ đó
CARD_PILL = (-16, 107)                      # nút giá của thẻ: a - 16 .. a + 107
MIN_FULL_SLOTS = 3                          # "đã mua hết" cần ít nhất ngần ấy thẻ thấy trọn
# Biên ngang của bảng (đọc lúc gọi: export_forge.apply_layout dời trên khung rộng): chỗ khớp phải có tâm trong
# UPGRADE_PANEL_X; thẻ thấy trọn khi nút giá nằm trong UPGRADE_PANEL_INNER_X (lòng bảng, đo ở hàng sáng y 515 trên 16:9)
UPGRADE_PANEL_X = (0, BASE_W)
UPGRADE_PANEL_INNER_X = (18, 941)
STORAGE_PANEL = (189, 60, 775, 497)           # popup kho: dòng "N/cap", danh sách đồ, tổng tiền (so khung hình)
STORAGE_COUNT_STRIP = (420, 94, 540, 122)     # dòng "N/cap" trên đầu popup kho

# Điểm bấm
STORAGE_TAP = (668, 468)                   # ô kho (dòng "N/380")
SELL_ALL = (BASE_W // 2, 466)
UPGRADE_BTN = (47, 338)
UPGRADE_CLOSE = (646, 159)                 # chỗ trống phía trên bảng Upgrade (ngoài bảng): đóng bảng
CHALLENGE_LABEL = (BASE_W // 2, 98)              # chữ "Challenge" trên màn Rèn: mở popup Promotion Rewards
CHALLENGE_BTN = (BASE_W // 2, 474)               # nút Challenge trong popup
BACK_BTN = (437, 390)                      # nút "Back" của popup "Promotion Challenge Failed" (Retry ở bên phải)
# nút "Retry" của popup "Promotion Challenge Failed" (tâm biểu tượng 526,383 ở mọi cỡ, cách Back 89 px): chỉ bấm khi
# thua mà mọi thẻ nâng cấp đã mua hết, với allow=('retry_popup',). Ô bấm lệch (516-536, 382-398) nằm trọn trong vùng
# 'retry_popup', cách mép phải vòng tròn Back (464) 52 px
RETRY_BTN = (526, 390)
# nút "Confirm" của hộp thoại hỏi lại "Promotion Challenge again?" (nút Confirm 487-634 x 324-366, Cancel 325-473): không
# nằm trong vùng cấm nào; chỉ bấm trong khoảng chờ sau cú bấm Retry (đo trên ảnh 2340x1080, cột giữa: x + c)
RETRY_CONFIRM_BTN = (560, 345)
CONFIRM_BTN = (BASE_W // 2, 388)                 # nút "Confirm" của popup "Promotion Challenge Success"
MISSION_TAP = (838, 91)                    # giữa thẻ Mission: nhận thưởng (chỉ khi thẻ sáng viền)
REQUEST_TAP = (54, 418)                    # nút Request: mở popup (chỉ khi nút có chấm cam)
# thẻ Request đã xong: bấm vào hình món đồ, tâm thẻ = chấm + REQUEST_CARD_DX. Hoành độ tối đa và độ lệch ngẫu nhiên giữ
# cú bấm ngoài vùng cấm 'skills' (x >= 860) và mũi tên 'popup_prev' / 'popup_next' (y >= 238) của các popup khác
REQUEST_CARD_DX, REQUEST_CARD_Y, REQUEST_CARD_MAX_X = 22, 227, 839
FEVER_TAP = (773, 483)
PRICE_TAP_DX, PRICE_TAP_Y = -8, 470        # bấm vào nút giá, ngay trái mũi tên cam
SCROLL_Y, SCROLL_FROM, SCROLL_TO = 398, 795, 119     # kéo ngang danh sách thẻ sang trái (xem các thẻ bên phải)
# lệch ngẫu nhiên tối đa (x, y) khi bật "Vị trí click ngẫu nhiên", theo cỡ từng nút
SPREAD = {'storage': (25, 5), 'sell_all': (40, 8), 'upgrade_btn': (8, 8), 'close_upgrade': (10, 8),
          'challenge_label': (25, 5), 'challenge_btn': (35, 6), 'fever': (8, 8), 'price': (6, 4),
          'tap_close': (20, 3), 'back_btn': (10, 8), 'confirm_btn': (12, 6), 'mission': (30, 10),
          'request_btn': (8, 8), 'request_card': (20, 10), 'retry_btn': (10, 8), 'retry_confirm': (20, 6)}

# Vùng cấm bấm (x0, y0, x1, y1): mọi cú bấm đều được kiểm, rơi vào đây thì dừng (BotError) thay vì bấm.
FORBIDDEN_ZONES = {
    'back': (0, 0, 45, 50),                # mũi tên quay lại góc trên trái
    'help': (210, 2, 257, 47),             # nút "?"
    'mission': (730, 44, 955, 145),        # thẻ Mission: chỉ bước nhận thưởng được bấm (allow=('mission',))
    'exchange': (34, 452, 135, BASE_H),     # Exchange: tiêu Gold coin
    'request': (9, 382, 90, 460),          # nút Request: chỉ bước mở popup để nhận thưởng được bấm (allow=('request',))
    'skills': (860, 223, 931, 390),        # 3 vòng kỹ năng bên phải
    'strike': (826, 397, BASE_W, BASE_H),      # nút Strike / Auto Forging
    'popup_prev': (84, 238, 145, 319),     # mũi tên "<" / ">" của popup Promotion Rewards
    'popup_next': (814, 238, 880, 319),
    'retry_popup': (496, 358, 562, 428),   # nút "Retry" của popup Challenge thua: chỉ RETRY_BTN, allow=('retry_popup',)
}
# Nút "Retry" góc dưới trái màn đang đánh Challenge (61-121, 459-524) nằm trong vùng 'exchange' nên cũng bị cấm.
# tên vùng cấm trong lỗi err_forbidden_tap (khoá i18n)
ZONE_KEYS = {'back': 'zone_back', 'help': 'zone_help', 'mission': 'zone_mission', 'exchange': 'zone_exchange',
             'request': 'zone_request', 'skills': 'zone_skills', 'strike': 'zone_strike',
             'popup_prev': 'zone_popup_prev', 'popup_next': 'zone_popup_next', 'retry_popup': 'zone_retry_popup'}
# Bảng Upgrade che các nút dưới đáy màn Rèn: khi bảng đang mở chỉ kiểm các vùng vẫn hiện phía trên bảng
UPGRADE_ZONES = ('back', 'help', 'mission')

SCREEN_THRESHOLD = 0.75
TITLE_THRESHOLD = 0.65     # chữ tiêu đề màn Rèn khi bị popup phủ tối / che một phần vẫn khớp >= 0.70 (đo 0.71-0.79)
COVERED_BRIGHT = 0.7       # mốc màn Rèn bị popup phủ tối: độ sáng < 70% mẫu
ARROW_THRESHOLD = 0.65     # mũi tên cam trên nút giá: mũi tên nhấp nháy, lúc mờ nhất chỉ khớp 0.73-0.81 (chạy thật 11/12),
#                            BlueStacks 960x540 lúc mờ chỉ 0.69-0.73 (13/12); thẻ khoá / không mũi tên tới 0.61 nhưng không
#                            có điểm cam (ARROW_ORANGE lọc)
ARROW_LOOK = 0.8           # không thấy mũi tên nào: nhìn thêm ngần ấy giây rồi mới kết luận (lúc mờ nhất < 0.3 s)
ARROW_ORANGE = 0.06        # ... và tỉ lệ điểm cam tối thiểu (mũi tên mờ nhất 0.10; thẻ không mũi tên 0.00)
# ... và trung bình kênh xanh lá của các điểm cam đó tối thiểu ngần ấy: mũi tên cam có lõi vàng, chữ giá đỏ (thẻ chưa đủ
# tiền) thì không. Không có luật này chữ giá đỏ khớp 0.69-0.72 với 6-9% điểm cam: 4-5 mũi tên giả mỗi ảnh. Đo 17/12 trên
# mọi ảnh upgrade_* của calib (15 cỡ, cả lúc mũi tên mờ nhất), bảng Upgrade của regressions và các bản ghi rec_a / rec_b /
# rec_c (điện thoại): mũi tên thật 150.3-182.7 (điện thoại 156-164; tổng 490 mũi tên); chữ giá đỏ 84.4-86.6 (83 chỗ)
ARROW_GREEN = 120
FEVER_THRESHOLD = 0.88     # chữ "100%": đo 0.96-1.00; 88% / 73% / ... / 0%: <= 0.72
RETRY_THRESHOLD = 0.85     # nút "Retry" màn đánh Challenge: đo 1.00; icon Exchange của màn Rèn 0.59-0.69
FULL_THRESHOLD = 0.80      # huy hiệu "Full": đo 0.98-1.00; không có: <= 0.31
# Đọc số đồ trong kho: độ đậm = 255 - kênh xanh lá (chữ xám đậm và chữ đỏ đều đậm); tách ký tự theo cột có điểm đậm;
# mỗi ký tự so (sau làm mờ Gauss 3x3, sigma 0.8, TM_CCOEFF_NORMED) với mọi mẫu trong assets/storage_digits.png, lệch
# +-1 px. Đo trên ~860 khung (PC, điện thoại): mọi lần đọc được đều đúng; số bay lên (+16,000...) che dòng số
# thì không đọc được (bỏ qua, xem lại lần sau).
DIGIT_CHARS = '0123456789/'
DIGIT_W, DIGIT_ROWS = 11, (3, 23)   # cửa sổ một ký tự: rộng 11, hàng 3..23 của STORAGE_COUNT_REGION
# cột có điểm đậm hơn ngưỡng này thuộc một ký tự. Đo 13/12 ở khung chuẩn mới: cột giữa chữ số và dấu "/" (vd. "4/",
# "6/") đậm tới ~105 (khung cũ 83, sát ngưỡng cũ 85: hai ký tự dính nhau, không đọc được); cột nhạt nhất của một nét
# chữ >= ~125. Ngưỡng 115 ở giữa: 110-120 đọc như nhau trên ~890 khung calib, 100 lại dính, 130 tách đôi chữ "5"
DIGIT_INK = 115
DIGIT_MAX_W = 12                    # ký tự rộng hơn: dính chữ khác / bị che -> không đọc
DIGIT_MIN = 0.85                    # độ khớp tối thiểu của ký tự tốt nhất (đo >= 0.88 khi đọc đúng)
DIGIT_MARGIN = 0.08                 # và phải hơn ký tự thứ hai ngần ấy (5 / 6 gần nhau nhất)
BADGE_MIN_PIXELS = 25      # mũi tên cam trên nút Upgrade: đo 98-230 điểm cam khi có (kể cả lúc nhấp nháy), 0-2 khi không
GLOW_ORANGE = 0.20         # đang Fever: tỉ lệ điểm cam ở đáy màn hình, đo 0.42-0.66; không Fever: 0.00
# Thẻ Mission nhận được thưởng: viền sáng kem / vàng nhấp nháy quanh thẻ. Tỉ lệ điểm sáng ấm trên dải MISSION_RING, đo
# 12/12 trên ~4100 khung (bản ghi 1280 thu về khung chuẩn) và ảnh người dùng: nhận được 0.20-0.53 (kể cả lúc viền mờ nhất); chưa
# nhận được 0.09-0.14.
MISSION_GLOW = 0.17
# Chấm cam của Request: đỏ cao, xanh lá vừa, xanh dương thấp. Đo 12/12: chấm trên thẻ popup BGR ~(13, 87, 221), ~50-59
# điểm (PC); chấm trên nút Request (điện thoại) BGR ~(42, 96, 208), ~45 điểm; thẻ chưa xong / đã nhận: 0 điểm.
# Huy hiệu "N" trên nút Request (u01): 74-80 điểm cam nhưng có 21-22 điểm trắng (chữ N); chấm thật: 0 điểm trắng.
REQUEST_DOT_MIN = 15       # nút Request: tối thiểu ngần ấy điểm cam trong REQUEST_DOT_BOX
REQUEST_DOT_WHITE = 5      # ... và ít hơn ngần ấy điểm trắng (không phải huy hiệu "N")
REQUEST_CARD_DOT_MIN = 20  # chấm trên thẻ popup: mỗi đốm cam liền nhau trên REQUEST_BAND có ít nhất ngần ấy điểm
MISSION_CHANGED = 18.0     # sau khi bấm thẻ Mission: chênh lệch trung bình trong thẻ trên mức này = đã nhận (viền nhấp
                           # nháy chỉ đổi <= 14; nhận thưởng 24-40)
# Nút Challenge trong popup: chưa có ảnh nút sáng thật. Đo 11/12: nút xám (3/4) nền 199, độ bão hoà 16, 0 điểm chữ
# trắng; nút Sell All cùng kiểu (nâu, chữ trắng) nền 106, bão hoà 83, 171 điểm trắng. Sáng = cả ba điều kiện LIT; xám =
# cả hai điều kiện OFF; giữa hai mức = không chắc: không bấm, chỉ ghi log.
BTN_LIT_MEAN, BTN_LIT_SAT, BTN_LIT_WHITE = 140, 45, 60
BTN_OFF_MEAN, BTN_OFF_SAT = 175, 30

# Thời gian (giây)
SETTLE_DEFAULT = 0.15      # chờ trước mỗi cú bấm
STAMINA_REGION = (219, 323, 308, 413)      # vòng thể lực (xanh) quanh chân dung Artena, cạnh đe
STAMINA_MIN = 150          # số điểm xanh của vòng dưới mức này (~1/4 vòng đầy ~620) = Artena mệt / sắp mệt: không bấm FEVER.
                           # Chạy thật 11/12: game bỏ qua FEVER khi mệt (0-17 điểm) và cả lúc vòng vừa cạn; vòng cạn ~62 điểm/s
STAMINA_MAX = 850          # trên mức này: cả cảnh bị ánh xanh (hiệu ứng kỹ năng sét, đo 1405 trên điện thoại), không tin được
                           # -> coi như chưa hồi, xem lại sau. Vòng đầy: PC 622-721, điện thoại 636
TIRED_RECHECK = 0.5        # FEVER đủ mà Artena đang mệt: xem lại sau ngần ấy giây (mệt ~3-4 s mỗi chu kỳ ~13 s)
FEVER_CONFIRM = 2.0        # sau khi bấm FEVER: chờ viền lửa tối đa ngần ấy giây (đo 11/12: lửa hiện sau ~0.7 s)
FEVER_TIRED_MISSES = 3     # game bỏ qua FEVER vì Artena mệt ngần ấy lần liên tiếp: dừng báo lỗi (không bấm mãi)
FEVER_SETTLE = 1.0         # sau khi bật FEVER: chờ hết hoạt cảnh bật Fever (bấm ngay sau đó có lúc bị bỏ qua)
POPUP_SETTLE = 0.5         # popup vừa mở: chờ hết hiệu ứng mở (popup kết quả Challenge: phải đứng yên ngần ấy giây)
ACTION_TIMEOUT = 6.0       # chờ màn hình đổi sau một cú bấm (sau cú bấm cuối cùng của một bước)
# Bấm tới khi được (Đại ca chọn 13/12, chạy thật 13/12: game bỏ qua cú bấm Back của popup thua): mỗi bước tối đa ngần ấy
# cú bấm kể cả cú đầu; chỉ bấm lại khi ảnh mới vẫn qua đúng phép kiểm của cú đầu và chưa có gì đổi
MAX_TAP_TRIES = 5
TAP_RETRY_WAIT = 1.0       # thời gian chờ tác dụng ngắn nhất trước khi bấm lại (bước không có thời gian chờ riêng)
RESULT_RETRY_WAIT = 1.5    # popup kết quả Challenge / hộp thoại hỏi lại: bấm Back / Retry / Confirm mà ngần ấy giây
#                            vẫn còn y nguyên thì bấm lại
LOOK_AGAIN = 2.0           # ảnh ngay trước cú bấm đầu sai phép kiểm: nhìn thêm tối đa ngần ấy giây rồi mới báo màn đổi
UPGRADE_OPEN_WAIT = 1.5    # bấm Upgrade mà ngần ấy giây chưa thấy bảng (vẫn màn Rèn) thì bấm lại (đo: bảng hiện < 0.3 s)
STORAGE_OPEN_WAIT = 1.5    # bấm ô kho mà ngần ấy giây chưa thấy kho (vẫn màn Rèn, vẫn cần bán) thì bấm lại
#                            (Xiaomi 12/12: game bỏ qua cú bấm ô kho); cũng dùng cho nút Request và chữ Challenge
SELL_TIMEOUT = 8.0         # sau Sell All: chờ popup kho đóng / hết "Full"
SELL_ALL_WAIT = 3.0        # bấm Sell All mà ngần ấy giây kho vẫn y nguyên (nút Sell All còn sáng, dòng "N/cap" và danh
#                            sách không đổi, không popup nào khác) thì bấm lại. Đo bản ghi rec_b: bán xong kho đóng < 0.6 s;
#                            chưa đo trên điện thoại nên để dư (cú bấm đã nhận mà > 3 s màn không đổi sẽ bị bấm thêm)
MISSION_WAIT = 2.0         # bấm thẻ Mission mà ngần ấy giây thẻ vẫn y nguyên, vẫn sáng viền thì bấm lại
CHALLENGE_PRESS_WAIT = 1.5  # bấm nút Challenge mà ngần ấy giây popup vẫn mở, nút vẫn sáng thì bấm lại
UPGRADE_TIMEOUT = 5.0      # sau khi bấm mua một thẻ: chờ thẻ đổi (vẫn y nguyên thì bấm lại)
PANEL_STILL = 3.0          # danh sách thẻ coi là đứng yên: chênh lệch trung bình (ảnh xám) dưới mức này
PANEL_HOLD = 0.6           # ... liên tục ngần ấy giây. Đo 11/12: thẻ bắt đầu trượt <= 0.3 s sau khi mua, trượt ~1.3 s
PANEL_MAX_WAIT = 5.0
CARD_CHANGED = 6.0         # thẻ vừa bấm bị xếp lại (thẻ khác vào chỗ): chênh lệch trung bình cả vùng thẻ trên mức này
# Thẻ mua xong mà vẫn ở chỗ cũ (chưa / không bị xếp lại) chỉ đổi vài chữ, cả vùng thẻ đổi rất ít (đo 11/12 trên u11: đổi
# một chữ số của giá -> 0.2). Nên so thêm từng dải chữ (x0, y0, x1, y1 tính theo hoành độ mũi tên ax): giá (không lấy mũi
# tên nhấp nháy), chỉ số (cũng không lấy cột mũi tên: mũi tên nhảy lên tới dải này), huy hiệu "+N". Đổi một chữ số của giá -> 2.9 trên dải giá; bảng đứng yên -> <= 0.41.
CARD_STRIPS = ((-109, 455, -12, 487), (-109, 418, -14, 448), (-42, 306, -8, 330))
STRIP_CHANGED = 1.5
MAX_UPGRADE_TAPS = 100     # một lần mở bảng Upgrade mua tối đa ngần ấy lần
# Ngay trước cú bấm mua mà danh sách thẻ đã xếp lại (chạy thật 12/12: thẻ sáng chuyển lên đầu, cả hàng trượt một thẻ):
# không bấm, xem lại từ đầu; ngần ấy lần liên tiếp chưa mua được thẻ nào thì dừng như cũ (bảng cứ trượt mãi)
UPGRADE_MOVED_RETRIES = 3
UNKNOWN_POPUP_WAIT = 3.0   # màn Rèn bị phủ tối mà không phải popup đã biết quá ngần ấy giây -> dừng
UNKNOWN_WAIT = 6.0         # không nhận ra màn nào quá ngần ấy giây -> dừng
CHALLENGE_WAIT = 30.0      # sau khi bấm Challenge: chờ hoạt cảnh tối đa ngần ấy giây (màn lạ không dừng ngay); tới khi
#                            thấy màn mở đầu / màn đánh / popup kết quả (hoặc hết ngần ấy giây) không làm việc nào khác
#                            (chạy thật 13/12: một khung còn là màn Rèn 0.4 s sau cú bấm Challenge, bot đã bấm FEVER)
CHALLENGE_RUN_MAX = 40.0   # màn đang đánh Challenge (20 s + hoạt cảnh) quá ngần ấy giây -> dừng
CHALLENGE_RETRY = 60.0     # Challenge thua, bấm Back: đánh lại sau ít nhất ngần ấy giây (Đại ca chọn 12/12); bật Mua nâng
#                            cấp thì chỉ khi bảng Upgrade không còn thẻ nào có giá (đã mua hết: lần thua sau bấm Retry)
LOSS_STREAK_MAX = 10       # thua Challenge ngần ấy lần liên tiếp (chỉ thắng mới đếm lại): bấm Back rồi dừng báo lỗi
UNSURE_FIGHT_AFTER = 2     # ngần ấy lần xem bảng Upgrade liên tiếp không chắc đã mua hết (không thấy giá): vẫn đánh
#                            Challenge, thua thì bấm Back (Retry cần chắc chắn đã mua hết)
MISSION_LOOK = 0.3         # thấy thẻ Mission sáng: nhìn lại sau ngần ấy giây cho chắc rồi mới bấm
MISSION_SETTLE = 3.3       # sau khi nhận thưởng Mission: chờ hết hoạt cảnh xu bay (đo 12/12: ~3 s)
REQUEST_TIMEOUT = 5.0      # sau khi bấm thẻ Request đã xong: chờ hết chấm cam tối đa ngần ấy giây
REQUEST_CONFIRM = 0.5      # ... và chấm phải tắt liên tục ngần ấy giây mới tính là đã nhận (một khung lẻ thiếu chấm,
                           # vd. hiệu ứng chạm che chấm, không được khoá Request tới giờ reset)
REQUEST_BANNER_WAIT = 20.0  # banner phần thưởng che tab của popup Request: chờ (không bấm gì) tối đa ngần ấy giây tới khi
                            # thấy lại tab, quá thì dừng như popup lạ (chạy thật 13/12: banner nằm hơn 3 s)
REQUEST_COOLDOWN = 300.0   # Request không có gì để nhận, bấm mà không đổi, hay đã nhận mà còn thẻ chưa xong: chờ
                           # ngần ấy giây mới mở lại (chấm trên nút có lúc còn sau khi nhận, như ảnh điện thoại)
REQUEST_COOLDOWN_MAX = 1800.0  # mở liền nhau mà không có gì để nhận (chấm trên nút không tắt): chờ gấp đôi mỗi lần,
                               # 300 / 600 / 1200 / 1800 giây; nhận được hoặc thấy chấm tắt thì chờ lại từ 300
DEFAULT_SERVER = 'Global'  # máy chủ mặc định (giờ reset Request hằng ngày: checklist.SERVERS)
UPGRADE_COOLDOWN = 120.0   # mở bảng Upgrade mà không mua được gì: chờ ngần ấy giây mới thử lại
CHALLENGE_COOLDOWN = 300.0  # đủ 4/4 mà nút chưa sáng (hoặc không chắc): chờ ngần ấy giây mới mở lại popup
LOOP_SLEEP = 0.3
CHALLENGE_SLEEP = 0.8      # đang đánh Challenge: xem màn hình mỗi 0.8 s (đồng bộ Android) để nhẹ máy
MIN_CONTENT_W = 720
POINTER_STILL = 1.0
POINTER_TIMEOUT = 10.0
TAP_DELAY = (0.10, 0.20)
TAP_JITTER = 0.15
TAP_HOLD = (0.10, 0.20)
# Chẩn đoán (giống ARB): giữ ~15 giây khung hình gần nhất, lưu ra logs/diag/run_*/ khi dừng vì lỗi
RECENT_FRAMES, RECENT_EVERY = 30, 0.5
DIAG_KEEP_RUNS = 5
HISTORY_FIELDS = ['started', 'minutes', 'sold', 'upgrades', 'fevers', 'challenges', 'outcome', 'result', 'missions',
                  'requests']      # cột mới luôn thêm vào cuối: dòng cũ của history.csv vẫn đọc được

POPUPS = ('storage', 'levelup', 'crafting', 'request', 'challenge')     # popup đã biết, đóng bằng "Tap to close."
RESULTS = ('challenge_failed', 'challenge_success')                      # popup kết quả Challenge: bấm Back / Confirm
RUNNING = ('challenge_intro', 'challenge_run')      # Challenge đã bắt đầu (màn mở đầu / màn đánh): không bấm gì
# tên màn hình trong log / lỗi (khoá i18n)
SCREEN_KEYS = {'main': 'scr_main', 'upgrade': 'scr_upgrade', 'storage': 'scr_storage', 'levelup': 'scr_levelup',
               'crafting': 'scr_crafting', 'request': 'scr_request', 'challenge': 'scr_challenge',
               'covered': 'scr_covered', 'connection': 'scr_connection', 'challenge_run': 'scr_challenge_run',
               'challenge_intro': 'scr_challenge_run',
               'challenge_failed': 'scr_challenge_failed', 'challenge_success': 'scr_challenge_success'}


def screen_text(state):
    return t(SCREEN_KEYS.get(state, 'scr_unknown'))

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    pass


class BotError(Exception):
    """Lỗi khiến bot phải dừng (popup lạ, bấm mà kết quả khác dự kiến...)."""


class StopRequested(Exception):
    """Người dùng bấm Dừng (không phải lỗi)."""


class Finished(Exception):
    """Dừng bình thường (hết giới hạn thời gian)."""


# ================================================================== Cửa sổ game
class GameWindow(steam_window.GameWindow):
    """Cửa sổ game bản Steam (shared/steam_window.py); lỗi báo bằng BotError theo ngôn ngữ của tool."""
    NO_RECT_ERROR = 'err_no_rect'

    def error(self, key):
        return BotError(t(key))

    def drag_h(self, bx0, bx1, by, steps=20):
        """Kéo ngang trên khung chuẩn từ bx0 tới bx1 ở độ cao by (cuộn danh sách thẻ của bảng Upgrade)."""
        x0, y = self._to_client(bx0, by)
        x1, _ = self._to_client(bx1, by)
        self._post(win32con.WM_MOUSEMOVE, 0, win32api.MAKELONG(x0, y))
        self._post(win32con.WM_LBUTTONDOWN, win32con.MK_LBUTTON, win32api.MAKELONG(x0, y))
        for i in range(1, steps + 1):
            x = int(x0 + (x1 - x0) * i / steps)
            self._post(win32con.WM_MOUSEMOVE, win32con.MK_LBUTTON, win32api.MAKELONG(x, y))
            time.sleep(0.02)
        time.sleep(0.15)                # dừng lại trước khi nhả để danh sách không trôi quá đà
        self._post(win32con.WM_LBUTTONUP, 0, win32api.MAKELONG(x1, y))


def forbidden_zone(point, screen=None, allow=()):
    """Tên vùng cấm chứa `point` (trên màn `screen`), hoặc None nếu được bấm. `allow`: vùng cú bấm này được phép bấm."""
    x, y = point
    names = UPGRADE_ZONES if screen == 'upgrade' else FORBIDDEN_ZONES
    for name in names:
        if name in allow:
            continue
        x0, y0, x1, y1 = FORBIDDEN_ZONES[name]
        if x0 <= x < x1 and y0 <= y < y1:
            return name
    return None


# ================================================================== Nhận diện màn hình
def _request_orange(img):
    """Mặt nạ điểm cam của chấm Request (đậm hơn mũi tên nâng cấp: xanh lá thấp hơn)."""
    b, g, r = (img[..., i].astype(np.int16) for i in range(3))
    return (r > 190) & (g > 60) & (g < 130) & (b < 90) & (r - g > 80)


def _orange(img):
    """Mặt nạ điểm cam (mũi tên nâng cấp, lửa Fever): đỏ cao, xanh dương thấp, xanh lá vừa."""
    b, g, r = (img[..., i].astype(np.int16) for i in range(3))
    return (r > 190) & (r - b > 90) & (g > 70) & (g < 200) & (r - g > 40)


def digit_ink(img, x_off=0):
    """Độ đậm (float32) của STORAGE_COUNT_REGION; x_off: độ dời ngang của nhóm giữa trên khung rộng hơn BASE_W."""
    x0, y0, x1, y1 = STORAGE_COUNT_REGION
    return 255.0 - img[y0:y1, x0 + x_off:x1 + x_off, 1].astype(np.float32)


def digit_spans(ink):
    """Các đoạn cột [a, b) có điểm đậm > DIGIT_INK, từ trái sang phải."""
    cols = (ink > DIGIT_INK).any(axis=0)
    spans, x = [], 0
    while x < len(cols):
        if cols[x]:
            a = x
            while x < len(cols) and cols[x]:
                x += 1
            spans.append((a, x))
        else:
            x += 1
    return spans


def digit_window(ink, a, b, dx=0, dy=0):
    """Cửa sổ DIGIT_W x (DIGIT_ROWS) canh giữa đoạn [a, b), dời (dx, dy); None nếu ra ngoài vùng."""
    x = (a + b) // 2 + dx - DIGIT_W // 2
    y0, y1 = DIGIT_ROWS[0] + dy, DIGIT_ROWS[1] + dy
    if x < 0 or x + DIGIT_W > ink.shape[1] or y0 < 0 or y1 > ink.shape[0]:
        return None
    return ink[y0:y1, x:x + DIGIT_W]


def _digit_blur(w):
    return cv2.GaussianBlur(w, (3, 3), 0.8)


def _ncc(a, b):
    """NCC của hai ô chữ số; Android android/tools/export_forge.py dùng để xuất số mẫu cho test so khớp (DigitNcc)."""
    a = a - a.mean()
    b = b - b.mean()
    n = float(np.sqrt((a * a).sum() * (b * b).sum()))
    return float((a * b).sum()) / n if n > 0 else 0.0


_DIGIT_BANK_CACHE = collections.OrderedDict()


def _digit_bank(samples):
    """Ma trận mẫu chữ số đã chuẩn hoá (zero-mean, L2-unit-norm): tính một lần cho mỗi bộ mẫu (LRU tối đa 4)."""
    key = (id(samples), len(samples), sum(len(v) for v in samples.values()))
    cached = _DIGIT_BANK_CACHE.get(key)
    if cached is not None and cached[0] is samples:
        _DIGIT_BANK_CACHE.move_to_end(key)
        return cached[1], cached[2]
    rows, slices, idx = [], [], 0
    for ch, ss in samples.items():
        start = idx
        for s in ss:
            v = s.reshape(-1).astype(np.float32)
            v = v - v.mean()
            norm = float(np.sqrt((v * v).sum()))
            rows.append(v / norm if norm > 0 else np.zeros_like(v))
            idx += 1
        slices.append((ch, start, idx))
    mat = np.stack(rows) if rows else np.zeros((0, 0), np.float32)
    _DIGIT_BANK_CACHE[key] = (samples, mat, slices)
    if len(_DIGIT_BANK_CACHE) > 4:
        _DIGIT_BANK_CACHE.popitem(last=False)
    return mat, slices


def load_digit_samples(path=None):
    """{ký tự: [mẫu đã làm mờ]} từ assets/storage_digits.png: hàng i là ký tự DIGIT_CHARS[i], mỗi ô DIGIT_W x cao
    cửa sổ là một mẫu độ đậm (ô toàn 0 = trống)."""
    img = imread(path or os.path.join(ASSETS, 'storage_digits.png'))
    if img is None:
        raise FileNotFoundError(t('err_assets_missing', name='storage_digits'))
    gray = img[..., 1].astype(np.float32) if img.ndim == 3 else img.astype(np.float32)
    h = DIGIT_ROWS[1] - DIGIT_ROWS[0]
    out = {}
    for i, ch in enumerate(DIGIT_CHARS):
        for j in range(gray.shape[1] // DIGIT_W):
            cell = gray[i * h:(i + 1) * h, j * DIGIT_W:(j + 1) * DIGIT_W]
            if cell.max() > 0:
                out.setdefault(ch, []).append(_digit_blur(cell))
    return out


def read_storage_count(img, samples, x_off=0):
    """(số đồ, sức chứa) hoặc None. Không đọc khi: ký tự quá rộng (dính / bị che), ký tự nào khớp dưới DIGIT_MIN
    hoặc không hơn ký tự thứ hai DIGIT_MARGIN, không đúng một dấu '/', thiếu số ở một bên, hoặc số đồ > sức chứa."""
    ink = digit_ink(img, x_off)
    bank, slices = _digit_bank(samples)
    text = ''
    for a, b in digit_spans(ink):
        if b - a > DIGIT_MAX_W:
            return None
        wins = [_digit_blur(w) for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                if (w := digit_window(ink, a, b, dx, dy)) is not None]
        if not wins:
            return None
        w_vecs = []
        for w in wins:
            v = w.reshape(-1).astype(np.float32)
            v = v - v.mean()
            norm = float(np.sqrt((v * v).sum()))
            w_vecs.append(v / norm if norm > 0 else np.zeros_like(v))
        sim = np.stack(w_vecs) @ bank.T
        col_max = sim.max(axis=0)
        scores = sorted(((float(col_max[start:end].max()), ch) for ch, start, end in slices if end > start),
                        reverse=True)
        if scores[0][0] < DIGIT_MIN or scores[0][0] - scores[1][0] < DIGIT_MARGIN:
            return None
        text += scores[0][1]
    if text.count('/') != 1:
        return None
    n, cap = text.split('/')
    if not n or not cap or int(n) > int(cap):
        return None
    return int(n), int(cap)


def _make_mission_mask():
    (ox0, oy0, ox1, oy1), (ix0, iy0, ix1, iy1) = MISSION_RING
    mask = np.ones((oy1 - oy0, ox1 - ox0), bool)
    mask[iy0 - oy0:iy1 - oy0, ix0 - ox0:ix1 - ox0] = False
    return mask


_MISSION_MASK = _make_mission_mask()


class Vision(VisionMixin):
    SCREEN_THRESHOLD = SCREEN_THRESHOLD
    COVERED_BRIGHT = COVERED_BRIGHT
    NAMES = ('title', 'crafting_label', 'upgrade_header', 'tap_close', 'storage_title', 'sell_all', 'levelup_title',
             'crafting_title', 'request_tab', 'challenge_title', 'full_badge', 'fever_100', 'price_arrow',
             'retry_button', 'failed_title', 'success_title', 'request_complete', 'challenge_intro', 'request_footer',
             'price_coin', 'upgrade_lock', 'upgrade_complete', 'retry_ask')
    _POPUPS = (('challenge_failed', 'failed_title', RESULT_TITLE_REGION),
               ('challenge_success', 'success_title', RESULT_TITLE_REGION),
               ('storage', 'storage_title', STORAGE_TITLE_REGION),
               ('challenge', 'challenge_title', CHALLENGE_TITLE_REGION),
               ('crafting', 'crafting_title', CRAFTING_TITLE_REGION),
               ('request', 'request_tab', REQUEST_TAB_REGION),
               ('request', 'request_footer', REQUEST_FOOTER_REGION),
               ('levelup', 'levelup_title', LEVELUP_TITLE_REGION))
    _POPUP_NAMES = {name for name, _, _ in _POPUPS}

    def __init__(self):
        self.t = {}
        for name in self.NAMES:
            img = imread(os.path.join(ASSETS, f'{name}.png'))
            if img is None:
                raise FileNotFoundError(t('err_assets_missing', name=name))
            self.t[name] = img
        self._tmean = {k: max(1.0, float(v.mean())) for k, v in self.t.items()}
        self.digits = load_digit_samples()

    is_connection_error = staticmethod(steam_window.connection_error)

    # --- các màn
    def forge_state(self, img):
        """'bright': mốc màn Rèn (chữ tiêu đề) sáng; 'covered': có mà bị phủ tối (popup); None: không thấy."""
        score, bright = self._mark(img, 'title', TITLE_REGION)
        if score < TITLE_THRESHOLD:
            return None
        return 'bright' if bright > COVERED_BRIGHT else 'covered'

    def tap_close_point(self, img):
        """Tâm dòng "Tap to close." nếu đang hiện và sáng, ngược lại None. TM_CCOEFF_NORMED không phân biệt sáng tối:
        popup đã biết mà bị một hộp thoại lạ phủ tối lên trên vẫn khớp, nên phải kiểm cả độ sáng (đo 11/12: popup thật
        1.00-1.46 lần mẫu; phủ tối 0.34-0.50)."""
        score, bright, (x, y, tw, th) = self._locate(img, 'tap_close', TAP_CLOSE_REGION)
        if score < SCREEN_THRESHOLD or bright <= COVERED_BRIGHT:
            return None
        return x + tw // 2, y + th // 2

    def diagnose(self, img):
        """Top 5 điểm so khớp mẫu trên `img` cho dòng [diag] khi dừng vì lỗi."""
        checks = (('title', TITLE_REGION),
                  ('crafting_label', CRAFTING_LABEL_REGION),
                  ('upgrade_header', UPGRADE_HEADER_REGION),
                  ('tap_close', TAP_CLOSE_REGION),
                  ('storage_title', STORAGE_TITLE_REGION),
                  ('challenge_title', CHALLENGE_TITLE_REGION),
                  ('request_tab', REQUEST_TAB_REGION),
                  ('levelup_title', LEVELUP_TITLE_REGION))
        scored = sorted(((self.best(img, self.t[k], reg)[0], k) for k, reg in checks), reverse=True)
        return ' '.join(f'{k}={s:.2f}' for s, k in scored[:5])

    def popup(self, img):
        """Popup đã biết đang mở (dòng "Tap to close." và tiêu đề đều sáng), hoặc None (kể cả khi popup đã biết bị một
        hộp thoại lạ phủ tối: khi đó screen() trả 'covered' và bot dừng, không chạm). Popup Request: tab "Daily Delivery"
        hoặc dòng chân popup sáng (banner phần thưởng che tab vẫn là popup Request; chỉ bấm khi request_tab() đúng)."""
        if self.tap_close_point(img) is None:
            return None
        for name, tmpl, region in self._POPUPS:
            if self._bright_match(img, tmpl, region):
                return name
        return None

    def request_tab(self, img):
        """Tab "Daily Delivery" của popup Request hiện và sáng: không có banner phần thưởng đè lên. Chỉ khi đó mới đọc
        chấm / dấu "Complete" (banner che cả nền hai tab) và mới bấm vào popup."""
        return self._bright_match(img, 'request_tab', REQUEST_TAB_REGION)

    def screen(self, img):
        """'connection', một trong POPUPS / RESULTS, 'upgrade' (bảng Upgrade mở), 'main' (màn Rèn không bị che),
        'challenge_intro' (màn mở đầu Challenge: cái đe hồng giữa màn), 'challenge_run' (đang đánh Challenge: không có
        nhãn Crafting Info, có nút Retry góc dưới trái), 'covered' (màn Rèn bị phủ tối bởi popup lạ / đang mở), hoặc None
        (màn lạ / chuyển cảnh / đếm ngược Challenge)."""
        if self.is_connection_error(img):
            return 'connection'
        pop = self.popup(img)
        if pop:
            return pop
        if self.challenge_intro(img):
            return 'challenge_intro'
        state = self.forge_state(img)
        if state == 'bright':
            if self._bright_match(img, 'upgrade_header', UPGRADE_HEADER_REGION):
                return 'upgrade'
            if self._bright_match(img, 'crafting_label', CRAFTING_LABEL_REGION):
                return 'main'
            if self.best(img, self.t['retry_button'], RETRY_REGION)[0] >= RETRY_THRESHOLD:
                return 'challenge_run'
            return None
        return state

    def is_screen(self, img, state):
        if state == 'connection':
            return self.is_connection_error(img)
        if state in self._POPUP_NAMES:
            if self.tap_close_point(img) is None:
                return False
            matched = None
            for name, tmpl, region in self._POPUPS:
                if self._bright_match(img, tmpl, region):
                    matched = name
                    break
            return matched == state and not self.is_connection_error(img)
        if state == 'challenge_intro':
            return self.challenge_intro(img) and not self.is_connection_error(img) and self.popup(img) is None
        if state in ('upgrade', 'main', 'challenge_run', 'covered'):
            fs = self.forge_state(img)
            if state == 'covered':
                ok = fs == 'covered'
            elif fs != 'bright':
                ok = False
            elif state == 'upgrade':
                ok = self._bright_match(img, 'upgrade_header', UPGRADE_HEADER_REGION)
            elif state == 'main':
                ok = (not self._bright_match(img, 'upgrade_header', UPGRADE_HEADER_REGION)
                      and self._bright_match(img, 'crafting_label', CRAFTING_LABEL_REGION))
            else:
                ok = (not self._bright_match(img, 'upgrade_header', UPGRADE_HEADER_REGION)
                      and not self._bright_match(img, 'crafting_label', CRAFTING_LABEL_REGION)
                      and self.best(img, self.t['retry_button'], RETRY_REGION)[0] >= RETRY_THRESHOLD)
            return ok and not self.is_connection_error(img) and not self.popup(img) and not self.challenge_intro(img)
        return self.screen(img) == state

    def challenge_intro(self, img):
        """Màn mở đầu Challenge: cái đe hồng giữa màn (đếm ngược 3-2-1 xen giữa thì không thấy đe: None)."""
        score, bright = self._mark(img, 'challenge_intro', CHALLENGE_INTRO_REGION)
        return score >= INTRO_THRESHOLD and bright > COVERED_BRIGHT

    # --- màn Rèn
    def storage_full(self, img):
        return self.best(img, self.t['full_badge'], FULL_BADGE_REGION)[0] >= FULL_THRESHOLD

    def storage_count(self, img):
        """(số đồ, sức chứa) đọc từ dòng "N/cap" trên ô kho, hoặc None nếu không đọc chắc chắn được."""
        return read_storage_count(img, self.digits)

    def fever_active(self, img):
        """Đang Fever: viền lửa cam dọc đáy màn hình."""
        y0, y1 = FEVER_GLOW_ROWS
        x0, x1 = FEVER_GLOW_X
        return float(_orange(img[y0:y1, x0:x1]).mean()) >= GLOW_ORANGE

    @staticmethod
    def stamina(img):
        """Số điểm xanh của vòng thể lực quanh chân dung Artena (đầy ~620, mệt 0-17)."""
        x0, y0, x1, y1 = STAMINA_REGION
        p = img[y0:y1, x0:x1].astype(np.int16)
        b, r = p[..., 0], p[..., 2]
        # xanh dương rõ hơn đỏ: bền với màu nhạt hơn của bản điện thoại (vòng đầy đỏ ~115 thay vì ~75)
        return int(((b - r > 60) & (b > 120)).sum())

    def artena_tired(self, img):
        """Artena mệt hoặc vòng thể lực còn dưới ~1/4: game không nhận cú bấm FEVER lúc mệt (Đại ca báo) và có lúc bỏ
        qua cả cú bấm ngay lúc vòng vừa cạn (chạy thật 11/12), nên chỉ bấm khi còn đủ thể lực."""
        return not STAMINA_MIN <= self.stamina(img) <= STAMINA_MAX

    def fever_ready(self, img):
        """Vòng FEVER hiện "100%" và chưa bật Fever (khoá / < 100% / đang Fever: False)."""
        return (self.best(img, self.t['fever_100'], FEVER_TEXT_REGION)[0] >= FEVER_THRESHOLD
                and not self.fever_active(img))

    def upgrade_badge(self, img):
        """Nút Upgrade bên trái có mũi tên cam (có thẻ mua được)."""
        x0, y0, x1, y1 = UPGRADE_BADGE_BOX
        return int(_orange(img[y0:y1, x0:x1]).sum()) >= BADGE_MIN_PIXELS

    @staticmethod
    def _has_new_badge(img, region):
        x0, y0, x1, y1 = region
        box = img[y0:y1, x0:x1]
        return (int(_request_orange(box).sum()) >= REQUEST_DOT_MIN
                and int((box.min(axis=2) > 200).sum()) >= REQUEST_DOT_WHITE)

    def upgrade_new(self, img):
        """Nút Upgrade có huy hiệu chữ N cam (lần đầu sau reset)."""
        return self._has_new_badge(img, UPGRADE_NEW_BOX)

    @staticmethod
    def dot_green(img, center):
        x, y = center
        patch = img[y - DOT_R:y + DOT_R + 1, x - DOT_R:x + DOT_R + 1].reshape(-1, 3).astype(np.int16)
        b, g, r = patch.mean(axis=0)
        # chấm xanh: PC g-r ~39, điện thoại ~32 (màu nhạt hơn); chấm chưa xanh tối (g ~38)
        return bool(g > 110 and g - r > 20 and g - b > 50)

    def challenge_dots(self, img):
        """Số chấm điều kiện Challenge đã xanh (0-4)."""
        return sum(self.dot_green(img, c) for c in CHALLENGE_DOTS)

    @staticmethod
    def mission_glow(img):
        """Tỉ lệ điểm sáng ấm (kem / vàng) trên dải ngay ngoài viền thẻ Mission."""
        (ox0, oy0, ox1, oy1), _ = MISSION_RING
        p = img[oy0:oy1, ox0:ox1][_MISSION_MASK].astype(np.int16)
        b, g, r = p[:, 0], p[:, 1], p[:, 2]
        return float(((r > 200) & (g > 170) & (r - b > 25)).mean())

    def mission_claimable(self, img):
        """Thẻ Mission đang sáng viền (X/X, nhận thưởng được)."""
        return self.mission_glow(img) >= MISSION_GLOW

    @staticmethod
    def request_dot(img):
        """Nút Request có chấm cam (có thẻ Daily Delivery đã xong để nhận), không tính huy hiệu "N" có chữ trắng."""
        x0, y0, x1, y1 = REQUEST_DOT_BOX
        box = img[y0:y1, x0:x1]
        return (int(_request_orange(box).sum()) >= REQUEST_DOT_MIN
                and int((box.min(axis=2) > 200).sum()) < REQUEST_DOT_WHITE)

    @staticmethod
    def request_new(img):
        """Nút Request có huy hiệu chữ N cam (lần đầu sau reset)."""
        return Vision._has_new_badge(img, REQUEST_DOT_BOX)

    @staticmethod
    def request_daily_tab(img):
        """Popup Request đang ở tab Daily Delivery: nền tab đó trắng trung tính, nền tab Special Delivery be."""
        def warm(region):
            x0, y0, x1, y1 = region
            patch = img[y0:y1, x0:x1].reshape(-1, 3).astype(np.int32)
            return float((patch[:, 2] - patch[:, 0]).mean()) if patch.size else 0.0
        return warm(REQUEST_SPECIAL_PATCH) - warm(REQUEST_DAILY_PATCH) >= REQUEST_TAB_WARM_GAP

    @staticmethod
    def request_claimable_dots(img):
        """Hoành độ (trái sang phải) các chấm cam trên thẻ đã xong của popup Request; rỗng khi không ở tab Daily
        Delivery (tool không bao giờ bấm tab, nên không nhận thưởng ở tab Special Delivery)."""
        if not Vision.request_daily_tab(img):
            return []
        x0, y0, x1, y1 = REQUEST_BAND
        mask = _request_orange(img[y0:y1, x0:x1]).astype(np.uint8)
        n, _, stats, cents = cv2.connectedComponentsWithStats(mask, connectivity=8)
        return sorted(int(round(cents[i][0])) + x0 for i in range(1, n)
                      if stats[i][cv2.CC_STAT_AREA] >= REQUEST_CARD_DOT_MIN)

    def request_leftmost_complete(self, img):
        """Thẻ trái nhất của popup Request (tab Daily Delivery, danh sách chưa kéo ngang) và cả thẻ 2-4 có dấu
        "Complete" sáng: mọi thẻ trong ngày đã nhận. Bị che / phủ tối / đang trượt / không chắc: False (không khoá
        ngày)."""
        if not self.request_daily_tab(img):
            return False
        x0, y0, x1, y1 = REQUEST_COMPLETE_REGION
        for dx in REQUEST_COMPLETE_SLOTS:
            score, bright, _ = self._locate(img, 'request_complete', (x0 + dx, y0, x1 + dx, y1))
            if not (score >= REQUEST_COMPLETE_THRESHOLD and bright > COVERED_BRIGHT):
                return False
        return True

    # --- popup
    def sell_all_ready(self, img):
        """Popup kho đang mở, nút Sell All sáng (không bị phủ)."""
        return self.popup(img) == 'storage' and self._bright_match(img, 'sell_all', SELL_ALL_REGION)

    @staticmethod
    def button_style(img):
        """(độ sáng nền, độ bão hoà nền, số điểm chữ trắng) của nút Challenge trong popup Promotion Rewards."""
        x0, y0, x1, y1 = CHALLENGE_BTN_BAND
        band = img[y0:y1, x0:x1]
        mean = float(cv2.cvtColor(band, cv2.COLOR_BGR2GRAY).mean())
        sat = float(cv2.cvtColor(band, cv2.COLOR_BGR2HSV)[..., 1].mean())
        x0, y0, x1, y1 = CHALLENGE_BTN_TEXT
        white = int((cv2.cvtColor(img[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY) > 235).sum())
        return mean, sat, white

    def challenge_button(self, img):
        """'lit' (sáng, bấm được), 'off' (xám), None (không chắc: không bấm)."""
        mean, sat, white = self.button_style(img)
        if mean < BTN_LIT_MEAN and sat > BTN_LIT_SAT and white >= BTN_LIT_WHITE:
            return 'lit'
        if mean > BTN_OFF_MEAN and sat < BTN_OFF_SAT:
            return 'off'
        return None

    def price_arrows(self, img):
        """Tâm các mũi tên cam trên nút giá của bảng Upgrade (thẻ mua được), trái sang phải."""
        x0, y0, x1, y1 = PRICE_ROW_REGION
        tmpl = self.t['price_arrow']
        th, tw = tmpl.shape[:2]
        res = cv2.matchTemplate(img[y0:y1, x0:x1], tmpl, cv2.TM_CCOEFF_NORMED)
        points = []
        while True:
            _, mx, _, (lx, ly) = cv2.minMaxLoc(res)
            if mx < ARROW_THRESHOLD:
                break
            cx, cy = lx + x0 + tw // 2, ly + y0 + th // 2
            # mũi tên thật phải cam (không nhầm chữ / icon cùng hình) và có lõi vàng (không nhầm chữ giá đỏ)
            patch = img[ly + y0:ly + y0 + th, lx + x0:lx + x0 + tw]
            mask = _orange(patch)
            if mask.mean() > ARROW_ORANGE and int(patch[..., 1][mask].sum()) >= ARROW_GREEN * int(mask.sum()):
                points.append((cx, cy))
            res[max(0, ly - th):ly + th, max(0, lx - PRICE_PEAK_GAP):lx + PRICE_PEAK_GAP] = -1  # bỏ quanh chỗ đã thấy
        return sorted(points)

    def _row_hits(self, img, name, threshold):
        """Hoành độ tâm các chỗ khớp mẫu `name` >= threshold trên hàng nút giá (PRICE_ROW_REGION), cách nhau ít nhất
        PRICE_PEAK_GAP theo x (và chiều cao mẫu theo y) như price_arrows, trái sang phải."""
        x0, y0, x1, y1 = PRICE_ROW_REGION
        tmpl = self.t[name]
        th, tw = tmpl.shape[:2]
        res = cv2.matchTemplate(img[y0:y1, x0:x1], tmpl, cv2.TM_CCOEFF_NORMED)
        xs = []
        while True:
            _, mx, _, (lx, ly) = cv2.minMaxLoc(res)
            if mx < threshold:
                break
            xs.append(lx + x0 + tw // 2)
            res[max(0, ly - th):ly + th, max(0, lx - PRICE_PEAK_GAP):lx + PRICE_PEAK_GAP] = -1
        return sorted(xs)

    def upgrades_left(self, img):
        """Bảng Upgrade còn thẻ chưa mua không: True khi có thẻ có giá (đồng xu hoặc mũi tên cam, giá vàng hay đỏ);
        False khi mọi thẻ thấy trọn (ít nhất MIN_FULL_SLOTS thẻ) đều đã xong ("Upgrade Complete") hoặc chờ lên cấp
        ("Unlocks at Lv. N"); None khi không chắc (bảng đang trượt, thẻ loé sáng vừa mua, không thấy gì...).

        Chỉ tính chỗ khớp có tâm trong UPGRADE_PANEL_X. Không xu / mũi tên: mỗi ổ khoá / chữ "Complete" cho một mốc thẻ
        (tâm - CARD_ANCHOR_DX); pha lưới = mốc trái nhất + trung vị độ lệch vòng của mọi mốc theo CARD_PITCH; thẻ k ở
        pha + k * CARD_PITCH thấy trọn khi nút giá (CARD_PILL) nằm trong UPGRADE_PANEL_INNER_X, và khớp với mốc gần nhất
        trong CARD_SLOT_TOL px (không mốc nào: thẻ chưa rõ)."""
        px0, px1 = UPGRADE_PANEL_X
        coins = [x for x in self._row_hits(img, 'price_coin', PRICE_COIN_THRESHOLD) if px0 <= x < px1]
        arrows = [x for x, _ in self.price_arrows(img) if px0 <= x < px1]
        if coins or arrows:
            return True
        anchors = sorted([(x - CARD_ANCHOR_DX['lock'], 'lock')
                          for x in self._row_hits(img, 'upgrade_lock', UPGRADE_LOCK_THRESHOLD) if px0 <= x < px1]
                         + [(x - CARD_ANCHOR_DX['complete'], 'complete')
                            for x in self._row_hits(img, 'upgrade_complete', UPGRADE_COMPLETE_THRESHOLD)
                            if px0 <= x < px1])
        if not anchors:
            return None
        a0 = anchors[0][0]
        phase = a0 + float(np.median([((a - a0 + CARD_PITCH / 2) % CARD_PITCH) - CARD_PITCH / 2 for a, _ in anchors]))
        ix0, ix1 = UPGRADE_PANEL_INNER_X
        lo, hi = CARD_PILL
        k = int(np.ceil((ix0 - lo - phase) / CARD_PITCH))
        full = []
        while phase + k * CARD_PITCH + hi <= ix1:
            slot = phase + k * CARD_PITCH
            near = [(abs(a - slot), kind) for a, kind in anchors if abs(a - slot) <= CARD_SLOT_TOL]
            full.append(min(near)[1] if near else None)
            k += 1
        return False if len(full) >= MIN_FULL_SLOTS and all(full) else None

    def retry_confirm(self, img):
        """Hộp thoại hỏi lại "Promotion Challenge again?" (sau cú bấm Retry): 'lit' (sáng, bấm Confirm được), 'fading'
        (đang hiện / mờ dần: chờ) hoặc None (không có). Độ sáng = trung bình điểm ảnh chỗ khớp / của mẫu (như _locate),
        > COVERED_BRIGHT là sáng. Không dùng trong screen()."""
        score, bright, _ = self._locate(img, 'retry_ask', RETRY_ASK_REGION)
        if score < RETRY_ASK_THRESHOLD:
            return None
        return 'lit' if bright > COVERED_BRIGHT else 'fading'


# ================================================================== Cài đặt
@dataclass
class Settings:
    sell: bool = True                    # kho đầy ("Full") thì bán hết (Sell All)
    sell_at: int = 30                    # kho có từ ngần ấy món thì bán luôn, không chờ "Full" (mặc định 30; 0 = chỉ khi "Full")
    # đã chuyển sell_at sang mặc định 30 một lần (xem load); cài mới đã có 30 nên đánh dấu sẵn
    sell_at_default30: bool = True
    upgrade: bool = True                 # mua nâng cấp tới khi không còn thẻ mua được
    challenge: bool = True               # đủ 4/4 điều kiện và nút sáng thì bấm Challenge
    fever: bool = True                   # vòng FEVER đủ 100% thì bấm
    missions: bool = True                # thẻ Mission sáng viền thì bấm nhận thưởng
    # nút Request có chấm cam thì mở popup, nhận thưởng các thẻ Daily Delivery đã xong. Trường mới thay cho 'requests'
    # của bản cũ (công tắc khi đó bị khoá tắt, giá trị đã lưu không phải người dùng chọn): 'requests' cũ bị bỏ qua
    claim_requests: bool = True
    server: str = DEFAULT_SERVER         # máy chủ (checklist.SERVERS): biết lúc Request bắt đầu lại mỗi ngày
    request_day: str = ''                # "<máy chủ>|<ngày trong game>" của ngày đã nhận hết Request (thẻ trái nhất "Complete")
    check_every: float = 5.0             # không có việc thì xem lại màn hình sau ngần ấy giây
    max_minutes: float = 0               # chạy quá ngần ấy phút thì dừng (0 = không giới hạn)
    stop_hotkey: str = 'f9'
    theme: str = 'light'
    pin_game: bool = False
    tap_delay: bool = False              # nhịp click ngẫu nhiên
    tap_offset: bool = False             # vị trí click ngẫu nhiên
    auto_restore: bool = False           # game bị thu nhỏ: tự mở lại (tắt: chờ người dùng mở lại)
    source: str = ''                     # 'steam' / 'emulator'; '' = cài mới: tự chọn theo thứ đang mở (emu_source)
    adb_serial: str = ''                 # địa chỉ ADB của giả lập đã chọn
    emulator_choice: list = None         # [giả lập, địa chỉ] lần chạy trước (emu_source.remember_devices)
    sound: bool = True
    tracker: bool = True
    app_pos: list = None
    tracker_pos: list = None
    language: str = 'en'

    @classmethod
    def load(cls):
        try:
            with open(SETTINGS, encoding='utf-8') as f:
                data = json.load(f)
        except FileNotFoundError:
            return cls()                # cài mới: '' = tự dò Steam / giả lập
        except (OSError, ValueError):
            data = {}                   # có file mà hỏng: người đã dùng bản cũ (Steam) -> giữ Steam như dưới
        if not isinstance(data, dict):
            data = {}
        known = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        cfg = cls(**known)
        # Chuyển cài đặt cũ (không xoá): bản trước chỉ chạy Steam nên settings.json chưa có 'source' -> giữ Steam, không
        # tự chuyển sang giả lập chỉ vì BlueStacks đang mở cho tool khác
        if 'source' not in data:
            cfg.source = 'steam'
        try:                            # settings.json sửa tay: số âm / chữ / số lẻ / true / 1e400 -> số nguyên >= 0
            cfg.sell_at = 0 if isinstance(cfg.sell_at, bool) else max(0, int(cfg.sell_at or 0))
        except (TypeError, ValueError, OverflowError):
            cfg.sell_at = 0
        # Chuyển cài đặt cũ (một lần): bản trước mặc định 0 (chỉ bán khi "Full") và lưu 0 mỗi lần bấm Bắt đầu, nên 0 cũ
        # chưa chắc là người dùng chọn -> lấy mặc định mới 30. Lưu dấu (lần lưu kế tiếp ghi vào settings.json): sau đó
        # người dùng đặt lại 0 / để trống thì giữ nguyên. Android Prefs.loadForge làm y hệt (forge_sell_at_v30).
        if data.get('sell_at_default30') is not True:
            if cfg.sell_at == 0:
                cfg.sell_at = Settings.sell_at
            cfg.sell_at_default30 = True
        if not (isinstance(cfg.server, str) and cfg.server in SERVERS):    # máy chủ lạ / sửa tay -> Global
            cfg.server = DEFAULT_SERVER
        if not isinstance(cfg.request_day, str):
            cfg.request_day = ''
        return cfg

    def save(self):
        # bot (luồng riêng) lưu request_day, giao diện lưu các cài đặt khác: không ghi file cùng lúc
        with _SAVE_LOCK:
            os.makedirs(os.path.dirname(SETTINGS), exist_ok=True)
            with open(SETTINGS, 'w', encoding='utf-8') as f:
                json.dump(asdict(self), f, indent=2)


_SAVE_LOCK = threading.Lock()


def utc_now():
    """Giờ UTC hiện tại (bài test thay hàm này để giả đồng hồ)."""
    return datetime.now(timezone.utc)


def game_day(server, now=None):
    """(khoá "<máy chủ>|<ngày trong game>", giờ reset kế tiếp theo giờ máy dạng HH:MM) của `server` lúc `now`;
    máy chủ lạ tính như Global."""
    server = server if isinstance(server, str) and server in SERVERS else DEFAULT_SERVER
    day, reset = period(server, 'daily', now or utc_now())
    return f'{server}|{day}', reset.astimezone().strftime('%H:%M')


# ================================================================== Bot
def small_gray(img, region=None):
    """Ảnh xám thu nhỏ một nửa (int16) của `region` để so hai khung hình."""
    if region:
        x0, y0, x1, y1 = region
        img = img[y0:y1, x0:x1]
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    return cv2.resize(g, (g.shape[1] // 2, g.shape[0] // 2), interpolation=cv2.INTER_AREA).astype(np.int16)


def card_region(x):
    """Vùng thẻ có nút giá ở hoành độ x."""
    return max(0, x - CARD_HALF_W - 20), CARD_ROWS[0], min(BASE_W, x + CARD_HALF_W - 20), CARD_ROWS[1]


def mission_changed(before, img):
    """Thẻ Mission đã đổi (đã nhận thưởng: hoạt cảnh / nhiệm vụ mới) giữa ảnh `before` và `img`."""
    return float(np.abs(small_gray(img, MISSION_CARD) - small_gray(before, MISSION_CARD)).mean()) > MISSION_CHANGED


def card_changed(before, img, ax):
    """Thẻ có mũi tên ở hoành độ `ax` đã đổi giữa ảnh `before` và `img`: bị xếp lại (cả vùng thẻ đổi), hoặc vẫn ở chỗ cũ
    mà giá / chỉ số / huy hiệu "+N" đổi."""
    def diff(region):
        return float(np.abs(small_gray(img, region) - small_gray(before, region)).mean())
    if diff(card_region(ax)) > CARD_CHANGED:
        return True
    return any(diff((max(0, ax + x0), y0, min(BASE_W, ax + x1), y1)) > STRIP_CHANGED for x0, y0, x1, y1 in CARD_STRIPS)


JOB_KEYS = (('sell', 'job_sell'), ('upgrade', 'job_upgrade'), ('challenge', 'job_challenge'), ('fever', 'job_fever'),
            ('missions', 'job_missions'), ('claim_requests', 'job_requests'))     # (trường Settings, khoá i18n)


def jobs_text(cfg):
    """Các việc đang bật của `cfg` (Settings), cho log lúc bắt đầu và dòng trạng thái của app.py."""
    names = [t(key) for attr, key in JOB_KEYS if getattr(cfg, attr)]
    return ', '.join(names) if names else t('job_none')


class ForgeBot:
    def __init__(self, window: GameWindow, settings: Settings, on_log=None, on_update=None, vision=None,
                 on_activity=None):
        self.win = window
        self.cfg = settings
        self.adb = getattr(window, 'via_adb', False)     # giả lập Android (adb_game.AdbGame), không phải cửa sổ Steam
        self.vision = vision or Vision()
        self.on_log = on_log or (lambda msg, level: print(msg))
        self.on_update = on_update or (lambda bot: None)
        self._on_activity = on_activity
        self._activity_next = 0.0             # lần sớm nhất được báo lại mốc thống kê sử dụng (time.time())
        self._stop = threading.Event()          # Dừng lần 1: làm nốt việc đang dở rồi dừng
        self._stop_now = threading.Event()      # Dừng lần 2: dừng ngay
        self.thread = None
        self.sold = 0               # số lần bán hết kho
        self.upgrades = 0           # số lần mua nâng cấp
        self.fevers = 0
        self.challenges = 0         # số lần Challenge thắng
        self.challenge_fails = 0
        self.missions = 0           # số lần nhận thưởng Mission
        self.requests = 0           # số lần nhận thưởng Request (mỗi cú bấm nhận hết các thẻ đã xong)
        self._request_day_logged = None     # ngày trong game đã ghi log "đã nhận Request hôm nay" ở lượt chạy này
        self._request_idle = 0      # số lần liền nhau mở Request mà không có gì để nhận (chấm trên nút vẫn còn)
        self._request_idle_at = 0.0     # thời điểm của lần gần nhất trong số đó
        self.result = None
        self.outcome = None         # 'done' / 'stopped' / 'failed'
        self.screen_name = None     # màn nhận ra ở lần xem gần nhất
        self._cursor = None
        self._cursor_moved = 0.0
        self._pause = threading.Event()
        self.paused = False
        self.paused_secs = 0.0
        self.pause_start = None
        self.waiting = False
        self._shift = 0.0
        self.started = None
        self._cool = {}             # việc -> thời điểm được thử lại
        self._grace_until = 0.0     # sau khi bấm Challenge: màn lạ được chờ tới mốc này
        # vừa bấm Challenge mà chưa thấy màn mở đầu / màn đánh / popup kết quả: tới mốc này không làm việc nào khác
        self._challenge_pending = 0.0
        # sau khi thua Challenge (không lưu, mỗi lượt chạy bắt đầu lại):
        self._loss_streak = 0       # số lần thua liên tiếp (chỉ thắng mới đếm lại)
        self._after_loss = False    # đã thua từ lần thắng gần nhất
        # bảng Upgrade sau khi thua: 'due' (phải xem ngay, bỏ qua UPGRADE_COOLDOWN), 'priced' (còn thẻ có giá),
        # 'unsure' (không thấy giá nhưng chưa chắc đã mua hết), 'bought' (mọi thẻ "Complete" / chờ lên cấp)
        self._verdict = 'due'
        self._unsure_checks = 0     # số lần xem bảng liên tiếp ra 'unsure'
        self._verdict_logged = None     # dòng kết luận đã ghi log kể từ lần thua gần nhất (không ghi lặp)
        self._retry_until = 0.0     # sau cú bấm Retry: hộp thoại hỏi lại hiện trước mốc này thì bấm Confirm
        self._after_retry = False   # đã bấm Retry mà chưa thấy popup kết quả
        self._fever_tired_misses = 0  # số cú bấm FEVER liên tiếp game bỏ qua vì Artena mệt; về 0 khi Fever bật
        self._diag_buf = DiagBuffer(RECENT_FRAMES, RECENT_EVERY)
        self._recent = self._diag_buf.recent
        self._slow_logged_at = 0.0
        os.makedirs(LOGS, exist_ok=True)
        self.run_id = f'{datetime.now():%Y%m%d_%H%M%S}'
        self.logfile = os.path.join(LOGS, f'run_{self.run_id}.log')
        self._logfile = None

    # --- tiện ích
    def _write_log(self, text):
        try:
            if self._logfile is not None:
                self._logfile.write(text)
            else:
                with open(self.logfile, 'a', encoding='utf-8') as f:
                    f.write(text)
        except OSError:
            pass

    def log(self, msg, level='info'):
        line = f'{datetime.now():%H:%M:%S} {msg}'
        self._write_log(line + ('' if level == 'info' else f'  [{level}]') + '\n')
        self.on_log(line, level)

    def trace(self, msg):
        self._write_log(f'{datetime.now():%H:%M:%S.%f}'[:-3] + f' {msg}  [trace]\n')

    def stop(self, now=False):
        """Lần 1: làm nốt việc đang dở (lượt mua, đóng bảng / popup vừa mở) rồi dừng. Lần 2 (hoặc now=True): dừng
        ngay ở lần xem màn hình kế tiếp."""
        if now or self._stop.is_set():
            self._stop_now.set()
        if not self._stop.is_set():
            self._stop.set()
            if self.thread is not None and self.thread.is_alive() and not now:
                self.log(t('log_stop_requested'))
        self._pause.clear()

    @property
    def stopping(self):
        return self._stop.is_set()

    def check_stop(self):
        if self._stop_now.is_set():
            raise StopRequested()

    def request_pause(self):
        if not self._pause.is_set():
            self._pause.set()
            self.log(t('log_pause_requested'))

    def resume(self):
        self._pause.clear()

    @property
    def pause_requested(self):
        return self._pause.is_set()

    def elapsed(self):
        if self.started is None:
            return 0.0
        now = time.time()
        paused = self.paused_secs + (now - self.pause_start if self.pause_start else 0.0)
        return now - self.started.timestamp() - paused

    def time_up(self):
        return self.cfg.max_minutes > 0 and self.elapsed() >= self.cfg.max_minutes * 60

    def pause_point(self):
        """Đã bấm Tạm dừng: chờ tới khi bấm Chạy tiếp (hoặc Dừng). Trả về True nếu đã tạm dừng."""
        if not self._pause.is_set() or self.stopping:
            return False
        self.paused, self.pause_start = True, time.time()
        self.log(t('log_paused'), 'warn')
        self.on_update(self)
        try:
            while self._pause.is_set() and not self.stopping:
                self.check_stop()
                time.sleep(0.1)
        finally:
            self.paused_secs += time.time() - self.pause_start
            self.paused, self.pause_start = False, None
            self.on_update(self)
        if not self.stopping:
            self.log(t('log_resumed'))
        return True

    def _remember(self, img):
        self._diag_buf.remember(img)

    def dump_recent(self):
        return self._diag_buf.dump(os.path.join(DIAG, f'run_{self.run_id}'), DIAG, DIAG_KEEP_RUNS)

    def save_debug(self, img, tag):
        path = os.path.join(LOGS, f'{datetime.now():%Y%m%d_%H%M%S}_{tag}.png')
        if img is not None:
            imwrite(path, img)
            raw = getattr(self.win, 'last_raw', None)
            if raw is not None and raw.shape[:2] != img.shape[:2]:
                imwrite(path[:-4] + '_raw.png', raw)
            try:
                fh, fw = img.shape[:2]
                raw_part = f' raw={raw.shape[1]}x{raw.shape[0]}' if raw is not None else ''
                scores = self.vision.diagnose(img) if getattr(self, 'vision', None) else ''
                self.log(f'[diag] {tag} frame={fw}x{fh}{raw_part}' + (f' {scores}' if scores else ''))
            except Exception:
                pass
        return path

    def fail(self, key, tag, img=None, **kw):
        """BotError với chữ `key` và ảnh màn hình hiện tại."""
        if img is None:
            try:
                img = self.win.capture()
            except Exception:
                img = None
        return BotError(t(key, **kw) + t('image', path=self.save_debug(img, tag)))

    def wait_restored(self):
        self.waiting, self.pause_start = True, time.time()
        self.log(t('log_wait_minimized'), 'warn')
        self.on_update(self)
        try:
            while self.win.alive() and self.win.minimized():
                self.check_stop()
                time.sleep(0.2)
        finally:
            waited = time.time() - self.pause_start
            self.paused_secs += waited
            self._shift += waited
            self.waiting, self.pause_start = False, None
            self.on_update(self)
        self.log(t('log_restored'))
        self._stop_now.wait(1.0)

    def grab(self, timeout=15.0):
        deadline = time.time() + timeout
        while True:
            self.check_stop()
            if not self.win.alive():
                raise BotError(t('err_game_closed'))
            if self.win.minimized():
                if self.cfg.auto_restore:
                    if self.adb:
                        restore_emulator(self.win, lambda: self.log(t('log_auto_restored'), 'warn'))
                    else:
                        self.win.restore_no_focus()
                        self._stop_now.wait(1.0)
                        if not self.win.minimized():
                            self.log(t('log_auto_restored'), 'warn')
                if self.win.minimized():
                    self.wait_restored()
                deadline = time.time() + timeout
                continue
            t0 = time.perf_counter()
            img = self.win.capture()
            dt_ms = (time.perf_counter() - t0) * 1000.0
            if dt_ms > 500.0:
                now = time.monotonic()
                if now - self._slow_logged_at >= 5.0:
                    self._slow_logged_at = now
                    self.trace(f'[slow] capture={dt_ms:.0f}ms')
            if img is not None:
                if self.win.content_width() < MIN_CONTENT_W:
                    raise BotError(t('err_small', min=MIN_CONTENT_W))
                self._remember(img)
                return img
            if time.time() > deadline:
                raise BotError(t('err_no_capture'))
            time.sleep(0.3)

    def wait_pointer(self):
        """Chuột thật đang di chuyển trên cửa sổ game thì chờ nó đứng yên / rời game (tối đa POINTER_TIMEOUT giây).
        Giả lập: bấm qua ADB, chuột thật không ảnh hưởng."""
        if self.adb:
            return
        since = time.time()
        pos = self.win.cursor_on_game()
        if pos != self._cursor:
            self._cursor, self._cursor_moved = pos, time.time()
        while self._cursor is not None and time.time() - self._cursor_moved < POINTER_STILL:
            self.check_stop()
            if time.time() - since > POINTER_TIMEOUT:
                raise BotError(t('err_pointer'))
            time.sleep(0.03)
            pos = self.win.cursor_on_game()
            if pos != self._cursor:
                self._cursor, self._cursor_moved = pos, time.time()

    def pause(self, base):
        if self.cfg.tap_delay:
            base = random.uniform(max(base, TAP_DELAY[0]), max(base, TAP_DELAY[0]) + TAP_JITTER)
        self._stop_now.wait(base)

    def click(self, point, check, what, screen, spread=(0, 0), allow=(), skip=None):
        """Bấm `point` chỉ khi ảnh chụp ngay trước đó vẫn đúng màn hình (`check(ảnh)`); trả về ảnh đó. Sai thì nhìn thêm
        tối đa LOOK_AGAIN giây: phép kiểm đúng lại thì bấm; `skip(ảnh)` đúng (ở ảnh đầu hay bất kỳ ảnh nào sau đó) thì
        không bấm, không dừng, trả về None ngay (làm lại ở vòng sau); hết LOOK_AGAIN mà là màn đã biết (màn Rèn, bảng
        Upgrade, popup đã biết, popup kết quả, Challenge đã bắt đầu) thì cũng trả về None (vòng chính xử lý), màn lạ thì
        dừng (màn hình đã đổi). Điểm bấm cuối cùng (sau khi lệch ngẫu nhiên) rơi vào vùng cấm của màn `screen` (trừ các
        vùng `allow`) thì dừng, không bấm."""
        self.wait_pointer()
        img = self.grab()
        if not check(img):
            if skip and skip(img):
                self.trace(f'not clicking {what}: no longer needed')
                return None
            deadline = time.time() + LOOK_AGAIN
            while True:
                self._stop_now.wait(0.1)
                img = self.grab()
                if check(img):
                    self.trace(f'{what}: screen right again after a look, clicking')
                    break
                if skip and skip(img):
                    self.trace(f'not clicking {what}: no longer needed')
                    return None
                if time.time() >= deadline:
                    seen = self.vision.screen(img)
                    if seen in ('main', 'upgrade') + POPUPS + RESULTS + RUNNING:
                        self.trace(f'not clicking {what}: {seen} on screen, doing it later')
                        return None
                    raise self.fail('err_screen_changed', 'screen_changed', img, what=what)
        bx, by = point
        if self.cfg.tap_offset:
            bx += random.uniform(-spread[0], spread[0])
            by += random.uniform(-spread[1], spread[1])
        zone = forbidden_zone((bx, by), screen, allow)
        if zone:
            raise self.fail('err_forbidden_tap', 'forbidden', img, what=what, zone=t(ZONE_KEYS[zone]))
        if self.cfg.tap_delay:
            self.win.click(bx, by, hold=random.uniform(*TAP_HOLD))
        else:
            self.win.click(bx, by)
        self.trace(f'click {what} ({bx:.0f}, {by:.0f}) on {screen}')
        return img

    def tap_again(self, point, still, what, screen, spread, tries, allow=(), label=None):
        """Cú bấm trước bị game bỏ qua: chụp ảnh mới, chỉ bấm lần thứ `tries` khi ảnh đó (và ảnh click() kiểm ngay trước
        cú bấm) vẫn qua `still` (cùng phép kiểm của cú đầu, chưa có gì cú đầu làm đổi đã đổi). Trả về ảnh lúc bấm, hoặc
        None (không bấm, không lỗi: màn / trạng thái đã khác, phần gọi xử lý tiếp như cũ)."""
        if not still(self.grab()):
            return None
        self.trace(f'{label or what} tap ignored, tapping again (try {tries}/{MAX_TAP_TRIES})')
        return self.click(point, still, what, screen, spread, allow, skip=lambda im: True)

    def retap_until(self, point, still, what, screen, spread, effect, wait, last_wait=None, allow=(), label=None):
        """Cú bấm đầu đã gửi: chờ `effect(ảnh)` tối đa `wait` giây (ít nhất TAP_RETRY_WAIT; sau cú thứ MAX_TAP_TRIES:
        `last_wait`), chưa thấy thì bấm lại (tap_again) tới MAX_TAP_TRIES cú. Trả về (ảnh có tác dụng hoặc None, số cú
        đã bấm). Không bấm lại vì màn đã khác: chờ `effect` thêm tối đa `last_wait` giây (màn đang chuyển)."""
        wait = max(wait, TAP_RETRY_WAIT)
        tries = 1
        while True:
            last = tries >= MAX_TAP_TRIES
            img = self.wait_for(effect, last_wait if last and last_wait else wait)
            if img is not None or last:
                return img, tries
            if self.tap_again(point, still, what, screen, spread, tries + 1, allow, label) is None:
                return self.wait_for(effect, last_wait or wait), tries
            tries += 1

    def tap_until(self, point, check, what, screen, spread, effect, wait, last_wait=None, allow=(), skip=None,
                  label=None):
        """click() rồi retap_until() với cùng phép kiểm `check`. Trả về (ảnh có tác dụng hoặc None, số cú đã bấm); số cú
        0 = click() không bấm (làm lại sau)."""
        if self.click(point, check, what, screen, spread, allow, skip) is None:
            return None, 0
        return self.retap_until(point, check, what, screen, spread, effect, wait, last_wait, allow, label)

    def nap(self, interval):
        """Nghỉ giữa hai lần chụp trong wait_for / settle. Giả lập (ADB): lần chụp vừa rồi (screencap 0.15-0.45 s) đã là
        một phần quãng chờ, chỉ nghỉ phần `interval` còn thiếu (như Secret Shop); cửa sổ Steam: nghỉ đủ `interval`."""
        if self.adb:
            interval -= getattr(self.win, 'last_capture_ms', 0.0) / 1000.0
            if interval <= 0:
                return
        self._stop_now.wait(interval)

    def wait_for(self, cond, timeout, interval=0.1):
        deadline = time.time() + timeout
        while True:
            img = self.grab()
            if cond(img):
                return img
            if time.time() > deadline:
                return None
            self.nap(interval)

    def wait_state(self, states, timeout):
        """Chờ màn hình thành một trong `states`; trả về (ảnh, màn) hoặc (None, màn cuối cùng thấy)."""
        seen = [None]

        def cond(im):
            seen[0] = self.vision.screen(im)
            return seen[0] in states
        img = self.wait_for(cond, timeout)
        return img, seen[0]

    def settle(self, state, region, timeout=PANEL_MAX_WAIT, key=None, hold=None):
        """Chờ màn `state` đứng yên trong `region` liên tục `hold` giây (mặc định PANEL_HOLD; hết hiệu ứng mở / xếp lại); trả về ảnh
        cuối (vẫn là màn `state`) hoặc None nếu màn hình đã rời `state`. Có `key(ảnh)` thì giá trị đó cũng phải giữ
        nguyên (vd. vị trí các chấm: vật nhỏ dời chỗ không đủ làm đổi ảnh xám trung bình)."""
        deadline = time.time() + timeout
        hold = PANEL_HOLD if hold is None else hold
        ref, ref_key, since, img = None, None, time.time(), None
        while True:
            img = self.grab()
            if self.vision.screen(img) != state:
                return None
            cur = small_gray(img, region)
            cur_key = key(img) if key else None
            if ref is None or np.abs(cur - ref).mean() > PANEL_STILL or cur_key != ref_key:
                ref, ref_key, since = cur, cur_key, time.time()
            elif time.time() - since >= hold:
                return img
            if time.time() > deadline:
                return img
            self.nap(0.1)

    def cooling(self, job):
        return time.time() < self._cool.get(job, 0.0)

    def popup_instead(self, seen, expected, what):
        """Sau cú bấm mở `what` mà game hiện một popup "Tap to close" đã biết khác `expected` (vd. Forge Level Up tự
        hiện khi lò lên cấp, chạy thật 12/12): không phải lỗi. Trả về True để việc đang làm trả lại vòng chính (vòng
        chính đóng popup rồi chọn lại việc); màn khác (màn Rèn, màn lạ...) vẫn dừng như cũ. Không bấm thêm gì ở đây."""
        if seen in POPUPS and seen != expected:
            self.trace(f'{seen} popup appeared instead of {what}: closing it first')
            return True
        return False

    def request_open(self, img):
        """Popup Request mở và thấy tab "Daily Delivery" (không có banner phần thưởng đè lên): mới được bấm vào popup."""
        return self.vision.popup(img) == 'request' and self.vision.request_tab(img)

    def wait_request_tab(self, img=None):
        """Popup Request mà banner phần thưởng che tab (chỉ nhận ra nhờ dòng chân popup): chờ, không bấm gì, tới khi thấy
        lại tab. Trả về ảnh cuối: có tab, hoặc không còn là popup Request (phần gọi xem v.popup). Quá REQUEST_BANNER_WAIT
        giây (không tính lúc game thu nhỏ) thì dừng như popup lạ."""
        v = self.vision
        img = self.grab() if img is None else img
        since = None
        while v.popup(img) == 'request' and not v.request_tab(img):
            if since is None:
                since, shift = time.time(), self._shift
                self.trace('reward banner over the Request tabs: waiting, tapping nothing')
            elif time.time() - since - (self._shift - shift) > REQUEST_BANNER_WAIT:
                raise self.fail('err_unknown_popup', 'request_banner', img)
            self._stop_now.wait(0.1)
            img = self.grab()
        if since is not None:
            self.trace(f'Request tabs visible again after {time.time() - since:.1f} s')
        return img

    def settle_request(self, region, key):
        """settle() của popup Request mà ảnh trả về luôn thấy tab (banner phần thưởng che tab thì chờ banner tan rồi chờ
        đứng yên lại); `key` cũng phải giữ nguyên. None khi popup Request đã rời đi."""
        v = self.vision
        deadline, shift = time.time() + REQUEST_BANNER_WAIT, self._shift
        while True:
            if v.popup(self.wait_request_tab()) != 'request':
                return None
            img = self.settle('request', region, key=lambda im: (v.request_tab(im), key(im)))
            if img is None or v.request_tab(img):
                return img
            if time.time() - (self._shift - shift) > deadline:     # không tính lúc game thu nhỏ (như bản Android)
                raise self.fail('err_unknown_popup', 'request_banner', img)

    # --- popup
    def close_popup(self, kind):
        """Đóng popup đã biết `kind` bằng cách chạm vào dòng "Tap to close.", rồi kiểm popup đã đóng; popup vẫn y nguyên
        thì chạm lại (tối đa MAX_TAP_TRIES cú). Popup Request có banner phần thưởng che tab: chờ banner tan rồi mới chạm."""
        v = self.vision
        self.pause(POPUP_SETTLE)
        img = self.grab()
        if kind == 'request':
            img = self.wait_request_tab(img)
            still = self.request_open
        else:
            still = lambda im: v.popup(im) == kind      # noqa: E731
        point = v.tap_close_point(img) if still(img) else None
        if point is None:
            return
        img, n = self.tap_until(point, still, 'Tap to close', kind, SPREAD['tap_close'], lambda im: v.popup(im) != kind,
                                TAP_RETRY_WAIT, ACTION_TIMEOUT)
        if n == 0:
            return              # popup đã đổi ngay trước cú chạm: vòng chính xem lại
        if img is None:
            raise self.fail('err_popup_stuck', 'popup_stuck', what=screen_text(kind))
        self.log(t('log_popup_closed', what=screen_text(kind)))

    # --- các việc
    def sell_due(self, img):
        """Lý do bán kho trên ảnh màn Rèn `img`: ('full', None) khi có huy hiệu "Full", ('at', (số đồ, sức chứa)) khi
        số đồ đọc được >= ngưỡng sell_at, hoặc None. Không đọc số khi sell_at = 0; đọc không chắc (số bay lên che dòng
        số) = chưa bán, xem lại lần sau."""
        c, v = self.cfg, self.vision
        if not c.sell:
            return None
        if v.storage_full(img):
            return 'full', None
        if c.sell_at > 0:
            count = v.storage_count(img)
            if count is not None and count[0] >= c.sell_at:
                return 'at', count
        return None

    def after_loss_checks(self):
        """Đang trong chế độ "sau khi thua": bật cả Mua nâng cấp lẫn Challenge và đã thua từ lần thắng gần nhất."""
        c = self.cfg
        return c.upgrade and c.challenge and self._after_loss

    def check_due(self):
        """Sau khi thua: phải mở bảng Upgrade xem còn thẻ có giá không (kể cả khi nút Upgrade không có mũi tên).
        'due': ngay; 'priced' / 'unsure' (chưa đủ UNSURE_FIGHT_AFTER lần): khi hết UPGRADE_COOLDOWN."""
        if not self.after_loss_checks():
            return False
        if self._verdict == 'due':
            return True
        if self._verdict == 'priced' or (self._verdict == 'unsure' and self._unsure_checks < UNSURE_FIGHT_AFTER):
            return not self.cooling('upgrade')
        return False

    def challenge_allowed_after_loss(self):
        """Sau khi thua chỉ đánh lại khi đã mua hết nâng cấp, hoặc đã UNSURE_FIGHT_AFTER lần liên tiếp không chắc."""
        return self._verdict == 'bought' or (self._verdict == 'unsure'
                                             and self._unsure_checks >= UNSURE_FIGHT_AFTER)

    def retry_mode(self):
        """Thua lúc này thì bấm Retry: đã thua từ lần thắng gần nhất và bảng Upgrade đã chắc chắn mua hết."""
        return self.after_loss_checks() and self._verdict == 'bought'

    def next_job(self, img):
        """Việc cần làm trên màn Rèn (đã nhận ra là 'main'), hoặc None. Thứ tự (Đại ca chọn 17/12): bán, FEVER, Mission,
        Request, nâng cấp, Challenge; không có gì mà FEVER đủ lúc Artena mệt thì chờ Artena hồi. Sau khi thua: mở bảng
        Upgrade theo check_due() (không cần mũi tên trên nút) và chỉ bấm Challenge khi challenge_allowed_after_loss()."""
        v, c = self.vision, self.cfg
        if self.sell_due(img):
            return self.sell
        rested_wait = False
        if v.fever_active(img):
            self._fever_tired_misses = 0    # Fever đang bật (vòng 100% đã dùng): đếm lại từ đầu
        if c.fever and v.fever_ready(img):
            if not v.artena_tired(img):
                return self.fever
            rested_wait = True          # Artena mệt: làm việc khác trước, không có gì thì chờ Artena hồi rồi bấm FEVER
        if c.missions and v.mission_claimable(img):
            return self.claim_mission
        if c.claim_requests and self._request_idle and not v.request_dot(img) and not v.request_new(img):
            # chấm trên nút đã tắt sau những lần mở mà không có gì để nhận: chờ lại từ đầu (chấm hiện lại thì mở khi đã
            # qua REQUEST_COOLDOWN kể từ lần mở trước, không chờ hết lượt chờ đã gấp đôi)
            self._request_idle = 0
            self._cool['request'] = min(self._cool.get('request', 0.0), self._request_idle_at + REQUEST_COOLDOWN)
        if c.claim_requests and not self.cooling('request') and not self.requests_done_today() and (v.request_dot(img) or v.request_new(img)):
            return self.claim_request
        # nâng cấp trước Challenge (Đại ca chọn 13/12): lần đầu chỉ bấm Challenge khi nút Upgrade hết mũi tên (hoặc lần
        # mở bảng gần nhất không mua được gì, hoặc tắt việc nâng cấp); sau khi thua thì theo bảng Upgrade (check_due)
        if c.upgrade and ((not self.cooling('upgrade') and (v.upgrade_badge(img) or v.upgrade_new(img)))
                          or self.check_due()):
            return self.open_upgrade
        if c.challenge and not self.cooling('challenge') and v.challenge_dots(img) == len(CHALLENGE_DOTS) \
                and (not self.after_loss_checks() or self.challenge_allowed_after_loss()):
            return self.challenge
        return self.wait_rested if rested_wait else None

    def sell(self, img):
        """Kho đầy / đạt ngưỡng sell_at: mở kho -> bấm Sell All -> kiểm kho đã hết "Full" (và khi bán theo ngưỡng: số đồ
        đã giảm, nếu đọc được). Game bỏ qua cú bấm (Xiaomi 12/12) thì bấm lại, tối đa MAX_TAP_TRIES cú mỗi nút: ô kho
        khi sau STORAGE_OPEN_WAIT vẫn màn Rèn, vẫn cần bán và chưa bấm Dừng; Sell All khi sau SELL_ALL_WAIT kho vẫn y
        nguyên. Sau đó chờ màn Rèn tối đa SELL_TIMEOUT tính từ cú bấm Sell All cuối. Không bấm gì khác trong kho."""
        v = self.vision
        due = self.sell_due(img)
        if not due:
            return
        reason, before = due
        skip = None
        if reason == 'full':
            self.log(t('log_storage_full'))
        else:
            skip = lambda im: v.is_screen(im, 'main')      # noqa: E731  vẫn màn Rèn mà số bị che / đã ít hơn: để sau
        self.pause(SETTLE_DEFAULT)
        due_now = lambda im: v.is_screen(im, 'main') and self.sell_due(im) is not None     # noqa: E731
        if self.click(STORAGE_TAP, due_now, t('what_storage'), 'main', SPREAD['storage'], skip=skip) is None:
            return
        if reason == 'at':                  # ghi sau cú bấm: lần bỏ qua (số bị che) không ghi "bán hết"
            self.log(t('log_storage_at', n=before[0], limit=self.cfg.sell_at))
        tries = 1
        img, seen = self.wait_state(('storage',), STORAGE_OPEN_WAIT)
        while img is None and seen == 'main' and tries < MAX_TAP_TRIES:
            # game bỏ qua cú bấm: bấm lại, cùng phép kiểm như cú đầu. Ảnh kiểm ngay trước cú bấm mà vẫn màn Rèn nhưng
            # hết cần bán (số bị che / đã ít hơn / hết "Full") thì để sau, không lỗi; kho vừa mở muộn hay màn khác thì
            # không bấm, chờ tiếp như cũ. Đã bấm Dừng (lần 1): chưa mở gì nên không còn việc dở, thôi luôn (kho mở muộn
            # thì vòng chính đóng như mọi popup).
            if self.stopping:
                self.trace('storage did not open and Stop was pressed: not tapping again')
                return
            now = self.grab()
            if not due_now(now):
                if v.is_screen(now, 'main'):
                    self.trace('storage no longer due after the ignored tap: not selling now')
                    return
                break
            self.trace(f'storage tap ignored, tapping again (try {tries + 1}/{MAX_TAP_TRIES})')
            at_tap = []
            if self.click(STORAGE_TAP, due_now, t('what_storage'), 'main', SPREAD['storage'],
                          skip=lambda im: at_tap.append(v.screen(im)) or True) is None:
                if at_tap[-1] == 'main':
                    self.trace('storage no longer due after the ignored tap: not selling now')
                    return
                break
            tries += 1
            img, seen = self.wait_state(('storage',), STORAGE_OPEN_WAIT)
        if img is None:
            img, seen = self.wait_state(('storage',), max(0.0, ACTION_TIMEOUT - STORAGE_OPEN_WAIT))
        if img is None:
            if self.popup_instead(seen, 'storage', 'the storage'):
                return
            if seen == 'main' and tries >= MAX_TAP_TRIES:
                raise self.fail('err_no_effect', 'storage_not_open', what=t('what_storage'), n=tries)
            raise self.fail('err_unexpected', 'storage_not_open', what=t('what_storage'), seen=screen_text(seen))
        # chờ danh sách đồ hiện xong (popup mở ra trắng trước, đồ hiện sau)
        img = self.settle('storage', STORAGE_PANEL)
        if img is None:
            # popup đã biết khác phủ lên kho trước khi bấm Sell All (chưa bán gì): vòng chính đóng nó, kho bên dưới
            # (nếu còn) cũng là popup đã biết nên được đóng tiếp, lần sau mới bán
            now = self.grab()
            if self.popup_instead(v.screen(now), 'storage', 'the storage'):
                return
        if img is None or not v.sell_all_ready(img):
            raise self.fail('err_unexpected', 'storage_changed', img, what=t('what_storage'),
                            seen=screen_text(v.screen(img) if img is not None else None))
        pressed_img = self.click(SELL_ALL, v.sell_all_ready, 'Sell All', 'storage', SPREAD['sell_all'])
        if pressed_img is None:
            return                          # popup / màn đã biết khác thay cho kho (chưa bán gì): vòng chính xử lý
        pressed = time.time()
        panel, count_strip = small_gray(pressed_img, STORAGE_PANEL), small_gray(pressed_img, STORAGE_COUNT_STRIP)

        def untouched(im):
            """Kho vẫn y nguyên như ảnh lúc bấm Sell All: nút Sell All còn sáng (vẫn popup kho, không popup / hộp thoại
            nào khác phủ lên), dòng "N/cap" và danh sách đồ không đổi."""
            return (v.sell_all_ready(im)
                    and np.abs(small_gray(im, STORAGE_COUNT_STRIP) - count_strip).mean() <= STRIP_CHANGED
                    and np.abs(small_gray(im, STORAGE_PANEL) - panel).mean() <= PANEL_STILL)
        # Game thật: bán xong kho đóng < 0.6 s. Chỉ khi suốt SELL_ALL_WAIT kho vẫn y nguyên (chắc chắn game bỏ qua cú
        # bấm) mới bấm Sell All lại, kiểm lại ngay trước cú bấm; thấy gì khác thì không bấm nữa. Tối đa MAX_TAP_TRIES
        # lần mỗi lượt.
        tries = 1
        while tries < MAX_TAP_TRIES and self.wait_for(lambda im: not untouched(im),
                                                      max(SELL_ALL_WAIT, TAP_RETRY_WAIT)) is None:
            if self.tap_again(SELL_ALL, untouched, 'Sell All', 'storage', SPREAD['sell_all'], tries + 1) is None:
                break
            tries += 1
            pressed = time.time()
        # Chờ kho đóng về màn Rèn; còn mở (đã bán xong) thì đóng bằng Tap to close (không bấm Sell All nữa)
        img, seen = self.wait_state(('main',), max(0.0, SELL_TIMEOUT - (time.time() - pressed)))
        if img is None and seen == 'storage':
            self.close_popup('storage')
            img, seen = self.wait_state(('main',), ACTION_TIMEOUT)
        if img is None:
            # kho đã đóng mà popup đã biết khác hiện lên (vd. Forge Level Up): vòng chính đóng nó. Bỏ qua lần kiểm
            # "Full" / số đồ của lượt bán này (không tính là đã bán); lần xem kho kế tiếp sẽ bán lại nếu vẫn cần.
            if self.popup_instead(seen, 'storage', 'the forge after Sell All'):
                return
            raise self.fail('err_unexpected', 'after_sell', what='Sell All', seen=screen_text(seen))
        if v.storage_full(img):
            raise self.fail('err_sell_failed', 'sell_failed', img)
        if reason == 'at':
            after = v.storage_count(img)
            if after is not None and after[0] >= before[0]:
                raise self.fail('err_sell_not_less', 'sell_failed', img, n=after[0])
        self.sold += 1
        self.log(t('log_sold', n=self.sold), 'win')
        self.on_update(self)

    def wait_rested(self, img):
        """FEVER đủ nhưng Artena đang mệt: chờ chút rồi xem lại (không bấm, không chờ cả check_every)."""
        self.trace('FEVER ready but Artena is tired: waiting')
        self.idle(TIRED_RECHECK)

    def fever(self, img):
        """Vòng FEVER đủ 100%: bấm, kiểm Fever đã bật (viền lửa / hết 100%); game bỏ qua cú bấm (vòng vẫn 100%, Artena
        khoẻ) thì bấm lại, tối đa MAX_TAP_TRIES cú. Game bỏ qua cú bấm vì Artena mệt (vòng thể lực cạn đúng lúc bấm, chạy
        thật 12/12) thì không tính là lỗi: vòng chính chờ Artena hồi rồi bấm lại; bị bỏ qua vì mệt FEVER_TIRED_MISSES lần
        liên tiếp thì dừng."""
        v = self.vision
        self.pause(SETTLE_DEFAULT)
        if v.artena_tired(self.grab()):
            return                                      # mệt: vòng chính chờ Artena hồi rồi bấm (không tính là lỗi)
        # Chạy thật 11/12: game có lúc bỏ qua cú bấm FEVER, và chữ "100%" có khung nháy mất -> chỉ tin viền lửa (đang
        # Fever). Chưa thấy lửa mà vòng vẫn 100%, Artena khoẻ thì bấm lại (Fever đã bật thì vòng hết 100%, không bật 2 lần).
        if self.click(FEVER_TAP, lambda im: v.is_screen(im, 'main') and not v.fever_active(im), 'FEVER', 'main',
                      SPREAD['fever']) is None:
            return
        still = lambda im: v.is_screen(im, 'main') and v.fever_ready(im) and not v.artena_tired(im)     # noqa: E731
        tries = 1
        while True:
            tired_seen = []

            def started(im):
                main = v.screen(im) == 'main'
                if main and v.artena_tired(im):
                    tired_seen.append(True)     # mệt ở bất kỳ khung nào lúc chờ: game bỏ qua cú bấm vì mệt
                return not main or v.fever_active(im)

            img = self.wait_for(started, max(FEVER_CONFIRM, TAP_RETRY_WAIT))
            if img is not None:
                break
            again = self.grab()
            again_main = v.is_screen(again, 'main')
            if tired_seen or (again_main and v.artena_tired(again)):
                self._fever_tired_miss()
                return
            if not again_main:
                return                                  # màn khác: vòng chính xử lý
            if tries >= MAX_TAP_TRIES:
                raise self.fail('err_fever_no_effect', 'fever', again, n=tries)
            if self.tap_again(FEVER_TAP, still, 'FEVER', 'main', SPREAD['fever'], tries + 1) is None:
                again = self.grab()
                if started(again):
                    img = again                         # Fever vừa bật (muộn) / màn khác: như cú bấm đã có tác dụng
                    break
                if v.artena_tired(again):
                    self._fever_tired_miss()            # Artena mệt ngay trước cú bấm lại: tính là 1 lần bỏ qua vì mệt
                    return
                # chữ "100%" nháy mất đúng lúc kiểm: không bấm, vòng chính xem lại (chưa đủ MAX_TAP_TRIES cú: không lỗi)
                self.trace('FEVER not ready on the check before tapping again: back to the main loop')
                return
            tries += 1
        self._fever_tired_misses = 0
        if v.screen(img) == 'main':
            self.fevers += 1
            self.log(t('log_fever', n=self.fevers), 'win')
            self.on_update(self)
        self.pause(FEVER_SETTLE)

    def _fever_tired_miss(self):
        """Game bỏ qua cú bấm FEVER vì Artena mệt: không phải lỗi; FEVER_TIRED_MISSES lần liên tiếp thì dừng."""
        self._fever_tired_misses += 1
        if self._fever_tired_misses >= FEVER_TIRED_MISSES:
            raise self.fail('err_fever_ignored_tired', 'fever', n=FEVER_TIRED_MISSES)
        self.trace('FEVER tap ignored: Artena is tired, trying again when she has rested')

    def challenge(self, img):
        """Đủ 4/4 điều kiện: mở popup Promotion Rewards, bấm Challenge chỉ khi nút sáng (chắc chắn). Chưa sáng / không
        chắc: đóng popup, ghi log, chờ CHALLENGE_COOLDOWN rồi mới xem lại. Game bỏ qua cú bấm chữ Challenge / nút
        Challenge (màn / popup vẫn y nguyên) thì bấm lại, tối đa MAX_TAP_TRIES cú mỗi bước. Ngay trước cú bấm mà Challenge
        đã bắt đầu (màn mở đầu / màn đánh): không bấm gì, chờ kết quả như sau một cú bấm Challenge."""
        v = self.vision
        self.pause(SETTLE_DEFAULT)
        full = len(CHALLENGE_DOTS)
        begun = []

        def started(im):
            if v.screen(im) in RUNNING:
                begun.append(True)
                return True
            return False
        seen = [None]

        def opened(im):
            seen[0] = v.screen(im)
            return seen[0] == 'challenge'
        img, n = self.tap_until(CHALLENGE_LABEL, lambda im: v.is_screen(im, 'main') and v.challenge_dots(im) == full,
                                t('what_challenge_popup'), 'main', SPREAD['challenge_label'], opened,
                                STORAGE_OPEN_WAIT, ACTION_TIMEOUT, skip=started, label='Challenge popup')
        if begun:
            self.challenge_started()
            return
        if n == 0:
            return                      # màn đã đổi ngay trước cú bấm (vẫn màn đã biết): vòng chính xem lại
        if img is None:
            if self.popup_instead(seen[0], 'challenge', 'Promotion Rewards'):
                return
            if seen[0] == 'main' and n >= MAX_TAP_TRIES:
                raise self.fail('err_no_effect', 'challenge_not_open', what=t('what_challenge_popup'), n=n)
            if seen[0] == 'main':
                self.trace('Challenge no longer 4/4 after an ignored tap: not opening now')
                return
            raise self.fail('err_unexpected', 'challenge_not_open', what='Challenge', seen=screen_text(seen[0]))
        img = self.settle('challenge', (388, 438, 576, 502))
        state = v.challenge_button(img) if img is not None else None
        if state != 'lit':
            mean, sat, white = v.button_style(img) if img is not None else (0, 0, 0)
            self.log(t('log_challenge_not_lit', mins=f'{CHALLENGE_COOLDOWN / 60:g}'), 'warn')
            self.trace(f'challenge button: state={state} mean={mean:.0f} sat={sat:.0f} white={white}')
            self._cool['challenge'] = time.time() + CHALLENGE_COOLDOWN
            self.close_popup('challenge')
            return
        lit = lambda im: v.popup(im) == 'challenge' and v.challenge_button(im) == 'lit'     # noqa: E731
        # nút phải biến mất (popup đóng / hoạt cảnh); còn sáng y nguyên sau CHALLENGE_PRESS_WAIT thì bấm lại
        img, n = self.tap_until(CHALLENGE_BTN, lit, 'Challenge', 'challenge', SPREAD['challenge_btn'],
                                lambda im: not lit(im), CHALLENGE_PRESS_WAIT, ACTION_TIMEOUT, skip=started)
        if begun:
            self.challenge_started()
            return
        if n == 0:
            return                      # popup đã đóng / màn đã biết khác: vòng chính xem lại, không lỗi
        if img is None:
            raise self.fail('err_no_effect', 'challenge', what='Challenge', n=n)
        self.challenge_started()

    def challenge_started(self, log=True):
        """Đã bấm Challenge / Retry / Confirm của hộp thoại hỏi lại (hoặc Challenge đã bắt đầu): đếm ngược 3-2-1-START
        (màn lạ) rồi màn đánh 20 s ('challenge_run'): vòng chính chờ, không bấm gì, không làm việc nào khác tới khi thấy
        màn mở đầu / màn đánh / popup kết quả (hoặc hết CHALLENGE_WAIT); popup kết quả do challenge_result xử lý."""
        self._grace_until = self._challenge_pending = time.time() + CHALLENGE_WAIT
        if log:
            self.log(t('log_challenge_started'))

    def challenge_result(self, kind):
        """Popup kết quả Challenge: chờ popup đứng yên (nút đã hiện xong), rồi bấm; popup còn y nguyên sau
        RESULT_RETRY_WAIT thì bấm lại, tối đa MAX_TAP_TRIES cú. Thắng -> Confirm, đếm lại từ đầu. Thua (đếm mỗi popup một
        lần, ngay khi cú bấm có tác dụng):
        - retry_mode() (đã thua từ lần thắng trước và bảng Upgrade chắc chắn đã mua hết), chưa tới lần thua thứ
          LOSS_STREAK_MAX, không Dừng / Tạm dừng / hết giờ -> Retry (allow=('retry_popup',)); hộp thoại hỏi lại (nếu có)
          do vòng chính bấm Confirm trong CHALLENGE_WAIT giây sau đó;
        - còn lại -> Back, đánh lại sau ít nhất CHALLENGE_RETRY giây và (bật Mua nâng cấp) sau khi xem bảng Upgrade;
          thua LOSS_STREAK_MAX lần liên tiếp thì dừng báo lỗi (sau cú Back)."""
        v = self.vision
        won = kind == 'challenge_success'
        self._challenge_pending = 0.0
        self._retry_until, self._after_retry = 0.0, False
        # chạy thật 13/12: cú bấm Back 0.84 s sau khi popup thua hiện bị game bỏ qua (popup còn đang hiện dần)
        if self.settle(kind, RESULT_BUTTONS_REGION, hold=POPUP_SETTLE) is None:
            return                      # popup đã rời đi: vòng chính xem màn mới
        use_retry = (not won and self.retry_mode() and self._loss_streak + 1 < LOSS_STREAK_MAX and not self.stopping
                     and not self.pause_requested and not self.time_up())
        if won:
            point, what, spread, allow = CONFIRM_BTN, 'Confirm', SPREAD['confirm_btn'], ()
        elif use_retry:
            point, what, spread, allow = RETRY_BTN, 'Retry', SPREAD['retry_btn'], ('retry_popup',)
        else:
            point, what, spread, allow = BACK_BTN, 'Back', SPREAD['back_btn'], ()
        img, n = self.tap_until(point, lambda im: v.popup(im) == kind, what, kind, spread,
                                lambda im: v.popup(im) != kind, RESULT_RETRY_WAIT, ACTION_TIMEOUT, allow=allow)
        if n == 0:
            return
        if img is None:
            raise self.fail('err_no_effect', 'challenge_result', what=what, n=n)
        self._grace_until = time.time() + CHALLENGE_WAIT      # hoạt cảnh quay về màn Rèn / trận đánh lại
        if won:
            self.challenges += 1
            self._loss_streak, self._after_loss = 0, False
            self._verdict, self._unsure_checks = 'due', 0
            self.log(t('log_challenge_won', n=self.challenges), 'win')
        elif use_retry:
            self.challenge_fails += 1
            self._loss_streak += 1
            self._retry_until, self._after_retry = time.time() + CHALLENGE_WAIT, True
            self.challenge_started(log=False)       # sau cùng: không làm việc nào khác tới khi trận đánh lại bắt đầu
            self.log(t('log_challenge_lost_retry', n=self.challenge_fails, streak=self._loss_streak), 'warn')
        else:
            self.challenge_fails += 1
            self._loss_streak += 1
            self._after_loss = True
            self._verdict_logged = None
            if self.cfg.upgrade:
                self._verdict, self._unsure_checks = 'due', 0
            self._cool['challenge'] = time.time() + CHALLENGE_RETRY
            self.log(t('log_challenge_lost', n=self.challenge_fails, streak=self._loss_streak,
                       secs=f'{CHALLENGE_RETRY:g}'), 'warn')
            if self._loss_streak >= LOSS_STREAK_MAX:
                self.on_update(self)                # bộ đếm hiện đủ LOSS_STREAK_MAX trước khi dừng
                raise self.fail('err_challenge_lost_streak', 'challenge_lost_streak', n=LOSS_STREAK_MAX)
        self.on_update(self)

    def claim_mission(self, img):
        """Thẻ Mission sáng viền: nhìn lại cho chắc, bấm thẻ, kiểm thẻ đã đổi (thẻ vẫn y nguyên, vẫn sáng viền sau
        MISSION_WAIT thì bấm lại, tối đa MAX_TAP_TRIES cú), chờ hết hoạt cảnh. Mission kế tiếp nếu cũng xong thì vòng
        chính nhận ở lượt sau."""
        v = self.vision
        ok = lambda im: v.is_screen(im, 'main') and v.mission_claimable(im)
        self.pause(MISSION_LOOK)
        before = self.grab()
        if not ok(before):
            return                                      # viền chỉ thoáng qua: không bấm
        before = self.click(MISSION_TAP, ok, t('what_mission'), 'main', SPREAD['mission'], allow=('mission',))
        if before is None:
            return
        img, n = self.retap_until(MISSION_TAP, lambda im: ok(im) and not mission_changed(before, im), t('what_mission'),
                                  'main', SPREAD['mission'],
                                  lambda im: v.screen(im) != 'main' or mission_changed(before, im), MISSION_WAIT,
                                  ACTION_TIMEOUT, allow=('mission',), label='Mission card')
        if img is None and n < MAX_TAP_TRIES:
            # thẻ không còn sáng viền / đã đổi đúng lúc kiểm trước cú bấm lại: không bấm, vòng chính xem lại
            self.trace('Mission card not glowing on the check before tapping again: back to the main loop')
            return
        if img is None:
            raise self.fail('err_no_effect', 'mission', what=t('what_mission'), n=n)
        if v.screen(img) != 'main':
            return              # popup / màn khác hiện ngay sau cú bấm: vòng chính xử lý, chưa tính là đã nhận
        self.missions += 1
        self.log(t('log_mission', n=self.missions), 'win')
        self.on_update(self)
        self._stop_now.wait(MISSION_SETTLE)

    def requests_done_today(self):
        """Đã nhận hết Request trong ngày trong game hiện tại của máy chủ đang chọn (thẻ trái nhất đã "Complete"; đổi
        ngày / đổi máy chủ: chưa). Ghi log một lần mỗi ngày trong lượt chạy."""
        day, reset = game_day(self.cfg.server)
        if self.cfg.request_day != day:
            return False
        if self._request_day_logged != day:
            self._request_day_logged = day
            self.log(t('log_request_done_today', time=reset))
        return True

    def wait_request_claimed(self):
        """Sau cú bấm thẻ Request: trả về ảnh ngay khi popup Request không còn (popup / màn khác), hoặc ảnh khi popup
        Request đã hết chấm cam liên tục REQUEST_CONFIRM giây; None nếu tới REQUEST_TIMEOUT vẫn còn chấm. Chấm hiện lại
        thì đếm lại từ đầu (một khung lẻ thiếu chấm không tính là đã nhận). Banner phần thưởng che tab (chạy thật 13/12):
        chờ banner tan (wait_request_tab, không bấm), thời gian đó không tính vào REQUEST_TIMEOUT, rồi mới đọc chấm trên
        các ảnh thấy tab."""
        v = self.vision
        deadline = time.time() + REQUEST_TIMEOUT
        since = None
        while True:
            img = self.grab()
            if v.popup(img) == 'request' and not v.request_tab(img):
                t0 = time.time()
                img = self.wait_request_tab(img)
                deadline += time.time() - t0
                since = None
            if v.popup(img) != 'request':
                return img
            if v.request_claimable_dots(img):
                since = None
            elif since is None:
                since = time.time()
            elif time.time() - since >= REQUEST_CONFIRM:
                return img
            if since is None and time.time() > deadline:
                return None
            self._stop_now.wait(0.1)

    def request_all_complete(self):
        """Popup Request (tab Daily Delivery): chờ các thẻ đứng yên (thẻ vừa nhận dời về cuối danh sách) với kết quả
        đọc dấu "Complete" giữ nguyên PANEL_HOLD giây, rồi xem lại trên một ảnh mới sau REQUEST_CONFIRM giây. True chỉ
        khi chắc chắn: cả hai ảnh đều là popup Request không còn chấm, thẻ trái nhất "Complete", các thẻ không đổi;
        None khi popup đã rời đi; mọi trường hợp khác False (không khoá ngày: có thể mở lại, không bỏ sót thưởng)."""
        v = self.vision
        img = self.settle_request(REQUEST_CARDS_REGION, v.request_leftmost_complete)
        if img is None:
            return None
        if v.request_claimable_dots(img) or not v.request_leftmost_complete(img):
            return False
        self._stop_now.wait(REQUEST_CONFIRM)
        again = self.wait_request_tab()         # banner phần thưởng che tab: chờ tan rồi mới xem lại
        if v.popup(again) != 'request':
            return None
        still = np.abs(small_gray(again, REQUEST_CARDS_REGION) - small_gray(img, REQUEST_CARDS_REGION)).mean()
        return still <= PANEL_STILL and not v.request_claimable_dots(again) and v.request_leftmost_complete(again)

    def request_day_done(self, day):
        """Mọi thẻ Daily Delivery trong ngày `day` (ngày trong game lúc bấm mở popup) đã nhận: nhớ ngày đó (lưu vào
        settings.json) để không mở Request lại tới giờ reset của máy chủ, ghi log "đã nhận Request hôm nay" ngay (một
        lần mỗi ngày). Đã qua giờ reset trong lúc đọc popup (dấu "Complete" là của hôm qua): không nhớ gì, chờ
        REQUEST_COOLDOWN rồi mới mở lại (không lấy dấu cũ làm dấu của ngày mới)."""
        if game_day(self.cfg.server)[0] != day:
            self.trace('daily reset while the Request popup was open: day not stored')
            self._cool['request'] = time.time() + REQUEST_COOLDOWN
            return
        self.cfg.request_day = day
        try:
            self.cfg.save()
        except OSError as e:
            self.trace(f'could not save request_day: {e}')
        self.requests_done_today()

    def claim_request(self, img):
        """Nút Request có chấm cam: mở popup (cú bấm duy nhất được vào vùng 'request'), bấm vào thẻ đã xong trái nhất
        (game nhận hết các thẻ đã xong cùng lúc), chờ hết chấm, đóng popup. Game bỏ qua cú bấm nút / thẻ (vẫn màn Rèn có
        chấm / chấm vẫn đúng trên thẻ đó) thì bấm lại, tối đa MAX_TAP_TRIES cú mỗi bước. Sau khi nhận (hoặc khi không có
        gì để nhận): thẻ trái nhất "Complete" chắc chắn (request_all_complete) thì nhớ ngày, không mở lại tới giờ reset;
        không thì REQUEST_COOLDOWN giây sau mới xem lại (nút có chấm lại là nhận tiếp; mở liền nhau mà không có gì để
        nhận thì chờ gấp đôi mỗi lần, tối đa REQUEST_COOLDOWN_MAX). Không bấm tab, ô thưởng hay đồng hồ."""
        v = self.vision
        day = game_day(self.cfg.server)[0]      # ngày trong game lúc mở popup: qua giờ reset trong lúc đọc thì không nhớ
        self.pause(SETTLE_DEFAULT)
        # chấm vừa tắt (vẫn màn Rèn) ngay trước cú bấm: không bấm, không dừng, xem lại ở vòng sau. Game bỏ qua cú bấm
        # (vẫn màn Rèn, nút vẫn có chấm) thì bấm lại, tối đa MAX_TAP_TRIES cú
        seen = [None]

        def opened(im):
            seen[0] = v.screen(im)
            return seen[0] == 'request'
        img, n = self.tap_until(REQUEST_TAP, lambda im: v.is_screen(im, 'main') and (v.request_dot(im) or v.request_new(im)), t('zone_request'),
                                'main', SPREAD['request_btn'], opened, STORAGE_OPEN_WAIT, ACTION_TIMEOUT,
                                allow=('request',), skip=lambda im: v.is_screen(im, 'main'), label='Request button')
        if n == 0:
            return
        if img is None:
            if self.popup_instead(seen[0], 'request', 'the Request popup'):
                return
            if seen[0] == 'main' and n >= MAX_TAP_TRIES:
                raise self.fail('err_no_effect', 'request_not_open', what=t('zone_request'), n=n)
            if seen[0] == 'main':
                self.trace('Request button dot gone after an ignored tap: not opening now')
                return
            raise self.fail('err_unexpected', 'request_not_open', what=t('zone_request'), seen=screen_text(seen[0]))
        # chờ danh sách thẻ đứng yên (hết hiệu ứng mở / trượt) và thấy tab (banner phần thưởng tan) rồi mới đọc chấm
        img = self.settle_request(REQUEST_BAND, v.request_claimable_dots)
        if img is None:
            img = self.grab()
            seen = v.screen(img)
            if self.popup_instead(seen, 'request', 'the Request popup'):
                return
            raise self.fail('err_unexpected', 'request_changed', img, what=t('zone_request'), seen=screen_text(seen))
        dots = v.request_claimable_dots(img)
        if not dots:
            done = self.request_all_complete()
            if done is None:            # popup rời đi trong lúc đọc: vòng chính xử lý màn mới
                self._cool['request'] = time.time() + REQUEST_COOLDOWN
                return
            if done:                    # mọi thẻ đã nhận (có thể đã nhận bằng tay): xong cho hôm nay
                self.request_day_done(day)
            else:                       # chấm trên nút còn mà không có gì để nhận: lần sau chờ lâu gấp đôi
                self._cool['request'] = time.time() + min(REQUEST_COOLDOWN * 2 ** min(self._request_idle, 8),
                                                          REQUEST_COOLDOWN_MAX)
                self._request_idle += 1
                self._request_idle_at = time.time()
                self.log(t('log_request_none'))
            self.close_popup('request')
            return
        # chấm của thẻ đó mất hoặc dời chỗ ngay trước cú bấm (vẫn popup Request, thấy tab): không bấm, chỉ ghi vết, xem
        # lại sau. Banner phần thưởng che tab: không bấm (click nhìn lại tới LOOK_AGAIN, banner chưa tan thì cũng như trên)
        card = (min(dots[0] + REQUEST_CARD_DX, REQUEST_CARD_MAX_X), REQUEST_CARD_Y)
        card_ok = lambda im: self.request_open(im) and any(abs(x - dots[0]) <= 6     # noqa: E731
                                                           for x in v.request_claimable_dots(im))
        if self.click(card, card_ok, t('what_request_card'), 'request', SPREAD['request_card'],
                      skip=self.request_open) is None:
            self.trace('request dots moved before the tap: not claiming now')
            self._cool['request'] = time.time() + REQUEST_COOLDOWN
            self.close_popup('request')
            return
        # chấm vẫn còn đúng trên thẻ đó sau REQUEST_TIMEOUT: game bỏ qua cú bấm, bấm lại (tối đa MAX_TAP_TRIES cú)
        img, tries, moved = self.wait_request_claimed(), 1, False
        while img is None and tries < MAX_TAP_TRIES:
            if self.tap_again(card, card_ok, t('what_request_card'), 'request', SPREAD['request_card'], tries + 1,
                              label='Request card') is None:
                moved = True                            # chấm đã dời / popup đã đổi: xem lần nữa như sau cú bấm
                img = self.wait_request_claimed()
                break
            tries += 1
            img = self.wait_request_claimed()
        if img is not None and v.popup(img) != 'request':
            self._cool['request'] = time.time() + REQUEST_COOLDOWN
            return              # popup / màn khác hiện ngay sau cú bấm: vòng chính xử lý, chưa tính là đã nhận
        if img is None and not moved:   # chấm vẫn đúng trên thẻ đó sau mọi cú bấm: dừng
            raise self.fail('err_no_effect', 'request_card', what=t('what_request_card'), n=tries)
        if img is None:         # chấm còn nhưng đã dời chỗ: không bấm nữa, đóng popup, xem lại sau
            self._cool['request'] = time.time() + REQUEST_COOLDOWN
            self.log(t('log_request_unchanged'), 'warn')
        else:
            self.requests += 1
            self._request_idle = 0
            self.log(t('log_request', n=self.requests), 'win')
            self.on_update(self)
            # thẻ vừa nhận dời về cuối: thẻ trái nhất "Complete" = hết thẻ trong ngày -> nhớ ngày; còn thẻ chưa xong
            # (hoặc không chắc) thì chỉ chờ REQUEST_COOLDOWN, nút có chấm lại là nhận tiếp
            done = self.request_all_complete()
            if done is None:            # popup rời đi trong lúc đọc: vòng chính xử lý màn mới
                self._cool['request'] = time.time() + REQUEST_COOLDOWN
                return
            if done:
                self.request_day_done(day)
            else:
                self._cool['request'] = time.time() + REQUEST_COOLDOWN
        self.close_popup('request')

    def open_upgrade(self, img):
        """Mở bảng Upgrade (nút có mũi tên / huy hiệu "N", hoặc sau khi thua: check_due()) rồi upgrade_pass()."""
        v = self.vision
        self.pause(SETTLE_DEFAULT)
        forced = self.check_due()
        ready = lambda im: v.is_screen(im, 'main') and (v.upgrade_badge(im) or v.upgrade_new(im) or self.check_due())  # noqa: E731
        # game bỏ qua cú bấm (vẫn màn Rèn, nút còn mũi tên / vẫn phải xem bảng) thì bấm lại, tối đa MAX_TAP_TRIES cú
        seen = [None]

        def opened(im):
            seen[0] = v.screen(im)
            return seen[0] == 'upgrade'
        img, n = self.tap_until(UPGRADE_BTN, ready, 'Upgrade', 'main', SPREAD['upgrade_btn'], opened,
                                UPGRADE_OPEN_WAIT, ACTION_TIMEOUT)
        if n == 0:
            return
        if img is None:
            if self.popup_instead(seen[0], None, 'the Upgrade panel'):
                return              # chạy thật 12/12: Forge Level Up hiện thay cho bảng Upgrade
            if seen[0] == 'main' and n >= MAX_TAP_TRIES:
                raise self.fail('err_no_effect', 'upgrade_not_open', what='Upgrade', n=n)
            if seen[0] == 'main':
                self.trace('Upgrade panel check: panel not open after an ignored tap, looking again later'
                           if forced else 'Upgrade arrow gone after an ignored tap: not opening now')
                return
            raise self.fail('err_unexpected', 'upgrade_not_open', what='Upgrade', seen=screen_text(seen[0]))
        self.upgrade_pass()

    def scroll_cards(self):
        """Kéo danh sách thẻ sang trái một lần để xem các thẻ bên phải."""
        v = self.vision
        for x in (SCROLL_FROM, SCROLL_TO):
            zone = forbidden_zone((x, SCROLL_Y), 'upgrade')
            if zone:
                raise self.fail('err_forbidden_tap', 'forbidden', what=t('what_scroll'), zone=t(ZONE_KEYS[zone]))
        self.wait_pointer()
        img = self.grab()
        if not v.is_screen(img, 'upgrade'):
            raise self.fail('err_screen_changed', 'screen_changed', img, what=t('what_scroll'))
        self.win.drag_h(SCROLL_FROM, SCROLL_TO, SCROLL_Y)
        self.trace('drag cards left')

    def upgrade_pass(self):
        """Bảng Upgrade đang mở: bấm nút giá của thẻ có mũi tên cam đầu tiên (từ trái), chờ thẻ đổi và danh sách xếp
        lại xong, xem lại; hết mũi tên thì kéo sang phải xem một lần; rồi đóng bảng. Sau khi thua (after_loss_checks):
        đọc upgrades_left ở ảnh đứng yên đầu tiên không có mũi tên (r1), ảnh mới sau ARROW_LOOK (r2) và ảnh đứng yên
        sau lần kéo (r3) để kết luận còn thẻ có giá không (set_verdict); mỗi lần mua -> 'due' (xem lại ngay)."""
        v = self.vision
        bought, scrolled, interrupted = 0, False, False
        verdict_on = self.after_loss_checks()
        reads = []                                      # r1, r2, r3 (sau khi thua)
        moved = 0                                       # số lần liên tiếp thẻ xếp lại ngay trước cú bấm (chưa mua được)
        ready = None                                    # ảnh đã đứng yên ngay sau lần mua trước (khỏi chờ lại)
        for _ in range(MAX_UPGRADE_TAPS):
            img, ready = (ready, None) if ready is not None else (self.settle('upgrade', PANEL_REGION), None)
            if img is None:
                return                                  # bảng đã đóng / popup hiện: vòng chính xem tiếp
            if self.stopping or self.pause_requested:
                interrupted = True                      # Dừng / Tạm dừng: đóng bảng, không tính là "không mua được gì"
                break
            arrows = v.price_arrows(img)
            if not arrows:
                # mũi tên nhấp nháy: nhìn thêm một nhịp trước khi kết luận không còn thẻ nào mua được
                look = self.wait_for(lambda im: v.screen(im) != 'upgrade' or bool(v.price_arrows(im)), ARROW_LOOK)
                if look is not None and v.screen(look) != 'upgrade':
                    return                              # popup hiện: vòng chính xử lý
                if look is not None:
                    img, arrows = look, v.price_arrows(look)    # bảng đã đứng yên: dùng luôn khung thấy mũi tên
            if not arrows:
                if scrolled:
                    if verdict_on:
                        self.panel_read(img, reads)     # r3: ảnh đứng yên sau lần kéo
                    break
                if verdict_on:
                    self.panel_read(img, reads)         # r1: ảnh đứng yên đầu tiên không có mũi tên
                    again = self.grab()                 # r2: ảnh mới, sau ARROW_LOOK
                    if v.screen(again) != 'upgrade':
                        return                          # popup hiện: vòng chính xử lý
                    self.panel_read(again, reads)
                self.scroll_cards()
                scrolled = True
                continue
            ax, ay = arrows[0]
            before = img
            point = (ax + PRICE_TAP_DX, PRICE_TAP_Y)
            # ngay trước khi bấm: vẫn bảng Upgrade, và thẻ vẫn có mũi tên hoặc chưa đổi gì so với lúc thấy mũi tên
            # (mũi tên nhấp nháy nên có khung không thấy nó; thẻ không đổi = vẫn đúng thẻ mua được đó). Vẫn bảng Upgrade
            # mà thẻ đã đổi (danh sách vừa xếp lại sau lần mua trước): không bấm, không dừng, chờ bảng đứng yên rồi xem lại
            if self.click(point, lambda im: v.is_screen(im, 'upgrade') and (
                          any(abs(p[0] - ax) <= 6 for p in v.price_arrows(im)) or not card_changed(before, im, ax)),
                          t('what_upgrade_card'), 'upgrade', SPREAD['price'],
                          skip=lambda im: moved < UPGRADE_MOVED_RETRIES and v.is_screen(im, 'upgrade')) is None:
                if moved >= UPGRADE_MOVED_RETRIES and v.is_screen(self.grab(), 'upgrade'):
                    raise self.fail('err_screen_changed', 'screen_changed', what=t('what_upgrade_card'))
                moved += 1
                self.trace('upgrade cards moved before the tap: looking again')
                continue                                # ready đã là None: vòng sau chờ bảng đứng yên lại từ đầu
            moved = 0

            def changed(im):
                return v.screen(im) != 'upgrade' or card_changed(before, im, ax)
            # Thẻ vẫn y nguyên (cả sau khi bảng đứng yên: nút bị nhấn có thể chỉ lún xuống thoáng qua) sau UPGRADE_TIMEOUT:
            # game bỏ qua cú bấm, bấm lại khi ảnh mới vẫn là bảng Upgrade và thẻ chưa đổi gì (tối đa MAX_TAP_TRIES cú).
            # Bản PC không đọc số vàng: chỉ dựa vào thẻ không đổi
            tries = 1
            while True:
                img = self.wait_for(changed, max(UPGRADE_TIMEOUT, TAP_RETRY_WAIT))
                took = img is not None
                if took and v.screen(img) == 'upgrade':
                    img = self.settle('upgrade', PANEL_REGION)
                    took = img is None or changed(img)
                if took:
                    break
                if tries >= MAX_TAP_TRIES:
                    raise self.fail('err_upgrade_no_change', 'upgrade_no_change', img, n=tries)
                if self.tap_again(point, lambda im: not changed(im), t('what_upgrade_card'), 'upgrade', SPREAD['price'],
                                  tries + 1, label='upgrade card') is None:
                    img = self.grab()                   # thẻ vừa đổi (muộn) / màn khác: như cú bấm đã có tác dụng
                    took = False                        # ảnh chưa đứng yên: vòng sau chờ bảng đứng yên lại
                    break
                tries += 1
            if took and img is not None and v.screen(img) == 'upgrade':
                ready = img
            bought += 1
            if verdict_on:
                self._verdict, self._unsure_checks = 'due', 0   # vừa mua: xem lại bảng ngay (kể cả khi popup hiện)
            self.upgrades += 1
            self.log(t('log_upgraded', n=self.upgrades))
            self.on_update(self)
            if img is None or v.screen(img) != 'upgrade':
                return                                  # popup sau khi mua (vd. lên cấp): vòng chính xử lý
        else:
            self.log(t('log_upgrade_cap', n=MAX_UPGRADE_TAPS), 'warn')
        if not bought and not interrupted:
            self._cool['upgrade'] = time.time() + UPGRADE_COOLDOWN
            if verdict_on:
                self.set_verdict(reads)
            else:
                self.log(t('log_upgrade_none', mins=f'{UPGRADE_COOLDOWN / 60:g}'))
        self.close_upgrade()

    def panel_read(self, img, reads):
        """Một lần đọc upgrades_left (True / False / None) sau khi thua, thêm vào `reads`. Thấy thẻ có giá trong khi
        đang tin là đã mua hết / không chắc: 'priced' ngay (kết luận sai tự sửa khi thấy giá)."""
        left = self.vision.upgrades_left(img)
        reads.append(left)
        self.trace(f'upgrade panel read r{len(reads)}: {left}')
        if left is True and self._verdict in ('bought', 'unsure'):
            self._verdict, self._unsure_checks = 'priced', 0
        return left

    def set_verdict(self, reads):
        """Cuối lượt xem bảng sau khi thua, không mua được gì và không bị ngắt: có lần đọc True -> 'priced'; cả r1, r2,
        r3 đều False -> 'bought' (lần thua sau bấm Retry); còn lại -> 'unsure' (UNSURE_FIGHT_AFTER lần liên tiếp thì vẫn
        đánh Challenge, thua bấm Back). Dòng log chỉ ghi khi kết luận khác lần ghi trước kể từ lần thua gần nhất."""
        if any(r is True for r in reads):
            self._verdict, self._unsure_checks = 'priced', 0
            stage, text = 'priced', t('log_upgrades_left')
        elif len(reads) >= 3 and all(r is False for r in reads):
            self._verdict, self._unsure_checks = 'bought', 0
            stage, text = 'bought', t('log_upgrades_all_bought')
        else:
            self._verdict = 'unsure'
            self._unsure_checks += 1
            if self._unsure_checks < UNSURE_FIGHT_AFTER:
                stage, text = 'unsure', t('log_upgrades_unsure', mins=f'{UPGRADE_COOLDOWN / 60:g}')
            else:
                stage, text = 'unsure_fight', t('log_upgrades_unsure_fight')
        self.trace(f'upgrade verdict {self._verdict} (reads {reads}, unsure {self._unsure_checks})')
        if stage != self._verdict_logged:
            self._verdict_logged = stage
            self.log(text)

    def close_upgrade(self):
        """Đóng bảng Upgrade bằng cách chạm chỗ trống phía trên bảng, kiểm đã về màn Rèn; bảng vẫn mở sau
        TAP_RETRY_WAIT thì chạm lại (tối đa MAX_TAP_TRIES cú)."""
        v = self.vision
        self.pause(SETTLE_DEFAULT)
        seen = [None]

        def closed(im):
            seen[0] = v.screen(im)
            return seen[0] in ('main',) + POPUPS
        img, n = self.tap_until(UPGRADE_CLOSE, lambda im: v.is_screen(im, 'upgrade'), t('what_close_upgrade'), 'upgrade',
                                SPREAD['close_upgrade'], closed, TAP_RETRY_WAIT, ACTION_TIMEOUT,
                                label='close Upgrade')
        if n == 0:
            return
        if img is None:
            if seen[0] == 'upgrade' and n >= MAX_TAP_TRIES:
                raise self.fail('err_no_effect', 'upgrade_not_closed', what=t('what_close_upgrade'), n=n)
            raise self.fail('err_unexpected', 'upgrade_not_closed', what=t('what_close_upgrade'), seen=screen_text(seen[0]))

    def idle(self, secs):
        """Không có việc: chờ `secs` giây (Dừng / Tạm dừng cắt ngang ngay)."""
        deadline = time.time() + secs
        while time.time() < deadline and not self.stopping and not self._pause.is_set():
            self.check_stop()
            self._stop_now.wait(min(0.2, max(0.0, deadline - time.time())))

    # --- vòng chạy
    def start(self):
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _loop(self):
        v = self.vision
        img = self.grab()
        first = v.screen(img)
        if first not in ('main', 'upgrade') + RUNNING + POPUPS + RESULTS:
            raise self.fail('err_not_forge', 'not_forge', img)
        self.log(t('log_begin', jobs=jobs_text(self.cfg), secs=f'{self.cfg.check_every:g}'))
        if self.cfg.max_minutes > 0:
            self.log(t('log_time_limit', mins=f'{self.cfg.max_minutes:g}'))
        unknown_since, idle_logged, last, run_since, pend_logged = None, False, 'start', None, False
        while True:
            img = self.grab()                           # Dừng lần 2: grab() dừng ngay
            shift, self._shift = self._shift, 0.0
            if shift and unknown_since:
                unknown_since += shift
            if shift and run_since:
                run_since += shift
            if shift and self._grace_until:
                self._grace_until += shift
            if shift and self._challenge_pending:
                self._challenge_pending += shift
            if shift and self._retry_until:
                self._retry_until += shift
            s = v.screen(img)
            self.screen_name = s
            if s != last:
                self.trace(f'screen {s}')
                last = s
            if s == 'connection':
                raise self.fail('err_connection', 'connection', img)
            if self.stopping and s not in POPUPS + RESULTS + ('upgrade',):
                raise StopRequested()                   # Dừng lần 1: popup / bảng Upgrade đang mở thì đóng xong mới dừng
            if s not in (None, 'covered'):
                unknown_since = None
            if s not in RUNNING:
                run_since = None
            if s in RUNNING + RESULTS or (self._challenge_pending and time.time() >= self._challenge_pending):
                self._challenge_pending = 0.0           # Challenge đã bắt đầu / đã có kết quả / hết CHALLENGE_WAIT
            if self._challenge_pending and s in ('main', 'upgrade') + POPUPS:
                # vừa bấm Challenge, chưa thấy màn mở đầu / màn đánh: một khung còn là màn Rèn (chạy thật 13/12) không
                # phải lý do để bấm gì (FEVER, bán, nâng cấp, Mission, Request, đóng popup)
                if not pend_logged:
                    self.trace(f'{s} right after the Challenge press: waiting for the Challenge, tapping nothing')
                    pend_logged = True
                self._stop_now.wait(LOOP_SLEEP)
                continue
            pend_logged = False
            if s in RESULTS:
                idle_logged = False
                self.challenge_result(s)
            elif s in RUNNING:
                # màn mở đầu / đang đánh Challenge: không bấm gì (FEVER cũng không dùng được), chờ popup kết quả
                idle_logged = False
                run_since = run_since or time.time()
                if time.time() - run_since > CHALLENGE_RUN_MAX:
                    raise self.fail('err_challenge_stuck', 'challenge_stuck', img, secs=f'{CHALLENGE_RUN_MAX:g}')
                self._stop_now.wait(CHALLENGE_SLEEP)
            elif s in POPUPS:
                idle_logged = False
                self.close_popup(s)
                if s == 'levelup' and self._after_loss:
                    self._verdict, self._unsure_checks = 'due', 0   # lò lên cấp mở thẻ mới: xem lại bảng Upgrade
            elif s == 'upgrade':
                idle_logged = False
                if self.cfg.upgrade and not self.pause_requested:
                    self.upgrade_pass()
                else:
                    self.close_upgrade()
            elif s == 'main':
                if self._after_retry:
                    # đã bấm Retry mà về màn Rèn không qua popup kết quả (trận đánh lại không bắt đầu trong CHALLENGE_WAIT
                    # giây, hoặc bắt đầu rồi thoát ra): không đoán, dừng
                    raise self.fail('err_unexpected', 'after_retry', img, what='Retry', seen=screen_text('main'))
                if self.time_up():
                    raise Finished(t('done_time', mins=f'{self.cfg.max_minutes:g}'))
                if self.pause_point():
                    continue
                if self._on_activity and time.time() >= self._activity_next:
                    # usage_stats.record tự bỏ qua khi đã gửi hôm nay hoặc lỗi chưa quá 15 phút: chỉ báo lại mỗi 15 phút
                    if v.storage_full(img) or v.storage_count(img) is not None:
                        self._activity_next = time.time() + ACTIVITY_RETRY
                        try:
                            self._on_activity('emulator' if self.adb else 'steam')
                        except Exception:
                            pass
                job = self.next_job(img)
                if job:
                    idle_logged = False
                    job(img)
                    continue
                if not idle_logged:
                    self.log(t('log_idle', secs=f'{self.cfg.check_every:g}'))
                    idle_logged = True
                self.idle(self.cfg.check_every)
            else:
                now = time.time()
                # hộp thoại hỏi lại "Promotion Challenge again?" (screen() đọc 'covered'): chỉ bấm Confirm trong
                # CHALLENGE_WAIT giây sau cú bấm Retry; đang hiện / mờ dần thì chờ; ngoài khoảng đó là popup lạ như cũ
                ask = v.retry_confirm(img) if now < self._retry_until else None
                if ask:
                    unknown_since = None
                    if ask == 'fading':
                        self._stop_now.wait(LOOP_SLEEP)
                        continue
                    lit = lambda im: v.retry_confirm(im) == 'lit'     # noqa: E731
                    done, n = self.tap_until(RETRY_CONFIRM_BTN, lit, 'Confirm', 'covered', SPREAD['retry_confirm'],
                                             lambda im: v.retry_confirm(im) is None, RESULT_RETRY_WAIT, ACTION_TIMEOUT,
                                             skip=lambda im: not lit(im))
                    if n == 0:
                        continue                        # hộp thoại đã mờ / tự tắt ngay trước cú bấm: xem lại
                    if done is None:
                        raise self.fail('err_no_effect', 'retry_confirm', what='Confirm', n=n)
                    self._retry_until = 0.0
                    self.challenge_started(log=False)
                    self.log(t('log_retry_confirm'))
                    continue
                unknown_since = unknown_since or now
                if s == 'covered' and now - unknown_since > UNKNOWN_POPUP_WAIT:
                    raise self.fail('err_unknown_popup', 'unknown_popup', img)
                # sau khi bấm Challenge: màn lạ toàn phần (hoạt cảnh) được chờ tới CHALLENGE_WAIT; popup lạ thì không
                elif s is None and now - unknown_since > UNKNOWN_WAIT and now >= self._grace_until:
                    raise self.fail('err_unknown_screen', 'unknown_screen', img, secs=f'{UNKNOWN_WAIT:g}')
                self._stop_now.wait(LOOP_SLEEP)

    def _run(self):
        keep_awake(True)
        self.started = datetime.now()
        failed = False
        try:
            try:
                self._logfile = open(self.logfile, 'a', encoding='utf-8', buffering=1)
            except OSError:
                self._logfile = None
            prepare_emulator(self.win, self.cfg.auto_restore, self.log, t, restore_emulator, 'log_auto_restored')
            try:
                self.trace(f'start window={self.win.content_width()}px check_every={self.cfg.check_every} '
                           f'max_min={self.cfg.max_minutes} tap_delay={self.cfg.tap_delay} tap_offset={self.cfg.tap_offset}')
            except Exception:
                pass
            self._loop()
        except Finished as e:
            self.outcome, self.result = 'done', str(e)
            self.log(self.result, 'done')
        except StopRequested:
            self.outcome, self.result = 'stopped', t('stopped')
            self.log(self.result, 'warn')
        except BotError as e:
            self.outcome, self.result = 'failed', str(e)
            self.log(self.result, 'error')
            failed = True
        except Exception as e:
            self.outcome, self.result = 'failed', t('err_unexpected_error', err=repr(e))
            self.log(self.result, 'error')
            failed = True
        finally:
            if failed:
                folder = self.dump_recent()
                if folder:
                    self.log(t('log_diag_saved', n=len(self._recent), folder=folder))
            keep_awake(False)
            self.write_history()
            if self._logfile is not None:
                try:
                    self._logfile.close()
                except OSError:
                    pass
                self._logfile = None
            self.on_update(self)

    def write_history(self):
        row = {'started': f'{self.started:%Y-%m-%d %H:%M:%S}', 'minutes': f'{self.elapsed() / 60:.1f}',
               'sold': self.sold, 'upgrades': self.upgrades, 'fevers': self.fevers, 'challenges': self.challenges,
               'outcome': self.outcome or '', 'result': self.result or '', 'missions': self.missions,
               'requests': self.requests}
        try:
            new = not os.path.exists(HISTORY)
            if not new:
                upgrade_history_header()
            with open(HISTORY, 'a', newline='', encoding='utf-8') as f:
                w = csv.DictWriter(f, fieldnames=HISTORY_FIELDS)
                if new:
                    w.writeheader()
                w.writerow(row)
        except OSError:
            pass


def upgrade_history_header():
    """history.csv của bản cũ thiếu cột mới (vd. 'missions', 'requests'): viết lại với tiêu đề HISTORY_FIELDS, giữ nguyên các dòng."""
    with open(HISTORY, encoding='utf-8', newline='') as f:
        reader = csv.DictReader(f)
        if reader.fieldnames == HISTORY_FIELDS:
            return
        rows = list(reader)
    with open(HISTORY, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=HISTORY_FIELDS, extrasaction='ignore')
        w.writeheader()
        w.writerows(rows)


def read_history(limit=200):
    """Các lần chạy gần nhất (mới nhất trước)."""
    try:
        with open(HISTORY, encoding='utf-8', newline='') as f:
            rows = list(csv.DictReader(f))
    except OSError:
        return []
    rows.reverse()
    return rows[:limit] if limit else rows


if __name__ == '__main__':
    print("Artena's Idle Forge engine: run app.py for the window, or tests/run_tests.py for the tests.")
    sys.exit(0)
