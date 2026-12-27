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


class AllToolsI18nParityTest(unittest.TestCase):
    TOOLS = ('secret-shop', 'idle-forge', 'auto-repeat-battle', 'draft-helper', 'gear-check', 'auto-labyrinth')
    PLACEHOLDER = re.compile(r'\{[a-zA-Z0-9_]+\}')

    def test_en_vi_keys_and_placeholders_match(self):
        import importlib.util
        problems = []
        for tool in self.TOOLS:
            path = os.path.join(ROOT, tool, 'i18n.py')
            spec = importlib.util.spec_from_file_location(f'i18n_{tool.replace("-", "_")}', path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            table = getattr(mod, 'STRINGS', None) or getattr(mod, 'TEXT', None) or getattr(mod, 'T', None)
            if not isinstance(table, dict):
                problems.append(f'{tool}/i18n.py: missing STRINGS dict')
                continue
            for key, entry in table.items():
                if not isinstance(entry, dict):
                    continue
                if 'en' not in entry or 'vi' not in entry:
                    problems.append(f'{tool}/i18n.py:{key}: missing en/vi')
                    continue
                p_en = set(self.PLACEHOLDER.findall(entry['en']))
                p_vi = set(self.PLACEHOLDER.findall(entry['vi']))
                if p_en != p_vi:
                    problems.append(f'{tool}/i18n.py:{key}: placeholder mismatch {sorted(p_en)} vs {sorted(p_vi)}')
        self.assertEqual(problems, [])

    def test_no_em_dash_in_ui_strings(self):
        import importlib.util
        problems = []
        for tool in self.TOOLS:
            path = os.path.join(ROOT, tool, 'i18n.py')
            spec = importlib.util.spec_from_file_location(f'i18n_em_{tool.replace("-", "_")}', path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            table = getattr(mod, 'STRINGS', None) or getattr(mod, 'TEXT', None) or getattr(mod, 'T', None)
            if not isinstance(table, dict):
                continue
            for key, entry in table.items():
                if not isinstance(entry, dict):
                    continue
                for lang in ('en', 'vi'):
                    val = entry.get(lang, '')
                    if isinstance(val, str) and '\u2014' in val and val != '\u2014':
                        problems.append(f'{tool}/i18n.py:{key}[{lang}]: contains em-dash')
        self.assertEqual(problems, [])


class AdbTestGuardOrderTest(unittest.TestCase):
    TOOLS = ('secret-shop', 'auto-repeat-battle', 'idle-forge')
    ADB_MODS = ('adb_game', 'emu_capture', 'maatouch')
    ADB_REF = re.compile(r'\b(adb_game|AdbGame|emu_capture|maatouch)\b')

    def test_adb_tests_import_common_first(self):
        import ast
        problems = []
        for tool in self.TOOLS:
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


if __name__ == '__main__':
    unittest.main()
