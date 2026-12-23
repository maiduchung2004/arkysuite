"""Bảng màu (shared/theme.py): màu gốc khớp bản Android (android/app/src/main/res/values{,-night}/colors.xml) và mọi cặp
chữ / nền mà PC vẽ đủ độ tương phản (chữ >= 4.5:1, viền ô và vòng >= 3:1; WCAG 2.1 1.4.3 / 1.4.11). Đổi một màu gốc mà
làm chữ khó đọc, hoặc chỉ đổi một bên PC / Android, thì test báo đúng cặp đó.
Chỉ dùng thư viện có sẵn. Chạy: python tests/test_theme.py (từ thư mục arkysuite); tests/run_tests.py cũng chạy file này."""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'shared'))
import theme  # noqa: E402


def mix(a, b, t):
    return theme._mix(a, b, t)

RES = os.path.join(ROOT, 'android', 'app', 'src', 'main', 'res')
ANDROID_NAME = {'bg': 'arky_bg', 'bar': 'arky_bar', 'card': 'arky_card', 'border': 'arky_border', 'fg': 'arky_fg',
                'muted': 'arky_muted', 'primary': 'arky_primary', 'on_primary': 'arky_on_primary', 'accent': 'arky_accent',
                'on_accent': 'arky_on_accent', 'warn': 'warn_amber', 'ok': 'ok_green', 'err': 'err_red'}


def android_colors(dark):
    """{tên: '#rrggbb'} của một giao diện Android: file sáng, rồi file tối đè lên; '@color/x' lấy theo x."""
    raw = {}
    for folder in ('values', 'values-night') if dark else ('values',):
        with open(os.path.join(RES, folder, 'colors.xml'), encoding='utf-8') as f:
            text = re.sub(r'<!--.*?-->', '', f.read(), flags=re.S)
            raw.update(re.findall(r'<color\b[^>]*\bname="(\w+)"[^>]*>\s*([#@][^<\s]+)\s*</color>', text))

    def resolve(v, depth=0):
        if depth > 8:
            raise ValueError(f'alias loop at {v}')
        if v.startswith('@color/'):
            return resolve(raw[v[len('@color/'):]], depth + 1)
        return '#' + v[-6:].lower()
    return {k: resolve(v) for k, v in raw.items()}


def contrast(a, b):
    def lum(c):
        ch = [int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        ch = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in ch]
        return 0.2126 * ch[0] + 0.7152 * ch[1] + 0.0722 * ch[2]
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


class ThemeTest(unittest.TestCase):
    def test_base_matches_android(self):
        for name, dark in (('light', False), ('dark', True)):
            got = android_colors(dark)
            for key, android in ANDROID_NAME.items():
                with self.subTest(theme=name, color=key):
                    self.assertEqual(theme.BASE[name][key], got[android], f'{name} {key}: PC != Android {android}')

    def test_contrast(self):
        text, part = 4.5, 3.0
        bad = []
        for name, c in theme.PALETTES.items():
            hub = theme.HUB_PALETTES[name]
            pairs = [('chữ trên thẻ', c['fg'], c['card'], text), ('chữ trên nút / thẻ trong', c['fg'], c['panel'], text),
                     ('chữ trên nền', c['fg'], c['bg'], text), ('chữ phụ trên thẻ', c['muted'], c['card'], text),
                     ('chữ phụ trên nền', c['muted'], c['bg'], text), ('chữ gợi ý trong ô nhập', c['hint'], c['panel'], text),
                     ('chữ khi rê', c['fg'], c['hover'], text),
                     ('chữ phụ khi rê', c['muted'], c['hover'], text), ('màu chính trên thẻ', c['accent'], c['card'], text),
                     ('màu chính trên nền', c['accent'], c['bg'], text),
                     ('chữ trên nút màu chính', c['accent_fg'], c['accent'], text),
                     ('chữ trên nút màu chính khi rê', c['accent_fg'], c['accent_hover'], text),
                     ('chữ nút Start', c['gold_fg'], c['gold'], text), ('chữ nút Start khi rê', c['gold_fg'], c['gold_hover'], text),
                     ('ok trên thẻ', c['ok'], c['card'], text), ('lỗi trên thẻ', c['bad'], c['card'], text),
                     ('cảnh báo trên thẻ', c['warn'], c['card'], text), ('cảnh báo trên nền', c['warn'], c['bg'], text),
                     ('chú thích', c['tip_fg'], c['tip_bg'], text),
                     ('menu cửa sổ chung', hub['fg'], hub['menu'], text), ('menu khi rê', hub['fg'], hub['hover'], text),
                     ('chữ nút Danger', c['accent_fg'], c['bad'], text),
                     ('chữ phụ trên khung nhật ký', c['muted'], c['panel'], text),
                     ('đối thủ trên thẻ', c['opp'], c['card'], text), ('đối thủ trên nền', c['opp'], c['bg'], text),
                     ('đối thủ trên thẻ trong', c['opp'], c['panel'], text),
                     ('chữ trên thẻ màu đối thủ', c['fg'], mix(c['card'], c['opp'], 0.30), text),
                     ('"Bị ban" trên thẻ bị ban', c['banned'], c['banned_bg'], text),
                     ('chữ trên thẻ bị ban', c['banned_fg'], c['banned_bg'], text),
                     ('viền ô nhập trên thẻ', mix(c['card'], c['muted'], 0.75), c['card'], part),
                     ('viền ô nhập trên nút / thẻ trong', mix(c['card'], c['muted'], 0.75), c['panel'], part),
                     ('biểu tượng nút góc đang bật', c['accent'], mix(c['bg'], c['accent'], 0.18), part),
                     ('biểu tượng nút góc đang bật khi rê', c['accent'], mix(c['bg'], c['accent'], 0.28), part),
                     ('viền nút đang chọn trên nền của nó', c['accent'], c['panel'], part),
                     ('viền nút đang chọn trên nút bên cạnh', c['accent'], mix(c['card'], c['bg'], 0.6), part)]
            pairs += [(f'nhãn {k}', c[k], mix(c['bg'], c[k], 0.12), text) for k in ('accent', 'ok', 'bad', 'warn', 'muted')]
            pairs += [(f'trạng thái {k} ở thanh bên{h}', hub[k], hub[back], text)
                      for k in ('muted', 'ok', 'bad', 'warn') for back, h in (('menu', ''), ('hover', ' khi rê'))]
            for what, fg, bg, need in pairs:
                r = contrast(fg, bg)
                if r < need:
                    bad.append(f'{name}: {what} {fg} trên {bg} = {r:.2f} < {need}')
        self.assertEqual(bad, [])


if __name__ == '__main__':
    unittest.main()
