"""Giao diện Gear Check: cùng kiểu với các tool Epic Seven khác (ui_style.py). Chữ trên giao diện: tiếng Anh hoặc tiếng Việt
(i18n.py).

    pythonw app.py                          # chạy riêng
    pythonw app.py --embed <khung> <màu>    # trong cửa sổ chung Arkysuite

Người chơi gõ chỉ số của một trang bị (thẻ Trang bị; tool tự tính giá trị chỉ số chính); thẻ Điểm hiện Equipment Score như trong
game, điểm sau khi reforge (đồ cấp 85 ở +15) và, nếu chưa tới +15, kết quả giả lập các lần cường hoá còn lại kèm lời khuyên có nên cường hoá tiếp không (score.py).
Đọc trang bị từ cửa sổ game: để sau.
"""
import argparse
import ctypes
import datetime
import json
import os
import sys
import tempfile
import tkinter as tk
import traceback
from tkinter import messagebox, ttk

sys.path.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'shared'))     # phần dùng chung của các tool
import i18n
import numfmt
import report
import score
from hub_link import TOOL_SIZE, VERSION, EmbeddedRoot
from i18n import t
from ui_style import PALETTES, THEME_ICON, IconBar, Skin, Tip, dark_title_bar, mix, on_screen

APP_TITLE = 'Gear Check'
FONT = 'Segoe UI'
HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get('ARKYSUITE_DATA') or HERE         # bản .exe của Arkysuite: %LOCALAPPDATA%\Arkysuite\gear-check
SETTINGS = os.path.join(DATA, 'settings.json')
LOGS = os.path.join(DATA, 'logs')
REPORT_KEY = 'gear-check'                   # khoá của tool trong báo lỗi (shared/report.py): tên file báo lỗi, cửa sổ báo lỗi
# cài đặt đang dùng cho file báo lỗi (report.make_zip đọc từ file): file tạm, ghi đè mỗi lần, không nằm cạnh file báo lỗi
REPORT_SETTINGS = os.path.join(tempfile.gettempdir(), 'Arkysuite-gear-check-settings.txt')
ROWS = 4                                    # số dòng chỉ số phụ
ITEM_W = 400                                # px ở tỉ lệ 100 %: độ rộng thẻ Trang bị
NONE = '—'                                  # dòng chỉ số phụ chưa chọn chỉ số (gạch dài, chữ mờ: 'Unset.Card.TCombobox')
TRIALS = 5000                               # số lần cường hoá giả lập
GREAT_MARGIN = 10                           # đã xong: từ mục tiêu + chừng này điểm trở lên là "Rất tốt"
DEBOUNCE = 200                              # mili giây: gõ xong chừng này mới tính lại
ADVICE = {score.KEEP: 'ok', score.MAYBE: 'warn', score.STOP: 'bad'}            # màu nhãn lời khuyên
VERDICT = {'great': 'ok', 'good': 'accent', 'weak': 'bad'}
EMPTY_ITEM = {'level': 85, 'rarity': 'Epic', 'enhance': 0, 'main': None, 'subs': [{'stat': None, 'value': None}] * ROWS}
# target_score: điểm mục tiêu theo Equipment Score của game (khoá mới: 'target' cũ là gear score của Fribbels, thấp hơn ~25)
DEFAULTS = {'theme': 'dark', 'topmost': False, 'language': None, 'pos': None, 'target_score': 85,
            'item': EMPTY_ITEM}             # language None: theo ngôn ngữ của Windows


# ---------------------------------------------------------------- cài đặt
def clean_item(got):
    """Trang bị đã lưu; giá trị sai kiểu hoặc lạ thì dùng giá trị của trang bị trống."""
    got = got if isinstance(got, dict) else {}
    subs = got.get('subs') if isinstance(got.get('subs'), list) else []
    subs = [s if isinstance(s, dict) else {} for s in subs[:ROWS]] + [{}] * (ROWS - len(subs[:ROWS]))
    number = lambda x, low, high: type(x) is int and low <= x <= high
    enhance = got.get('enhance') if number(got.get('enhance'), 0, score.MAX_ENHANCE) else 0
    # cấp: đúng kiểu int (85.0 == 85 nhưng '85.0' trong ô Cấp làm int() lỗi lúc mở tool); cường hoá: về mốc ngay dưới
    # (ô Cường hoá chỉ có các mốc +0, +3, … +15)
    return {'level': got.get('level') if type(got.get('level')) is int and got.get('level') in score.LEVELS else 85,
            'rarity': got.get('rarity') if got.get('rarity') in score.RARITIES else 'Epic',
            'enhance': enhance - enhance % score.ROLL_EVERY,
            'main': got.get('main') if got.get('main') in score.STATS else None,
            'subs': [{'stat': s.get('stat') if s.get('stat') in score.STATS else None,
                      'value': s.get('value') if number(s.get('value'), 1, 9999) else None} for s in subs]}


def load_settings(path=SETTINGS):
    """Giá trị sai kiểu hoặc lạ thì dùng mặc định."""
    try:
        with open(path, encoding='utf-8') as f:
            got = json.load(f)
    except (OSError, ValueError):
        got = {}
    got = got if isinstance(got, dict) else {}
    pos, target = got.get('pos'), got.get('target_score')
    known = lambda x, names: isinstance(x, str) and x in names        # list / dict không băm được: `in` dict sẽ lỗi
    good = {'theme': known(got.get('theme'), PALETTES), 'topmost': type(got.get('topmost')) is bool,
            'language': known(got.get('language'), i18n.LANGUAGES),
            'pos': isinstance(pos, list) and len(pos) == 2 and all(type(x) is int for x in pos),
            'target_score': 'target_score' in got and (target is None or (type(target) is int and 0 < target < 1000)),  # None: trống
            'item': 'item' in got}
    cfg = {k: got[k] if good[k] else v for k, v in DEFAULTS.items()}
    cfg['item'] = clean_item(cfg['item'])
    return cfg


def save_settings(cfg, path=SETTINGS):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + '.part', 'w', encoding='utf-8') as f:
        json.dump(cfg, f, indent=1)
    os.replace(path + '.part', path)


def log_error(text):
    os.makedirs(LOGS, exist_ok=True)
    with open(os.path.join(LOGS, 'app_error.log'), 'a', encoding='utf-8') as f:
        f.write(f'--- {datetime.datetime.now():%Y-%m-%d %H:%M:%S}\n{text}\n')


last_error = ''         # lỗi bất ngờ gần nhất trong lần chạy này (report_error), cho báo lỗi


def error_text(exc, val, tb):
    """Lỗi cho báo lỗi: dòng "loại lỗi: lời nhắn" rồi 3 khung gọi cuối (report.scrub che đường dẫn trước khi gửi)."""
    return (''.join(traceback.format_exception_only(exc, val))
            + ''.join(traceback.format_list(traceback.extract_tb(tb)[-3:]))).rstrip()


def log_tail():
    """Phần cuối của logs/app_error.log (log duy nhất của tool) cho báo lỗi (report chỉ giữ 30 dòng cuối); '' nếu chưa có."""
    try:
        with open(os.path.join(LOGS, 'app_error.log'), 'rb') as f:
            f.seek(max(0, f.seek(0, 2) - 64_000))
            return f.read().decode('utf-8', errors='replace')
    except OSError:
        return ''


# ---------------------------------------------------------------- tính toán
def chance_text(p):
    """Khả năng p -> (chữ hiện trên cửa sổ, lời khuyên). Lời khuyên chọn theo đúng số % nguyên đang hiện (numfmt.percent;
    '<1%' tính là 1, '>99%' là 99), để '20%' không bao giờ đứng cạnh 'Nên dừng' và '50%' luôn là 'Nên cường hoá tiếp'."""
    text = numfmt.percent(p)
    return text, score.advise(float(text.strip('<>%')))


def evaluate(item, target):
    """Kết quả cho trang bị `item` (dạng clean_item) và điểm mục tiêu `target` (None = chưa nhập). Trả về dict:
    state: 'incomplete' (còn thiếu) / 'bad' (nhập sai, chưa tính được) / 'ok'; hint: (khoá chữ, tham số) hoặc None;
    marks: tên các ô cần sửa (viền đỏ): 'rarity', 'enhance', 'main', 'stat<dòng>', 'value<dòng>';
    rolls: {số dòng: số lần roll}; main_shown: (chỉ số chính, giá trị như game hiện) hoặc None; khi 'ok' thêm score
    (Equipment Score), fribbels (gear score của Fribbels), odd, level, enhance. Có giá trị không thể có (odd): chỉ có điểm
    hiện tại, không đoán số roll, không giả lập, không có khả năng, lời khuyên hay đánh giá. Còn lại: reforged (cấp 85 ở
    +15), sim + chance + pct + advice (chưa tới +15) hoặc final + verdict (đã +15)."""
    level, rarity, main = item['level'], item['rarity'], item['main']
    enhance = score.MAX_ENHANCE if level == score.REFORGED_LEVEL else item['enhance']
    need = score.expected_subs(rarity, enhance)
    rows = item['subs']
    chosen = [r['stat'] for r in rows if r['stat']]
    filled = [(i, r['stat'], r['value']) for i, r in enumerate(rows) if r['stat'] and r['value']]
    view = {'state': 'incomplete', 'hint': None, 'rolls': {}, 'marks': set(),
            'main_shown': (main, score.main_shown(main, level, enhance)) if main else None}
    same = {f'stat{i}' for i, r in enumerate(rows) if r['stat'] and (r['stat'] == main or chosen.count(r['stat']) > 1)}
    if same:                                        # trùng chỉ số chính hoặc trùng nhau: tô đỏ các ô trùng
        view.update(state='bad', hint=('hint_same', {}), marks=same | ({'main'} if main in chosen else set()))
        return view
    if len(chosen) > need:                          # nhiều chỉ số phụ hơn độ hiếm và mức cường hoá cho phép
        key = 'hint_too_many_one' if need == 1 else 'hint_too_many'
        view.update(state='bad', hint=(key, {'rarity': rarity, 'enhance': enhance, 'n': need}), marks={'rarity', 'enhance'})
        return view
    if any(r['value'] and not r['stat'] for r in rows):     # có giá trị mà chưa chọn chỉ số
        view['hint'] = ('hint_pick_stat', {})
        return view
    if not main or len(filled) < need:
        if not main:
            key = 'hint_fill_main' if len(filled) == need else 'hint_fill_one' if need == 1 else 'hint_fill'
        else:
            key = 'hint_fill_subs_one' if need == 1 else 'hint_fill_subs'
        view['hint'] = (key, {'n': need})
        return view
    subs = [(s, v) for _, s, v in filled]
    rolls, odd = score.infer_rolls(subs, rarity, enhance, level)
    view.update(state='ok', odd=odd, score=score.game_score(main, subs, level, enhance), fribbels=score.fribbels_score(subs),
                level=level, enhance=enhance)
    if odd:                     # giá trị không thể có: không kết luận gì từ chúng, chỉ nói cần kiểm tra gì
        where = {'level': level, 'rarity': rarity, 'enhance': enhance}
        wrong = score.misfits(subs, rarity, enhance, level)
        # các mốc roll khác mốc đã chọn (+0, +3, … +15; giá trị chỉ đổi ở các mốc này, nên thử chúng là đủ) mà trang bị ở đó
        # có đúng số chỉ số phụ đã nhập (Heroic +12 có 4, không phải 3); đồ cấp 90 luôn ở +15, không có mốc nào khác
        steps = [] if level == score.REFORGED_LEVEL else [
            e for e in range(0, score.MAX_ENHANCE + 1, score.ROLL_EVERY)
            if e // score.ROLL_EVERY != enhance // score.ROLL_EVERY and score.expected_subs(rarity, e) == len(subs)]
        if any(not score.infer_rolls(subs, rarity, e, level)[1] for e in steps):
            # cả bộ khớp với một mức cường hoá khác (món đã cường hoá nhập lúc ô Cường hoá còn +0 sau Xoá, món +0 nhập lúc ô
            # còn +15 của món trước): ô sai là Cường hoá, không tô đỏ các giá trị đúng
            view.update(hint=('hint_odd', where), marks={'enhance'})
        elif wrong:
            # không mức cường hoá nào khớp, có giá trị không khớp với số lần roll nào: nói tên chỉ số, tô đỏ ô đó
            _, stat, value = filled[wrong[0]]
            view.update(hint=('hint_odd_stat', dict(where, stat=score.NAMES[stat], value=numfmt.number(value))),
                        marks={f'value{filled[j][0]}' for j in wrong})
        else:
            # từng giá trị đều có thể có mà cả bộ không khớp với mức cường hoá nào (ví dụ cần nhiều lần nâng hơn trang bị +15
            # có): đổi Cường hoá không giúp gì, tô đỏ mọi giá trị; chữ của 'hint_odd_reforged' chỉ bảo kiểm tra các giá trị,
            # không nhắc mức cường hoá
            view.update(hint=('hint_odd_reforged', where), marks={f'value{i}' for i, _, _ in filled})
        return view
    view['rolls'] = {i: n for (i, _, _), n in zip(filled, rolls)}
    if level == score.REFORGE_LEVEL and enhance >= score.MAX_ENHANCE:
        view['reforged'] = score.final_score(main, subs, rolls, level, enhance)
    if enhance < score.MAX_ENHANCE:
        sims = score.simulate(main, subs, rarity, enhance, level, trials=TRIALS)
        view['sim'] = {'median': score.percentile(sims, 50), 'p10': score.percentile(sims, 10),
                       'p90': score.percentile(sims, 90), 'reforged': level == score.REFORGE_LEVEL}
        if target is not None:
            view['chance'] = score.chance(sims, target)
            view['pct'], view['advice'] = chance_text(view['chance'])
    else:
        view['final'] = view.get('reforged', view['score'])
        if target is not None:
            view['verdict'] = ('great' if view['final'] >= target + GREAT_MARGIN else 'good' if view['final'] >= target
                               else 'weak')
    return view


# ---------------------------------------------------------------- cửa sổ chính
class App:
    current = None          # cửa sổ Gear Check đang mở: report_error mời báo lỗi trên cửa sổ này

    def __init__(self, root, settings=SETTINGS):
        self.root, self.settings_path = root, settings
        self.cfg = load_settings(settings)
        self.hub = root if isinstance(root, EmbeddedRoot) else None       # đang nằm trong cửa sổ chung Arkysuite
        alone = not self.hub and root.state() != 'withdrawn'               # cửa sổ đã ẩn sẵn (test) thì để ẩn
        if alone:
            root.withdraw()             # chạy riêng: dựng xong mới hiện, cửa sổ hiện một lần đã đủ cỡ (không loé, không đổi cỡ)
        if self.hub:
            self.cfg['theme'], self.hub.on_theme = self.hub.theme, self.set_theme
            self.cfg['language'], self.hub.on_language = self.hub.language or self.cfg['language'], self.set_language
        if self.cfg['theme'] not in PALETTES:
            self.cfg['theme'] = 'dark'
        i18n.set_language(self.cfg['language'] or i18n.detect())
        self._texts = []                            # (widget, khoá chữ, tham số): đổi chữ khi đổi ngôn ngữ
        self.calc_job, self.loading = None, True
        self.view = {'state': 'incomplete', 'hint': None, 'rolls': {}}
        # Báo lỗi / Góp ý (shared/report.py): hai nút ở góc trên và lời mời báo lỗi sau một lỗi bất ngờ (report_error)
        self.ctx = {'tool': APP_TITLE, 'key': REPORT_KEY, 'version': VERSION, 'data': DATA, 'details': self.report_details,
                    'last_error': lambda: last_error, 'log_tail': log_tail, 'make_file': self.report_files,
                    'pictures': None, 'busy': lambda: False, 'latest': report.latest_known}
        root.title(APP_TITLE)
        root.resizable(False, False)
        if on_screen(self.cfg['pos']):
            root.geometry('+{}+{}'.format(*self.cfg['pos']))
        self.style = ttk.Style(root)
        self.style.theme_use('clam')
        self.skin = Skin(root, self.style)
        self.skin.apply(self.palette())
        self.build()
        self.show_item(self.cfg['item'])
        self.target_var.set('' if self.cfg['target_score'] is None else str(self.cfg['target_score']))
        self.loading = False
        self.apply_theme()
        self.recalc()
        px = self.skin.px
        self.root.minsize(px(TOOL_SIZE[0]), px(TOOL_SIZE[1]))       # cỡ chung, cố định của mọi tool
        if alone:
            root.deiconify()            # thanh tiêu đề tối đặt lúc còn ẩn (apply_theme) vẫn giữ
        root.protocol('WM_DELETE_WINDOW', self.close)
        App.current = self

    def palette(self):
        return PALETTES[self.cfg['theme']]

    # ------------------------------------------------------------ dựng giao diện
    def build(self):
        px = self.skin.px
        main = ttk.Frame(self.root, padding=(px(12), px(8), px(12), px(10)))
        main.pack(fill='both', expand=True)
        head = ttk.Frame(main)
        head.pack(fill='x', pady=(0, px(8)))
        self.pill = ttk.Label(head, style='muted.Pill.TLabel')
        self.pill.pack(side='left')
        # nút cố định góc trên bên phải như mọi tool của Arkysuite; tool này không có âm báo và không thu gọn: chỉ giữ ghim
        # (giữ cửa sổ trên game) và màu nền, cùng các nút liên kết chung (GitHub, Báo lỗi, Góp ý, Ủng hộ)
        self.icons = IconBar(head, self.skin, {'sound': lambda: None, 'pin': self.toggle_topmost, 'size': lambda: None,
                                               'theme': self.toggle_theme},
                             dict.fromkeys(IconBar.ORDER, ''), lang=i18n.get_language,
                             report=self.open_report)
        for key in ('sound', 'size'):
            self.icons.buttons[key].pack_forget()
        self.icons.frame.pack(side='right')
        body = ttk.Frame(main)
        body.pack(fill='both', expand=True)
        self.build_item(body, px)
        self.build_score(body, px)

    def _tr(self, widget, key, **kw):
        """Đặt chữ cho widget theo ngôn ngữ đang dùng và ghi nhớ để đổi khi đổi ngôn ngữ."""
        self._texts.append((widget, key, kw))
        widget.configure(text=t(key, **kw))
        return widget

    def card(self, parent, key, **pack):
        """Khung bo góc có dòng tiêu đề (khoá chữ, '' = tool tự đặt). Trả về (khung, dòng tiêu đề, nhãn tiêu đề, phần thân)."""
        px = self.skin.px
        frame = ttk.Frame(parent, style='Card.TFrame', padding=(px(12), px(8), px(12), px(10)))
        frame.pack(fill='both', **pack)
        head = ttk.Frame(frame, style='CardInner.TFrame')
        head.pack(fill='x', pady=(0, px(6)))
        label = ttk.Label(head, style='Section.TLabel')
        label.pack(side='left')
        if key:
            self._tr(label, key)
        body = ttk.Frame(frame, style='CardInner.TFrame')
        body.pack(fill='both', expand=True)
        return frame, head, label, body

    def combo(self, parent, values, width):
        # height: danh sách thả xuống hiện đủ mọi dòng (mặc định của Tk là 10: +10..+15, Defense, Health phải cuộn mới thấy)
        box = ttk.Combobox(parent, values=values, state='readonly', width=width, height=len(values), style='Card.TCombobox')
        box.bind('<<ComboboxSelected>>', lambda e: (box.selection_clear(), self.changed()))
        self.boxes.append(box)
        return box

    def build_item(self, parent, px):
        """Thẻ Trang bị: cấp, độ hiếm, cường hoá, chỉ số chính và 4 dòng chỉ số phụ (chỉ số, giá trị, số lần roll)."""
        self.boxes = []                             # mọi ô chọn: tô màu danh sách thả xuống theo nền
        column = ttk.Frame(parent, width=px(ITEM_W))      # rộng cố định: gõ / đổi ngôn ngữ không làm thẻ co giãn
        column.pack(side='left', fill='y')
        column.pack_propagate(False)
        _, head, _, body = self.card(column, 'card_item', expand=True)
        self.clear_btn = self._tr(ttk.Button(head, style='Card.TButton', command=self.clear), 'btn_clear')
        self.clear_btn.pack(side='right')
        self.clear_tip = Tip(self.clear_btn, t('tip_clear'))        # nói rõ nút xoá gì, giữ gì
        grid = ttk.Frame(body, style='CardInner.TFrame')
        grid.pack(fill='x')
        names = [score.NAMES[s] for s in score.STATS]
        self.level_box = self.combo(grid, [str(n) for n in score.LEVELS], 8)
        self.rarity_box = self.combo(grid, list(score.RARITIES), 8)
        self.enhance_box = self.combo(grid, [f'+{n}' for n in score.ENHANCE_STEPS], 8)      # chỉ các mốc +0, +3, … +15
        self.main_box = self.combo(grid, names, 22)
        for row, (key, box) in enumerate((('lbl_level', self.level_box), ('lbl_rarity', self.rarity_box),
                                          ('lbl_enhance', self.enhance_box), ('lbl_main', self.main_box))):
            self._tr(ttk.Label(grid, style='Card.TLabel'), key).grid(row=row, column=0, sticky='w', padx=(0, px(12)),
                                                                     pady=px(2))
            box.grid(row=row, column=1, sticky='w', pady=px(2))
        # giá trị chỉ số chính do tool tính (theo cấp, chỉ số và mức cường hoá), như game hiện: không có ô nhập
        self.main_value = ttk.Label(grid, style='Card.TLabel')
        self.main_value.grid(row=3, column=2, sticky='w', padx=(px(8), 0), pady=px(2))
        table = ttk.Frame(body, style='CardInner.TFrame')
        table.pack(fill='x', pady=(px(14), 0))
        self._tr(ttk.Label(table, style='CardStrong.TLabel'), 'lbl_subs').grid(row=0, column=0, sticky='w')
        self._tr(ttk.Label(table, style='CardMuted.TLabel'), 'lbl_value').grid(row=0, column=1, columnspan=2, sticky='w',
                                                                                padx=(px(8), 0))
        self._tr(ttk.Label(table, style='CardMuted.TLabel'), 'lbl_rolls').grid(row=0, column=3, sticky='w',
                                                                                padx=(px(10), 0))
        # chỉ nhận chữ số mà int() đọc được: isdigit() nhận cả '²', '①' làm int() lỗi sau mỗi lần ngừng gõ
        check = (self.root.register(lambda text: text == '' or (text.isdecimal() and len(text) <= 4)), '%P')
        self.rows = []
        for i in range(ROWS):
            box = self.combo(table, [NONE] + names, 22)
            box.grid(row=i + 1, column=0, sticky='w', pady=px(2))
            var = tk.StringVar(self.root)
            entry = ttk.Entry(table, textvariable=var, width=6, justify='right', validate='key', validatecommand=check)
            entry.grid(row=i + 1, column=1, sticky='w', padx=(px(8), 0), pady=px(2))
            var.trace_add('write', lambda *_: self.changed())
            unit = ttk.Label(table, style='CardMuted.TLabel', width=2)
            unit.grid(row=i + 1, column=2, sticky='w', padx=(px(3), 0))
            rolls = ttk.Label(table, style='CardMuted.TLabel')
            rolls.grid(row=i + 1, column=3, sticky='w', padx=(px(10), 0))
            self.rows.append({'box': box, 'var': var, 'entry': entry, 'unit': unit, 'rolls': rolls})
        self.hint = ttk.Label(body, style='CardMuted.TLabel', justify='left', wraplength=px(360))
        self.hint.pack(anchor='w', pady=(px(10), 0))
        # ngôn ngữ: chỉ khi tool chạy riêng (trong cửa sổ chung: đổi ngôn ngữ ở menu dưới Arky)
        row = ttk.Frame(body, style='CardInner.TFrame')
        self._tr(ttk.Label(row, style='Card.TLabel'), 'lang_label').pack(side='left', padx=(0, px(8)))
        self.lang_box = self.combo(row, list(i18n.LANGUAGES.values()), 12)
        self.lang_box.unbind('<<ComboboxSelected>>')
        self.lang_box.bind('<<ComboboxSelected>>', lambda e: self.set_language(list(i18n.LANGUAGES)[self.lang_box.current()]))
        self.lang_box.current(list(i18n.LANGUAGES).index(i18n.get_language()))
        self.lang_box.pack(side='left')
        if not self.hub:
            row.pack(side='bottom', anchor='w', pady=(px(10), 0))

    def build_score(self, parent, px):
        """Thẻ Điểm: điểm hiện tại, sau khi reforge, và phần "Nếu cường hoá tiếp" / "So với mục tiêu"."""
        _, _, _, body = self.card(parent, 'card_score', side='left', expand=True, padx=(px(8), 0))
        # độ rộng thật bên trong thẻ Điểm (cửa sổ cố định cỡ TOOL_SIZE): 1096 - lề cửa sổ 12 + 12 - thẻ Trang bị 400 - khe 8
        # - lề trong thẻ 12 + 12 = 640 px ở tỉ lệ 100 %; tính theo từng px() như lúc dựng để khớp cả ở tỉ lệ khác
        wrap = px(TOOL_SIZE[0]) - 2 * px(12) - px(ITEM_W) - px(8) - 2 * px(12)
        self._tr(ttk.Label(body, style='CardMuted.TLabel', justify='left', wraplength=wrap), 'footnote').pack(
            side='bottom', anchor='w', pady=(px(10), 0))
        self.empty = ttk.Label(body, style='CardBody.TLabel', justify='left', wraplength=wrap)     # chữ theo trạng thái: render()
        self.score_label = ttk.Label(body, style='Score.TLabel')
        self.reforge_label = ttk.Label(body, style='Big.TLabel')
        self.fribbels_label = ttk.Label(body, style='CardMuted.TLabel')     # gear score của Fribbels: dòng nhỏ để so
        self.plan = ttk.Frame(body, style='CardInner.TFrame')
        ttk.Separator(self.plan).pack(fill='x', pady=(0, px(10)))
        self.plan_title = ttk.Label(self.plan, style='Section.TLabel')
        self.plan_title.pack(anchor='w')
        row = ttk.Frame(self.plan, style='CardInner.TFrame')
        row.pack(anchor='w', pady=(px(6), px(8)))
        self._tr(ttk.Label(row, style='Card.TLabel'), 'lbl_target').pack(side='left', padx=(0, px(8)))
        check = (self.root.register(lambda text: text == '' or (text.isdecimal() and len(text) <= 3)), '%P')
        self.target_var = tk.StringVar(self.root)
        self.target_entry = ttk.Entry(row, textvariable=self.target_var, width=5, justify='right', validate='key',
                                      validatecommand=check)
        self.target_entry.pack(side='left')
        self.target_var.trace_add('write', lambda *_: self.changed())
        self.line1 = ttk.Label(self.plan, style='CardBody.TLabel', justify='left', wraplength=wrap)
        self.line2 = ttk.Label(self.plan, style='CardBody.TLabel', justify='left', wraplength=wrap)
        self.advice = ttk.Label(self.plan, style='Card.muted.Pill.TLabel')
        self.plan_note = ttk.Label(self.plan, style='CardMuted.TLabel', justify='left', wraplength=wrap)
        self.check = ttk.Label(self.plan, style='CardBodyMuted.TLabel', justify='left', wraplength=wrap)   # giá trị không thể có

    # ------------------------------------------------------------ màu nền
    def apply_theme(self):
        c, s = self.palette(), self.style
        s.theme_use('clam')
        self.skin.apply(c)
        s.configure('.', background=c['bg'], foreground=c['fg'], fieldbackground=c['panel'], bordercolor=c['border'],
                    lightcolor=c['bg'], darkcolor=c['bg'], troughcolor=c['hover'], insertcolor=c['fg'],
                    selectbackground=c['accent'], selectforeground=c['accent_fg'], focuscolor=c['bg'], font=(FONT, 9))
        s.map('.', foreground=[('disabled', c['disabled'])])
        for style in ('.', 'TButton', 'TEntry', 'TCombobox'):      # nền ảnh bo tròn = màu 4 góc, không đổi theo chuột
            s.map(style, background=[])
        s.configure('TLabel', background=c['bg'], foreground=c['fg'])
        s.configure('Muted.TLabel', foreground=c['muted'], font=(FONT, 8))
        s.configure('Card.TFrame', background=c['bg'])
        s.configure('CardInner.TFrame', background=c['card'])
        s.configure('Card.TLabel', background=c['card'], foreground=c['fg'])
        s.configure('CardBody.TLabel', background=c['card'], foreground=c['fg'], font=(FONT, 10))
        s.configure('CardBodyMuted.TLabel', background=c['card'], foreground=c['muted'], font=(FONT, 10))
        s.configure('CardStrong.TLabel', background=c['card'], foreground=c['fg'], font=(FONT + ' Semibold', 9))
        s.configure('CardMuted.TLabel', background=c['card'], foreground=c['muted'], font=(FONT, 8))
        s.configure('CardWarn.TLabel', background=c['card'], foreground=c['warn'], font=(FONT, 8))
        s.configure('Big.TLabel', background=c['card'], foreground=c['fg'], font=(FONT + ' Semibold', 12))
        s.configure('Score.TLabel', background=c['card'], foreground=c['fg'], font=(FONT + ' Semibold', 24))
        s.configure('ScoreMuted.TLabel', background=c['card'], foreground=c['disabled'], font=(FONT + ' Semibold', 24))
        s.configure('Section.TLabel', background=c['card'], foreground=mix(c['fg'], c['muted'], 0.2), font=(FONT + ' Semibold', 10))
        for key in Skin.PILLS:
            s.configure(f'{key}.Pill.TLabel', background=c['bg'], foreground=c[key], padding=0, font=(FONT + ' Semibold', 9))
            # nhãn lời khuyên nằm trong thẻ: góc trong suốt của viên thuốc là màu thẻ (bố cục lấy từ '<màu>.Pill.TLabel')
            s.configure(f'Card.{key}.Pill.TLabel', background=c['card'], foreground=c[key], padding=0,
                        font=(FONT + ' Semibold', 10))
        s.configure('TButton', background=c['bg'], foreground=c['fg'], padding=(8, 2), width=0)
        s.map('TButton', foreground=[('disabled', c['disabled'])])
        s.configure('Card.TButton', background=c['card'])
        s.configure('Icon.TButton', padding=(5, 4))       # nút ảnh biểu tượng góc trên
        s.configure('TEntry', background=c['card'], foreground=c['fg'], insertcolor=c['fg'], padding=(4, 1))
        s.configure('TCombobox', foreground=c['fg'], padding=(6, 1))
        s.map('TCombobox', foreground=[('disabled', c['disabled']), ('readonly', c['fg'])], selectbackground=[('readonly', c['panel'])],
              selectforeground=[('readonly', c['fg'])])
        s.configure('Card.TCombobox', background=c['card'])
        # ô chưa chọn (chỉ số chính trống, dòng phụ '—'): chữ mờ; bố cục và nền lấy từ 'Card.TCombobox'
        s.map('Unset.Card.TCombobox', foreground=[('disabled', c['disabled']), ('readonly', c['muted'])])
        # ô cần sửa: viền đỏ như ô nhập Bad.TEntry (ảnh 'Bad.Round.field' của Skin), cho cả ô chọn
        s.layout('Bad.Card.TCombobox', [('Bad.Round.field', {'sticky': 'nswe', 'children': [
            ('Chevron.arrow', {'side': 'right', 'sticky': ''}),
            ('Combobox.padding', {'sticky': 'nswe', 'children': [('Combobox.textarea', {'sticky': 'nswe'})]})]})])
        s.configure('TSeparator', background=mix(c['card'], c['border'], 0.6))
        self.root.configure(bg=c['bg'])
        for box in self.boxes:                      # danh sách thả xuống (Listbox riêng của Tk)
            drop = f'{box.tk.call("ttk::combobox::PopdownWindow", box)}.f.l'
            box.tk.call(drop, 'configure', '-background', c['panel'], '-foreground', c['fg'],
                        '-selectbackground', c['accent'], '-selectforeground', c['accent_fg'])
        self.icons.show('theme', THEME_ICON[self.cfg['theme']], tip=self.bar_tip('theme'))
        self.apply_topmost()
        self.render()
        dark_title_bar(self.root, self.cfg['theme'] == 'dark')
        if self.hub:
            self.hub.report(theme=self.cfg['theme'])

    def set_theme(self, theme):
        if theme != self.cfg['theme']:
            self.toggle_theme()

    def toggle_theme(self):
        self.cfg['theme'] = 'dark' if self.cfg['theme'] == 'light' else 'light'
        self.apply_theme()
        self.save()

    def bar_tip(self, key):
        """Chú thích nút góc trên: việc nút sẽ làm nếu bấm lúc này."""
        c = self.cfg
        return t({'pin': 'tip_unpin' if c['topmost'] else 'tip_pin',
                  'theme': 'tip_to_light' if c['theme'] == 'dark' else 'tip_to_dark'}[key])

    def toggle_topmost(self):
        self.cfg['topmost'] = not self.cfg['topmost']
        self.apply_topmost()
        self.save()

    def apply_topmost(self):
        self.root.attributes('-topmost', self.cfg['topmost'])
        self.icons.show('pin', 'pin' if self.cfg['topmost'] else 'pin_off', on=self.cfg['topmost'], tip=self.bar_tip('pin'))

    # ------------------------------------------------------------ ngôn ngữ
    def set_language(self, code):
        """Từ ô Ngôn ngữ, hoặc từ cửa sổ chung khi tool khác đổi ngôn ngữ."""
        self.lang_box.selection_clear()
        self.cfg['language'] = code
        if code != i18n.get_language():
            i18n.set_language(code)
            self.retranslate()
        self.lang_box.current(list(i18n.LANGUAGES).index(i18n.get_language()))
        self.save()
        if self.hub:
            self.hub.report(language=i18n.get_language())

    def retranslate(self):
        for widget, key, kw in self._texts:
            widget.configure(text=t(key, **kw))
        for key in ('pin', 'theme'):
            self.icons.tips[key].text = self.bar_tip(key)
        self.clear_tip.text = t('tip_clear')
        self.render()

    # ------------------------------------------------------------ ô nhập
    def show_item(self, item):
        """Đưa trang bị `item` (dạng clean_item) vào các ô."""
        self.level_box.set(str(item['level']))
        self.rarity_box.set(item['rarity'])
        self.enhance_box.set(f"+{item['enhance']}")
        self.main_box.set(score.NAMES[item['main']] if item['main'] else '')
        for row, sub in zip(self.rows, item['subs']):
            row['box'].set(score.NAMES[sub['stat']] if sub['stat'] else NONE)
            row['var'].set(str(sub['value']) if sub['value'] else '')
        self.lock_enhance()

    def read_item(self):
        keys = {name: key for key, name in score.NAMES.items()}
        return {'level': int(self.level_box.get()), 'rarity': self.rarity_box.get(),
                'enhance': int(self.enhance_box.get().lstrip('+')), 'main': keys.get(self.main_box.get()),
                'subs': [{'stat': keys.get(row['box'].get()),
                          'value': int(row['var'].get()) if row['var'].get() and int(row['var'].get()) else None}
                         for row in self.rows]}

    def read_target(self):
        text = self.target_var.get()
        return int(text) if text and int(text) > 0 else None

    def lock_enhance(self):
        """Đồ cấp 90 là đồ đã reforge, luôn ở +15: khoá ô Cường hoá."""
        if self.level_box.get() == str(score.REFORGED_LEVEL):
            self.enhance_box.set(f'+{score.MAX_ENHANCE}')
            self.enhance_box.state(['disabled'])
        else:
            self.enhance_box.state(['!disabled', 'readonly'])

    def clear(self):
        """Xoá chỉ số chính, các chỉ số phụ và mức cường hoá; giữ cấp và độ hiếm (thường xem nhiều món cùng loại)."""
        item = dict(self.read_item(), enhance=0, main=None, subs=EMPTY_ITEM['subs'])
        self.show_item(item)
        self.recalc()

    def changed(self):
        """Mỗi lần gõ / chọn: tính lại sau DEBOUNCE mili giây kể từ lần cuối."""
        if self.loading:
            return
        self.lock_enhance()
        if self.calc_job:
            self.root.after_cancel(self.calc_job)
        self.calc_job = self.root.after(DEBOUNCE, self.recalc)

    def recalc(self):
        if self.calc_job:
            self.root.after_cancel(self.calc_job)
        self.calc_job = None
        self.cfg['item'], self.cfg['target_score'] = self.read_item(), self.read_target()
        self.view = evaluate(self.cfg['item'], self.cfg['target_score'])
        self.render()
        self.save()

    def save(self):
        try:
            save_settings(self.cfg, self.settings_path)
        except OSError:
            log_error(traceback.format_exc())       # không lưu được (ổ đầy, file bị khoá): lần sau lưu lại

    # ------------------------------------------------------------ vẽ kết quả
    def render(self):
        v = self.view
        marks = v.get('marks', ())                  # ô cần sửa: viền đỏ (sửa xong, lần tính sau hết đỏ)
        names = {name: key for key, name in score.NAMES.items()}
        for key, box in (('rarity', self.rarity_box), ('enhance', self.enhance_box), ('main', self.main_box)):
            unset = key == 'main' and box.get() not in names            # chỉ số chính chưa chọn: chữ mờ
            box.configure(style='Bad.Card.TCombobox' if key in marks else 'Unset.Card.TCombobox' if unset else 'Card.TCombobox')
        shown = v.get('main_shown')
        self.main_value.configure(text='' if not shown else numfmt.number(shown[1]) + ('%' if shown[0] in score.PERCENT else ''))
        for i, row in enumerate(self.rows):
            stat = {name: key for key, name in score.NAMES.items()}.get(row['box'].get())
            row['unit'].configure(text='%' if stat in score.PERCENT else '')
            n = v['rolls'].get(i)
            row['rolls'].configure(text=f'×{n}' if n else '')
            row['box'].configure(style='Bad.Card.TCombobox' if f'stat{i}' in marks else 'Card.TCombobox' if stat
                                 else 'Unset.Card.TCombobox')        # dòng '—' (chưa chọn chỉ số): chữ mờ
            row['entry'].configure(style='Bad.TEntry' if f'value{i}' in marks else 'TEntry')
        hint, warn = v['hint'], v['state'] == 'bad' or v.get('odd')
        if not hint and self.level_box.get() == str(score.REFORGED_LEVEL):
            hint = ('hint_lv90', {})
        elif not hint and v['state'] == 'ok':
            hint = ('hint_rolls', {})
        self.hint.configure(text=t(hint[0], **hint[1]) if hint else '', style='CardWarn.TLabel' if warn else 'CardMuted.TLabel')
        for widget in (self.empty, self.score_label, self.reforge_label, self.fribbels_label, self.plan):
            widget.pack_forget()
        for widget in (self.line1, self.line2, self.advice, self.plan_note, self.check):
            widget.pack_forget()
        px = self.skin.px
        if v['state'] != 'ok':          # chưa đủ: cách nhập; nhập sai: cần kiểm tra (lý do ở dưới bảng, ô sai có viền đỏ)
            bad = v['state'] == 'bad'
            self.empty.configure(text=t('check_first' if bad else 'score_empty'),
                                 style='CardBodyMuted.TLabel' if bad else 'CardBody.TLabel')
            # dòng điểm vẫn giữ chỗ ở trên cùng, số là '—' chữ mờ; cách nhập / cần kiểm tra ở dưới
            self.score_label.configure(text=t('equipment_score', score='—'), style='ScoreMuted.TLabel')
            self.score_label.pack(anchor='w')
            self.empty.pack(anchor='w', pady=(px(4), 0))
            color, status = ('warn', t('st_check')) if bad else ('muted', t('st_enter'))
            return self.show_status(color, status)
        num = numfmt.number             # mọi số trên thẻ: kiểu của game ở cả hai ngôn ngữ (3,017), như dòng nhắc
        self.score_label.configure(text=t('equipment_score', score=num(v['score'])), style='Score.TLabel')
        self.score_label.pack(anchor='w')
        if 'reforged' in v:
            self.reforge_label.configure(text=t('after_reforge', score=num(v['reforged'])))
            self.reforge_label.pack(anchor='w', pady=(px(2), 0))
        self.fribbels_label.configure(text=t('fribbels_score', score=num(v['fribbels'])))
        self.fribbels_label.pack(anchor='w', pady=(px(4), 0))
        self.plan.pack(fill='x', pady=(px(14), 0))
        if v['odd']:                    # giá trị không thể có: không khả năng, lời khuyên hay đánh giá; chỉ một dòng nhắc
            self.plan_title.configure(text=t('sec_future' if v['enhance'] < score.MAX_ENHANCE else 'sec_target'))
            self.check.configure(text=t('check_first'))
            self.check.pack(anchor='w')
            return self.show_status('warn', t('st_score', score=num(v['score'])))
        target, color = self.cfg['target_score'], 'accent'
        if 'sim' in v:
            sim = v['sim']
            self.plan_title.configure(text=t('sec_future'))
            self.line1.configure(text=t('at15_reforged' if sim['reforged'] else 'at15', median=num(sim['median']),
                                        p10=num(sim['p10']), p90=num(sim['p90'])))
            self.line1.pack(anchor='w')
            if 'advice' in v:
                color = ADVICE[v['advice']]
                self.line2.configure(text=t('chance', target=num(target), pct=v['pct']))
                self.advice.configure(text=t('adv_' + v['advice']), style=f'Card.{color}.Pill.TLabel')
            self.plan_note.configure(text=t('future_note', trials=num(TRIALS)))     # 5,000 ở cả hai ngôn ngữ
        else:
            self.plan_title.configure(text=t('sec_target'))
            if 'verdict' in v:
                color = VERDICT[v['verdict']]
                self.line1.configure(text=t('final_vs_reforged' if 'reforged' in v else 'final_vs', score=num(v['final']),
                                            target=num(target)))
                self.line1.pack(anchor='w')
                self.advice.configure(text=t('verdict_' + v['verdict']), style=f'Card.{color}.Pill.TLabel')
                self.plan_note.configure(text=t('verdict_note', great=num(target + GREAT_MARGIN)))     # mục tiêu 999: 1,009
        if target is None:
            self.line2.configure(text=t('need_target'))
            self.line2.pack(anchor='w', pady=(px(4), 0))
        else:
            if 'sim' in v:
                self.line2.pack(anchor='w', pady=(px(4), 0))
            self.advice.pack(anchor='w', pady=(px(10), 0))
            self.plan_note.pack(anchor='w', pady=(px(10), 0))
        self.show_status(color, t('st_score', score=num(v['score'])))

    def show_status(self, color, text):
        self.pill.configure(text='● ' + text, style=f'{color}.Pill.TLabel')
        if self.hub:
            self.hub.report(status=[color, text])

    # ------------------------------------------------------------ báo lỗi
    def open_report(self, kind):
        """Cửa sổ Báo lỗi ('bug') / Góp ý ('idea') của Gear Check: từ hai nút góc trên."""
        report.open_report(self.root, kind, self.ctx, self.skin.colors, i18n.get_language())

    def report_details(self):
        """Dòng riêng của Gear Check trong phần thông tin kỹ thuật của báo lỗi (nhãn tiếng Anh): điểm mục tiêu, độ hiếm, cấp
        và mức cường hoá của món đồ đang xem."""
        item, target = self.cfg['item'], self.cfg['target_score']
        return [('Target score', 'not set' if target is None else numfmt.number(target)),
                ('Item', f"{item['rarity']}, level {item['level']}, +{item['enhance']}")]

    def report_files(self, pictures):
        """File cho file báo lỗi (report.make_zip gọi ở luồng riêng: không đụng tới Tk, chỉ đọc self.cfg): settings.txt là cài
        đặt đang dùng qua report.settings_text (chỉ đúng / sai, số và lựa chọn đã biết, chữ khác thành <text>), món đồ đang
        xem tách thành từng dòng; và logs/app_error.log (report giữ phần cuối). Tool không có ảnh: bỏ qua `pictures`."""
        cfg = dict(self.cfg)
        item = cfg['item']
        values = {'theme': cfg['theme'], 'topmost': cfg['topmost'], 'language': cfg['language'] or 'auto',
                  'target': 'none' if cfg['target_score'] is None else cfg['target_score'], 'level': item['level'],
                  'rarity': item['rarity'], 'enhance': item['enhance'], 'main': item['main'] or 'none'}
        for i, sub in enumerate(item['subs'], 1):
            values[f'sub{i}_stat'], values[f'sub{i}_value'] = sub['stat'] or 'none', sub['value'] or 'none'
        known = (*PALETTES, *i18n.LANGUAGES, *score.RARITIES, *score.STATS, 'auto', 'none')     # mọi lựa chọn của tool
        os.makedirs(os.path.dirname(REPORT_SETTINGS), exist_ok=True)
        with open(REPORT_SETTINGS, 'w', encoding='utf-8') as f:
            f.write(report.settings_text(values, list(values), dict.fromkeys(values, known)) + '\n')
        files = [('settings.txt', REPORT_SETTINGS, True)]
        log = os.path.join(LOGS, 'app_error.log')
        return files + [('logs/app_error.log', log, True)] if os.path.isfile(log) else files

    # ------------------------------------------------------------ đóng
    def close(self):
        if self.calc_job:
            self.recalc()                           # lần gõ cuối chưa kịp tính: lưu luôn
        self.cfg['pos'] = [self.root.winfo_x(), self.root.winfo_y()]
        self.save()
        self.root.destroy()


def report_error(exc, val, tb):
    """Lỗi trong giao diện: pythonw không có console, nên ghi ra file. Lần đầu trong lần chạy này hỏi người chơi có muốn báo
    lỗi không (report.ask_after_error; Có: cửa sổ Báo lỗi kèm lỗi này); các lần sau báo bằng hộp thoại như cũ."""
    global last_error
    log_error(''.join(traceback.format_exception(exc, val, tb)))
    last_error = error_text(exc, val, tb)
    shown = App.current
    try:
        asked = shown is not None and report.ask_after_error(shown.root, shown.ctx, shown.skin.colors, i18n.get_language(),
                                                             ''.join(traceback.format_exception_only(exc, val)).strip())
    except Exception:                               # chính phần báo lỗi cũng lỗi: ghi lại, báo bằng hộp thoại như cũ
        log_error(traceback.format_exc())
        asked = False
    if not asked:
        messagebox.showerror(APP_TITLE, t('error_details', error=repr(val)))


def single_instance(name='Local\\E7GearCheck'):
    """Chỉ chạy một cửa sổ; đã có thì đưa cửa sổ đó lên trước và trả về None. Giữ giá trị trả về tới khi thoát."""
    kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    mutex = kernel32.CreateMutexW(None, False, name)
    if ctypes.get_last_error() != 183:              # ERROR_ALREADY_EXISTS
        return mutex
    hwnd = ctypes.windll.user32.FindWindowW('TkTopLevel', APP_TITLE)
    if hwnd:
        ctypes.windll.user32.ShowWindow(hwnd, 9)
        ctypes.windll.user32.SetForegroundWindow(hwnd)
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--embed', nargs=2, metavar=('FRAME', 'THEME'), help='used by Arkysuite')
    a = ap.parse_args()
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except (OSError, AttributeError):
        pass
    mutex = single_instance()
    if not mutex:
        return
    i18n.set_language(os.environ.get('ARKYSUITE_LANGUAGE') or load_settings()['language'] or i18n.detect())     # cho lần mở đầu
    root = EmbeddedRoot(*a.embed) if a.embed else tk.Tk()
    root.report_callback_exception = report_error
    App(root)
    root.mainloop()


if __name__ == '__main__':
    main()
