import json
import os
import shutil
import sys
import tempfile
import tkinter as tk
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import hub  # noqa: E402
import error_reports  # noqa: E402
import opt_in  # noqa: E402
import report  # noqa: E402
import usage_stats  # noqa: E402
from rounded import RoundButton  # noqa: E402

NAMES = {'en': ['Share usage statistics', 'Send errors automatically'], 'vi': ['Gửi thống kê sử dụng', 'Gửi lỗi tự động']}


def widgets_in(widget):
    return [widget, *(w for child in widget.winfo_children() for w in widgets_in(child))]


class AskSendingCase(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        self.root = tk.Tk()
        self.root.geometry('10x10-3000-3000')
        self.root.update()
        self.addCleanup(self.root.destroy)


class DialogTest(AskSendingCase):
    def answer(self, lang, act):
        shown = []

        def press():
            win = next(w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel))
            parts = widgets_in(win)
            shown.extend(w['text'] for w in parts if isinstance(w, tk.Label) and w['text'])
            ticks = [w.check for w in parts if isinstance(getattr(w, 'check', None), report._Check)]
            self.assertEqual([tick.var.get() for tick in ticks], [True, True])
            act(win, ticks, {w['text']: w for w in parts if isinstance(w, RoundButton)})
        self.root.after(30, press)
        return opt_in.ask_about_sending(self.root, hub.PALETTES['dark'], lang, NAMES[lang]), shown

    def test_both_are_ticked_and_only_agree_sends(self):
        for lang, agree, refuse in (('en', 'Agree', "Don't send"), ('vi', 'Đồng ý', 'Không gửi')):
            with self.subTest(lang=lang):
                got, shown = self.answer(lang, lambda win, ticks, buttons: buttons[agree].invoke())
                self.assertEqual(got, (True, True))
                self.assertEqual(shown, [
                    opt_in.ASK_TEXTS['title'][lang], opt_in.ASK_TEXTS['desc'][lang],
                    NAMES[lang][0], opt_in.ASK_TEXTS['stats'][lang], NAMES[lang][1], opt_in.ASK_TEXTS['errors'][lang],
                    opt_in.ASK_TEXTS['end'][lang], refuse, agree])
                colors = []

                def refuse_it(win, ticks, buttons):
                    colors.extend(buttons[text]['fg'] for text in (refuse, agree))
                    buttons[refuse].invoke()
                self.assertEqual(self.answer(lang, refuse_it)[0], (False, False))
                self.assertEqual(colors, [hub.PALETTES['dark'][k] for k in ('bad', 'gold_fg')])

    def test_buttons_have_round_corners(self):
        c, seen = hub.PALETTES['dark'], {}

        def color(button, x, y):
            return '#%02x%02x%02x' % self.root.tk.splitlist(self.root.tk.call(button['image'], 'get', x, y))

        def look(win, ticks, buttons):
            for name, fill in (('Agree', c['gold']), ("Don't send", c['hover'])):
                button = buttons[name]
                middle = self.root.tk.getint(self.root.tk.call('image', 'width', button['image'])) // 2
                seen[name] = [color(button, 0, 0) == c['bg'], color(button, middle, 8) == fill, color(button, middle, 0) == fill]
            win.destroy()
        self.answer('en', look)
        self.assertEqual(seen, {'Agree': [True] * 3, "Don't send": [True] * 3})

    def test_an_unticked_kind_is_not_sent(self):
        def untick(index):
            def act(win, ticks, buttons):
                ticks[index].toggle()
                buttons['Agree'].invoke()
            return act
        self.assertEqual(self.answer('en', untick(0))[0], (False, True))
        self.assertEqual(self.answer('en', untick(1))[0], (True, False))

    def test_closing_the_window_sends_nothing(self):
        def close(win, ticks, buttons):
            win.tk.call(*win.tk.splitlist(win.protocol('WM_DELETE_WINDOW')))
        self.assertEqual(self.answer('vi', close)[0], (False, False))

    def test_window_lost_without_an_answer(self):
        self.assertIsNone(self.answer('en', lambda win, ticks, buttons: win.destroy())[0])


class HubTest(AskSendingCase):
    def setUp(self):
        super().setUp()
        self.asked, self.sent, self.answer, self.while_open = [], [], (True, True), None
        self.front = self.root.winfo_id()
        for patch in (mock.patch.object(hub, 'DATA', self.dir),
                      mock.patch.object(opt_in, 'ask_about_sending', self.ask),
                      mock.patch.object(hub.user32, 'GetForegroundWindow', lambda: self.front),
                      mock.patch.object(hub.user32, 'GetAncestor', lambda window, kind: window)):
            patch.start()
            self.addCleanup(patch.stop)
        self.settings = os.path.join(self.dir, 'settings.json')
        self.hub = self.open()
        self.page = self.hub.pages[0]

    def ask(self, parent, colors, lang, names, opened):
        self.asked.append((lang, names))
        return self.while_open(opened) if self.while_open else self.answer

    def open(self):
        fake = object.__new__(hub.Hub)
        fake.root, fake.colors, fake.settings_path = self.root, hub.PALETTES['dark'], self.settings
        fake.cfg = {**hub.load_settings(self.settings), 'language': 'en'}
        fake.pages = [types.SimpleNamespace(key=key, proc=None, note='', send=lambda **m: self.sent.append(m), state={})
                      for key in ('gear-check', 'draft-helper')]
        fake.usage_var, fake.errors_var = (tk.BooleanVar(self.root, f.is_enabled(self.dir)) for f in (usage_stats, error_reports))
        fake.closing, fake.tray_hidden, fake.page = False, False, None
        fake.show = fake.show_news = lambda: None
        fake.select(fake.pages[0])
        return fake

    def end_run(self, status, before='ok'):
        self.page.state['status'] = [status, status]
        self.hub.run_ended(self.page, before)

    def poll(self, fake=None):
        fake = fake or self.hub
        if fake.can_ask_about_sending():
            fake.ask_about_sending()

    def chosen(self):
        return usage_stats.is_enabled(self.dir), error_reports.is_enabled(self.dir)

    def test_nothing_is_asked_or_sent_before_the_first_run(self):
        self.hub.ask_sending_soon = True
        self.poll()
        self.assertEqual((self.asked, self.chosen(), self.hub.has_chosen_sending()), ([], (False, False), False))

    def test_asked_once_after_the_first_run(self):
        self.end_run('ok')
        self.assertEqual(self.chosen(), (False, False))
        self.poll()
        self.assertEqual(self.asked, [('en', NAMES['en'])])
        self.assertEqual((self.chosen(), self.hub.usage_var.get(), self.hub.errors_var.get()), ((True, True), True, True))
        self.assertEqual(self.sent, [{'usage_stats': True}] * 2 + [{'error_reports': True}] * 2)
        self.end_run('ok')
        self.poll()
        self.assertEqual(len(self.asked), 1)

    def test_refusing_is_remembered_after_a_restart(self):
        self.answer = (False, False)
        self.end_run('muted', 'warn')
        self.poll()
        again = self.open()
        again.tool_was_used()
        again.ask_sending_soon = True
        self.poll(again)
        self.assertEqual((len(self.asked), self.chosen()), (1, (False, False)))

    def test_each_tick_turns_on_its_own_switch(self):
        self.answer = (False, True)
        self.end_run('ok')
        self.poll()
        self.assertEqual(self.chosen(), (False, True))

    def test_an_error_or_a_window_scan_does_not_count(self):
        self.end_run('bad')
        self.end_run('muted', 'accent')
        self.poll()
        self.assertEqual((self.asked, self.hub.cfg['ask_sending']), ([], False))

    def test_waits_for_the_window_and_for_running_tools(self):
        self.end_run('ok')
        self.front = 0
        self.poll()
        self.front = self.root.winfo_id()
        self.hub.pages[1].state['busy'] = True
        self.poll()
        self.assertEqual(self.asked, [])
        self.hub.pages[1].state['busy'] = False
        self.poll()
        self.assertEqual(len(self.asked), 1)

    def test_unanswered_question_comes_back_at_the_next_start(self):
        self.answer = None
        self.end_run('ok')
        self.poll()
        self.assertTrue(json.load(open(self.settings, encoding='utf-8'))['ask_sending'])
        self.answer, again = (True, True), self.open()
        self.poll(again)
        self.assertEqual((len(self.asked), self.chosen()), (2, (True, True)))

    def test_closes_when_a_tool_starts_or_the_look_changes_and_asks_again(self):
        self.hub.use_language = lambda code: self.hub.cfg.update(language=code)
        self.hub.redraw_notice_window = self.hub.tell_busy = lambda: None
        self.hub.fit, self.hub.checklist = lambda: None, mock.Mock()
        for page in self.hub.pages:
            page.paint, page.ready = lambda: None, False
        changes = {'run': lambda: self.hub.tool_said(self.page, {'busy': True}),
                   'language': lambda: self.hub.set_language('vi'),
                   'theme': self.hub.put_question_off}
        for name, change in changes.items():
            with self.subTest(change=name):
                self.asked.clear()

                def while_open(opened):
                    win = tk.Toplevel(self.root)
                    opened(win)
                    change()
                    self.assertFalse(win.winfo_exists())
                    self.while_open = None
                self.while_open = while_open
                self.end_run('ok')
                self.poll()
                self.assertEqual((len(self.asked), self.chosen(), self.hub.cfg['ask_sending']), (1, (False, False), True))
                self.assertIsNone(self.hub.question)
                self.page.state['busy'] = False
        self.poll()
        self.assertEqual((self.asked[-1][0], len(self.asked), self.chosen()), ('vi', 2, (True, True)))

    def test_opens_on_the_monitor_of_the_window(self):
        self.root.geometry('400x300-3000-3000')
        self.root.update()
        area, seen = (-1920, 0, 0, 1040), []
        self.root.winfo_rootx, self.root.winfo_rooty = lambda: -1500, lambda: 200

        def look():
            win = next(w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel))
            win.update()
            seen.append((win.winfo_x(), win.winfo_x() + win.winfo_width(), win.winfo_y()))
            win.destroy()
        self.root.after(30, look)
        with mock.patch.object(report.ReportWindow, 'work_area', staticmethod(lambda widget: area)):
            opt_in.ask_consent(self.root, hub.PALETTES['dark'], 'en', usage_stats.TEXTS)
        left, right, top = seen[0]
        self.assertTrue(-1920 <= left and right <= 0 and top >= 0, seen)

    def test_a_choice_made_in_the_menu_is_never_questioned(self):
        for feature in (usage_stats, error_reports):
            with self.subTest(feature=feature.__name__):
                feature.set_enabled(False, self.dir)
                self.end_run('ok')
                self.poll()
                self.assertEqual((self.asked, self.hub.cfg['ask_sending']), ([], False))
                os.remove(feature.state_path(self.dir))

    def test_draft_helper_and_gear_check_are_asked_later_not_while_in_use(self):
        self.hub.tool_was_used()
        self.poll()
        self.assertEqual(self.asked, [])
        self.hub.select(self.hub.pages[1])
        self.poll()
        self.assertEqual(len(self.asked), 1)

    def test_run_that_asks_for_a_report_puts_the_question_off_to_the_next_run(self):
        self.page.state['asks_to_report'] = True
        self.end_run('ok')
        self.poll()
        self.assertEqual((self.asked, self.hub.cfg['ask_sending']), ([], True))
        self.page.state['asks_to_report'] = False
        self.end_run('ok')
        self.poll()
        self.assertEqual(len(self.asked), 1)

    def test_waits_until_other_windows_are_closed(self):
        self.end_run('ok')
        other = tk.Toplevel(self.root)
        other.geometry('10x10-3000-3000')
        self.root.update()
        self.poll()
        self.assertEqual(self.asked, [])
        other.destroy()
        self.poll()
        self.assertEqual(len(self.asked), 1)

    def test_open_drop_down_list_of_another_window_does_not_break_the_check(self):
        self.end_run('ok')
        other = tk.Toplevel(self.root)
        other.geometry('10x10-3000-3000')
        tcl = self.root.tk
        tcl.call('toplevel', f'{other}.popdown')
        tcl.call('wm', 'geometry', f'{other}.popdown', '10x10-3000-3000')
        self.root.update()
        tcl.call('grab', 'set', f'{other}.popdown')
        self.assertRaises(KeyError, self.root.grab_current)
        self.poll()
        self.assertEqual(self.asked, [])
        tcl.call('grab', 'release', f'{other}.popdown')
        other.destroy()
        self.poll()
        self.assertEqual(len(self.asked), 1)


if __name__ == '__main__':
    unittest.main()
