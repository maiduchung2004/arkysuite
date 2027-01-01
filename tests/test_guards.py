"""Guard: no tracked Python code may use 966 or 543 of the old 966x543 base (now BASE_W x BASE_H =
960x540); strings and comments do not count. Kotlin twin: android/core OldBaseLiteralTest, since
the hub tests do not run when only android/ changes."""
import io
import os
import re
import subprocess
import tokenize
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OLD_BASE = {int(n) for n in '966x543'.split('x')}
SKIP_PARTS = {'calib', 'build', '.venv', 'fixtures', 'node_modules'}
ALLOWED = {
    'draft-helper/mask.py:62': 'y=966 of the text under the hero cards on the VS screen',
}


def python_files():
    out = subprocess.run(['git', 'ls-files', '--cached', '--', '*.py'], cwd=ROOT,
                         capture_output=True, text=True, encoding='utf-8', check=True).stdout.splitlines()
    return [p for p in out if not SKIP_PARTS & set(p.replace('\\', '/').split('/'))
            and os.path.isfile(os.path.join(ROOT, p))]


def old_base_numbers(text):
    """Returns [(line, number)] for each 966 / 543 in the Python code (strings and comments skipped)."""
    hits = []
    for tok in tokenize.generate_tokens(io.StringIO(text).readline):
        if tok.type == tokenize.NUMBER:
            try:
                value = float(tok.string.replace('_', ''))
            except ValueError:
                continue
            if value in OLD_BASE:
                hits.append((tok.start[0], tok.string))
    return hits


class OldBaseLiteralTest(unittest.TestCase):
    def test_scanner(self):
        self.assertEqual(old_base_numbers('W = 966\nH = 543.0  # 966\ns = "966x543"\n'), [(1, '966'), (2, '543.0')])
        self.assertEqual(old_base_numbers('x = 9660 + 1543 + 0x966\n'), [])

    def test_no_old_base_frame_numbers(self):
        files = python_files()
        self.assertGreater(len(files), 50, 'git ls-files found too few .py files')
        found = []
        for rel in files:
            try:
                with open(os.path.join(ROOT, rel), encoding='utf-8') as f:
                    numbers = old_base_numbers(f.read())
            except (UnicodeDecodeError, SyntaxError, tokenize.TokenError) as e:
                found.append(f'{rel}: cannot scan ({type(e).__name__}: {e})')
                continue
            found += [f'{rel}:{line}: {num}' for line, num in numbers
                      if f'{rel.replace(os.sep, "/")}:{line}' not in ALLOWED]
        self.assertEqual(found, [], 'old base frame 966x543 numbers in code (use BASE_W / BASE_H, or list the line in '
                                    'ALLOWED with the reason)')


def _hub_registry():
    """Read TOOLS and CLICKERS straight from hub.py via AST so guards scale automatically to new tools."""
    import ast
    hub_path = os.path.join(ROOT, 'hub.py')
    with open(hub_path, encoding='utf-8') as f:
        tree = ast.parse(f.read(), filename=hub_path)
    tools, clickers = (), ()
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == 'TOOLS':
                    tools = tuple(ast.literal_eval(elt.elts[0]) for elt in node.value.elts)
                elif isinstance(target, ast.Name) and target.id == 'CLICKERS':
                    clickers = tuple(ast.literal_eval(node.value))
    if not tools or not clickers:
        raise AssertionError('Could not read TOOLS / CLICKERS from hub.py')
    return tools, clickers


def _load_i18n(tool):
    import importlib.util
    import sys
    shared = os.path.join(ROOT, 'shared')
    added = shared not in sys.path
    if added:
        sys.path.insert(0, shared)
    try:
        path = os.path.join(ROOT, tool, 'i18n.py')
        spec = importlib.util.spec_from_file_location(f'i18n_{tool.replace("-", "_")}', path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        if added and shared in sys.path:
            sys.path.remove(shared)


def _i18n_pairs(mod):
    """Yield (table_name, key, en_text, vi_text) for every dict table in a tool's i18n module."""
    found = False
    for name in ('STRINGS', 'SHARED', 'TEXT', 'T'):
        table = getattr(mod, name, None)
        if not isinstance(table, dict):
            continue
        found = True
        for key, entry in table.items():
            if isinstance(entry, dict):
                yield name, key, entry.get('en'), entry.get('vi')
            elif isinstance(key, str) and isinstance(entry, str):
                yield name, key, key, entry
    if not found:
        yield '', '<missing>', None, None


class AllToolsI18nParityTest(unittest.TestCase):
    PLACEHOLDER = re.compile(r'\{[a-zA-Z0-9_]+\}')

    def test_en_vi_keys_and_placeholders_match(self):
        tools, _ = _hub_registry()
        problems = []
        for tool in tools:
            mod = _load_i18n(tool)
            for table, key, en, vi in _i18n_pairs(mod):
                if table == '':
                    problems.append(f'{tool}/i18n.py: missing i18n dict')
                    continue
                if en is None or vi is None:
                    problems.append(f'{tool}/i18n.py:{table}.{key}: missing en/vi')
                    continue
                p_en = set(self.PLACEHOLDER.findall(en))
                p_vi = set(self.PLACEHOLDER.findall(vi))
                if p_en != p_vi:
                    problems.append(f'{tool}/i18n.py:{table}.{key}: placeholder mismatch {sorted(p_en)} vs {sorted(p_vi)}')
        self.assertEqual(problems, [])

    def test_no_em_dash_in_ui_strings(self):
        tools, _ = _hub_registry()
        problems = []
        for tool in tools:
            mod = _load_i18n(tool)
            for table, key, en, vi in _i18n_pairs(mod):
                for lang, val in (('en', en), ('vi', vi)):
                    if isinstance(val, str) and '\u2014' in val and val != '\u2014':
                        problems.append(f'{tool}/i18n.py:{table}.{key}[{lang}]: contains em-dash')
        self.assertEqual(problems, [])


class AdbTestGuardOrderTest(unittest.TestCase):
    ADB_MODS = ('adb_game', 'emu_capture', 'maatouch')
    ADB_REF = re.compile(r'\b(adb_game|AdbGame|ShopEmuWindow|emu_capture|maatouch)\b')

    def test_adb_tests_import_common_first(self):
        import ast
        tools, _ = _hub_registry()
        problems = []
        for tool in tools:
            tdir = os.path.join(ROOT, tool, 'tests')
            if not os.path.isdir(tdir):
                continue
            for name in sorted(os.listdir(tdir)):
                if not (name.startswith('test_') and name.endswith('.py')):
                    continue
                full = os.path.join(tdir, name)
                with open(full, encoding='utf-8') as f:
                    text = f.read()
                if not self.ADB_REF.search(text):
                    continue
                tree = ast.parse(text, filename=full)
                common_line = None
                adb_line = None
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        for alias in node.names:
                            top = alias.name.split('.')[0]
                            if top == '_common' and (common_line is None or node.lineno < common_line):
                                common_line = node.lineno
                            if top in self.ADB_MODS and (adb_line is None or node.lineno < adb_line):
                                adb_line = node.lineno
                    elif isinstance(node, ast.ImportFrom) and node.module:
                        top = node.module.split('.')[0]
                        if top == '_common' and (common_line is None or node.lineno < common_line):
                            common_line = node.lineno
                        if top in self.ADB_MODS and (adb_line is None or node.lineno < adb_line):
                            adb_line = node.lineno
                if common_line is None:
                    problems.append(f'{tool}/tests/{name}: references ADB module without importing _common')
                elif adb_line is not None and adb_line < common_line:
                    problems.append(f'{tool}/tests/{name}: imports ADB module at line {adb_line} before _common at {common_line}')
        self.assertEqual(problems, [])


class ClickerUiContractTest(unittest.TestCase):
    REQUIRED_UI_PRIMITIVES = (
        'EmulatorSource', 'build_game_card', 'build_adv_frames',
        'IconBar', 'CollapsibleSection', 'Hotkey', 'Treeview', 'show_help', 'info_button',
        'TOOL_SIZE', 'MARGIN', 'COL_GAP', 'CARD_GAP', 'TITLE_GAP',
        'TILE_PAD', 'INFO_GAP', 'BTN_GAP', 'INSET', 'PANE_PAD',
    )
    LEFT_COL_EXCEPTIONS = {
        'auto-labyrinth': '292 px left column documented in guides/UX.md §5',
    }
    DEFAULT_OFF_OPTIONS = ('auto_restore', 'tap_delay', 'tap_offset')

    def test_clicker_apps_use_shared_ui_primitives(self):
        import ast
        _, clickers = _hub_registry()
        problems = []
        for tool in clickers:
            app_path = os.path.join(ROOT, tool, 'app.py')
            if not os.path.isfile(app_path):
                problems.append(f'{tool}/app.py: missing')
                continue
            with open(app_path, encoding='utf-8') as f:
                tree = ast.parse(f.read(), filename=app_path)
            names = set()
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom):
                    for alias in node.names:
                        names.add(alias.name)
                elif isinstance(node, ast.Name):
                    names.add(node.id)
                elif isinstance(node, ast.Attribute):
                    names.add(node.attr)
                elif isinstance(node, ast.Call):
                    if isinstance(node.func, ast.Name) and node.func.id == 'CollapsibleSection':
                        for kw in node.keywords:
                            if kw.arg == 'opened' and isinstance(kw.value, ast.Constant) and kw.value.value is True:
                                problems.append(f'{tool}/app.py:{node.lineno}: CollapsibleSection must start closed')
            missing = [sym for sym in self.REQUIRED_UI_PRIMITIVES if sym not in names]
            if tool not in self.LEFT_COL_EXCEPTIONS and 'LEFT_COL' not in names:
                missing.append('LEFT_COL')
            if missing:
                problems.append(f'{tool}/app.py: missing shared UI primitives {missing}')
            if 'Listbox' in names:
                problems.append(f'{tool}/app.py: uses Listbox instead of Treeview')
        self.assertEqual(problems, [])

    def test_every_tool_declares_dpi_awareness(self):
        """Without the call Windows reports 96 dpi: at 125% scaling the tool draws smaller than the others and reads
        shrunken game window sizes."""
        import ast
        tools, _ = _hub_registry()
        missing = []
        for tool in tools:
            folder = os.path.join(ROOT, tool)
            calls = []
            for name in os.listdir(folder):
                if name.endswith('.py'):
                    with open(os.path.join(folder, name), encoding='utf-8') as f:
                        calls += [n for n in ast.walk(ast.parse(f.read())) if isinstance(n, ast.Call)
                                  and getattr(n.func, 'attr', '') == 'SetProcessDpiAwareness'
                                  and [getattr(a, 'value', None) for a in n.args] == [2]]
            if not calls:
                missing.append(tool)
        self.assertEqual(missing, [])

    def test_clicker_default_hotkeys_are_unique(self):
        import ast
        _, clickers = _hub_registry()
        seen = {}
        problems = []
        for tool in clickers:
            folder = os.path.join(ROOT, tool)
            found = None
            for name in sorted(os.listdir(folder)):
                if not name.endswith('.py'):
                    continue
                path = os.path.join(folder, name)
                with open(path, encoding='utf-8') as f:
                    tree = ast.parse(f.read(), filename=path)
                for node in ast.walk(tree):
                    if isinstance(node, ast.Assign):
                        for target in node.targets:
                            if (isinstance(target, ast.Name) and target.id == 'DEFAULT_HOTKEY'
                                    and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str)):
                                found = node.value.value.lower()
                    elif (isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name)
                            and node.target.id == 'stop_hotkey'
                            and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str)):
                        found = node.value.value.lower()
            if not found:
                problems.append(f'{tool}: no default stop hotkey declared')
            elif found in seen:
                problems.append(f'{tool}: default hotkey {found!r} collides with {seen[found]}')
            else:
                seen[found] = tool
        self.assertEqual(problems, [])

    def test_advanced_and_random_tap_options_default_off(self):
        import ast
        _, clickers = _hub_registry()
        problems = []
        for tool in clickers:
            folder = os.path.join(ROOT, tool)
            for name in sorted(os.listdir(folder)):
                if not name.endswith('.py'):
                    continue
                path = os.path.join(folder, name)
                with open(path, encoding='utf-8') as f:
                    tree = ast.parse(f.read(), filename=path)
                for node in ast.walk(tree):
                    if (isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name)
                            and node.target.id in self.DEFAULT_OFF_OPTIONS):
                        if not (isinstance(node.value, ast.Constant) and node.value.value is False):
                            problems.append(f'{tool}/{name}:{node.lineno}: {node.target.id} must default to False')
                    elif isinstance(node, ast.FunctionDef):
                        args = node.args.args + node.args.kwonlyargs
                        defaults = ([None] * (len(node.args.args) - len(node.args.defaults))
                                    + list(node.args.defaults) + list(node.args.kw_defaults))
                        for arg, default in zip(args, defaults):
                            if arg.arg in self.DEFAULT_OFF_OPTIONS and default is not None:
                                if not (isinstance(default, ast.Constant) and default.value is False):
                                    problems.append(f'{tool}/{name}:{node.lineno}: {node.name}({arg.arg}) must default to False')
                    elif name == 'app.py' and isinstance(node, ast.Call):
                        if isinstance(node.func, ast.Attribute) and node.func.attr == 'add_check':
                            str_args = {a.value for a in node.args[1:3]
                                        if isinstance(a, ast.Constant) and isinstance(a.value, str)}
                            if str_args & set(self.DEFAULT_OFF_OPTIONS):
                                for arg in node.args[3:]:
                                    if isinstance(arg, ast.Constant) and arg.value is True:
                                        problems.append(f'{tool}/{name}:{node.lineno}: add_check({sorted(str_args)}) defaults to True')
                        elif (isinstance(node.func, ast.Attribute) and node.func.attr == 'get'
                                and len(node.args) == 2 and isinstance(node.args[0], ast.Constant)
                                and node.args[0].value in self.DEFAULT_OFF_OPTIONS
                                and isinstance(node.args[1], ast.Constant) and node.args[1].value is True):
                            problems.append(f'{tool}/{name}:{node.lineno}: .get({node.args[0].value!r}, True) defaults to True')
                    elif name == 'app.py' and isinstance(node, ast.Compare):
                        if (isinstance(node.left, ast.Call) and isinstance(node.left.func, ast.Attribute)
                                and node.left.func.attr == 'get' and node.left.args
                                and isinstance(node.left.args[0], ast.Constant)
                                and node.left.args[0].value in self.DEFAULT_OFF_OPTIONS
                                and any(isinstance(op, ast.IsNot) for op in node.ops)
                                and any(isinstance(c, ast.Constant) and c.value is False for c in node.comparators)):
                            problems.append(f'{tool}/{name}:{node.lineno}: .get({node.left.args[0].value!r}) is not False defaults to True')
        self.assertEqual(problems, [])


if __name__ == '__main__':
    unittest.main()
