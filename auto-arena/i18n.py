from emu_source import TEXTS as EMU_TEXTS
from history_ui import TEXTS as HISTORY_TEXTS

SHARED = {
    **EMU_TEXTS,
    **HISTORY_TEXTS,
    'btn_find': {'en': 'Find again', 'vi': 'Tìm lại'},
    'win_found': {'en': '● Epic Seven · {w}×{h}', 'vi': '● Epic Seven · {w}×{h}'},
    'win_missing': {'en': '● Game not found', 'vi': '● Không tìm thấy game'},
    'win_minimized': {'en': '● Epic Seven · minimized', 'vi': '● Epic Seven · đang thu nhỏ'},
    'auto_restore': {'en': 'Restore game when minimized or covered', 'vi': 'Tự mở lại game khi thu nhỏ hoặc bị che'},
    'title_error': {'en': 'Error', 'vi': 'Lỗi'},
}

TEXT = {
    'Game': 'Game',
    'Mode': 'Chế độ',
    'NPC': 'NPC',
    'Players': 'Người chơi',
    'Opponent slots': 'Ô đối thủ',
    'Options': 'Tuỳ chọn',
    'Limits': 'Giới hạn',
    'Quick Battle': 'Đánh nhanh',
    'Buy flags': 'Mua cờ',
    'Max flags': 'Cờ tối đa',
    'Up to {n} Skystone': 'Tối đa {n} Skystone',
    'Refresh with Gold': 'Refresh bằng Gold',
    'Max refreshes': 'Làm mới tối đa',
    'from {n} Gold': 'từ {n} Gold',
    'Opponent filter': 'Lọc đối thủ',
    'Pick': 'Chọn',
    'Avoid': 'Né',
    'Match at least: {n}': 'Khớp ít nhất: {n}',
    'Keep win streak': 'Giữ chuỗi thắng',
    'Clear all': 'Xoá hết',
    'Pick hero': 'Chọn hero',
    'Loading hero data…': 'Đang tải dữ liệu hero…',
    'Could not download hero data.': 'Không tải được dữ liệu hero.',
    'Retry': 'Thử lại',
    'Missing icon for selected hero(es): {names}. Download hero data first.':
        'Thiếu icon của hero đã chọn: {names}. Hãy tải dữ liệu hero trước.',
    'Refreshed with Gold ({gold} Gold).': 'Đã làm mới bằng Gold ({gold} Gold).',
    'Unverified opponent hero portraits': 'Không xác nhận được chân dung hero đối thủ',
    'Max battles': 'Số trận tối đa',
    'Stop after (minutes)': 'Dừng sau (phút)',
    'no limit': 'vô hạn',
    'Stop after losing (battles)': 'Dừng sau khi thua (trận)',
    'Start': 'Bắt đầu',
    'Stop': 'Dừng',
    'Stop ({hotkey})': 'Dừng ({hotkey})',
    'Advanced': 'Nâng cao',
    'Stop hotkey': 'Phím tắt dừng',
    'Press keys... (Esc: cancel)': 'Nhấn phím... (Esc: huỷ)',
    'Stop hotkey changed to {hotkey}.': 'Đã đổi phím tắt dừng thành {hotkey}.',
    'Unsupported key.': 'Phím này không được hỗ trợ.',
    'Use F1-F24, Scroll Lock, or add Ctrl/Alt to {hotkey}.': 'Hãy dùng F1-F24, Scroll Lock hoặc thêm Ctrl/Alt cho {hotkey}.',
    '{hotkey} is already used by another program.': 'Phím {hotkey} đang được chương trình khác dùng.',
    'Ready': 'Sẵn sàng',
    'Running': 'Đang chạy',
    'Done': 'Xong',
    'Error': 'Lỗi',
    'Finished': 'Hoàn thành',
    'Battles': 'Trận',
    'Wins': 'Thắng',
    'Losses': 'Thua',
    'Time': 'Thời gian',
    'Log': 'Nhật ký',
    'History': 'Lịch sử',
    'Copy log': 'Sao chép nhật ký',
    'Clear': 'Xoá',
    'Copied': 'Đã sao chép',
    'Started': 'Bắt đầu',
    'Min': 'Phút',
    'Result': 'Kết quả',
    'No runs yet.': 'Chưa có lượt chạy nào.',
    'Press Start; run actions will appear here.': 'Bấm Bắt đầu; các bước chạy sẽ hiện ở đây.',
    'Turn off sound': 'Tắt âm thanh',
    'Turn on sound': 'Bật âm thanh',
    'Pin game is not available in Auto Arena yet': 'Chưa hỗ trợ ghim cửa sổ game ở Auto Arena',
    'Compact tracker is not available in Auto Arena yet': 'Chưa hỗ trợ khung thu gọn ở Auto Arena',
    'Switch to light theme': 'Chuyển sang giao diện sáng',
    'Switch to dark theme': 'Chuyển sang giao diện tối',
    'Total: {runs} runs · {battles} battles · {wins} wins · {losses} losses':
        'Tổng: {runs} lượt · {battles} trận · {wins} thắng · {losses} thua',
    'Open NPC Challenge in the game, then press Start.': 'Mở tab NPC Challenge trong game, rồi bấm Bắt đầu.',
    'Open Opponents in the game, then press Start.': 'Mở tab Opponents trong game, rồi bấm Bắt đầu.',
    'Select at least one opponent slot.': 'Chọn ít nhất một ô đối thủ.',
    'Enter valid limits.': 'Nhập giới hạn hợp lệ.',
    'Could not save settings.': 'Không lưu được cài đặt.',
    'Another tool is running.': 'Một công cụ khác đang chạy.',
    'Looking for game…': 'Đang tìm game…',
    'Fighting in Arena…': 'Đang đánh Arena…',
    'No opponent to fight. Waiting for the free refresh…': 'Không còn đối thủ để đánh. Đang chờ làm mới miễn phí…',
    'Game not found or unavailable.': 'Không tìm thấy hoặc không thể dùng cửa sổ game.',
    'NPC mode started.': 'Đã bắt đầu chế độ NPC.',
    'Players mode started.': 'Đã bắt đầu chế độ Người chơi.',
    'Stopped': 'Đã dừng',
    'Battle limit reached': 'Đã đủ số trận',
    'Time limit reached': 'Đã hết thời gian',
    'Loss limit reached': 'Đã đủ số trận thua liên tiếp',
    'Out of flags': 'Đã hết cờ',
    'Out of Quick Match chances': 'Đã hết lượt Đánh nhanh',
    'No eligible opponent left (refresh is not free)': 'Không còn đối thủ phù hợp (hết lượt làm mới)',
    'Could not verify the purchase': 'Chưa xác minh được giao dịch',
    'The last purchase was tapped but not verified, so it is not counted: {price} {currency}.':
        'Giao dịch cuối đã bấm nhưng chưa xác minh được nên chưa tính vào tổng: {price} {currency}.',
    'The game screen could not be verified': 'Chưa xác minh được màn hình game',
    'Could not capture the game': 'Không chụp được màn hình game',
    'The emulator screen is too small. In the emulator settings, choose at least 960 × 540.':
        'Màn hình giả lập quá nhỏ. Trong cài đặt giả lập, chọn độ phân giải từ 960 × 540 trở lên.',
    'The game is minimized: the run waits until you open it again.': 'Game đang thu nhỏ: lượt chạy chờ tới khi bạn mở lại.',
    'Battles: {battles}  Wins: {wins}  Losses: {losses}  Purchases: {purchases}':
        'Trận: {battles}  Thắng: {wins}  Thua: {losses}  Lượt mua: {purchases}',
    'Battles: {battles}  Wins: {wins}  Losses: {losses}  Purchases: {purchases}  Refreshes: {refreshes}':
        'Trận: {battles}  Thắng: {wins}  Thua: {losses}  Lượt mua: {purchases}  Làm mới: {refreshes}',
    'Battles: {battles}  Wins: {wins}  Losses: {losses}  Purchases: {purchases}  Refreshes: {free} free / {gold} Gold ({spent} Gold)':
        'Trận: {battles}  Thắng: {wins}  Thua: {losses}  Lượt mua: {purchases}  Làm mới: {free} miễn phí / {gold} Gold ({spent} Gold)',
    'Bought {flags} flags ({price} {currency}).': 'Đã mua {flags} cờ ({price} {currency}).',
    'Saved {n} recent frames to {folder}.': 'Đã lưu {n} khung hình gần nhất vào {folder}.',
    'Details: logs\\app_error.log': 'Chi tiết: logs\\app_error.log',
    'Unexpected error: {err}': 'Lỗi không mong đợi: {err}',
    'NPC: runs the NPC Challenge tab and always fights slot 3.\nPlayers: runs the Opponents tab, picks randomly among eligible opponent slots, skips lost opponents, resets after a win, and uses Free refresh, or Gold if Refresh with Gold is on.\nOpponent slots: choose which of the 3 opponent slots (1 to 3, top to bottom) to fight in Players mode (fixed to 3 in NPC mode).':
        'NPC: chạy ở tab NPC Challenge và luôn đánh ô thứ 3.\nNgười chơi: chạy ở tab Opponents, chọn ngẫu nhiên trong các ô đối thủ còn hợp lệ, bỏ qua đối thủ đã thua, làm mới danh sách sau khi thắng, bấm Refresh khi miễn phí, hoặc bằng Gold nếu bật Refresh bằng Gold.\nÔ đối thủ: chọn các ô trong 3 đối thủ (1 đến 3, từ trên xuống dưới) được phép đánh ở chế độ Người chơi (chế độ NPC cố định ô 3).',
    'Quick Battle: uses available Quick Match chances, then plays normal battles until the battle limit.\nBuy flags: off by default. Each 5 flags cost 100 Friendship Points while the game offers it (once a day), then 30 Skystone. Max flags counts both and rounds down to a multiple of 5. A blank limit can spend all your Skystone.\nRefresh with Gold: Players mode only, off by default. Gold only, never Skystone. The price rises with each refresh in a row and returns to 5,000 Gold after a battle. A blank limit can spend all your Gold.':
        'Đánh nhanh: dùng lượt Đánh nhanh có sẵn, rồi đánh thường đến khi đủ Số trận.\nMua cờ: mặc định tắt. Mỗi 5 cờ giá 100 Friendship Points khi game còn cho mua (1 lần mỗi ngày), sau đó giá 30 Skystone. Cờ tối đa tính cả hai loại và được làm tròn xuống bội số của 5. Để trống giới hạn có thể tiêu hết Skystone.\nRefresh bằng Gold: chỉ ở chế độ Người chơi, mặc định tắt. Chỉ dùng Gold, không dùng Skystone. Giá tăng sau mỗi lần làm mới liên tiếp và về 5.000 Gold sau khi đánh một trận. Để trống giới hạn có thể tiêu hết Gold.',
    'Players mode only. Pick up to 4 heroes. Pick: fight only opponents whose defense has at least N of them. Avoid: skip opponents with N or more of them. With no hero selected the filter is off. When no opponent qualifies, the tool refreshes for free, or with Gold if Refresh with Gold is on, or waits for the cooldown.':
        'Chỉ dùng ở chế độ Người chơi. Chọn tối đa 4 hero. Chọn: chỉ đánh đối thủ có ít nhất N hero trong số đã chọn. Né: bỏ qua đối thủ có từ N hero trở lên trong số đó. Không chọn hero nào thì tắt lọc. Khi không có đối thủ hợp lệ, công cụ làm mới miễn phí, hoặc bằng Gold nếu bật Refresh bằng Gold, hoặc chờ hết thời gian chờ.',
}

REASONS = {
    'STOPPED': 'Stopped',
    'BATTLE_LIMIT': 'Battle limit reached',
    'TIME_LIMIT': 'Time limit reached',
    'LOSS_LIMIT': 'Loss limit reached',
    'OUT_OF_FLAGS': 'Out of flags',
    'OUT_OF_QUICK_MATCH': 'Out of Quick Match chances',
    'NO_OPPONENT': 'No eligible opponent left (refresh is not free)',
    'UNVERIFIED_HEROES': 'Unverified opponent hero portraits',
    'PURCHASE_UNPROVEN': 'Could not verify the purchase',
    'NO_PICTURE': 'Could not capture the game',
    'SMALL_SCREEN': 'The emulator screen is too small. In the emulator settings, choose at least 960 × 540.',
}


def translate(language, text, **kw):
    if text in SHARED:
        entry = SHARED[text]
        out = entry.get(language, entry['en'])
    else:
        out = TEXT.get(text, text) if language == 'vi' else text
    return out.format(**kw) if kw else out
