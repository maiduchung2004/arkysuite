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
    'btn_read': {'en': 'Read from game', 'vi': 'Đọc từ game'},
    'auto_read': {'en': 'Auto-read', 'vi': 'Tự đọc'},
    'tip_auto_read': {'en': 'Auto-read on screen or item change.', 'vi': 'Tự đọc khi đổi màn hình hoặc đổi món.'},
    'mode_single': {'en': 'Single item', 'vi': '1 trang bị'},
    'mode_bulk': {'en': 'Bulk Enhancement', 'vi': 'Bulk Enhancement'},
    'source_steam': {'en': 'Steam / STOVE', 'vi': 'Steam / STOVE'},
    'source_emulator': {'en': 'BlueStacks', 'vi': 'BlueStacks'},
    'read_ready': {'en': 'Steam · Open Enhance or Substat Modification (English).',
                   'vi': 'Steam · Mở Enhance hoặc Substat Modification (tiếng Anh).'},
    'read_ready_emu': {'en': 'BlueStacks · Open Enhance or Substat Modification (English).',
                       'vi': 'BlueStacks · Mở Enhance hoặc Substat Modification (tiếng Anh).'},
    'read_ready_bulk': {'en': 'Bulk Enhancement · Game ≥ 1280 × 720 (English).', 'vi': 'Bulk Enhancement · Cỡ game ≥ 1280 × 720 (tiếng Anh).'},
    'reading': {'en': 'Reading…', 'vi': 'Đang đọc…'},
    'read_ok': {'en': 'Matches the in-game score. Check any modified stat.', 'vi': 'Khớp điểm game. Kiểm tra dòng đã đổi nếu có.'},
    'read_ok_exact': {'en': 'Exact rolls verified against the in-game score.', 'vi': 'Đã xác minh số roll thật và khớp điểm game.'},
    'read_ok_bulk': {'en': 'Read {n} items from Bulk Enhancement.', 'vi': 'Đã đọc {n} món từ Bulk Enhancement.'},
    'read_step': {'en': 'Score verified. Showing the previous roll step.', 'vi': 'Đã khớp điểm game. Đang hiện mốc roll liền dưới.'},
    'read_window': {'en': 'Open one Steam game window and keep it visible.', 'vi': 'Mở một cửa sổ game Steam và đừng thu nhỏ.'},
    'read_emu_wait': {'en': 'Open BlueStacks and keep Epic Seven visible.', 'vi': 'Mở BlueStacks và để màn hình Epic Seven hiện.'},
    'read_emu_adb_off': {'en': 'Enable Android Debug Bridge (ADB) in BlueStacks settings.', 'vi': 'Bật Android Debug Bridge (ADB) trong cài đặt BlueStacks.'},
    'read_small': {'en': 'Set the game window or BlueStacks resolution to at least 960 × 540.',
                   'vi': 'Tăng cỡ cửa sổ game hoặc độ phân giải BlueStacks lên ít nhất 960 × 540.'},
    'read_bulk_small': {'en': 'Bulk Enhancement needs a game window or BlueStacks resolution of at least 1280 × 720.',
                        'vi': 'Bulk Enhancement cần cửa sổ game hoặc độ phân giải BlueStacks từ 1280 × 720.'},
    'read_bulk_need_calib': {'en': 'Bulk Enhancement / Enhance templates are not built yet. Waiting for calib captures.',
                             'vi': 'Chưa có mẫu nhận diện Bulk Enhancement / Enhance. Đang chờ ảnh calib.'},
    'read_failed': {'en': 'Could not verify this item. Previous values kept.', 'vi': 'Chưa xác minh được món này. Vẫn giữ số cũ.'},
    'card_bulk_grid': {'en': 'Bulk Enhancement (4×4)', 'vi': 'Bulk Enhancement (4×4)'},
    'card_bulk_detail': {'en': 'Selected slot', 'vi': 'Chi tiết ô'},
    'lbl_levels': {'en': 'Lv:', 'vi': 'Cấp:'},
    'btn_bulk_best': {'en': 'Best slot', 'vi': 'Ô tốt nhất'},
    'tip_bulk_best': {'en': 'Select the highest-priority eligible slot on the 4×4 grid.',
                      'vi': 'Chọn ô đáng nâng nhất trên lưới 4×4.'},
    'bulk_summary': {'en': 'Keep {keep} · Maybe {maybe} · Speed {speed} · Stop {stop}',
                     'vi': 'Nên đập {keep} · Tuỳ bạn {maybe} · Săn Speed {speed} · Dừng {stop}'},
    'bulk_summary_none': {'en': 'No eligible 85/88 slots in this grid.',
                          'vi': 'Không có ô cấp 85/88 hợp lệ trong lưới này.'},
    'btn_open_single': {'en': 'Open in Single', 'vi': 'Mở sang 1 trang bị'},
    'tip_open_single': {'en': 'Load the selected item and its exact rolls into Single item mode.',
                        'vi': 'Đưa món đang chọn cùng số roll thật sang chế độ 1 trang bị.'},
    'bulk_empty': {'en': 'Open Bulk Enhancement in English (1280 × 720 or larger), pick the gear levels to check (85, 88), and press Read from game. Other levels are filtered out.',
                   'vi': 'Mở Bulk Enhancement (game tiếng Anh, từ 1280 × 720), chọn các cấp cần đọc (85, 88) rồi bấm Đọc từ game. Các cấp khác tự động bị lọc.'},
    'bulk_empty_slot': {'en': 'Empty slot', 'vi': 'Ô trống'},
    'bulk_filtered': {'en': 'Filtered', 'vi': 'Đã lọc'},
    'bulk_slot_head': {'en': 'Slot #{n} · Lv{level} {rarity} +{enhance}', 'vi': 'Ô #{n} · Cấp {level} {rarity} +{enhance}'},
    'bulk_main_line': {'en': 'Main: {stat} {value}', 'vi': 'Chính: {stat} {value}'},
    'bulk_sub_locked': {'en': '4th substat locked', 'vi': 'Dòng phụ thứ 4 đang khoá'},
    'bulk_cell_keep': {'en': 'Keep', 'vi': 'Nên đập'},
    'bulk_cell_maybe': {'en': 'Maybe', 'vi': 'Tuỳ bạn'},
    'bulk_cell_stop': {'en': 'Stop', 'vi': 'Nên dừng'},
    'bulk_cell_speed_step': {'en': 'Spd +{step}', 'vi': 'Săn +{step}'},
    'bulk_cell_great': {'en': 'Great', 'vi': 'Rất tốt'},
    'bulk_cell_good': {'en': 'Good', 'vi': 'Tốt'},
    'bulk_cell_weak': {'en': 'Weak', 'vi': 'Yếu'},
    'bulk_cell_no_target': {'en': 'OK', 'vi': 'Đạt'},
    'help_bulk': {
        'en': '• Mode & Source: switch between Single item and Bulk Enhancement (4×4), and between Steam and BlueStacks (read-only pixels).\n'
              '• Gear levels (85 / 88): reads the level digits and cross-checks them with the main stat and in-game score; other levels are filtered out.\n'
              '• Set icon: matches all 24 official set icons automatically.\n'
              '• Grid: highlights Keep/Great and Speed-chase slots, marks the #1 pick with ★, and lets you jump straight to it with Best slot.\n'
              '• Open in Single: sends the selected eligible item and its exact rolls to Single item mode.',
        'vi': '• Chế độ & Nguồn: chuyển giữa 1 trang bị và Bulk Enhancement (4×4), và giữa Steam với BlueStacks (chỉ đọc ảnh).\n'
              '• Cấp trang bị (85 / 88): đọc số cấp và đối chiếu với chỉ số chính và điểm game; các cấp khác tự động bị lọc.\n'
              '• Biểu tượng bộ: tự nhận diện đủ 24 bộ trang bị chính thức.\n'
              '• Lưới 4×4: tô nổi ô Nên đập/Rất tốt và Săn Speed, gắn ★ cho ô tốt nhất, bấm Ô tốt nhất để chọn nhanh.\n'
              '• Mở sang 1 trang bị: đưa món hợp lệ đang chọn cùng số roll thật sang chế độ 1 trang bị.'},
    'tip_clear': {'en': 'Clear the main stat, substats and enhancement (level 90 stays +15). Level and rarity stay.',
                  'vi': 'Xoá chỉ số chính, chỉ số phụ và mức cường hoá (cấp 90 giữ +15). Cấp và độ hiếm giữ nguyên.'},
    'tip_bulk_clear': {'en': 'Clear the Bulk Enhancement grid.',
                       'vi': 'Xoá lưới Bulk Enhancement.'},
    'lbl_level': {'en': 'Gear level', 'vi': 'Cấp trang bị'},
    'lbl_rarity': {'en': 'Rarity', 'vi': 'Độ hiếm'},
    'lbl_enhance': {'en': 'Enhancement', 'vi': 'Cường hoá'},
    'lbl_slot': {'en': 'Slot', 'vi': 'Ô trang bị'},
    'lbl_set': {'en': 'Set', 'vi': 'Bộ'},
    'lbl_main': {'en': 'Main stat', 'vi': 'Chỉ số chính'},
    'tip_main_value': {'en': 'Computed automatically from gear level, enhancement and main stat (read-only).',
                       'vi': 'Tự tính theo cấp trang bị, mức cường hoá và chỉ số chính (không chỉnh tay).'},
    'lbl_subs': {'en': 'Substats', 'vi': 'Chỉ số phụ'},
    'lbl_value': {'en': 'Value', 'vi': 'Giá trị'},
    'tier_min': {'en': 'Min', 'vi': 'Min'},
    'tier_low': {'en': 'Low', 'vi': 'Thấp'},
    'tier_mid': {'en': 'Mid', 'vi': 'TB'},
    'tier_high': {'en': 'High', 'vi': 'Cao'},
    'tier_max': {'en': 'Max', 'vi': 'Max'},
    'last_roll_line': {'en': 'Last roll: {stat} +{delta}{unit} ({lo}–{hi}{unit} · {tier})',
                       'vi': 'Vừa nhảy: {stat} +{delta}{unit} ({lo}–{hi}{unit} · {tier})'},
    'last_roll_new': {'en': 'New substat: {stat} {delta}{unit} ({lo}–{hi}{unit} · {tier})',
                      'vi': 'Mở dòng mới: {stat} {delta}{unit} ({lo}–{hi}{unit} · {tier})'},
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
    'hint_lv90': {'en': 'Level 90 items are reforged and already at +15.',
                  'vi': 'Trang bị cấp 90 là đồ đã reforge, luôn ở +15.'},
    'lang_label': {'en': 'Language', 'vi': 'Ngôn ngữ'},
    'card_score': {'en': 'Score', 'vi': 'Điểm'},
    'score_empty': {
        'en': '1. Pick Gear level, Rarity, Enhancement and Main stat.\n'
              '2. Fill in the Substats (or press Read from game).\n'
              '3. Check Score, +15 forecast and Keep/Stop advice here.',
        'vi': '1. Chọn Cấp, Độ hiếm, Cường hoá và Chỉ số chính.\n'
              '2. Nhập Chỉ số phụ (hoặc bấm Đọc từ game).\n'
              '3. Xem Điểm, dự đoán +15 và lời khuyên Nên đập/dừng tại đây.'},
    'card_target': {'en': 'Target', 'vi': 'Mục tiêu'},
    'spd_preset_casual': {'en': 'Casual {spd}', 'vi': 'Thường {spd}'},
    'spd_preset_std': {'en': 'Std {spd}', 'vi': 'Chuẩn {spd}'},
    'spd_preset_high': {'en': 'High {spd}', 'vi': 'Cao {spd}'},
    'tip_spd_casual': {'en': 'Casual Speed check ({spd}+): early/mid game.',
                       'vi': 'Mốc săn Speed nhẹ ({spd}+): đầu/giữa game.'},
    'tip_spd_std': {'en': 'Standard Speed check ({spd}+): mid/late game.',
                    'vi': 'Mốc săn Speed chuẩn ({spd}+): giữa/cuối game.'},
    'tip_spd_high': {'en': 'High Speed check ({spd}+): late game / openers.',
                     'vi': 'Mốc săn Speed cao ({spd}+): cuối game / mở giao tranh.'},
    'legend_keep': {'en': '● ≥50% Keep', 'vi': '● ≥50% Nên đập'},
    'legend_maybe': {'en': '● 20–49% Borderline', 'vi': '● 20–49% Tuỳ bạn'},
    'legend_stop': {'en': '● <20% Stop', 'vi': '● <20% Nên dừng'},
    'legend_great': {'en': '● Great ≥ {great}', 'vi': '● Rất tốt ≥ {great}'},
    'legend_good': {'en': '● Good ≥ {target}', 'vi': '● Tốt ≥ {target}'},
    'legend_weak': {'en': '● Weak < {target}', 'vi': '● Yếu < {target}'},
    'tile_score': {'en': 'Equipment Score', 'vi': 'Điểm trang bị'},
    'tile_at15': {'en': 'At +15', 'vi': 'Dự đoán +15'},
    'tile_at15_reforged': {'en': 'At +15 (Reforged)', 'vi': 'Dự đoán +15 (Reforge)'},
    'tile_final': {'en': 'Final score', 'vi': 'Điểm cuối'},
    'tile_hit': {'en': 'Hit {target}', 'vi': 'Đạt {target}'},
    'tile_rating': {'en': 'Rating', 'vi': 'Đánh giá'},
    'tile_target': {'en': 'Target', 'vi': 'Mục tiêu'},
    'tile_range': {'en': 'Range {p10}–{p90}', 'vi': 'Khoảng {p10}–{p90}'},
    'tile_target_val': {'en': 'Target {target}', 'vi': 'Mục tiêu {target}'},
    'tile_set_target': {'en': 'Set a target', 'vi': 'Nhập mục tiêu'},
    'tile_great_at': {'en': 'Great ≥ {great}', 'vi': 'Rất tốt ≥ {great}'},
    'tile_after_reforge': {'en': 'Reforged: {score}', 'vi': 'Reforge: {score}'},
    'card_verdict': {'en': 'Quick verdict', 'vi': 'Đánh giá nhanh'},
    'card_sub_quality': {'en': 'Substat rolls', 'vi': 'Chất lượng dòng phụ'},
    'sub_qual_empty': {'en': 'Fill in an item to see how well each substat rolled.',
                       'vi': 'Nhập đủ món đồ để xem chất lượng từng dòng phụ.'},
    'sub_qual_note': {'en': 'Min → Max', 'vi': 'Min → Max'},
    'sub_qual_eff': {'en': 'Roll eff {eff}% · Min → Max', 'vi': 'Hiệu suất {eff}% · Min → Max'},
    'role_fit': {'en': 'Best fit: {arch} · {useful}/{total} useful · {syn}',
                 'vi': 'Hợp vai trò: {arch} · {useful}/{total} dòng hợp · {syn}'},
    'speed_chase_toggle': {'en': 'Speed chase', 'vi': 'Săn Speed'},
    'tip_speed_chase': {
        'en': 'Toggle Speed-gear chasing rules (Heroic ≥2 Speed → +3, 4/4 hits; Epic ≥2 Speed → +6, ≥4/5 hits).',
        'vi': 'Bật/tắt quy tắc săn đồ Speed (Heroic ≥2 Speed → +3, trúng 4/4; Epic ≥2 Speed → +6, trúng ≥4/5).'},
    'help_target': {
        'en': '• Target score: expected +15 Equipment Score target (presets Early 78 / Mid 85 / Late 92).\n'
              '• Speed chase switch: turns Speed-gear chasing rules on/off across Single item and Bulk 4×4.\n'
              '• Heroic (Lv85/88): with ≥2 Speed, roll to +3; needs 4/4 Speed hits. No Speed or any miss recommends Stop.\n'
              '• Epic (Lv85/88): with ≥2 Speed, roll to +6 (need ≥1/2 hits); overall needs ≥4/5 Speed hits. If missed, high Equipment Score still shows Keep.\n'
              '• Min rolls & max Speed: warns when average Speed/roll ≤ 2.5 and stops if max Speed (with reforge for Lv85) falls below your Speed target.',
        'vi': '• Điểm mục tiêu: mốc Điểm trang bị dự đoán ở +15 (nút nhanh Đầu 78 / Giữa 85 / Cuối 92).\n'
              '• Công tắc Săn Speed: bật/tắt quy tắc săn đồ Speed dùng chung cho cả 1 trang bị và Bulk 4×4.\n'
              '• Heroic (cấp 85/88): có ≥2 Speed thì khuyên đập +3; cần trúng 4/4. Không có Speed hoặc trượt 1 lần là khuyên dừng.\n'
              '• Epic (cấp 85/88): có ≥2 Speed thì khuyên đập +6 (cần ≥1/2); tổng cần ≥4/5 lần trúng Speed. Trượt nhưng điểm vẫn cao thì giữ Nên đập.\n'
              '• Min roll & Speed tối đa: cảnh báo vàng khi TB ≤ 2.5/roll và dừng khi Speed tối đa (gồm reforge cho cấp 85) thấp hơn mốc Speed mục tiêu.'},
    'adv_speed_chase': {'en': 'Speed chase (+{step})', 'vi': 'Săn Speed (+{step})'},
    'sc_chase_heroic': {'en': 'Speed chase: roll to +{step} (must hit Speed) · max {max_spd} Speed',
                        'vi': 'Săn Speed: đập lên +{step} (phải vào Speed) · tối đa {max_spd} Speed'},
    'sc_chase_epic_start': {'en': 'Speed chase: roll to +6 (need ≥1/2 Speed hits) · max {max_spd} Speed',
                            'vi': 'Săn Speed: đập lên +6 (cần ≥1/2 lần vào Speed) · tối đa {max_spd} Speed'},
    'sc_chase_epic_clean': {'en': 'Speed chase: roll to +{step} ({hits}/{done} hits, 1 miss left) · max {max_spd} Speed',
                            'vi': 'Săn Speed: đập lên +{step} (đang {hits}/{done}, còn 1 lần trượt) · tối đa {max_spd} Speed'},
    'sc_chase_epic_last': {'en': 'Speed chase: roll to +{step} (1 miss used, next must hit) · max {max_spd} Speed',
                           'vi': 'Săn Speed: đập lên +{step} (đã trượt 1 lần, lần sau phải trúng) · tối đa {max_spd} Speed'},
    'sc_chase_low_roll': {'en': 'Low Speed rolls (avg {avg}/roll) · max {max_spd} Speed · roll to +{step} carefully',
                          'vi': 'Roll Speed thấp (TB {avg}/roll) · tối đa {max_spd} Speed · cân nhắc đập lên +{step}'},
    'sc_stop_heroic_no_spd': {'en': 'Heroic with no Speed: stop while Speed chase is on.',
                              'vi': 'Đồ Heroic không có Speed: nên dừng khi đang bật Săn Speed.'},
    'sc_stop_low_start': {'en': 'Starting Speed is {spd} (< 2): skip for Speed chase.',
                          'vi': 'Speed khởi điểm chỉ {spd} (< 2): bỏ qua khi săn Speed.'},
    'sc_stop_heroic_miss': {'en': 'Missed Speed ({hits}/{done}, Heroic needs 4/4): stop here.',
                            'vi': 'Trượt Speed ({hits}/{done}, Heroic cần 4/4): nên dừng.'},
    'sc_stop_epic_miss': {'en': 'Missed Speed ({hits}/{done}, Epic needs ≥4/5): stop Speed chase.',
                          'vi': 'Trượt Speed ({hits}/{done}, Epic cần ≥4/5): dừng săn Speed.'},
    'sc_stop_epic_miss_keep': {'en': 'Missed Speed ({hits}/{done}, Epic needs ≥4/5), but Equipment Score is still high.',
                               'vi': 'Trượt Speed ({hits}/{done}, Epic cần ≥4/5), nhưng điểm trang bị vẫn cao.'},
    'sc_stop_below_target': {'en': 'Low Speed rolls: max {max_spd} Speed (< target {target}), stop here.',
                             'vi': 'Roll Speed quá thấp: tối đa chỉ đạt {max_spd} Speed (< mốc {target}), nên dừng.'},
    'sc_stop_below_target_keep': {'en': 'Max {max_spd} Speed (< target {target}), but Equipment Score is still high.',
                                  'vi': 'Speed tối đa chỉ {max_spd} (< mốc {target}), nhưng điểm trang bị vẫn cao.'},
    'more_details': {'en': 'Details & Mod Gem', 'vi': 'Chi tiết & Mod Gem'},
    'more_empty': {'en': 'Enter an item to see Fribbels score, roll efficiency and Mod Gem preview.',
                   'vi': 'Nhập món đồ để xem điểm Fribbels, hiệu suất roll và xem thử Mod Gem.'},
    'bulk_more': {'en': 'More details', 'vi': 'Xem thêm'},
    'bulk_more_hide': {'en': 'Hide details', 'vi': 'Ẩn bớt'},
    'details_line': {'en': 'Fribbels: {frib} · Roll eff: {eff}% · Role score: {rscore}',
                     'vi': 'Fribbels: {frib} · Hiệu suất roll: {eff}% · Điểm vai trò: {rscore}'},
    'details_line_no_pct': {'en': 'Fribbels: {frib} · Role score: {rscore}',
                            'vi': 'Fribbels: {frib} · Điểm vai trò: {rscore}'},
    'details_fribbels_only': {'en': 'Fribbels: {frib}', 'vi': 'Fribbels: {frib}'},
    'sim_note_short': {'en': '{trials} simulations · range holds 80% of outcomes',
                       'vi': 'Giả lập {trials} lần · khoảng 80% kết quả'},
    'verdict_note_short': {'en': 'Good ≥ {target} · Great ≥ {great}',
                           'vi': 'Tốt ≥ {target} · Rất tốt ≥ {great}'},
    'check_first': {'en': 'Check the values first.', 'vi': 'Kiểm tra lại các chỉ số trước.'},
    'after_reforge': {'en': 'After reforge: {score}', 'vi': 'Sau khi reforge: {score}'},
    'arch_dps': {'en': 'DPS', 'vi': 'Sát thương'},
    'arch_bruiser': {'en': 'Bruiser', 'vi': 'Đấu sĩ'},
    'arch_support': {'en': 'Support', 'vi': 'Hỗ trợ'},
    'arch_opener': {'en': 'Opener', 'vi': 'Mở giao tranh'},
    'syn_high': {'en': 'High synergy', 'vi': 'Đồng bộ cao'},
    'syn_mid': {'en': 'Fair synergy', 'vi': 'Đồng bộ vừa'},
    'syn_low': {'en': 'Low synergy', 'vi': 'Lệch dòng'},
    'note_flat_right': {'en': 'Flat main stat on right-side gear: skip unless Speed checking.',
                        'vi': 'Đồ bên phải có chỉ số chính cố định: nên bỏ trừ khi săn Speed.'},
    'note_purple_rule': {'en': 'Purple +0: roll mainly if Speed set + 4 Speed, or 3 matching substats.',
                         'vi': 'Đồ Tím +0: chỉ nên đập khi bộ Speed + 4 Speed, hoặc đủ 3 dòng hợp vai trò.'},
    'note_low_start': {'en': 'Low start score ({score} < {min_score}) at +0: risky unless chasing Speed.',
                       'vi': 'Điểm +0 hơi thấp ({score} < {min_score}): cân nhắc trước khi đập nếu không săn Speed.'},
    'note_non_spd_boots': {'en': 'Non-Speed boots: early game usually prefers Speed boots.',
                           'vi': 'Giày không phải Speed: đầu game đa số tướng ưu tiên giày Speed.'},
    'note_set_clash': {'en': 'Substats fit {arch}, which clashes with the {gear_set} set.',
                       'vi': 'Chỉ số hợp {arch}, chưa khớp với bộ {gear_set}.'},
    'note_low_synergy': {'en': 'Only {useful}/{total} substats fit one role: easy to waste charms.',
                         'vi': 'Chỉ có {useful}/{total} dòng hợp 1 vai trò: dễ tốn charm.'},
    'note_niche_set': {'en': '{gear_set} set is niche early game: focus on Speed, Destruction, Immunity or Torrent.',
                       'vi': 'Bộ {gear_set} kén tướng đầu game: ưu tiên Speed, Destruction, Immunity hoặc Torrent.'},
    'note_check_step': {'en': 'Enhance to +{step} first and re-check before going to +15.',
                        'vi': 'Đập lên +{step} rồi kiểm tra lại, chưa nên đập thẳng +15.'},
    'note_stop_action': {'en': 'If skipping: Extract for Conversion mats, or Sell if you need Gold.',
                         'vi': 'Nếu bỏ: Extract lấy nguyên liệu Conversion, hoặc Bán nếu thiếu vàng.'},
    'lbl_mod_preview': {'en': 'Mod Gem preview', 'vi': 'Xem thử Mod Gem'},
    'mod_pick_stat': {'en': 'Target stat…', 'vi': 'Chọn chỉ số…'},
    'mod_preview_line': {'en': 'Lesser: {llo}–{lhi}{unit} (ES {lslo}–{lshi}) · Greater: {glo}–{ghi}{unit} (ES {gslo}–{gshi})',
                         'vi': 'Thường: {llo}–{lhi}{unit} (Điểm {lslo}–{lshi}) · Cao cấp: {glo}–{ghi}{unit} (Điểm {gslo}–{gshi})'},
    'mod_heavy_warn': {'en': 'Warning: 2+ upgrades on this line, modifying loses heavy score.',
                       'vi': 'Cảnh báo: dòng này đã nhảy ≥2 lần, đổi đá sẽ lỗ điểm nặng.'},
    'preset_early': {'en': 'Early {score}', 'vi': 'Đầu {score}'},
    'preset_mid': {'en': 'Mid {score}', 'vi': 'Giữa {score}'},
    'preset_late': {'en': 'Late {score}', 'vi': 'Cuối {score}'},
    'lbl_target': {'en': 'Target score', 'vi': 'Điểm mục tiêu'},
    'lbl_speed_target': {'en': 'Speed', 'vi': 'Speed'},
    'tip_preset_early': {'en': 'Early game target ({score})', 'vi': 'Mục tiêu đầu game ({score})'},
    'tip_preset_mid': {'en': 'Mid game target ({score})', 'vi': 'Mục tiêu giữa game ({score})'},
    'tip_preset_late': {'en': 'Late game target ({score})', 'vi': 'Mục tiêu cuối game ({score})'},
    'adv_keep': {'en': 'Keep enhancing', 'vi': 'Nên cường hoá tiếp'},
    'adv_maybe': {'en': 'Borderline', 'vi': 'Tuỳ bạn'},
    'adv_stop': {'en': 'Stop here', 'vi': 'Nên dừng'},
    'verdict_great': {'en': 'Great', 'vi': 'Rất tốt'},
    'verdict_good': {'en': 'Good', 'vi': 'Tốt'},
    'verdict_weak': {'en': 'Weak', 'vi': 'Yếu'},
    'speed_line': {'en': 'Speed check: {pct} chance to reach {target}+ Speed (max ~{max_spd})',
                   'vi': 'Săn Speed: {pct} cơ hội đạt {target}+ Speed (tối đa ~{max_spd})'},
    'mod_suggest': {'en': 'Mod suggestion: replace {old} (×{rolls}) with {new} (+{lo}–{hi}) for +{gain} {arch} score',
                    'vi': 'Gợi ý Mod: đổi {old} (×{rolls}) sang {new} (+{lo}–{hi}) để tăng +{gain} điểm {arch}'},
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
