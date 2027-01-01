import os
import sys

_SHARED = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'shared')
if _SHARED not in sys.path:
    sys.path.append(_SHARED)

from emu_source import TEXTS as EMU_TEXTS  # noqa: E402
from history_ui import TEXTS as HISTORY_TEXTS  # noqa: E402

LANGUAGES = {'en': 'English', 'vi': 'Tiếng Việt'}
_lang = 'en'


def set_language(code):
    global _lang
    _lang = code if code in LANGUAGES else 'en'


def get_language():
    return _lang


def t(key, **kw):
    text = STRINGS[key][_lang]
    return text.format(**kw) if kw else text


STRINGS = {
    **EMU_TEXTS,
    **HISTORY_TEXTS,
    'image': {'en': ' Image: {path}', 'vi': ' Ảnh: {path}'},
    'err_need_admin': {
        'en': 'Windows blocks clicks into the game (the game runs as administrator): run the tool as administrator.',
        'vi': 'Windows chặn click vào game (game chạy bằng quyền admin): chạy tool bằng quyền admin.'},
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
        'en': 'Open the Labyrinth Area screen (Select Team) or the team screen (Start) first.',
        'vi': 'Hãy mở màn chọn Khu của Labyrinth (nút Select Team) hoặc màn xếp đội (nút Start) trước.'},
    'err_unknown_popup': {
        'en': 'An unknown popup did not close: stopped.',
        'vi': 'Popup lạ không đóng: dừng.'},
    'err_static': {
        'en': 'The screen stayed still for over {secs} s with nothing the tool knows how to do: stopped.',
        'vi': 'Màn hình đứng yên quá {secs} giây mà tool không biết làm gì tiếp: dừng.'},
    'err_target_moving': {
        'en': '{what} kept moving or vanishing before each tap for over {secs} s: stopped.',
        'vi': '{what} cứ dịch chỗ hoặc biến mất trước mỗi cú bấm quá {secs} giây: dừng.'},
    'err_junction_unsettled': {
        'en': 'The direction buttons kept changing for over {secs} s: stopped.',
        'vi': 'Các nút hướng cứ thay đổi quá {secs} giây: dừng.'},
    'err_camp_no_talk': {
        'en': 'The camp screen showed no one to talk to for over {secs} s: stopped.',
        'vi': 'Màn cắm trại không còn ai để nói chuyện quá {secs} giây: dừng.'},
    'err_assign_timeout': {
        'en': 'The team was not set within {secs} s: stopped.',
        'vi': 'Quá {secs} giây mà đội vẫn chưa được xếp: dừng.'},
    'err_battle_timeout': {
        'en': 'A battle took longer than {mins} min (lost, or AUTO off?): stopped.',
        'vi': 'Trận kéo dài quá {mins} phút (thua, hoặc chưa bật AUTO?): dừng.'},
    'err_unknown_screen': {
        'en': 'No known screen for over {secs} s outside a battle: stopped.',
        'vi': 'Quá {secs} giây không nhận ra màn hình nào (ngoài lúc đang đánh): dừng.'},
    'err_no_exit': {
        'en': 'Could not find the starting waypoint on the map (hidden or covered): stopped. Walk to a Clear Portal '
              'yourself.',
        'vi': 'Không thấy Waypoint cổng đầu trên bản đồ (bị che hoặc khuất): dừng. Hãy tự đi tới Clear Portal.'},
    'log_no_good_topic': {
        'en': 'No topic raises all 3 heroes\' morale: back, talking to another hero.',
        'vi': 'Không có chủ đề tăng morale cả 3 nhân vật: quay lại, nói chuyện với nhân vật khác.'},
    'log_camp_leave': {
        'en': 'No hero left with a topic that raises all 3 morale: leaving the camp.',
        'vi': 'Không còn nhân vật nào có chủ đề tăng morale cả 3: rời trại.'},
    'err_popup_stuck': {
        'en': 'Tapped many times but the "Tap to close" popups did not go away.',
        'vi': 'Chạm nhiều lần vẫn không đóng được popup "Tap to close".'},
    'err_unexpected': {'en': 'Error: {err}', 'vi': 'Lỗi: {err}'},
    'err_connection': {
        'en': 'The game could not reconnect: stopped.',
        'vi': 'Game không kết nối lại được: dừng.'},
    'stopped': {'en': 'Stopped on request.', 'vi': 'Đã dừng theo yêu cầu.'},
    'log_battle_lost': {'en': 'Lost battle #{n} ({secs} s).', 'vi': 'Thua trận #{n} ({secs} giây).'},
    'log_retry': {
        'en': 'Battle lost: pressed Retry (free), now moving to the exit.',
        'vi': 'Thua trận: đã bấm Retry (miễn phí), giờ dịch chuyển ra cổng.'},
    'err_retry_not_free': {
        'en': 'Battle lost and Retry is not free: stopped (nothing pressed).',
        'vi': 'Thua trận mà Retry không miễn phí: dừng (không bấm gì).'},
    'log_wait_entry': {'en': 'Pressed Start. Waiting for the labyrinth to load.',
                       'vi': 'Đã bấm Start. Đang chờ mê cung tải xong.'},
    'log_entered': {'en': 'The labyrinth has loaded.', 'vi': 'Mê cung đã tải xong.'},
    'log_battle': {'en': 'Battle #{n}...', 'vi': 'Trận #{n}...'},
    'log_battle_won': {'en': 'Won battle #{n} ({secs} s).', 'vi': 'Thắng trận #{n} ({secs} giây).'},
    'log_morale': {'en': 'Morale: {morale}.', 'vi': 'Morale: {morale}.'},
    'log_open_map': {'en': 'Opening the map to move to the exit.', 'vi': 'Mở bản đồ để dịch chuyển tới cửa ra.'},
    'log_waypoint': {'en': 'Moving to the exit (3 Morale).', 'vi': 'Dịch chuyển tới cửa ra (tốn 3 Morale).'},
    'log_pin_no_popup': {
        'en': 'No Waypoint popup after tapping the exit pin: looking for the Clear Portal here.',
        'vi': 'Bấm cột mốc cửa ra mà không hiện popup Waypoint: tìm Clear Portal ngay tại đây.'},
    'log_portal': {'en': 'Clear Portal: Stop Exploring.', 'vi': 'Clear Portal: bấm Stop Exploring.'},
    'log_cleared': {'en': 'Left the labyrinth (CLEAR).', 'vi': 'Đã ra khỏi mê cung (CLEAR).'},
    'done_exit': {
        'en': 'Done: left the labyrinth after {battles} battles (morale {morale}).',
        'vi': 'Xong: đã ra khỏi mê cung sau {battles} trận (morale {morale}).'},
    'log_camp': {'en': 'Camping (once per exploration).', 'vi': 'Cắm trại (một lần mỗi lượt).'},
    'log_tent_unavailable': {
        'en': 'Camping is not available here: trying again at the next stop.',
        'vi': 'Không cắm trại được ở đây: thử lại ở chỗ dừng kế.'},
    'log_popup_cancel': {'en': 'Popup "{kind}" not needed now: pressed Cancel.',
                         'vi': 'Popup "{kind}" không cần lúc này: bấm Cancel.'},
    'log_object': {'en': 'Tapping {what}.', 'vi': 'Bấm vào {what}.'},
    'log_auto_off': {
        'en': 'Turned Auto off: the tool moves the party itself.',
        'vi': 'Tắt Auto: tool tự điều khiển nhóm di chuyển.'},
    'err_team_again': {
        'en': 'Back on the team screen after entering: stopped (Start not pressed again, it would use another run).',
        'vi': 'Đã vào mê cung mà lại về màn xếp đội: dừng (không bấm Start lần nữa, sẽ tốn thêm một lượt).'},
    'log_auto_on': {'en': 'Auto was off: turned it on.', 'vi': 'Auto đang tắt: đã bật.'},
    'log_npc_no_new_talk': {
        'en': 'Tapped {what} {n} times and no talk opened: going on (maybe already talked in an earlier run).',
        'vi': 'Bấm {what} {n} lần mà không mở hội thoại: đi tiếp (có thể đã nói chuyện ở lượt trước).'},
    'obj_lbl_portal': {'en': 'the Clear Portal', 'vi': 'Clear Portal'},
    'what_minimap': {'en': 'the minimap', 'vi': 'minimap'},
    'what_topic': {'en': 'the first topic', 'vi': 'chủ đề đầu tiên'},
    'log_connection_lost': {
        'en': 'The game lost its connection: tapping the message to reconnect.',
        'vi': 'Game mất kết nối: chạm vào thông báo để kết nối lại.'},
    'log_reconnected': {'en': 'The game reconnected: continuing.', 'vi': 'Game đã kết nối lại: chạy tiếp.'},
    'log_diag_saved': {
        'en': 'Saved the last {n} screenshots before the error (about 15 s) to {folder}',
        'vi': 'Đã lưu {n} ảnh màn hình ngay trước lỗi (khoảng 15 giây) vào {folder}'},
    'log_pause_requested': {
        'en': 'Pausing at the next junction...',
        'vi': 'Sẽ tạm dừng ở ngã rẽ kế tiếp...'},
    'log_paused': {
        'en': 'Paused. You can use the game; bring it back to a junction in the labyrinth, then press Resume.',
        'vi': 'Đã tạm dừng. Có thể dùng game; đưa game về một ngã rẽ trong mê cung rồi bấm Chạy tiếp.'},
    'log_resumed': {'en': 'Resumed.', 'vi': 'Chạy tiếp.'},
    'log_skip_button': {'en': 'Skip (then Confirm).', 'vi': 'Bấm Skip (rồi Confirm).'},
    'log_wait_minimized': {
        'en': 'Game minimized: waiting until it is restored.',
        'vi': 'Game bị thu nhỏ: chờ mở lại.'},
    'log_restored': {'en': 'Game restored: continuing.', 'vi': 'Game đã mở lại: chạy tiếp.'},
    'log_auto_restored': {
        'en': 'The game was minimized: restored it. Do not minimize the game while the tool runs.',
        'vi': 'Game bị thu nhỏ: đã tự mở lại. Đừng thu nhỏ game khi tool đang chạy.'},
    'log_auto_woke': {
        'en': 'The game picture froze: brought the game window up without taking focus.',
        'vi': 'Ảnh chụp game bị đứng: đã tự đưa cửa sổ game lên (không chiếm focus).'},
    'rec_begin': {
        'en': 'Recording to {folder} (capture only, no clicks). Play yourself, then press Stop.',
        'vi': 'Ghi hình vào {folder} (chỉ chụp, không bấm). Tự chơi rồi bấm Dừng.'},
    'rec_game_closed': {
        'en': 'The game window was closed: recording stopped.',
        'vi': 'Cửa sổ game đã đóng: dừng ghi hình.'},
    'rec_end': {
        'en': 'Recording stopped: {n} images in {folder}.',
        'vi': 'Đã dừng ghi hình: {n} ảnh trong {folder}.'},
    'err_no_window': {
        'en': 'Epic Seven window (Steam) not found.',
        'vi': 'Không tìm thấy cửa sổ Epic Seven (bản Steam).'},
    'log_set_team': {
        'en': 'Auto Assign popup: set your team yourself. The tool waits.',
        'vi': 'Popup Auto Assign: hãy tự xếp đội. Tool đang chờ.'},
    'log_skip_tutorial': {'en': 'Tutorial: pressed Skip Tutorial.', 'vi': 'Hướng dẫn: đã bấm Skip Tutorial.'},
    'log_talk_npc': {
        'en': 'Talking to the character here (tapped the "…" bubble).',
        'vi': 'Nói chuyện với nhân vật ở đây (đã bấm bong bóng "…").'},
    'log_route_step': {'en': 'Route step {n}/{total}: going {dir}.', 'vi': 'Bước {n}/{total} của tuyến: đi hướng {dir}.'},
    'err_route_unexpected': {
        'en': 'This junction shows {dirs}, but the route expects {expected}: stopped.',
        'vi': 'Ngã rẽ này có hướng {dirs}, nhưng tuyến cần {expected}: dừng.'},
    'log_explore_step': {'en': 'Going {dir} · {n}/{total} tiles explored.', 'vi': 'Đi hướng {dir} · đã khám phá {n}/{total} ô.'},
    'log_teleport': {'en': 'Moving to another Waypoint (3 Morale).', 'vi': 'Dịch chuyển tới Waypoint khác (tốn 3 Morale).'},
    'log_no_waypoint_yet': {
        'en': 'No Waypoint reached yet to leave by: exploring on until the next lost battle.',
        'vi': 'Chưa tới Waypoint nào để ra: đi tiếp đến khi thua trận nữa.'},
    'log_enter_again': {
        'en': 'Left after a lost battle with {walked}/{total} tiles explored: entry #{n}.',
        'vi': 'Đã ra sau khi thua, khám phá được {walked}/{total} ô: vào lại lần {n}.'},
    'done_explored': {
        'en': 'Done: Explore Rate {rate}% after {battles} battles and {entries} entries.',
        'vi': 'Xong: Explore Rate {rate}% sau {battles} trận, {entries} lần vào.'},
    'done_partly': {
        'en': 'Explored everything within reach: Explore Rate {rate}%, {left} tiles left, {doors} locked doors.',
        'vi': 'Đã khám phá hết chỗ tới được: Explore Rate {rate}%, còn {left} ô, {doors} cửa khoá.'},
    'done_no_progress': {
        'en': 'Lost {n} entries in a row without a new tile: stopped with {left} tiles left. Use a stronger team.',
        'vi': 'Thua {n} lần vào liên tiếp mà không thêm ô mới: dừng, còn {left} ô. Hãy dùng đội mạnh hơn.'},
    'err_left_early': {
        'en': 'Back on the Area screen without the tool leaving: stopped.',
        'vi': 'Đã về màn chọn Khu mà không phải do tool đi ra: dừng.'},
    'err_map_changed': {
        'en': 'The corridors on the map differ from the ones the tool knows: stopped.',
        'vi': 'Đường trên bản đồ khác với bản đồ mẫu của tool: dừng.'},
    'err_map_lost': {
        'en': 'Could not find the team on the map several times in a row: stopped.',
        'vi': 'Nhiều lần liên tiếp không tìm thấy vị trí đội trên bản đồ: dừng.'},
    'err_progress_lost': {
        'en': '{n} explored tiles are unexplored again after leaving: stopped, leaving seems to lose them.',
        'vi': '{n} ô đã khám phá lại thành chưa khám phá sau khi ra: dừng, có vẻ ra ngoài thì mất tiến độ.'},
    'err_no_portal': {
        'en': 'Could not reach a Clear Portal to leave by: stopped. Walk to a Clear Portal yourself.',
        'vi': 'Không tới được Clear Portal nào để ra: dừng. Hãy tự đi tới Clear Portal.'},
    'log_leave_paid': {
        'en': 'Lost again and Retry is not free: pressed Leave (Retry not pressed).',
        'vi': 'Thua lần nữa mà Retry không còn miễn phí: bấm Leave (không bấm Retry).'},
    'done_lost_left': {
        'en': 'Lost a battle: used the free Retry, then left through the Clear Portal. Area 1 is not cleared.',
        'vi': 'Thua một trận: đã dùng Retry miễn phí rồi ra bằng Clear Portal. Khu 1 chưa xong.'},
    'done_lost_twice': {
        'en': 'Lost twice: pressed Leave and left the Labyrinth. Area 1 is not cleared.',
        'vi': 'Thua hai lần: đã bấm Leave và rời mê cung. Khu 1 chưa xong.'},
    'log_leave_no_free_retry': {
        'en': 'Lost and Retry is not free: pressed Leave (Retry not pressed).',
        'vi': 'Thua mà Retry không miễn phí: bấm Leave (không bấm Retry).'},
    'done_lost_no_free_retry': {
        'en': 'Lost a battle and Retry was not free: pressed Leave and left the Labyrinth. Area 1 is not cleared.',
        'vi': 'Thua một trận mà Retry không miễn phí: đã bấm Leave và rời mê cung. Khu 1 chưa xong.'},
    'err_route_not_finished': {
        'en': 'Back on the Area screen before the route was finished: Area 1 may not be cleared.',
        'vi': 'Đã về màn chọn Khu khi chưa đi hết tuyến: Khu 1 có thể chưa xong.'},
    'err_emu_unsupported': {
        'en': 'This step does not work on an emulator yet: stopped.',
        'vi': 'Bước này chưa chạy được trên giả lập: dừng.'},

    'adv_title': {'en': 'Advanced', 'vi': 'Nâng cao'},
    'st_ready': {'en': 'Ready to verify', 'vi': 'Sẵn sàng kiểm tra'},
    'tip_sound_turn_on': {'en': 'Turn on sound alerts', 'vi': 'Bật âm báo'},
    'tip_sound_turn_off': {'en': 'Turn off sound alerts', 'vi': 'Tắt âm báo'},
    'tip_pin': {'en': 'Keep the game window on top', 'vi': 'Ghim cửa sổ game lên trên cùng'},
    'tip_unpin': {'en': 'Stop keeping the game window on top', 'vi': 'Bỏ ghim cửa sổ game'},
    'tip_tracker': {'en': 'Show the small bar while running', 'vi': 'Thu về thanh theo dõi nhỏ khi đang chạy'},
    'tip_to_light': {'en': 'Switch to the light theme', 'vi': 'Chuyển sang nền sáng'},
    'tip_to_dark': {'en': 'Switch to the dark theme', 'vi': 'Chuyển sang nền tối'},
    'tip_expand': {'en': 'Open the full window', 'vi': 'Mở lại cửa sổ đầy đủ'},
    'tip_pause': {'en': 'Pause at the next safe point', 'vi': 'Tạm dừng ở điểm an toàn kế tiếp'},
    'tip_resume': {'en': 'Resume', 'vi': 'Chạy tiếp'},
    'reason_hub_busy': {'en': '{name} is already controlling the game.', 'vi': '{name} đang điều khiển game.'},
    'reason_hub_pending': {'en': 'Waiting for Arkysuite.', 'vi': 'Đang chờ Arkysuite.'},
    'reason_size': {'en': 'Choose a 16:9 game size.', 'vi': 'Chọn kích thước game tỉ lệ 16:9.'},
    'reason_minimized': {'en': 'Restore the game window first.', 'vi': 'Mở lại cửa sổ game đang thu nhỏ.'},
    'reason_rec': {'en': 'Stop recording before starting.', 'vi': 'Dừng ghi hình trước khi bắt đầu.'},
    'sec_game': {'en': 'Game', 'vi': 'Game'},
    'btn_find': {'en': 'Find again', 'vi': 'Tìm lại'},
    'win_found': {'en': '● Epic Seven · {w}×{h}', 'vi': '● Epic Seven · {w}×{h}'},
    'win_missing': {'en': '● Game not found', 'vi': '● Không tìm thấy game'},
    'sec_explore': {'en': 'Exploration', 'vi': 'Khám phá'},
    'wip_label': {'en': 'Work in progress', 'vi': 'Đang phát triển'},
    'route_scope': {'en': 'Tirel Castle in Chaos · Area 1 (Hall of Silence)',
                    'vi': 'Tirel Castle in Chaos · Area 1 (Hall of Silence)'},
    'mode_route': {'en': 'Fixed route', 'vi': 'Tuyến định sẵn'},
    'mode_explore': {'en': 'Explore 100%', 'vi': 'Khám phá 100%'},
    'hint_open_labyrinth': {'en': 'Open Area 1 of Tirel Castle in Chaos in the game (Select Team).',
                            'vi': 'Mở Khu 1 của Tirel Castle in Chaos trong game (màn có nút Select Team).'},
    'err_labyrinth_unverified': {
        'en': 'Could not verify {expected}. Open its Area or team screen in the game, then try again.',
        'vi': 'Không xác minh được {expected}. Mở màn chọn Khu hoặc Xếp đội của mê cung đó rồi thử lại.'},
    'err_entry_screen_changed': {
        'en': 'The game screen changed before the click. No input was sent. Reopen the Area or team screen.',
        'vi': 'Màn hình game đã đổi trước khi bấm. Tool chưa bấm gì. Hãy mở lại màn chọn Khu hoặc Xếp đội.'},
    'err_team_entry_timeout': {
        'en': 'Pressed Start, but the labyrinth did not load: stopped. One entry may have been used, check the game.',
        'vi': 'Đã bấm Start nhưng mê cung không tải xong: dừng. Có thể đã tốn một lượt vào, hãy xem lại trong game.'},
    'err_labyrinth_mismatch': {
        'en': 'The game shows {actual}, not {expected}. Open the selected Labyrinth, then try again.',
        'vi': 'Game đang mở {actual}, không phải {expected}. Mở đúng mê cung đã chọn rồi thử lại.'},
    'lbl_timeout': {'en': 'Max minutes per battle', 'vi': 'Một trận tối đa (phút)'},
    'opt_camp': {'en': 'Camp once when Morale ≤', 'vi': 'Cắm trại một lần khi Morale ≤'},
    'title_explore_help': {'en': 'Exploration', 'vi': 'Khám phá'},
    'msg_explore_help': {
        'en': '• For now only Tirel Castle in Chaos, Area 1 (Hall of Silence), on Steam or BlueStacks.\n'
              '• In the maze the tool turns Auto on and lets the game walk.\n'
              '• Fixed route: clears the Area along a fixed route. A junction that does not match the route stops the '
              'tool.\n'
              '• Explore 100%: reads the big map, walks to the unexplored tiles and uses Waypoints (3 Morale). After a '
              'lost battle it leaves, enters again and goes on, with no limit on entries. It stops at 100%, when nothing '
              'more can be reached, or after 3 entries in a row without a new tile.\n'
              '• Battles run on Auto. A battle longer than the time limit stops the tool. Story scenes are skipped.\n'
              '• Camp once when Morale ≤: camps once when Morale is at this value or lower. Only topics that raise all '
              '3 heroes\' Morale (3 up arrows) are chosen.\n\n'
              '• First lost battle: the tool presses Retry only while it shows Free, then leaves through the Clear '
              'Portal. If Retry is not free, or on a second lost battle, the tool never presses Retry; it presses '
              'Leave.\n'
              '• An unknown popup: the tool taps nothing, and stops if the popup does not close.',
        'vi': '• Hiện chỉ làm Tirel Castle in Chaos, Khu 1 (Hall of Silence), trên Steam hoặc BlueStacks.\n'
              '• Trong mê cung tool bật Auto để game tự đi.\n'
              '• Tuyến định sẵn: đi theo một tuyến cố định để xong Khu. Ngã rẽ không khớp tuyến thì tool dừng.\n'
              '• Khám phá 100%: đọc bản đồ lớn, đi tới các ô chưa khám phá và dùng Waypoint (tốn 3 Morale). Thua trận '
              'thì ra, vào lại rồi đi tiếp, không giới hạn số lần vào. Tool dừng khi đủ 100%, khi không còn chỗ nào tới '
              'được, hoặc sau 3 lần vào liên tiếp không thêm ô mới.\n'
              '• Trận đánh để Auto. Trận quá thời gian tối đa thì tool dừng. Cảnh truyện được bỏ qua.\n'
              '• Cắm trại một lần khi Morale ≤: cắm trại một lần khi Morale bằng hoặc thấp hơn số này. Chỉ chọn chủ đề '
              'tăng Morale cả 3 nhân vật (3 mũi tên lên).\n\n'
              '• Thua trận đầu: tool chỉ bấm Retry khi nút ghi Free, rồi ra bằng Clear Portal. Retry không miễn phí, '
              'hoặc thua trận thứ hai: tool không bao giờ bấm Retry mà bấm Leave.\n'
              '• Gặp popup lạ: tool không bấm gì, và dừng nếu popup không đóng.'},
    'btn_start': {'en': 'Start', 'vi': 'Bắt đầu'},
    'btn_stop': {'en': 'Stop ({hotkey})', 'vi': 'Dừng ({hotkey})'},
    'btn_stop_only': {'en': 'Stop', 'vi': 'Dừng'},
    'err_wait_hub': {'en': 'Waiting for Arkysuite.', 'vi': 'Đang chờ Arkysuite.'},
    'err_other_tool': {'en': '{name} is already controlling the game.', 'vi': '{name} đang điều khiển game.'},
    'hotkey_taken': {
        'en': 'this key is already used by another program or Arkysuite tool',
        'vi': 'phím này đang được chương trình hoặc tool Arkysuite khác dùng'},
    'btn_pause': {'en': 'Pause', 'vi': 'Tạm dừng'},
    'btn_resume': {'en': 'Resume', 'vi': 'Chạy tiếp'},
    'card_battles': {'en': 'Battles', 'vi': 'Trận'},
    'card_morale': {'en': 'Morale', 'vi': 'Morale'},
    'card_time': {'en': 'Time', 'vi': 'Thời gian'},
    'st_idle': {'en': 'Not ready', 'vi': 'Chưa sẵn sàng'},
    'st_running': {'en': 'Running', 'vi': 'Đang chạy'},
    'st_recording': {'en': 'Recording', 'vi': 'Đang ghi hình'},
    'st_stopping': {'en': 'Stopping...', 'vi': 'Đang dừng...'},
    'st_pausing': {'en': 'Pausing...', 'vi': 'Sắp tạm dừng...'},
    'st_paused': {'en': 'Paused', 'vi': 'Tạm dừng'},
    'st_waiting': {'en': 'Waiting: game minimized', 'vi': 'Chờ: game đang thu nhỏ'},
    'st_done': {'en': 'Done', 'vi': 'Xong'},
    'st_stopped': {'en': 'Stopped', 'vi': 'Đã dừng'},
    'st_failed': {'en': 'Error - see the log', 'vi': 'Lỗi - xem nhật ký'},
    'exploring': {'en': 'Exploring · {steps} moves', 'vi': 'Đang khám phá · {steps} bước'},
    'exploring_tiles': {'en': 'Explored {walked}/{total} tiles · entry {n}', 'vi': 'Đã khám phá {walked}/{total} ô · lần vào {n}'},
    'exiting': {'en': 'Heading for the exit...', 'vi': 'Đang đi ra cổng...'},
    'hint': {
        'en': 'Open Tirel Castle in Chaos, Area 1 in the game and leave it on Select Team, then press Start. The tool '
              'turns Auto on in the maze.',
        'vi': 'Mở Tirel Castle in Chaos, Khu 1 trong game và để ở màn có nút Select Team, rồi bấm Bắt đầu. Tool sẽ bật '
              'Auto trong mê cung.'},
    'err_hotkey': {
        'en': 'Could not register the stop key {key}: {err}',
        'vi': 'Không đăng ký được phím dừng {key}: {err}'},
    'title_running': {'en': 'Running', 'vi': 'Đang chạy'},
    'ask_close': {'en': 'The tool is running. Stop and close?', 'vi': 'Tool đang chạy. Dừng và đóng?'},
    'title_error': {'en': 'Error', 'vi': 'Lỗi'},
    'err_details': {'en': 'Details: logs\\app_error.log', 'vi': 'Chi tiết: logs\\app_error.log'},
    'win_minimized': {'en': '● Epic Seven · minimized', 'vi': '● Epic Seven · đang thu nhỏ'},
    'pin_game': {'en': 'Keep game on top', 'vi': 'Ghim game lên trên cùng'},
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
    'msg_options_help': {
        'en': '• Compact tracker while running: when you press Start, the window shrinks to a small bar with the numbers, '
              'a pause button and the Stop button. It opens again when the run ends.\n\n'
              '• Random tap delay: before each tap the tool waits an extra 150–450 ms (typically ~250 ms) and holds '
              'the mouse 60–130 ms (off: no extra wait, holds 100 ms on Steam / 50 ms on emulator).\n\n'
              '• Random tap offset: each tap lands at a random spot concentrated near the button centre instead of '
              'always the same pixel.\n\n'
              'The two random options make the taps look less mechanical. They do not guarantee anything about the game\'s rules.',
        'vi': '• Thanh theo dõi nhỏ khi chạy: khi bấm Bắt đầu, cửa sổ thu lại thành một thanh nhỏ có số liệu, nút tạm dừng và '
              'nút Dừng. Chạy xong, cửa sổ mở lại.\n\n'
              '• Nhịp bấm ngẫu nhiên: trước mỗi lần bấm tool nghỉ thêm 150–450 ms (tập trung quanh ~250 ms) và giữ chuột '
              '60–130 ms (khi tắt: không nghỉ thêm, giữ Steam 100 ms / giả lập 50 ms).\n\n'
              '• Vị trí bấm ngẫu nhiên: mỗi lần bấm rơi vào một điểm ngẫu nhiên tập trung gần tâm nút thay vì luôn đúng '
              'một điểm.\n\n'
              'Hai tuỳ chọn ngẫu nhiên giúp các lần bấm trông bớt máy móc. Không đảm bảo gì về luật của game.'},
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
    'tab_log': {'en': 'Log', 'vi': 'Nhật ký'},
    'btn_copy_log': {'en': 'Copy', 'vi': 'Sao chép'},
    'btn_clear_log': {'en': 'Clear', 'vi': 'Xóa'},
    'log_copied': {'en': 'Copied', 'vi': 'Đã sao chép'},
    'tab_history': {'en': 'History', 'vi': 'Lịch sử'},
    'col_started': {'en': 'Started', 'vi': 'Bắt đầu'},
    'col_min': {'en': 'Min', 'vi': 'Phút'},
    'col_battles': {'en': 'Battles', 'vi': 'Trận'},
    'col_morale': {'en': 'Morale', 'vi': 'Morale'},
    'col_outcome': {'en': 'Result', 'vi': 'Kết quả'},
    'out_done': {'en': 'Done', 'vi': 'Xong'},
    'out_stopped': {'en': 'Stopped', 'vi': 'Đã dừng'},
    'out_failed': {'en': 'Error', 'vi': 'Lỗi'},
    'hist_totals': {
        'en': '{runs:,} runs · {battles:,} battles won',
        'vi': 'Tổng {runs:,} lần chạy · thắng {battles:,} trận'},
    'hist_pick': {'en': 'Select a row to see why it stopped.', 'vi': 'Chọn một dòng để xem lý do dừng.'},
    'hist_empty': {'en': 'No runs yet.', 'vi': 'Chưa có lần chạy nào.'},
}
