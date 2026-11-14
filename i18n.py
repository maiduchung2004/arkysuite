"""Chữ hiển thị của tool bằng tiếng Việt / tiếng Anh.  t('key', tham_số=...) -> chuỗi theo ngôn ngữ đang chọn."""
import ctypes

LANGUAGES = {'vi': 'Tiếng Việt', 'en': 'English'}
_lang = 'en'


def detect():
    """Ngôn ngữ mặc định theo ngôn ngữ giao diện Windows: tiếng Việt -> 'vi', còn lại -> 'en'."""
    try:
        return 'vi' if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x2A else 'en'
    except Exception:
        return 'en'


def set_language(code):
    global _lang
    _lang = code if code in LANGUAGES else 'en'


def get_language():
    return _lang


def t(key, **kw):
    text = STRINGS[key][_lang]
    return text.format(**kw) if kw else text


STRINGS = {
    # ------------------------------------------------------------------ engine (e7bot.py)
    'err_assets_missing': {
        'vi': 'Thiếu file mẫu assets/{name} (chạy build_assets.py)',
        'en': 'Missing template file assets/{name} (run build_assets.py)'},
    'err_game_closed': {
        'vi': 'Cửa sổ game đã đóng.',
        'en': 'The game window was closed.'},
    'log_capture_back': {
        'vi': 'Đã chụp lại được màn hình game - tiếp tục.',
        'en': 'Game screen captured again - continuing.'},
    'wait_small': {
        'vi': 'Cửa sổ game quá nhỏ ({width}px) - kéo rộng ít nhất {min}px để tool tiếp tục...',
        'en': 'The game window is too small ({width}px) - make it at least {min}px wide to continue...'},
    'err_small': {
        'vi': 'Cửa sổ game quá nhỏ ({width}px).',
        'en': 'The game window is too small ({width}px).'},
    'wait_minimized': {
        'vi': 'Cửa sổ game đang bị thu nhỏ - mở lại để tool tiếp tục...',
        'en': 'The game window is minimized - restore it to continue...'},
    'err_minimized': {
        'vi': 'Cửa sổ game đang bị thu nhỏ.',
        'en': 'The game window is minimized.'},
    'wait_offscreen': {
        'vi': 'Cửa sổ game bị tràn ra ngoài màn hình - kéo vào trong để tool tiếp tục...',
        'en': 'Part of the game window is off-screen - move it back on screen to continue...'},
    'err_offscreen': {
        'vi': 'Cửa sổ game bị tràn ra ngoài màn hình.',
        'en': 'Part of the game window is off-screen.'},
    'err_stopped_waiting': {
        'vi': 'Đã dừng khi đang chờ cửa sổ game.',
        'en': 'Stopped while waiting for the game window.'},
    'err_no_capture': {
        'vi': 'Không chụp được màn hình game.',
        'en': 'Could not capture the game screen.'},
    'wait_pointer': {
        'vi': 'Chuột thật đang di chuyển trên cửa sổ game - tạm dừng tới khi chuột đứng yên hoặc rời khỏi game...',
        'en': 'The mouse is moving over the game window - paused until it stays still or leaves the game...'},
    'log_pointer_back': {
        'vi': 'Chuột đã đứng yên / rời khỏi game - tiếp tục.',
        'en': 'The mouse is still / off the game - continuing.'},
    'err_pointer': {
        'vi': 'Chuột thật di chuyển trên cửa sổ game liên tục {secs:.0f} giây - dừng để không bấm nhầm.',
        'en': 'The mouse kept moving over the game window for {secs:.0f} seconds - stopped to avoid misclicks.'},
    'err_need_admin': {
        'vi': 'Windows chặn tool gửi click vào game vì game đang chạy bằng quyền admin. '
              'Hãy mở tool bằng "Run as administrator".',
        'en': 'Windows blocks the tool from clicking the game because the game runs as administrator. '
              'Open the tool with "Run as administrator".'},
    'gold': {'vi': 'Vàng', 'en': 'Gold'},
    'err_resource_low': {
        'vi': '{name} hiện là {val:,}, thấp hơn mức dự kiến {exp:,} (bị trừ thêm ngoài ý muốn?). Ảnh: {path}',
        'en': '{name} is now {val:,}, lower than the expected {exp:,} (unexpected deduction?). Screenshot: {path}'},
    'stop_max_refreshes': {
        'vi': 'Đã đủ {n} lần refresh.',
        'en': 'Reached {n} refreshes.'},
    'stop_sky_budget': {
        'vi': 'Đã tiêu hết ngân sách {n:,} Skystone.',
        'en': 'Used up the {n:,} Skystone budget.'},
    'stop_sky_short': {
        'vi': 'Không đủ Skystone để refresh.',
        'en': 'Not enough Skystone to refresh.'},
    'stop_sky_unread': {
        'vi': 'Không đọc được số Skystone để kiểm tra mức giữ lại.',
        'en': 'Could not read Skystone to check the reserve.'},
    'stop_sky_reserve': {
        'vi': 'Skystone còn {stone:,}, chạm mức giữ lại {reserve:,}.',
        'en': 'Skystone is at {stone:,}, the reserve is {reserve:,}.'},
    'stop_minutes': {
        'vi': 'Đã chạy đủ {n} phút.',
        'en': 'Ran for {n} minutes.'},
    'stop_all_bought': {
        'vi': 'Đã mua đủ số lượng mục tiêu.',
        'en': 'All purchase targets reached.'},
    'buy_gold_budget': {
        'vi': 'Ngân sách vàng không đủ để mua {name}.',
        'en': 'The gold budget is not enough to buy {name}.'},
    'buy_gold_short': {
        'vi': 'Không đủ vàng mua {name}.',
        'en': 'Not enough gold to buy {name}.'},
    'buy_gold_unread': {
        'vi': 'Không đọc được số vàng để kiểm tra mức giữ lại.',
        'en': 'Could not read gold to check the reserve.'},
    'buy_gold_reserve': {
        'vi': 'Mua {name} sẽ làm vàng xuống dưới mức giữ lại {reserve:,}.',
        'en': 'Buying {name} would take gold below the reserve of {reserve:,}.'},
    'err_not_shop': {
        'vi': 'Không thấy màn hình Secret Shop (ảnh lưu tại {path}). Tool chỉ hỗ trợ game để ngôn ngữ English.',
        'en': 'Secret Shop screen not found (screenshot: {path}). The game must be set to English.'},
    'err_scroll_top': {
        'vi': 'Không cuộn được danh sách lên đầu (ảnh: {path}). '
              'Đừng để chuột thật nằm trên cửa sổ game khi tool đang chạy.',
        'en': 'Could not scroll the list to the top (screenshot: {path}). '
              'Keep your mouse off the game window while the tool is running.'},
    'err_scroll_bottom': {
        'vi': 'Không cuộn được danh sách xuống cuối (ảnh: {path}). '
              'Đừng để chuột thật nằm trên cửa sổ game khi tool đang chạy.',
        'en': 'Could not scroll the list to the bottom (screenshot: {path}). '
              'Keep your mouse off the game window while the tool is running.'},
    'log_skip': {
        'vi': 'Bỏ qua {name}: {reason}',
        'en': 'Skipping {name}: {reason}'},
    'log_found': {
        'vi': 'Thấy {name} (khớp {score:.2f}) - mua...',
        'en': 'Found {name} (match {score:.2f}) - buying...'},
    'err_no_buy_popup': {
        'vi': 'Bấm Buy nhưng không thấy popup mua (ảnh: {path}).',
        'en': 'Clicked Buy but the purchase popup did not appear (screenshot: {path}).'},
    'err_wrong_item': {
        'vi': 'Popup mua không phải {name} (khớp {score:.2f}) - đã hủy. Ảnh: {path}',
        'en': 'The purchase popup is not {name} (match {score:.2f}) - cancelled. Screenshot: {path}'},
    'err_wrong_item_open': {
        'vi': 'Popup mua không phải {name} (khớp {score:.2f}), bấm Hủy nhưng popup vẫn mở: hãy đóng nó bằng tay. '
              'Ảnh: {path}',
        'en': 'The purchase popup is not {name} (match {score:.2f}) and Cancel did not close it: '
              'please close it by hand. Screenshot: {path}'},
    'err_buy_popup_stuck': {
        'vi': 'Bấm xác nhận mua nhưng popup không đóng.',
        'en': 'Confirmed the purchase but the popup did not close.'},
    'err_buy_unverified': {
        'vi': 'Không xác nhận được giao dịch {name}: vàng trước {before}, sau {after}, cần {expected}. Ảnh: {path}',
        'en': 'Could not verify the {name} purchase: gold before {before}, after {after}, '
              'expected {expected}. Screenshot: {path}'},
    'log_buy_unread': {
        'vi': 'Không đọc được số vàng sau khi mua (nút Buy đã chuyển sang đã bán) - vẫn tính là đã mua.',
        'en': 'Could not read gold after buying (the Buy button turned to sold) - counted as bought.'},
    'log_bought': {
        'vi': 'Đã mua {name} (lần thứ {n}).',
        'en': 'Bought {name} (#{n}).'},
    'err_no_refresh_popup': {
        'vi': 'Bấm Refresh nhưng không thấy popup xác nhận (ảnh: {path}).',
        'en': 'Clicked Refresh but the confirmation popup did not appear (screenshot: {path}).'},
    'err_refresh_popup_stuck': {
        'vi': 'Đã bấm Confirm nhưng popup refresh không đóng sau {secs:.0f}s '
              '(không bấm lại để tránh refresh 2 lần). Ảnh: {path}',
        'en': 'Clicked Confirm but the refresh popup did not close within {secs:.0f}s '
              '(not clicking again to avoid a double refresh). Screenshot: {path}'},
    'err_refresh_unverified': {
        'vi': 'Không xác nhận được refresh: Skystone trước {before}, sau {after}, cần {expected}. Ảnh: {path}',
        'en': 'Could not verify the refresh: Skystone before {before}, after {after}, '
              'expected {expected}. Screenshot: {path}'},
    'log_refresh_unread': {
        'vi': 'Không đọc được số Skystone sau khi refresh (danh sách đã đổi) - vẫn tính 1 lần refresh.',
        'en': 'Could not read Skystone after refreshing (the list changed) - counted as one refresh.'},
    'stop_user': {
        'vi': 'Đã dừng theo yêu cầu.',
        'en': 'Stopped by user.'},
    'err_no_targets': {
        'vi': 'Chưa chọn vật phẩm cần mua.',
        'en': 'No items selected to buy.'},
    'log_started': {
        'vi': 'Bắt đầu. Vàng: {gold} | Skystone: {stone}',
        'en': 'Started. Gold: {gold} | Skystone: {stone}'},
    'err_prefix': {
        'vi': 'LỖI: {e}',
        'en': 'ERROR: {e}'},
    'err_unexpected': {
        'vi': 'LỖI không mong muốn: {e}',
        'en': 'Unexpected ERROR: {e}'},
    'err_history': {
        'vi': 'Không ghi được logs/history.csv: {e}',
        'en': 'Could not write logs/history.csv: {e}'},
    # Cột của logs/history.csv ('Friendship' phải giữ nguyên ở mọi ngôn ngữ: dùng để nhận ra file cũ)
    'hist_start': {'vi': 'Bắt đầu', 'en': 'Started'},
    'hist_minutes': {'vi': 'Thời gian (phút)', 'en': 'Duration (min)'},
    'hist_sky': {'vi': 'Skystone đã tiêu', 'en': 'Skystone spent'},
    'hist_gold': {'vi': 'Vàng đã tiêu', 'en': 'Gold spent'},
    'hist_reason': {'vi': 'Lý do dừng', 'en': 'Stop reason'},
    'scan_no_window': {
        'vi': 'Không tìm thấy cửa sổ game.',
        'en': 'Game window not found.'},
    'scan_offscreen': {
        'vi': 'Cửa sổ game bị tràn ra ngoài màn hình - kéo vào trong rồi quét lại.',
        'en': 'Part of the game window is off-screen - move it back on screen and scan again.'},
    'scan_no_capture': {
        'vi': 'Không chụp được màn hình game (cửa sổ bị thu nhỏ?).',
        'en': 'Could not capture the game screen (is the window minimized?).'},
    'scan_small': {
        'vi': 'Cửa sổ game quá nhỏ ({width}px) - kéo rộng ít nhất {min}px.',
        'en': 'The game window is too small ({width}px) - make it at least {min}px wide.'},
    'scan_not_shop': {
        'vi': 'Không thấy màn hình Secret Shop: đóng hết popup rồi quét lại. '
              'Tool chỉ hỗ trợ game để ngôn ngữ English.',
        'en': 'Secret Shop screen not found: close all popups and scan again. The game must be set to English.'},
    'scan_no_icons': {
        'vi': 'Không tìm thấy icon vàng / Skystone trên thanh tài nguyên.',
        'en': 'Gold / Skystone icons not found on the resource bar.'},
    'scan_resources': {
        'vi': 'Vàng: {gold} | Skystone: {stone}',
        'en': 'Gold: {gold} | Skystone: {stone}'},
    'hint_unreadable': {
        'vi': 'Không đọc được số vàng / Skystone: thường do cửa sổ game nhỏ hoặc ảnh mờ. '
              'Hãy chọn kích thước cửa sổ game từ 1280 × 720 trở lên rồi bấm Áp dụng.',
        'en': 'Could not read gold / Skystone: usually the game window is small or the image is blurry. '
              'Choose a game window size of 1280 × 720 or larger and press Apply.'},
    'scan_top_half':{'vi': 'Nửa trên (dòng 1-4)', 'en': 'Top half (rows 1-4)'},
    'scan_bottom_half': {'vi': 'Nửa dưới (dòng 3-6)', 'en': 'Bottom half (rows 3-6)'},
    'scan_in_stock': {'vi': 'còn hàng', 'en': 'in stock'},
    'scan_sold': {'vi': 'đã bán', 'en': 'sold'},
    'scan_none': {'vi': 'không thấy', 'en': 'not found'},
    'scan_marked': {
        'vi': 'Ảnh đánh dấu: {path} / scan_bottom.png',
        'en': 'Marked screenshots: {path} / scan_bottom.png'},
    # ------------------------------------------------------------------ giao diện (app.py)
    'no_ocr': {
        'vi': 'Máy chưa có OCR của Windows nên tool KHÔNG đọc được số vàng / Skystone: vẫn chạy được, '
              'nhưng không kiểm tra được số bị trừ sau mỗi lần mua / refresh, và giới hạn "Giữ lại ít nhất" '
              'sẽ làm tool dừng ngay.\n'
              'Cách cài: Settings > Time & language > Language & region > Add a language > English (United States), '
              'hoặc chạy PowerShell (Run as administrator):\n'
              'Add-WindowsCapability -Online -Name "Language.OCR~~~en-US~0.0.1.0"\n'
              'rồi mở lại tool.',
        'en': 'Windows OCR is not installed, so the tool CANNOT read gold / Skystone: it still runs, '
              'but cannot check the amount deducted after each purchase / refresh, and the '
              '"Keep at least" limits will stop it immediately.\n'
              'To install: Settings > Time & language > Language & region > Add a language > English (United States), '
              'or run PowerShell as administrator:\n'
              'Add-WindowsCapability -Online -Name "Language.OCR~~~en-US~0.0.1.0"\n'
              'then reopen the tool.'},
    'lim_skystone_budget': {'vi': 'Skystone tối đa được tiêu', 'en': 'Max Skystone to spend'},
    'lim_skystone_reserve': {'vi': 'Giữ lại ít nhất (Skystone)', 'en': 'Keep at least (Skystone)'},
    'lim_gold_budget': {'vi': 'Vàng tối đa được tiêu', 'en': 'Max gold to spend'},
    'lim_gold_reserve': {'vi': 'Giữ lại ít nhất (Vàng)', 'en': 'Keep at least (Gold)'},
    'lim_max_covenant': {'vi': 'Mua Covenant tối đa (lần)', 'en': 'Max Covenant purchases'},
    'lim_max_mystic': {'vi': 'Mua Mystic tối đa (lần)', 'en': 'Max Mystic purchases'},
    'lim_max_friendship': {'vi': 'Mua Friendship tối đa (lần)', 'en': 'Max Friendship purchases'},
    'lim_max_refreshes': {'vi': 'Refresh tối đa (lần)', 'en': 'Max refreshes'},
    'lim_max_minutes': {'vi': 'Chạy tối đa (phút)', 'en': 'Max run time (minutes)'},
    'btn_find': {'vi': 'Tìm lại', 'en': 'Find again'},
    'sec_game': {'vi': 'Cửa sổ game', 'en': 'Game window'},
    'size_label': {'vi': 'Kích thước:', 'en': 'Size:'},
    'btn_apply': {'vi': 'Áp dụng', 'en': 'Apply'},
    'pin_game': {'vi': 'Ghim game lên trên cùng', 'en': 'Keep game on top'},
    'pin_fail': {'vi': 'Không ghim được cửa sổ game.', 'en': 'Could not pin the game window.'},
    'size_applied':{'vi': 'Đã đổi cửa sổ game thành {w} × {h}.', 'en': 'Game window resized to {w} × {h}.'},
    'size_auto': {
        'vi': 'Cửa sổ game {cw} × {ch} không đúng tỉ lệ 16:9 hoặc quá nhỏ - đã tự đổi thành {w} × {h}.',
        'en': 'The game window was {cw} × {ch} (not 16:9 or too small) - resized it to {w} × {h}.'},
    'size_fail_fullscreen': {
        'vi': 'Game đang ở chế độ toàn màn hình: chuyển sang chế độ cửa sổ trong cài đặt game rồi thử lại.',
        'en': 'The game is in fullscreen mode: switch to windowed mode in the game settings and try again.'},
    'size_fail_too_big': {
        'vi': 'Màn hình không đủ chỗ cho cửa sổ {w} × {h}: hãy chọn kích thước nhỏ hơn.',
        'en': 'The screen is too small for a {w} × {h} window: choose a smaller size.'},
    'size_fail_other': {
        'vi': 'Không đổi được kích thước cửa sổ game (hiện là {cw} × {ch}).',
        'en': 'Could not resize the game window (it is now {cw} × {ch}).'},
    'box_items': {'vi': 'Vật phẩm cần mua', 'en': 'Items to buy'},
    'item_label': {'vi': '{name}  ({price:,} vàng)', 'en': '{name}  ({price:,} gold)'},
    'sec_limits': {'vi': 'Giới hạn tài nguyên', 'en': 'Resource limits'},
    'limits_note': {'vi': 'để trống = không giới hạn', 'en': 'blank = no limit'},
    'title_limits_help': {'vi': 'Giới hạn tài nguyên', 'en': 'Resource limits'},
    'msg_limits_help': {
        'vi': 'Ô để trống = không giới hạn. Chạm giới hạn nào là tool dừng (trừ số lần mua từng món).\n\n'
              '• Refresh tối đa / Skystone tối đa được tiêu: hai cách đặt cùng một giới hạn, mỗi lần refresh '
              'tốn 3 Skystone. Điền một ô thì ô kia khoá và hiện số tương ứng; xoá trống để mở lại cả hai.\n\n'
              '• Mua Covenant / Mystic / Friendship tối đa: số lần mua mỗi món trong một lần chạy. Món nào đủ '
              'thì thôi mua món đó; mọi món đã chọn đều đủ thì tool dừng.\n\n'
              '• Chạy tối đa: dừng sau ngần ấy phút.\n\n'
              '• Vàng tối đa được tiêu: tổng số vàng được tiêu trong một lần chạy.\n\n'
              '• Giữ lại ít nhất (Skystone / Vàng): không bao giờ tiêu xuống dưới mức này. Cần tool đọc được số '
              'trên màn hình game.\n\n'
              'Ô vàng nhận đơn vị K, M, B (500K, 1.5M). Số lớn có thể viết có dấu phân cách (1,000,000).',
        'en': 'Blank field = no limit. Reaching any limit stops the tool (except the per-item purchase limits).\n\n'
              '• Max refreshes / Max Skystone to spend: two ways to set the same limit; each refresh costs '
              '3 Skystone. Fill one and the other is locked and shows the matching number; clear it to unlock both.\n\n'
              '• Max Covenant / Mystic / Friendship purchases: purchases per item in one run. An item that reaches '
              'its limit is no longer bought; when every selected item has reached its limit, the tool stops.\n\n'
              '• Max run time: stops after this many minutes.\n\n'
              '• Max gold to spend: total gold the tool may spend in one run.\n\n'
              '• Keep at least (Skystone / Gold): never spends below this amount. Requires the tool to read the '
              'number on the game screen.\n\n'
              'Gold fields accept K, M, B (500K, 1.5M). Numbers may use thousands separators (1,000,000).'},
    'auto_restore': {
        'vi': 'Tự mở lại cửa sổ game khi bị thu nhỏ (không chiếm focus)',
        'en': 'Restore the game window when minimized (without taking focus)'},
    'sec_options': {'vi': 'Tuỳ chọn', 'en': 'Options'},
    'title_tap_help': {'vi': 'Nhịp / vị trí click ngẫu nhiên', 'en': 'Random tap delay / offset'},
    'msg_tap_help': {
        'vi': '• Nhịp click ngẫu nhiên: trước mỗi click tool nghỉ ngẫu nhiên 0.1-0.3 giây và giữ chuột 0.09-0.16 '
              'giây (khi tắt: không nghỉ, luôn giữ 0.12 giây). Mỗi lần refresh chậm hơn khoảng 0.4 giây, mỗi lần mua '
              'thêm khoảng 0.4 giây.\n\n'
              '• Vị trí click ngẫu nhiên: mỗi click lệch ngẫu nhiên khỏi tâm nút, tối đa ±10 điểm ảnh ngang và ±5 '
              'điểm ảnh dọc (tính trên khung 966 × 543), luôn nằm trong nút; chỗ đặt chuột khi cuộn danh sách lệch tối '
              'đa ±25. Không làm chậm tool.\n\n'
              'Cả hai mặc định tắt. Chúng chỉ làm các lần bấm bớt đều đặn, giống người bấm hơn. Chúng KHÔNG làm tool '
              'khó bị phát hiện và KHÔNG bảo vệ tài khoản khỏi bị khoá.',
        'en': '• Random tap delay: before each click the tool waits a random 0.1-0.3 s and holds the button for '
              '0.09-0.16 s (when off: no wait, always 0.12 s). Each refresh takes about 0.4 s longer, each purchase '
              'about 0.4 s more.\n\n'
              '• Random tap offset: each click lands a random distance from the button centre, at most ±10 px '
              'horizontally and ±5 px vertically (on a 966 × 543 frame), always inside the button; the mouse '
              'position used to scroll the list moves by up to ±25. It does not slow the tool down.\n\n'
              'Both are off by default. They only make clicks less uniform, more like a person clicking. They do NOT '
              'make the tool undetectable and do NOT protect your account from a ban.'},
    'opt_tap_delay': {'vi': 'Nhịp click ngẫu nhiên (khuyên dùng)', 'en': 'Random tap delay (recommended)'},
    'opt_tap_offset': {'vi': 'Vị trí click ngẫu nhiên (khuyên dùng)', 'en': 'Random tap offset (recommended)'},
    'opt_sound': {'vi': 'Phát âm báo khi chạy xong', 'en': 'Play a sound when finished'},
    'opt_tracker': {'vi': 'Thu nhỏ thành thanh theo dõi khi chạy', 'en': 'Shrink to a compact tracker while running'},
    'opt_hotkey': {'vi': 'Phím tắt dừng:', 'en': 'Stop hotkey:'},
    'hotkey_press': {'vi': 'Nhấn phím... (Esc: huỷ)', 'en': 'Press keys... (Esc: cancel)'},
    'hotkey_bad': {
        'vi': 'Không dùng được phím tắt {hotkey}: cần có Ctrl hoặc Alt, hoặc là F1-F24 / Scroll Lock.',
        'en': 'Cannot use {hotkey} as the hotkey: it needs Ctrl or Alt, or must be F1-F24 / Scroll Lock.'},
    'hotkey_unsupported': {
        'vi': 'Phím này không dùng được. Hãy dùng Ctrl hoặc Alt cùng một chữ cái, chữ số, F1-F24, Insert, Delete, '
              'Home, End, Page Up/Down, Space hoặc `; hoặc F1-F24 / Scroll Lock đứng một mình.',
        'en': 'This key cannot be used. Use Ctrl or Alt with a letter, digit, F1-F24, Insert, Delete, Home, End, '
              'Page Up/Down, Space or `; or F1-F24 / Scroll Lock on its own.'},
    'hotkey_set': {'vi': 'Đã đổi phím tắt dừng thành {hotkey}.', 'en': 'Stop hotkey changed to {hotkey}.'},
    'btn_scan': {'vi': 'Quét thử (không click)', 'en': 'Test scan (no clicks)'},
    'btn_start': {'vi': 'Bắt đầu', 'en': 'Start'},
    'btn_stop': {'vi': 'Dừng', 'en': 'Stop'},
    'warn_prefix': {'vi': 'CẢNH BÁO: {msg}', 'en': 'WARNING: {msg}'},
    'log_hotkey_fail': {
        'vi': 'Không đăng ký được phím tắt ({e}). Dùng nút Dừng.',
        'en': 'Could not register the hotkey ({e}). Use the Stop button.'},
    'win_found': {'vi': 'Đã tìm thấy ({w} × {h})', 'en': 'Found ({w} × {h})'},
    'win_found_min': {'vi': 'Đã tìm thấy (đang thu nhỏ)', 'en': 'Found (minimized)'},
    'win_not_found':{'vi': 'KHÔNG tìm thấy cửa sổ "Epic Seven"', 'en': '"Epic Seven" window NOT found'},
    'title_admin': {'vi': 'Cần quyền admin', 'en': 'Administrator rights needed'},
    'msg_admin': {
        'vi': 'Game đang chạy bằng quyền admin nên Windows chặn tool gửi click vào game.\n'
              'Mở lại tool bằng quyền admin?',
        'en': 'The game runs as administrator, so Windows blocks the tool from clicking it.\n'
              'Reopen the tool as administrator?'},
    'warn_admin': {
        'vi': 'Tool chưa có quyền admin nên không điều khiển được game (game đang chạy bằng quyền admin).',
        'en': 'The tool is not running as administrator, so it cannot control the game (which is).'},
    'admin_relaunch_fail': {
        'vi': 'Không mở lại được tool bằng quyền admin. Hãy bấm chuột phải vào tool > Run as administrator.',
        'en': 'Could not reopen the tool as administrator. Right-click the tool > Run as administrator.'},
    'status_idle': {'vi': 'Chưa chạy', 'en': 'Not started'},
    'status_scanning': {'vi': 'Đang quét thử...', 'en': 'Test scanning...'},
    'status_running': {'vi': 'Đang chạy', 'en': 'Running'},
    'status_pointer': {'vi': 'Tạm dừng: chuột đang di chuyển trên game', 'en': 'Paused: mouse moving over the game'},
    'status_stopping': {'vi': 'Đang dừng...', 'en': 'Stopping...'},
    'status_done': {'vi': 'Đã xong', 'en': 'Finished'},
    'status_failed': {'vi': 'Dừng do lỗi', 'en': 'Stopped by an error'},
    'card_time': {'vi': 'Thời gian', 'en': 'Elapsed'},
    'card_sky': {'vi': 'Skystone đã tiêu', 'en': 'Skystone spent'},
    'prog_idle': {'vi': 'Bấm Bắt đầu để chạy.', 'en': 'Press Start to run.'},
    'prog_refresh': {'vi': 'Refresh {n}', 'en': 'Refresh {n}'},
    'prog_refresh_of': {'vi': 'Refresh {n} / {total}', 'en': 'Refresh {n} / {total}'},
    'prog_rate': {'vi': '{sec:.1f} s/lần', 'en': '{sec:.1f} s each'},
    'prog_eta': {'vi': 'còn ~{eta}', 'en': '~{eta} left'},
    'prog_eta_wait': {'vi': 'đang ước tính thời gian còn lại...', 'en': 'estimating time left...'},
    'dur_hm': {'vi': '{h} giờ {m} phút', 'en': '{h}h {m}m'},
    'dur_ms': {'vi': '{m} phút {s} giây', 'en': '{m}m {s}s'},
    'dur_s': {'vi': '{s} giây', 'en': '{s}s'},
    'now_title': {'vi': 'Hiện có', 'en': 'Now'},
    'now_spent': {'vi': '· đã tiêu', 'en': '· spent'},
    'tab_log': {'vi': 'Nhật ký', 'en': 'Log'},
    'tab_history': {'vi': 'Lịch sử', 'en': 'History'},
    'col_min': {'vi': 'Phút', 'en': 'Min'},
    'hist_pick': {'vi': 'Chọn một dòng để xem lý do dừng.', 'en': 'Select a row to see why it stopped.'},
    'hist_empty': {'vi': 'Chưa có lần chạy nào.', 'en': 'No runs yet.'},
    'btn_open_data': {'vi': 'Mở thư mục dữ liệu', 'en': 'Open data folder'},
    'err_open_data': {'vi': 'Không mở được thư mục dữ liệu: {e}', 'en': 'Could not open the data folder: {e}'},
    'log_migrated_both': {
        'vi': 'Đã chép cài đặt và lịch sử từ {old} sang {path}.',
        'en': 'Copied the settings and history from {old} to {path}.'},
    'log_migrated_settings': {
        'vi': 'Đã chép cài đặt từ {old} sang {path}.',
        'en': 'Copied the settings from {old} to {path}.'},
    'log_migrated_logs': {
        'vi': 'Đã chép lịch sử từ {old} sang {path}.',
        'en': 'Copied the history from {old} to {path}.'},
    'size_auto_fail': {
        'vi': 'Không tự đổi được cửa sổ game về 16:9 ({reason}) - vẫn chạy với kích thước hiện tại.',
        'en': 'Could not resize the game window to 16:9 ({reason}) - running at the current size.'},
    'err_screen_changed': {
        'vi': 'Màn hình game đã đổi trong lúc chờ chuột thật (popup bị đóng / mở màn hình khác) - dừng để không '
              'bấm nhầm. Ảnh: {path}',
        'en': 'The game screen changed while waiting for the mouse (popup closed / another screen opened) - '
              'stopped to avoid a wrong click. Screenshot: {path}'},
    'log_scanning': {
        'vi': 'Đang quét thử (chỉ cuộn danh sách, không bấm nút nào)...',
        'en': 'Test scan (only scrolls the list, clicks nothing)...'},
    'scan_error': {'vi': 'Lỗi khi quét: {e}', 'en': 'Scan error: {e}'},
    'title_error': {'vi': 'Lỗi', 'en': 'Error'},
    'err_no_window': {'vi': 'Không tìm thấy cửa sổ Epic Seven.', 'en': 'Epic Seven window not found.'},
    'title_bad_limits': {'vi': 'Giới hạn không hợp lệ', 'en': 'Invalid limits'},
    'msg_bad_limits': {
        'vi': 'Chỉ nhập số (có thể có dấu phẩy; ô vàng nhận thêm K / M / B, ví dụ 1.5M), hoặc để trống:',
        'en': 'Enter numbers only (commas allowed; gold fields also take K / M / B, e.g. 1.5M), or leave blank:'},
    'title_no_limit': {'vi': 'Không có giới hạn Skystone', 'en': 'No Skystone limit'},
    'msg_no_limit': {
        'vi': 'Chưa đặt giới hạn Skystone / số lần refresh / thời gian.\n'
              'Tool sẽ chạy tới khi bấm Dừng hoặc hết tài nguyên. Tiếp tục?',
        'en': 'No Skystone / refresh / time limit is set.\n'
              'The tool will run until you press Stop or run out of resources. Continue?'},
    'title_no_ocr': {'vi': 'Không đọc được số', 'en': 'Cannot read numbers'},
    'msg_run_anyway': {'vi': 'Vẫn chạy?', 'en': 'Run anyway?'},
    'err_start': {'vi': 'Không khởi động được: {e}', 'en': 'Could not start: {e}'},
    'log_stopping': {
        'vi': 'Đang dừng (hoàn tất thao tác dở dang)...',
        'en': 'Stopping (finishing the current action)...'},
    'log_closing': {'vi': 'Đang dừng bot trước khi đóng...', 'en': 'Stopping the bot before closing...'},
}
