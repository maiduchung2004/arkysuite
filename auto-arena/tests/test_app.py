import _common  # noqa: F401
from pathlib import Path
from types import SimpleNamespace
import tkinter as tk
import unittest
from unittest.mock import patch

import numpy as np

import app as app_module
from app import App, FILTER_HELP, MODE_HELP
from arena import Options
from hub_link import TOOL_SIZE, TapRight
from ui_style import LEFT_COL


def destroy_root(root):
    try:
        root.destroy()
    except tk.TclError:
        pass


class ArenaAppTest(unittest.TestCase):
    def setUp(self):
        class FakeHotkey:
            def remove(self):
                pass
        hotkey_patch = patch('app.Hotkey', side_effect=lambda name, cb: FakeHotkey())
        hotkey_patch.start()
        self.addCleanup(hotkey_patch.stop)
        steam_patch = patch('app.SteamArena.find', return_value=False)
        steam_patch.start()
        self.addCleanup(steam_patch.stop)
        emu_patch = patch('app.BlueStacksArena.find', return_value=False)
        emu_patch.start()
        self.addCleanup(emu_patch.stop)
        self.root = tk.Tk()
        self.root.withdraw()
        self.addCleanup(destroy_root, self.root)
        directory = patch('app.default_dir', return_value=Path(_common.temp.name) / self._testMethodName)
        directory.start()
        self.addCleanup(directory.stop)
        self.app = App(self.root)

    def test_gold_refresh_estimate_is_a_minimum_and_fits_in_both_languages(self):
        a = self.app
        left_column = a.gold_row.master.master.master
        for language, word in (('en', 'from'), ('vi', 'từ')):
            a.set_language(language)
            a.max_refresh_gold.set('')
            self.assertEqual((a.refresh_gold_cost.winfo_manager(), a.refresh_gold_cost_tip.text), ('', ''))
            for limit, label, tip in (('1', '5,000', '5,000'), ('30', '150,000', '150,000'), ('9999999', '≈50B', '49,999,995,000')):
                with self.subTest(language=language, limit=limit):
                    a.max_refresh_gold.set(limit)
                    self.root.update_idletasks()
                    self.assertEqual((a.refresh_gold_cost.cget('text'), a.refresh_gold_cost_tip.text),
                                     (f'{word} {label} Gold', f'{word} {tip} Gold'))
                    self.assertEqual(a.refresh_gold_cost.winfo_manager(), 'grid')
                    self.assertLessEqual(left_column.winfo_reqwidth(), a.skin.px(LEFT_COL))

    def test_flag_cost_and_purchase_cap(self):
        a = self.app
        a.buy.set(True)
        a.update_controls()
        self.assertEqual(str(a.flag_cost['compound']), 'left')
        for flags, price, cap, tip in [
            ('0', '0', '0', 'Up to 0 Skystone'),
            ('', '', '', ''),
            ('5', '30', '1', 'Up to 30 Skystone'),
            ('250', '1,500', '50', 'Up to 1,500 Skystone'),
            ('250000', '1.5M', '50000', 'Up to 1,500,000 Skystone'),
            ('999995', '≈6M', '199999', 'Up to 5,999,970 Skystone'),
            ('250000000', '1.5B', '50000000', 'Up to 1,500,000,000 Skystone'),
            ('999999995', '≈6B', '199999999', 'Up to 5,999,999,970 Skystone'),
            ('15', '90', '3', 'Up to 90 Skystone'),
        ]:
            a.max_flags.set(flags)
            self.assertEqual(a.flag_cost['text'], price)
            self.assertEqual(a.flag_cost_tip.text, tip)
            self.assertEqual(bool(a.flag_cost['image']), bool(flags))
            self.assertEqual(a.settings_dict()['max_purchases'], cap)
        with patch.object(a, 'work') as work:
            a.start_button.invoke()
            a.worker.join(timeout=2)
            self.assertEqual(work.call_args.args[1].max_flag_skystone, 3)

    def test_flags_round_down_on_blur_and_start(self):
        a = self.app
        a.buy.set(True)
        a.update_controls()
        a.purchase_field.delete(0, 'end')
        a.purchase_field.insert(0, '1')
        a.purchase_field.insert('end', '2')
        self.assertEqual(a.max_flags.get(), '12')
        self.assertEqual(a.flag_cost['text'], '60')
        a.purchase_field.event_generate('<FocusOut>')
        self.assertEqual(a.max_flags.get(), '10')
        a.max_flags.set('4')
        with patch.object(a, 'work') as work:
            a.start_button.invoke()
            a.worker.join(timeout=2)
            self.assertEqual(a.max_flags.get(), '0')
            self.assertEqual(work.call_args.args[1].max_flag_skystone, 0)

    def test_saved_purchase_limit_is_converted_once(self):
        with patch('app.load_json', return_value={'max_purchases': '3'}):
            root = tk.Tk()
            root.withdraw()
            self.addCleanup(destroy_root, root)
            a = App(root)
            self.assertEqual(a.max_flags.get(), '15')
            self.assertEqual(a.settings_dict()['max_purchases'], '3')

    def test_unlimited_purchases_require_explicit_opt_in(self):
        a = self.app
        a.buy.set(True)
        a.max_flags.set('')
        a.update_controls()
        with patch.object(a, 'work') as work:
            a.start_button.invoke()
            a.worker.join(timeout=2)
            options = work.call_args.args[1]
            self.assertTrue(options.buy_flag_skystone)
            self.assertIsNone(options.max_flag_skystone)

    def test_start_with_blank_minutes(self):
        a = self.app
        a.mode.set('battle')
        a.on_mode_change()
        a.battles.set('4')
        a.minutes.set('')
        a.losses.set('3')
        with patch.object(a, 'work') as work:
            a.start_button.invoke()
            self.assertIsNotNone(a.worker, a.status_message)
            a.worker.join(timeout=2)
            options = work.call_args.args[1]
            self.assertEqual((options.max_battles, options.max_seconds, options.max_losses), (4, None, 3))

    def test_loss_limit_and_hint_follow_mode(self):
        a = self.app
        a.losses.set('')
        hint = next(h.hint for h in a._hints if h.entry is a.losses_entry)
        self.assertTrue(a.losses_entry.instate(['disabled']))
        self.assertFalse(hint.place_info())
        a.mode.set('battle')
        a.on_mode_change()
        self.assertTrue(a.losses_entry.instate(['!disabled']))
        self.assertTrue(hint.place_info())
        a.set_language('vi')
        self.assertEqual(hint['text'], 'vô hạn')
        a.losses.set('3')
        self.assertFalse(hint.place_info())
        a.mode.set('npc')
        a.on_mode_change()
        self.assertEqual(a.losses.get(), '3')
        self.assertTrue(a.losses_entry.instate(['disabled']))

    def test_options_defaults_and_language_switch(self):
        self.assertFalse(self.app.buy.get())
        self.assertEqual(self.app.max_flags.get(), '5')
        self.assertEqual(self.app.flag_cost['text'], '30')
        self.assertTrue(self.app.purchase_field.instate(['disabled']))
        self.app.buy.set(True)
        self.app.update_controls()
        self.assertTrue(self.app.purchase_field.instate(['!disabled']))
        self.app.set_language('vi')
        self.assertEqual(self.app.purchase_label['text'], 'Cờ tối đa')
        self.assertEqual(str(self.app.purchase_label['compound']), 'right')
        self.assertTrue(self.app.purchase_label['image'])
        self.assertEqual(self.app.start_button['text'], self.app.t('Start'))
        self.assertNotEqual(self.app.start_button['text'], 'Start')
        self.app.set_theme('dark')
        self.assertEqual(self.app.theme, 'dark')

    def test_mode_switch_slots_and_persistence(self):
        self.assertEqual(self.app.mode.get(), 'npc')
        self.assertEqual([var.get() for var in self.app.slot_vars], [False, False, False])
        self.assertEqual(self.app.settings_dict()['slots'], [0, 1, 2])
        self.assertEqual([b['text'] for b in self.app.mode_buttons], ['NPC', 'Players'])
        self.assertEqual([b['text'] for b in self.app.emu.source_btns], ['Steam / STOVE', 'Emulator'])
        self.assertEqual([c.cget('style') for c in self.app.slot_checks], ['Arena.Slot.TCheckbutton'] * 3)
        self.root.update_idletasks()
        self.assertEqual(self.app.emu.source_btns[0].winfo_width(), self.app.emu.source_btns[1].winfo_width())
        self.assertEqual(self.app.emu.source_btns[0].master.winfo_width(), self.app.mode_buttons[0].master.winfo_width())
        widths = [c.winfo_width() for c in self.app.slot_checks]
        heights = [c.winfo_height() for c in self.app.slot_checks]
        xs = [c.winfo_x() for c in self.app.slot_checks]
        self.assertEqual(widths, [self.app.skin.px(24)] * 3)
        self.assertEqual(heights, [self.app.skin.px(24)] * 3)
        self.assertEqual([xs[i + 1] - (xs[i] + widths[i]) for i in range(2)], [self.app.skin.px(8)] * 2)
        self.assertLess(heights[0], self.app.mode_buttons[0].master.winfo_reqheight())
        self.app.set_theme('dark')
        self.app.set_theme('light')
        self.assertTrue(all(check.instate(['disabled']) for check in self.app.slot_checks))
        self.app.mode.set('battle')
        self.app.on_mode_change()
        self.assertEqual([var.get() for var in self.app.slot_vars], [True, True, True])
        self.assertTrue(all(check.instate(['!disabled']) for check in self.app.slot_checks))
        self.assertEqual(self.app.status_message, 'Open Opponents in the game, then press Start.')
        self.app.set_language('vi')
        self.assertEqual([b['text'] for b in self.app.mode_buttons], ['NPC', 'Người chơi'])
        self.assertEqual([b['text'] for b in self.app.emu.source_btns], ['Steam / STOVE', 'Giả lập'])
        self.assertIn('Người chơi:', self.app.t(MODE_HELP))
        self.assertIn('bấm Refresh khi miễn phí, hoặc bằng Gold nếu bật Refresh bằng Gold', self.app.t(MODE_HELP))
        self.assertIn('uses Free refresh, or Gold if Refresh with Gold is on', MODE_HELP)
        self.assertIn('làm mới miễn phí, hoặc bằng Gold nếu bật Refresh bằng Gold, hoặc chờ', self.app.t(FILTER_HELP))
        self.assertIn('refreshes for free, or with Gold if Refresh with Gold is on, or waits', FILTER_HELP)
        self.assertNotIn('Đấu đối thủ', self.app.t(MODE_HELP))
        self.assertEqual(self.app.status['text'], self.app.t('Open Opponents in the game, then press Start.'))
        for var in self.app.slot_vars:
            var.set(False)
        self.app.begin()
        self.assertIsNone(self.app.worker)
        self.assertEqual(self.app.status_message, 'Select at least one opponent slot.')
        self.app.slot_vars[1].set(True)
        self.app.mode.set('npc')
        self.app.on_mode_change()
        self.assertEqual([var.get() for var in self.app.slot_vars], [False, False, False])
        self.assertEqual(self.app.settings_dict()['slots'], [1])
        self.app.mode.set('battle')
        self.app.on_mode_change()
        self.assertEqual([var.get() for var in self.app.slot_vars], [False, True, False])
        with patch('app.find_source', return_value=None):
            self.app.begin()
            self.app.worker.join(timeout=2)
            self.app.pump()
        self.root.destroy()
        self.root = tk.Tk()
        self.root.withdraw()
        self.addCleanup(destroy_root, self.root)
        reloaded = App(self.root)
        self.assertEqual(reloaded.mode.get(), 'battle')
        self.assertEqual([var.get() for var in reloaded.slot_vars], [False, True, False])

    def test_layout_fits_standard_window_and_history_loads(self):
        for lang in ('en', 'vi'):
            self.app.set_language(lang)
            self.root.update_idletasks()
            self.assertLessEqual(self.root.winfo_reqwidth(), TOOL_SIZE[0], lang)
            self.assertLessEqual(self.root.winfo_reqheight(), TOOL_SIZE[1] - 4, lang)
        self.assertEqual(set(self.app.card_values), {'battles', 'wins', 'losses', 'time'})
        self.assertIsNotNone(self.app.bar)
        self.app.logs.mkdir(parents=True, exist_ok=True)
        sample = Path(self.app.logs) / 'run_20261228_120000.log'
        sample.write_text(
            '12:00:00.000 [INFO] Arkysuite 1.10.3 (source) | Tool: Auto Arena\n'
            '12:02:30.000 [TRACE] end: result=done code=BATTLE_LIMIT after=150.0s warnings=0 errors=0 '
            'battles=5 wins=4 losses=1 purchases=0 refreshes=1\n',
            encoding='utf-8',
        )
        self.app.restore_history()
        children = self.app.history.get_children()
        self.assertEqual(len(children), 1)
        self.assertEqual(self.app.history_reason['text'], self.app.t('Battle limit reached'))
        self.app.set_theme('light')
        self.assertEqual(self.app.theme, 'light')
        self.app.set_theme('dark')
        self.assertEqual(self.app.theme, 'dark')

    def test_window_fits_at_every_display_scale(self):
        old = self.root.tk.call('tk', 'scaling')
        self.addCleanup(lambda: self.root.tk.call('tk', 'scaling', old))
        for percent in (100, 125, 150, 200):
            root = tk.Tk()
            root.withdraw()
            self.addCleanup(destroy_root, root)
            root.tk.call('tk', 'scaling', percent / 100 * 96 / 72)
            app = App(root)
            self.assertAlmostEqual(app.skin.scale, percent / 100, delta=0.02)
            app.source_var.set('emulator')
            app.emu.show_source()
            app.advanced.toggle()
            for lang in ('en', 'vi'):
                app.set_language(lang)
                root.update_idletasks()
                self.assertLessEqual(root.winfo_reqwidth(), app.skin.px(TOOL_SIZE[0]), (percent, lang))
                self.assertLessEqual(root.winfo_reqheight(), app.skin.px(TOOL_SIZE[1]), (percent, lang))
            root.destroy()

    def test_advanced_section_adb_visibility_and_hotkey(self):
        self.assertFalse(self.app.advanced.opened)
        self.assertFalse(self.app.restore_var.get())
        self.app.source_var.set('emulator')
        self.app.emu.show_source()
        self.app.emu.emu_window.problem = 'adb_off_bluestacks'
        self.app.emu.show_window_status()
        self.app.advanced.toggle()
        self.assertTrue(self.app.advanced.opened)
        self.assertIsNotNone(self.app.device_box)
        self.assertTrue(bool(self.app.emu_adv.winfo_manager()))
        self.assertFalse(bool(self.app.steam_adv.winfo_manager()))
        for lang in ('en', 'vi'):
            self.app.set_language(lang)
            self.root.update_idletasks()
            self.assertLessEqual(self.root.winfo_reqwidth(), TOOL_SIZE[0], lang)
            self.assertLessEqual(self.root.winfo_reqheight(), TOOL_SIZE[1] - 4, lang)
        self.app.pick_hotkey('a')
        self.assertEqual(self.app.stop_hotkey, 'f11')
        self.app.pick_hotkey('f12')
        self.assertEqual(self.app.stop_hotkey, 'f12')
        self.assertIn('F12', self.app.stop_button['text'])
        self.app.source_var.set('steam')
        self.app.emu.show_source()
        self.app.emu.show_window_status()
        self.assertTrue(bool(self.app.steam_adv.winfo_manager()))
        self.assertFalse(bool(self.app.emu_adv.winfo_manager()))
        self.assertFalse(bool(self.app.emu.emu_rows.winfo_manager()))

    def test_no_game_returns_to_idle(self):
        with patch('app.find_source', return_value=None):
            self.app.begin()
            self.assertIsNotNone(self.app.worker)
            self.app.worker.join(timeout=2)
            self.app.pump()
        self.assertIsNone(self.app.worker)
        self.assertEqual(self.app.status_message, 'Game not found or unavailable.')

    def test_history_delete_all_undo_preserves_logs(self):
        self.app.logs.mkdir(parents=True, exist_ok=True)
        for i in range(4):
            sample = Path(self.app.logs) / f'run_20261228_120{i}00.log'
            sample.write_text(
                '12:00:00.000 [INFO] Arkysuite 1.10.3 (source) | Tool: Auto Arena | Settings: mode=battle\n'
                '12:02:30.000 [TRACE] end: result=done code=BATTLE_LIMIT after=150.0s warnings=0 errors=0 '
                'battles=5 wins=4 losses=1 purchases=0 refreshes=1\n',
                encoding='utf-8',
            )
        # Legacy hidden ID is respected during one-time migration into logs/history.csv
        self.app.legacy_hidden_path.write_text('["run_20261228_120000"]\n', encoding='utf-8')
        self.app.restore_history()
        self.assertTrue(self.app.history_path.exists())
        ids = self.app.history.get_children()
        self.assertEqual(len(ids), 3)
        self.app.history.selection_set(ids[:2])
        self.app.on_history_select()
        self.assertTrue(self.app.hist_report_btn.instate(['disabled']))
        self.assertFalse(self.app.hist_delete_btn.instate(['disabled']))
        self.app.hist_delete_btn.invoke()
        self.assertEqual(len(self.app.history.get_children()), 1)
        self.assertTrue(bool(self.app.undo_btn.winfo_manager()))
        # Logs stay intact on disk for bug reports
        self.assertEqual(len(list(self.app.logs.glob('run_*.log'))), 4)
        self.app.undo_btn.invoke()
        self.assertEqual(len(self.app.history.get_children()), 3)
        self.assertEqual(len(self.app.history.selection()), 2)
        with patch.object(self.app, 'ask_delete_all', return_value=False):
            self.app.hist_delete_all_btn.invoke()
        self.assertEqual(len(self.app.history.get_children()), 3)
        with patch.object(self.app, 'ask_delete_all', return_value=True):
            self.app.hist_delete_all_btn.invoke()
        self.assertEqual(len(self.app.history.get_children()), 0)
        self.assertEqual(len(list(self.app.logs.glob('run_*.log'))), 4)
        self.assertTrue(bool(self.app.undo_btn.winfo_manager()))
        # External change to history.csv blocks undo
        with patch('tkinter.messagebox.showerror') as show_err:
            self.app.history_path.write_text('started,minutes\n', encoding='utf-8')
            self.app.undo_btn.invoke()
            show_err.assert_called_once()
        # Locked history.csv shows err_history_locked
        with patch('app.history_ui.delete_csv_history_all', side_effect=PermissionError), \
                patch('tkinter.messagebox.showerror') as show_err:
            self.app.delete_history_rows([{'started': '2026-12-28 12:01:00'}])
            show_err.assert_called_once()
            self.assertEqual(show_err.call_args.args[1], self.app.t('err_history_locked'))
        self.assertEqual(self.app.open_data_btn.cget('text'), self.app.t('btn_open_data'))

    def test_work_writes_history_diag_stop_png_and_reports_pictures(self):
        frame = np.zeros((32, 48, 3), dtype=np.uint8)
        source = SimpleNamespace(
            alive=lambda: True,
            client_size=lambda: (1280, 720),
            close=lambda: None,
            hwnd=0,
            capture_blocked=lambda: 'none',
            last_raw=None,
        )

        class FakeVision:
            def __init__(self, _assets):
                pass

            def diagnose(self, _img):
                return 'opponents_list=0.40/b1.00'

        def fake_run_arena(_vision, _src, _opts, _stop, _log, _act, *, on_update=None, diag_buf=None,
                           on_buy_flags=None, **_kw):
            diag_buf.remember(frame, now=1.0)
            diag_buf.remember(frame, now=2.0)
            return SimpleNamespace(
                stop_reason='NO_ANSWER',
                battles=2,
                wins=2,
                losses=0,
                purchases=0,
                refreshes=0,
                last_image=frame,
                last_screen='covered',
                last_screen_at=1.0,
            )

        with patch('app.find_source', return_value=source), \
                patch('app.ArenaVision', FakeVision), \
                patch('app.run_arena', side_effect=fake_run_arena), \
                patch('app.usage_stats.for_run', return_value=lambda _p: None):
            self.app.work('steam', Options(2, 60), 'en')
        self.app.pump()
        logs = list(self.app.logs.glob('run_*.log'))
        self.assertEqual(len(logs), 1)
        text = logs[0].read_text(encoding='utf-8')
        self.assertIn('Game: Steam (1280 × 720)', text)
        self.assertIn('[ERROR]', text)
        self.assertIn('[diag] no_answer frame=48x32 opponents_list=0.40/b1.00', text)
        self.assertIn('last screen covered', text)
        self.assertIn('game window state: blocked=none', text)
        self.assertTrue(self.app.history_path.exists())
        self.assertEqual(len(list(self.app.logs.glob('*_no_answer.png'))), 1)
        diag_dirs = list((self.app.logs / 'diag').glob('run_*'))
        self.assertEqual(len(diag_dirs), 1)
        self.assertEqual(len(list(diag_dirs[0].glob('*.jpg'))), 2)
        self.assertTrue(self.app.report_pictures())

    def test_status_line_follows_the_run_and_each_gold_refresh_keeps_its_own_price(self):
        source = SimpleNamespace(alive=lambda: True, client_size=lambda: (1280, 720), close=lambda: None, hwnd=0)
        seen = []

        def shown():
            self.app.pump()
            seen.append(self.app.status.cget('text'))

        def fake_run_arena(*_args, on_refresh_gold=None, on_buy_flags=None, on_wait=None, **_kw):
            shown()
            on_buy_flags(None, 100, 'Friendship Points')
            on_buy_flags(None, 30, 'Skystone')
            on_refresh_gold(None, 5000)
            on_refresh_gold(None, 10000)
            on_wait(True)
            shown()
            on_wait(False)
            shown()
            return SimpleNamespace(stop_reason='BATTLE_LIMIT', battles=0, wins=0, losses=0, purchases=0, refreshes=2,
                                   last_image=None, last_screen='opponents', last_screen_at=0.0)

        self.app.language = 'en'
        with patch('app.find_source', return_value=source), \
                patch('app.ArenaVision', lambda _assets: SimpleNamespace(diagnose=lambda _img: '')), \
                patch('app.run_arena', side_effect=fake_run_arena), \
                patch('app.usage_stats.for_run', return_value=lambda _p: None):
            self.app.work('steam', Options(2, 60), 'en')
        self.assertEqual(seen, [app_module.FIGHTING, app_module.WAITING, app_module.FIGHTING])
        text = self.app.log_box.get('1.0', 'end')
        self.assertIn('Bought 5 flags (100 Friendship Points).', text)
        self.assertIn('Bought 5 flags (30 Skystone).', text)
        self.assertIn('Refreshed with Gold (5,000 Gold).', text)
        self.assertIn('Refreshed with Gold (10,000 Gold).', text)
        self.assertNotIn('×2', text)

    def test_work_stopped_writes_limited_diag_frames(self):
        frame = np.zeros((32, 48, 3), dtype=np.uint8)
        source = SimpleNamespace(alive=lambda: True, client_size=lambda: (1280, 720), close=lambda: None, hwnd=0)

        def fake_run_arena(_vision, _src, _opts, _stop, _log, _act, *, on_update=None, diag_buf=None,
                           on_buy_flags=None, **_kw):
            for i in range(6):
                diag_buf.remember(frame, now=float(i))
            return SimpleNamespace(
                stop_reason='STOPPED', battles=0, wins=0, losses=0, purchases=0, refreshes=0,
                last_image=frame, last_screen='opponents', last_screen_at=0.0,
                unproven_purchase=('confirm_refresh_paid', 100000, 'Gold'),
            )

        with patch('app.find_source', return_value=source), \
                patch('app.ArenaVision', lambda _assets: SimpleNamespace(diagnose=lambda _img: '')), \
                patch('app.run_arena', side_effect=fake_run_arena), \
                patch('app.usage_stats.for_run', return_value=lambda _p: None):
            self.app.work('steam', Options(2, 60), 'en')
        self.assertEqual(list(self.app.logs.glob('*_stopped.png')), [])
        stopped_dirs = list((self.app.logs / 'diag').glob('stopped_*'))
        self.assertEqual(len(stopped_dirs), 1)
        self.assertLessEqual(len(list(stopped_dirs[0].glob('*.jpg'))), 3)
        text = next(self.app.logs.glob('run_*.log')).read_text(encoding='utf-8')
        self.assertIn('tapped but not verified, so it is not counted: 100,000 Gold.', text)

    def test_report_error_writes_app_error_log(self):
        with patch('app.report.ask_after_error', return_value=False), \
                patch('tkinter.messagebox.showerror') as show_err:
            app_module.report_error(RuntimeError, RuntimeError('boom'), None)
        err_log = self.app.logs / 'app_error.log'
        self.assertTrue(err_log.exists())
        self.assertIn('RuntimeError: boom', err_log.read_text(encoding='utf-8'))
        show_err.assert_called_once()
        self.assertIn('logs\\app_error.log', show_err.call_args.args[1])

    def test_opponent_filter_panel_visibility_and_persistence(self):
        # NPC mode hides Opponent filter and disables Gold Refresh.
        self.app.mode.set('npc')
        self.app.on_mode_change()
        self.assertEqual(self.app.filter_card.winfo_manager(), '')
        self.assertEqual(str(self.app.buy_refresh_gold_check.cget('state')), 'disabled')

        # Switch to Players mode: Opponent filter shows in bottom half of right_body.
        self.app.mode.set('battle')
        self.app.on_mode_change()
        self.assertEqual(self.app.filter_card.winfo_manager(), 'grid')
        self.assertEqual(str(self.app.buy_refresh_gold_check.cget('state')), 'normal')
        self.assertFalse(self.app.buy_refresh_gold.get())
        self.assertFalse(self.app.keep_streak.get())
        self.assertEqual(self.app.refresh_gold_cost.cget('text'), 'from 5,000 Gold')

        # Add heroes, test no-duplicates, slider clamping, replace, clear.
        self.app.set_filter_hero(0, 'c1001')
        self.assertEqual(self.app.filter_heroes, ['c1001'])
        self.assertEqual(str(self.app.filter_min_scale.cget('state')), 'disabled')
        self.app.set_filter_hero(1, 'c1001')  # duplicate ignored
        self.assertEqual(self.app.filter_heroes, ['c1001'])
        self.app.set_filter_hero(1, 'c1062')
        self.app.set_filter_hero(2, 'c2007')
        self.assertEqual(str(self.app.filter_min_scale.cget('state')), 'normal')
        self.app.on_filter_min_slide(3)
        self.assertEqual(self.app.filter_min.get(), 3)
        self.app.set_filter_hero(0, None)  # remove one -> slider clamps to 2
        self.assertEqual(self.app.filter_heroes, ['c1062', 'c2007'])
        self.assertEqual(self.app.filter_min.get(), 2)
        self.app.set_filter_hero(0, 'c1005')  # replace
        self.assertEqual(self.app.filter_heroes, ['c1005', 'c2007'])
        self.app.buy_refresh_gold.set(True)
        self.app.keep_streak.set(True)
        self.app.filter_mode.set('avoid')
        self.app.update_controls()
        saved = self.app.settings_dict()
        self.assertEqual(saved['filter_heroes'], ['c1005', 'c2007'])
        self.assertEqual(saved['filter_mode'], 'avoid')
        self.assertEqual(saved['filter_min'], 2)
        self.assertTrue(saved['buy_refresh_gold'])
        self.assertTrue(saved['keep_streak'])

        # Switching back to NPC keeps saved settings intact.
        self.app.mode.set('npc')
        self.app.on_mode_change()
        self.assertEqual(self.app.filter_card.winfo_manager(), '')
        self.assertEqual(self.app.settings_dict()['filter_heroes'], ['c1005', 'c2007'])
        self.assertTrue(self.app.settings_dict()['buy_refresh_gold'])

        # Players mode Start refuses to run when a selected hero icon is missing.
        self.app.mode.set('battle')
        self.app.on_mode_change()
        with patch('app.validate_icons', return_value=('c1005',)):
            self.app.begin()
        self.assertIsNone(self.app.worker)
        self.assertIn('Missing icon', self.app.status_message)

        # Retranslate and theme switch in Players mode.
        self.app.set_language('vi')
        self.assertEqual(self.app.filter_min_label.cget('text'), 'Khớp ít nhất: 2')
        self.assertEqual(self.app.clear_filter_btn.cget('text'), 'Xoá hết')
        self.assertEqual(str(self.app.clear_filter_btn.cget('state')), 'normal')
        self.app.set_theme('dark')
        self.app.root.update_idletasks()
        self.assertLessEqual(self.app.root.winfo_reqheight(), TOOL_SIZE[1] - 4)

        # Clear all empties heroes, resets slider to 1, and disables the button.
        self.app.clear_filter_heroes()
        self.assertEqual(self.app.filter_heroes, [])
        self.assertEqual(self.app.filter_min.get(), 1)
        self.assertEqual(str(self.app.clear_filter_btn.cget('state')), 'disabled')

    def test_begin_stops_when_steam_needs_admin_and_user_declines(self):
        self.app.emu.source_var.set('steam')
        self.app.steam_window.alive = lambda: True
        self.app.steam_window.needs_admin = lambda: True
        with patch('app.messagebox.askyesno', return_value=False) as ask:
            self.app.begin()
        ask.assert_called_once()
        self.assertIsNone(self.app.worker)
        self.assertIn('administrator', self.app.status_message.lower())

    def test_begin_is_refused_while_another_tool_taps(self):
        with patch.object(self.app, 'check_admin', return_value=True), patch.object(self.app, 'work') as work:
            with TapRight():
                self.app.begin()
            self.assertIsNone(self.app.worker)
            self.assertEqual(self.app.status_message, 'Another tool is running.')
            self.app.begin()
            self.app.worker.join()
        work.assert_called_once()
        self.app.worker = None

    def test_hero_picker_filter_btn_square_and_card_muted_bg(self):
        import tkinter.ttk as ttk
        from hero_grid import HeroPickerDialog
        style = ttk.Style(self.app.root)
        for theme in ('light', 'dark'):
            self.app.set_theme(theme)
            self.assertEqual(style.lookup('CardMuted.TLabel', 'background'), self.app.palette()['card'])
        heroes = [('c1001', 'Ras'), ('c1002', 'Mercedes')]
        info = {'c1001': {'element': 'fire', 'role': 'knight', 'stars': 3},
                'c1002': {'element': 'fire', 'role': 'mage', 'stars': 4}}
        dlg = HeroPickerDialog(self.app.root, self.app.hero_pictures, self.app.skin.px, self.app.palette(),
                               'Pick hero', heroes, info, lambda _c: None, dark=True)
        try:
            g = dlg.grid_
            dlg.update_idletasks()
            self.assertEqual(int(g.filter_btn.cget('width')), int(g.filter_btn.cget('height')))
            self.assertEqual(g.entry.winfo_reqheight(), int(g.filter_btn.cget('height')))
            g.toggle('element', 'fire')
            self.assertEqual(g.found.cget('text'), '2 found')
        finally:
            dlg.destroy()

    def test_progress_bar_alignment_and_updates(self):
        a = self.app
        self.assertEqual(str(a.progress.cget('style')), 'Run.Horizontal.TProgressbar')
        a.root.update_idletasks()
        self.assertLess(a.progress.winfo_rooty(), a.status.winfo_rooty())
        self.assertLess(a.status.winfo_rooty(), a.right_body.winfo_rooty())
        a.battles.set('10')
        a.minutes.set('')
        a.losses.set('')
        a.state = 'running'
        a.totals = {'battles': 4, 'wins': 3, 'losses': 1}
        a.elapsed = 0.0
        a.update_progress()
        self.assertAlmostEqual(float(a.progress['value']), 0.4)
        a.minutes.set('1')
        a.elapsed = 45.0
        a.update_progress()
        self.assertAlmostEqual(float(a.progress['value']), 0.75)
        a.mode.set('battle')
        a.losses.set('2')
        a.totals['losses'] = 2
        a.update_progress()
        self.assertAlmostEqual(float(a.progress['value']), 1.0)
        a.state = 'idle'
        a.update_progress()
        self.assertAlmostEqual(float(a.progress['value']), 0.0)


