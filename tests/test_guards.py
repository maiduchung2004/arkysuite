"""Chốt chặn cho cả bộ tool: không file Python nào của repo (file đã theo dõi trong git và file mới chưa bị .gitignore bỏ
qua; trừ calib/, build/, .venv, dữ liệu fixtures của test) còn dùng số 966 hay 543 của khung chuẩn cũ 966x543 trong mã
(khung chuẩn bây giờ là BASE_W x BASE_H = 960x540). Chỉ xét số trong mã: chữ trong chuỗi / docstring / comment (vd tên ảnh
calib "966x543") không tính. Bản Kotlin của chốt này nằm ở android/core (OldBaseLiteralTest), vì bộ test hub không chạy khi
chỉ android/ đổi. Chạy cùng bộ test hub: python tests\\run_tests.py."""
import io
import os
import subprocess
import tokenize
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OLD_BASE = {int(n) for n in '966x543'.split('x')}       # viết bằng chuỗi để chính file này không vi phạm
SKIP_PARTS = {'calib', 'build', '.venv', 'fixtures', 'node_modules'}
# thư mục tool đang hoãn: không quét mã dở của nó (Auto Labyrinth: hoãn, Đại ca 17/12); bỏ khỏi đây khi tool phát hành
POSTPONED = {'auto-labyrinth'}
# chỗ dùng 966 / 543 thật sự không liên quan khung chuẩn cũ: 'đường/dẫn.py:dòng' -> lý do
ALLOWED = {
    'auto-repeat-battle/build_assets.py:32': 'toạ độ x0=543 của nút auto_on trên khung chuẩn 960x540',
    'auto-repeat-battle/build_assets.py:91': 'toạ độ x0=543 của nhãn ready_auto_label trên khung chuẩn 960x540',
}


def python_files():
    """File .py của repo: đã theo dõi + mới chưa bị bỏ qua (git), trừ các thư mục SKIP_PARTS và thư mục tool POSTPONED."""
    out = subprocess.run(['git', 'ls-files', '--cached', '--others', '--exclude-standard', '--', '*.py'], cwd=ROOT,
                         capture_output=True, text=True, encoding='utf-8', check=True).stdout.splitlines()
    return [p for p in out if not SKIP_PARTS & set(p.replace('\\', '/').split('/'))
            and p.replace('\\', '/').split('/')[0] not in POSTPONED
            and os.path.isfile(os.path.join(ROOT, p))]


def old_base_numbers(text):
    """[(dòng, số)] của mọi số 966 / 543 trong mã Python (bỏ chuỗi, comment)."""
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
            # a broken or non-UTF-8 file (e.g. a scratch .py left in the repo) fails with its name, not as an error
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


if __name__ == '__main__':
    unittest.main()
