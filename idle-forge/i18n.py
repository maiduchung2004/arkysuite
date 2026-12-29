"""In-game button names (Upgrade, Sell All, Challenge, FEVER...) stay as the game shows them."""

import os
import sys

_SHARED = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'shared')
if _SHARED not in sys.path:
    sys.path.append(_SHARED)

from emu_source import TEXTS as EMU_TEXTS  # noqa: E402

LANGUAGES = {'en': 'English', 'vi': 'Tiếng Việt'}


STRINGS = {
    **EMU_TEXTS,
    'image': {'en': ' Image: {path}', 'vi': ' Ảnh: {path}'},
    'err_need_admin': {
        'en': 'Windows blocks clicks into the game (the game runs as administrator): run the tool as administrator.',
        'vi': 'Windows chặn tool bấm vào game (game chạy bằng quyền admin): chạy tool bằng quyền admin.'},
    'err_no_rect': {
        'en': 'Cannot get the game area (is the window minimized?).',
        'vi': 'Không lấy được vùng game (cửa sổ bị thu nhỏ?).'},
    'err_assets_missing': {
        'en': 'Missing template assets/{name}.png (run build_assets.py).',
        'vi': 'Thiếu ảnh mẫu assets/{name}.png (chạy build_assets.py).'},
    'err_game_closed': {'en': 'The game or the emulator was closed.', 'vi': 'Game hoặc giả lập đã đóng.'},
    'err_small': {
        'en': 'The game window is too small (needs at least {min}px wide).',
        'vi': 'Cửa sổ game quá nhỏ (cần rộng ít nhất {min}px).'},
    'err_no_capture': {
        'en': 'Cannot capture the game screen (is the window minimized, or was the emulator disconnected?).',
        'vi': 'Không chụp được màn hình game (cửa sổ bị thu nhỏ, hoặc giả lập mất kết nối?).'},
    'err_pointer': {
        'en': 'The real mouse keeps moving over the game window: stopped to avoid a wrong click.',
        'vi': 'Chuột thật cứ di chuyển trên cửa sổ game: dừng để không bấm nhầm.'},
    'err_screen_changed': {
        'en': 'The screen changed before clicking {what}.',
        'vi': 'Màn hình đã đổi trước khi bấm {what}.'},
    'err_forbidden_tap': {
        'en': 'Stopped before clicking {what}: the point is in a no-click area ({zone}).',
        'vi': 'Đã dừng trước khi bấm {what}: điểm bấm nằm trong vùng cấm bấm ({zone}).'},
    'err_unexpected': {
        'en': 'After clicking {what}, the game showed something else than expected ({seen}).',
        'vi': 'Sau khi bấm {what}, game hiện màn khác dự kiến ({seen}).'},
    'err_no_effect': {
        'en': 'Tapped {what} {n} times but nothing changed: stopped.',
        'vi': 'Đã bấm {what} {n} lần mà không có tác dụng: dừng.'},
    'err_picture_frozen': {
        'en': 'The game picture froze for more than {secs} s: stopped to avoid a wrong click (check if the game is covered or locked, or pin the game window).',
        'vi': 'Ảnh chụp từ game bị đứng quá {secs} giây: đã dừng để tránh bấm nhầm (kiểm tra xem game có bị cửa sổ khác che kín, khoá màn hình, hoặc ghim cửa sổ game).'},
    'err_fever_no_effect': {
        'en': 'Tapped FEVER {n} times but Fever did not start: stopped.',
        'vi': 'Đã bấm FEVER {n} lần mà Fever không bật: dừng.'},
    'err_fever_ignored_tired': {
        'en': 'FEVER was ignored {n} times in a row (Artena was tired): stopped.',
        'vi': 'Game bỏ qua FEVER {n} lần liên tiếp (Artena mệt): dừng.'},
    'err_popup_stuck': {
        'en': 'Tapped "Tap to close." but the {what} popup did not close.',
        'vi': 'Đã chạm "Tap to close." nhưng popup {what} không đóng.'},
    'err_sell_failed': {
        'en': 'Pressed Sell All but the storage is still full.',
        'vi': 'Đã bấm Sell All nhưng kho vẫn đầy.'},
    'err_sell_not_less': {
        'en': 'Pressed Sell All but the storage still has {n} items.',
        'vi': 'Đã bấm Sell All nhưng kho vẫn còn {n} món.'},
    'err_upgrade_no_change': {
        'en': 'Tapped an upgrade {n} times but the card did not change: stopped.',
        'vi': 'Đã bấm nâng cấp {n} lần mà thẻ không đổi: dừng.'},
    'err_not_forge': {
        'en': "The Artena's Idle Forge screen is not open: open the event screen, then press Start.",
        'vi': "Chưa mở màn sự kiện Artena's Idle Forge: mở màn sự kiện rồi bấm Bắt đầu."},
    'err_connection': {
        'en': 'The game lost the connection: stopped.',
        'vi': 'Game mất kết nối: đã dừng.'},
    'err_unknown_popup': {
        'en': 'An unknown popup is open over the forge: stopped without clicking it.',
        'vi': 'Có popup lạ đè lên màn Rèn: đã dừng, không bấm vào nó.'},
    'err_unknown_screen': {
        'en': 'Unknown screen for more than {secs} s: stopped.',
        'vi': 'Không nhận ra màn hình quá {secs} giây: đã dừng.'},
    'err_unexpected_error': {'en': 'Unexpected error: {err}', 'vi': 'Lỗi không lường trước: {err}'},
    'stopped': {'en': 'Stopped.', 'vi': 'Đã dừng.'},
    'done_time': {
        'en': 'Ran for {mins} min: stopped.',
        'vi': 'Hết {mins} phút: đã dừng.'},
    'scr_main': {'en': 'forge screen', 'vi': 'màn Rèn'},
    'scr_upgrade': {'en': 'Upgrade panel', 'vi': 'bảng Upgrade'},
    'scr_storage': {'en': 'Storage', 'vi': 'Storage'},
    'scr_levelup': {'en': 'Forge Level Up', 'vi': 'Forge Level Up'},
    'scr_crafting': {'en': 'Crafting Info', 'vi': 'Crafting Info'},
    'scr_request': {'en': 'Request', 'vi': 'Request'},
    'scr_challenge': {'en': 'Promotion Rewards', 'vi': 'Promotion Rewards'},
    'scr_challenge_run': {'en': 'Challenge in progress', 'vi': 'đang đánh Challenge'},
    'scr_challenge_failed': {'en': 'Promotion Challenge Failed', 'vi': 'Promotion Challenge Failed'},
    'scr_challenge_success': {'en': 'Promotion Challenge Success', 'vi': 'Promotion Challenge Success'},
    'scr_covered': {'en': 'unknown popup', 'vi': 'popup lạ'},
    'scr_connection': {'en': 'connection error', 'vi': 'mất kết nối'},
    'scr_unknown': {'en': 'unknown screen', 'vi': 'màn lạ'},
    'what_storage': {'en': 'the storage box', 'vi': 'ô kho'},
    'what_challenge_popup': {'en': 'Challenge', 'vi': 'Challenge'},
    'what_upgrade_card': {'en': 'an upgrade card', 'vi': 'thẻ nâng cấp'},
    'what_close_upgrade': {'en': 'the space above the Upgrade panel', 'vi': 'chỗ trống phía trên bảng Upgrade'},
    'what_mission': {'en': 'the Mission card', 'vi': 'thẻ Mission'},
    'what_request_card': {'en': 'a finished Request card', 'vi': 'thẻ Request đã xong'},
    'zone_back': {'en': 'the back arrow', 'vi': 'mũi tên quay lại'},
    'zone_help': {'en': 'the "?" button', 'vi': 'nút "?"'},
    'zone_mission': {'en': 'the Mission card', 'vi': 'thẻ Mission'},
    'zone_exchange': {'en': 'the Exchange button', 'vi': 'nút Exchange'},
    'zone_request': {'en': 'the Request button', 'vi': 'nút Request'},
    'zone_skills': {'en': 'the skill circles', 'vi': 'các vòng kỹ năng'},
    'zone_strike': {'en': 'the Strike / Auto Forging button', 'vi': 'nút Strike / Auto Forging'},
    'zone_popup_prev': {'en': 'the "<" arrow of Promotion Rewards', 'vi': 'mũi tên "<" của Promotion Rewards'},
    'zone_popup_next': {'en': 'the ">" arrow of Promotion Rewards', 'vi': 'mũi tên ">" của Promotion Rewards'},
    'zone_retry_popup': {'en': 'the Retry button after a lost Challenge', 'vi': 'nút Retry khi thua Challenge'},
    'job_sell': {'en': 'sell', 'vi': 'bán đồ'},
    'job_upgrade': {'en': 'upgrade', 'vi': 'nâng cấp'},
    'job_challenge': {'en': 'Challenge', 'vi': 'Challenge'},
    'job_fever': {'en': 'FEVER', 'vi': 'FEVER'},
    'job_missions': {'en': 'missions', 'vi': 'Mission'},
    'job_requests': {'en': 'requests', 'vi': 'Request'},
    'job_none': {'en': 'nothing (every task is off)', 'vi': 'không có (mọi việc đều tắt)'},
    'log_begin': {
        'en': 'Started: {jobs}. With nothing to do, the tool checks again every {secs} s.',
        'vi': 'Bắt đầu: {jobs}. Không có việc thì kiểm tra lại mỗi {secs} giây.'},
    'log_time_limit': {'en': 'Stops after {mins} min.', 'vi': 'Dừng sau {mins} phút.'},
    'log_idle': {
        'en': 'Nothing to do: checking again every {secs} s.',
        'vi': 'Chưa có việc: kiểm tra lại mỗi {secs} giây.'},
    'log_storage_full': {'en': 'Storage is full: selling everything.', 'vi': 'Kho đầy: bán hết.'},
    'log_storage_at': {
        'en': 'Storage has {n} items (sell at {limit}): selling everything.',
        'vi': 'Kho có {n} món (ngưỡng {limit}): bán hết.'},
    'log_sold': {'en': 'Sold the storage (#{n}).', 'vi': 'Đã bán hết kho (#{n}).'},
    'log_fever': {'en': 'Started FEVER (#{n}).', 'vi': 'Đã bật FEVER (#{n}).'},
    'log_upgraded': {'en': 'Bought an upgrade (#{n}).', 'vi': 'Đã mua một nâng cấp (#{n}).'},
    'log_upgrade_cap': {
        'en': 'Bought {n} upgrades in a row: closing the panel for now.',
        'vi': 'Đã mua liền {n} nâng cấp: tạm đóng bảng.'},
    'log_upgrade_none': {
        'en': 'No card can be upgraded now: trying again in {mins} min.',
        'vi': 'Chưa có thẻ nào nâng cấp được: thử lại sau {mins} phút.'},
    'log_challenge_started': {
        'en': 'Pressed Challenge: waiting for the result (the tool clicks nothing during the Challenge).',
        'vi': 'Đã bấm Challenge: chờ kết quả (trong lúc đánh tool không bấm gì).'},
    'log_challenge_won': {'en': 'Challenge won (#{n}): pressed Confirm.', 'vi': 'Thắng Challenge (#{n}): đã bấm Confirm.'},
    'log_challenge_lost': {
        'en': 'Challenge lost (#{n}, {streak} in a row): pressed Back. Fighting again in {secs} s at the earliest.',
        'vi': 'Thua Challenge (#{n}, {streak} lần liên tiếp): đã bấm Back. Đánh lại sau ít nhất {secs} giây.'},
    'log_challenge_lost_retry': {
        'en': 'Challenge lost (#{n}, {streak} in a row): every upgrade is bought, pressed Retry.',
        'vi': 'Thua Challenge (#{n}, {streak} lần liên tiếp): đã mua hết nâng cấp, đã bấm Retry.'},
    'log_retry_confirm': {
        'en': 'The game asked to confirm Retry: pressed Confirm.',
        'vi': 'Game hỏi lại có đánh lại không: đã bấm Confirm.'},
    'log_upgrades_left': {
        'en': 'Some upgrade cards still have a price: buying them when there is enough money, then fighting the '
              'Challenge again.',
        'vi': 'Còn thẻ nâng cấp chưa mua: đủ tiền thì mua nốt rồi mới đánh lại Challenge.'},
    'log_upgrades_all_bought': {
        'en': 'Every upgrade is bought (cards are Complete or unlock at the next level): if the next Challenge is '
              'lost, the tool presses Retry.',
        'vi': 'Đã mua hết nâng cấp (thẻ đã Complete hoặc chờ lên cấp mới mở): lần sau thua Challenge thì bấm Retry.'},
    'log_upgrades_unsure': {
        'en': 'Could not tell if every upgrade is bought: looking again in {mins} min before the next Challenge.',
        'vi': 'Không chắc đã mua hết nâng cấp chưa: {mins} phút nữa xem lại rồi mới đánh Challenge.'},
    'log_upgrades_unsure_fight': {
        'en': 'No upgrade card shows a price, but the tool could not confirm every card is bought: fighting the '
              'Challenge again; if it is lost, the tool presses Back.',
        'vi': 'Không thấy thẻ nâng cấp nào còn giá nhưng không chắc đã mua hết: đánh lại Challenge; thua thì bấm '
              'Back.'},
    'err_challenge_lost_streak': {
        'en': 'Lost the Challenge {n} times in a row: stopped.',
        'vi': 'Thua Challenge {n} lần liên tiếp: đã dừng.'},
    'log_mission': {'en': 'Claimed a Mission reward (#{n}).', 'vi': 'Đã nhận thưởng Mission (#{n}).'},
    'log_request': {
        'en': 'Claimed the finished Requests (#{n}).',
        'vi': 'Đã nhận thưởng các Request đã xong (#{n}).'},
    'log_request_none': {
        'en': 'Request has nothing to claim: looking again in {mins} min.',
        'vi': 'Request không có gì để nhận: {mins} phút nữa xem lại.'},
    'log_request_unchanged': {
        'en': 'The Request rewards did not change after the tap: looking again in {mins} min.',
        'vi': 'Thưởng Request không đổi sau khi bấm: {mins} phút nữa xem lại.'},
    'log_request_done_today': {
        'en': 'Requests are done for today: looking again after the reset at {time}.',
        'vi': 'Đã nhận Request hôm nay: xem lại sau giờ reset lúc {time}.'},
    'err_challenge_stuck': {
        'en': 'The Challenge screen stayed for more than {secs} s without a result: stopped.',
        'vi': 'Màn Challenge kéo dài quá {secs} giây mà chưa có kết quả: dừng.'},
    'log_challenge_not_lit': {
        'en': 'All 4 Challenge conditions are met but the Challenge button is not lit (or not sure): did not press '
              'it, looking again in {mins} min.',
        'vi': 'Đủ 4 điều kiện Challenge nhưng nút Challenge chưa sáng (hoặc không chắc): không bấm, xem lại sau '
              '{mins} phút.'},
    'log_popup_closed': {'en': 'Closed the {what} popup.', 'vi': 'Đã đóng popup {what}.'},
    'log_connection_lost': {
        'en': 'The game lost its connection: tapping the message to reconnect.',
        'vi': 'Game mất kết nối: chạm vào thông báo để kết nối lại.'},
    'log_reconnected': {'en': 'The game reconnected: continuing.', 'vi': 'Game đã kết nối lại: chạy tiếp.'},
    'log_stop_requested': {
        'en': 'Stopping after the current step (press Stop again to stop now).',
        'vi': 'Sẽ dừng sau bước đang làm (bấm Dừng lần nữa để dừng ngay).'},
    'log_pause_requested': {
        'en': 'Pausing after the current step.',
        'vi': 'Sẽ tạm dừng sau bước đang làm.'},
    'log_paused': {'en': 'Paused.', 'vi': 'Đã tạm dừng.'},
    'log_resumed': {'en': 'Resumed.', 'vi': 'Chạy tiếp.'},
    'log_wait_minimized': {
        'en': 'The game window is minimized: waiting for it to be restored.',
        'vi': 'Cửa sổ game bị thu nhỏ: chờ mở lại.'},
    'log_restored': {'en': 'The game window is back: continuing.', 'vi': 'Cửa sổ game đã mở lại: chạy tiếp.'},
    'log_auto_restored': {
        'en': 'The game window was minimized: restored it.',
        'vi': 'Cửa sổ game bị thu nhỏ: đã tự mở lại.'},
    'log_auto_woke': {
        'en': 'The game picture froze: brought the game window up without taking focus.',
        'vi': 'Ảnh chụp game bị đứng: đã tự đưa cửa sổ game lên (không chiếm focus).'},
    'log_diag_saved': {
        'en': 'Saved the last {n} screenshots before the error: {folder}',
        'vi': 'Đã lưu {n} ảnh màn hình trước lỗi: {folder}'},
    'opt_sell': {'en': 'Sell items', 'vi': 'Bán đồ'},
    'opt_upgrade': {'en': 'Buy upgrades', 'vi': 'Mua nâng cấp'},
    'opt_challenge': {'en': 'Challenge', 'vi': 'Challenge'},
    'opt_fever': {'en': 'FEVER', 'vi': 'FEVER'},
    'opt_missions': {'en': 'Claim Missions', 'vi': 'Nhận Mission'},
    'opt_requests': {'en': 'Requests', 'vi': 'Request'},
    'tip_opt_upgrade': {
        'en': 'Buys every card with an orange arrow until none are left.',
        'vi': 'Mua mọi thẻ có mũi tên cam tới khi hết.'},
    'tip_opt_challenge': {
        'en': 'Presses Challenge when all 4 conditions are met. Win: Confirm. Loss: Back, buy the remaining upgrades, '
              'then fight again; once every upgrade is bought, Retry. Stops after 10 losses in a row.',
        'vi': 'Bấm Challenge khi đủ 4 điều kiện. Thắng: bấm Confirm. Thua: bấm Back, mua nốt nâng cấp rồi đánh lại; đã '
              'mua hết nâng cấp thì bấm Retry. Thua 10 lần liên tiếp thì dừng.'},
    'tip_opt_fever': {
        'en': 'Presses FEVER at 100% while Artena has at least 1/4 stamina.',
        'vi': 'Bấm FEVER khi đủ 100% và Artena còn ít nhất 1/4 thể lực.'},
    'lbl_server': {'en': 'Server', 'vi': 'Máy chủ'},
    'tip_server': {
        'en': 'Used to know when Requests start again each day.',
        'vi': 'Dùng để biết lúc Request bắt đầu lại mỗi ngày.'},
    'lbl_sell_at': {'en': 'Sell at (items)', 'vi': 'Bán khi kho có (món)'},
    'tip_sell_at': {
        'en': 'Empty or 0: sell only when the storage is full.',
        'vi': 'Để trống hoặc 0: chỉ bán khi kho đầy.'},

    'sec_game': {'en': 'Game', 'vi': 'Game'},
    'btn_find': {'en': 'Find again', 'vi': 'Tìm lại'},
    'win_found': {'en': '● Epic Seven · {w}×{h}', 'vi': '● Epic Seven · {w}×{h}'},
    'win_missing': {'en': '● Game not found', 'vi': '● Không tìm thấy game'},
    'win_minimized': {'en': '● Epic Seven · minimized', 'vi': '● Epic Seven · đang thu nhỏ'},
    'win_many': {'en': '● {n} game windows: keep one', 'vi': '● {n} cửa sổ game: chỉ để một'},
    'err_no_window': {
        'en': 'Epic Seven window (Steam) not found.',
        'vi': 'Không tìm thấy cửa sổ Epic Seven (bản Steam).'},
    'err_many_windows': {
        'en': '{n} Epic Seven windows are open: the tool cannot tell which one to control. Close the others first.',
        'vi': 'Đang mở {n} cửa sổ Epic Seven: tool không biết điều khiển cửa sổ nào. Hãy đóng bớt, chỉ để một cửa sổ.'},
    'msg_enable_adb': {
        'en': 'BlueStacks only picks up this change when it starts.\n\nPress OK, then close BlueStacks (the X at the top '
              "right). Once BlueStacks has closed, the tool turns ADB on. Then open BlueStacks again, open the Artena's "
              'Idle Forge event screen in Epic Seven and press Find again.',
        'vi': 'BlueStacks chỉ nhận thay đổi này khi mở lại.\n\nBấm OK rồi đóng BlueStacks (nút X ở góc trên bên phải). '
              "BlueStacks đóng hẳn thì tool bật ADB. Sau đó mở lại BlueStacks, mở màn sự kiện Artena's Idle Forge trong "
              'Epic Seven rồi bấm Tìm lại.'},
    'log_adb_enabled': {
        'en': "ADB is now on in BlueStacks. Open BlueStacks again, open the Artena's Idle Forge event screen and press "
              'Find again. (The old BlueStacks settings are kept in {path})',
        'vi': "Đã bật ADB cho BlueStacks. Mở lại BlueStacks, mở màn sự kiện Artena's Idle Forge rồi bấm Tìm lại. (Cài "
              'đặt cũ của BlueStacks được giữ ở {path})'},
    'err_emu_no_game': {
        'en': "Epic Seven is not open in the emulator ({name}). Open the Artena's Idle Forge event screen, then try "
              'again.',
        'vi': "Epic Seven chưa mở trong giả lập ({name}). Mở màn sự kiện Artena's Idle Forge rồi bấm lại."},
    'sec_tasks': {'en': 'Tasks', 'vi': 'Việc cần làm'},
    'sec_limits': {'en': 'Limits', 'vi': 'Giới hạn'},
    'lbl_check_every': {'en': 'Check every (seconds)', 'vi': 'Kiểm tra mỗi (giây)'},
    'tip_check_every': {
        'en': 'When there is nothing to do, the tool waits this long, then checks the screen again. Default 5. '
              'Smallest 3. A lower value reacts sooner but uses more CPU.',
        'vi': 'Khi chưa có việc gì làm, tool chờ ngần ấy giây rồi xem lại màn hình. Mặc định 5, nhỏ nhất 3. '
              'Số nhỏ hơn thì phản ứng nhanh hơn nhưng tốn CPU hơn.'},
    'lbl_max_minutes': {'en': 'Stop after (minutes)', 'vi': 'Dừng sau (phút)'},
    'tip_stop_after': {
        'en': 'The tool stops by itself after this many minutes. Leave it blank to run until you click Stop.',
        'vi': 'Tool tự dừng sau ngần ấy phút. Để trống thì chạy đến khi bấm Dừng.'},
    'ph_no_limit': {'en': 'no limit', 'vi': 'vô hạn'},
    'btn_start': {'en': 'Start', 'vi': 'Bắt đầu'},
    'btn_stop': {'en': 'Stop ({hotkey})', 'vi': 'Dừng ({hotkey})'},
    'btn_stop_plain': {'en': 'Stop', 'vi': 'Dừng'},
    'btn_stop_now': {'en': 'Stop now ({hotkey})', 'vi': 'Dừng ngay ({hotkey})'},
    'btn_stop_now_plain': {'en': 'Stop now', 'vi': 'Dừng ngay'},
    'btn_pause': {'en': 'Pause', 'vi': 'Tạm dừng'},
    'btn_resume': {'en': 'Resume', 'vi': 'Chạy tiếp'},
    'card_sold': {'en': 'Sold', 'vi': 'Đã bán'},
    'card_upgrades': {'en': 'Upgrades', 'vi': 'Nâng cấp'},
    'card_fevers': {'en': 'FEVER', 'vi': 'FEVER'},
    'card_challenges': {'en': 'Challenge', 'vi': 'Challenge'},
    'card_missions': {'en': 'Mission', 'vi': 'Mission'},
    'card_requests': {'en': 'Request', 'vi': 'Request'},
    'jobs_line': {'en': 'Tasks: {jobs}', 'vi': 'Việc cần làm: {jobs}'},
    'run_line': {'en': 'Running for {time} · now: {screen}', 'vi': 'Đã chạy {time} · đang ở: {screen}'},
    'run_line_limit': {
        'en': 'Running for {time} · {left} left · now: {screen}',
        'vi': 'Đã chạy {time} · còn {left} · đang ở: {screen}'},
    'tracker_counts': {'en': 'Sold {sold:,} · Upgrades {upgrades:,}', 'vi': 'Bán {sold:,} · Nâng cấp {upgrades:,}'},
    'tip_expand': {'en': 'Show the full window again', 'vi': 'Mở lại cửa sổ đầy đủ'},
    'tip_pause': {'en': 'Pause', 'vi': 'Tạm dừng'},
    'tip_resume': {'en': 'Resume', 'vi': 'Chạy tiếp'},
    'st_idle': {'en': 'Not started', 'vi': 'Chưa chạy'},
    'st_running': {'en': 'Running', 'vi': 'Đang chạy'},
    'st_stopping': {'en': 'Stopping...', 'vi': 'Đang dừng...'},
    'st_pausing': {'en': 'Pausing...', 'vi': 'Sắp tạm dừng...'},
    'st_paused': {'en': 'Paused', 'vi': 'Đang tạm dừng'},
    'st_waiting': {'en': 'Waiting', 'vi': 'Đang chờ'},
    'st_done': {'en': 'Finished', 'vi': 'Đã xong'},
    'prog_game_minimized': {'en': 'The game is minimized.', 'vi': 'Game đang bị thu nhỏ.'},
    'st_stopped': {'en': 'Stopped', 'vi': 'Đã dừng'},
    'st_failed': {'en': 'Error - see the log', 'vi': 'Lỗi - xem nhật ký'},
    'hint': {
        'en': "Open the Artena's Idle Forge event screen in the game, then press Start. The tool keeps working until "
              'you press Stop. Needs the Auto Forging upgrade first: the tool does not tap Strike or the three skills '
              'on the right.',
        'vi': "Mở màn sự kiện Artena's Idle Forge trong game rồi bấm Bắt đầu. Tool làm việc tới khi bấm Dừng. Cần có "
              'nâng cấp Auto Forging trước: tool không bấm Strike và 3 kỹ năng bên phải.'},
    'err_hotkey': {
        'en': 'Could not register the stop key {hotkey}: {err}',
        'vi': 'Không đăng ký được phím dừng {hotkey}: {err}'},
    'hotkey_taken': {
        'en': 'this key is already used by another program or Arkysuite tool',
        'vi': 'phím này đang được chương trình hoặc tool Arkysuite khác dùng'},
    'title_running': {'en': 'Running', 'vi': 'Đang chạy'},
    'ask_close': {'en': 'The tool is running. Stop and close?', 'vi': 'Tool đang chạy. Dừng và đóng?'},
    'title_error': {'en': 'Error', 'vi': 'Lỗi'},
    'err_other_tool': {'en': '{name} is running. Stop it first: two tools tapping the game at once would clash.',
                       'vi': '{name} đang chạy. Hãy dừng nó trước: hai tool cùng bấm vào game sẽ loạn.'},
    'err_details': {'en': 'Details: logs\\app_error.log', 'vi': 'Chi tiết: logs\\app_error.log'},
    'pin_fail': {'en': 'Could not pin the game window.', 'vi': 'Không ghim được cửa sổ game.'},
    'size_auto': {
        'en': 'The game window was {cw} × {ch} (not 16:9 or too small) - resized it to {w} × {h}.',
        'vi': 'Cửa sổ game {cw} × {ch} không đúng tỉ lệ 16:9 hoặc quá nhỏ - đã tự đổi thành {w} × {h}.'},
    'size_auto_fail': {
        'en': 'Could not resize the game window to 16:9 ({reason}) - running at the current size.',
        'vi': 'Không tự đổi được cửa sổ game về 16:9 ({reason}) - vẫn chạy với kích thước hiện tại.'},
    'size_fail_fullscreen': {
        'en': 'The game is in fullscreen mode: switch to windowed mode in the game settings and try again.',
        'vi': 'Game đang ở chế độ toàn màn hình: chuyển sang chế độ cửa sổ trong cài đặt game rồi thử lại.'},
    'size_fail_too_big': {
        'en': 'The screen is too small for a {w} × {h} window: choose a smaller size.',
        'vi': 'Màn hình không đủ chỗ cho cửa sổ {w} × {h}: hãy chọn kích thước nhỏ hơn.'},
    'size_fail_other': {
        'en': 'Could not resize the game window (it is now {cw} × {ch}).',
        'vi': 'Không đổi được kích thước cửa sổ game (hiện là {cw} × {ch}).'},
    'sec_options': {'en': 'Options', 'vi': 'Tuỳ chọn'},
    'auto_restore': {'en': 'Restore game when minimized or covered', 'vi': 'Tự mở lại game khi thu nhỏ hoặc bị che'},
    'opt_tap_delay': {'en': 'Random tap delay', 'vi': 'Nhịp bấm ngẫu nhiên'},
    'opt_tap_offset': {'en': 'Random tap offset', 'vi': 'Vị trí bấm ngẫu nhiên'},
    'opt_tracker': {'en': 'Compact tracker while running', 'vi': 'Thanh theo dõi nhỏ khi chạy'},
    'opt_hotkey': {'en': 'Stop hotkey', 'vi': 'Phím tắt dừng'},
    'hotkey_press': {'en': 'Press keys... (Esc: cancel)', 'vi': 'Nhấn phím... (Esc: huỷ)'},
    'hotkey_bad': {
        'en': 'Cannot use {hotkey} as the hotkey: it needs Ctrl or Alt, or must be F1-F24 / Scroll Lock.',
        'vi': 'Không dùng được phím tắt {hotkey}: cần có Ctrl hoặc Alt, hoặc là F1-F24 / Scroll Lock.'},
    'hotkey_unsupported': {
        'en': 'This key cannot be used. Use Ctrl or Alt with a letter, digit, F1-F24, Insert, Delete, '
              'Home, End, Page Up/Down, Space or `; or F1-F24 / Scroll Lock on its own.',
        'vi': 'Phím này không dùng được. Hãy dùng Ctrl hoặc Alt cùng một chữ cái, chữ số, F1-F24, Insert, Delete, '
              'Home, End, Page Up/Down, Space hoặc `; hoặc F1-F24 / Scroll Lock đứng một mình.'},
    'hotkey_set': {'en': 'Stop hotkey changed to {hotkey}.', 'vi': 'Đã đổi phím tắt dừng thành {hotkey}.'},
    'adv_title': {'en': 'Advanced', 'vi': 'Nâng cao'},
    'tip_sound_turn_off': {'en': 'Turn off sound alerts (run ended, waiting for you)', 'vi': 'Tắt âm báo (chạy xong, đang chờ bạn)'},
    'tip_sound_turn_on': {'en': 'Turn on sound alerts (run ended, waiting for you)', 'vi': 'Bật âm báo (chạy xong, đang chờ bạn)'},
    'tip_unpin': {'en': 'Stop keeping the game window on top', 'vi': 'Bỏ ghim cửa sổ game'},
    'tip_pin': {'en': 'Keep the game window on top', 'vi': 'Ghim cửa sổ game lên trên cùng'},
    'tip_tracker': {'en': 'Show the small bar (while running)', 'vi': 'Thu về thanh theo dõi nhỏ (khi đang chạy)'},
    'tip_to_light': {'en': 'Switch to the light theme', 'vi': 'Chuyển sang nền sáng'},
    'tip_to_dark': {'en': 'Switch to the dark theme', 'vi': 'Chuyển sang nền tối'},
    'msg_options_help': {
        'en': '• Compact tracker while running: when you press Start, the window shrinks to a small bar with the numbers, '
              'a pause button and the Stop button. It opens again when the run ends.\n\n'
              '• Random tap delay: before each click the tool waits an extra {lo}–{hi} ms (typically ~250 ms) and holds '
              'the mouse {hold_lo}–{hold_hi} ms (off: no extra wait, holds 100 ms on Steam / 50 ms on emulator).\n\n'
              '• Random tap offset: each click lands at a random spot concentrated near the button centre instead of '
              'always the same pixel. The tool checks the final spot against its no-click areas before every click.\n\n'
              'The two random options make the clicks look less mechanical. They do not guarantee anything about the game\'s rules.',
        'vi': '• Thanh theo dõi nhỏ khi chạy: khi bấm Bắt đầu, cửa sổ thu lại thành một thanh nhỏ có số liệu, nút tạm dừng và '
              'nút Dừng. Chạy xong, cửa sổ mở lại.\n\n'
              '• Nhịp bấm ngẫu nhiên: trước mỗi lần bấm tool nghỉ thêm {lo}–{hi} ms (tập trung quanh ~250 ms) và giữ '
              'chuột {hold_lo}–{hold_hi} ms (khi tắt: không nghỉ thêm, giữ Steam 100 ms / giả lập 50 ms).\n\n'
              '• Vị trí bấm ngẫu nhiên: mỗi lần bấm rơi vào một điểm ngẫu nhiên tập trung gần tâm nút thay vì luôn đúng '
              'một điểm. Trước mỗi lần bấm, tool vẫn kiểm điểm bấm cuối cùng không nằm trong vùng cấm bấm.\n\n'
              'Hai tuỳ chọn ngẫu nhiên giúp các lần bấm trông bớt máy móc. Không đảm bảo gì về luật của game.'},
    'tab_log': {'en': 'Log', 'vi': 'Nhật ký'},
    'btn_copy_log': {'en': 'Copy', 'vi': 'Sao chép'},
    'btn_clear_log': {'en': 'Clear', 'vi': 'Xoá'},
    'log_copied': {'en': 'Copied', 'vi': 'Đã sao chép'},
    'tab_history': {'en': 'History', 'vi': 'Lịch sử'},
    'col_started': {'en': 'Started', 'vi': 'Bắt đầu'},
    'col_min': {'en': 'Min', 'vi': 'Phút'},
    'col_sold': {'en': 'Sold', 'vi': 'Bán'},
    'col_upgrades': {'en': 'Upgrades', 'vi': 'Nâng cấp'},
    'col_fevers': {'en': 'FEVER', 'vi': 'FEVER'},
    'col_outcome': {'en': 'Result', 'vi': 'Kết quả'},
    'out_done': {'en': 'Done', 'vi': 'Xong'},
    'out_stopped': {'en': 'Stopped', 'vi': 'Đã dừng'},
    'out_failed': {'en': 'Error', 'vi': 'Lỗi'},
    'hist_totals': {
        'en': '{runs:,} runs · sold {sold:,} times · {upgrades:,} upgrades · {challenges:,} Challenge',
        'vi': 'Tổng {runs:,} lần chạy · bán {sold:,} lần · {upgrades:,} nâng cấp · {challenges:,} Challenge'},
    'hist_pick': {'en': 'Select a row to see why it stopped.', 'vi': 'Chọn một dòng để xem lý do dừng.'},
    'hist_empty': {'en': 'No runs yet. When a run ends, its result shows here.',
                   'vi': 'Chưa có lần chạy nào. Chạy xong, kết quả sẽ hiện ở đây.'},
    'btn_open_logs': {'en': 'Open logs folder', 'vi': 'Mở thư mục log'},
    'btn_hist_report': {'en': 'Report', 'vi': 'Báo lỗi'},
    'tip_hist_report': {'en': 'Report a problem with the selected run', 'vi': 'Báo lỗi cho lần chạy đang chọn'},
    'tip_hist_report_one': {'en': 'Select one run to report', 'vi': 'Chọn một lần chạy để báo lỗi'},
}

from lang import Lang  # noqa: E402

_lang = Lang(STRINGS, LANGUAGES)
t, set_language, get_language = _lang.t, _lang.set_language, _lang.get_language
