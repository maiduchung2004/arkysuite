"""Giao diện bo tròn: phần trong suốt ở 4 góc ảnh nút / ô nhập / khung hiện màu `background` của style, nên màu đó phải
luôn bằng màu nền nơi đặt widget ở mọi trạng thái (17/11: theme 'clam' đổi nền khi nút bị khoá / rê chuột -> vệt trắng ở
4 góc nút Pause / Stop). Không đụng tới game thật."""
import sys
import tkinter as tk
from collections import Counter

from _common import report, ui_data, widgets
import app
from ui_style import bar_icon, hex_rgb, mix, rounded_rect


def contrast(a, b):
    """Tỉ lệ tương phản WCAG giữa 2 màu hex."""
    def lum(h):
        v = [x / 255 for x in hex_rgb(h)]
        v = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in v]
        return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def centre(img):
    """Màu điểm giữa một tk.PhotoImage."""
    return tuple(img.get(img.width() // 2, img.height() // 2))


def on_button(a):
    """Nút góc đang bật (IconBar, 07/12) của tool `a`, đo trên ảnh đã vẽ: layout riêng, cả nút tô màu nhấn (rê chuột:
    accent_hover), biểu tượng màu accent_fg; biểu tượng trên màu tô và màu tô trên nền tương phản >= 3:1 (nút đang bật
    nhận ra trước hết nhờ màu tô). Mất layout thì ttk lặng lẽ lùi về nút thường, còn biểu tượng màu accent_fg nằm trên
    nền panel gần như biến mất."""
    c = a.palette()
    try:
        layout = str(a.style.layout('On.Icon.TButton')[0][0])
        drawn = [centre(a.skin.images[k]) for k in ('IconOn.btn', 'IconOn.btn_hover', 'icon_bell_on')]
    except (tk.TclError, KeyError) as e:
        return False, repr(e)
    want = [hex_rgb(c[k]) for k in ('accent', 'accent_hover', 'accent_fg')]
    near = all(max(abs(x - y) for x, y in zip(d, w)) <= 2 for d, w in zip(drawn, want))
    ratios = contrast(c['accent_fg'], c['accent']), contrast(c['accent'], c['bg'])
    return layout == 'IconOn.button' and near and min(ratios) >= 3, f'{layout} {drawn} {ratios[0]:.2f} {ratios[1]:.2f}'


def ink_color(img):
    """Màu phần nét của một tk.PhotoImage: màu hay gặp nhất trong các điểm ảnh không trong suốt."""
    seen = Counter(tuple(img.get(x, y)) for y in range(img.height()) for x in range(img.width())
                   if not img.transparency_get(x, y))
    return seen.most_common(1)[0][0] if seen else None


def mask_icons(a):
    """Biểu tượng Báo lỗi / Góp ý (con bọ) của nhóm nút liên kết (08/12): đủ 4 màu (thường / bật / tắt / khoá) như các nút
    góc khác, màu thường là màu biểu tượng thường (pha fg với muted), không ép màu chữ như logo GitHub. Nút Góp ý (bong
    bóng thoại) đã gộp vào nút con bọ (12/12): không còn vẽ ảnh icon_comment."""
    c, im = a.palette(), a.skin.images
    normal = hex_rgb(mix(c['fg'], c['muted'], 0.3))
    try:
        missing = [f'icon_bug{t}' for t in ('', '_on', '_off', '_dis') if f'icon_bug{t}' not in im]
        extra = [k for k in im if k.startswith('icon_comment')]
        got = {k: ink_color(im[f'icon_{k}']) for k in ('bug', 'github')}
    except KeyError as e:
        return False, f'thiếu ảnh {e}'

    def near(color, want):
        return color is not None and max(abs(x - y) for x, y in zip(color, want)) <= 2
    ok = not missing and not extra and near(got['bug'], normal) and near(got['github'], hex_rgb(c['fg']))
    return ok, f'thiếu {missing} thừa {extra} màu {got} thường={normal}'


def image_name(w):
    """Tên ảnh đang gắn vào nhãn (Tk trả về tuple các Tcl object)."""
    img = w.cget('image')
    return ' '.join(map(str, img)) if isinstance(img, tuple) else str(img)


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
            surfaces = {'bg': ('TButton', 'Accent.TButton', 'Row.TButton', 'Danger.TButton', 'Icon.TButton', 'On.Icon.TButton',
                               'TCombobox', 'TNotebook.Tab', 'Card.TFrame', 'ok.Pill.TLabel', 'warn.Pill.TLabel'),
                        'card': ('Card.TButton', 'Card.TLabel', 'TEntry', 'Bad.TEntry', 'Card.TCombobox',
                                 'TCheckbutton', 'Switch.TCheckbutton', 'A2.Switch.TCheckbutton')}
            wrong = [(st, state, s.lookup(st, 'background', state)) for key, styles in surfaces.items()
                     for st in styles for state in STATES
                     if str(s.lookup(st, 'background', state)).lower() != c[key].lower()]
            results.append((f'nền {theme}: màu 4 góc của nút / ô nhập / ô chọn / tab / khung / nhãn = màu nền ở mọi '
                            f'trạng thái (khoá, rê chuột, bấm...)', not wrong, str(wrong[:4])))
            # nút ⓘ sau "Vị trí bấm ngẫu nhiên" (17/12: ui_style.info_button, vùng bấm 24 x 24, đi tới được bằng Tab, rê
            # chuột: ⓘ màu nhấn + chú thích "Show explanation"); ⓘ cạnh tiêu đề Vật phẩm đã bỏ (Đại ca 18/12)
            im = a.skin.images
            want_image = f"{im['info']} active {im['info_hover']}"
            icons = [w for w in widgets(a.root) if w.winfo_class() == 'TButton' and str(w.cget('style')) == 'Info.TButton']
            got = [image_name(w) for w in icons]
            focus = [str(w.cget('takefocus')) for w in icons]
            a.root.update()
            small = [w for w in icons if w.winfo_ismapped() and min(w.winfo_width(), w.winfo_height()) < a.skin.px(24)]
            results.append((f'nền {theme}: 1 nút ⓘ (Info.TButton), ảnh ⓘ / ⓘ màu nhấn khi rê chuột, nhận Tab, vùng bấm '
                            f'>= 24 px', len(icons) == 1 and set(got) == {want_image}
                            and set(focus) <= {'', '1', 'ttk::takefocus'} and not small, f'{got} {focus} nhỏ {len(small)}'))
            # mép ảnh nửa trong suốt không bị pha đen (25/11: vệt đen ở góc nút / khung)
            img = rounded_rect(40, 24, 8, c['accent'])
            edge = img[(img[..., 3] > 30) & (img[..., 3] < 225)]
            dark = (edge[:, :3].max(axis=1) < 0.8 * max(hex_rgb(c['accent']))).mean() if len(edge) else 1
            results.append((f'nền {theme}: mép bo tròn giữ đúng màu (không pha đen)', dark == 0, f'{dark:.0%} điểm ảnh mép bị tối'))
            results.append((f'nền {theme}: nút góc đang bật tô cả nút màu nhấn, biểu tượng màu accent_fg, đủ tương phản',
                            *on_button(a)))
            results.append((f'nền {theme}: biểu tượng Báo lỗi / Góp ý (con bọ) đủ 4 màu, màu thường như các nút góc khác '
                            f'(logo GitHub vẫn màu chữ), không còn bong bóng thoại', *mask_icons(a)))
            a.toggle_theme()                        # đổi màu nền lúc tool đang mở: nút đang bật theo màu của nền mới
            a.root.update_idletasks()               # không update(): hẹn giờ poll của tool cũ sẽ chạy sau khi tool bị đóng
            results.append((f'nền {theme} rồi đổi màu nền lúc đang mở: nút góc đang bật vẫn đúng', *on_button(a)))
            a.root.destroy()
    finally:
        app.GameWindow.find, app.App.setup_hotkey, app.SETTINGS = real
    # biểu tượng tắt = biểu tượng bật có gạch chéo (không chỉ khác màu): giữ phần lớn nét, phần gạch đủ thấy
    for on, off in (('bell', 'bell_off'), ('pin', 'pin_off')):
        a_ink, b_ink = (bar_icon(k, 36, '#000000')[..., 3] > 128 for k in (on, off))
        kept = (a_ink & b_ink).sum() / max(1, a_ink.sum())
        changed = (a_ink ^ b_ink).sum() / max(1, (a_ink | b_ink).sum())
        results.append((f'biểu tượng {off}: vẫn là {on} nhưng có gạch chéo', kept >= 0.5 and changed >= 0.2,
                        f'giữ {kept:.0%} nét, đổi {changed:.0%}'))
    # Báo lỗi / Góp ý (con bọ): đậm và to gần bằng trái tim Ủng hộ đứng cạnh, nằm giữa ô
    def shape(kind):
        ink = bar_icon(kind, 36, '#000000')[..., 3] / 255
        ys, xs = (ink > 0.5).nonzero()
        return ink.mean(), max(xs.max() - xs.min(), ys.max() - ys.min()) + 1, (xs.min() + xs.max()) / 2, (ys.min() + ys.max()) / 2
    try:
        heart = shape('heart')
        weight, span, x, y = shape('bug')
        ok = (0.75 <= weight / heart[0] <= 1.25 and 0.85 <= span / heart[1] <= 1.15
              and max(abs(x - 17.5), abs(y - 17.5)) <= 1.5)
        results.append(('biểu tượng bug: đậm, to gần bằng trái tim Ủng hộ và nằm giữa ô', ok,
                        f'độ đậm {weight / heart[0]:.2f}, cỡ {span}/{heart[1]} px, tâm ({x}, {y})'))
    except Exception as e:                          # bản cũ: chưa có mặt nạ con bọ
        results.append(('biểu tượng bug vẽ được từ mặt nạ', False, repr(e)))
    return report(results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
