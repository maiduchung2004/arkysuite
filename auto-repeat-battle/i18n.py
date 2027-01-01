import os
import sys

_SHARED = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'shared')
if _SHARED not in sys.path:
    sys.path.append(_SHARED)

from emu_source import TEXTS as EMU_TEXTS  # noqa: E402
from history_ui import TEXTS as HISTORY_TEXTS  # noqa: E402

LANGUAGES = {'en': 'English', 'vi': 'Tiếng Việt'}


STRINGS = {
    **EMU_TEXTS,
    **HISTORY_TEXTS,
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
    'err_game_closed': {'en': 'The game window was closed.', 'vi': 'Cửa sổ game đã đóng.'},
    'err_small': {
        'en': 'The game window is too small (needs at least {min} × {min_h} px).',
        'vi': 'Cửa sổ game quá nhỏ (cần ít nhất {min} × {min_h} px).'},
    'err_no_capture': {
        'en': 'Cannot capture the game screen (is the window minimized?).',
        'vi': 'Không chụp được màn hình game (cửa sổ bị thu nhỏ?).'},
    'err_pointer': {
        'en': 'The real mouse keeps moving over the game window: stopped to avoid a wrong click.',
        'vi': 'Chuột thật cứ di chuyển trên cửa sổ game: dừng để không bấm nhầm.'},
    'err_screen_changed': {
        'en': 'The screen changed before clicking {what}.',
        'vi': 'Màn hình đã đổi trước khi bấm {what}.'},
    'what_leif': {'en': 'the Leif option', 'vi': 'ô Leif'},
    'done_no_energy_limit': {
        'en': 'Out of Energy (used {used} Leif).',
        'vi': 'Hết Energy (đã dùng {used} Leif).'},
    'done_no_energy_off': {
        'en': 'Out of Energy (buying with Leif is off).',
        'vi': 'Hết Energy (chưa bật mua bằng Leif).'},
    'err_popup_layout': {
        'en': 'The Energy popup does not match the known layout (out of Leif?): pressed Cancel.',
        'vi': 'Popup mua Energy khác bố cục đã biết (có thể đã hết Leif): đã bấm Cancel.'},
    'err_leif_select': {
        'en': 'Could not select the Leif option in the Energy popup: pressed Cancel, bought nothing.',
        'vi': 'Không chọn được ô Leif trong popup mua Energy: đã bấm Cancel, không mua.'},
    'err_after_buy': {
        'en': 'After Buy, the game did not go on as expected.',
        'vi': 'Sau khi bấm Buy, game không chạy tiếp như dự kiến.'},
    'log_purchase_unproven': {
        'en': 'It is not known whether the last purchase went through.',
        'vi': 'Chưa rõ lần mua cuối có thành công không.'},
    'log_bought': {
        'en': 'Bought {energy} Energy with 1 Leif (used {used}).',
        'vi': 'Đã mua {energy} Energy bằng 1 Leif (đã dùng {used}).'},
    'err_stuck': {
        'en': 'Clicked {what} {n} times but the screen did not change.',
        'vi': 'Bấm {what} {n} lần nhưng màn hình không đổi.'},
    'err_picture_frozen': {
        'en': 'The game picture froze for more than {secs} s: stopped to avoid a wrong click (check if the game is covered or locked, or pin the game window).',
        'vi': 'Ảnh chụp từ game bị đứng quá {secs} giây: đã dừng để tránh bấm nhầm (kiểm tra xem game có bị cửa sổ khác che kín, khoá màn hình, hoặc ghim cửa sổ game).'},
    'err_clear_stuck': {
        'en': 'Tapped many times but the CLEAR screen did not go away.',
        'vi': 'Chạm nhiều lần vẫn không qua màn CLEAR.'},
    'err_not_ready': {
        'en': 'No stage screen found (stage info with Ready, team screen with Start, or Try again).',
        'vi': 'Không thấy màn của bàn cần đánh (thông tin bàn có nút Ready, màn xếp đội có nút Start, hoặc Try again).'},
    'log_battle_auto_on': {
        'en': 'AUTO was off in battle: turned it on.',
        'vi': 'Nút AUTO trong trận đang tắt: đã bật lên.'},
    'log_begin': {
        'en': 'Start: {runs} battles, buy Energy with Leif: {buy}.',
        'vi': 'Bắt đầu: {runs} trận, mua Energy bằng Leif: {buy}.'},
    'log_begin_story': {
        'en': 'Start (Story): {runs} stages, buy Energy with Leif: {buy}.',
        'vi': 'Bắt đầu (Cốt truyện): {runs} bàn, mua Energy bằng Leif: {buy}.'},
    'log_next_stage': {
        'en': 'Moved to the next stage.',
        'vi': 'Đã chuyển sang bàn tiếp theo.'},
    'buy_on': {'en': 'on (max {max})', 'vi': 'bật (tối đa {max})'},
    'buy_off': {'en': 'off', 'vi': 'tắt'},
    'done_runs': {'en': 'Finished {runs} battles.', 'vi': 'Xong {runs} trận.'},
    'done_story_runs': {'en': 'Cleared {runs} stages.', 'vi': 'Đã qua {runs} bàn.'},
    'log_time_limit': {
        'en': 'Time limit: stop after {mins} min (the current battle is finished first).',
        'vi': 'Giới hạn thời gian: dừng sau {mins} phút (đánh xong trận đang dở rồi mới dừng).'},
    'done_time': {
        'en': 'Time limit of {mins} min reached: finished {runs} battles.',
        'vi': 'Hết {mins} phút đã đặt: đã đánh {runs} trận.'},
    'done_story_time': {
        'en': 'Time limit of {mins} min reached: cleared {runs} stages.',
        'vi': 'Hết {mins} phút đã đặt: đã qua {runs} bàn.'},
    'log_started': {
        'en': 'Battle {n}/{total}: pressed Start.',
        'vi': 'Trận {n}/{total}: đã bấm Start.'},
    'log_won': {
        'en': 'Won battle {n}/{total} ({secs} s).',
        'vi': 'Thắng trận {n}/{total} ({secs} giây).'},
    'err_unknown_popup': {
        'en': 'An unknown window covered the screen for over {secs} s (for example a full inventory).',
        'vi': 'Có cửa sổ lạ che màn hình quá {secs} giây (ví dụ túi đồ đầy).'},
    'err_static': {
        'en': 'An unknown screen stayed still for over {secs} s (battle lost or unknown popup?): stopped.',
        'vi': 'Màn hình lạ đứng yên quá {secs} giây (có thể đã thua trận hoặc có popup lạ): dừng.'},
    'err_defeat': {
        'en': 'Battle {n}/{total} ended on Try again without a CLEAR screen: probably lost. Stopped (Try again not pressed).',
        'vi': 'Trận {n}/{total} kết thúc ở màn Try again mà không có màn CLEAR: có thể đã thua. Dừng (không bấm Try again).'},
    'err_battle_timeout': {
        'en': 'A battle took longer than {mins} min: stopped.',
        'vi': 'Trận kéo dài quá {mins} phút: dừng.'},
    'stopped': {'en': 'Stopped on request.', 'vi': 'Đã dừng theo yêu cầu.'},
    'log_quick_off': {
        'en': 'The team screen is in Quick Battling mode: switched it off (lightning button).',
        'vi': 'Màn xếp đội đang ở chế độ Quick Battling: đã tắt (nút sấm sét).'},
    'log_friend_cancel': {
        'en': 'Friend request: pressed Cancel.',
        'vi': 'Mời kết bạn: đã bấm Cancel.'},
    'log_wanted_poster': {'en': 'Wanted Poster: pressed Confirm.', 'vi': 'Wanted Poster: đã bấm Confirm.'},
    'log_ok_popup': {'en': 'Notice: pressed OK.', 'vi': 'Thông báo: đã bấm OK.'},
    'err_inventory_full': {
        'en': 'Inventory is full (Hero / Artifact / Equipment): stopped.',
        'vi': 'Túi đồ đã đầy (Hero / Artifact / Equipment): dừng.'},
    'log_popup_closed': {'en': 'Closed a "Tap to close" popup.', 'vi': 'Đã đóng một popup "Tap to close".'},
    'log_rank_up': {'en': 'Rank Up: dismissed.', 'vi': 'Lên cấp tài khoản: đã đóng.'},
    'err_popup_stuck': {
        'en': 'Tapped many times but the "Tap to close" popups did not go away.',
        'vi': 'Chạm nhiều lần vẫn không đóng được popup "Tap to close".'},
    'err_unknown_screen': {
        'en': 'No known screen for over {secs} s outside a battle: stopped.',
        'vi': 'Quá {secs} giây không nhận ra màn hình nào (ngoài lúc đang đánh): dừng.'},
    'err_unexpected': {'en': 'Error: {err}', 'vi': 'Lỗi: {err}'},
    'log_connection_lost': {
        'en': 'The game lost its connection: tapping the message to reconnect.',
        'vi': 'Game mất kết nối: chạm vào thông báo để kết nối lại.'},
    'log_reconnected': {'en': 'The game reconnected: continuing.', 'vi': 'Game đã kết nối lại: chạy tiếp.'},
    'err_connection': {
        'en': 'The game could not reconnect for over {secs} s: stopped.',
        'vi': 'Game không kết nối lại được sau {secs} giây: dừng.'},
    'log_diag_saved': {
        'en': 'Saved the last {n} screenshots before the error (about 15 s) to {folder}',
        'vi': 'Đã lưu {n} ảnh màn hình ngay trước lỗi (khoảng 15 giây) vào {folder}'},
    'log_pause_requested': {
        'en': 'Pausing at the next safe point (between battles, before pressing a button)...',
        'vi': 'Sẽ tạm dừng ở điểm an toàn kế tiếp (giữa hai trận, trước khi bấm nút)...'},
    'log_paused': {
        'en': 'Paused. You can use the game; bring it back to the stage screen, then press Resume.',
        'vi': 'Đã tạm dừng. Có thể dùng game; đưa game về lại màn bàn đánh rồi bấm Chạy tiếp.'},
    'log_resumed': {'en': 'Resumed.', 'vi': 'Chạy tiếp.'},
    'log_skip_button': {'en': 'Skip (then Confirm).', 'vi': 'Bấm Skip (rồi Confirm).'},
    'log_cutscene': {'en': 'Cutscene: held the screen to skip it.', 'vi': 'Cutscene: đã giữ màn hình để bỏ qua.'},
    'log_skip_tutorial': {'en': 'Tutorial: pressed Skip Tutorial.', 'vi': 'Hướng dẫn: đã bấm Skip Tutorial.'},
    'log_quick_menu_close': {'en': 'Quick Menu: closed.', 'vi': 'Menu nhanh: đã đóng.'},
    'log_clear_portal': {'en': 'Clear Portal: entering.', 'vi': 'Clear Portal: bấm vào cổng.'},
    'log_stop_exploring': {
        'en': 'Clear Portal popup: pressed Stop Exploring.',
        'vi': 'Popup Clear Portal: đã bấm Stop Exploring.'},
    'log_friendly_dir': {'en': 'Friendly Stage: moving {dir}.', 'vi': 'Friendly Stage: đi hướng {dir}.'},
    'log_npc_talk': {'en': 'Friendly Stage: talking to the NPC.', 'vi': 'Friendly Stage: nói chuyện với NPC.'},
    'log_talk_next': {'en': 'Dialogue: tapped to continue.', 'vi': 'Hội thoại: đã chạm để đi tiếp.'},
    'log_new_ally': {'en': 'New ally: pressed Confirm.', 'vi': 'Đồng minh mới: đã bấm Confirm.'},
    'log_wait_minimized': {
        'en': 'Game minimized: waiting until it is restored.',
        'vi': 'Game bị thu nhỏ: chờ mở lại.'},
    'log_story_team_wait': {
        'en': 'Story Team screen: arrange your team and press Start Quest; waiting...',
        'vi': 'Màn Story Team: hãy tự xếp đội hình rồi bấm Start Quest; tool đang chờ...'},
    'log_story_team_resumed': {
        'en': 'Left the Story Team screen: continuing.',
        'vi': 'Đã qua màn Story Team: chạy tiếp.'},
    'log_story_team_full': {
        'en': 'Story Team is full: pressing Start Quest.',
        'vi': 'Story Team đã đủ đội hình: bấm Start Quest.'},
    'log_restored': {'en': 'Game restored: continuing.', 'vi': 'Game đã mở lại: chạy tiếp.'},
    'log_auto_restored': {
        'en': 'The game was minimized: restored it. Do not minimize the game while the tool runs.',
        'vi': 'Game bị thu nhỏ: đã tự mở lại. Đừng thu nhỏ game khi tool đang chạy.'},
    'log_auto_woke': {
        'en': 'The game picture froze: brought the game window up without taking focus.',
        'vi': 'Ảnh chụp game bị đứng: đã tự đưa cửa sổ game lên (không chiếm focus).'},
    'rec_begin': {
        'en': 'Recording to {folder} (capture only, no clicks). Play one battle yourself, then press Stop.',
        'vi': 'Ghi hình vào {folder} (chỉ chụp, không bấm). Tự đánh 1 trận rồi bấm Dừng.'},
    'rec_game_closed': {
        'en': 'The game window was closed: recording stopped.',
        'vi': 'Cửa sổ game đã đóng: dừng ghi hình.'},
    'rec_end': {
        'en': 'Recording stopped: {n} images in {folder}.',
        'vi': 'Đã dừng ghi hình: {n} ảnh trong {folder}.'},
    'err_no_window': {
        'en': 'Epic Seven window (Steam) not found.',
        'vi': 'Không tìm thấy cửa sổ Epic Seven (bản Steam).'},

    'sec_game': {'en': 'Game', 'vi': 'Game'},
    'btn_find': {'en': 'Find again', 'vi': 'Tìm lại'},
    'win_found': {'en': '● Epic Seven · {w}×{h}', 'vi': '● Epic Seven · {w}×{h}'},
    'win_missing': {'en': '● Game not found', 'vi': '● Không tìm thấy game'},
    'msg_enable_adb': {
        'en': 'BlueStacks only picks up this change when it starts.\n\nPress OK, then close BlueStacks (the X at the top '
              'right). Once BlueStacks has closed, the tool turns ADB on. Then open BlueStacks again, open the stage in '
              'Epic Seven and press Find again.',
        'vi': 'BlueStacks chỉ nhận thay đổi này khi mở lại.\n\nBấm OK rồi đóng BlueStacks (nút X ở góc trên bên phải). '
              'BlueStacks đóng hẳn thì tool bật ADB. Sau đó mở lại BlueStacks, vào bàn cần đánh trong Epic Seven rồi '
              'bấm Tìm lại.'},
    'log_adb_enabled': {
        'en': 'ADB is now on in BlueStacks. Open BlueStacks again, open the stage and press Find again. (The old '
              'BlueStacks settings are kept in {path})',
        'vi': 'Đã bật ADB cho BlueStacks. Mở lại BlueStacks, vào bàn cần đánh rồi bấm Tìm lại. (Cài đặt cũ của '
              'BlueStacks được giữ ở {path})'},
    'err_emu_no_game': {
        'en': 'Epic Seven is not open in the emulator ({name}). Open the stage, then try again.',
        'vi': 'Epic Seven chưa mở trong giả lập ({name}). Mở bàn cần đánh rồi bấm lại.'},
    'sec_modes': {'en': 'Modes', 'vi': 'Chế độ'},
    'mode_repeat': {'en': 'Repeat stage', 'vi': 'Lặp một bàn'},
    'mode_story': {'en': 'Story', 'vi': 'Cốt truyện'},
    'lbl_runs': {'en': 'Battles to run', 'vi': 'Số trận cần đánh'},
    'lbl_stages': {'en': 'Stages to clear', 'vi': 'Số bàn cần qua'},
    'lbl_timeout': {'en': 'Max minutes per battle', 'vi': 'Một trận tối đa (phút)'},
    'lbl_max_minutes': {'en': 'Stop after (minutes)', 'vi': 'Dừng sau (phút)'},
    'sec_limits': {'en': 'Limits', 'vi': 'Giới hạn'},
    'opt_buy_energy': {'en': 'Buy Energy with Leif', 'vi': 'Mua năng lượng bằng Leif'},
    'lbl_max_leif': {'en': 'Max Leif', 'vi': 'Leif tối đa'},
    'btn_start': {'en': 'Start', 'vi': 'Bắt đầu'},
    'btn_stop': {'en': 'Stop ({hotkey})', 'vi': 'Dừng ({hotkey})'},
    'btn_stop_plain': {'en': 'Stop', 'vi': 'Dừng'},
    'btn_record': {'en': 'Record', 'vi': 'Ghi hình'},
    'btn_pause': {'en': 'Pause', 'vi': 'Tạm dừng'},
    'btn_resume': {'en': 'Resume', 'vi': 'Chạy tiếp'},
    'card_runs': {'en': 'Battles', 'vi': 'Trận'},
    'card_stages': {'en': 'Stages', 'vi': 'Bàn'},
    'card_leif': {'en': 'Leif used', 'vi': 'Leif đã dùng'},
    'card_time': {'en': 'Time', 'vi': 'Thời gian'},
    'st_idle': {'en': 'Not started', 'vi': 'Chưa chạy'},
    'st_running': {'en': 'Running', 'vi': 'Đang chạy'},
    'st_recording': {'en': 'Recording', 'vi': 'Đang ghi hình'},
    'st_stopping': {'en': 'Stopping...', 'vi': 'Đang dừng...'},
    'st_pausing': {'en': 'Pausing...', 'vi': 'Sắp tạm dừng...'},
    'st_paused': {'en': 'Paused', 'vi': 'Đang tạm dừng'},
    'st_waiting': {'en': 'Waiting', 'vi': 'Đang chờ'},
    'st_waiting_story': {'en': 'Waiting', 'vi': 'Đang chờ'},
    'st_done': {'en': 'Finished', 'vi': 'Đã xong'},
    'st_stopped': {'en': 'Stopped', 'vi': 'Đã dừng'},
    'st_failed': {'en': 'Error - see the log', 'vi': 'Lỗi - xem nhật ký'},
    'eta': {
        'en': '~{per} s per battle · about {left} left',
        'vi': 'Mỗi trận ~{per} giây · còn khoảng {left}'},
    'eta_unlimited': {
        'en': '~{per} s per battle',
        'vi': 'Mỗi trận ~{per} giây'},
    'first_battle': {'en': 'Running the first battle...', 'vi': 'Đang đánh trận đầu tiên...'},
    'prog_game_minimized': {'en': 'The game is minimized.', 'vi': 'Game đang bị thu nhỏ.'},
    'prog_story_team': {'en': 'Arrange your team and press Start Quest.',
                        'vi': 'Hãy tự xếp đội hình rồi bấm Start Quest.'},
    'hint': {
        'en': 'Open the stage (Ready or team screen), then press Start. Make sure your current team is strong enough to clear this stage and the ones after it.',
        'vi': 'Mở bàn cần đánh (màn Ready hoặc màn xếp đội), rồi bấm Bắt đầu. Đảm bảo đội hình đang dùng đủ mạnh để qua bàn này và các bàn sau.'},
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
    'win_minimized': {'en': '● Epic Seven · minimized', 'vi': '● Epic Seven · đang thu nhỏ'},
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
    'opt_auto_always_on': {'en': 'Auto always on', 'vi': 'Luôn bật AUTO'},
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
    'ph_no_limit': {'en': 'no limit', 'vi': 'vô hạn'},
    'stamina_equiv': {'en': '= {n} Energy', 'vi': '= {n} năng lượng'},
    'adv_title': {'en': 'Advanced', 'vi': 'Nâng cao'},
    'tip_sound_turn_off': {'en': 'Turn off sound alerts (run ended, waiting for you)', 'vi': 'Tắt âm báo (chạy xong, đang chờ bạn)'},
    'tip_sound_turn_on': {'en': 'Turn on sound alerts (run ended, waiting for you)', 'vi': 'Bật âm báo (chạy xong, đang chờ bạn)'},
    'tip_unpin': {'en': 'Stop keeping the game window on top', 'vi': 'Bỏ ghim cửa sổ game'},
    'tip_pin': {'en': 'Keep the game window on top', 'vi': 'Ghim cửa sổ game lên trên cùng'},
    'tip_tracker': {'en': 'Show the small bar (while running)', 'vi': 'Thu về thanh theo dõi nhỏ (khi đang chạy)'},
    'tip_tr_expand': {'en': 'Open the full window', 'vi': 'Mở lại cửa sổ đầy đủ'},
    'tip_tr_pause': {'en': 'Pause after this battle', 'vi': 'Tạm dừng sau trận này'},
    'tip_tr_resume': {'en': 'Resume', 'vi': 'Chạy tiếp'},
    'tip_to_light': {'en': 'Switch to the light theme', 'vi': 'Chuyển sang nền sáng'},
    'tip_to_dark': {'en': 'Switch to the dark theme', 'vi': 'Chuyển sang nền tối'},
    'msg_options_help': {
        'en': '• Compact tracker while running: when you press Start, the window shrinks to a small bar with the numbers, '
              'a pause button and the Stop button. It opens again when the run ends.\n\n'
              '• Random tap delay: before each click the tool waits an extra 150–450 ms (typically ~250 ms) and holds '
              'the mouse 60–130 ms (off: no extra wait, holds 100 ms on Steam / 50 ms on emulator).\n\n'
              '• Random tap offset: each click lands at a random spot concentrated near the button centre (up to ±40 px '
              'across, ±10 px up/down on a 960-px-wide screen) instead of always the same pixel.\n\n'
              'The two random options make the clicks look less mechanical. They do not guarantee anything about the game\'s rules.',
        'vi': '• Thanh theo dõi nhỏ khi chạy: khi bấm Bắt đầu, cửa sổ thu lại thành một thanh nhỏ có số liệu, nút tạm dừng và '
              'nút Dừng. Chạy xong, cửa sổ mở lại.\n\n'
              '• Nhịp bấm ngẫu nhiên: trước mỗi lần bấm tool nghỉ thêm 150–450 ms (tập trung quanh ~250 ms) và giữ chuột '
              '60–130 ms (khi tắt: không nghỉ thêm, giữ Steam 100 ms / giả lập 50 ms).\n\n'
              '• Vị trí bấm ngẫu nhiên: mỗi lần bấm rơi vào một điểm ngẫu nhiên tập trung gần tâm nút (lệch tối đa ±40 '
              'điểm ảnh ngang, ±10 dọc trên màn rộng 960) thay vì luôn đúng một điểm.\n\n'
              'Hai tuỳ chọn ngẫu nhiên giúp các lần bấm trông bớt máy móc. Không đảm bảo gì về luật của game.'},
    'msg_modes_help': {
        'en': '• Repeat stage: plays the same stage again until the number of battles is reached.\n\n'
              '• Story: skips Story dialogues and cutscenes and plays through the stages until the number of stages is reached.\n\n'
              '• Battles to run / Stages to clear: blank = no limit.\n\n'
              '• Auto always on: if AUTO is off in a battle, the tool turns it on.',
        'vi': '• Lặp một bàn: đánh lại cùng một bàn cho đủ số trận.\n\n'
              '• Cốt truyện: tự bỏ qua hội thoại và cutscene, rồi tự đánh qua các bàn cho đủ số bàn.\n\n'
              '• Số trận cần đánh / Số bàn cần qua: để trống = không giới hạn.\n\n'
              '• Luôn bật AUTO: nếu AUTO trong trận đang tắt thì tool tự bật.'},
    'msg_limits_help': {
        'en': '• Buy Energy with Leif: when Energy runs out, buys 80 Energy with 1 Leif and goes on. It buys only when '
              'the Leif icon is in the left box and the Skystone icon is in the right box; it selects the Leif box '
              'first. Anything else, or with this option off: presses Cancel and stops. The tool never buys with '
              'Skystone.\n\n'
              '• Max Leif: how many Leif one run may use. Blank: no limit.\n\n'
              '• Stop after (minutes): after this many minutes, finishes the current battle, then stops. Blank: no '
              'limit.\n\n'
              '• Max minutes per battle: a battle longer than this stops the tool.',
        'vi': '• Mua năng lượng bằng Leif: thiếu Energy thì mua 80 Energy bằng 1 Leif rồi đánh tiếp. Chỉ mua khi icon '
              'Leif nằm ô trái và icon Skystone nằm ô phải; tool tự chọn ô Leif trước khi mua. Khác đi, hoặc tắt tuỳ '
              'chọn này: bấm Cancel rồi dừng. Tool không bao giờ mua bằng Skystone.\n\n'
              '• Leif tối đa: số Leif được dùng trong một lượt chạy. Để trống: không giới hạn.\n\n'
              '• Dừng sau (phút): hết số phút này thì đánh xong trận đang dở rồi dừng. Để trống: không giới hạn.\n\n'
              '• Một trận tối đa (phút): trận lâu hơn số phút này thì dừng.'},
    'tab_log': {'en': 'Log', 'vi': 'Nhật ký'},
    'btn_copy_log': {'en': 'Copy', 'vi': 'Sao chép'},
    'btn_clear_log': {'en': 'Clear', 'vi': 'Xoá'},
    'log_copied': {'en': 'Copied', 'vi': 'Đã sao chép'},
    'tab_history': {'en': 'History', 'vi': 'Lịch sử'},
    'col_started': {'en': 'Started', 'vi': 'Bắt đầu'},
    'col_min': {'en': 'Min', 'vi': 'Phút'},
    'col_battles': {'en': 'Battles', 'vi': 'Trận'},
    'col_leif': {'en': 'Leif', 'vi': 'Leif'},
    'col_outcome': {'en': 'Result', 'vi': 'Kết quả'},
    'out_done': {'en': 'Done', 'vi': 'Xong'},
    'out_stopped': {'en': 'Stopped', 'vi': 'Đã dừng'},
    'out_failed': {'en': 'Error', 'vi': 'Lỗi'},
    'hist_totals': {
        'en': '{runs:,} runs · {battles:,} battles won · {leif:,} Leif used',
        'vi': 'Tổng {runs:,} lần chạy · thắng {battles:,} trận · dùng {leif:,} Leif'},
    'hist_pick': {'en': 'Select a row to see why it stopped.', 'vi': 'Chọn một dòng để xem lý do dừng.'},
    'hist_empty': {'en': 'No runs yet. When a run ends, its result shows here.',
                   'vi': 'Chưa có lần chạy nào. Chạy xong, kết quả sẽ hiện ở đây.'},
}

from lang import Lang  # noqa: E402

_lang = Lang(STRINGS, LANGUAGES)
t, set_language, get_language = _lang.t, _lang.set_language, _lang.get_language
