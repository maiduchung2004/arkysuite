"""Test-only fakes (not in the exe). sandbox_report is the one place that keeps tests away from the real
browser, clipboard, Explorer and report server."""
import os
import sys
import time
import tkinter as tk
import types
import webbrowser
from tkinter import font as tkfont, ttk
from unittest import mock

SHARED = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'shared')
if SHARED not in sys.path:
    sys.path.append(SHARED)
import hotkey       # noqa: E402
import hub_link     # noqa: E402
import report       # noqa: E402
from numfmt import NO_DATA  # noqa: E402


class FakeHub(hub_link.EmbeddedRoot):
    def __init__(self, lang):
        tk.Tk.__init__(self)
        self.attributes('-alpha', 0.01)
        self.theme, self.on_theme = 'light', lambda value: None
        self.language, self.on_language = lang, lambda value: None
        self.sound, self.on_sound = None, lambda value: None
        self.pin_game, self.on_pin_game = None, lambda value: None
        self.topmost, self.on_topmost = None, lambda value: None
        self.blocked, self.gone = None, False
        self._on_close, self._sent, self.messages = self.destroy, {}, []

    def _send(self, message):
        self.messages.append(message)


class FakeKeys:
    """Fake hotkey.Hotkey, registers no real key. taken: keys held by other programs; live: keys the tool holds."""

    def __init__(self, *taken):
        self.taken, self.live = set(taken), []

    def __call__(self, name, callback):
        if name in self.taken or name in self.live:
            raise hotkey.HotkeyTaken('taken')
        self.live.append(name)
        return types.SimpleNamespace(remove=lambda: self.live.remove(name))


def stop_key_checks(open_app, key, press, other, start_run):
    """Returns [(name, passed, detail)]. open_app(keys): opens the tool in English with FakeKeys. key: default
    hotkey, press: its (keysym, state), other: another key, start_run(a): lock settings as a run start does."""
    results, text = [], hotkey.hotkey_text

    def missed(a, name):
        a.capture_hotkey()
        with mock.patch.object(hotkey, 'held_key', lambda: name), \
                mock.patch.object(hotkey.MissedKeyWatch, 'in_front', lambda watch: True):
            end = time.time() + 3
            while a.capturing_hotkey and time.time() < end:
                a.root.update()
                time.sleep(0.01)

    def check(name, a, keys, ok=True):
        shown = (a.hotkey_btn.cget('text'), a.stop_btn.cget('text'))
        results.append((name, ok and not a.capturing_hotkey and a.missed_key_watch is None and keys.live == [key]
                        and shown == (text(key), f'Stop ({text(key)})'), f'{keys.live} {shown}'))

    keys = FakeKeys(key)
    a = open_app(keys)
    dead = keys.live == [] and a.stop_btn.cget('text') == 'Stop'
    keys.taken.clear()
    a.capture_hotkey()
    a.on_hotkey_key(types.SimpleNamespace(keysym=press[0], state=press[1]))
    check('phím bị giữ lúc mở tool, nay đã trống: chọn lại đúng phím đó -> đăng ký được', a, keys, dead)
    a.root.destroy()

    keys = FakeKeys(other)
    a = open_app(keys)
    missed(a, other)
    log = a.log_box.get('1.0', 'end')
    check('chọn phím chương trình khác đang giữ -> báo trong nhật ký, giữ phím cũ', a, keys,
          'already used by another program or Arkysuite tool' in log)
    missed(a, key)
    check('chọn lại phím chính tool đang giữ -> thoát chờ phím, không báo gì', a, keys, a.log_box.get('1.0', 'end') == log)
    a.capture_hotkey()
    start_run(a)
    check('bắt đầu chạy khi đang chờ phím -> thoát chờ phím, phím dừng còn nguyên', a, keys)
    a.root.destroy()
    return results


def button_fill(button):
    return '#%02x%02x%02x' % button.tk.splitlist(button.tk.call(button['image'], 'get', 4, button.winfo_reqheight() // 2))


def look_checks(a, gap, show_numbers):
    """Returns [(name, passed, detail)] for a freshly opened, never run tool `a`. show_numbers(): make the cards
    show numbers as in a run (some may stay NO_DATA)."""
    results = []
    a.root.update()
    right = a.tabs.master
    columns = sorted(right.master.grid_slaves(row=0), key=lambda w: w.winfo_x())
    space = columns[-1].winfo_x() - columns[0].winfo_x() - columns[0].winfo_width()
    results.append((f'hai cột: không có vạch ở giữa, cách nhau {gap} px', len(columns) == 2 and columns[-1] is right
                    and space == gap, f'{len(columns)} ô, cách {space}'))

    def tree(widget):
        yield widget
        for child in widget.winfo_children():
            yield from tree(child)

    def numbers():
        return [(w.cget('text'), str(a.style.lookup(str(w.cget('style')), 'foreground'))) for w in a.card_values.values()]
    for _ in range(2):
        c = a.palette()
        strips = [a.log_copied_label.master, a.history_reason.master]
        off = [f'{w.winfo_class()} {w.cget("style")}' for strip in strips for w in tree(strip)
               if str(w.cget('style')) != 'PaneLine.TFrame'
               and str(a.style.lookup(str(w.cget('style')) or w.winfo_class(), 'background')) != a.log_box.cget('bg')]
        bad_lines = [str(w.cget('style')) for strip in strips for w in tree(strip)
                     if str(w.cget('style')) == 'PaneLine.TFrame'
                     and str(a.style.lookup('PaneLine.TFrame', 'background')) != c['card_line']]
        results.append(('dải nút dưới nhật ký / lịch sử cùng màu nhật ký',
                        not off and not bad_lines and a.log_box.cget('bg') == c['panel']
                        and sum(isinstance(w, ttk.Button) for strip in strips for w in tree(strip)) >= 3,
                        str(off or bad_lines)))
        results.append(('chưa có số liệu: mọi thẻ hiện NO_DATA màu phụ', set(numbers()) == {(NO_DATA, c['muted'])},
                        str(numbers())))
        a.toggle_theme()
        a.root.update()
    show_numbers()
    c = a.palette()
    shown = numbers()
    results.append(('có số thì số về màu chữ thường, thẻ còn trống vẫn màu phụ',
                    any(text != NO_DATA for text, _ in shown)
                    and all(color == c['muted' if text == NO_DATA else 'fg'] for text, color in shown), str(shown)))
    scale, a.skin.scale = a.skin.scale, 1.5
    a.apply_theme()
    row, letters = int(a.style.lookup('Treeview', 'rowheight')), tkfont.Font(a.root, ('Segoe UI', -18)).metrics('linespace')
    results.append(('Windows phóng to 150 %: hàng Lịch sử đủ cao cho chữ', row >= letters, f'hàng {row}, chữ {letters}'))
    a.skin.scale = scale
    a.apply_theme()
    return results


def crash_callback_checks(make_bot, step, intended_stop):
    def run(error, listening=True):
        order = []
        bot = make_bot((lambda e: order.append(e)) if listening else None, lambda *_: order.append('log'))

        def fail(*_a, **_k):
            raise error
        setattr(bot, step, fail)
        bot._run()
        return order
    crash = KeyError('missing')
    order = run(crash)
    stopped = run(intended_stop)
    return [('lỗi bất ngờ -> on_crash nhận đúng lỗi một lần, sau khi ghi nhật ký',
             order.count(crash) == 1 and 'log' in order[:order.index(crash)] and crash.__traceback__ is not None, str(order)),
            ('dừng có chủ ý -> không gọi on_crash', intended_stop not in stopped and 'log' in stopped, str(stopped)),
            ('không có on_crash -> bot vẫn kết thúc như cũ', 'log' in run(KeyError('missing'), listening=False), '')]


def sandbox_report(rec, browser_ok=True, ask=True):
    """Unstarted mock.patch list; records into rec.opened, copied, revealed, browser, asked. Nothing is sent.
    ask: True = askyesno returns rec.answer (default False), a function replaces it, False = not patched.
    Use: for p in sandbox_report(self): p.start(); self.addCleanup(p.stop)."""
    for name in ('opened', 'copied', 'revealed', 'browser', 'asked'):
        if not isinstance(getattr(rec, name, None), list):
            setattr(rec, name, [])

    def ok():
        return getattr(rec, 'browser_ok', browser_ok)

    def _prompt(parent, ctx, colors, lang, message, error_text):
        title = ctx.get('tool', 'Arkysuite')
        if callable(ask):
            if ask(title, message, icon='error', parent=parent):
                report.open_report(parent, 'bug', ctx, colors, lang, error=error_text)
            return None
        rec.asked.append((title, message, 'error'))
        if getattr(rec, 'mute', False):
            report.mute_today(ctx)
        if getattr(rec, 'answer', False):
            report.open_report(parent, 'bug', ctx, colors, lang, error=error_text)
        return None
    patches = [mock.patch.object(report, 'open_link', lambda url: rec.opened.append(url) or ok()),
               mock.patch.object(report, 'copy_text', lambda widget, value: rec.copied.append(value)),
               mock.patch.object(report, 'reveal', lambda path: rec.revealed.append(path)),
               mock.patch.object(webbrowser, 'open', lambda url, *a, **k: rec.browser.append(url) or ok()),
               mock.patch.object(report, 'feedback_url', lambda: None)]
    if ask:
        patches.append(mock.patch.object(report, '_open_prompt', _prompt))
    return patches
