import ast
import sys
from pathlib import Path
from queue import Empty, Queue
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, Mock, call


APP = Path(__file__).absolute().parents[1] / 'app.py'
sys.path.insert(0, str(APP.parents[1] / 'shared'))
import history_ui  # noqa: E402

HUB_PENDING = object()
CONTRACT_KEYS = ('wip_label', 'route_scope', 'log_set_team', 'log_skip_tutorial', 'log_talk_npc', 'log_route_step',
                 'err_route_unexpected', 'log_leave_paid', 'done_lost_left', 'done_lost_twice', 'err_emu_unsupported')


SHIPPED = [*(APP.with_name(name) for name in ('app.py', 'laby.py', 'explore_bot.py', 'routes.py', 'build_assets.py')),
           *(APP.parents[1] / 'shared' / name for name in ('emu_source.py', 'run_waits.py'))]


def shared_emu_keys():
    path = APP.parents[1] / 'shared' / 'emu_source.py'
    tree = ast.parse(path.read_text(encoding='utf-8-sig'))
    texts = next(node.value for node in tree.body if isinstance(node, ast.Assign)
                 and any(isinstance(key, ast.Name) and key.id == 'TEXTS' for key in node.targets))
    return [key.value for key in texts.keys]


def app_tree():
    return ast.parse(APP.read_text(encoding='utf-8-sig'), filename=str(APP))


def app_method(name):
    cls = next(node for node in app_tree().body if isinstance(node, ast.ClassDef) and node.name == 'App')
    return next(node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == name)


def own_strings():
    """STRINGS of i18n.py without the `**` entries, so no shared or Tk import runs here."""
    locale = ast.parse(APP.with_name('i18n.py').read_text(encoding='utf-8-sig'))
    strings = next(node.value for node in locale.body if isinstance(node, ast.Assign)
                   and any(isinstance(key, ast.Name) and key.id == 'STRINGS' for key in node.targets))
    spreads = [ast.unparse(value) for key, value in zip(strings.keys, strings.values) if key is None]
    return ast.literal_eval(ast.Dict(keys=[k for k in strings.keys if k is not None],
                                     values=[v for k, v in zip(strings.keys, strings.values) if k is not None])), spreads


def load_controller(*methods, **bindings):
    module = app_tree()
    cls = next(x for x in module.body if isinstance(x, ast.ClassDef) and x.name == 'App')
    scope = {}
    node = next(x for x in module.body if isinstance(x, ast.Assign)
                and any(isinstance(t, ast.Name) and t.id == 'BUSY' for t in x.targets))
    scope['BUSY'] = ast.literal_eval(node.value)
    scope.update(HUB_PENDING=HUB_PENDING, BTN_GAP=8, FIELD_GAP=4, t=lambda key, **_: key,
                 queue=SimpleNamespace(Empty=Empty), needs_resize=Mock(return_value=False),
                 messagebox=SimpleNamespace(showerror=Mock()), device_text=lambda serial: '<device>')
    scope.update(bindings)
    for name in methods:
        fn = next(x for x in cls.body if isinstance(x, ast.FunctionDef) and x.name == name)
        exec(compile(ast.Module(body=[fn], type_ignores=[]), str(APP), 'exec'), scope)
    return type('HeadlessController', (), {**{name: scope[name] for name in methods}, 'skin': SimpleNamespace(px=lambda n: n)})()


class Button:
    def __init__(self):
        self.visible = False
        self.options = {'state': 'normal', 'text': ''}

    def config(self, **options):
        self.options.update(options)

    configure = config

    def cget(self, option):
        return self.options[option]

    def show(self, **_):
        self.visible = True

    def hide(self):
        self.visible = False

    grid = pack = show
    grid_remove = grid_forget = pack_forget = hide

    def winfo_manager(self):
        return 'fake' if self.visible else ''


def control(*methods):
    ui = load_controller(*methods)
    ui.state = 'idle'
    ui.closing = False
    ui.bot = ui.rec = ui.hub = ui.tracker = None
    ui._lockable = []
    ui._action_state = None
    ui.window_status = ('ready', (1280, 720))
    ui.cfg = SimpleNamespace()
    ui.emu = Mock(searching=False, window_found=True, window_size=(1280, 720))
    ui.emulator_mode = lambda: False
    ui.palette = lambda: {'warn': 'warn', 'bad': 'bad', 'ok': 'ok'}
    if 'update_camp_row' not in methods:
        ui.update_camp_row = Mock()
    ui.render = Mock()
    ui.root = SimpleNamespace(after=Mock())
    ui.msgs = Queue()
    for key in ('find_btn', 'start_btn', 'pause_btn', 'stop_btn', 'action_reason', 'win_label'):
        setattr(ui, key, Button())
    return ui


class HotkeyTests(unittest.TestCase):
    def test_stop_key_choice_always_ends_with_one_registered_key(self):
        taken, live = {'f8'}, []

        class HotkeyTaken(OSError):
            pass

        def register(name, _callback):
            if name in taken or name in live:
                raise HotkeyTaken('taken')
            live.append(name)
            return SimpleNamespace(remove=lambda: live.remove(name))
        watches = []
        ui = load_controller('setup_hotkey', 'stop_text', 'capture_hotkey', 'end_hotkey_capture', 'pick_hotkey',
                             Hotkey=register, HotkeyTaken=HotkeyTaken, hotkey_ok=lambda name: True, hotkey_text=str.upper,
                             t=lambda text_key, **_: text_key,
                             MissedKeyWatch=lambda _widget, on_missed: watches.append(Mock(pick=on_missed)) or watches[-1])
        ui.cfg = SimpleNamespace(stop_hotkey='f10')
        ui.hotkey_handle = ui.missed_key_watch = ui.tracker = None
        ui.capturing_hotkey = False
        ui.hotkey_btn, ui.stop_btn = Mock(), Mock()
        ui.msgs, ui.save_settings, ui.write = Queue(), Mock(), Mock()
        for name, key, expected_log in (
            ('same key, not registered yet', 'f10', 'hotkey_set'),
            ('same key, already registered', 'f10', None),
            ('key of another program', 'f8', 'err_hotkey'),
        ):
            with self.subTest(name):
                ui.write.reset_mock()
                ui.capture_hotkey()
                watches[-1].pick(key)
                self.assertFalse(ui.capturing_hotkey)
                watches[-1].stop.assert_called_once_with()
                self.assertEqual((live, ui.cfg.stop_hotkey), (['f10'], 'f10'))
                self.assertEqual([c.args[0] for c in ui.write.call_args_list], [expected_log] if expected_log else [])


class ActionStateTests(unittest.TestCase):
    def test_find_does_not_touch_window_while_busy_or_closing(self):
        ui = control('find_window', 'find_game')
        for state, closing in (('running', False), ('recording', False), ('stopping', False), ('idle', True)):
            with self.subTest(state=state, closing=closing):
                ui.state, ui.closing = state, closing
                self.assertFalse(ui.find_window())
                ui.find_game()
                self.assertEqual(ui.emu.mock_calls, [])

    def test_find_waits_for_hub_then_asks_the_game_source(self):
        ui = control('find_window', 'find_game', 'paint_window_status')
        ui.hub = SimpleNamespace(blocked=HUB_PENDING)
        self.assertFalse(ui.find_window())
        ui.find_game()
        self.assertEqual(ui.emu.mock_calls, [])
        self.assertEqual(ui.win_label.cget('text'), 'err_wait_hub')
        ui.hub.blocked = None
        ui.emu.find_window.return_value = True
        self.assertTrue(ui.find_window())
        ui.emu.find_window.assert_called_once_with()
        ui.find_game()
        ui.emu.find_game.assert_called_once_with(then=ui.render)

    def test_steam_status_after_search(self):
        ui = control('show_steam_status', 'paint_window_status')
        ui.window = Mock()
        ui.window.minimized.return_value = False
        for found, size, resize, status, text in (
            (True, (1280, 720), False, 'ready', 'win_found'),
            (True, (1000, 720), True, 'resize', 'win_found'),
            (False, None, False, 'missing', 'win_missing'),
        ):
            with self.subTest(status=status):
                ui.emu.window_found = found
                ui.window.client_size.return_value = size
                with unittest.mock.patch.dict(ui.show_steam_status.__globals__,
                                              needs_resize=Mock(return_value=resize)):
                    ui.show_steam_status()
                self.assertEqual(ui.window_status, (status, size))
                self.assertEqual(ui.win_label.cget('text'), text)

    def test_emulator_status_leaves_painting_to_emulator_source(self):
        ui = control('emulator_status', 'paint_window_status')
        ui.emulator_mode = lambda: True
        for searching, found, expected in ((False, True, ('ready', (1280, 720))), (True, True, ('missing', None)),
                                           (False, False, ('missing', None))):
            with self.subTest(searching=searching, found=found):
                ui.emu.searching, ui.emu.window_found = searching, found
                self.assertEqual(ui.emulator_status(), expected)
        ui.paint_window_status()
        ui.emu.show_emulator_status.assert_called_once_with()
        self.assertEqual(ui.win_label.cget('text'), '')

    def test_primary_action_visibility(self):
        ui = control('show_actions')
        for state, recording, expected in (
            ('idle', False, {'start_btn'}),
            ('done', False, {'start_btn'}),
            ('running', False, {'pause_btn', 'stop_btn'}),
            ('recording', True, {'stop_btn'}),
            ('stopping', True, {'stop_btn'}),
        ):
            with self.subTest(state=state, recording=recording):
                ui.state = state
                ui.rec = object() if recording else None
                ui.show_actions()
                visible = {key for key in ('start_btn', 'pause_btn', 'stop_btn')
                           if getattr(ui, key).visible}
                self.assertEqual(visible, expected)

    def test_buttons_reflect_game_and_hub_readiness(self):
        ui = control('action_status', 'update_actions')
        ui.hub = SimpleNamespace(blocked=None)
        for status, blocked, start_state, find_state, reason in (
            ('ready', None, 'normal', 'normal', 'hint_open_labyrinth'),
            ('missing', None, 'disabled', 'normal', ''),
            ('resize', None, 'normal', 'normal', 'reason_size'),
            ('ready', HUB_PENDING, 'disabled', 'disabled', 'reason_hub_pending'),
            ('ready', 'Secret Shop', 'disabled', 'normal', 'reason_hub_busy'),
        ):
            with self.subTest(status=status, blocked=blocked):
                ui.window_status = (status, None)
                ui.hub.blocked = blocked
                ui.update_actions()
                self.assertEqual(ui.start_btn.cget('state'), start_state)
                self.assertEqual(ui.find_btn.cget('state'), find_state)
                self.assertEqual(ui.action_reason.cget('text'), reason)

    def test_busy_controls_lock_find_and_gate_pause_and_stop(self):
        ui = control('action_status', 'update_actions')
        for state, pause_state, stop_state in (
            ('running', 'normal', 'normal'),
            ('recording', 'disabled', 'normal'),
            ('stopping', 'disabled', 'disabled'),
        ):
            with self.subTest(state=state):
                ui.state = state
                ui.update_actions()
                for btn in (ui.start_btn, ui.find_btn):
                    self.assertEqual(btn.cget('state'), 'disabled')
                self.assertEqual(ui.pause_btn.cget('state'), pause_state)
                self.assertEqual(ui.stop_btn.cget('state'), stop_state)


    def test_game_size_row_is_gone_and_start_resizes_by_itself(self):
        src = APP.read_text(encoding='utf-8')
        for gone in ('apply_btn', 'apply_tip', 'apply_window_size', 'btn_set_size', 'tip_set_size', 'size_applied'):
            self.assertNotIn(gone, src)
        texts = APP.with_name('i18n.py').read_text(encoding='utf-8')
        for key in ('btn_set_size', 'tip_set_size', 'size_applied'):
            self.assertNotIn(key, texts)
        for gone in ('size_box', 'on_size_selected', 'WINDOW_SIZES', 'size_label', 'window_size'):
            self.assertNotIn(gone, src.replace('self.emu.window_size', ''))
        self.assertNotIn("'size_label'", texts)
        self.assertIn('ensure_game_size', src)
        self.assertIn('auto_size', src)

    def test_old_settings_with_window_size_still_load(self):
        laby_src = APP.with_name('laby.py').read_text(encoding='utf-8')
        self.assertNotIn('window_size', laby_src)
        self.assertNotIn('WINDOW_SIZES', laby_src)

    def test_ensure_game_size_uses_auto_size(self):
        import steam_window as steam
        for client, expected in (((800, 600), (960, 540)), ((1500, 900), (1488, 837))):
            with self.subTest(client=client):
                ui = load_controller('ensure_game_size', auto_size=steam.auto_size, MIN_SHARP_W=960, MIN_CONTENT_W=720,
                                     needs_resize=steam.needs_resize)
                ui.window = Mock()
                ui.window.minimized.return_value = False
                ui.window.client_size.side_effect = [client, expected]
                ui.window.set_client_size.return_value = None
                ui.find_window = Mock()
                ui.write = Mock()
                self.assertTrue(ui.ensure_game_size())
                ui.window.set_client_size.assert_called_once_with(*expected, shrink=True)

    def test_launch_checks_automatic_game_size_before_starting_bot(self):
        ui = control('start', 'ready_window')
        ui.hub_allows_game_action = Mock(return_value=True)
        ui.save_settings = Mock(return_value=True)
        ui.find_window = Mock(return_value=True)
        ui.check_admin = Mock(return_value=True)
        ui.ensure_game_size = Mock(return_value=False)
        ui.start()
        ui.check_admin.assert_called_once_with()
        ui.ensure_game_size.assert_called_once_with()
        ui.emu.ready_emulator.assert_not_called()
        self.assertIsNone(ui.bot)

    def test_start_is_refused_while_another_tool_taps(self):
        for free in (True, False):
            right = MagicMock()
            right.__enter__.return_value = right
            right.__bool__.return_value = free
            ui = load_controller('start', TapRight=lambda: right)
            ui.closing, ui.state = False, 'idle'
            ui.hub_allows_game_action = ui.save_settings = ui.ready_window = Mock(return_value=True)
            ui.begin_run, ui.show_other_tool = Mock(), Mock()
            ui.start()
            self.assertEqual(ui.begin_run.call_args_list, [call(right)] if free else [])
            self.assertEqual(ui.show_other_tool.call_count, int(not free))

    def test_set_client_size_handles_pywintypes_error(self):
        import pywintypes
        from unittest.mock import patch
        if str(APP.parent) not in sys.path:
            sys.path.insert(0, str(APP.parent))
        import laby
        win = laby.GameWindow()
        win.hwnd = 1
        win.minimized = lambda: False
        with patch.object(laby.win32gui, 'GetWindowLong', return_value=laby.win32con.WS_CAPTION), \
             patch.object(laby.win32gui, 'GetWindowRect', return_value=(0, 0, 1000, 600)), \
             patch.object(laby.win32gui, 'GetClientRect', return_value=(0, 0, 960, 540)), \
             patch.object(laby.win32api, 'MonitorFromWindow', return_value=1), \
             patch.object(laby.win32api, 'GetMonitorInfo', return_value={'Work': (0, 0, 1920, 1080)}), \
             patch.object(laby.win32gui, 'SetWindowPos',
                          side_effect=pywintypes.error(5, 'SetWindowPos', 'Access is denied.')):
            self.assertEqual(win.set_client_size(1280, 720), 'err_need_admin')
        with patch.object(laby.win32gui, 'GetWindowLong', return_value=laby.win32con.WS_CAPTION), \
             patch.object(laby.win32gui, 'GetWindowRect', return_value=(0, 0, 1000, 600)), \
             patch.object(laby.win32gui, 'GetClientRect', return_value=(0, 0, 960, 540)), \
             patch.object(laby.win32api, 'MonitorFromWindow', return_value=1), \
             patch.object(laby.win32api, 'GetMonitorInfo', return_value={'Work': (0, 0, 1920, 1080)}), \
             patch.object(laby.win32gui, 'SetWindowPos',
                          side_effect=pywintypes.error(1400, 'SetWindowPos', 'Invalid window handle.')):
            self.assertEqual(win.set_client_size(1280, 720), 'size_fail_other')
        empty = laby.GameWindow()
        self.assertEqual(empty.client_size(), (0, 0))
        self.assertEqual(empty.content_width(), 0)

    def test_ensure_game_size_stops_on_admin_error(self):
        import steam_window as steam
        box = SimpleNamespace(showerror=Mock())
        ui = load_controller('ensure_game_size', auto_size=steam.auto_size, MIN_SHARP_W=960, MIN_CONTENT_W=720,
                             needs_resize=steam.needs_resize, messagebox=box)
        ui.root = object()
        ui.window = Mock()
        ui.window.minimized.return_value = False
        ui.window.client_size.side_effect = [(800, 600), (800, 600)]
        ui.window.set_client_size.return_value = 'err_need_admin'
        ui.window.content_width.return_value = 960
        ui.find_window = Mock()
        ui.write = Mock()
        self.assertFalse(ui.ensure_game_size())
        box.showerror.assert_called_once()
        self.assertEqual(box.showerror.call_args.args[1], 'err_need_admin')

    def test_emulator_launch_refuses_while_the_bot_has_no_emulator_window(self):
        box = SimpleNamespace(showerror=Mock())
        ui = load_controller('ready_window', messagebox=box, laby=SimpleNamespace())
        ui.root = object()
        ui.find_window = Mock(return_value=True)
        ui.emulator_mode = lambda: True
        ui.emu = Mock()
        self.assertFalse(ui.ready_window())
        self.assertEqual(box.showerror.call_args.args[1], 'err_emu_unsupported')
        ui.emu.ready_emulator.assert_not_called()

    def test_emulator_launch_checks_the_emulator_not_the_steam_size(self):
        ui = control('start', 'ready_window')
        ui.start.__globals__['laby'] = SimpleNamespace(EmuWindow=object)
        ui.emulator_mode = lambda: True
        ui.hub_allows_game_action = Mock(return_value=True)
        ui.save_settings = Mock(return_value=True)
        ui.find_window = Mock(return_value=True)
        ui.ensure_game_size = Mock(side_effect=AssertionError('Steam resize on the emulator path'))
        ui.emu.ready_emulator.return_value = False
        ui.start()
        ui.emu.ready_emulator.assert_called_once_with()
        self.assertIsNone(ui.bot)

    def test_launch_without_game_names_the_source_error(self):
        box = SimpleNamespace(showerror=Mock())
        ui = load_controller('ready_window', messagebox=box)
        ui.root = object()
        ui.find_window = Mock(return_value=False)
        ui.emu = Mock()
        ui.emu.not_found_error_key.return_value = 'err_emu_adb_off'
        self.assertFalse(ui.ready_window())
        self.assertEqual(box.showerror.call_args.args[1], 'err_emu_adb_off')



    def test_camp_threshold_keeps_value_and_is_enabled_only_when_idle_and_on(self):
        ui = control('update_camp_row')
        ui.camp_var = Mock()
        ui.camp_entry = Button()
        ui.camp_morale_var = Mock()
        for state, camp, expected in (
            ('idle', False, 'disabled'), ('idle', True, 'normal'), ('done', True, 'normal'),
            ('running', True, 'disabled'), ('recording', True, 'disabled'), ('stopping', True, 'disabled'),
            ('idle', True, 'normal'),
        ):
            with self.subTest(state=state, camp=camp):
                ui.state = state
                ui.camp_var.get.return_value = camp
                ui.update_camp_row()
                self.assertEqual(ui.camp_entry.cget('state'), expected)
        ui.camp_morale_var.set.assert_not_called()

    def test_camp_toggle_is_single_label_beside_signed_threshold(self):
        def make_frame(parent, **_):
            widget = Mock()
            widget.parent = parent
            widget.grid_size.return_value = (0, 0)
            return widget

        label = Mock()
        timeout, morale = Mock(), Mock()
        entry = Mock(side_effect=(timeout, morale))
        stringvar = Mock()
        ui = load_controller('build_camp_row', 'number_row', ttk=SimpleNamespace(Frame=make_frame, Label=label, Entry=entry),
                             tk=SimpleNamespace(StringVar=stringvar))
        ui.cfg = SimpleNamespace(camp_morale=-12, battle_timeout_min=10)
        ui._lockable = []
        ui._tr = Mock(side_effect=lambda widget, _: widget)
        ui.add_switch = Mock()
        ui.update_camp_row = Mock()
        grid = Mock()
        grid.grid_size.return_value = (0, 0)

        app = ast.parse(APP.read_text(encoding='utf-8-sig'), filename=str(APP))
        cls = next(node for node in app.body if isinstance(node, ast.ClassDef) and node.name == 'App')
        init = next(node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == '__init__')
        timeout_call = next(node for node in init.body if isinstance(node, ast.Assign)
                            and any(ast.unparse(target) == '(self.timeout_var, self.timeout_entry)' for target in node.targets))
        camp_call = next(node for node in init.body if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call)
                         and ast.unparse(node.value.func) == 'self.build_camp_row')
        exec(compile(ast.Module(body=[timeout_call, camp_call], type_ignores=[]), str(APP), 'exec'),
             dict(self=ui, grid=grid))

        toggle_frame, text_key, attr = ui.add_switch.call_args.args[:3]
        self.assertIs(toggle_frame.parent, grid)
        self.assertEqual((text_key, attr), ('opt_camp', 'camp'))
        self.assertEqual((toggle_frame.grid.call_args.kwargs['row'], toggle_frame.grid.call_args.kwargs['column']), (1, 0))
        for index, widget in enumerate((timeout, morale)):
            args, options = entry.call_args_list[index]
            self.assertIs(args[0], grid)
            self.assertEqual(options['width'], 7)
            placement = widget.grid.call_args.kwargs
            self.assertEqual((placement['row'], placement['column'], placement['sticky']), (index, 1, 'e'))
        label.assert_called_once()
        ui._tr.assert_called_once_with(label.return_value, 'lbl_timeout')
        self.assertEqual([args.kwargs['value'] for args in stringvar.call_args_list], ['10', '-12'])
        caption = own_strings()[0][text_key]
        self.assertEqual(caption['en'], 'Camp once when Morale \u2264')
        self.assertEqual(caption['vi'], 'C\u1eafm tr\u1ea1i m\u1ed9t l\u1ea7n khi Morale \u2264')

    def test_ready_game_allows_start_and_resize(self):
        ui = control('action_status', 'update_actions')
        ui.update_actions()
        self.assertEqual(ui.start_btn.cget('state'), 'normal')


class FirstReleaseCardTests(unittest.TestCase):
    def test_explore_card_shows_fixed_route_and_passive_status_label(self):
        init = app_method('__init__')
        source = ast.unparse(init)
        for gone in ('Combobox(sec', 'labyrinth_box', 'guide_check', 'opt_follow_guide', 'build_labyrinth_choice',
                     'build_guide_choice'):
            self.assertNotIn(gone, source)
        calls = {ast.literal_eval(node.args[1]): ast.unparse(node.args[0]) for node in ast.walk(init)
                 if isinstance(node, ast.Call) and ast.unparse(node.func) == 'self._tr' and len(node.args) > 1
                 and isinstance(node.args[1], ast.Constant)}
        self.assertEqual(calls['wip_label'], "ttk.Label(head, style='Wip.TLabel')")
        self.assertTrue(calls['route_scope'].startswith('ttk.Label(sec, '))
        self.assertIn("s.configure('Wip.TLabel'", ast.unparse(app_method('apply_theme')))

    def test_game_card_uses_emulator_source_and_steam_advanced_has_no_size_row(self):
        source = ast.unparse(app_method('__init__'))
        self.assertIn('self.emu = EmulatorSource(', source)
        self.assertIn('adb_cls=emu_window_class', source)
        self.assertIn('self.emu.build_game_card(sec, status_header=head)', source)
        self.assertIn('self.steam_adv, self.emu_adv, self.emu_restore = self.emu.build_adv_frames(adv)', source)
        self.assertIn('self.advanced = CollapsibleSection(', source)
        self.assertIn('self.options_help_btn = self.help_button(', source)
        self.assertIn("self.add_check(self.steam_adv, 'auto_restore', 'auto_restore')", source)
        self.assertIn('self.hotkey_btn = ttk.Button(', source)
        self.assertNotIn('ttk.Frame(self.steam_adv', source)
        self.assertNotIn('ttk.Combobox(self.steam_adv', source)

    def test_emulator_class_falls_back_while_laby_has_none(self):
        module = app_tree()
        fn = next(node for node in module.body if isinstance(node, ast.FunctionDef) and node.name == 'emu_window_class')
        base, own = object(), object()
        for laby, expected in ((SimpleNamespace(), base), (SimpleNamespace(EmuWindow=own), own)):
            scope = dict(laby=laby, BaseEmuWindow=base)
            exec(compile(ast.Module(body=[fn], type_ignores=[]), str(APP), 'exec'), scope)
            self.assertIs(scope['emu_window_class'](), expected)

    def test_report_details_hide_the_device_serial(self):
        ui = control('report_details')
        ui.emulator_mode = lambda: True
        ui.emu.emu_window = SimpleNamespace(emulator='BlueStacks', serial='R5CT123')
        ui.emu.hide_devices = lambda text: text.replace('R5CT123', '<device>')
        lines = dict(ui.report_details())
        self.assertEqual(lines['Game client'], 'Epic Seven (emulator: BlueStacks, <device>)')
        self.assertNotIn('R5CT123', str(lines))

    def test_i18n_has_contract_keys_and_shared_emulator_texts(self):
        import string
        strings, spreads = own_strings()
        self.assertEqual(spreads, ['EMU_TEXTS', 'HISTORY_TEXTS'])
        for key in CONTRACT_KEYS:
            with self.subTest(key=key):
                self.assertEqual(set(strings[key]), {'en', 'vi'})
        for key, text in strings.items():
            fields = [{name for _, name, _, _ in string.Formatter().parse(text[lang]) if name} for lang in ('en', 'vi')]
            self.assertEqual(fields[0], fields[1], key)
        for key, fields in (('log_route_step', {'n', 'total', 'dir'}), ('err_route_unexpected', {'dirs', 'expected'})):
            self.assertEqual({name for _, name, _, _ in string.Formatter().parse(strings[key]['en']) if name}, fields)

    def test_every_constant_key_used_by_the_ui_exists(self):
        strings, _ = own_strings()
        emu_keys = set(shared_emu_keys()) | set(history_ui.TEXTS)
        used = set()
        for path in SHIPPED:
            for node in ast.walk(ast.parse(path.read_text(encoding='utf-8-sig'))):
                if isinstance(node, ast.Call) and ast.unparse(node.func) in ('t', 'self.t', 'self._tr'):
                    arg = node.args[1 if ast.unparse(node.func) == 'self._tr' else 0] if node.args else None
                    for value in ((arg.body, arg.orelse) if isinstance(arg, ast.IfExp) else (arg,)):
                        if isinstance(value, ast.Constant) and isinstance(value.value, str):
                            used.add(value.value)
        self.assertEqual(sorted(used - set(strings) - emu_keys), [])

    def test_no_unused_key(self):
        strings, _ = own_strings()
        names = set()
        for path in SHIPPED:
            names |= {node.value for node in ast.walk(ast.parse(path.read_text(encoding='utf-8-sig')))
                      if isinstance(node, ast.Constant) and isinstance(node.value, str)}
        unused = [key for key in strings if key not in names and not key.startswith(('st_', 'out_', 'card_'))]
        self.assertEqual(unused, [])

    def test_record_is_developer_cli_only(self):
        app = ast.parse(APP.read_text(encoding='utf-8-sig'), filename=str(APP))
        self.assertFalse(any(isinstance(node, ast.Attribute) and node.attr in ('rec_btn', 'record')
                             for node in ast.walk(app)), 'Normal Windows app must not expose a Record action')
        self.assertFalse(any(isinstance(node, ast.Constant) and node.value == 'btn_record'
                             for node in ast.walk(app)))
        path = APP.with_name('laby.py')
        runtime = ast.parse(path.read_text(encoding='utf-8-sig'), filename=str(path))
        main = next(node for node in runtime.body if isinstance(node, ast.If)
                    and ast.unparse(node.test) == "__name__ == '__main__'")
        branch = next(node for node in main.body if isinstance(node, ast.If)
                      and ast.unparse(node.test) == "'--record' in sys.argv")
        game = Mock()
        game.find.return_value = True
        recorder = Mock()
        mkdir = Mock()
        scope = dict(sys=SimpleNamespace(argv=[str(path), '--record'], exit=Mock()),
                     os=SimpleNamespace(makedirs=mkdir), LOGS='fake-local-logs',
                     GameWindow=Mock(return_value=game), Recorder=recorder)
        exec(compile(ast.Module(body=[branch], type_ignores=[]), str(path), 'exec'), scope)
        mkdir.assert_called_once_with('fake-local-logs', exist_ok=True)
        game.find.assert_called_once_with()
        self.assertIs(recorder.call_args.args[0], game)
        recorder.return_value._run.assert_called_once_with()
        scope['sys'].exit.assert_not_called()

    def test_record_stop_finishes_recorder_without_replaying_prior_run(self):
        ui = control('pump', 'stop')
        ui.set_state = lambda state: setattr(ui, 'state', state)
        ui.finish = Mock(side_effect=AssertionError('completed bot result repeated while stopping Recorder'))
        ui.state = 'recording'
        ui.bot = SimpleNamespace(thread=SimpleNamespace(is_alive=lambda: False), stop=Mock(),
                                 outcome='done')
        rec = SimpleNamespace(thread=SimpleNamespace(is_alive=lambda: False), stop=Mock())
        ui.rec = rec
        ui.stop()
        rec.stop.assert_called_once_with()
        ui.bot.stop.assert_not_called()
        self.assertEqual(ui.state, 'stopping')
        ui.pump()
        self.assertIsNone(ui.rec)
        self.assertEqual(ui.state, 'idle')
        ui.finish.assert_not_called()


class LogAndHistoryTests(unittest.TestCase):
    def test_log_toolbar_wires_both_actions_in_order(self):
        app = ast.parse(APP.read_text(encoding='utf-8-sig'), filename=str(APP))
        cls = next(node for node in app.body if isinstance(node, ast.ClassDef) and node.name == 'App')
        init = next(node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == '__init__')
        commands = [ast.unparse(arg.value) for node in ast.walk(init)
                    if isinstance(node, ast.Call) and ast.unparse(node.func) == 'ttk.Button'
                    for arg in node.keywords if arg.arg == 'command'
                    and ast.unparse(arg.value) in ('self.copy_log', 'self.clear_log')]
        self.assertEqual(commands, ['self.clear_log', 'self.copy_log'])

    def test_empty_log_keeps_clipboard_and_feedback_untouched(self):
        ui = load_controller('copy_log', 'clear_copied_feedback', open=Mock(side_effect=AssertionError('No log file reads here')))
        ui.root = Mock()
        ui.log_view = Mock(**{'text.return_value': ''})
        ui.log_copied_label = Mock()
        ui._copied_job = None
        ui.copy_log()
        self.assertEqual(ui.root.mock_calls, [])
        self.assertEqual(ui.log_copied_label.mock_calls, [])

    def test_copy_uses_displayed_text_and_restarts_confirmation_timer(self):
        ui = load_controller('copy_log', 'clear_copied_feedback', open=Mock(side_effect=AssertionError('No log file reads here')))
        ui.root = Mock()
        ui.root.after.side_effect = ('first', 'second')
        ui.log_view = Mock(**{'text.side_effect': ('first visible line\nsecond line', 'latest line')})
        ui.log_copied_label = Mock()
        ui._copied_job = None
        ui.copy_log()
        ui.copy_log()
        self.assertEqual(ui.root.clipboard_clear.call_count, 2)
        self.assertEqual(ui.root.clipboard_append.call_args_list, [
            call('first visible line\nsecond line'), call('latest line'),
        ])
        self.assertEqual(ui.log_copied_label.config.call_args_list,
                         [call(text='log_copied'), call(text='log_copied')])
        ui.root.after_cancel.assert_called_once_with('first')
        interval, callback = ui.root.after.call_args.args
        self.assertEqual(interval, 2000)
        callback()
        ui.log_copied_label.config.assert_called_with(text='')
        self.assertIsNone(ui._copied_job)

    def test_clear_erases_display_only_and_preserves_history(self):
        disk = Mock(side_effect=AssertionError('No log file or history writes here'))
        os_stub = Mock()
        ui = load_controller('clear_log', open=disk, os=os_stub, read_history=disk)
        ui.root = Mock()
        ui.log_view = Mock()
        ui.log_copied_label = Mock()
        ui.history = Mock()
        ui.history_reasons = {'row': 'saved run'}
        ui._showing_hint = True
        ui._copied_job = None
        ui.clear_log()
        self.assertEqual(ui.log_view.mock_calls, [call.clear()])
        self.assertEqual(ui.history.mock_calls, [])
        self.assertEqual(ui.history_reasons, {'row': 'saved run'})
        disk.assert_not_called()
        self.assertEqual(os_stub.mock_calls, [])

    def test_history_centers_empty_message_restores_totals_and_reads_once(self):
        rows = [{'started': f'#{i}', 'battles': '2', 'result': f'run {i}'} for i in range(201)]
        history_read = Mock(side_effect=([], rows))

        def translate(key, **kw):
            return f"{kw['runs']} runs: {kw['battles']} battles" if key == 'hist_totals' else key

        ui = load_controller('load_history', 'show_history_reason', 'history_busy',
                             read_history=history_read, t=translate, BUSY=('running', 'recording', 'stopping'),
                             history_ui=history_ui, grouped=lambda text: f'<{text}>')
        ui.state = 'idle'
        ui.history = Mock()
        ui.history.get_children.return_value = ()
        ui.history.selection.return_value = ()
        ui.history.insert.side_effect = lambda _parent, _end, values: values[0]
        ui.history_totals = Mock()
        ui.history_empty = Mock()
        ui.history_scroll = Mock()
        ui.history_reason = Mock()
        ui.hist_report_btn = Mock()
        ui.hist_report_tip = Mock()
        ui.hist_delete_btn = Mock()
        ui.hist_delete_all_btn = Mock()
        ui.hist_tips = (Mock(), Mock())
        ui.undo_btn = Mock()
        ui.undo_btn.winfo_manager.return_value = ''
        ui.history_note = None
        ui.history_undo = None
        ui.history_marked = set()
        ui.history_rows = {}
        ui.history_total_runs = 0
        ui.load_history()
        history_read.assert_called_once_with(limit=None)
        ui.history_empty.place.assert_called_once_with(in_=ui.history, relx=.5, rely=.5, anchor='center')
        ui.history_totals.pack_forget.assert_called_once_with()
        ui.history_reason.config.assert_called_with(text='')
        ui.history.insert.assert_not_called()
        ui.hist_delete_all_btn.state.assert_called_with(['disabled'])

        ui.load_history()
        self.assertEqual(history_read.call_args_list, [call(limit=None), call(limit=None)])
        ui.history_empty.place_forget.assert_called_once_with()
        ui.history_totals.pack.assert_called_once_with(side='top', fill='x', before=ui.history_scroll)
        ui.history_totals.config.assert_called_with(text='201 runs: 402 battles')
        self.assertEqual(ui.history.insert.call_count, 200)
        self.assertIn('<2>', ui.history.insert.call_args.kwargs['values'])
        self.assertEqual(ui.history_reasons.get('#199'), 'run 199')
        self.assertNotIn('#200', ui.history_reasons)
        self.assertEqual(ui.history_total_runs, 201)
        ui.history_reason.config.assert_called_with(text='hist_pick')
        ui.hist_report_btn.state.assert_called_with(['disabled'])
        ui.hist_delete_btn.state.assert_called_with(['disabled'])
        ui.hist_delete_all_btn.state.assert_called_with(['!disabled'])
        self.assertEqual(ui.hist_report_tip.text, 'tip_hist_report_one')

        ui.history.selection.return_value = ('#1',)
        ui.show_history_reason()
        ui.history_reason.config.assert_called_with(text='run 1')
        ui.hist_report_btn.state.assert_called_with(['!disabled'])
        ui.hist_delete_btn.state.assert_called_with(['!disabled'])
        self.assertEqual(ui.hist_report_tip.text, 'tip_hist_report')

        ui.history.selection.return_value = ('#1', '#2')
        ui.show_history_reason()
        ui.hist_report_btn.state.assert_called_with(['disabled'])
        ui.hist_delete_btn.state.assert_called_with(['!disabled'])
        self.assertEqual(ui.hist_report_tip.text, 'tip_hist_report_one')

        ui.state = 'running'
        ui.show_history_reason()
        ui.hist_delete_btn.state.assert_called_with(['disabled'])
        ui.hist_delete_all_btn.state.assert_called_with(['disabled'])


if __name__ == '__main__':
    unittest.main()

