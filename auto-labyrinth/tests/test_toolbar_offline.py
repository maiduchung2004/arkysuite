"""Auto Labyrinth's command bar; release, report and support effects are all fake."""

import ast
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock


ROOT = Path(__file__).absolute().parents[2]
APP = ROOT / 'auto-labyrinth' / 'app.py'


class FakeWidget:
    def __init__(self, parent=None, **options):
        self.parent = parent
        self.options = dict(options)
        self.visible = False
        self.disabled = False

    def bind(self, *_event, **_):
        pass

    def configure(self, **options):
        self.options.update(options)

    config = configure

    def state(self, flags):
        self.disabled = 'disabled' in flags

    def pack(self, **_options):
        self.visible = True

    def pack_forget(self):
        self.visible = False

    def invoke(self):
        if not self.disabled and self.options.get('state') != 'disabled':
            return self.options['command']()


def parsed(path):
    return ast.parse(path.read_text(encoding='utf-8-sig'), filename=str(path))


def class_code(module, class_name, path):
    cls = next(node for node in module.body if isinstance(node, ast.ClassDef) and node.name == class_name)
    return compile(ast.Module(body=[cls], type_ignores=[]), str(path), 'exec')


def widget_namespace():
    return SimpleNamespace(Frame=FakeWidget, Button=FakeWidget, Label=FakeWidget)

def fake_iconbar(support):
    path = ROOT / 'shared' / 'ui_style.py'
    tree = parsed(path)
    namespace = {node.targets[0].id: ast.literal_eval(node.value) for node in tree.body
                 if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)
                 and node.targets[0].id.isupper() and isinstance(node.value, ast.Constant)}
    namespace.update(ttk=widget_namespace(),
                     Tip=lambda widget, text: SimpleNamespace(text=text),
                     support=support)
    exec(class_code(tree, 'IconBar', path), namespace)
    return namespace['IconBar']

class ToolbarTests(unittest.TestCase):
    def test_constructor_builds_the_toolbar(self):
        cls = next(node for node in parsed(APP).body if isinstance(node, ast.ClassDef) and node.name == 'App')
        init = next(node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == '__init__')
        calls = [node for node in ast.walk(init) if isinstance(node, ast.Call)
                 and ast.unparse(node.func) == 'self.build_toolbar']
        self.assertEqual(len(calls), 1)

    def verify_mode(self, embedded):
        support = SimpleNamespace(open_repo=Mock(), support_menu=Mock(), report_menu=Mock(),
                                  text=Mock(return_value='Link'))
        support.report_menu.side_effect = lambda button, colors, lang, cb: cb
        report = SimpleNamespace(open_report=Mock(), latest_known=Mock())
        app_tree = parsed(APP)
        class FakeCombo(FakeWidget):
            def current(self, index=None):
                return index
            def bind(self, *args, **kwargs):
                pass
        ttk_ns = widget_namespace()
        ttk_ns.Combobox = FakeCombo
        scope = dict(ttk=ttk_ns, IconBar=fake_iconbar(support), LINK_GAP=12,
                     i18n=SimpleNamespace(get_language=lambda: 'vi', LANGUAGES={'en': 'English', 'vi': 'Tiếng Việt'}),
                     report=report,
                     APP_TITLE='Auto Labyrinth', VERSION='test', DATA='not-opened',
                     LOGS='not-opened', t=lambda key, **_: key)
        exec(class_code(app_tree, 'App', APP), scope)
        app = scope['App'].__new__(scope['App'])
        app.root = Mock()
        app.hub = app.root if embedded else None
        app.state = 'idle'
        app.report_files = Mock(side_effect=AssertionError('Opening report must not collect logs'))
        app.report_pictures = Mock(side_effect=AssertionError('Opening report must not collect pictures'))
        app.cfg = SimpleNamespace(sound=True, pin_game=False, language='vi')
        app.set_pref = Mock()
        app.skin = SimpleNamespace(px=lambda n: n, images=MockImageMap(), colors={})
        app.build_toolbar(FakeWidget())

        controls = app.bar.buttons
        for name in ('sound', 'github', 'report', 'sponsor'):
            with self.subTest(control=name):
                self.assertTrue(controls[name].visible)
                self.assertTrue(controls[name].options['takefocus'])

        controls['sound'].invoke()
        app.set_pref.assert_called_once_with('sound', False)
        controls['github'].invoke()
        support.open_repo.assert_called_once_with()

        handle = controls['report'].invoke()
        support.report_menu.assert_called_once_with(controls['report'], app.skin.colors, 'vi', app.open_report)
        for kind in ('bug', 'idea'):
            handle(kind)
            owner, actual, context, colors, lang = report.open_report.call_args.args
            self.assertIs(owner, app.root)
            self.assertEqual(actual, kind)
            self.assertEqual(context['key'], 'auto-labyrinth')
            self.assertIs(context['make_file'], app.report_files)
            self.assertIs(context['game_pictures'], app.report_pictures)
            app.report_files.assert_not_called()
            app.report_pictures.assert_not_called()
            self.assertEqual((colors, lang), (app.skin.colors, 'vi'))
        self.assertEqual(report.open_report.call_count, 2)

        controls['sponsor'].invoke()
        support.support_menu.assert_called_once_with(controls['sponsor'], app.skin.colors, 'vi')

    def test_standalone_buttons_are_visible_and_dispatch(self):
        self.verify_mode(embedded=False)

    def test_embedded_buttons_are_visible_and_dispatch(self):
        self.verify_mode(embedded=True)


class MockImageMap:
    def __getitem__(self, key):
        return key


if __name__ == '__main__':
    unittest.main()
