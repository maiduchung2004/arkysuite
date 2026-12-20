"""Chữ hiển thị của tool bằng tiếng Anh (mặc định) / tiếng Việt.  t('key', tham_số=...) -> chuỗi theo ngôn ngữ đang
chọn (cùng cách làm với tool Secret Shop). Tên tướng, tên trang bị và các từ của game (pick, ban, pre-ban, artifact) giữ
tiếng Anh như trong game."""
import os
import sys

LANGUAGES = {'en': 'English', 'vi': 'Tiếng Việt'}

STRINGS = {
    # ------------------------------------------------------------------ trạng thái
    'stage_my_turn': {'en': 'Your turn', 'vi': 'Tới lượt bạn'},
    'stage_opp_turn': {'en': "Opponent's turn", 'vi': 'Lượt đối thủ'},
    'stage_ban': {'en': 'Final ban', 'vi': 'Ban cuối'},
    'stage_ready': {'en': 'Draft finished', 'vi': 'Draft xong'},
    'status_loading': {'en': 'Loading', 'vi': 'Đang tải'},
    'status_no_game': {'en': 'Waiting for the game', 'vi': 'Đang chờ game'},
    'status_hidden': {'en': 'Game minimized', 'vi': 'Game đang thu nhỏ'},
    'status_bad_size': {'en': 'Game window too narrow', 'vi': 'Cửa sổ game quá hẹp'},
    'status_ok': {'en': 'Watching', 'vi': 'Đang theo dõi'},
    'status_video': {'en': 'Video', 'vi': 'Video'},
    'status_ended': {'en': 'Video ended', 'vi': 'Video đã hết'},
    'status_error': {'en': 'Error', 'vi': 'Lỗi'},
    'watch_loading': {'en': 'Preparing the hero pictures', 'vi': 'Đang chuẩn bị ảnh tướng'},
    'watch_no_game': {'en': 'Waiting for the game window', 'vi': 'Đang chờ cửa sổ game'},
    'watch_hidden': {'en': 'The game window is minimized', 'vi': 'Cửa sổ game đang bị thu nhỏ'},
    'watch_bad_size': {'en': 'Game window {w} x {h}: it must be 16:9 or wider',
                       'vi': 'Cửa sổ game {w} x {h}: cần tỉ lệ 16:9 hoặc rộng hơn'},
    'watch_ok': {'en': 'Watching the game ({w} x {h})', 'vi': 'Đang theo dõi game ({w} x {h})'},
    'watch_error': {'en': '{error} (details: logs/app_error.log)', 'vi': '{error} (chi tiết: logs/app_error.log)'},
    'first_start': {'en': 'First start: {part:.0%}', 'vi': 'Lần mở đầu: {part:.0%}'},
    'click_to_correct': {'en': 'Click a card to correct it', 'vi': 'Bấm vào thẻ để sửa'},
    # ------------------------------------------------------------------ 4 nút góc trên
    'tip_sound_turn_off': {'en': 'Turn off the sound when it is your turn', 'vi': 'Tắt âm báo khi tới lượt bạn'},
    'tip_sound_turn_on': {'en': 'Turn on the sound when it is your turn', 'vi': 'Bật âm báo khi tới lượt bạn'},
    'tip_unpin': {'en': 'Stop keeping this window above the game', 'vi': 'Thôi giữ cửa sổ này trên game'},
    'tip_pin': {'en': 'Keep this window above the game', 'vi': 'Giữ cửa sổ này trên game'},
    'tip_show_suggestions': {'en': 'Show only the suggestions', 'vi': 'Chỉ hiện gợi ý'},
    'tip_show_all': {'en': 'Show everything', 'vi': 'Hiện đầy đủ'},
    'tip_to_light': {'en': 'Switch to the light theme', 'vi': 'Chuyển sang nền sáng'},
    'tip_to_dark': {'en': 'Switch to the dark theme', 'vi': 'Chuyển sang nền tối'},
    # ------------------------------------------------------------------ tab
    'tab_draft': {'en': 'Draft', 'vi': 'Draft'},
    'tab_heroes': {'en': 'My heroes', 'vi': 'Tướng của tôi'},
    'tab_record': {'en': 'My record', 'vi': 'Thành tích'},
    'tab_data': {'en': 'Data', 'vi': 'Dữ liệu'},
    'tab_data_busy': {'en': 'Data (updating)', 'vi': 'Dữ liệu (đang cập nhật)'},
    'tab_speed': {'en': 'Speed', 'vi': 'Tốc độ'},
    # ------------------------------------------------------------------ tab Draft
    'card_draft': {'en': 'Draft', 'vi': 'Draft'},
    'card_pairs': {'en': 'Both picks of this turn together', 'vi': 'Cặp tướng pick cùng lượt'},
    'btn_clear': {'en': 'Clear', 'vi': 'Xoá'},
    'btn_mark_banned': {'en': 'Mark as banned', 'vi': 'Đánh dấu bị ban'},
    'tip_first': {'en': 'Click to change who picks first', 'vi': 'Bấm để đổi bên pick trước'},
    'first_me': {'en': 'You pick first', 'vi': 'Bạn pick trước'},
    'first_opp': {'en': 'Opponent picks first', 'vi': 'Đối thủ pick trước'},
    'first_none': {'en': 'Who picks first?', 'vi': 'Ai pick trước?'},
    'help_title': {'en': 'What the numbers mean', 'vi': 'Ý nghĩa các con số'},
    'right_click_hint': {'en': 'Right-click a hero for details', 'vi': 'Chuột phải vào tướng để xem chi tiết'},
    'help': {
        'en': 'Picked / Banned: how often strong players pick or ban this hero in this exact situation (estimate).\n\n'
              'Win: change in the chance to win, in percentage points, compared with the average choice here. Values above '
              '+10 are usually one third to one half too high.\n\n'
              'Ban risk: how often this hero is banned at the end when it can be banned. The third card cannot be banned.\n\n'
              'Matches: number of recorded matches with this hero. Trust small numbers less.\n\n'
              'Second line: the win rate of this hero with an ally or against an opponent, and the number of matches.\n\n'
              'Both picks of this turn together: pairs that strong players take in one turn. The hero that is banned more '
              'often goes to the third card when that card is part of the turn.\n\n'
              'Right-click any hero for gear sets, artifacts, allies and counters.\n\n'
              'Win chance (top of the board): your chance to win with the heroes on the board, from heroes only.\n\n'
              '"first" on an opponent card: how often that hero started real matches with a full turn bar (moved first).\n\n'
              "The numbers come from other players' matches. They do not know your gear, speed or artifacts.",
        'vi': 'Pick / Ban: tỉ lệ người chơi giỏi pick hoặc ban tướng này đúng trong tình huống này (ước tính).\n\n'
              'Thắng: khả năng thắng tăng hay giảm bao nhiêu điểm phần trăm so với lựa chọn trung bình ở đây. Giá trị trên '
              '+10 thường cao hơn thực tế từ một phần ba tới một nửa.\n\n'
              'Rủi ro ban: tỉ lệ tướng này bị ban ở cuối khi nó có thể bị ban. Thẻ thứ ba không bị ban được.\n\n'
              'Số trận: số trận đã ghi có tướng này. Số nhỏ thì nên tin ít hơn.\n\n'
              'Dòng thứ hai: tỉ lệ thắng của tướng này khi đi cùng một đồng đội hoặc khi gặp một đối thủ, và số trận.\n\n'
              'Cặp tướng pick cùng lượt: các cặp người chơi giỏi lấy trong một lượt. Tướng hay bị ban hơn được đặt vào '
              'thẻ thứ ba khi thẻ đó thuộc lượt này.\n\n'
              'Chuột phải vào tướng bất kỳ để xem bộ trang bị, artifact, tướng hợp và tướng khắc chế.\n\n'
              'Khả năng thắng (đầu bàn draft): khả năng thắng của bạn với các tướng trên bàn, chỉ tính theo tướng.\n\n'
              '"đi trước" trên thẻ đối thủ: tỉ lệ tướng đó vào trận với thanh lượt đầy (đi trước) trong các trận thật.\n\n'
              'Các con số lấy từ trận của người chơi khác. Chúng không biết trang bị, tốc độ hay artifact của bạn.'},
    # bàn draft
    'cannot_be_banned': {'en': 'Cannot be banned', 'vi': 'Không bị ban được'},
    'banned': {'en': 'Banned', 'vi': 'Bị ban'},
    'prebans': {'en': 'Pre-bans', 'vi': 'Pre-ban'},
    'side_me': {'en': 'You', 'vi': 'Bạn'},
    'side_opp': {'en': 'Opp.', 'vi': 'Đ.thủ'},
    'my_rank': {'en': 'Your rank', 'vi': 'Hạng bạn'},
    'opp_rank': {'en': 'Opp. rank', 'vi': 'Hạng đ.thủ'},
    'warfare': {'en': 'Warfare', 'vi': 'Warfare'},
    'rank_any': {'en': 'Not set', 'vi': 'Không chọn'},
    'grade_legend': {'en': 'Legend', 'vi': 'Legend'},
    'grade_emperor': {'en': 'Emperor', 'vi': 'Emperor'},
    'grade_warlord': {'en': 'Warlord', 'vi': 'Warlord'},
    'grade_champion': {'en': 'Champion', 'vi': 'Champion'},
    'grade_challenger': {'en': 'Challenger', 'vi': 'Challenger'},
    'grade_master': {'en': 'Master', 'vi': 'Master'},
    'grade_gold': {'en': 'Gold or lower', 'vi': 'Gold trở xuống'},
    'rule_none': {'en': 'No rule', 'vi': 'Không có luật'},
    'rule_heal_shield': {'en': 'Healing and barriers up', 'vi': 'Tăng hồi máu, lá chắn'},
    'rule_dodge_down': {'en': 'Evasion down', 'vi': 'Giảm né tránh'},
    'rule_resist_50': {'en': 'Effect Resistance +50%', 'vi': 'Kháng hiệu ứng +50%'},
    'rule_soulburn': {'en': 'Soul Burn damage up', 'vi': 'Tăng sát thương Soul Burn'},
    'tip_context': {'en': 'Ranks and the Warfare rule change the pick suggestions: players at each rank pick differently,\n'
                          'and some heroes are picked more under a rule.\n'
                          'They do not change the win chance or the suggestions for the last ban.\n'
                          'Warfare rules are used only in matches of Champion and higher.',
                    'vi': 'Hạng và luật Warfare làm đổi gợi ý pick: người chơi mỗi hạng chọn tướng khác nhau,\n'
                          'và có tướng được chọn nhiều hơn khi có luật.\n'
                          'Chúng không làm đổi khả năng thắng và gợi ý ban cuối.\n'
                          'Luật Warfare chỉ có ở trận từ Champion trở lên.'},
    'win_chance': {'en': 'Win chance', 'vi': 'Khả năng thắng'},
    'tip_win': {'en': "Your chance to win with the heroes on the board, from the matches of strong players.\n"
                      "Players' skill, gear and speed are not counted, so use it only as a hint.",
                'vi': 'Khả năng thắng của bạn với các tướng trên bàn, tính từ trận của người chơi giỏi.\n'
                      'Không tính trình độ người chơi, trang bị và tốc độ, nên chỉ để tham khảo.'},
    'first_rate': {'en': '{pct} first', 'vi': '{pct} đi trước'},
    'tip_first_rate': {'en': 'How often this hero started with a full turn bar (moved first) in real matches of the last 30 days.\n'
                             'Skills and artifacts that fill the bar at the start are counted too.',
                       'vi': 'Tỉ lệ tướng này vào trận với thanh lượt đầy (đi trước) trong các trận thật 30 ngày qua.\n'
                             'Có tính cả kỹ năng và artifact làm đầy thanh lượt lúc vào trận.'},
    # tiêu đề cửa sổ chọn tướng, tiêu đề bảng gợi ý
    'pick_me': {'en': 'Your pick #{no}', 'vi': 'Pick #{no} của bạn'},
    'pick_opp': {'en': "Opponent's pick #{no}", 'vi': 'Pick #{no} của đối thủ'},
    'card_me': {'en': 'Your card {n}', 'vi': 'Thẻ {n} của bạn'},
    'card_opp': {'en': "Opponent's card {n}", 'vi': 'Thẻ {n} của đối thủ'},
    'preban_me': {'en': 'Your pre-ban {n}', 'vi': 'Pre-ban {n} của bạn'},
    'preban_opp': {'en': "Opponent's pre-ban {n}", 'vi': 'Pre-ban {n} của đối thủ'},
    # bảng gợi ý (advisor.view)
    'no_data_title': {'en': 'No match data yet', 'vi': 'Chưa có dữ liệu trận'},
    'no_data_note': {'en': 'Open the Data tab and press Update data.', 'vi': 'Mở tab Dữ liệu và bấm Cập nhật dữ liệu.'},
    'preban_title': {'en': 'Pre-ban suggestions', 'vi': 'Gợi ý pre-ban'},
    'preban_note': {'en': 'How often strong players pre-ban each hero.', 'vi': 'Tỉ lệ người chơi giỏi pre-ban từng tướng.'},
    'reading': {'en': 'Reading the draft...', 'vi': 'Đang đọc bàn draft...'},
    'final_ban': {'en': 'Final ban', 'vi': 'Ban cuối'},
    'note_unknown': {'en': 'Some cards are not known. Click them to fill them in.',
                     'vi': 'Có thẻ chưa đọc được. Bấm vào thẻ để điền.'},
    'note_ban': {'en': 'Opponent heroes, best ban first.', 'vi': 'Tướng của đối thủ, nên ban nhất ở trên cùng.'},
    'note_prebans': {'en': 'Add the pre-bans (click an empty slot): the suggestions depend on them.',
                     'vi': 'Hãy thêm pre-ban (bấm vào ô trống để chọn): gợi ý phụ thuộc vào chúng.'},
    'note_prebans_missing': {'en': 'Some pre-bans were not read — click a highlighted slot to choose.',
                             'vi': 'Có ô pre-ban chưa đọc được — bấm vào ô tô màu để chọn.'},
    'tip_preban_missing': {'en': 'Pre-ban not read — click to choose',
                           'vi': 'Chưa đọc được pre-ban — bấm để chọn'},
    'note_guard': {'en': 'This card cannot be banned: good for a hero with a high ban risk.',
                   'vi': 'Thẻ này không bị ban được: hợp với tướng có rủi ro ban cao.'},
    'note_none_mine': {'en': 'None of your heroes fits here. Tick more in My heroes.',
                       'vi': 'Không tướng nào của bạn hợp ở đây. Tích thêm ở tab Tướng của tôi.'},
    'note_no_data': {'en': 'No data for this position.', 'vi': 'Chưa có dữ liệu cho vị trí này.'},
    'note_opp': {'en': 'What strong players pick in their place.', 'vi': 'Người chơi giỏi pick gì ở vị trí của đối thủ.'},
    'reason_with': {'en': 'with {name} {rate} of {count}', 'vi': 'cùng {name} {rate} / {count}'},
    'reason_vs': {'en': 'vs {name} {rate} of {count}', 'vi': 'gặp {name} {rate} / {count}'},
    # tiêu đề cột
    'col_picked': {'en': 'Picked', 'vi': 'Pick'},
    'col_banned': {'en': 'Banned', 'vi': 'Ban'},
    'col_win': {'en': 'Win', 'vi': 'Thắng'},
    'col_ban_risk': {'en': 'Ban risk', 'vi': 'Rủi ro ban'},
    'col_matches': {'en': 'Matches', 'vi': 'Số trận'},
    'col_first': {'en': 'Picking first', 'vi': 'Pick trước'},
    'col_second': {'en': 'Picking second', 'vi': 'Pick sau'},
    'col_met': {'en': 'Met', 'vi': 'Gặp'},
    'col_you_won': {'en': 'You won', 'vi': 'Bạn thắng'},
    'col_used': {'en': 'Used', 'vi': 'Dùng'},
    'col_win_rate': {'en': 'Win rate', 'vi': 'Tỉ lệ thắng'},
    'col_item_win': {'en': 'Win rate', 'vi': 'Thắng'},       # bảng trang bị: cột hẹp, cạnh cột Dùng
    'risk_title': {'en': 'Your heroes, most likely to be banned first', 'vi': 'Tướng của bạn, dễ bị ban nhất ở trước'},
    'on_guard': {'en': 'on card 3, cannot be banned', 'vi': 'ở thẻ 3, không bị ban được'},
    'pairs_hint': {'en': 'Turns where a player picks two heroes show three good pairs here.',
                   'vi': 'Lượt pick hai tướng sẽ hiện ba cặp tốt ở đây.'},
    # ------------------------------------------------------------------ thẻ chi tiết tướng
    'no_hero_matches': {'en': 'No matches with this hero in the data yet.', 'vi': 'Dữ liệu chưa có trận nào với tướng này.'},
    'stat_matches': {'en': 'Matches', 'vi': 'Số trận'},
    'stat_picked_in': {'en': 'Picked in', 'vi': 'Tỉ lệ pick'},
    'stat_win_rate': {'en': 'Win rate', 'vi': 'Tỉ lệ thắng'},
    'stat_ban_risk': {'en': 'Ban risk', 'vi': 'Rủi ro ban'},
    'stat_prebanned': {'en': 'Pre-banned', 'vi': 'Bị pre-ban'},
    'gear_sets': {'en': 'Gear sets', 'vi': 'Bộ trang bị'},
    'artifacts': {'en': 'Artifacts', 'vi': 'Artifact'},
    'gear_from': {'en': 'Gear from {matches} matches of the last 30 days. The fastest hero at the start in {first} of them.',
                  'vi': 'Trang bị lấy từ {matches} trận trong 30 ngày qua. Tướng nhanh nhất lúc vào trận ở {first} số trận đó.'},
    'no_gear': {'en': 'No gear data for this hero yet. Press Update data in the Data tab.',
                'vi': 'Chưa có dữ liệu trang bị của tướng này. Bấm Cập nhật dữ liệu ở tab Dữ liệu.'},
    'good_with': {'en': 'Good with', 'vi': 'Hợp với'},
    'strong_against': {'en': 'Strong against', 'vi': 'Mạnh khi gặp'},
    'weak_against': {'en': 'Weak against', 'vi': 'Yếu khi gặp'},
    'pick_number': {'en': 'Pick number', 'vi': 'Thứ tự pick'},
    'not_enough': {'en': 'Not enough matches.', 'vi': 'Chưa đủ trận.'},
    'rate_of': {'en': '{rate} of {count}', 'vi': '{rate} / {count}'},
    'search': {'en': 'Search', 'vi': 'Tìm'},
    'no_such_hero': {'en': 'No hero matches.', 'vi': 'Không có tướng nào khớp.'},
    'heroes_found': {'en': '{n} found', 'vi': 'Có {n} tướng'},
    # ------------------------------------------------------------------ tab My heroes
    'untick_all': {'en': 'Untick all', 'vi': 'Bỏ tích tất cả'},
    'tick_all': {'en': 'Tick all', 'vi': 'Tích tất cả'},
    'owned_count': {'en': '{n} of {total} heroes', 'vi': '{n} / {total} tướng'},
    'owned_none': {'en': 'Click the heroes you own', 'vi': 'Bấm vào các tướng bạn có'},
    'owned_unreadable': {
        'en': 'Your hero list could not be read ({error}).\nIt was kept as {file}. Please tick your heroes again in My heroes.',
        'vi': 'Không đọc được danh sách tướng của bạn ({error}).\nFile cũ được giữ lại với tên {file}. Hãy tích lại tướng '
              'của bạn ở tab Tướng của tôi.'},
    # ------------------------------------------------------------------ tab Speed
    'speed_first': {'en': 'Who moves first', 'vi': 'Ai đi trước'},
    'speed_mine': {'en': 'Your speed', 'vi': 'Tốc độ của bạn'},
    'speed_enemies': {'en': 'Enemy speeds', 'vi': 'Tốc độ đối thủ'},
    'speed_chance': {'en': 'You move first: {pct}', 'vi': 'Bạn đi trước: {pct}'},
    'speed_sure': {'en': 'Speed for a sure first turn: {speed}', 'vi': 'Tốc độ để chắc chắn đi trước: {speed}'},
    'speed_empty_hint': {'en': 'Type your speed and at least one enemy speed.',
                         'vi': 'Nhập tốc độ của bạn và ít nhất một tốc độ đối thủ.'},
    'speed_note': {'en': 'Battles start with a small random push (up to {cr}%), so with close speeds either one may move first. '
                         'Skills, artifacts or exclusive equipment that add combat readiness at the start are not counted.',
                   'vi': 'Lúc vào trận, thanh lượt được cộng thêm một chút ngẫu nhiên (tới {cr}%), nên tốc độ sát nhau thì ai '
                         'cũng có thể đi trước. Không tính kỹ năng, artifact hay trang bị độc quyền cộng thanh lượt lúc vào trận.'},
    'speed_real': {'en': 'In real matches', 'vi': 'Trong trận thật'},
    'choose_hero': {'en': 'Choose a hero', 'vi': 'Chọn tướng'},
    'h2h_hint': {'en': 'Choose two heroes to see which one usually starts with more combat readiness.',
                 'vi': 'Chọn hai tướng để xem tướng nào thường vào trận với thanh lượt cao hơn.'},
    'h2h_loading': {'en': 'Looking through the matches...', 'vi': 'Đang xem các trận...'},
    'h2h_ahead': {'en': '{b} starts ahead of {a} in {pct} of {n} matches, {a} in {pct_a}',
                  'vi': '{b} vào trận với thanh lượt cao hơn {a} ở {pct} trong số {n} trận, {a} cao hơn ở {pct_a}'},
    'h2h_ties': {'en': 'In {pct} both start with equal combat readiness, so they may move in either order',
                 'vi': 'Ở {pct} số trận đó, hai tướng vào trận với thanh lượt bằng nhau, nên tướng nào cũng có thể '
                       'đi trước tướng kia'},
    'h2h_faster': {'en': '{b} usually starts with about {x}% more combat readiness than {a}',
                   'vi': '{b} thường vào trận với thanh lượt cao hơn {a} khoảng {x}%'},
    'h2h_times': {'en': '{b} usually starts with about {k} times as much combat readiness as {a}',
                  'vi': '{b} thường vào trận với thanh lượt gấp khoảng {k} lần {a}'},
    'h2h_slower': {'en': '{b} usually starts with about {x}% less combat readiness than {a}',
                   'vi': '{b} thường vào trận với thanh lượt thấp hơn {a} khoảng {x}%'},
    'h2h_same': {'en': '{b} usually starts with about the same combat readiness as {a}',
                 'vi': '{b} thường vào trận với thanh lượt gần bằng {a}'},
    'h2h_few': {'en': 'Not enough matches with both heroes (fewer than {n})', 'vi': 'Chưa đủ trận có cả hai tướng (ít hơn {n} trận)'},
    'h2h_source': {'en': 'From {matches} World Arena matches with gear data',
                   'vi': 'Từ {matches} trận World Arena có dữ liệu trang bị'},
    'h2h_source_days': {'en': 'From {matches} World Arena matches with gear data, {start} to {end}',
                        'vi': 'Từ {matches} trận World Arena có dữ liệu trang bị, trong khoảng {start} tới {end}'},
    'h2h_error': {'en': 'The match data could not be read. Details: logs/app_error.log',
                  'vi': 'Không đọc được dữ liệu trận. Chi tiết: logs/app_error.log'},
    # ------------------------------------------------------------------ tab My record
    'my_account': {'en': 'My account', 'vi': 'Tài khoản của tôi'},
    'btn_load': {'en': 'Load', 'vi': 'Tải'},
    'account_hint': {'en': 'Your player name, your account number, or the address of your record page on epic7.onstove.com/gg',
                     'vi': 'Tên người chơi, mã số tài khoản, hoặc địa chỉ trang thành tích của bạn trên epic7.onstove.com/gg'},
    'results': {'en': 'Results', 'vi': 'Kết quả'},
    'all_matches': {'en': 'All matches', 'vi': 'Mọi trận'},
    'when_first': {'en': 'When you pick first', 'vi': 'Khi bạn pick trước'},
    'when_second': {'en': 'When you pick second', 'vi': 'Khi bạn pick sau'},
    'record_loading': {'en': 'Loading from the official match history...', 'vi': 'Đang tải từ lịch sử đấu chính thức...'},
    'record_no_answer': {'en': 'The official match history did not answer. Try again later. Details: logs/app_error.log',
                         'vi': 'Lịch sử đấu chính thức không trả lời. Hãy thử lại sau. Chi tiết: logs/app_error.log'},
    'record_rate': {'en': '{rate}   {won} of {n}', 'vi': '{rate}   {won} / {n}'},
    'no_matches': {'en': 'No matches', 'vi': 'Chưa có trận'},
    'record_saved': {'en': '{games} matches saved, {start} to {end}.', 'vi': 'Đã lưu {games} trận, từ {start} tới {end}.'},
    'record_season': {'en': ' Official total for {name}: {won} won, {lost} lost.',
                      'vi': ' Tổng chính thức của {name}: thắng {won}, thua {lost}.'},
    'this_season': {'en': 'This season', 'vi': 'Mùa này'},
    'record_none': {'en': 'No World Arena matches found for this account yet.',
                    'vi': 'Chưa thấy trận World Arena nào của tài khoản này.'},
    'your_heroes': {'en': 'Your heroes', 'vi': 'Tướng của bạn'},
    'hardest': {'en': 'Hardest opponents', 'vi': 'Đối thủ khó nhất'},
    'hardest_empty': {'en': 'Heroes you fought at least {n} times appear here.',
                      'vi': 'Tướng bạn đã gặp ít nhất {n} lần sẽ hiện ở đây.'},
    'mine_empty': {'en': 'Heroes you picked appear here.', 'vi': 'Tướng bạn đã chọn sẽ hiện ở đây.'},
    'err_no_list': {'en': 'The official site has no player list for {server} yet. Use your account number.',
                    'vi': 'Trang chính thức chưa có danh sách người chơi của {server}. Hãy dùng mã số tài khoản.'},
    'err_list_too_large': {'en': 'The player list for {server} is too large to search by name. Enter your account number instead.',
                           'vi': 'Danh sách người chơi của {server} quá lớn để tìm theo tên. Hãy nhập mã số tài khoản.'},
    'err_list_failed': {'en': 'Could not load the player list for {server}. Try again, or enter your account number.',
                        'vi': 'Không tải được danh sách người chơi của {server}. Hãy thử lại, hoặc nhập mã số tài khoản.'},
    'err_no_player': {'en': 'No player called {name} on {server}.', 'vi': 'Không có người chơi tên {name} ở {server}.'},
    'err_unknown_account': {'en': 'The official site does not know this account on this server.',
                            'vi': 'Trang chính thức không có tài khoản này ở server này.'},
    # ------------------------------------------------------------------ tab Data
    'match_data': {'en': 'Match data', 'vi': 'Dữ liệu trận'},
    'data_hint': {'en': 'New matches come from the official match history. You can keep playing while it runs. '
                        'If it is stopped, the next update continues from there.',
                  'vi': 'Trận mới lấy từ lịch sử đấu chính thức. Bạn vẫn chơi bình thường trong lúc tải. '
                        'Nếu dừng giữa chừng, lần cập nhật sau sẽ làm tiếp từ đó.'},
    'auto_update': {'en': 'Update by itself when the last update is more than {days} days old',
                    'vi': 'Tự cập nhật khi lần cập nhật trước đã quá {days} ngày'},
    'btn_update': {'en': 'Update data', 'vi': 'Cập nhật dữ liệu'},
    'btn_stop': {'en': 'Stop', 'vi': 'Dừng'},
    'btn_drafts': {'en': 'Open recorded drafts', 'vi': 'Mở các trận draft đã ghi'},
    'advanced': {'en': 'Advanced', 'vi': 'Nâng cao'},
    'players_label': {'en': 'How many players', 'vi': 'Số người chơi'},
    'players': {'en': '{n} players, about {minutes} minutes', 'vi': '{n} người chơi, khoảng {minutes} phút'},
    'lang_label': {'en': 'Language', 'vi': 'Ngôn ngữ'},
    'data_summary': {'en': '{matches} matches, {start} to {end}. Last update: {when}.',
                     'vi': '{matches} trận, từ {start} tới {end}. Cập nhật lần cuối: {when}.'},
    'data_none': {'en': 'No match data yet. Press Update data.', 'vi': 'Chưa có dữ liệu trận. Bấm Cập nhật dữ liệu.'},
    'date': {'en': '%d %b %Y', 'vi': '%#d/%#m/%Y'},
    'step_art': {'en': 'Getting hero names and pictures', 'vi': 'Đang tải tên và ảnh tướng'},
    'step_matches': {'en': 'Collecting matches', 'vi': 'Đang thu thập trận'},
    'step_learn': {'en': 'Learning from the matches', 'vi': 'Đang học từ các trận'},
    'step_failed': {'en': '{step}: failed, see the last lines above. The previous data still works.',
                    'vi': '{step}: lỗi, xem các dòng cuối ở trên. Dữ liệu cũ vẫn dùng được.'},
    'update_stopped': {'en': 'Stopped. The next update continues from here.',
                       'vi': 'Đã dừng. Lần cập nhật sau sẽ làm tiếp từ đây.'},
    'update_done': {'en': 'Done.', 'vi': 'Xong.'},
    # ------------------------------------------------------------------ đóng, lỗi
    'close_updating': {'en': 'The data update is still running. Close anyway? The next update continues from here.',
                       'vi': 'Đang cập nhật dữ liệu. Vẫn đóng? Lần cập nhật sau sẽ làm tiếp từ đây.'},
    'error_details': {'en': '{error}\nDetails: logs/app_error.log', 'vi': '{error}\nChi tiết: logs/app_error.log'},
}

# watch.py / advisor.py chạy riêng (không qua app.py) vẫn cần thư mục shared/ để nạp lang
_SHARED = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'shared')
if _SHARED not in sys.path:
    sys.path.append(_SHARED)
from lang import Lang, detect   # noqa: E402,F401  (detect: app.py gọi i18n.detect())

_lang = Lang(STRINGS, LANGUAGES)
t, set_language, get_language = _lang.t, _lang.set_language, _lang.get_language
