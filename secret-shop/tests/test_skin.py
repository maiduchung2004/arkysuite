"""Giao diện bo tròn: phần trong suốt ở 4 góc ảnh nút / ô nhập / khung hiện màu `background` của style, nên màu đó phải
luôn bằng màu nền nơi đặt widget ở mọi trạng thái (17/11: theme 'clam' đổi nền khi nút bị khoá / rê chuột -> vệt trắng ở
4 góc nút Pause / Stop). Không đụng tới game thật."""
import sys

from _common import report, ui_data
import app
from ui_style import hex_rgb, rounded_rect


def image_name(w):
    """Tên ảnh đang gắn vào nhãn (Tk trả về tuple các Tcl object)."""
    img = w.cget('image')
    return ' '.join(map(str, img)) if isinstance(img, tuple) else str(img)


def all_widgets(w):
    out = [w]
    for child in w.winfo_children():
        out += all_widgets(child)
    return out

STATES = ([], ['disabled'], ['active'], ['pressed'], ['focus'], ['selected'], ['readonly'], ['hover'],
          ['readonly', 'focus'], ['active', 'selected'], ['disabled', 'selected'])


def main():
    results = []
    real = app.GameWindow.find, app.App.setup_hotkey, app.SETTINGS
    app.GameWindow.find = lambda self: False
    try:
        for theme in ('dark', 'light'):
            ui_data({'language': 'en', 'theme': theme})
            a = app.App()
            c, s = a.palette(), a.style
            surfaces = {'bg': ('TButton', 'Accent.TButton', 'Warn.TButton', 'Danger.TButton', 'Icon.TButton',
                               'TCombobox', 'TNotebook.Tab', 'Card.TFrame', 'ok.Pill.TLabel', 'warn.Pill.TLabel'),
                        'card': ('Card.TButton', 'Card.TLabel', 'TEntry', 'Bad.TEntry', 'Card.TCombobox',
                                 'TCheckbutton', 'Switch.TCheckbutton', 'A2.Switch.TCheckbutton')}
            wrong = [(st, state, s.lookup(st, 'background', state)) for key, styles in surfaces.items()
                     for st in styles for state in STATES
                     if str(s.lookup(st, 'background', state)).lower() != c[key].lower()]
            results.append((f'nền {theme}: màu 4 góc của nút / ô nhập / ô chọn / tab / khung / nhãn = màu nền ở mọi '
                            f'trạng thái (khoá, rê chuột, bấm...)', not wrong, str(wrong[:4])))
            # biểu tượng ⓘ cạnh tiêu đề mục Giới hạn / Tuỳ chọn (thay nút ? / i, 25/11)
            icons = [w for w in all_widgets(a.root) if w.winfo_class() == 'TLabel'
                     and image_name(w) == str(a.skin.images['info'])]
            icons_ok = len(icons) == 2
            if icons_ok:
                icons[0].event_generate('<Enter>')
                hover = image_name(icons[0]) == str(a.skin.images['info_hover'])
                icons[0].event_generate('<Leave>')
                back = image_name(icons[0]) == str(a.skin.images['info'])
            results.append((f'nền {theme}: 2 biểu tượng ⓘ, rê chuột đổi màu rồi trở lại',
                            icons_ok and hover and back, f'{len(icons)} biểu tượng'))
            # mép ảnh nửa trong suốt không bị pha đen (25/11: vệt đen ở góc nút / khung)
            img = rounded_rect(40, 24, 8, c['accent'])
            edge = img[(img[..., 3] > 30) & (img[..., 3] < 225)]
            dark = (edge[:, :3].max(axis=1) < 0.8 * max(hex_rgb(c['accent']))).mean() if len(edge) else 1
            results.append((f'nền {theme}: mép bo tròn giữ đúng màu (không pha đen)', dark == 0, f'{dark:.0%} điểm ảnh mép bị tối'))
            a.root.destroy()
    finally:
        app.GameWindow.find, app.App.setup_hotkey, app.SETTINGS = real
    return report(results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
