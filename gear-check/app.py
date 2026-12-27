"""pythonw app.py                          # standalone
pythonw app.py --embed <frame> <color>  # inside the shared Arkysuite window"""
import argparse
import ctypes
import datetime
import json
import os
import sys
import tempfile
import threading
import tkinter as tk
import traceback
from tkinter import messagebox, ttk

sys.path.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'shared'))
import numpy_threads

numpy_threads.limit(1)
import bulk
import error_reports
import gamewin
import i18n
import inventory
import numfmt
import report
import score
import usage_stats
from hub_link import TOOL_SIZE, VERSION, EmbeddedRoot, single_instance
from i18n import t
from numfmt import NO_DATA
from ui_style import (CARD_GAP, CARD_PAD, INFO_GAP, TITLE_GAP, MARGIN, PALETTES, THEME_ICON, IconBar, Skin, Tip,
                      apply_base_styles, color_dropdown, dark_title_bar, info_button, mix, on_screen, show_help,
                      slide_switch, theme_transition)

APP_TITLE = 'Gear Check'
FONT = 'Segoe UI'
HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get('ARKYSUITE_DATA') or HERE
SETTINGS = os.path.join(DATA, 'settings.json')
LOGS = os.path.join(DATA, 'logs')
REPORT_KEY = 'gear-check'
REPORT_SETTINGS = os.path.join(tempfile.gettempdir(), 'Arkysuite-gear-check-settings.txt')
ROWS = 4
ITEM_W = 428
BULK_GRID_W = 568
MODES = ('single', 'bulk')
TRIALS = 5000
GREAT_MARGIN = 10
DEBOUNCE = 200
ADVICE = {score.KEEP: 'ok', score.MAYBE: 'warn', score.STOP: 'bad'}
VERDICT = {'great': 'ok', 'good': 'fg', 'weak': 'bad'}
EMPTY_ITEM = {'level': 85, 'rarity': 'Epic', 'enhance': 0, 'slot': None, 'set': None, 'main': None, 'mod': None,
              'subs': [{'stat': None, 'value': None}] * ROWS}
KEY_OF = {name: key for key, name in score.NAMES.items()}
SLOT_KEY_OF = {name: key for key, name in score.SLOT_NAMES.items()}
DEFAULTS = {'theme': 'dark', 'topmost': False, 'language': None, 'pos': None, 'target_score': 85,
            'target_speed': score.DEFAULT_SPEED_TARGET, 'source': 'steam', 'mode': 'single',
            'bulk_levels': list(score.LEVELS), 'item': EMPTY_ITEM}


def clean_item(got):
    got = got if isinstance(got, dict) else {}
    subs = got.get('subs') if isinstance(got.get('subs'), list) else []
    subs = [s if isinstance(s, dict) else {} for s in subs[:ROWS]] + [{}] * (ROWS - len(subs[:ROWS]))
    number = lambda x, low, high: type(x) is int and low <= x <= high
    enhance = got.get('enhance') if number(got.get('enhance'), 0, score.MAX_ENHANCE) else 0
    return {'level': got.get('level') if type(got.get('level')) is int and got.get('level') in score.LEVELS else 85,
            'rarity': got.get('rarity') if got.get('rarity') in score.RARITIES else 'Epic',
            'enhance': enhance - enhance % score.ROLL_EVERY,
            'slot': got.get('slot') if got.get('slot') in score.SLOTS else None,
            'set': got.get('set') if got.get('set') in score.SETS else None,
            'main': got.get('main') if got.get('main') in score.STATS else None,
            'mod': got.get('mod') if number(got.get('mod'), 0, ROWS - 1) else None,
            'subs': [{'stat': s.get('stat') if s.get('stat') in score.STATS else None,
                      'value': s.get('value') if number(s.get('value'), 1, 9999) else None} for s in subs]}


def load_settings(path=SETTINGS):
    try:
        with open(path, encoding='utf-8') as f:
            got = json.load(f)
    except (OSError, ValueError):
        got = {}
    got = got if isinstance(got, dict) else {}
    pos, target, target_spd = got.get('pos'), got.get('target_score'), got.get('target_speed')
    known = lambda x, names: isinstance(x, str) and x in names
    raw_levels = got.get('bulk_levels')
    bulk_levels = (sorted({lv for lv in raw_levels if type(lv) is int and lv in score.LEVELS})
                   if isinstance(raw_levels, list) else [])
    good = {'theme': known(got.get('theme'), PALETTES), 'topmost': type(got.get('topmost')) is bool,
            'language': known(got.get('language'), i18n.LANGUAGES),
            'pos': isinstance(pos, list) and len(pos) == 2 and all(type(x) is int for x in pos),
            'target_score': 'target_score' in got and (target is None or (type(target) is int and 0 < target < 1000)),
            'target_speed': 'target_speed' in got and (target_spd is None or (type(target_spd) is int and 0 < target_spd <= 40)),
            'source': known(got.get('source'), gamewin.SOURCES),
            'mode': known(got.get('mode'), MODES),
            'bulk_levels': bool(bulk_levels),
            'item': 'item' in got}
    cfg = {k: got[k] if good[k] else (list(v) if isinstance(v, list) else v) for k, v in DEFAULTS.items()}
    if good['bulk_levels']:
        cfg['bulk_levels'] = bulk_levels
    cfg['item'] = clean_item(cfg['item'])
    return cfg


def save_settings(cfg, path=SETTINGS):
    report.write_json(path, cfg)


def log_error(text):
    os.makedirs(LOGS, exist_ok=True)
    with open(os.path.join(LOGS, 'app_error.log'), 'a', encoding='utf-8') as f:
        f.write(f'--- {datetime.datetime.now():%Y-%m-%d %H:%M:%S} Arkysuite {VERSION}\n{text}\n')


last_error = ''


def log_tail():
    return report.log_tail(os.path.join(LOGS, 'app_error.log'))


def chance_text(p):
    """The advice uses the integer % shown (numfmt.percent; '<1%' is 1, '>99%' is 99), so 20% never sits next to the stop
    advice and 50% always means keep enhancing."""
    text = numfmt.percent(p)
    return text, score.advise(float(text.strip('<>%')))


def evaluate(item, target, target_speed=score.DEFAULT_SPEED_TARGET, *, exact_rolls=None, real_enhance=None):
    """target None = not entered. state 'incomplete' / 'bad' / 'ok'; hint: (text key, params) or None; marks:
    fields to flag ('slot', 'rarity', 'enhance', 'main', 'stat<row>', 'value<row>'); rolls: {row: count}.
    Impossible values (odd): current score only, no roll guess, simulation, chance, advice or verdict."""
    level, rarity, main = item['level'], item['rarity'], item['main']
    slot, gear_set, mod_row = item.get('slot'), item.get('set'), item.get('mod')
    if level == score.REFORGED_LEVEL:
        enhance = score.MAX_ENHANCE
    elif type(real_enhance) is int and 0 <= real_enhance <= score.MAX_ENHANCE:
        enhance = real_enhance
    else:
        enhance = item['enhance']
    need = score.expected_subs(rarity, enhance)
    rows = item['subs']
    chosen = [r['stat'] for r in rows if r['stat']]
    filled = [(i, r['stat'], r['value']) for i, r in enumerate(rows) if r['stat'] and r['value']]
    view = {'state': 'incomplete', 'hint': None, 'rolls': {}, 'marks': set(),
            'main_shown': (main, score.main_shown(main, level, enhance)) if main else None}
    if slot and main and not score.slot_main_valid(slot, main):
        view.update(state='bad', hint=('hint_slot_main', {'slot': score.SLOT_NAMES[slot], 'main': score.NAMES[main]}),
                    marks={'slot', 'main'})
        return view
    bad_slot_subs = [i for i, r in enumerate(rows) if slot and r['stat'] and not score.slot_sub_valid(slot, r['stat'])]
    if bad_slot_subs:
        bad_i = bad_slot_subs[0]
        view.update(state='bad',
                    hint=('hint_slot_sub', {'slot': score.SLOT_NAMES[slot], 'stat': score.NAMES[rows[bad_i]['stat']]}),
                    marks={'slot'} | {f'stat{i}' for i in bad_slot_subs})
        return view
    same = {f'stat{i}' for i, r in enumerate(rows) if r['stat'] and (r['stat'] == main or chosen.count(r['stat']) > 1)}
    if same:
        view.update(state='bad', hint=('hint_same', {}), marks=same | ({'main'} if main in chosen else set()))
        return view
    if len(chosen) > need:
        key = 'hint_too_many_one' if need == 1 else 'hint_too_many'
        view.update(state='bad', hint=(key, {'rarity': rarity, 'enhance': enhance, 'n': need}), marks={'rarity', 'enhance'})
        return view
    if any(r['value'] and not r['stat'] for r in rows):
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
    mod_sub_idx = next((idx for idx, (row_i, _, _) in enumerate(filled) if row_i == mod_row), None)
    use_exact = (exact_rolls is not None
                 and len(exact_rolls) == len(subs)
                 and bulk._rolls_valid(subs, exact_rolls, rarity, enhance, level, mod_sub_idx))
    if use_exact:
        rolls, odd = list(exact_rolls), False
    else:
        rolls, odd = score.infer_rolls(subs, rarity, enhance, level, mod_index=mod_sub_idx)
    view.update(state='ok', odd=odd, score=score.game_score(main, subs, level, enhance), fribbels=score.fribbels_score(subs),
                level=level, enhance=enhance, exact_rolls=use_exact)
    if odd:
        where = {'level': level, 'rarity': rarity, 'enhance': enhance}
        wrong = score.misfits(subs, rarity, enhance, level, mod_index=mod_sub_idx)
        steps = [] if level == score.REFORGED_LEVEL else [
            e for e in score.ENHANCE_STEPS
            if e // score.ROLL_EVERY != enhance // score.ROLL_EVERY and score.expected_subs(rarity, e) == len(subs)]
        if any(not score.infer_rolls(subs, rarity, e, level, mod_index=mod_sub_idx)[1] for e in steps):
            view.update(hint=('hint_odd', where), marks={'enhance'})
        elif wrong:
            _, stat, value = filled[wrong[0]]
            view.update(hint=('hint_odd_stat', dict(where, stat=score.NAMES[stat], value=numfmt.number(value))),
                        marks={f'value{filled[j][0]}' for j in wrong})
        else:
            view.update(hint=('hint_odd_reforged', where), marks={f'value{i}' for i, _, _ in filled})
        return view
    view['rolls'] = {i: n for (i, _, _), n in zip(filled, rolls)}
    view['efficiency'] = score.roll_efficiency(subs, rolls, rarity, level, mod_index=mod_sub_idx)
    view['archetype'] = score.archetype_analysis(main, subs, slot=slot, gear_set=gear_set)
    if level == score.REFORGE_LEVEL and enhance >= score.MAX_ENHANCE:
        view['reforged'] = score.final_score(main, subs, rolls, level, enhance)
    if enhance < score.MAX_ENHANCE:
        sims = score.simulate(main, subs, rarity, enhance, level, trials=TRIALS, rolls=rolls, slot=slot)
        view['sim'] = {'median': score.percentile(sims, 50), 'p10': score.percentile(sims, 10),
                       'p90': score.percentile(sims, 90), 'reforged': level == score.REFORGE_LEVEL}
        if target is not None:
            view['chance'] = score.chance(sims, target)
            view['pct'], view['advice'] = chance_text(view['chance'])
        if target_speed is not None and any(s == 'spd' for s, _ in subs):
            sp = score.simulate_speed(main, subs, rarity, enhance, level, target_speed=target_speed,
                                      trials=TRIALS, rolls=rolls, slot=slot)
            if sp is not None:
                pct = numfmt.percent(sp['chance'])
                sp['pct'] = pct
                sp['worth'] = float(pct.strip('<>%')) >= score.SPEED_CHECK_AT
                sp['target'] = target_speed
                view['speed_check'] = sp
    else:
        view['final'] = view.get('reforged', view['score'])
        if target is not None:
            view['verdict'] = ('great' if view['final'] >= target + GREAT_MARGIN else 'good' if view['final'] >= target
                               else 'weak')
        mod_sug = score.suggest_mod(main, subs, rolls, level, slot=slot, gear_set=gear_set, mod_index=mod_sub_idx)
        if mod_sug is not None:
            view['mod_suggestion'] = mod_sug
    return view


class App:
    current = None

    def __init__(self, root, settings=SETTINGS):
        self.root, self.settings_path = root, settings
        self.cfg = load_settings(settings)
        self.hub = root if isinstance(root, EmbeddedRoot) else None
        alone = not self.hub and root.state() != 'withdrawn'
        if alone:
            root.withdraw()
        if self.hub:
            self.cfg['theme'], self.hub.on_theme = self.hub.theme, self.set_theme
            self.cfg['language'], self.hub.on_language = self.hub.language or self.cfg['language'], self.set_language
            if self.hub.topmost is not None:
                self.cfg['topmost'] = self.hub.topmost
            self.hub.on_topmost = self.set_topmost
        if self.cfg['theme'] not in PALETTES:
            self.cfg['theme'] = 'dark'
        i18n.set_language(self.cfg['language'] or i18n.detect())
        self._texts = []
        self.calc_job, self.loading = None, True
        self.read_job = self.reader = self.bulk_reader = self.enhance_reader = None
        self.last_read = self.read_thread = None
        self.read_key = self.default_read_key()
        self.auto = tk.BooleanVar(root, False)
        self.mode_var = tk.StringVar(root, self.cfg['mode'])
        self.source_var = tk.StringVar(root, self.cfg['source'])
        self.bulk_level_vars = {lv: tk.BooleanVar(root, lv in self.cfg['bulk_levels']) for lv in score.LEVELS}
        self.exact_rolls = None
        self.real_enhance = None
        self.bulk_grid = None
        self.bulk_views = {}
        self.bulk_selected = None
        self.view = {'state': 'incomplete', 'hint': None, 'rolls': {}}
        self.ctx = {'tool': APP_TITLE, 'key': REPORT_KEY, 'version': VERSION, 'data': DATA, 'details': self.report_details,
                    'last_error': lambda: last_error, 'log_tail': log_tail, 'make_file': self.report_files,
                    'theme': lambda: self.cfg['theme'], 'busy': lambda: False, 'latest': report.latest_known}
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
        self.speed_target_var.set('' if self.cfg['target_speed'] is None else str(self.cfg['target_speed']))
        self.loading = False
        self.apply_theme()
        self.recalc()
        px = self.skin.px
        self.root.minsize(px(TOOL_SIZE[0]), px(TOOL_SIZE[1]))
        if alone:
            root.deiconify()
        root.protocol('WM_DELETE_WINDOW', self.close)
        App.current = self

    def palette(self):
        return PALETTES[self.cfg['theme']]

    def build(self):
        px = self.skin.px
        main = ttk.Frame(self.root, padding=self.skin.pad(MARGIN))
        main.pack(fill='both', expand=True)
        head = ttk.Frame(main)
        head.pack(fill='x', pady=(0, px(4)))
        self.pill = ttk.Label(head, style='muted.Pill.TLabel')
        self.pill.pack(side='left')
        self.icons = IconBar(head, self.skin, {'sound': lambda: None, 'pin': self.toggle_topmost, 'size': lambda: None,
                                               'theme': self.toggle_theme},
                             dict.fromkeys(IconBar.ORDER, ''), lang=i18n.get_language,
                             report=self.open_report)
        for key in ('sound', 'size'):
            self.icons.buttons[key].pack_forget()
        self.icons.frame.pack(side='right')
        nav = ttk.Frame(main)
        nav.pack(fill='x', pady=(0, px(CARD_GAP)))
        mode_track = self.skin.segments(nav)
        mode_track.pack(side='left')
        self.mode_buttons = [
            self._tr(ttk.Radiobutton(mode_track, variable=self.mode_var, value=mode, width=19,
                                     style='Seg.TRadiobutton', command=self.change_mode), 'mode_' + mode)
            for mode in MODES
        ]
        for btn in self.mode_buttons:
            btn.pack(side='left')
        src_track = self.skin.segments(nav)
        src_track.pack(side='right')
        self.source_buttons = [
            self._tr(ttk.Radiobutton(src_track, variable=self.source_var, value=src, width=10,
                                     style='Seg.TRadiobutton', command=self.change_source), 'source_' + src)
            for src in gamewin.SOURCES
        ]
        for btn in self.source_buttons:
            btn.pack(side='left')
        self.body = ttk.Frame(main)
        self.body.pack(fill='both', expand=True)
        self.single_body = ttk.Frame(self.body)
        self.bulk_body = ttk.Frame(self.body)
        self.build_item(self.single_body, px)
        self.build_score(self.single_body, px)
        self.build_bulk(self.bulk_body, px)
        self.show_mode(self.cfg['mode'])

    def _tr(self, widget, key, **kw):
        self._texts.append((widget, key, kw))
        widget.configure(text=t(key, **kw))
        return widget

    def card(self, parent, key, **pack):
        """key '' = the tool sets the title itself. Returns (frame, title row, title label, body)."""
        px = self.skin.px
        frame = ttk.Frame(parent, style='Card.TFrame', padding=self.skin.pad(CARD_PAD))
        frame.pack(fill='both', **pack)
        head = ttk.Frame(frame, style='CardInner.TFrame')
        head.pack(fill='x', pady=(0, px(TITLE_GAP)))
        label = ttk.Label(head, style='Section.TLabel')
        label.pack(side='left')
        if key:
            self._tr(label, key)
        body = ttk.Frame(frame, style='CardInner.TFrame')
        body.pack(fill='both', expand=True)
        return frame, head, label, body

    def combo(self, parent, values, width):
        box = ttk.Combobox(parent, values=values, state='readonly', width=width, height=len(values), style='Card.TCombobox')
        box.bind('<<ComboboxSelected>>', lambda e: (box.selection_clear(), self.changed()))
        self.boxes.append(box)
        return box

    def build_item(self, parent, px):
        self.boxes = []
        column = ttk.Frame(parent, width=px(ITEM_W))
        column.pack(side='left', fill='y')
        column.pack_propagate(False)
        _, head, _, body = self.card(column, 'card_item', expand=True)
        self.item_help_btn = info_button(head, self.skin,
                                         lambda: show_help(self.root, self.skin.colors, t('card_item'), t('help_item'),
                                                           i18n.get_language()),
                                         i18n.get_language)
        self.item_help_btn.pack(side='left', padx=(px(INFO_GAP), 0))
        self.clear_btn = self._tr(ttk.Button(head, style='Card.TButton', command=self.clear), 'btn_clear')
        self.clear_btn.pack(side='right')
        self.clear_tip = Tip(self.clear_btn, t('tip_clear'))
        controls = ttk.Frame(body, style='CardInner.TFrame')
        controls.pack(fill='x')
        self.read_btn = self._tr(ttk.Button(controls, style='Card.TButton', command=self.start_read), 'btn_read')
        self.read_btn.pack(side='left', padx=(0, px(12)))
        self.switch = self._tr(ttk.Checkbutton(controls, style='Switch.TCheckbutton', variable=self.auto,
                                               command=self.toggle_read), 'auto_read')
        self.switch.pack(side='left')
        self.read_note = ttk.Label(body, style='CardMuted.TLabel', wraplength=px(ITEM_W - 40))
        self.read_note.pack(anchor='w', pady=(px(4), px(6)))
        grid = ttk.Frame(body, style='CardInner.TFrame')
        grid.pack(fill='x')
        names = [score.NAMES[s] for s in score.STATS]
        slot_names = [NO_DATA] + [score.SLOT_NAMES[s] for s in score.SLOTS]
        set_names = [NO_DATA] + list(score.SETS)
        self.level_box = self.combo(grid, [str(n) for n in score.LEVELS], 6)
        self.rarity_box = self.combo(grid, list(score.RARITIES), 9)
        self.enhance_box = self.combo(grid, [f'+{n}' for n in score.ENHANCE_STEPS], 6)
        self.slot_box = self.combo(grid, slot_names, 9)
        self.slot_box.unbind('<<ComboboxSelected>>')
        self.slot_box.bind('<<ComboboxSelected>>', self.on_slot_selected)
        self.set_box = self.combo(grid, set_names, 22)
        self.main_box = self.combo(grid, names, 20)
        # Compact 2-column top rows so both cards fit cleanly inside 1096x720 at 150% DPI.
        self._tr(ttk.Label(grid, style='Card.TLabel'), 'lbl_level').grid(row=0, column=0, sticky='w', padx=(0, px(6)), pady=px(2))
        self.level_box.grid(row=0, column=1, sticky='w', padx=(0, px(12)), pady=px(2))
        self._tr(ttk.Label(grid, style='Card.TLabel'), 'lbl_rarity').grid(row=0, column=2, sticky='w', padx=(0, px(6)), pady=px(2))
        self.rarity_box.grid(row=0, column=3, sticky='w', pady=px(2))
        self._tr(ttk.Label(grid, style='Card.TLabel'), 'lbl_enhance').grid(row=1, column=0, sticky='w', padx=(0, px(6)), pady=px(2))
        self.enhance_box.grid(row=1, column=1, sticky='w', padx=(0, px(12)), pady=px(2))
        self._tr(ttk.Label(grid, style='Card.TLabel'), 'lbl_slot').grid(row=1, column=2, sticky='w', padx=(0, px(6)), pady=px(2))
        self.slot_box.grid(row=1, column=3, sticky='w', pady=px(2))
        self._tr(ttk.Label(grid, style='Card.TLabel'), 'lbl_set').grid(row=2, column=0, sticky='w', padx=(0, px(6)), pady=px(2))
        self.set_box.grid(row=2, column=1, columnspan=3, sticky='w', pady=px(2))
        self._tr(ttk.Label(grid, style='Card.TLabel'), 'lbl_main').grid(row=3, column=0, sticky='w', padx=(0, px(6)), pady=px(2))
        self.main_box.grid(row=3, column=1, columnspan=2, sticky='w', pady=px(2))
        self.main_value = ttk.Label(grid, style='Card.TLabel')
        self.main_value.grid(row=3, column=3, sticky='w', padx=(px(6), 0), pady=px(2))
        table = ttk.Frame(body, style='CardInner.TFrame')
        table.pack(fill='x', pady=(px(8), 0))
        self._tr(ttk.Label(table, style='CardStrong.TLabel'), 'lbl_subs').grid(row=0, column=0, sticky='w')
        self._tr(ttk.Label(table, style='CardMuted.TLabel'), 'lbl_value').grid(row=0, column=1, columnspan=2, sticky='w',
                                                                                padx=(px(6), 0))
        self._tr(ttk.Label(table, style='CardMuted.TLabel'), 'lbl_rolls').grid(row=0, column=3, sticky='w',
                                                                                padx=(px(8), 0))
        mod_head = self._tr(ttk.Label(table, style='CardMuted.TLabel'), 'lbl_mod')
        mod_head.grid(row=0, column=4, sticky='w', padx=(px(8), 0))
        self.mod_tip = Tip(mod_head, t('tip_mod'))
        check = (self.root.register(lambda text: text == '' or (text.isdecimal() and len(text) <= 4)), '%P')
        self.rows = []
        for i in range(ROWS):
            box = self.combo(table, [NO_DATA] + names, 20)
            box.grid(row=i + 1, column=0, sticky='w', pady=px(2))
            var = tk.StringVar(self.root)
            entry = ttk.Entry(table, textvariable=var, width=6, justify='right', validate='key', validatecommand=check)
            entry.grid(row=i + 1, column=1, sticky='w', padx=(px(6), 0), pady=px(2))
            var.trace_add('write', lambda *_: self.changed())
            unit = ttk.Label(table, style='CardMuted.TLabel', width=2)
            unit.grid(row=i + 1, column=2, sticky='w', padx=(px(2), 0))
            rolls = ttk.Label(table, style='CardMuted.TLabel', width=3)
            rolls.grid(row=i + 1, column=3, sticky='w', padx=(px(8), 0))
            mod_var = tk.BooleanVar(self.root, value=False)
            mod_chk = ttk.Checkbutton(table, variable=mod_var, style='Check.TCheckbutton',
                                      command=lambda idx=i: self.toggle_mod(idx))
            mod_chk.grid(row=i + 1, column=4, sticky='w', padx=(px(10), 0))
            self.rows.append({'box': box, 'var': var, 'entry': entry, 'unit': unit, 'rolls': rolls,
                              'mod_var': mod_var, 'mod_chk': mod_chk})
        self.hint = ttk.Label(body, style='CardMuted.TLabel', justify='left', wraplength=px(ITEM_W - 40))
        self.hint.pack(anchor='w', pady=(px(6), 0))
        row = ttk.Frame(body, style='CardInner.TFrame')
        self._tr(ttk.Label(row, style='Card.TLabel'), 'lang_label').pack(side='left', padx=(0, px(8)))
        self.lang_box = self.combo(row, list(i18n.LANGUAGES.values()), 12)
        self.lang_box.unbind('<<ComboboxSelected>>')
        self.lang_box.bind('<<ComboboxSelected>>', lambda e: self.set_language(list(i18n.LANGUAGES)[self.lang_box.current()]))
        self.lang_box.current(list(i18n.LANGUAGES).index(i18n.get_language()))
        self.lang_box.pack(side='left')
        if not self.hub:
            row.pack(side='bottom', anchor='w', pady=(px(10), 0))

    def on_slot_selected(self, _event=None):
        self.slot_box.selection_clear()
        slot = SLOT_KEY_OF.get(self.slot_box.get())
        if slot and len(score.SLOT_MAINS[slot]) == 1:
            self.main_box.set(score.NAMES[score.SLOT_MAINS[slot][0]])
        self.changed()

    def toggle_mod(self, index):
        if self.rows[index]['mod_var'].get():
            for i, row in enumerate(self.rows):
                if i != index:
                    row['mod_var'].set(False)
        self.changed()

    def build_score(self, parent, px):
        _, head, _, body = self.card(parent, 'card_score', side='left', expand=True, padx=(px(CARD_GAP), 0))
        self.score_help_btn = info_button(head, self.skin,
                                          lambda: show_help(self.root, self.skin.colors, t('card_score'), t('help_score'),
                                                            i18n.get_language()),
                                          i18n.get_language)
        self.score_help_btn.pack(side='left', padx=(px(INFO_GAP), 0))
        wrap = (px(TOOL_SIZE[0]) - px(MARGIN[0]) - px(MARGIN[2]) - px(ITEM_W) - px(CARD_GAP) - px(CARD_PAD[0])
                - px(CARD_PAD[2]))
        self.empty = ttk.Label(body, style='CardBody.TLabel', justify='left', wraplength=wrap)
        self.score_label = ttk.Label(body, style='Score.TLabel')
        self.reforge_label = ttk.Label(body, style='Big.TLabel')
        self.fribbels_label = ttk.Label(body, style='CardMuted.TLabel')
        self.eff_label = ttk.Label(body, style='CardBody.TLabel', justify='left', wraplength=wrap)
        self.warn_label = ttk.Label(body, style='CardWarn.TLabel', justify='left', wraplength=wrap)
        self.plan = ttk.Frame(body, style='CardInner.TFrame')
        ttk.Separator(self.plan).pack(fill='x', pady=(0, px(8)))
        self.plan_title = ttk.Label(self.plan, style='Section.TLabel')
        self.plan_title.pack(anchor='w')
        row = ttk.Frame(self.plan, style='CardInner.TFrame')
        row.pack(anchor='w', pady=(px(TITLE_GAP), px(8)))
        self._tr(ttk.Label(row, style='Card.TLabel'), 'lbl_target').pack(side='left', padx=(0, px(6)))
        check = (self.root.register(lambda text: text == '' or (text.isdecimal() and len(text) <= 3)), '%P')
        self.target_var = tk.StringVar(self.root)
        self.target_entry = ttk.Entry(row, textvariable=self.target_var, width=4, justify='right', validate='key',
                                      validatecommand=check)
        self.target_entry.pack(side='left')
        self.target_var.trace_add('write', lambda *_: self.target_changed())
        self.preset_btns = []
        self.preset_tips = []
        for preset_key, val in score.TARGET_PRESETS:
            btn = ttk.Button(row, text=str(val), style='Card.TButton',
                             command=lambda v=val: self.set_target_preset(v))
            btn.pack(side='left', padx=(px(4), 0))
            tip = Tip(btn, t('tip_preset_' + preset_key, score=val))
            self.preset_btns.append((btn, preset_key, val))
            self.preset_tips.append(tip)
        self._tr(ttk.Label(row, style='Card.TLabel'), 'lbl_speed_target').pack(side='left', padx=(px(12), px(6)))
        spd_check = (self.root.register(lambda text: text == '' or (text.isdecimal() and len(text) <= 2)), '%P')
        self.speed_target_var = tk.StringVar(self.root)
        self.speed_target_entry = ttk.Entry(row, textvariable=self.speed_target_var, width=3, justify='right',
                                            validate='key', validatecommand=spd_check)
        self.speed_target_entry.pack(side='left')
        self.speed_target_var.trace_add('write', lambda *_: self.target_changed())
        self.line1 = ttk.Label(self.plan, style='CardBody.TLabel', justify='left', wraplength=wrap)
        self.line2 = ttk.Label(self.plan, style='CardBody.TLabel', justify='left', wraplength=wrap)
        self.advice = ttk.Label(self.plan, style='Card.muted.Pill.TLabel')
        self.speed_line = ttk.Label(self.plan, style='CardMuted.TLabel', justify='left', wraplength=wrap)
        self.mod_line = ttk.Label(self.plan, style='CardBody.TLabel', justify='left', wraplength=wrap)
        self.plan_note = ttk.Label(self.plan, style='CardMuted.TLabel', justify='left', wraplength=wrap)
        self.check = ttk.Label(self.plan, style='CardBodyMuted.TLabel', justify='left', wraplength=wrap)

    def build_bulk(self, parent, px):
        left_col = ttk.Frame(parent, width=px(BULK_GRID_W))
        left_col.pack(side='left', fill='y')
        left_col.pack_propagate(False)
        _, head, _, body = self.card(left_col, 'card_bulk_grid', expand=True)
        self.bulk_help_btn = info_button(head, self.skin,
                                         lambda: show_help(self.root, self.skin.colors, t('card_bulk_grid'),
                                                           t('help_bulk'), i18n.get_language()),
                                         i18n.get_language)
        self.bulk_help_btn.pack(side='left', padx=(px(INFO_GAP), 0))
        self.bulk_clear_btn = self._tr(ttk.Button(head, style='Card.TButton', command=self.clear_bulk), 'btn_clear')
        self.bulk_clear_btn.pack(side='right')
        controls = ttk.Frame(body, style='CardInner.TFrame')
        controls.pack(fill='x')
        self.bulk_read_btn = self._tr(ttk.Button(controls, style='Card.TButton', command=self.start_read), 'btn_read')
        self.bulk_read_btn.pack(side='left', padx=(0, px(8)))
        self.bulk_switch = self._tr(ttk.Checkbutton(controls, style='Switch.TCheckbutton', variable=self.auto,
                                                    command=self.toggle_read), 'auto_read')
        self.bulk_switch.pack(side='left')
        levels_row = ttk.Frame(body, style='CardInner.TFrame')
        levels_row.pack(fill='x', pady=(px(4), 0))
        self._tr(ttk.Label(levels_row, style='CardMuted.TLabel'), 'lbl_levels').pack(side='left', padx=(0, px(6)))
        self.bulk_level_chks = {}
        for lv in score.LEVELS:
            chk = ttk.Checkbutton(levels_row, text=str(lv), variable=self.bulk_level_vars[lv],
                                  style='Check.TCheckbutton', command=self.on_bulk_levels_changed)
            chk.pack(side='left', padx=(0, px(10)))
            self.bulk_level_chks[lv] = chk
        self.bulk_read_note = ttk.Label(body, style='CardMuted.TLabel', wraplength=px(BULK_GRID_W - 40))
        self.bulk_read_note.pack(anchor='w', pady=(px(2), px(6)))
        grid_wrap = ttk.Frame(body, style='CardInner.TFrame')
        grid_wrap.pack(fill='both', expand=True)
        for c in range(bulk.GRID_COLS):
            grid_wrap.columnconfigure(c, weight=1, uniform='bulk_col')
        for r in range(bulk.GRID_ROWS):
            grid_wrap.rowconfigure(r, weight=1, uniform='bulk_row')
        self.bulk_tiles = []
        for idx in range(bulk.GRID_SLOTS):
            r, c = divmod(idx, bulk.GRID_COLS)
            outer = tk.Frame(grid_wrap, bd=0, highlightthickness=1, cursor='hand2')
            outer.grid(row=r, column=c, sticky='nsew', padx=px(3), pady=px(3))
            inner = tk.Frame(outer, bd=0, padx=px(6), pady=px(4))
            inner.pack(fill='both', expand=True)
            top = tk.Label(inner, anchor='w', font=self.skin.font((FONT, -12)))
            top.pack(fill='x')
            mid = tk.Label(inner, anchor='w', font=self.skin.font((FONT + ' Semibold', -14)))
            mid.pack(fill='x', pady=(px(2), px(2)))
            bot = tk.Label(inner, anchor='w', font=self.skin.font((FONT, -12)))
            bot.pack(fill='x')
            for w in (outer, inner, top, mid, bot):
                w.bind('<Button-1>', lambda _e, i=idx: self.select_bulk_cell(i))
            self.bulk_tiles.append({'outer': outer, 'inner': inner, 'top': top, 'mid': mid, 'bot': bot})

        _, d_head, _, d_body = self.card(parent, 'card_bulk_detail', side='left', expand=True, padx=(px(CARD_GAP), 0))
        self.open_single_btn = self._tr(ttk.Button(d_head, style='Card.TButton',
                                                   command=self.open_selected_in_single), 'btn_open_single')
        self.open_single_btn.pack(side='right')
        self.open_single_tip = Tip(self.open_single_btn, t('tip_open_single'))
        self.open_single_btn.state(['disabled'])
        wrap = (px(TOOL_SIZE[0]) - px(MARGIN[0]) - px(MARGIN[2]) - px(BULK_GRID_W) - px(CARD_GAP) - px(CARD_PAD[0])
                - px(CARD_PAD[2]))
        t_row = ttk.Frame(d_body, style='CardInner.TFrame')
        t_row.pack(fill='x', pady=(0, px(6)))
        self._tr(ttk.Label(t_row, style='Card.TLabel'), 'lbl_target').pack(side='left', padx=(0, px(6)))
        self.bulk_target_entry = ttk.Entry(t_row, textvariable=self.target_var, width=4, justify='right',
                                           validate='key',
                                           validatecommand=(self.root.register(
                                               lambda text: text == '' or (text.isdecimal() and len(text) <= 3)), '%P'))
        self.bulk_target_entry.pack(side='left')
        self.bulk_preset_tips = []
        for preset_key, val in score.TARGET_PRESETS:
            btn = ttk.Button(t_row, text=str(val), style='Card.TButton',
                             command=lambda v=val: self.set_target_preset(v))
            btn.pack(side='left', padx=(px(4), 0))
            self.bulk_preset_tips.append((Tip(btn, t('tip_preset_' + preset_key, score=val)), preset_key, val))
        s_row = ttk.Frame(d_body, style='CardInner.TFrame')
        s_row.pack(fill='x', pady=(0, px(8)))
        self._tr(ttk.Label(s_row, style='Card.TLabel'), 'lbl_speed_target').pack(side='left', padx=(0, px(6)))
        self.bulk_speed_entry = ttk.Entry(s_row, textvariable=self.speed_target_var, width=3, justify='right',
                                          validate='key',
                                          validatecommand=(self.root.register(
                                              lambda text: text == '' or (text.isdecimal() and len(text) <= 2)), '%P'))
        self.bulk_speed_entry.pack(side='left')
        ttk.Separator(d_body).pack(fill='x', pady=(0, px(8)))
        self.bulk_empty = ttk.Label(d_body, style='CardBodyMuted.TLabel', justify='left', wraplength=wrap)
        self.bulk_detail_box = ttk.Frame(d_body, style='CardInner.TFrame')
        self.bulk_head_lbl = ttk.Label(self.bulk_detail_box, style='Big.TLabel', justify='left', wraplength=wrap)
        self.bulk_main_lbl = ttk.Label(self.bulk_detail_box, style='CardBody.TLabel', justify='left', wraplength=wrap)
        self.bulk_sub_lbls = [ttk.Label(self.bulk_detail_box, style='CardBody.TLabel', justify='left', wraplength=wrap)
                              for _ in range(ROWS)]
        self.bulk_score_lbl = ttk.Label(self.bulk_detail_box, style='Score.TLabel', justify='left')
        self.bulk_reforge_lbl = ttk.Label(self.bulk_detail_box, style='CardBody.TLabel', justify='left', wraplength=wrap)
        self.bulk_eff_lbl = ttk.Label(self.bulk_detail_box, style='CardMuted.TLabel', justify='left', wraplength=wrap)
        self.bulk_sim_lbl = ttk.Label(self.bulk_detail_box, style='CardBody.TLabel', justify='left', wraplength=wrap)
        self.bulk_advice_lbl = ttk.Label(self.bulk_detail_box, style='Card.muted.Pill.TLabel')
        self.bulk_speed_lbl = ttk.Label(self.bulk_detail_box, style='CardMuted.TLabel', justify='left', wraplength=wrap)
        self.bulk_mod_lbl = ttk.Label(self.bulk_detail_box, style='CardBody.TLabel', justify='left', wraplength=wrap)
        self.read_status()

    def set_target_preset(self, value):
        self.target_var.set(str(value))
        self.recalc(user=True)

    def default_read_key(self):
        if self.cfg.get('mode') == 'bulk':
            return 'read_ready_bulk'
        return 'read_ready_emu' if self.cfg.get('source') == 'emulator' else 'read_ready'

    def show_mode(self, mode):
        self.cfg['mode'] = mode if mode in MODES else 'single'
        self.mode_var.set(self.cfg['mode'])
        self.single_body.pack_forget()
        self.bulk_body.pack_forget()
        if self.cfg['mode'] == 'bulk':
            self.bulk_body.pack(fill='both', expand=True)
        else:
            self.single_body.pack(fill='both', expand=True)
        if not self.read_job and self.read_key in ('read_ready', 'read_ready_emu', 'read_ready_bulk'):
            self.read_key = self.default_read_key()
            if hasattr(self, 'read_note'):
                self.read_status()

    def change_mode(self):
        mode = self.mode_var.get()
        if mode not in MODES or mode == self.cfg['mode']:
            return
        self.show_mode(mode)
        if not self.read_job:
            self.read_key = self.default_read_key()
            self.read_status()
        self.render()
        self.save()

    def change_source(self):
        source = self.source_var.get()
        if source not in gamewin.SOURCES or source == self.cfg['source']:
            return
        self.cfg['source'] = source
        self.last_read = None
        if not self.read_job:
            self.read_key = self.default_read_key()
            self.read_status()
        self.save()

    def on_bulk_levels_changed(self):
        chosen = [lv for lv in score.LEVELS if self.bulk_level_vars[lv].get()]
        if not chosen:
            chosen = [85]
            self.bulk_level_vars[85].set(True)
        self.cfg['bulk_levels'] = chosen
        self.evaluate_bulk()
        self.render()
        self.save()

    def select_bulk_cell(self, index):
        if not 0 <= index < bulk.GRID_SLOTS:
            return
        self.bulk_selected = index
        self.render_bulk()

    def clear_bulk(self):
        self.bulk_grid = None
        self.bulk_views = {}
        self.bulk_selected = None
        self.render()

    def open_selected_in_single(self):
        if self.bulk_grid is None or self.bulk_selected is None:
            return
        cell = self.bulk_grid.cells[self.bulk_selected]
        if cell is None:
            return
        self.loading = True
        try:
            self.show_item(clean_item(cell.to_item()))
            self.exact_rolls = list(cell.rolls) if cell.rolls else None
            self.real_enhance = cell.enhance
        finally:
            self.loading = False
        self.show_mode('single')
        self.read_key = 'read_ok_exact' if self.exact_rolls else ('read_step' if cell.enhance % score.ROLL_EVERY else 'read_ok')
        self.read_status()
        self.recalc(user=False)

    def evaluate_bulk(self):
        self.bulk_views = {}
        if self.bulk_grid is None:
            return
        allowed = set(self.cfg['bulk_levels'])
        target, target_spd = self.cfg['target_score'], self.cfg['target_speed']
        for i, cell in enumerate(self.bulk_grid.cells):
            if cell is None:
                continue
            if cell.level not in allowed:
                self.bulk_views[i] = {'filtered': True}
                continue
            self.bulk_views[i] = evaluate(cell.to_item(), target, target_spd,
                                          exact_rolls=cell.rolls, real_enhance=cell.enhance)

    def render_bulk(self):
        c = self.palette()
        px = self.skin.px
        cells = self.bulk_grid.cells if self.bulk_grid else (None,) * bulk.GRID_SLOTS
        num = numfmt.number
        for i, tile in enumerate(self.bulk_tiles):
            cell = cells[i]
            view = self.bulk_views.get(i)
            selected = self.bulk_selected == i
            border = c['accent'] if selected else c['card_line']
            bg = c['hover'] if selected else c['panel']
            tile['outer'].configure(bg=bg, highlightbackground=border, highlightcolor=border)
            tile['inner'].configure(bg=bg)
            if cell is None:
                tile['top'].configure(text=f'#{i + 1}', bg=bg, fg=c['muted'])
                tile['mid'].configure(text=NO_DATA, bg=bg, fg=c['muted'])
                tile['bot'].configure(text=t('bulk_empty_slot'), bg=bg, fg=c['muted'])
                continue
            tile['top'].configure(text=f'Lv{cell.level} +{cell.enhance} · {cell.rarity}', bg=bg, fg=c['muted'])
            if view and view.get('filtered'):
                tile['mid'].configure(text=f'ES {num(cell.points)}', bg=bg, fg=c['disabled'])
                tile['bot'].configure(text=t('bulk_filtered'), bg=bg, fg=c['disabled'])
                continue
            if not view or view.get('state') != 'ok' or view.get('odd'):
                tile['mid'].configure(text=f'ES {num(cell.points)}', bg=bg, fg=c['warn'])
                tile['bot'].configure(text=t('st_check'), bg=bg, fg=c['warn'])
                continue
            if 'sim' in view:
                mid_text = f"{num(view['score'])} → {num(view['sim']['median'])}"
                sp = view.get('speed_check')
                if sp and sp.get('worth') and view.get('advice') == score.STOP:
                    bot_text, role = t('bulk_cell_speed'), 'accent'
                elif 'advice' in view:
                    bot_text, role = t('bulk_cell_' + view['advice']), ADVICE[view['advice']]
                else:
                    bot_text, role = t('bulk_cell_no_target'), 'accent'
            else:
                mid_text = f"{num(view['final'])}"
                if 'verdict' in view:
                    bot_text, role = t('bulk_cell_' + view['verdict']), VERDICT[view['verdict']]
                else:
                    bot_text, role = t('bulk_cell_no_target'), 'accent'
            tile['mid'].configure(text=mid_text, bg=bg, fg=c['fg'])
            tile['bot'].configure(text=bot_text, bg=bg, fg=c[role])

        for w in (self.bulk_empty, self.bulk_detail_box):
            w.pack_forget()
        for w in (self.bulk_head_lbl, self.bulk_main_lbl, *self.bulk_sub_lbls, self.bulk_score_lbl,
                  self.bulk_reforge_lbl, self.bulk_eff_lbl, self.bulk_sim_lbl, self.bulk_advice_lbl,
                  self.bulk_speed_lbl, self.bulk_mod_lbl):
            w.pack_forget()
        sel_cell = cells[self.bulk_selected] if self.bulk_selected is not None else None
        if sel_cell is None:
            self.open_single_btn.state(['disabled'])
            self.bulk_empty.configure(text=t('bulk_empty'))
            self.bulk_empty.pack(anchor='w')
            return
        self.open_single_btn.state(['!disabled'])
        self.bulk_detail_box.pack(fill='both', expand=True)
        self.bulk_head_lbl.configure(text=t('bulk_slot_head', n=sel_cell.index + 1, level=sel_cell.level,
                                            rarity=sel_cell.rarity, enhance=sel_cell.enhance))
        self.bulk_head_lbl.pack(anchor='w')
        main_val = num(sel_cell.shown) + ('%' if sel_cell.main in score.PERCENT else '')
        self.bulk_main_lbl.configure(text=t('bulk_main_line', stat=score.NAMES[sel_cell.main], value=main_val))
        self.bulk_main_lbl.pack(anchor='w', pady=(px(2), px(4)))
        for i in range(ROWS):
            lbl = self.bulk_sub_lbls[i]
            if i < len(sel_cell.subs):
                stat, val = sel_cell.subs[i]
                unit = '%' if stat in score.PERCENT else ''
                roll_n = sel_cell.rolls[i] if sel_cell.rolls and i < len(sel_cell.rolls) else None
                gain = sel_cell.gains[i] if sel_cell.gains and i < len(sel_cell.gains) else None
                parts = [f'{score.NAMES[stat]} {num(val)}{unit}']
                if roll_n:
                    parts.append(f'({roll_n})')
                if gain:
                    parts.append(f'(+{num(gain)}{unit})')
                lbl.configure(text=' '.join(parts), style='CardBody.TLabel')
                lbl.pack(anchor='w')
            elif sel_cell.sub4_locked and i == 3:
                lbl.configure(text=t('bulk_sub_locked'), style='CardMuted.TLabel')
                lbl.pack(anchor='w')
        view = self.bulk_views.get(sel_cell.index)
        if not view or view.get('filtered'):
            self.bulk_score_lbl.configure(text=t('equipment_score', score=num(sel_cell.points)), style='ScoreMuted.TLabel')
            self.bulk_score_lbl.pack(anchor='w', pady=(px(6), 0))
            return
        self.bulk_score_lbl.configure(text=t('equipment_score', score=num(view['score'])), style='Score.TLabel')
        self.bulk_score_lbl.pack(anchor='w', pady=(px(6), 0))
        if 'reforged' in view:
            self.bulk_reforge_lbl.configure(text=t('after_reforge', score=num(view['reforged'])))
            self.bulk_reforge_lbl.pack(anchor='w')
        if not view.get('odd') and 'archetype' in view:
            arch = view['archetype']
            arch_name, syn_name = t('arch_' + arch['best']), t('syn_' + arch['synergy'])
            eff = view.get('efficiency')
            txt = (t('eff_line_no_pct', arch=arch_name, score=num(arch['scores'][arch['best']]), syn=syn_name)
                   if eff is None else t('eff_line', eff=num(eff), arch=arch_name,
                                         score=num(arch['scores'][arch['best']]), syn=syn_name))
            self.bulk_eff_lbl.configure(text=txt)
            self.bulk_eff_lbl.pack(anchor='w', pady=(px(2), 0))
        target = self.cfg['target_score']
        if 'sim' in view:
            sim = view['sim']
            sim_txt = t('at15_reforged' if sim['reforged'] else 'at15', median=num(sim['median']),
                        p10=num(sim['p10']), p90=num(sim['p90']))
            if 'advice' in view:
                sim_txt += '\n' + t('chance', target=num(target), pct=view['pct'])
                color = ADVICE[view['advice']]
                self.bulk_advice_lbl.configure(text=t('adv_' + view['advice']), style=f'Card.{color}.Pill.TLabel')
                self.bulk_advice_lbl.pack(anchor='w', pady=(px(4), 0))
            self.bulk_sim_lbl.configure(text=sim_txt)
            self.bulk_sim_lbl.pack(anchor='w', pady=(px(4), 0))
        elif 'verdict' in view:
            color = VERDICT[view['verdict']]
            self.bulk_sim_lbl.configure(text=t('final_vs_reforged' if 'reforged' in view else 'final_vs',
                                               score=num(view['final']), target=num(target)))
            self.bulk_sim_lbl.pack(anchor='w', pady=(px(4), 0))
            self.bulk_advice_lbl.configure(text=t('verdict_' + view['verdict']), style=f'Card.{color}.Pill.TLabel')
            self.bulk_advice_lbl.pack(anchor='w', pady=(px(4), 0))
        if 'speed_check' in view:
            sp = view['speed_check']
            try_spd = sp['worth'] and view.get('advice') == score.STOP
            self.bulk_speed_lbl.configure(
                text=t('speed_line_try' if try_spd else 'speed_line', pct=sp['pct'],
                       target=num(sp['target']), max_spd=num(sp['max_speed'])),
                style='Card.accent.Pill.TLabel' if try_spd else 'CardMuted.TLabel')
            self.bulk_speed_lbl.pack(anchor='w', pady=(px(4), 0))
        if 'mod_suggestion' in view:
            ms = view['mod_suggestion']
            self.bulk_mod_lbl.configure(text=t('mod_suggest', old=score.NAMES[ms['old_stat']], rolls=ms['rolls'],
                                               new=score.NAMES[ms['new_stat']], lo=num(ms['lo']), hi=num(ms['hi']),
                                               gain=num(ms['gain']), arch=t('arch_' + ms['archetype'])))
            self.bulk_mod_lbl.pack(anchor='w', pady=(px(4), 0))

    def apply_theme(self):
        c, s = self.palette(), self.style
        s.theme_use('clam')
        self.skin.apply(c)
        apply_base_styles(s, c, FONT)
        s.configure('CardBody.TLabel', background=c['card'], foreground=c['fg'], font=(FONT, 10))
        s.configure('CardBodyMuted.TLabel', background=c['card'], foreground=c['muted'], font=(FONT, 10))
        s.configure('CardStrong.TLabel', background=c['card'], foreground=c['fg'], font=(FONT + ' Semibold', 9))
        s.configure('CardMuted.TLabel', background=c['card'], foreground=c['muted'], font=(FONT, 9))
        s.configure('CardWarn.TLabel', background=c['card'], foreground=c['warn'], font=(FONT, 9))
        font = self.skin.font
        s.configure('Big.TLabel', background=c['card'], foreground=c['fg'], font=font((FONT + ' Semibold', -16)))
        s.configure('Score.TLabel', background=c['card'], foreground=c['fg'], font=font((FONT + ' Semibold', -28)))
        s.configure('ScoreMuted.TLabel', background=c['card'], foreground=c['muted'], font=font((FONT + ' Semibold', -28)))
        s.layout('fg.Pill.TLabel', s.layout('muted.Pill.TLabel'))
        s.configure('fg.Pill.TLabel', background=c['bg'], foreground=c['fg'], padding=0,
                    font=s.lookup('muted.Pill.TLabel', 'font'))
        for key in Skin.PILLS + ('fg',):
            s.configure(f'Card.{key}.Pill.TLabel', background=c['card'], foreground=c[key], padding=0,
                        font=(FONT + ' Semibold', 10))
        s.configure('TCombobox', foreground=c['fg'], padding=(6, 1))
        s.map('TCombobox', foreground=[('disabled', c['disabled']), ('readonly', c['fg'])], selectbackground=[('readonly', c['panel'])],
              selectforeground=[('readonly', c['fg'])])
        s.map('Unset.Card.TCombobox', foreground=[('disabled', c['disabled']), ('readonly', c['muted'])])
        s.layout('Bad.Card.TCombobox', [('Bad.Round.field', {'sticky': 'nswe', 'children': [
            ('Chevron.arrow', {'side': 'right', 'sticky': ''}),
            ('Combobox.padding', {'sticky': 'nswe', 'children': [('Combobox.textarea', {'sticky': 'nswe'})]})]})])
        s.configure('TSeparator', background=mix(c['card'], c['border'], 0.6))
        self.root.configure(bg=c['bg'])
        for box in self.boxes:
            color_dropdown(box, c)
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
        if self.hub:
            self.apply_theme()
        else:
            theme_transition(self.root, self.apply_theme)
        self.save()

    def bar_tip(self, key):
        c = self.cfg
        return t({'pin': 'tip_unpin' if c['topmost'] else 'tip_pin',
                  'theme': 'tip_to_light' if c['theme'] == 'dark' else 'tip_to_dark'}[key])

    def toggle_topmost(self):
        self.set_topmost(not self.cfg['topmost'])

    def set_topmost(self, value):
        value = bool(value)
        if value != self.cfg['topmost']:
            self.cfg['topmost'] = value
            self.apply_topmost()
            self.save()

    def apply_topmost(self):
        self.root.attributes('-topmost', self.cfg['topmost'])
        self.icons.show('pin', 'pin' if self.cfg['topmost'] else 'pin_off', on=self.cfg['topmost'], tip=self.bar_tip('pin'))

    def set_language(self, code):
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
        self.read_status()
        for widget, key, kw in self._texts:
            widget.configure(text=t(key, **kw))
        for key in ('pin', 'theme'):
            self.icons.tips[key].text = self.bar_tip(key)
        self.clear_tip.text = t('tip_clear')
        self.mod_tip.text = t('tip_mod')
        self.open_single_tip.text = t('tip_open_single')
        for (_, preset_key, val), tip in zip(self.preset_btns, self.preset_tips):
            tip.text = t('tip_preset_' + preset_key, score=val)
        for tip, preset_key, val in self.bulk_preset_tips:
            tip.text = t('tip_preset_' + preset_key, score=val)
        self.render()

    def read_status(self):
        warn = self.read_key in ('read_window', 'read_emu_wait', 'read_emu_adb_off', 'read_small',
                                 'read_bulk_small', 'read_bulk_need_calib', 'read_failed')
        style = 'CardWarn.TLabel' if warn else 'CardMuted.TLabel'
        if self.read_key == 'read_ok_bulk':
            n = sum(1 for c in (self.bulk_grid.cells if self.bulk_grid else ()) if c is not None)
            text = t(self.read_key, n=n)
        else:
            text = t(self.read_key)
        self.read_note.configure(text=text, style=style)
        if hasattr(self, 'bulk_read_note'):
            self.bulk_read_note.configure(text=text, style=style)

    def toggle_read(self):
        slide_switch(self.switch, self.auto.get())
        if hasattr(self, 'bulk_switch'):
            slide_switch(self.bulk_switch, self.auto.get())
        if self.auto.get():
            self.start_read()
        else:
            self.stop_read()

    def stop_read(self):
        self.auto.set(False)
        if hasattr(self, 'switch'):
            slide_switch(self.switch, False)
        if hasattr(self, 'bulk_switch'):
            slide_switch(self.bulk_switch, False)
        if self.read_job:
            self.root.after_cancel(self.read_job)
        self.read_job = self.last_read = None
        self.read_btn.state(['!disabled'])
        if hasattr(self, 'bulk_read_btn'):
            self.bulk_read_btn.state(['!disabled'])
        self.read_key = self.default_read_key()
        self.read_status()

    def capture_item(self):
        source = self.cfg.get('source', 'steam')
        mode = self.cfg.get('mode', 'single')
        window = gamewin.open_source(source)
        try:
            pair = inventory.capture_pair(window, min_width=960, small_key='read_small')
            if isinstance(pair, str):
                return pair
            first, second = pair
            if self.reader is None:
                self.reader = inventory.Reader()
            if self.bulk_reader is None:
                self.bulk_reader = bulk.BulkReader()
            if self.enhance_reader is None:
                self.enhance_reader = bulk.EnhanceReader()

            def try_bulk():
                if not self.bulk_reader.ready or first.shape[1] < bulk.BULK_MIN_W:
                    return None
                got = self.bulk_reader.read(first, allowed_levels=score.LEVELS)
                if got is not None and got.valid() and got == self.bulk_reader.read(second, allowed_levels=score.LEVELS):
                    return got
                return None

            def try_single():
                got = self.reader.read(first)
                if got is not None and got.valid() and got == self.reader.read(second):
                    return got
                if self.enhance_reader.ready:
                    enh = self.enhance_reader.read(first)
                    if enh is not None and enh.valid() and enh == self.enhance_reader.read(second):
                        return enh
                return None

            if mode == 'bulk':
                result = try_bulk() or try_single()
                if result is not None:
                    return result
                if first.shape[1] < bulk.BULK_MIN_W:
                    return 'read_bulk_small'
                return 'read_bulk_need_calib' if not self.bulk_reader.ready else 'read_failed'
            result = try_single() or try_bulk()
            return result if result is not None else 'read_failed'
        finally:
            window.close()

    def start_read(self):
        if self.read_job:
            self.root.after_cancel(self.read_job)
        if self.read_thread and self.read_thread.is_alive():
            self.read_job = self.root.after(80, self.start_read)
            return
        self.read_btn.state(['disabled'])
        if hasattr(self, 'bulk_read_btn'):
            self.bulk_read_btn.state(['disabled'])
        if not self.auto.get() or self.read_key == self.default_read_key():
            self.read_key = 'reading'
            self.read_status()
        record = usage_stats.for_run('gear-check')
        source = self.cfg.get('source', 'steam')
        result = []

        def work():
            try:
                result.append(self.capture_item())
            except Exception as exc:
                result.append(exc)

        def finish():
            if self.read_thread.is_alive():
                self.read_job = self.root.after(50, finish)
                return
            self.read_job = None
            self.read_btn.state(['!disabled'])
            if hasattr(self, 'bulk_read_btn'):
                self.bulk_read_btn.state(['!disabled'])
            value = result[0]
            if isinstance(value, Exception):
                self.stop_read()
                raise value
            self.apply_read(value, record, platform=source)
            if self.auto.get():
                self.read_job = self.root.after(800, self.start_read)

        self.read_thread = threading.Thread(target=work, daemon=True)
        self.read_thread.start()
        self.read_job = self.root.after(50, finish)

    def apply_read(self, value, record, platform=None):
        platform = platform or self.cfg.get('source', 'steam')
        if isinstance(value, str):
            self.read_key = value
            self.last_read = None
            self.render()
        elif isinstance(value, bulk.BulkGrid):
            if value != self.last_read or not self.auto.get():
                self.bulk_grid = value
                first_filled = next((i for i, cell in enumerate(value.cells) if cell is not None), None)
                if self.bulk_selected is None or value.cells[self.bulk_selected] is None:
                    self.bulk_selected = first_filled
                self.show_mode('bulk')
                self.evaluate_bulk()
                self.last_read = value
                self.read_key = 'read_ok_bulk'
                self.render()
                record(platform)
                if self.hub:
                    self.hub.report(used=True)
        elif value != self.last_read or not self.auto.get():
            is_enhance = isinstance(value, bulk.EnhanceReading)
            self.loading = True
            try:
                if is_enhance:
                    self.show_item(clean_item(value.to_item()))
                    self.exact_rolls = list(value.rolls)
                    self.real_enhance = value.enhance
                else:
                    self.show_item(clean_item(dict(value._asdict(), set=value.gear_set,
                                                   subs=[dict(stat=s, value=v) for s, v in value.subs])))
                    self.exact_rolls = None
                    self.real_enhance = None
            finally:
                self.loading = False
            self.show_mode('single')
            self.last_read = value
            if is_enhance:
                self.read_key = 'read_ok_exact'
            else:
                self.read_key = 'read_step' if value.enhance % score.ROLL_EVERY else 'read_ok'
            self.recalc()
            if self.view['state'] == 'ok':
                record(platform)
                if self.hub:
                    self.hub.report(used=True)
        self.read_status()

    def show_item(self, item):
        self.level_box.set(str(item['level']))
        self.rarity_box.set(item['rarity'])
        self.enhance_box.set(f"+{item['enhance']}")
        self.slot_box.set(score.SLOT_NAMES[item['slot']] if item.get('slot') else NO_DATA)
        self.set_box.set(item['set'] if item.get('set') else NO_DATA)
        self.main_box.set(score.NAMES[item['main']] if item['main'] else '')
        mod = item.get('mod')
        for i, (row, sub) in enumerate(zip(self.rows, item['subs'])):
            row['box'].set(score.NAMES[sub['stat']] if sub['stat'] else NO_DATA)
            row['var'].set(str(sub['value']) if sub['value'] else '')
            row['mod_var'].set(mod == i)
        self.lock_enhance()

    def read_item(self):
        mod = next((i for i, row in enumerate(self.rows) if row['mod_var'].get()), None)
        gear_set = self.set_box.get()
        return {'level': int(self.level_box.get()), 'rarity': self.rarity_box.get(),
                'enhance': int(self.enhance_box.get().lstrip('+')),
                'slot': SLOT_KEY_OF.get(self.slot_box.get()),
                'set': gear_set if gear_set in score.SETS else None,
                'main': KEY_OF.get(self.main_box.get()),
                'mod': mod,
                'subs': [{'stat': KEY_OF.get(row['box'].get()),
                          'value': int(row['var'].get()) if row['var'].get() and int(row['var'].get()) else None}
                         for row in self.rows]}

    def read_target(self):
        text = self.target_var.get()
        return int(text) if text and int(text) > 0 else None

    def read_speed_target(self):
        text = self.speed_target_var.get()
        return int(text) if text and 0 < int(text) <= 40 else None

    def lock_enhance(self):
        """Level 90 items are reforged and always +15."""
        if self.level_box.get() == str(score.REFORGED_LEVEL):
            self.enhance_box.set(f'+{score.MAX_ENHANCE}')
            self.enhance_box.state(['disabled'])
        else:
            self.enhance_box.state(['!disabled', 'readonly'])

    def clear(self):
        self.exact_rolls = None
        self.real_enhance = None
        item = dict(self.read_item(), enhance=0, slot=None, set=None, main=None, mod=None, subs=EMPTY_ITEM['subs'])
        self.show_item(item)
        self.recalc()

    def changed(self):
        if self.loading:
            return
        self.exact_rolls = None
        self.real_enhance = None
        if self.read_job or self.read_key != self.default_read_key():
            self.stop_read()
        self.lock_enhance()
        if self.calc_job:
            self.root.after_cancel(self.calc_job)
        self.calc_job = self.root.after(DEBOUNCE, lambda: self.recalc(user=True))

    def target_changed(self):
        if self.loading:
            return
        if self.calc_job:
            self.root.after_cancel(self.calc_job)
        self.calc_job = self.root.after(DEBOUNCE, lambda: self.recalc(user=True))

    def recalc(self, user=False):
        if self.calc_job:
            self.root.after_cancel(self.calc_job)
        self.calc_job = None
        self.cfg['item'] = self.read_item()
        self.cfg['target_score'] = self.read_target()
        self.cfg['target_speed'] = self.read_speed_target()
        self.view = evaluate(self.cfg['item'], self.cfg['target_score'], self.cfg['target_speed'],
                             exact_rolls=self.exact_rolls, real_enhance=self.real_enhance)
        self.evaluate_bulk()
        self.render()
        self.save()
        if user and self.cfg.get('mode') == 'single' and self.view.get('state') == 'ok':
            usage_stats.record('gear-check', 'manual')
            if self.hub:
                self.hub.report(used=True)

    def save(self):
        try:
            save_settings(self.cfg, self.settings_path)
        except OSError:
            log_error(traceback.format_exc())

    def render(self):
        v = self.view
        marks = v.get('marks', ())
        for key, box in (('rarity', self.rarity_box), ('enhance', self.enhance_box), ('slot', self.slot_box),
                         ('main', self.main_box)):
            unset = (key == 'main' and box.get() not in KEY_OF) or (key == 'slot' and box.get() not in SLOT_KEY_OF)
            box.configure(style='Bad.Card.TCombobox' if key in marks else 'Unset.Card.TCombobox' if unset else 'Card.TCombobox')
        self.set_box.configure(style='Card.TCombobox' if self.set_box.get() in score.SETS else 'Unset.Card.TCombobox')
        shown = v.get('main_shown')
        self.main_value.configure(text='' if not shown else numfmt.number(shown[1]) + ('%' if shown[0] in score.PERCENT else ''))
        for i, row in enumerate(self.rows):
            stat = KEY_OF.get(row['box'].get())
            row['unit'].configure(text='%' if stat in score.PERCENT else '')
            n = v['rolls'].get(i)
            row['rolls'].configure(text=f'×{n}' if n else '')
            row['box'].configure(style='Bad.Card.TCombobox' if f'stat{i}' in marks else 'Card.TCombobox' if stat
                                 else 'Unset.Card.TCombobox')
            row['entry'].configure(style='Bad.TEntry' if f'value{i}' in marks else 'TEntry')
        self.render_bulk()
        if self.read_key == 'read_failed':
            for box in self.boxes:
                if box is not self.lang_box:
                    box.configure(style='Bad.Card.TCombobox')
            for row in self.rows:
                row['entry'].configure(style='Bad.TEntry')
        else:
            self.level_box.configure(style='Card.TCombobox')
        hint, warn = v['hint'], v['state'] == 'bad' or v.get('odd')
        if not hint and self.level_box.get() == str(score.REFORGED_LEVEL):
            hint = ('hint_lv90', {})
        elif not hint and v['state'] == 'ok':
            hint = ('hint_rolls', {})
        self.hint.configure(text=t(hint[0], **hint[1]) if hint else '', style='CardWarn.TLabel' if warn else 'CardMuted.TLabel')
        for widget in (self.empty, self.score_label, self.reforge_label, self.fribbels_label, self.eff_label,
                       self.warn_label, self.plan):
            widget.pack_forget()
        for widget in (self.line1, self.line2, self.advice, self.speed_line, self.mod_line, self.plan_note, self.check):
            widget.pack_forget()
        px = self.skin.px
        if v['state'] != 'ok':
            bad = v['state'] == 'bad'
            self.empty.configure(text=t('check_first' if bad else 'score_empty'),
                                 style='CardBodyMuted.TLabel' if bad else 'CardBody.TLabel')
            self.score_label.configure(text=t('equipment_score', score=NO_DATA), style='ScoreMuted.TLabel')
            self.score_label.pack(anchor='w')
            self.empty.pack(anchor='w', pady=(px(4), 0))
            color, status = ('warn', t('st_check')) if bad else ('muted', t('st_enter'))
            return self.show_status(color, status)
        num = numfmt.number
        self.score_label.configure(text=t('equipment_score', score=num(v['score'])), style='Score.TLabel')
        self.score_label.pack(anchor='w')
        if 'reforged' in v:
            self.reforge_label.configure(text=t('after_reforge', score=num(v['reforged'])))
            self.reforge_label.pack(anchor='w', pady=(px(2), 0))
        self.fribbels_label.configure(text=t('fribbels_score', score=num(v['fribbels'])))
        self.fribbels_label.pack(anchor='w', pady=(px(4), 0))
        if not v['odd'] and 'archetype' in v:
            arch = v['archetype']
            arch_name = t('arch_' + arch['best'])
            syn_name = t('syn_' + arch['synergy'])
            eff = v.get('efficiency')
            if eff is None:
                eff_text = t('eff_line_no_pct', arch=arch_name, score=num(arch['scores'][arch['best']]), syn=syn_name)
            else:
                eff_text = t('eff_line', eff=num(eff), arch=arch_name, score=num(arch['scores'][arch['best']]),
                             syn=syn_name)
            self.eff_label.configure(text=eff_text, style='CardWarn.TLabel' if arch['synergy'] == 'low' else 'CardBody.TLabel')
            self.eff_label.pack(anchor='w', pady=(px(4), 0))
            warns = []
            if arch['flat_right']:
                warns.append(t('warn_flat_right'))
            if arch['set_clash'] and self.cfg['item'].get('set'):
                warns.append(t('warn_set_clash', arch=arch_name, gear_set=self.cfg['item']['set']))
            if warns:
                self.warn_label.configure(text='\n'.join(warns))
                self.warn_label.pack(anchor='w', pady=(px(4), 0))
        self.plan.pack(fill='x', pady=(px(10), 0))
        if v['odd']:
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
            self.plan_note.configure(text=t('future_note', trials=num(TRIALS)))
        else:
            self.plan_title.configure(text=t('sec_target'))
            if 'verdict' in v:
                color = VERDICT[v['verdict']]
                self.line1.configure(text=t('final_vs_reforged' if 'reforged' in v else 'final_vs', score=num(v['final']),
                                            target=num(target)))
                self.line1.pack(anchor='w')
                self.advice.configure(text=t('verdict_' + v['verdict']), style=f'Card.{color}.Pill.TLabel')
                self.plan_note.configure(text=t('verdict_note', great=num(target + GREAT_MARGIN)))
        if target is None:
            self.line2.configure(text=t('need_target'))
            self.line2.pack(anchor='w', pady=(px(4), 0))
        else:
            if 'sim' in v:
                self.line2.pack(anchor='w', pady=(px(4), 0))
            self.advice.pack(anchor='w', pady=(px(8), 0))
        if 'speed_check' in v:
            sp = v['speed_check']
            try_spd = sp['worth'] and v.get('advice') == score.STOP
            self.speed_line.configure(
                text=t('speed_line_try' if try_spd else 'speed_line', pct=sp['pct'],
                       target=num(sp['target']), max_spd=num(sp['max_speed'])),
                style='Card.accent.Pill.TLabel' if try_spd else 'CardMuted.TLabel')
            self.speed_line.pack(anchor='w', pady=(px(6), 0))
        if 'mod_suggestion' in v:
            ms = v['mod_suggestion']
            self.mod_line.configure(text=t('mod_suggest', old=score.NAMES[ms['old_stat']], rolls=ms['rolls'],
                                           new=score.NAMES[ms['new_stat']], lo=num(ms['lo']), hi=num(ms['hi']),
                                           gain=num(ms['gain']), arch=t('arch_' + ms['archetype'])))
            self.mod_line.pack(anchor='w', pady=(px(6), 0))
        if target is not None:
            self.plan_note.pack(anchor='w', pady=(px(8), 0))
        self.show_status(color, t('st_score', score=num(v['score'])))

    def show_status(self, color, text):
        self.pill.configure(text='● ' + text, style=f'{color}.Pill.TLabel')
        if self.hub:
            self.hub.report(status=[color, text])

    def open_report(self, kind):
        report.open_report(self.root, kind, self.ctx, self.skin.colors, i18n.get_language())

    def report_details(self):
        item, target = self.cfg['item'], self.cfg['target_score']
        return [('Target score', 'not set' if target is None else numfmt.number(target)),
                ('Item', f"{item['rarity']}, level {item['level']}, +{item['enhance']}")]

    def report_files(self):
        """report.make_zip calls this on a worker thread: never touch Tk, only read self.cfg.
        settings.txt goes through report.settings_text so other text becomes <text>."""
        cfg = dict(self.cfg)
        item = cfg['item']
        values = {'topmost': cfg['topmost'],
                  'source': cfg.get('source', 'steam'),
                  'mode': cfg.get('mode', 'single'),
                  'bulk_levels': ','.join(str(lv) for lv in cfg.get('bulk_levels', score.LEVELS)),
                  'target': 'none' if cfg['target_score'] is None else cfg['target_score'],
                  'target_speed': 'none' if cfg['target_speed'] is None else cfg['target_speed'],
                  'level': item['level'], 'rarity': item['rarity'], 'enhance': item['enhance'],
                  'slot': item.get('slot') or 'none', 'set': item.get('set') or 'none',
                  'mod': 'none' if item.get('mod') is None else item['mod'],
                  'main': item['main'] or 'none'}
        for i, sub in enumerate(item['subs'], 1):
            values[f'sub{i}_stat'], values[f'sub{i}_value'] = sub['stat'] or 'none', sub['value'] or 'none'
        known = (*score.RARITIES, *score.STATS, *score.SLOTS, *score.SETS, *gamewin.SOURCES, *MODES, 'none',
                 '85', '88', '90', '85,88', '85,90', '88,90', '85,88,90')
        os.makedirs(os.path.dirname(REPORT_SETTINGS), exist_ok=True)
        with open(REPORT_SETTINGS, 'w', encoding='utf-8') as f:
            f.write(report.settings_text(values, list(values), dict.fromkeys(values, known)) + '\n')
        files = [('settings.txt', REPORT_SETTINGS)]
        log = os.path.join(LOGS, 'app_error.log')
        return files + [('logs/app_error.log', log)] if os.path.isfile(log) else files

    def close(self):
        self.stop_read()
        if self.calc_job:
            self.recalc()
        self.cfg['pos'] = [self.root.winfo_x(), self.root.winfo_y()]
        self.save()
        self.root.destroy()


@error_reports.captured_after('gear-check')
def report_error(exc, val, tb):
    global last_error
    log_error(''.join(traceback.format_exception(exc, val, tb)))
    last_error = report.error_text(exc, val, tb)
    shown = App.current
    try:
        asked = shown is not None and report.ask_after_error(shown.root, shown.ctx, shown.skin.colors, i18n.get_language(),
                                                             ''.join(traceback.format_exception_only(exc, val)).strip())
    except Exception:
        log_error(traceback.format_exc())
        asked = False
    if not asked:
        messagebox.showerror(APP_TITLE, t('error_details', error=repr(val)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--embed', nargs=2, metavar=('FRAME', 'THEME'), help='used by Arkysuite')
    a = ap.parse_args()
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except (OSError, AttributeError):
        pass
    mutex = single_instance('Local\\E7GearCheck', APP_TITLE, visible_only=False)
    if not mutex:
        return
    i18n.set_language(os.environ.get('ARKYSUITE_LANGUAGE') or load_settings()['language'] or i18n.detect())
    root = EmbeddedRoot(*a.embed) if a.embed else tk.Tk()
    root.report_callback_exception = report_error
    App(root)
    root.mainloop()


if __name__ == '__main__':
    main()
