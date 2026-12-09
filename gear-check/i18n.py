"""Chữ hiển thị của tool bằng tiếng Anh (mặc định) / tiếng Việt.  t('key', tham_số=...) -> chuỗi theo ngôn ngữ đang
chọn (cùng cách làm với các tool khác của Arkysuite). Tên chỉ số và độ hiếm giữ tiếng Anh như trong game (score.NAMES)."""
import ctypes

LANGUAGES = {'en': 'English', 'vi': 'Tiếng Việt'}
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
    # ------------------------------------------------------------------ trạng thái
    'st_enter': {'en': 'Type an item', 'vi': 'Nhập trang bị'},
    'st_check': {'en': 'Check the values', 'vi': 'Kiểm tra lại giá trị'},
    'st_score': {'en': 'Score {score}', 'vi': 'Điểm {score}'},
    # ------------------------------------------------------------------ nút góc trên
    'tip_unpin': {'en': 'Stop keeping this window above the game', 'vi': 'Thôi giữ cửa sổ này trên game'},
    'tip_pin': {'en': 'Keep this window above the game', 'vi': 'Giữ cửa sổ này trên game'},
    'tip_to_light': {'en': 'Switch to the light theme', 'vi': 'Chuyển sang nền sáng'},
    'tip_to_dark': {'en': 'Switch to the dark theme', 'vi': 'Chuyển sang nền tối'},
    # ------------------------------------------------------------------ thẻ Trang bị
    'card_item': {'en': 'Item', 'vi': 'Trang bị'},
    'btn_clear': {'en': 'Clear', 'vi': 'Xoá'},
    'tip_clear': {'en': 'Clear the main stat, substats and enhancement. Level and rarity stay.',
                  'vi': 'Xoá chỉ số chính, các dòng phụ và mức cường hoá. Cấp và độ hiếm giữ nguyên.'},
    'lbl_level': {'en': 'Gear level', 'vi': 'Cấp trang bị'},
    'lbl_rarity': {'en': 'Rarity', 'vi': 'Độ hiếm'},
    'lbl_enhance': {'en': 'Enhancement', 'vi': 'Cường hoá'},
    'lbl_main': {'en': 'Main stat', 'vi': 'Chỉ số chính'},
    'lbl_subs': {'en': 'Substats', 'vi': 'Chỉ số phụ'},
    'lbl_value': {'en': 'Value', 'vi': 'Giá trị'},
    'lbl_rolls': {'en': 'Rolls', 'vi': 'Số roll'},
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
    # giá trị không thể có: nói rõ đã so với trang bị nào (cấp, độ hiếm, mức cường hoá) và cần kiểm tra gì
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
    # ------------------------------------------------------------------ thẻ Điểm
    'card_score': {'en': 'Score', 'vi': 'Điểm'},
    # thẻ Điểm lúc chưa nhập gì: tool để làm gì
    'score_empty': {'en': "Type an item's stats to see its score and whether it is worth enhancing.",
                    'vi': 'Nhập chỉ số của một món đồ để xem điểm và có nên cường hoá tiếp không.'},
    'check_first': {'en': 'Check the values first.', 'vi': 'Kiểm tra lại các chỉ số trước.'},
    'equipment_score': {'en': 'Equipment Score {score}', 'vi': 'Điểm trang bị {score}'},     # như Equipment Score trong game
    'fribbels_score': {'en': 'Fribbels gear score: {score}', 'vi': 'Gear score của Fribbels: {score}'},
    'after_reforge': {'en': 'After reforge: {score}', 'vi': 'Sau khi reforge: {score}'},
    'sec_future': {'en': 'If you keep enhancing', 'vi': 'Nếu cường hoá tiếp'},
    'sec_target': {'en': 'Against your target', 'vi': 'So với mục tiêu'},
    'lbl_target': {'en': 'Target score', 'vi': 'Điểm mục tiêu'},
    'at15': {'en': 'At +15: usually {median} (from {p10} to {p90})',
             'vi': 'Ở +15: thường được {median} (từ {p10} tới {p90})'},
    'at15_reforged': {'en': 'At +15 and reforged: usually {median} (from {p10} to {p90})',
                      'vi': 'Ở +15 và sau khi reforge: thường được {median} (từ {p10} tới {p90})'},
    'chance': {'en': 'Chance to reach {target}: {pct}', 'vi': 'Khả năng đạt {target}: {pct}'},
    'adv_keep': {'en': 'Keep enhancing', 'vi': 'Nên cường hoá tiếp'},
    'adv_maybe': {'en': 'Borderline', 'vi': 'Tuỳ bạn'},
    'adv_stop': {'en': 'Stop here', 'vi': 'Nên dừng'},
    # các mốc theo số % đang hiện (score.advise): 50% là "Nên cường hoá tiếp", 20% là "Tuỳ bạn"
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
    'need_target': {'en': 'Type a target score.', 'vi': 'Nhập điểm mục tiêu.'},
    'footnote': {'en': 'Score = the Equipment Score the game shows: substats (% stats ×1, Speed ×2, Crit Chance ×1.6, '
                       'Crit Damage ×1.14, flat stats converted) plus the main stat, also converted. The Fribbels gear score '
                       'counts the substats only.',
                 'vi': 'Điểm = Equipment Score mà game hiện: chỉ số phụ (chỉ số % ×1, Speed ×2, Crit Chance ×1.6, '
                       'Crit Damage ×1.14, chỉ số cố định được quy đổi) cộng chỉ số chính (cũng được quy đổi). Gear score của '
                       'Fribbels chỉ tính chỉ số phụ.'},
    # ------------------------------------------------------------------ lỗi
    'error_details': {'en': '{error}\nDetails: logs/app_error.log', 'vi': '{error}\nChi tiết: logs/app_error.log'},
}
