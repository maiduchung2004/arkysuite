"""Headless Auto Labyrinth / Hub contracts.

Run (from e7-tools): python -B -m unittest discover -s auto-labyrinth/tests -p test_auto_labyrinth_integration.py
No game, subprocess, Tk window, or third-party packages are needed.
"""
import ast
import io
import json
from pathlib import Path
from queue import Queue
from types import SimpleNamespace
import unittest
from unittest.mock import Mock


ROOT = Path(__file__).resolve().parents[2]          # e7-tools: file này nằm ở auto-labyrinth/tests/
KEY = 'auto-labyrinth'
SCRIPT = f'{KEY}/app.py'


def parsed(path):
    return ast.parse((ROOT / path).read_text(encoding='utf-8-sig'), filename=path)


def assignment(tree, name):
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        for target in node.targets:
            if isinstance(target, ast.Name) and target.id == name:
                return node.value
            if isinstance(target, ast.Tuple) and isinstance(node.value, ast.Tuple):
                for key, value in zip(target.elts, node.value.elts):
                    if isinstance(key, ast.Name) and key.id == name:
                        return value
    raise AssertionError(f'Missing {name} assignment')


def method(tree, class_name, name, **namespace):
    """Load one method without importing any native window or game modules."""
    scope = tree if class_name is None else next(
        node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == class_name)
    fn = next(node for node in scope.body if isinstance(node, ast.FunctionDef) and node.name == name)
    exec(compile(ast.Module(body=[fn], type_ignores=[]), class_name or SCRIPT, 'exec'), namespace)
    return namespace[name]


class AutoLabyrinthIntegrationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.hub = parsed('hub.py')
        cls.spec = parsed('Arkysuite.spec')

    def test_hub_registration_warning_and_launch(self):
        entries = [
            item for item in assignment(self.hub, 'TOOLS').elts
            if isinstance(item, ast.Tuple) and ast.literal_eval(item.elts[0]) == KEY
        ]
        self.assertEqual(len(entries), 1, 'Hub must have one Auto Labyrinth page')
        self.assertEqual(ast.literal_eval(entries[0].elts[1]), 'Auto Labyrinth')
        self.assertEqual(ast.literal_eval(entries[0].elts[2].args[-1]), KEY)
        pattern = tuple(ast.literal_eval(p) for p in entries[0].elts[3].args[1:])
        dark = ROOT.joinpath(*pattern)
        light = dark.with_name(dark.name.replace('_{}', '_light_{}'))
        for size in ast.literal_eval(assignment(self.hub, 'ICON_SIZES')):
            for icon in (dark, light):
                path = icon.with_name(icon.name.format(size))
                with self.subTest(icon=path.name), path.open('rb') as png:
                    self.assertEqual(png.read(8), b'\x89PNG\r\n\x1a\n')
        clickers = ast.literal_eval(assignment(self.hub, 'CLICKERS'))
        ask = method(self.hub, 'Hub', 'must_ask', CLICKERS=clickers)
        page = SimpleNamespace(key=KEY)
        self.assertTrue(ask(SimpleNamespace(cfg={'accepted': []}), page))
        self.assertFalse(ask(SimpleNamespace(cfg={'accepted': [KEY]}), page))
        allowlist = ast.literal_eval(assignment(self.hub, 'SCRIPTS'))
        frozen_command = method(self.hub, 'Page', 'command', FROZEN=True)(page)
        self.assertEqual(frozen_command, [SCRIPT])
        self.assertIn(frozen_command[0], allowlist)
        self.assertEqual(method(self.hub, 'Page', 'command', FROZEN=False)(page), ['app.py'])

    def test_tool_entry_dispatches_to_embedded_root(self):
        root = SimpleNamespace(mainloop=Mock())
        embedded_root, app = Mock(return_value=root), Mock()
        standalone = Mock()
        main = method(parsed(SCRIPT), None, 'main', APP_TITLE='Auto Labyrinth',
                      single_instance=Mock(return_value=True),
                      sys=SimpleNamespace(argv=['app.py', '--embed', '1234', 'dark']),
                      EmbeddedRoot=embedded_root, tk=SimpleNamespace(Tk=standalone),
                      report_error=Mock(), App=app)
        main()
        embedded_root.assert_called_once_with('1234', 'dark')
        standalone.assert_not_called()
        app.assert_called_once_with(root)
        root.mainloop.assert_called_once_with()

    def test_spec_contains_runtime_modules_and_resources(self):
        sources = set(ast.literal_eval(assignment(self.spec, 'TOOLS'))[KEY])
        self.assertLessEqual({'app.py', 'i18n.py', 'laby.py', 'routes.py'}, sources)
        # The old explorer (maze.py, navigate.py) stays in later/ on this PC only and never ships.
        self.assertFalse({'maze.py', 'navigate.py'} & sources)
        # A private module imported by a shipped tool file must ship too; shared modules
        # (in shared/) are bundled separately by the spec.
        for name in sorted(sources):
            with self.subTest(name=name):
                for node in ast.walk(parsed(f'{KEY}/{name}')):
                    if isinstance(node, ast.ImportFrom) and node.module:
                        modules = [node.module]
                    elif isinstance(node, ast.Import):
                        modules = [item.name for item in node.names]
                    else:
                        continue
                    for module in modules:
                        sibling = f'{module.split(".")[0]}.py'
                        if (ROOT / KEY / sibling).is_file():
                            self.assertIn(sibling, sources)

        data = assignment(self.spec, 'datas')
        pairs = [ast.literal_eval(node) for node in ast.walk(data) if isinstance(node, ast.Tuple)]
        self.assertIn((f'{KEY}/assets/*.png', f'{KEY}/assets'), pairs)
        vision = next(node for node in parsed(f'{KEY}/laby.py').body
                      if isinstance(node, ast.ClassDef) and node.name == 'Vision')
        templates = (*ast.literal_eval(assignment(vision, 'NAMES')), 'digits')
        for template in templates:
            with self.subTest(template=template), (ROOT / KEY / 'assets' / f'{template}.png').open('rb') as png:
                self.assertEqual(png.read(8), b'\x89PNG\r\n\x1a\n')
        self.assertIn(('assets/*.png', 'assets'), pairs, 'The Hub icon uses the shared asset bundle')

    def test_fake_hub_blocks_other_tool_and_clears_block(self):
        # Exercise the real Hub sender and embedded receiver over an in-memory pipe.
        tell_busy = method(self.hub, 'Hub', 'tell_busy')
        send = method(self.hub, 'Page', 'send', json=json)
        poll = method(parsed('shared/hub_link.py'), 'EmbeddedRoot', '_poll')

        def simulated_page(name):
            page = SimpleNamespace(name=name, state={}, proc=SimpleNamespace(stdin=io.BytesIO()))
            page.send = lambda **msg: send(page, **msg)
            return page

        def receive(page):
            pipe = page.proc.stdin
            messages = pipe.getvalue().splitlines()
            pipe.seek(0)
            pipe.truncate()
            inbox = Queue()
            for line in messages:
                inbox.put(json.loads(line))
            fake_root = SimpleNamespace(after=lambda *_: None, _poll=lambda: None,
                                        _inbox=inbox, blocked='not updated')
            poll(fake_root)
            return fake_root.blocked

        labyrinth, shop = simulated_page('Auto Labyrinth'), simulated_page('Secret Shop')
        hub = SimpleNamespace(pages=[labyrinth, shop])
        for lab_busy, shop_busy, expect_lab, expect_shop in (
            (False, True, 'Secret Shop', None),
            (True, False, None, 'Auto Labyrinth'),
            (False, False, None, None),
        ):
            with self.subTest(lab_busy=lab_busy, shop_busy=shop_busy):
                labyrinth.state['busy'], shop.state['busy'] = lab_busy, shop_busy
                tell_busy(hub)
                self.assertEqual(receive(labyrinth), expect_lab)
                self.assertEqual(receive(shop), expect_shop)


    def test_game_actions_wait_for_hub_and_respect_busy_state(self):
        app = parsed(SCRIPT)
        busy = ast.literal_eval(assignment(app, 'BUSY'))
        pending = object()
        poll = method(parsed('shared/hub_link.py'), 'EmbeddedRoot', '_poll')
        app_class = next(node for node in app.body if isinstance(node, ast.ClassDef) and node.name == 'App')
        init = next(node for node in app_class.body if isinstance(node, ast.FunctionDef) and node.name == '__init__')
        self.assertTrue(any(
            isinstance(node, ast.Assign)
            and isinstance(node.value, ast.Name) and node.value.id == 'HUB_PENDING'
            and any(isinstance(target, ast.Attribute) and target.attr == 'blocked' for target in node.targets)
            for node in ast.walk(init)
        ), 'The embedded app must begin blocked until the first Hub snapshot')
        for command in ('start', 'record', 'apply_window_size'):
            with self.subTest(command=command):
                showerror = Mock()
                gate = method(app, 'App', 'hub_allows_game_action', HUB_PENDING=pending,
                              messagebox=SimpleNamespace(showerror=showerror), t=lambda key, **_: key)
                action = method(app, 'App', command, BUSY=busy, HUB_PENDING=pending,
                                messagebox=SimpleNamespace(showerror=showerror),
                                t=lambda key, **_: key)
                remote = SimpleNamespace(blocked=pending, _inbox=Queue(), _poll=lambda: None,
                                         after=lambda *_: None)
                fake = SimpleNamespace(closing=False, state='idle', root=object(), hub=remote,
                                       cfg=SimpleNamespace(labyrinth_id='tirel'),
                                       window=SimpleNamespace(alive=Mock(return_value=False)), save_settings=Mock(return_value=True), find_window=Mock(return_value=False))
                # Start checks the game through ready_window, which looks the game up with find_window first.
                fake.ready_window = lambda: fake.find_window()
                fake.hub_allows_game_action = lambda: gate(fake)
                action(fake)
                fake.find_window.assert_not_called()
                fake.window.alive.assert_not_called()
                showerror.assert_called_once_with('title_error', 'err_wait_hub', parent=fake.root)
                showerror.reset_mock()

                remote._inbox.put({'blocked': 'Secret Shop'})
                poll(remote)
                action(fake)
                fake.save_settings.assert_not_called()
                fake.find_window.assert_not_called()
                fake.window.alive.assert_not_called()
                showerror.assert_called_once_with('title_error', 'err_other_tool', parent=fake.root)

                # An explicit unlock permits only the mocked game-window lookup.
                remote._inbox.put({'blocked': None})
                poll(remote)
                action(fake)
                fake.find_window.assert_called_once_with()


if __name__ == '__main__':
    unittest.main()
