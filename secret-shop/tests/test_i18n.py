"""Bảng chữ i18n: đủ 2 ngôn ngữ, tham số khớp nhau, mọi khoá dùng trong code đều có, không còn chữ viết cứng."""
import ast
import string
import sys

from _common import ROOT, report
import i18n

FMT = string.Formatter()


def fields(text):
    return sorted({f for _, f, _, _ in FMT.parse(text) if f})


def used_keys():
    keys = set()
    for name in ('e7bot.py', 'app.py'):
        tree = ast.parse(open(f'{ROOT}/{name}', encoding='utf-8').read())
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or not node.args:
                continue
            fn = getattr(node.func, 'id', None) or getattr(node.func, 'attr', None)
            if fn == '_tr' and len(node.args) > 1:
                arg = node.args[1]
            elif fn == 't':
                arg = node.args[0]
            else:
                continue
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                keys.add(arg.value)
            elif isinstance(arg, ast.IfExp):
                keys |= {arg.body.value, arg.orelse.value}
    return keys


def hard_coded():
    """Chuỗi có ký tự ngoài ASCII trong code (trừ docstring). Được phép: tên cửa sổ game bản Hàn, dấu ×."""
    allowed = {'에픽세븐', ' × ', ' · ', '● ', '☾', '☀', '⤡', '⤢', '⏸', '▶'}   # tên game bản Hàn, ký hiệu giao diện
    found = []
    for name in ('e7bot.py', 'app.py', 'ocr.py'):
        tree = ast.parse(open(f'{ROOT}/{name}', encoding='utf-8').read())
        docs = {id(n.body[0].value) for n in ast.walk(tree)
                if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef)) and n.body
                and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant)}
        for node in ast.walk(tree):
            if (isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docs
                    and any(ord(c) > 127 for c in node.value) and node.value not in allowed):
                found.append(f'{name}:{node.lineno}')
    return found


def main():
    bad_langs = [k for k, v in i18n.STRINGS.items() if set(v) != set(i18n.LANGUAGES)]
    bad_fields = [k for k, v in i18n.STRINGS.items() if len({tuple(fields(s)) for s in v.values()}) > 1]
    missing = sorted(used_keys() - set(i18n.STRINGS))
    format_errors = []
    for lang in i18n.LANGUAGES:
        i18n.set_language(lang)
        for key, texts in i18n.STRINGS.items():
            try:
                i18n.t(key, **{f: 1234.5 for f in fields(texts[lang])})
            except Exception as e:
                format_errors.append(f'{lang}/{key}: {e}')
    leftovers = hard_coded()
    return report([
        ('mọi chuỗi có đủ vi + en', not bad_langs, ', '.join(bad_langs)),
        ('tham số giống nhau ở 2 ngôn ngữ', not bad_fields, ', '.join(bad_fields)),
        ('mọi khoá dùng trong code đều có', not missing, ', '.join(missing)),
        ('mọi chuỗi format được', not format_errors, '; '.join(format_errors[:3])),
        ('không còn chữ viết cứng trong code', not leftovers, ', '.join(leftovers)),
    ])


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
