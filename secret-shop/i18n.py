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
    'log_restored': {
        'vi': 'Game bị thu nhỏ: đã tự mở lại. Đừng thu nhỏ game khi tool đang chạy.',
        'en': 'The game was minimized: restored it. Do not minimize the game while the tool runs.'},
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
        'vi': 'Không thấy màn hình Secret Shop: mở Secret Shop trong game, đóng hết popup rồi bấm Bắt đầu lại. '
              'Tool chỉ hỗ trợ game để ngôn ngữ English. (Ảnh lưu tại {path})',
        'en': 'Secret Shop screen not found: open the Secret Shop in the game, close all popups, then press Start again. '
              'The game must be set to English. (Screenshot: {path})'},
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
    'log_connection_lost': {
        'vi': 'Game mất kết nối với server - chạm vào màn hình để game kết nối lại, rồi chờ kết quả.',
        'en': 'The game lost its connection to the server - tapping the screen to reconnect, then waiting for '
              'the result.'},
    'log_reconnected': {
        'vi': 'Game đã kết nối lại.',
        'en': 'The game reconnected.'},
    'err_connection': {
        'vi': 'Game mất kết nối với server (lỗi mạng / server của game, không phải của tool); đã chạm để kết nối lại '
              'nhưng không có kết quả. Hãy xem lại shop trước khi chạy tiếp. {detail}',
        'en': 'The game lost its connection to the server (a network / server problem of the game, not the tool); '
              'tapped to reconnect but no result came back. Check the shop before starting again. {detail}'},
    'log_refresh_unread': {
        'vi': 'Không đọc được số Skystone sau khi refresh (danh sách đã đổi) - vẫn tính 1 lần refresh.',
        'en': 'Could not read Skystone after refreshing (the list changed) - counted as one refresh.'},
    'log_paused': {
        'vi': 'Đã tạm dừng. Bạn có thể dùng game; mở lại Secret Shop (đóng hết popup) rồi bấm Chạy tiếp.',
        'en': 'Paused. You can use the game; go back to the Secret Shop (close all popups), then press Resume.'},
    'log_resumed': {'vi': 'Chạy tiếp.', 'en': 'Resumed.'},
    'log_summary': {
        'vi': 'Tổng kết: {refresh:,} refresh · {sky:,} Skystone · {gold:,} vàng · Covenant {cov} · Mystic {mys} · '
              'Friendship {fp} · {time}',
        'en': 'Summary: {refresh:,} refreshes · {sky:,} Skystone · {gold:,} gold · Covenant {cov} · Mystic {mys} · '
              'Friendship {fp} · {time}'},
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
    'log_history_pending': {
        'vi': 'history.csv đang mở ở chương trình khác (Excel?) - lần chạy này được lưu tạm vào {path}, lần chạy sau tự '
              'chép vào history.csv.',
        'en': 'history.csv is open in another program (Excel?) - this run was saved to {path} for now and will be '
              'copied into history.csv after the next run.'},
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
    'scan_minimized': {
        'vi': 'Cửa sổ game đang bị thu nhỏ - mở lại rồi quét lại.',
        'en': 'The game window is minimized - restore it and scan again.'},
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
    'lim_max_covenant': {'vi': 'Mua Covenant tối đa', 'en': 'Max Covenant buys'},
    'lim_max_mystic': {'vi': 'Mua Mystic tối đa', 'en': 'Max Mystic buys'},
    'lim_max_friendship': {'vi': 'Mua Friendship tối đa', 'en': 'Max Friendship buys'},
    'lim_max_refreshes': {'vi': 'Refresh tối đa', 'en': 'Max refreshes'},
    'btn_find': {'vi': 'Tìm lại', 'en': 'Find again'},
    'sec_game': {'vi': 'Game', 'en': 'Game'},
    'src_steam': {'vi': 'Steam', 'en': 'Steam'},
    'src_emulator': {'vi': 'Giả lập', 'en': 'Emulator'},
    'emu_found': {'vi': '{name} ({w} × {h})', 'en': '{name} ({w} × {h})'},
    'emu_found_nosize': {'vi': '{name} (chưa có màn hình)', 'en': '{name} (screen not ready)'},
    'emu_none': {'vi': 'Không thấy giả lập đang chạy', 'en': 'No emulator is running'},
    'emu_searching': {'vi': 'Đang tìm giả lập…', 'en': 'Looking for an emulator…'},
    'emu_adb_off': {'vi': 'BlueStacks đang tắt ADB', 'en': 'ADB is off in BlueStacks'},
    'emu_no_device': {'vi': 'Chưa kết nối được qua ADB', 'en': 'Cannot connect over ADB'},
    'emu_adb_refused': {'vi': 'Giả lập đang chặn lệnh ADB', 'en': 'The emulator blocks ADB'},
    'emu_help': {'vi': 'Cách bật ADB', 'en': 'How to turn on ADB'},
    'btn_enable_adb': {'vi': 'Bật ADB giúp tôi', 'en': 'Turn on ADB for me'},
    'title_enable_adb': {'vi': 'Bật ADB cho BlueStacks', 'en': 'Turn on ADB in BlueStacks'},
    'msg_enable_adb': {
        'vi': 'BlueStacks chỉ nhận thay đổi này khi mở lại.\n\nBấm OK rồi đóng BlueStacks (nút X ở góc trên bên phải). '
              'BlueStacks đóng hẳn thì tool bật ADB. Sau đó mở lại BlueStacks, vào Epic Seven → Secret Shop rồi bấm '
              'Tìm lại.',
        'en': 'BlueStacks only picks up this change when it starts.\n\nPress OK, then close BlueStacks (the X at the top '
              'right). Once BlueStacks has closed, the tool turns ADB on. Then open BlueStacks again, go to Epic Seven '
              '→ Secret Shop and press Find again.'},
    'emu_wait_close': {'vi': 'Đang chờ BlueStacks đóng…', 'en': 'Waiting: close BlueStacks'},
    'emu_adb_on': {'vi': 'ADB đã bật: mở BlueStacks', 'en': 'ADB is on: open BlueStacks'},
    'log_adb_enabled': {
        'vi': 'Đã bật ADB cho BlueStacks. Mở lại BlueStacks, vào Secret Shop rồi bấm Tìm lại. (Cài đặt cũ của '
              'BlueStacks được giữ ở {path})',
        'en': 'ADB is now on in BlueStacks. Open BlueStacks again, go to the Secret Shop and press Find again. (The old '
              'BlueStacks settings are kept in {path})'},
    'log_adb_wait_over': {
        'vi': 'Chờ quá 10 phút mà BlueStacks chưa đóng: chưa bật ADB. Bấm "Bật ADB giúp tôi" lần nữa khi sẵn sàng.',
        'en': 'BlueStacks did not close within 10 minutes, so ADB was not turned on. Press "Turn on ADB for me" again '
              'when ready.'},
    'err_enable_adb': {
        'vi': 'Không sửa được cài đặt của BlueStacks ({e}).\n\nHãy bật tay: trong BlueStacks mở Cài đặt → Nâng cao → '
              'bật Android Debug Bridge (ADB).',
        'en': 'Could not change the BlueStacks settings ({e}).\n\nTurn it on yourself: in BlueStacks open Settings → '
              'Advanced → turn on Android Debug Bridge (ADB).'},
    'err_emu_adb_off': {
        'vi': 'BlueStacks đang tắt ADB nên tool không bấm được vào game. Bấm "Bật ADB giúp tôi" ở mục Game.',
        'en': 'ADB is off in BlueStacks, so the tool cannot tap in the game. Press "Turn on ADB for me" under Game.'},
    'adb_address': {'vi': 'Địa chỉ ADB:', 'en': 'ADB address:'},
    'ph_auto': {'vi': 'tự dò', 'en': 'auto'},
    'err_emu_none': {
        'vi': 'Không kết nối được giả lập. Bật ADB trong giả lập (bấm "Cách bật ADB") rồi bấm Tìm lại.',
        'en': 'Cannot connect to the emulator. Turn on ADB in the emulator (see "How to turn on ADB"), then press '
              'Find again.'},
    'err_emu_no_game': {
        'vi': 'Epic Seven chưa mở trong giả lập ({name}). Mở game, vào Secret Shop rồi bấm lại.',
        'en': 'Epic Seven is not open in the emulator ({name}). Open the game on the Secret Shop, then try again.'},
    'err_emu_ratio': {
        'vi': 'Màn hình giả lập đang là {w} × {h}. Trong cài đặt giả lập, chọn độ phân giải 16:9 nằm ngang '
              '(1280 × 720 hoặc 1920 × 1080) rồi bấm lại.',
        'en': 'The emulator screen is {w} × {h}. In the emulator settings, choose a 16:9 landscape resolution '
              '(1280 × 720 or 1920 × 1080), then try again.'},
    'log_source': {'vi': 'Chạy trên: {where}', 'en': 'Running on: {where}'},
    'log_emu_methods': {
        'vi': 'Giả lập: chụp màn hình bằng {capture} ({ms} ms một ảnh), bấm bằng {touch}.',
        'en': 'Emulator: screen capture with {capture} ({ms} ms per frame), taps with {touch}.'},
    'log_emu_fallback': {
        'vi': 'Giả lập: {old} lỗi, chuyển sang {new}.',
        'en': 'Emulator: {old} failed, switched to {new}.'},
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
    'title_limits_help': {'vi': 'Giới hạn tài nguyên', 'en': 'Resource limits'},
    'msg_limits_help': {
        'vi': 'Ô để trống = không giới hạn. Chạm giới hạn nào là tool dừng (trừ số lần mua từng món).\n\n'
              '• Refresh tối đa: số lần refresh; mỗi lần tốn 3 Skystone (tổng Skystone hiện ngay bên cạnh).\n\n'
              '• Mua tối đa (cạnh từng món): số lần mua mỗi món trong một lần chạy. Món nào đủ thì thôi mua món đó; '
              'mọi món đã chọn đều đủ thì tool dừng.\n\n'
              'Số lớn có thể viết có dấu phân cách (1,000).',
        'en': 'Blank field = no limit. Reaching any limit stops the tool (except the per-item purchase limits).\n\n'
              '• Max refreshes: how many times to refresh; each refresh costs 3 Skystone (the Skystone total is shown '
              'next to it).\n\n'
              '• Max buys (next to each item): purchases per item in one run. An item that reaches its limit is no '
              'longer bought; when every selected item has reached its limit, the tool stops.\n\n'
              'Numbers may use thousands separators (1,000).'},
    'auto_restore': {
        'vi': 'Tự mở lại game khi bị thu nhỏ',
        'en': 'Restore the game when minimized'},
    'sec_options': {'vi': 'Tuỳ chọn', 'en': 'Options'},
    'title_tap_help': {'vi': 'Nhịp / vị trí click ngẫu nhiên', 'en': 'Random tap delay / offset'},
    'msg_tap_help': {
        'vi': '• Nhịp click ngẫu nhiên: trước mỗi click tool nghỉ ngẫu nhiên 0.1-0.2 giây và giữ chuột 0.1-0.2 '
              'giây (khi tắt: không nghỉ, luôn giữ 0.12 giây). Mỗi lần refresh chậm hơn khoảng 0.35 giây, mỗi lần mua '
              'thêm khoảng 0.35 giây.\n\n'
              '• Vị trí click ngẫu nhiên: mỗi click rơi ngẫu nhiên (đều) trong một ô quanh tâm nút, rộng và cao bằng 80% '
              'nút, nên luôn nằm trong nút; chỗ đặt chuột '
              'khi cuộn danh sách lệch tối đa ±25. Không làm chậm tool.\n\n'
              'Cả hai mặc định tắt. Chúng chỉ làm các lần bấm bớt đều đặn, giống người bấm hơn. Chúng KHÔNG làm tool '
              'khó bị phát hiện và KHÔNG bảo vệ tài khoản khỏi bị khoá.',
        'en': '• Random tap delay: before each click the tool waits a random 0.1-0.2 s and holds the button for '
              '0.1-0.2 s (when off: no wait, always 0.12 s). Each refresh takes about 0.35 s longer, each purchase '
              'about 0.35 s more.\n\n'
              '• Random tap offset: each click lands at a random point (evenly spread) in a box around the button '
              'centre that is 80% of the width and height of the button, so always inside the button; the mouse '
              'position used to scroll the list moves by up to ±25. It does not slow the tool '
              'down.\n\n'
              'Both are off by default. They only make clicks less uniform, more like a person clicking. They do NOT '
              'make the tool undetectable and do NOT protect your account from a ban.'},
    'opt_tap_delay': {'vi': 'Nhịp click ngẫu nhiên', 'en': 'Random tap delay'},
    'opt_tap_offset': {'vi': 'Vị trí click ngẫu nhiên', 'en': 'Random tap offset'},
    'opt_tracker': {'vi': 'Thanh theo dõi nhỏ khi chạy', 'en': 'Compact tracker while running'},
    'opt_hotkey': {'vi': 'Phím tắt dừng:', 'en': 'Stop hotkey:'},
    'opt_diag': {'vi': 'Lưu ảnh chẩn đoán', 'en': 'Save diagnostic images'},
    'sec_refresh': {'vi': 'Giới hạn refresh', 'en': 'Refresh limit'},
    'max_buys': {'vi': 'Mua tối đa', 'en': 'Max buys'},
    'sky_equiv': {'vi': '= {n:,} Skystone', 'en': '= {n:,} Skystone'},
    'ph_no_limit': {'vi': 'vô hạn', 'en': 'no limit'},
    'adv_title': {'vi': 'Nâng cao', 'en': 'Advanced'},
    'lang_label': {'vi': 'Ngôn ngữ:', 'en': 'Language:'},
    'btn_stop_key': {'vi': 'Dừng ({hotkey})', 'en': 'Stop ({hotkey})'},
    'tip_sound_turn_off': {'vi': 'Tắt âm báo khi chạy xong', 'en': 'Turn off the sound when a run ends'},
    'tip_sound_turn_on': {'vi': 'Bật âm báo khi chạy xong', 'en': 'Turn on the sound when a run ends'},
    'tip_unpin': {'vi': 'Bỏ ghim cửa sổ game', 'en': 'Stop keeping the game window on top'},
    'tip_pin': {'vi': 'Ghim cửa sổ game lên trên cùng', 'en': 'Keep the game window on top'},
    'tip_tracker': {'vi': 'Thu về thanh theo dõi nhỏ (khi đang chạy)', 'en': 'Show the small bar (while running)'},
    'tip_to_light': {'vi': 'Chuyển sang nền sáng', 'en': 'Switch to the light theme'},
    'tip_to_dark': {'vi': 'Chuyển sang nền tối', 'en': 'Switch to the dark theme'},
    'btn_report': {'vi': 'Báo lỗi', 'en': 'Report a problem'},       # mở cửa sổ Báo lỗi (shared/report.py)
    'err_app': {'vi': 'Đã có lỗi: {e}. Chi tiết: logs\\app_error.log',      # lỗi của cửa sổ (report_error), không phải lần chạy
                'en': 'Something went wrong: {e}. Details: logs\\app_error.log'},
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
    'btn_scan': {'vi': 'Quét thử', 'en': 'Test scan'},
    'btn_start': {'vi': 'Bắt đầu', 'en': 'Start'},
    'btn_stop': {'vi': 'Dừng', 'en': 'Stop'},
    'btn_pause': {'vi': 'Tạm dừng', 'en': 'Pause'},
    'btn_resume': {'vi': 'Chạy tiếp', 'en': 'Resume'},
    'err_many_windows': {
        'vi': 'Đang mở {n} cửa sổ Epic Seven: tool không biết điều khiển cửa sổ nào. Hãy đóng bớt, chỉ để một cửa sổ.',
        'en': '{n} Epic Seven windows are open: the tool cannot tell which one to control. Close the others first.'},
    'win_found_many': {'vi': '{n} cửa sổ game: chỉ để một', 'en': '{n} game windows: keep one'},
    'hist_totals': {
        'vi': 'Tổng {runs:,} lần chạy · {refresh:,} refresh · {sky:,} Skystone · {gold} vàng',
        'en': '{runs:,} runs · {refresh:,} refreshes · {sky:,} Skystone · {gold} gold'},
    'hist_per': {'vi': '(~{per:,} Skystone/lần)', 'en': '(~{per:,} Skystone each)'},
    'warn_prefix': {'vi': 'CẢNH BÁO: {msg}', 'en': 'WARNING: {msg}'},
    'log_hotkey_fail': {
        'vi': 'Không đăng ký được phím tắt ({e}). Dùng nút Dừng.',
        'en': 'Could not register the hotkey ({e}). Use the Stop button.'},
    'hotkey_taken': {'vi': 'phím này đang được chương trình khác dùng', 'en': 'this key is already used by another program'},
    'win_found': {'vi': 'Đã tìm thấy ({w} × {h})', 'en': 'Found ({w} × {h})'},
    'win_found_min': {'vi': 'Đã tìm thấy (đang thu nhỏ)', 'en': 'Found (minimized)'},
    'win_not_found':{'vi': 'Không tìm thấy game', 'en': 'Game not found'},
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
    'status_pausing': {'vi': 'Sắp tạm dừng (làm nốt thao tác dở)...', 'en': 'Pausing (finishing the current step)...'},
    'status_paused': {'vi': 'Đang tạm dừng', 'en': 'Paused'},
    'status_wait_minimized': {'vi': 'Đang chờ: game bị thu nhỏ', 'en': 'Waiting: the game is minimized'},
    'status_wait_offscreen': {'vi': 'Đang chờ: game tràn ra ngoài màn hình', 'en': 'Waiting: the game is off-screen'},
    'status_wait_small': {'vi': 'Đang chờ: cửa sổ game quá nhỏ', 'en': 'Waiting: the game window is too small'},
    'hint_first_run': {
        'vi': 'Bắt đầu thế nào: 1) Mở game, vào Secret Shop và đóng hết popup. 2) Bấm Quét thử để chắc tool đọc đúng số '
              'vàng / Skystone. 3) Tích vật phẩm cần mua, đặt giới hạn rồi bấm Bắt đầu.',
        'en': 'Getting started: 1) Open the game on the Secret Shop and close all popups. 2) Press Test scan to check the '
              'tool reads your gold / Skystone correctly. 3) Tick the items to buy, set your limits, press Start.'},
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
    # xoá lịch sử: nút trên bảng (chọn nhiều dòng bằng Ctrl / Shift), phím Delete, menu chuột phải; xoá dòng có Hoàn tác,
    # xoá tất cả thì hỏi lại trước
    'btn_hist_delete': {'vi': 'Xoá', 'en': 'Delete'},
    'btn_hist_delete_all': {'vi': 'Xoá tất cả', 'en': 'Delete all'},
    'tip_hist_delete': {'vi': 'Xoá các lần chạy đang chọn (phím Delete)', 'en': 'Delete the selected runs (Delete key)'},
    'tip_hist_delete_all': {'vi': 'Xoá mọi lần chạy trong Lịch sử', 'en': 'Delete every run in History'},
    # chú thích khi nút đang tắt: nói vì sao
    'tip_hist_pick_first': {'vi': 'Chọn trước một hoặc nhiều lần chạy (Ctrl / Shift + bấm để chọn nhiều)',
                            'en': 'Select one or more runs first (Ctrl or Shift + click for several)'},
    'tip_hist_none': {'vi': 'Lịch sử đang trống', 'en': 'History is empty'},
    'tip_hist_running': {'vi': 'Không dùng được khi tool đang chạy', 'en': 'Not available while the tool is running'},
    'menu_hist_delete_n': {'vi': 'Xoá {n} lần chạy', 'en': 'Delete {n} runs'},
    'hist_selected': {'vi': 'Đã chọn {n} lần chạy.', 'en': '{n} runs selected.'},
    'hist_deleted_one': {'vi': 'Đã xoá 1 lần chạy.', 'en': 'Deleted 1 run.'},
    'hist_deleted': {'vi': 'Đã xoá {n:,} lần chạy.', 'en': 'Deleted {n:,} runs.'},
    'hist_restored_one': {'vi': 'Đã khôi phục 1 lần chạy.', 'en': 'Restored 1 run.'},
    'hist_restored': {'vi': 'Đã khôi phục {n:,} lần chạy.', 'en': 'Restored {n:,} runs.'},
    'btn_undo': {'vi': 'Hoàn tác', 'en': 'Undo'},
    'title_delete_all': {'vi': 'Xoá toàn bộ lịch sử?', 'en': 'Delete all history?'},
    'msg_delete_all': {
        'vi': 'Cả {runs:,} lần chạy ({refresh:,} lần refresh) sẽ bị xoá khỏi Lịch sử, các số tổng tính lại từ đầu. '
              'Trong game không có gì thay đổi. Ngay sau đó, bấm Hoàn tác để lấy lại.',
        'en': "All {runs:,} runs ({refresh:,} refreshes) will be deleted from History, and the totals start again from "
              "zero. Nothing changes in the game. Right after, Undo brings them back."},
    'msg_delete_all_one': {
        'vi': 'Lần chạy duy nhất ({refresh:,} lần refresh) sẽ bị xoá khỏi Lịch sử, các số tổng tính lại từ đầu. '
              'Trong game không có gì thay đổi. Ngay sau đó, bấm Hoàn tác để lấy lại.',
        'en': "The only run ({refresh:,} refreshes) will be deleted from History, and the totals start again from zero. "
              "Nothing changes in the game. Right after, Undo brings it back."},
    'btn_delete_all': {'vi': 'Xoá tất cả', 'en': 'Delete all'},
    'btn_cancel': {'vi': 'Huỷ', 'en': 'Cancel'},
    'err_history_locked': {
        'vi': 'history.csv đang mở trong chương trình khác (Excel?). Đóng file đó rồi thử lại.',
        'en': 'history.csv is open in another program (Excel?). Close it, then try again.'},
    'err_history_changed': {
        'vi': 'Không hoàn tác được: lịch sử đã thay đổi sau khi xoá.',
        'en': 'Cannot undo: the history changed after the delete.'},
    'err_history_stale': {
        'vi': 'Lịch sử đã bị sửa ngoài tool nên chưa xoá gì. Bảng đã được nạp lại: hãy chọn lại rồi xoá.',
        'en': 'The history was changed outside the tool, so nothing was deleted. The table has been reloaded: select '
              'the runs again, then delete.'},
    'err_history_delete': {'vi': 'Không sửa được lịch sử: {e}', 'en': 'Could not change the history: {e}'},
    'log_moved_data': {
        'vi': 'Đã chuyển dữ liệu (cài đặt, lịch sử, log) từ {old} sang {path}.',
        'en': 'Moved your data (settings, history, logs) from {old} to {path}.'},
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
    'log_report_making': {'vi': 'Đang tạo file báo lỗi: đợi tạo xong rồi bấm lại.',
                          'en': 'The report file is being created: wait until it is done, then try again.'},
    'title_error': {'vi': 'Lỗi', 'en': 'Error'},
    'err_no_window': {'vi': 'Không tìm thấy cửa sổ Epic Seven.', 'en': 'Epic Seven window not found.'},
    'err_other_tool': {'vi': '{name} đang chạy. Hãy dừng nó trước: hai tool cùng bấm vào game sẽ loạn.',
                       'en': '{name} is running. Stop it first: two tools tapping the game at once would clash.'},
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
    'err_start': {'vi': 'Không khởi động được: {e}', 'en': 'Could not start: {e}'},
    'log_stopping': {
        'vi': 'Đang dừng (hoàn tất thao tác dở dang)...',
        'en': 'Stopping (finishing the current action)...'},
    'log_connection_lost_btn': {
        'vi': 'Game mất kết nối tới server - chạm vào màn hình để kết nối lại rồi bấm lại.',
        'en': 'The game lost its connection to the server - tapping the screen to reconnect, then trying again.'},
    'log_closing': {'vi': 'Đang dừng bot trước khi đóng...', 'en': 'Stopping the bot before closing...'},
    'log_refresh_cancelled': {'vi': 'Đã bấm Dừng khi popup refresh đang mở - bấm Cancel, không tốn Skystone.',
                              'en': 'Stop pressed while the refresh popup was open - pressed Cancel, no Skystone '
                                    'spent.'},
    'log_stop_unconfirmed': {'vi': 'Đã dừng khi đang chờ server: thao tác vừa bấm Confirm vẫn được tính là đã xong.',
                             'en': 'Stopped while waiting for the server: the action already confirmed is counted '
                                   'as done.'},
}
