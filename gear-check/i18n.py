"""Stat and rarity names stay in English as in the game (score.NAMES)."""
import os
import sys

SHARED = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'shared')
if SHARED not in sys.path:
    sys.path.append(SHARED)

LANGUAGES = {'en': 'English', 'vi': 'Tiếng Việt'}

STRINGS = {
    'st_enter': {'en': 'Type an item', 'vi': 'Nhập trang bị'},
    'st_check': {'en': 'Check the values', 'vi': 'Kiểm tra lại giá trị'},
    'st_score': {'en': 'Score {score}', 'vi': 'Điểm {score}'},
    'tip_unpin': {'en': 'Stop keeping this window above the game', 'vi': 'Thôi giữ cửa sổ này trên game'},
    'tip_pin': {'en': 'Keep this window above the game', 'vi': 'Giữ cửa sổ này trên game'},
    'tip_to_light': {'en': 'Switch to the light theme', 'vi': 'Chuyển sang nền sáng'},
    'tip_to_dark': {'en': 'Switch to the dark theme', 'vi': 'Chuyển sang nền tối'},
    'card_item': {'en': 'Item', 'vi': 'Trang bị'},
    'btn_clear': {'en': 'Clear', 'vi': 'Xoá'},
    'btn_read': {'en': 'Read from game', 'vi': 'Đọc từ game'},
    'auto_read': {'en': 'Auto-read on screen or item change', 'vi': 'Tự đọc khi đổi màn/món'},
    'mode_single': {'en': 'Single item', 'vi': '1 trang bị'},
    'mode_bulk': {'en': 'Bulk Enhancement', 'vi': 'Bulk Enhancement'},
    'source_steam': {'en': 'Steam', 'vi': 'Steam'},
    'source_emulator': {'en': 'BlueStacks', 'vi': 'BlueStacks'},
    'read_ready': {'en': 'Steam · Select an item in Inventory (English).', 'vi': 'Steam · Chọn một món trong Túi đồ (game tiếng Anh).'},
    'read_ready_emu': {'en': 'BlueStacks · Select an item in Inventory (English).', 'vi': 'BlueStacks · Chọn một món trong Túi đồ (game tiếng Anh).'},
    'read_ready_bulk': {'en': 'Bulk Enhancement · Game ≥ 1280 × 720 (English).', 'vi': 'Bulk Enhancement · Cỡ game ≥ 1280 × 720 (tiếng Anh).'},
    'reading': {'en': 'Reading…', 'vi': 'Đang đọc…'},
    'read_ok': {'en': 'Matches the in-game score. Check any modified stat.', 'vi': 'Khớp điểm game. Kiểm tra dòng đã đổi nếu có.'},
    'read_ok_exact': {'en': 'Exact rolls verified against the in-game score.', 'vi': 'Đã xác minh số roll thật và khớp điểm game.'},
    'read_ok_bulk': {'en': 'Read {n} items from Bulk Enhancement.', 'vi': 'Đã đọc {n} món từ Bulk Enhancement.'},
    'read_step': {'en': 'Score verified. Showing the previous roll step.', 'vi': 'Đã khớp điểm game. Đang hiện mốc roll liền dưới.'},
    'read_window': {'en': 'Open one Steam game window and keep it visible.', 'vi': 'Mở một cửa sổ game Steam và đừng thu nhỏ.'},
    'read_emu_wait': {'en': 'Open BlueStacks and keep Epic Seven visible.', 'vi': 'Mở BlueStacks và để màn hình Epic Seven hiện.'},
    'read_emu_adb_off': {'en': 'Enable Android Debug Bridge (ADB) in BlueStacks settings.', 'vi': 'Bật Android Debug Bridge (ADB) trong cài đặt BlueStacks.'},
    'read_small': {'en': 'Enlarge the game window to at least 960 × 540.', 'vi': 'Tăng cỡ cửa sổ game lên ít nhất 960 × 540.'},
    'read_bulk_small': {'en': 'Enlarge the game window to at least 1280 × 720 for Bulk Enhancement.',
                        'vi': 'Tăng cỡ cửa sổ game lên ít nhất 1280 × 720 cho Bulk Enhancement.'},
    'read_bulk_need_calib': {'en': 'Bulk Enhancement / Enhance templates are not built yet. Waiting for calib captures.',
                             'vi': 'Chưa có mẫu nhận diện Bulk Enhancement / Enhance. Đang chờ ảnh calib.'},
    'read_failed': {'en': 'Could not verify this item. Previous values kept.', 'vi': 'Chưa xác minh được món này. Vẫn giữ số cũ.'},
    'card_bulk_grid': {'en': 'Bulk Enhancement (4×4)', 'vi': 'Bulk Enhancement (4×4)'},
    'card_bulk_detail': {'en': 'Selected slot', 'vi': 'Chi tiết ô'},
    'lbl_levels': {'en': 'Lv:', 'vi': 'Cấp:'},
    'btn_open_single': {'en': 'Open in Single', 'vi': 'Mở sang 1 trang bị'},
    'tip_open_single': {'en': 'Load the selected item and its exact rolls into Single item mode.',
                        'vi': 'Đưa món đang chọn cùng số roll thật sang chế độ 1 trang bị.'},
    'bulk_empty': {'en': 'Open Bulk Enhancement in English (1280 × 720 or larger), pick the gear levels to check (85, 88, 90), and press Read from game.',
                   'vi': 'Mở Bulk Enhancement (game tiếng Anh, từ 1280 × 720), chọn các cấp cần đọc (85, 88, 90) rồi bấm Đọc từ game.'},
    'bulk_empty_slot': {'en': 'Empty slot', 'vi': 'Ô trống'},
    'bulk_filtered': {'en': 'Filtered', 'vi': 'Đã lọc'},
    'bulk_slot_head': {'en': 'Slot #{n} · Lv{level} {rarity} +{enhance}', 'vi': 'Ô #{n} · Cấp {level} {rarity} +{enhance}'},
    'bulk_main_line': {'en': 'Main: {stat} {value}', 'vi': 'Chính: {stat} {value}'},
    'bulk_sub_locked': {'en': '4th substat locked', 'vi': 'Dòng phụ thứ 4 đang khoá'},
    'bulk_cell_keep': {'en': 'Keep', 'vi': 'Nên đập'},
    'bulk_cell_maybe': {'en': 'Maybe', 'vi': 'Tuỳ bạn'},
    'bulk_cell_stop': {'en': 'Stop', 'vi': 'Nên dừng'},
    'bulk_cell_speed': {'en': 'Speed!', 'vi': 'Săn Speed'},
    'bulk_cell_great': {'en': 'Great', 'vi': 'Rất tốt'},
    'bulk_cell_good': {'en': 'Good', 'vi': 'Tốt'},
    'bulk_cell_weak': {'en': 'Weak', 'vi': 'Yếu'},
    'bulk_cell_no_target': {'en': 'OK', 'vi': 'Đạt'},
    'help_bulk': {
        'en': '• Mode & Source: switch between Single item and Bulk Enhancement (4×4), and between Steam and BlueStacks (read-only pixels).\n'
              '• Gear levels (85 / 88 / 90): reads the uncovered ones digit (5, 8, 0) and cross-checks it with the main stat and in-game score.\n'
              '• Grid: matches the 4×4 Bulk Enhancement layout; click a slot to view its exact rolls, score, simulation and Speed check.\n'
              '• Open in Single: sends the selected item and its exact rolls to Single item mode.',
        'vi': '• Chế độ & Nguồn: chuyển giữa 1 trang bị và Bulk Enhancement (4×4), và giữa Steam với BlueStacks (chỉ đọc ảnh).\n'
              '• Cấp trang bị (85 / 88 / 90): đọc chữ số hàng đơn vị không bị ổ khoá che (5, 8, 0) và đối chiếu với chỉ số chính và điểm game.\n'
              '• Lưới 4×4: khớp đúng vị trí trong game; bấm một ô để xem số roll thật, điểm, giả lập và Săn Speed.\n'
              '• Mở sang 1 trang bị: đưa món đang chọn cùng số roll thật sang chế độ 1 trang bị.'},
    'tip_clear': {'en': 'Clear the main stat, substats and enhancement. Level and rarity stay.',
                  'vi': 'Xoá chỉ số chính, các dòng phụ và mức cường hoá. Cấp và độ hiếm giữ nguyên.'},
    'lbl_level': {'en': 'Gear level', 'vi': 'Cấp trang bị'},
    'lbl_rarity': {'en': 'Rarity', 'vi': 'Độ hiếm'},
    'lbl_enhance': {'en': 'Enhancement', 'vi': 'Cường hoá'},
    'lbl_slot': {'en': 'Slot', 'vi': 'Ô trang bị'},
    'lbl_set': {'en': 'Set', 'vi': 'Bộ'},
    'lbl_main': {'en': 'Main stat', 'vi': 'Chỉ số chính'},
    'lbl_subs': {'en': 'Substats', 'vi': 'Chỉ số phụ'},
    'lbl_value': {'en': 'Value', 'vi': 'Giá trị'},
    'lbl_rolls': {'en': 'Rolls', 'vi': 'Số roll'},
    'lbl_mod': {'en': 'Mod', 'vi': 'Mod'},
    'tip_mod': {'en': 'Mark this substat as modified with a Modification Gem.',
                'vi': 'Đánh dấu chỉ số phụ này đã đổi bằng Đá đổi chỉ số (Modification Gem).'},
    'hint_fill': {'en': 'Fill in the main stat and {n} substats.', 'vi': 'Điền chỉ số chính và {n} chỉ số phụ.'},
    'hint_fill_one': {'en': 'Fill in the main stat and 1 substat.', 'vi': 'Điền chỉ số chính và 1 chỉ số phụ.'},
    'hint_fill_main': {'en': 'Choose the main stat.', 'vi': 'Chọn chỉ số chính.'},
    'hint_fill_subs': {'en': 'Fill in all {n} substats.', 'vi': 'Điền đủ {n} chỉ số phụ.'},
    'hint_fill_subs_one': {'en': 'Fill in 1 substat.', 'vi': 'Điền 1 chỉ số phụ.'},
    'hint_pick_stat': {'en': 'Choose a substat for each value.', 'vi': 'Chọn chỉ số phụ cho mỗi giá trị.'},
    'hint_too_many': {'en': 'A {rarity} item at +{enhance} has {n} substats.',
                      'vi': 'Trang bị {rarity} ở +{enhance} có {n} chỉ số phụ.'},
    'hint_too_many_one': {'en': 'A {rarity} item at +{enhance} has 1 substat.',
                          'vi': 'Trang bị {rarity} ở +{enhance} có 1 chỉ số phụ.'},
    'hint_same': {'en': 'Each substat must differ from the main stat and from the other substats.',
                  'vi': 'Mỗi chỉ số phụ phải khác chỉ số chính và khác các chỉ số phụ còn lại.'},
    'hint_slot_main': {'en': '{slot} cannot have {main} as main stat.',
                       'vi': '{slot} không thể có chỉ số chính là {main}.'},
    'hint_slot_sub': {'en': '{slot} cannot have {stat} as substat.',
                      'vi': '{slot} không thể có chỉ số phụ là {stat}.'},
    'hint_odd_stat': {'en': '{stat} {value} does not fit a level {level} {rarity} item at +{enhance}; check it.',
                      'vi': '{stat} {value} không khớp với trang bị {rarity} cấp {level} ở +{enhance}; hãy kiểm tra lại.'},
    'hint_odd': {'en': 'These values do not fit a level {level} {rarity} item at +{enhance}; check the enhancement and '
                       'the values.',
                 'vi': 'Các giá trị này không khớp với trang bị {rarity} cấp {level} ở +{enhance}; hãy kiểm tra lại mức '
                       'cường hoá và các giá trị.'},
    'hint_odd_reforged': {'en': 'These values do not fit a level {level} {rarity} item; check them.',
                          'vi': 'Các giá trị này không khớp với trang bị {rarity} cấp {level}; hãy kiểm tra lại.'},
    'hint_rolls': {'en': 'Rolls: how many times each substat was rolled, worked out from its value.',
                   'vi': 'Số roll: số lần mỗi chỉ số phụ được roll, suy ra từ giá trị của nó.'},
    'hint_lv90': {'en': 'Level 90 items are reforged and already at +15.',
                  'vi': 'Trang bị cấp 90 là đồ đã reforge, luôn ở +15.'},
    'lang_label': {'en': 'Language', 'vi': 'Ngôn ngữ'},
    'card_score': {'en': 'Score', 'vi': 'Điểm'},
    'score_empty': {'en': "Type an item's stats to see its score and whether it is worth enhancing.",
                    'vi': 'Nhập chỉ số của một món đồ để xem điểm và có nên cường hoá tiếp không.'},
    'check_first': {'en': 'Check the values first.', 'vi': 'Kiểm tra lại các chỉ số trước.'},
    'equipment_score': {'en': 'Equipment Score {score}', 'vi': 'Điểm trang bị {score}'},
    'fribbels_score': {'en': 'Fribbels gear score: {score}', 'vi': 'Gear score của Fribbels: {score}'},
    'after_reforge': {'en': 'After reforge: {score}', 'vi': 'Sau khi reforge: {score}'},
    'arch_dps': {'en': 'DPS', 'vi': 'Sát thương'},
    'arch_bruiser': {'en': 'Bruiser', 'vi': 'Đấu sĩ'},
    'arch_support': {'en': 'Support', 'vi': 'Hỗ trợ'},
    'arch_opener': {'en': 'Opener', 'vi': 'Mở giao tranh'},
    'syn_high': {'en': 'High synergy', 'vi': 'Đồng bộ cao'},
    'syn_mid': {'en': 'Fair synergy', 'vi': 'Đồng bộ vừa'},
    'syn_low': {'en': 'Low synergy', 'vi': 'Lệch dòng'},
    'eff_line': {'en': 'Roll efficiency: {eff}% · Best fit: {arch} ({score}) · {syn}',
                 'vi': 'Hiệu suất roll: {eff}% · Hợp nhất: {arch} ({score}) · {syn}'},
    'eff_line_no_pct': {'en': 'Best fit: {arch} ({score}) · {syn}',
                        'vi': 'Hợp nhất: {arch} ({score}) · {syn}'},
    'warn_flat_right': {'en': 'Warning: flat main stat on right-side gear is weak for most heroes.',
                        'vi': 'Cảnh báo: chỉ số chính cố định trên đồ bên phải thường yếu với đa số tướng.'},
    'warn_set_clash': {'en': 'Warning: substats fit {arch}, which clashes with the {gear_set} set.',
                       'vi': 'Cảnh báo: chỉ số hợp với {arch}, chưa khớp với bộ {gear_set}.'},
    'sec_future': {'en': 'If you keep enhancing', 'vi': 'Nếu cường hoá tiếp'},
    'sec_target': {'en': 'Against your target', 'vi': 'So với mục tiêu'},
    'lbl_target': {'en': 'Target score', 'vi': 'Điểm mục tiêu'},
    'lbl_speed_target': {'en': 'Speed', 'vi': 'Speed'},
    'tip_preset_early': {'en': 'Early game target ({score})', 'vi': 'Mục tiêu đầu game ({score})'},
    'tip_preset_mid': {'en': 'Mid game target ({score})', 'vi': 'Mục tiêu giữa game ({score})'},
    'tip_preset_late': {'en': 'Late game target ({score})', 'vi': 'Mục tiêu cuối game ({score})'},
    'at15': {'en': 'At +15: usually {median} (from {p10} to {p90})',
             'vi': 'Ở +15: thường được {median} (từ {p10} tới {p90})'},
    'at15_reforged': {'en': 'At +15 and reforged: usually {median} (from {p10} to {p90})',
                      'vi': 'Ở +15 và sau khi reforge: thường được {median} (từ {p10} tới {p90})'},
    'chance': {'en': 'Chance to reach {target}: {pct}', 'vi': 'Khả năng đạt {target}: {pct}'},
    'adv_keep': {'en': 'Keep enhancing', 'vi': 'Nên cường hoá tiếp'},
    'adv_maybe': {'en': 'Borderline', 'vi': 'Tuỳ bạn'},
    'adv_stop': {'en': 'Stop here', 'vi': 'Nên dừng'},
    'future_note': {'en': 'From {trials} simulated enhancements; "from … to" holds 8 in 10 of them. '
                          'Keep enhancing: a chance of 50% or more. Borderline: 20 to 49%. Stop here: under 20%. '
                          'The advice is a probability, not a promise.',
                    'vi': 'Tính từ {trials} lần cường hoá giả lập; khoảng "từ … tới" chứa 8 trên 10 lần. '
                          'Nên cường hoá tiếp: khả năng từ 50% trở lên. Tuỳ bạn: 20 tới 49%. Nên dừng: dưới 20%. '
                          'Lời khuyên là xác suất, không phải lời hứa.'},
    'final_vs': {'en': 'Final score: {score} (target {target})', 'vi': 'Điểm cuối: {score} (mục tiêu {target})'},
    'final_vs_reforged': {'en': 'Final score after reforge: {score} (target {target})',
                          'vi': 'Điểm cuối sau khi reforge: {score} (mục tiêu {target})'},
    'verdict_great': {'en': 'Great', 'vi': 'Rất tốt'},
    'verdict_good': {'en': 'Good', 'vi': 'Tốt'},
    'verdict_weak': {'en': 'Weak', 'vi': 'Yếu'},
    'verdict_note': {'en': 'Good: your target or more. Great: {great} or more. Weak: under your target.',
                     'vi': 'Tốt: từ mục tiêu trở lên. Rất tốt: từ {great} trở lên. Yếu: dưới mục tiêu.'},
    'speed_line': {'en': 'Speed check: {pct} chance to reach {target}+ Speed (max ~{max_spd})',
                   'vi': 'Săn Speed: {pct} cơ hội đạt {target}+ Speed (tối đa ~{max_spd})'},
    'speed_line_try': {'en': 'Speed check: {pct} chance to reach {target}+ Speed (max ~{max_spd}) — worth rolling for Speed',
                       'vi': 'Săn Speed: {pct} cơ hội đạt {target}+ Speed (tối đa ~{max_spd}) — nên thử đập Speed'},
    'mod_suggest': {'en': 'Mod suggestion: replace {old} (×{rolls}) with {new} (+{lo}–{hi}) for +{gain} {arch} score',
                    'vi': 'Gợi ý Mod: đổi {old} (×{rolls}) sang {new} (+{lo}–{hi}) để tăng +{gain} điểm {arch}'},
    'need_target': {'en': 'Type a target score.', 'vi': 'Nhập điểm mục tiêu.'},
    'help_item': {
        'en': '• Gear level, Rarity, Enhancement: pick the item values; level 90 is always +15.\n'
              '• Slot and Set (optional): block impossible substats in simulation (Weapon cannot roll Defense, '
              'Armor cannot roll Attack), warn about flat right-side main stats and detect set clashes.\n'
              '• Main stat: filled automatically for Weapon, Helmet and Armor.\n'
              '• Mod: tick a substat replaced with a Modification Gem so roll checks allow its gem range.',
        'vi': '• Cấp trang bị, Độ hiếm, Cường hoá: chọn thông số món đồ; cấp 90 luôn ở +15.\n'
              '• Ô trang bị và Bộ (tuỳ chọn): chặn chỉ số phụ không hợp lệ khi giả lập (Vũ khí không ra Defense, '
              'Áo không ra Attack), cảnh báo chỉ số chính cố định bên phải và phát hiện lệch bộ.\n'
              '• Chỉ số chính: tự điền cho Vũ khí, Mũ và Áo.\n'
              '• Mod: đánh dấu chỉ số phụ đã đổi bằng Đá đổi chỉ số để kiểm tra số roll theo khoảng của đá.'},
    'help_score': {
        'en': '• Equipment Score: matches the game (% stats ×1, Speed ×2, Crit Chance ×1.6, Crit Damage ×1.14, '
              'converted flat stats, plus converted main stat).\n'
              '• Fribbels gear score: substats only (same weights except flat stats).\n'
              '• Roll efficiency: where current rolls sit between minimum and maximum bounds (practical Speed cap 4/roll).\n'
              '• Archetype & synergy: best fit among DPS, Bruiser, Support and Opener using Fribbels weights.\n'
              '• Speed check: chance to reach your Speed target (including reforge for level 85).\n'
              '• Mod suggestion: at +15, checks replacing one 1–2 roll off-stat with a Greater Mod Gem (+4 or more gain).',
        'vi': '• Điểm trang bị: khớp số game hiện (chỉ số % ×1, Speed ×2, Crit Chance ×1.6, Crit Damage ×1.14, '
              'chỉ số cố định quy đổi, cộng chỉ số chính quy đổi).\n'
              '• Gear score của Fribbels: chỉ tính chỉ số phụ (cùng hệ số trừ chỉ số cố định).\n'
              '• Hiệu suất roll: vị trí của các lần roll hiện tại giữa mức thấp nhất và cao nhất (Speed tính trần thực tế 4/roll).\n'
              '• Vai trò & độ khớp: chọn vai trò hợp nhất giữa Sát thương, Đấu sĩ, Hỗ trợ và Mở giao tranh theo hệ số Fribbels.\n'
              '• Săn Speed: xác suất đạt mốc Speed mục tiêu (gồm reforge với đồ cấp 85).\n'
              '• Gợi ý Mod: ở +15, gợi ý đổi 1 dòng lạc/cố định (1–2 roll) bằng Đá đổi cao cấp (khi tăng từ +4 điểm trở lên).'},
    'error_details': {'en': '{error}\nDetails: logs/app_error.log', 'vi': '{error}\nChi tiết: logs/app_error.log'},
}


from lang import Lang, detect      # noqa: E402,F401

_lang = Lang(STRINGS, LANGUAGES)
t, set_language, get_language = _lang.t, _lang.set_language, _lang.get_language
