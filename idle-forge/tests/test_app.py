import ast
import datetime
import json
import os
import re
import string
import sys
import threading
import tkinter as tk
import types
from tkinter import ttk

import cv2
import numpy as np

import _common
from _common import SETTINGS, report
import emu_source  # noqa: E402
from fakes import FakeHub, crash_callback_checks, look_checks, stop_key_checks  # noqa: E402
import forge  # noqa: E402
import history_ui  # noqa: E402
from base_layout import BaseEmuWindow  # noqa: E402
import hub_link  # noqa: E402
import i18n  # noqa: E402
import message_box as messagebox  # noqa: E402
import run_records  # noqa: E402
from hotkey import HotkeyTaken  # noqa: E402
from hub_link import TOOL_SIZE  # noqa: E402
from ui_style import COL_GAP  # noqa: E402

app = _common.setup_app()
ERRORS, INFOS = [], []
messagebox.showerror = lambda *a, **k: ERRORS.append(a)
app.show_help = lambda widget, colors, *words: INFOS.append(words)
messagebox.askyesno = lambda *a, **k: True
VI_CHARS = re.compile('[àáảãạăằắẳẵặâầấẩẫậđèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵ]', re.I)


def fresh_settings(data=None):
    if os.path.exists(SETTINGS):
        os.remove(SETTINGS)
    if data is not None:
        with open(SETTINGS, 'w', encoding='utf-8') as f:
            json.dump(data, f)


_first = tk.Tk()
NATIVE_SCALING = float(_first.tk.call('tk', 'scaling'))
_first.destroy()


def reset_scaling():
    """Reset `tk scaling` so the next window lays out text as on a first open in a new process."""
    root = tk.Tk()
    root.tk.call('tk', 'scaling', NATIVE_SCALING)
    root.destroy()


def open_app(lang='en', scaling=None, theme='light', **extra):
    fresh_settings(dict({'language': lang, 'theme': theme}, **extra))
    return _common.open_app(scaling=scaling, report_errors=True)


def params(text):
    return {name for _, name, _, _ in string.Formatter().parse(text) if name}


def used_keys():
    shared = os.path.join(os.path.dirname(_common.TOOL), 'shared', 'emu_source.py')
    tree = ast.Module(body=[node for path in (os.path.join(_common.TOOL, 'app.py'), shared)
                            for node in ast.parse(open(path, encoding='utf-8').read()).body], type_ignores=[])
    keys = set()

    def strings(node):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return [node.value]
        if isinstance(node, ast.IfExp):
            return strings(node.body) + strings(node.orelse)
        return []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            name = getattr(node.func, 'id', None) or getattr(node.func, 'attr', None)
            if name == 't' and node.args:
                keys.update(strings(node.args[0]))
            elif name in ('_tr', 'number_row', 'add_check', 'add_switch', 'section') and len(node.args) >= 2:
                keys.update(strings(node.args[1]))
    keys.update('st_' + s for s in app.STATUS)
    keys.update('card_' + c for c in app.CARDS)
    keys.update(k for _, k, _ in app.HISTORY_COLUMNS)
    keys.update(k for k, _, _ in app.TASKS)
    keys.update(tip for _, _, tip in app.TASKS if tip)
    keys.update(emu_source.TEXTS)
    keys.update(history_ui.TEXTS)
    keys.update(('msg_options_help', 'out_done', 'out_stopped', 'out_failed', 'size_fail_fullscreen',
                 'size_fail_too_big', 'size_fail_other'))
    return keys


def i18n_checks(results):
    bad = [k for k, v in i18n.STRINGS.items() if set(v) != {'en', 'vi'} or params(v['en']) != params(v['vi'])]
    results.append(('mọi khoá có đủ en + vi, cùng {tham số}', not bad, str(bad)))
    used = used_keys()
    missing = sorted(k for k in used if k not in i18n.STRINGS and not k.endswith('_'))
    results.append(('mọi khoá app.py dùng đều có trong i18n.py', not missing, str(missing)))
    engine = open(os.path.join(_common.TOOL, 'forge.py'), encoding='utf-8').read()
    unused = sorted(k for k in i18n.STRINGS if k not in used and f"'{k}'" not in engine
                    and not k.startswith(('scr_', 'what_', 'job_', 'opt_', 'err_', 'log_', 'out_')))
    results.append(('không có khoá UI thừa', not unused, str(unused)))
    en_vi = sorted(k for k, v in i18n.STRINGS.items() if VI_CHARS.search(v['en']))
    results.append(('chữ tiếng Anh không có dấu tiếng Việt', not en_vi, str(en_vi)))


def texts(a):
    out = {}

    def walk(w):
        try:
            text = '' if w.winfo_class() in ('TEntry', 'Entry') else w.cget('text')
            if text:
                out[str(w)] = str(text)
        except tk.TclError:
            pass
        for child in w.winfo_children():
            walk(child)
    walk(a.root)
    out['tabs'] = [a.tabs.tab(i, 'text') for i in range(2)]
    out['headings'] = [a.history.heading(n, 'text') for n, _, _ in app.HISTORY_COLUMNS]
    out['tips'] = [tip.text for tip, _ in a._tips]
    out['log'] = a.log_box.get('1.0', 'end')
    return out


def retranslate_checks(results):
    for src, dst in (('vi', 'en'), ('en', 'vi')):
        a = open_app(dst)
        want = texts(a)
        a.root.destroy()
        a = open_app(src)
        before = texts(a)
        a.lang_box.current(list(i18n.LANGUAGES).index(dst))
        a.change_language()
        a.root.update()
        got = texts(a)
        a.root.destroy()
        diff = sorted(k for k in set(want) | set(got) if want.get(k) != got.get(k))
        results.append((f'đổi {src} -> {dst}: mọi chữ giống mở tool mới bằng {dst}', not diff,
                        f'{len(want)} mục, khác: {[(k, got.get(k), want.get(k)) for k in diff[:4]]}'))
        same = [k for k in want if k not in ('log',) and before.get(k) == want[k] and VI_CHARS.search(str(before[k]))]
        if dst == 'en':
            results.append(('sau khi đổi sang en không còn chữ tiếng Việt', not same, str(same[:4])))
        else:
            results.append(('lượt kiểm có đủ widget (> 40 chữ)', len(want) > 40, str(len(want))))


class FakeBot:
    def __init__(self, window, cfg, on_log=None, on_update=None, on_activity=None, on_crash=None):
        self.cfg, self.on_log, self.on_update = cfg, on_log, on_update
        self.stops, self.logfile = [], os.devnull
        self.sold, self.upgrades, self.fevers, self.challenges, self.missions, self.requests = 2, 5, 1, 0, 3, 4
        self.pause_requested = self.paused = self.waiting = False
        self.screen_name, self.result, self.outcome = 'upgrade', None, None
        self._alive = threading.Event()
        self.thread = self
        FakeBot.last = self

    def is_alive(self):
        return self._alive.is_set()

    def start(self):
        self._alive.set()

    def join(self):
        """Frees the right to tap at once: these tests start many runs."""

    def stop(self, now=False):
        self.stops.append(now)

    def request_pause(self):
        self.pause_requested = True

    def resume(self):
        self.pause_requested = False

    def elapsed(self):
        return 75.0

    def finish_run(self, outcome='stopped', result='Stopped.'):
        self.outcome, self.result = outcome, result
        self._alive.clear()


def running_app(lang, tracker=False):
    a = open_app(lang, tracker=tracker)
    app.ForgeBot = FakeBot
    a.ready_window = lambda: True
    a.start()
    a.root.update()
    return a


def running_retranslate_checks(results):
    a = running_app('vi', tracker=True)
    a.set_language('en')
    a.root.update()
    a.render()
    ok = (a.status_label.cget('text').endswith('Running') and a.tr_counts.cget('text') == 'Sold 2 · Upgrades 5'
          and a.pause_btn.cget('text') == 'Pause' and 'Upgrade panel' in a.progress_label.cget('text')
          and a.card_values['upgrades'].cget('text') == '5' and a.card_values['requests'].cget('text') == '4')
    results.append(('đang chạy + thanh theo dõi: đổi sang en đổi cả trạng thái, nút, dòng tiến độ, thanh nhỏ', ok,
                    f"{a.status_label.cget('text')!r} {a.tr_counts.cget('text')!r} {a.progress_label.cget('text')!r}"))
    a.toggle_pause()
    a.set_language('vi')
    a.root.update()
    results.append(('tạm dừng rồi đổi sang vi: nút ghi Chạy tiếp', a.pause_btn.cget('text') == 'Chạy tiếp',
                    a.pause_btn.cget('text')))
    a.root.destroy()


def build_checks(results):
    for scaling, label in ((96 / 72, '100 %'), (2.0, '150 %')):
        for lang in ('en', 'vi'):
            for theme in ('light', 'dark'):
                before = len(ERRORS)
                reset_scaling()
                a = open_app(lang, scaling, theme)
                try:
                    a.advanced.toggle()
                    a.root.update()
                    w, h = a.skin.px(TOOL_SIZE[0]), a.skin.px(TOOL_SIZE[1])
                    req = a.root.winfo_reqwidth(), a.root.winfo_reqheight()
                    ok = req[0] <= w and req[1] <= h and a._min_size == (w, h) and len(ERRORS) == before
                    results.append((f'{label} {lang} {theme}: dựng được, mở Nâng cao vẫn vừa cỡ chung', ok,
                                    f'cần {req}, cỡ chung {(w, h)}, min {a._min_size}'))
                finally:
                    a.root.destroy()


EMU_STATES = (('không thấy giả lập + Cách bật ADB', 'adb_no_emulator', False, None, ''),
              ('BlueStacks tắt ADB + nút Bật ADB giúp tôi', 'adb_off_bluestacks', False, None, ''),
              ('giả lập chặn ADB', 'adb_refused', False, None, ''),
              ('Địa chỉ ADB tự nhập, máy chưa kết nối', 'adb_preferred_missing', False, None, '127.0.0.1:5555'),
              ('thấy BlueStacks', None, True, 'BlueStacks', ''),
              ('thấy MEmu (thêm ô tự mở lại cửa sổ)', None, True, 'MEmu', ''))


def emulator_height_checks(results):
    for label, scaling in (('100 %', 96 / 72), ('150 %', 2.0)):
        for lang in ('en', 'vi'):
            reset_scaling()
            a = open_app(lang, scaling, source='emulator')
            try:
                settle(a, 5)
                if not a.advanced.opened:
                    a.advanced.toggle()
                e, w, px = a.emu, a.emu.emu_window, a.skin.px
                heights = []
                for name, problem, found, emulator, address in EMU_STATES:
                    e.adb_var.set(address)
                    w.problem, e.window_found = problem, found
                    if emulator:
                        w.emulator, w.size = emulator, (1920, 1080)
                    e.show_emulator_status()
                    for _ in range(8):
                        a.root.update()
                    heights.append((a.root.winfo_reqheight(), name))
                need, name = max(heights)
                results.append((f'{label} {lang}: Giả lập + mở Nâng cao, mọi trạng thái thẻ Game vừa chiều cao cỡ chung, '
                                f'dư >= 4 px', need <= px(TOOL_SIZE[1]) - px(4),
                                f'cao nhất {need} px ({name}), cỡ chung {px(TOOL_SIZE[1])}'))
            finally:
                a.root.destroy()


def settings_checks(results):
    a = open_app('en')
    results.append(('cài mới: ô ngưỡng bán mặc định 30',
                    forge.Settings().sell_at == 30 and a.sell_at_var.get() == '30',
                    f'{forge.Settings().sell_at!r} {a.sell_at_var.get()!r}'))
    flips = {'sell': False, 'upgrade': True, 'challenge': False, 'fever': False, 'missions': False}
    for attr, value in flips.items():
        a.task_vars[attr].set(value)
    a.check_var.set('15')
    a.minutes_var.set('42,5')
    a.sell_at_var.set('100')
    ok = a.save_settings()
    a.root.destroy()
    data = json.load(open(SETTINGS, encoding='utf-8'))
    saved = (all(data[k] == v for k, v in flips.items()) and data['check_every'] == 15 and data['max_minutes'] == 42.5
             and data['sell_at'] == 100 and isinstance(data['sell_at'], int))
    results.append(('công tắc + ô số lưu vào settings.json (sell_at là số nguyên)', ok and saved,
                    str({k: data.get(k) for k in list(flips) + ['check_every', 'max_minutes', 'sell_at']})))
    cfg = forge.Settings.load()
    results.append(('Settings.load đọc lại đúng', all(getattr(cfg, k) == v for k, v in flips.items())
                    and cfg.check_every == 15 and cfg.max_minutes == 42.5, str(cfg)))
    a = _common.open_app(report_errors=True)
    results.append(('mở lại tool: ô ngưỡng bán ghi 100, khoá vì Bán đồ đang tắt',
                    a.sell_at_var.get() == '100' and str(a.sell_at_entry.cget('state')) == 'disabled',
                    f'{a.sell_at_var.get()!r} {a.sell_at_entry.cget("state")}'))
    a.task_vars['sell'].set(True)
    on = str(a.sell_at_entry.cget('state'))
    a.task_vars['sell'].set(False)
    results.append(('bật / tắt Bán đồ: ô ngưỡng bán mở / khoá theo',
                    on == 'normal' and str(a.sell_at_entry.cget('state')) == 'disabled',
                    f'{on} {a.sell_at_entry.cget("state")}'))
    shown = {k: a.task_vars[k].get() for k in flips}
    results.append(('mở lại tool: công tắc và ô số giữ nguyên', shown == flips and a.check_var.get() == '15'
                    and a.minutes_var.get() == '42.5', f'{shown} {a.check_var.get()} {a.minutes_var.get()}'))
    a.check_var.set('1')
    ok = a.save_settings()
    results.append(('ô "xem lại sau" quá nhỏ: tô đỏ, không lưu, không chạy', not ok
                    and a.check_entry.cget('style') == 'Bad.TEntry'
                    and json.load(open(SETTINGS, encoding='utf-8'))['check_every'] == 15,
                    a.check_entry.cget('style')))
    a.start()
    results.append(('Bắt đầu với ô sai: không tạo bot', a.bot is None and a.state == 'idle', a.state))
    a.minutes_var.set('')
    a.check_var.set('10')
    a.sell_at_var.set('')
    a.save_settings()
    results.append(('ô phút để trống = không giới hạn (0)', forge.Settings.load().max_minutes == 0, ''))
    results.append(('ô ngưỡng bán để trống = 0 (chỉ bán khi đầy)', forge.Settings.load().sell_at == 0
                    and json.load(open(SETTINGS, encoding='utf-8'))['sell_at'] == 0, ''))
    a.sell_at_var.set('9' * 400)
    try:
        ok = a.save_settings()
    except Exception as exc:                           # noqa: BLE001
        ok = exc
    results.append(('ô ngưỡng bán quá dài (inf): tô đỏ, không lưu, không lỗi', ok is False
                    and a.sell_at_entry.cget('style') == 'Bad.TEntry'
                    and json.load(open(SETTINGS, encoding='utf-8'))['sell_at'] == 0, repr(ok)))
    a.root.destroy()
    loaded = []
    for raw in (-5, 'abc', 12.7, None, '40', True, float('inf')):
        json.dump({'sell_at': raw, 'sell_at_default30': True}, open(SETTINGS, 'w', encoding='utf-8'))
        loaded.append(forge.Settings.load().sell_at)
    results.append(('Settings.load: sell_at sửa tay sai -> số nguyên >= 0', loaded == [0, 0, 12, 0, 40, 0, 0],
                    str(loaded)))
    moved = []
    for old in ({'sell_at': 0}, {}, {'sell_at': 'abc'}, {'sell_at': 0, 'sell_at_default30': False}, {'sell_at': 12},
                {'sell_at': 100}):
        json.dump(old, open(SETTINGS, 'w', encoding='utf-8'))
        cfg = forge.Settings.load()
        moved.append((cfg.sell_at, cfg.sell_at_default30))
    results.append(('nâng cấp: sell_at cũ 0 / chưa có -> 30 một lần, số khác giữ nguyên',
                    moved == [(30, True)] * 4 + [(12, True), (100, True)], str(moved)))
    results.append(('settings.json nằm trong thư mục tạm, %LOCALAPPDATA% tạm',
                    SETTINGS.startswith(_common.TMP) and os.environ['LOCALAPPDATA'].startswith(_common.TMP), SETTINGS))

    a = open_app('en', sell_at=0, source='steam')
    first = a.sell_at_var.get()
    a.task_vars['sell'].set(True)
    a.sell_at_var.set('')
    ok = a.save_settings()
    a.root.destroy()
    data = json.load(open(SETTINGS, encoding='utf-8'))
    reopened = []
    for _ in range(2):
        a = _common.open_app(report_errors=True)
        reopened.append(a.sell_at_var.get())
        a.save_settings(quiet=True)
        a.root.destroy()
    results.append(('nâng cấp: ô ngưỡng bán ghi 30; người dùng để trống thì giữ trống qua các lần mở lại',
                    first == '30' and ok and data['sell_at'] == 0 and data['sell_at_default30'] is True
                    and reopened == ['', ''] and forge.Settings.load().sell_at == 0,
                    f'{first!r} {ok} {data.get("sell_at")!r} {data.get("sell_at_default30")!r} {reopened}'))

    a = open_app('vi', bogus_field=1, window_size=[123, 45], theme_unused=True)
    results.append(('settings.json có trường lạ / window_size cũ vẫn mở được, trường cũ bị bỏ qua',
                    not hasattr(a.cfg, 'window_size') and a.cfg.language == 'vi', str(a.cfg)))
    a.root.destroy()


def server_checks(results):
    a = open_app('en')
    box = a.server_box
    row = box.master
    label = next(w for w, key, _ in a._texts if key == 'lbl_server')
    first_switch = next(w for w, key, _ in a._texts if key == 'opt_sell')
    tip = next(tip for tip, key in a._tips if key == 'tip_server')
    check(results, 'Máy chủ: hàng đầu tiên của Việc cần làm, trên công tắc Bán đồ, mặc định Global, 6 máy chủ theo thứ tự',
          lambda: (row.master.pack_slaves()[0] is row and first_switch.master.master.master is row.master
                   and row.master.pack_slaves().index(first_switch.master.master) > 0 and label.master is row
                   and first_switch.master.grid_info().get('row') == 0 and first_switch.master.grid_info().get('column') == 0
                   and box.get() == 'Global' and a.cfg.server == 'Global'
                   and list(box.cget('values')) == ['Asia', 'Korea', 'Japan', 'Europe', 'Global', 'Foundry']
                   and label.cget('text') == 'Server' and tip.text == 'Used to know when Requests start again each day.'
                   and (box, 'readonly') in a._lockable, f'{box.get()} {list(box.cget("values"))} {label.cget("text")!r}'))
    box.current(3)
    box.event_generate('<<ComboboxSelected>>')
    a.root.update()
    check(results, 'Máy chủ: chọn Europe -> lưu ngay vào settings.json (trường server)',
          lambda: (a.cfg.server == 'Europe' and json.load(open(SETTINGS, encoding='utf-8')).get('server') == 'Europe',
                   a.cfg.server))
    a.set_language('vi')
    check(results, 'Máy chủ (vi): chữ Máy chủ, chú thích tiếng Việt, tên máy chủ không dịch',
          lambda: (label.cget('text') == 'Máy chủ' and tip.text == 'Dùng để biết lúc Request bắt đầu lại mỗi ngày.'
                   and box.get() == 'Europe', f'{label.cget("text")!r} {tip.text!r} {box.get()}'))
    a.root.destroy()
    a = _common.open_app(report_errors=True)
    check(results, 'Máy chủ: mở lại tool giữ Europe', lambda: (a.server_box.get() == 'Europe', a.server_box.get()))
    a.root.destroy()
    a = open_app('en', server='Mars', request_day='Global|2026-12-12')
    check(results, 'Máy chủ: settings.json ghi máy chủ lạ -> Global, ngày Request giữ nguyên',
          lambda: (a.server_box.get() == 'Global' and a.cfg.server == 'Global'
                   and a.cfg.request_day == 'Global|2026-12-12', f'{a.server_box.get()} {a.cfg.request_day}'))
    a.root.destroy()


class Win:
    """`hwnd` is the test's own Tk window (emu_source reads its client size), not the game."""
    def __init__(self, found, count=1, hwnd=0):
        self.found, self.count, self.hwnd = found, count, hwnd

    def find(self):
        return self.found

    def alive(self):
        return self.found

    def minimized(self):
        return False

    def client_size(self):
        return (1280, 720)


def start_checks(results):
    a = open_app('en')
    del ERRORS[:]
    a.start()
    results.append(('không thấy game: báo "not found", không tạo bot',
                    a.bot is None and ERRORS and 'not found' in ERRORS[-1][1], str(ERRORS[-1:])))
    a.emu.window = Win(True, count=2, hwnd=a.root.winfo_id())
    a.find_window()
    many = a.win_label.cget('text')
    a.start()
    results.append(('2 cửa sổ game: dòng Game báo, Bắt đầu báo lỗi, không tạo bot',
                    a.bot is None and '2 game windows' in many and '2 Epic Seven windows' in ERRORS[-1][1], many))
    a.emu.window = Win(True, hwnd=a.root.winfo_id())
    a.find_window()
    results.append(('1 cửa sổ 1280x720: dòng Game ghi cỡ', '1280×720' in a.win_label.cget('text'),
                    a.win_label.cget('text')))
    a.root.destroy()

    a = running_app('en')
    bot = FakeBot.last
    locked = [w for w, _ in a._lockable if str(w.cget('state')) != 'disabled']
    results.append(('đang chạy: mọi cài đặt bị khoá, có Tạm dừng + Dừng',
                    a.state == 'running' and not locked and a.stop_btn.winfo_ismapped()
                    and a.pause_btn.winfo_ismapped() and not a.start_btn.winfo_ismapped(), str(locked)))
    a.stop()
    results.append(('Dừng lần 1: bot dừng sau bước đang làm, nút Dừng vẫn bấm được',
                    bot.stops == [False] and a.state == 'stopping' and str(a.stop_btn.cget('state')) == 'normal',
                    f'{bot.stops} {a.state}'))
    a.stop()
    results.append(('Dừng lần 2: dừng ngay', bot.stops == [False, True], str(bot.stops)))
    bot.finish_run('stopped', 'Stopped.')
    a.pump()
    a.root.update()
    unlocked = all(str(w.cget('state')) != 'disabled' for w, _ in a._lockable if w is not a.device_box)
    results.append(('bot xong: trạng thái Stopped, mở khoá cài đặt, dòng tiến độ ghi lý do',
                    a.state == 'stopped' and unlocked and a.progress_label.cget('text') == 'Stopped.'
                    and a.start_btn.winfo_ismapped(), f'{a.state} {a.progress_label.cget("text")!r}'))
    a.root.destroy()


def log_tab_checks(results):
    a = running_app('en')
    bot = FakeBot.last
    a.clear_log()
    for line, level in (('10:00:01 Nothing to do: checking again every 5 s.', 'info'), ('10:00:02 Closed the Storage popup.', 'step'),
                        ('10:00:09 Nothing to do: checking again every 5 s.', 'info'), ('10:00:10 Sold the storage (#1).', 'win')):
        bot.on_log(line, level)
    a.pump()
    shown = a.log_box.get('1.0', 'end').strip().splitlines()
    copied = []
    a.root.clipboard_clear, a.root.clipboard_append = copied.clear, lambda text: copied.extend(text.splitlines())
    a.copy_log()
    sent = a.report_ctx['log_tail']().splitlines()
    results.append(('nhật ký: việc lặp đều không hiện, dòng trùng gộp lại, bản chép và bản gửi giữ đủ dòng',
                    shown == ['10:00:09  Nothing to do: checking again every 5 s. ×2', '10:00:10  Sold the storage (#1).']
                    and copied == sent and len(copied) == 3, f'{shown} {copied}'))
    a.clear_log()
    results.append(('nhật ký: Xoá thì trống cả bản gửi', not a.log_box.get('1.0', 'end').strip() and not a.report_ctx['log_tail'](), ''))
    bot.finish_run('stopped', 'Stopped.')
    a.pump()
    a.root.destroy()


def hotkey_checks(results):
    def taken(name, callback):
        raise HotkeyTaken('taken')

    def open_with(keys):
        fresh_settings({'language': 'en'})
        return _common.open_app(hotkey=keys)
    results += stop_key_checks(open_with, 'f9', ('F9', 0), 'f8', lambda a: a.set_state('running'))
    fresh_settings({'language': 'en'})
    a = _common.open_app(hotkey=taken)
    ok = a.stop_btn.cget('text') == 'Stop' and 'already used' in a.log_box.get('1.0', 'end')
    a.set_language('vi')
    results.append(('phím F9 bị giữ: nút chỉ ghi Stop / Dừng, nhật ký báo', ok and a.stop_btn.cget('text') == 'Dừng',
                    a.stop_btn.cget('text')))
    a.root.destroy()
    fresh_settings({'language': 'en'})
    a = _common.open_app()
    results.append(('phím đăng ký được: nút ghi Stop (F9)', a.stop_btn.cget('text') == 'Stop (F9)',
                    a.stop_btn.cget('text')))
    a.root.destroy()


def hub_checks(results):
    fresh_settings({'language': 'en', 'theme': 'light'})
    hub = FakeHub('vi')
    hub.theme = 'dark'
    a = app.App(hub)
    hub.update()
    lang_row = a.lang_box.master
    results.append(('trong cửa sổ chung: theo ngôn ngữ / màu của cửa sổ chung, ẩn dòng Ngôn ngữ',
                    a.cfg.language == 'vi' and a.cfg.theme == 'dark' and not lang_row.winfo_ismapped()
                    and a.start_btn.cget('text') == 'Bắt đầu', f'{a.cfg.language} {a.cfg.theme}'))
    hub.blocked = 'Secret Shop'
    del ERRORS[:]
    a.start()
    results.append(('tool khác đang chạy trong cửa sổ chung: không chạy, báo tên tool đó',
                    a.bot is None and ERRORS and 'Secret Shop' in ERRORS[-1][1], str(ERRORS[-1:])))
    hub.blocked = None
    app.ForgeBot = FakeBot
    a.ready_window = lambda: True
    a.start()
    a.render()
    sent = [m for m in hub.messages if 'busy' in m]
    results.append(('đang chạy: báo trạng thái + busy cho cửa sổ chung', bool(sent) and sent[-1]['busy'] is True,
                    str(sent[-1:])))
    hub.on_theme('light')
    results.append(('cửa sổ chung đổi màu nền -> tool đổi theo', a.cfg.theme == 'light', a.cfg.theme))
    hub.on_language('en')
    results.append(('cửa sổ chung đổi ngôn ngữ -> tool đổi theo', a.start_btn.cget('text') == 'Start',
                    a.start_btn.cget('text')))
    FakeBot.last.finish_run()
    a.pump()
    hub.gone = True
    a.close()


class FakeEmu:
    via_adb = True

    def __init__(self, found=True, size=(1280, 720), game=True, serial='emulator-5554', problem=None):
        self.found, self.size, self.game, self.problem = found, size, game, problem
        self.serial = serial if found else None
        self.emulator = 'BlueStacks' if found else None
        self.devices = [('BlueStacks', serial)] if found else []
        self.wanted, self.adb, self.base, self.hwnd, self.closed = None, None, (forge.BASE_W, forge.BASE_H), 0, 0

    def find(self):
        return self.found

    def read_size(self):
        pass

    def game_open(self, serial=None):
        return self.game

    def alive(self):
        return bool(self.serial)

    def minimized(self):
        return False

    def select(self, serial):
        return False

    def close(self):
        self.closed += 1


def settle(a, secs=3.0):
    import time
    end = time.time() + secs
    while a.emu.searching and time.time() < end:
        a.root.update()
        time.sleep(0.02)
    a.root.update()


def use_emu(a, fake):
    a.emu.emu_window = a.emu.window = fake
    return fake


def emulator_checks(results):
    fresh_settings({'language': 'en'})
    old = forge.Settings.load().source
    fresh_settings({'language': 'en', 'source': 'emulator'})
    saved = forge.Settings.load().source
    fresh_settings()
    fresh = forge.Settings.load().source
    broken = []
    for text in ('{"language": "en"', '[1, 2]'):
        with open(SETTINGS, 'w', encoding='utf-8') as f:
            f.write(text)
        broken.append(forge.Settings.load().source)
    fresh_settings()
    results.append(('settings.json cũ (chưa có source) -> steam; đã lưu emulator -> emulator; cài mới -> tự dò (trống);'
                    ' file hỏng -> steam',
                    (old, saved, fresh, broken) == ('steam', 'emulator', '', ['steam', 'steam']),
                    str((old, saved, fresh, broken))))

    a = open_app('en')
    steam_first = (a.source_var.get() == 'steam' and a.steam_adv.winfo_manager() == 'pack'
                   and not a.emu_adv.winfo_manager() and a.window is a.emu.steam_window
                   and a.root.title().endswith('Steam / STOVE'))
    a.source_var.set('emulator')
    a.emu.change_source()
    settle(a)
    switched = (a.emu_adv.winfo_manager() == 'pack' and not a.steam_adv.winfo_manager()
                and a.window is a.emu.emu_window and a.root.title().endswith('Emulator')
                and a.win_label.cget('text') == '● ' + i18n.t('emu_no_device'))
    a.save_settings()
    stored = json.load(open(SETTINGS, encoding='utf-8')).get('source')
    a.root.destroy()
    a = _common.open_app(report_errors=True)
    settle(a)
    reopened = a.source_var.get() == 'emulator' and a.emu_adv.winfo_manager() == 'pack'
    results.append(('chọn Steam / Giả lập: đổi mục Nâng cao (Cỡ cửa sổ <-> Địa chỉ ADB), tiêu đề, dòng Game; lưu và mở '
                    'lại giữ Giả lập', steam_first and switched and stored == 'emulator' and reopened,
                    f'{steam_first} {switched} {stored} {reopened} {a.root.title()!r}'))

    del ERRORS[:]
    use_emu(a, FakeEmu(found=False))
    ok_none = a.ready_window() is False and ERRORS[-1][1] == i18n.t('err_emu_none')
    use_emu(a, FakeEmu(game=False))
    ok_game = a.ready_window() is False and ERRORS[-1][1] == i18n.t('err_emu_no_game', name='BlueStacks')
    use_emu(a, FakeEmu(size=(1080, 1920)))
    ok_portrait = a.ready_window() is False and ERRORS[-1][1] == i18n.t('err_emu_portrait', w=1080, h=1920)
    count = len(ERRORS)
    ready = []
    for size in ((1080, 1080), (1440, 1080), (2400, 1080), (1280, 720)):
        use_emu(a, FakeEmu(size=size))
        ready.append(a.ready_window() is True)
    ok_ready = all(ready) and len(ERRORS) == count
    wide_ok = issubclass(a.emu._adb_cls(), BaseEmuWindow)
    results.append(('Giả lập: Bắt đầu kiểm tra trước (không thấy giả lập / game chưa mở / màn hình dọc -> báo lỗi; mọi cỡ nằm '
                    'ngang -> chạy được, lớp chụp BaseEmuWindow)',
                    ok_none and ok_game and ok_portrait and ok_ready and wide_ok,
                    f'{ok_none} {ok_game} {ok_portrait} {ready} {wide_ok} {ERRORS[-1:]}'))
    app.ForgeBot = FakeBot
    a.start()
    a.root.update()
    log = a.log_box.get('1.0', 'end')
    results.append(('Giả lập: bot nhận đúng máy, nhật ký ghi "Running on: BlueStacks (emulator-5554, 1280 × 720)"',
                    a.bot is FakeBot.last and a.state == 'running'
                    and 'Running on: BlueStacks (emulator-5554, 1280 × 720)' in log, log[:120]))
    FakeBot.last.finish_run()
    a.pump()
    with hub_link.TapRight():
        a.start()
    other = i18n.t('err_other_tool', name=hub_link.OTHER_TOOL[i18n.get_language()])
    results.append(('another tool taps the game: Start is refused and says so', a.bot in (None, FakeBot.last)
                    and a.state != 'running' and ERRORS[-1][1] == other, f'{a.state} {ERRORS[-1:]}'))

    use_emu(a, FakeEmu(serial='R58M123ABC'))
    a.find_window()
    a.adb_var.set('R58M123ABC')
    details = ' '.join(f'{k}: {v}' for k, v in a.report_details())
    results.append(('Báo lỗi: số máy Android thật được che (<device>); cài đặt của lần chạy có nguồn Giả lập',
                    'R58M123ABC' not in details and '<device>' in details and 'source=emulator' in a.run_settings(), details))

    use_emu(a, FakeEmu(found=False))
    a.find_window()
    a.set_language('vi')
    a.root.update()
    seg = [b.cget('text') for b in a.emu.source_btns]
    results.append(('đổi sang vi: nút Steam / Giả lập, dòng Game, tiêu đề theo tiếng Việt',
                    seg == ['Steam / STOVE', 'Giả lập'] and a.win_label.cget('text') == '● Chưa kết nối được qua ADB'
                    and a.root.title().endswith('Giả lập'), f'{seg} {a.win_label.cget("text")!r} {a.root.title()!r}'))
    a.close()
    results.append(('đóng tool: đóng kết nối giả lập (MaaTouch, adb shell)', a.emu.emu_window.closed >= 1,
                    str(a.emu.emu_window.closed)))

    a = open_app('en', 2.0, source='emulator')
    settle(a)
    use_emu(a, FakeEmu(found=False))
    a.find_window()
    a.set_language('vi')
    a.root.update()
    results.append(('150 %, Giả lập, đổi en -> vi: không đứng giao diện, dòng Game đổi chữ',
                    a.win_label.cget('text') == '● Chưa kết nối được qua ADB', a.win_label.cget('text')))
    a.root.destroy()


def check(results, name, fn):
    try:
        ok, detail = fn()
    except Exception as e:                      # noqa: BLE001
        ok, detail = False, repr(e)
    results.append((name, bool(ok), str(detail)))


def adv_head_checks(results):
    a = open_app('en')
    try:
        adv = a.advanced
        opt_head = a.options_help_btn.master
        opt_body = opt_head.master.winfo_children()[1]
        packed = [str(w) for w in opt_head.pack_slaves()]
        INFOS.clear()
        a.options_help_btn.invoke()
        check(results, 'Tuỳ chọn: ⓘ ngay sau tiêu đề, bấm ⓘ hiện giải thích và không gập / mở Nâng cao',
              lambda: (a.options_help_btn is not None and not hasattr(adv, 'info')
                       and len(packed) >= 2 and packed[1] == str(a.options_help_btn)
                       and len(INFOS) == 1 and INFOS[0][0] == i18n.STRINGS['sec_options']['en']
                       and adv.opened is False, f'{packed} {INFOS}'))
        offset = [w for w, k, _ in a._texts if k == 'opt_tap_offset'][0]
        check(results, 'dòng Vị trí bấm ngẫu nhiên nằm trong Tuỳ chọn',
              lambda: (str(offset.master) == str(opt_body), str(offset.master)))
        keys = [k for _, k, _ in a._texts]
        combos = []

        def walk(w):
            for c in w.winfo_children():
                if isinstance(c, ttk.Combobox):
                    combos.append(c)
                walk(c)
        walk(adv.body)
        check(results, 'Nâng cao: không còn ô Ngôn ngữ hay Cỡ game, có nút Phím tắt dừng',
              lambda: (not hasattr(a, 'size_box') and not hasattr(a, 'on_size_selected') and 'size_label' not in keys
                       and 'btn_set_size' not in keys and 'size_label' not in i18n.STRINGS
                       and not combos and a.lang_box.winfo_manager() == 'pack'
                       and a.hotkey_btn.winfo_manager() == 'grid', str(combos)))
        a.capture_hotkey()
        class E:
            keysym = 'F10'
            state = 0
        a.on_hotkey_key(E())
        check(results, 'đổi phím tắt qua nút Phím tắt dừng -> cập nhật cfg và nút Dừng',
              lambda: (a.cfg.stop_hotkey == 'f10' and a.stop_btn.cget('text') == 'Stop (F10)'
                       and a.hotkey_btn.cget('text') == 'F10',
                       f'{a.cfg.stop_hotkey} | {a.stop_btn.cget("text")}'))
        calls = []
        a.window.minimized = lambda: False
        a.find_window = lambda: None
        for size in ((800, 600), (1500, 900)):
            calls.clear()
            a.window.client_size = lambda s=size: s
            a.window.set_client_size = lambda w, h, shrink=False: calls.append((w, h, shrink))
            a.write = lambda *x, **k: None
            ok = a.ensure_game_size()
            check(results, f'tự đổi cỡ lúc Bắt đầu: cửa sổ {size[0]}x{size[1]}',
                  lambda: (ok and calls == [{(800, 600): (960, 540, True), (1500, 900): (1488, 837, True)}[size]],
                           str(calls)))
        errors = []
        saved_err = app.messagebox.showerror
        app.messagebox.showerror = lambda *x, **k: errors.append(x[1])
        try:
            a.window.client_size = lambda: (800, 600)
            a.window.set_client_size = lambda w, h, shrink=False: 'err_need_admin'
            a.window.content_width = lambda: 960
            ok = a.ensure_game_size()
            check(results, 'ensure_game_size gặp err_need_admin -> dừng và báo lỗi dù cửa sổ đủ rộng',
                  lambda: (ok is False and errors == [i18n.t('err_need_admin')], str(errors)))
        finally:
            app.messagebox.showerror = saved_err
        asked, warns = [], []
        saved_ask = app.messagebox.askyesno
        saved_write = a.write
        app.messagebox.askyesno = lambda *x, **k: asked.append(x[0]) or False
        a.write = lambda msg, level='info': warns.append((msg, level))
        a.source_var.set('steam')
        a.find_window = lambda: True
        a.window.count = 1
        a.window.alive = lambda: True
        a.window.needs_admin = lambda: True
        try:
            ok = a.ready_window()
            check(results, 'ready_window: game admin + chọn Không -> dừng và cảnh báo',
                  lambda: (ok is False and len(asked) == 1 and any(lvl == 'warn' for _, lvl in warns),
                           f'ok={ok} asked={asked} warns={warns}'))
        finally:
            app.messagebox.askyesno = saved_ask
            a.write = saved_write
        a.source_var.set('emulator')
        a.emu.show_source()
        a.advanced.toggle()
        a.root.update()
        adb_w, hotkey_w = a.emu.adb_entry.winfo_width(), a.hotkey_btn.winfo_width()
        check(results, 'Giả lập: nút Phím tắt dừng cùng bề rộng ô Địa chỉ ADB',
              lambda: (adb_w > 0 and adb_w == hotkey_w, f'adb={adb_w} hotkey={hotkey_w}'))
    finally:
        a.root.destroy()


def polish_checks(results):
    import ui_style
    check(results, 'công tắc trượt dùng ui_style.slide_switch, App không còn slide_switch riêng',
          lambda: (app.slide_switch is ui_style.slide_switch and not hasattr(app.App, 'slide_switch'),
                   getattr(app, 'slide_switch', None)))
    slides = []
    saved = getattr(app, 'slide_switch', None)
    app.slide_switch = lambda widget, on: slides.append(on)
    a = open_app('en')
    try:
        styles = {key: str(w.cget('style')) for w, key, _ in a._texts if w.winfo_class() == 'TCheckbutton'}
        want = dict.fromkeys([k for k, _, _ in app.TASKS] + ['auto_restore', 'opt_tap_delay', 'opt_tap_offset'],
                             'TCheckbutton')
        want['opt_tracker'] = 'Switch.TCheckbutton'
        check(results, '6 việc cần làm + Tự mở lại + nhịp / vị trí bấm: ô tích; chỉ Thanh theo dõi nhỏ là công tắc',
              lambda: (styles == want, str(styles)))
        a.task_vars['fever'].set(False)
        a.task_vars['fever'].set(True)
        tracker = next(w for w, key, _ in a._texts if key == 'opt_tracker')
        a.root.setvar(str(tracker.cget('variable')), 0)
        a.root.setvar(str(tracker.cget('variable')), 1)
    finally:
        if saved is not None:
            app.slide_switch = saved
    check(results, 'ô tích việc làm không trượt; bật / tắt công tắc Thanh theo dõi gọi slide_switch chung',
          lambda: (slides == [False, True] and a.cfg.fever is True and a.cfg.tracker is True, slides))
    a.root.destroy()

    a = open_app('en', requests=False)
    var = a.task_vars['claim_requests']
    box = next(w for w, key, _ in a._texts if key == 'opt_requests')
    check(results, 'Request: ô tích bật (settings.json cũ ghi requests=false bị bỏ qua), không khoá, không chú thích',
          lambda: (var.get() and a.cfg.claim_requests is True and not box.instate(['disabled'])
                   and box.cget('text') == 'Requests' and any(w is box for w, _ in a._lockable)
                   and not any(tip.widget is box for tip, _ in a._tips) and 'requests' in a.progress_label.cget('text'),
                   f'{var.get()} {box.state()} {box.cget("text")!r} {a.progress_label.cget("text")!r}'))
    var.set(False)
    a.root.update()
    a.root.destroy()
    data = json.load(open(SETTINGS, encoding='utf-8'))
    check(results, 'Request: bỏ tích -> lưu claim_requests=false, không còn trường requests',
          lambda: (data.get('claim_requests') is False and 'requests' not in data, str(data)))
    a = open_app('vi', claim_requests=False)
    box = next(w for w, key, _ in a._texts if key == 'opt_requests')
    check(results, 'Request (vi): mở lại giữ claim_requests=false, chữ Request, dòng Việc cần làm không có Request',
          lambda: (not a.task_vars['claim_requests'].get() and box.cget('text') == 'Request'
                   and 'Request' not in a.progress_label.cget('text'), f'{box.cget("text")!r} {a.progress_label.cget("text")!r}'))
    a.root.destroy()

    a = open_app('en')
    order = a.progress.master.pack_slaves()
    unlimited = (a.progress.winfo_ismapped(), order.index(a.progress) + 1 == order.index(a.progress_label),
                 sorted({w.cget('text') for w in a.card_values.values()}), a.status_label.cget('text'))
    a.root.destroy()
    a = open_app('en', max_minutes=30)
    check(results, 'thanh tiến độ: luôn hiện (cả khi không giới hạn phút), thẻ số "—", nhãn "● Not started"',
          lambda: (unlimited == (True, True, ['—'], '● Not started') and a.progress.winfo_ismapped(), str(unlimited)))
    a.root.destroy()

    a = running_app('en', tracker=True)
    bot = FakeBot.last
    tips = lambda: (getattr(a, 'tr_expand_tip', None) and a.tr_expand_tip.text,       # noqa: E731
                    getattr(a, 'tr_pause_tip', None) and a.tr_pause_tip.text)
    check(results, 'thanh theo dõi: chú thích nút mở lại / tạm dừng',
          lambda: (tips() == ('Show the full window again', 'Pause'), tips()))
    a.toggle_pause()
    check(results, 'thanh theo dõi: đang tạm dừng -> chú thích Resume', lambda: (tips()[1] == 'Resume', tips()))
    a.set_language('vi')
    a.root.update()
    check(results, 'thanh theo dõi (vi): chú thích đổi theo ngôn ngữ',
          lambda: (tips() == ('Mở lại cửa sổ đầy đủ', 'Chạy tiếp'), tips()))
    a.toggle_pause()
    a.set_language('en')
    before = a.stop_btn.cget('text'), a.tr_stop.cget('text')
    a.stop()
    a.root.update()
    after = a.stop_btn.cget('text'), a.tr_stop.cget('text')
    check(results, 'Dừng lần 1: nút Dừng (cửa sổ chính + thanh theo dõi) ghi Stop now (F9)',
          lambda: (before == ('Stop (F9)',) * 2 and after == ('Stop now (F9)',) * 2, f'{before} {after}'))
    a.set_language('vi')
    check(results, 'đang dừng (vi): nút ghi Dừng ngay (F9)',
          lambda: ((a.stop_btn.cget('text'), a.tr_stop.cget('text')) == ('Dừng ngay (F9)',) * 2,
                   a.stop_btn.cget('text')))
    a.tr_stop.invoke()
    check(results, 'bấm Dừng ngay trên thanh theo dõi: dừng ngay', lambda: (bot.stops == [False, True], bot.stops))
    del _common.SOUNDS[:], _common.FLASHES[:]
    bot.finish_run('stopped', 'Stopped.')
    a.pump()
    check(results, 'người dùng bấm Dừng: không nháy taskbar, không kêu',
          lambda: (a.state == 'stopped' and not _common.SOUNDS and not _common.FLASHES,
                   f'{a.state} {_common.SOUNDS} {_common.FLASHES}'))
    a.set_language('en')
    check(results, 'chạy xong: nút Dừng về Stop (F9)', lambda: (a.stop_btn.cget('text') == 'Stop (F9)',
                                                                 a.stop_btn.cget('text')))
    a.root.destroy()
    for outcome in ('done', 'failed'):
        a = running_app('en')
        del _common.SOUNDS[:], _common.FLASHES[:]
        FakeBot.last.finish_run(outcome, 'x')
        a.pump()
        check(results, f'tự kết thúc ({outcome}): nháy taskbar + âm {"xong" if outcome == "done" else "lỗi"}',
              lambda: (_common.SOUNDS == [outcome == 'done'] and len(_common.FLASHES) == 1,
                       f'{_common.SOUNDS} {_common.FLASHES}'))
        a.root.destroy()

    fresh_settings({'language': 'en'})
    a = _common.open_app(hotkey=lambda name, callback: (_ for _ in ()).throw(HotkeyTaken('taken')))
    app.ForgeBot = FakeBot
    a.ready_window = lambda: True
    a.start()
    a.stop()
    check(results, 'phím dừng bị giữ: đang dừng -> nút ghi Stop now', lambda: (a.stop_btn.cget('text') == 'Stop now',
                                                                              a.stop_btn.cget('text')))
    FakeBot.last.finish_run()
    a.pump()
    a.root.destroy()

    a = running_app('en', tracker=True)
    bot = FakeBot.last
    del _common.ATTENTION[:]
    bot.waiting = True
    for _ in range(3):
        a.pump()
    first = list(_common.ATTENTION)
    ga = app.ctypes.windll.user32.GetAncestor
    want = ga(a.tracker.winfo_id(), 2) if a.tracker else None
    check(results, 'đang hiện thanh theo dõi: nháy thanh theo dõi, không phải cửa sổ chính đang ẩn',
          lambda: (first and want and first[0][0] == want != ga(a.root.winfo_id(), 2), f'{first} {want}'))
    bot.waiting = False
    a.pump()
    a.cfg.sound = False
    bot.waiting = True
    a.pump()
    a.pump()
    check(results, 'chờ game được mở lại: gọi người dùng 1 lần mỗi lượt chờ, âm theo công tắc âm báo',
          lambda: (len(first) == 1 and first[0][1] is True and len(_common.ATTENTION) == 2
                   and _common.ATTENTION[1][1] is False, str(_common.ATTENTION)))
    check(results, 'đang chờ: nhãn chỉ "● Waiting", lý do "The game is minimized." ở dòng tiến độ',
          lambda: ((a.status_label.cget('text'), a.progress_label.cget('text'))
                   == ('● Waiting', 'The game is minimized.'),
                   f"{a.status_label.cget('text')!r} {a.progress_label.cget('text')!r}"))
    bot.waiting = False
    bot.finish_run()
    a.pump()
    a.root.destroy()


def look(results):
    a = open_app('vi')

    def show_run():
        a.bot, a.state = FakeBot(None, a.cfg), 'running'
        a.render()
    results += look_checks(a, a.skin.px(COL_GAP), show_run)
    a.bot, a.state = None, 'idle'
    a.root.destroy()


def crash_checks():
    return crash_callback_checks(
        lambda on_crash, on_log: forge.ForgeBot(types.SimpleNamespace(content_width=lambda: 960), forge.Settings(), on_log=on_log,
                                                vision=object(), on_crash=on_crash),
        '_loop', forge.BotError('known problem'))


def safe(results, name, fn):
    try:
        fn()
    except Exception as e:
        import traceback
        traceback.print_exc()
        results.append((name, False, repr(e)))


def main():
    results = []
    safe(results, 'bảng chữ', lambda: i18n_checks(results))
    safe(results, 'dựng giao diện', lambda: build_checks(results))
    safe(results, 'chiều cao ở chế độ Giả lập + Nâng cao', lambda: emulator_height_checks(results))
    safe(results, 'hai cột / dải nút / thẻ số liệu', lambda: look(results))
    safe(results, 'đổi ngôn ngữ', lambda: retranslate_checks(results))
    safe(results, 'đổi ngôn ngữ khi đang chạy', lambda: running_retranslate_checks(results))
    safe(results, 'cài đặt', lambda: settings_checks(results))
    safe(results, 'máy chủ', lambda: server_checks(results))
    safe(results, 'Bắt đầu / Dừng', lambda: start_checks(results))
    safe(results, 'nhật ký', lambda: log_tab_checks(results))
    safe(results, 'phím dừng', lambda: hotkey_checks(results))
    safe(results, 'cửa sổ chung', lambda: hub_checks(results))
    safe(results, 'Steam / Giả lập', lambda: emulator_checks(results))
    safe(results, 'Nâng cao: ⓘ, Cỡ game', lambda: adv_head_checks(results))
    safe(results, 'công tắc trượt / gọi người dùng / Dừng ngay / âm báo', lambda: polish_checks(results))
    safe(results, 'lỗi bất ngờ của bot', lambda: results.extend(crash_checks()))
    os.makedirs(os.path.join(forge.DIAG, 'run_20261208_120000'), exist_ok=True)
    for path in (os.path.join(_common.LOGS, '20261208_120000_unknown.png'),
                 os.path.join(forge.DIAG, 'run_20261208_120000', '01_120000_-0.5s.jpg')):
        cv2.imencode(path[-4:], np.full((180, 320, 3), 90, np.uint8))[1].tofile(path)
    runs = run_records.all_runs(_common.LOGS, [('2026-12-08 12:00:00', '1', 'Unknown screen', True)])
    files = [arc for arc, _ in run_records.log_files(_common.LOGS, runs)]
    shots = [shot.arc for shot in run_records.pictures(_common.LOGS, runs, datetime.datetime(2026, 12, 8, 13))]
    results.append(('báo lỗi: ảnh lúc dừng và khung hình diag nằm trong ảnh gửi kèm, không nằm trong các file chữ',
                    shots == ['pictures/20261208_120000_unknown.jpg', 'pictures/diag/run_20261208_120000/01_120000_-0.5s.jpg']
                    and not any(name.endswith(('.png', '.jpg')) for name in files), f'{files} {shots}'))
    results.append(('không có lỗi giao diện bất ngờ (logs/app_error.log)',
                    not os.path.exists(os.path.join(_common.LOGS, 'app_error.log')), ''))
    return report(results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
