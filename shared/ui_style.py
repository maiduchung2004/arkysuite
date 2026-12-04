"""Ảnh bo tròn cho giao diện (nút, công tắc, ô tích, khung): vẽ lúc chạy bằng OpenCV theo bảng màu và độ phóng màn
hình, rồi gắn vào ttk làm "image element". Không cần file ảnh hay thư viện giao diện nào khác.
Phần trong suốt của ảnh hiện màu `background` của style, nên mỗi vùng nền (nền cửa sổ / nền khung) chỉ cần đặt
`background` đúng, không phải vẽ ảnh riêng."""
import base64
import ctypes
import tkinter as tk
import winsound

import cv2
import numpy as np

SS = 4          # vẽ to gấp 4 rồi thu nhỏ: viền mịn
# gold: nút chính (Start), thanh tiến độ, tab đang chọn; accent (xanh Arky): công tắc, ô tích, chữ nổi bật. Giữ khớp với PALETTES trong hub.py
PALETTES = {
    'light': {'bg': '#f5f3fc', 'panel': '#ffffff', 'card': '#ffffff', 'hover': '#e8e4f7', 'fg': '#1c1640', 'muted': '#615b84', 'disabled': '#a29dbb',
              'border': '#cbc5e3', 'accent': '#2359b3', 'accent_fg': '#ffffff', 'accent_hover': '#1b4a98', 'ok': '#146b30', 'bad': '#b5263d',
              'warn': '#8c4a00', 'gold': '#f5b21a', 'gold_fg': '#1c1640', 'gold_hover': '#e3a00a',
              'slot': '#79aee2'},                               # slot: nền ô pre-ban của Draft Helper (None = màu mặc định)
    'dark': {'bg': '#181336', 'panel': '#282154', 'card': '#211b48', 'hover': '#362e6c', 'fg': '#f0f0fc', 'muted': '#aaa8d0', 'disabled': '#7671a2',
             'border': '#5d549a', 'accent': '#8fcbff', 'accent_fg': '#181336', 'accent_hover': '#b5deff', 'ok': '#81d8a5', 'bad': '#ff8d93',
             'warn': '#ffb766', 'gold': '#ffc83d', 'gold_fg': '#181336', 'gold_hover': '#ffd873', 'slot': None}}
THEME_SYMBOL = {'light': '☾', 'dark': '☀'}     # nút đổi màu nền: đang Sáng -> mặt trăng, đang Tối -> mặt trời


def dark_title_bar(window, dark):
    """Thanh tiêu đề tối / sáng (Windows 10 2004+), cùng màu nền cửa sổ (Windows 11); không hỗ trợ thì bỏ qua."""
    try:
        window.update_idletasks()
        hwnd, value = ctypes.windll.user32.GetParent(window.winfo_id()), ctypes.c_int(int(dark))
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(value), ctypes.sizeof(value))
        r, g, b = hex_rgb(PALETTES['dark' if dark else 'light']['bg'])
        value = ctypes.c_int(r | g << 8 | b << 16)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(value), ctypes.sizeof(value))       # DWMWA_CAPTION_COLOR
        ctypes.windll.user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x37)      # chỉ vẽ lại khung, không lấy focus
    except (OSError, AttributeError):
        pass


def flash_taskbar(hwnd):
    """Nhấp nháy biểu tượng trên taskbar tới khi người dùng mở cửa sổ (để biết tool đã dừng)."""
    class FLASHWINFO(ctypes.Structure):
        _fields_ = [('cbSize', ctypes.c_uint), ('hwnd', ctypes.c_void_p), ('dwFlags', ctypes.c_uint),
                    ('uCount', ctypes.c_uint), ('dwTimeout', ctypes.c_uint)]
    try:
        info = FLASHWINFO(ctypes.sizeof(FLASHWINFO), hwnd, 0x3 | 0xC, 0, 0)   # FLASHW_ALL | FLASHW_TIMERNOFG
        ctypes.windll.user32.FlashWindowEx(ctypes.byref(info))
    except (OSError, AttributeError):
        pass


def play_sound(ok):
    try:
        winsound.PlaySound('SystemAsterisk' if ok else 'SystemExclamation', winsound.SND_ALIAS | winsound.SND_ASYNC)
    except RuntimeError:
        pass


def on_screen(pos):
    """Vị trí (x, y) đã lưu còn nằm trên màn hình hiện tại (màn hình phụ có thể đã rút ra)."""
    if not (isinstance(pos, (list, tuple)) and len(pos) == 2):
        return False
    left, top, width, height = (ctypes.windll.user32.GetSystemMetrics(n) for n in (76, 77, 78, 79))
    return left <= pos[0] < left + width - 100 and top <= pos[1] < top + height - 100


def hex_rgb(color):
    color = color.lstrip('#')
    return tuple(int(color[i:i + 2], 16) for i in (0, 2, 4))


def mix(a, b, t):
    """Màu giữa a và b (t = 0 -> a, 1 -> b), dạng '#rrggbb'."""
    ra, rb = hex_rgb(a), hex_rgb(b)
    return '#' + ''.join(f'{round(x + (y - x) * t):02x}' for x, y in zip(ra, rb))


def _rounded_mask(w, h, r, inset=0.0):
    """Mặt nạ (0..1) hình chữ nhật bo góc bán kính r, thụt vào `inset` điểm ảnh, ở độ phân giải SS lần."""
    W, H = w * SS, h * SS
    i, R = int(round(inset * SS)), max(0, int(round((r - inset) * SS)))
    m = np.zeros((H, W), np.uint8)
    x0, y0, x1, y1 = i, i, W - 1 - i, H - 1 - i
    if x1 <= x0 or y1 <= y0:
        return m
    R = min(R, (x1 - x0) // 2, (y1 - y0) // 2)
    cv2.rectangle(m, (x0 + R, y0), (x1 - R, y1), 255, -1)
    cv2.rectangle(m, (x0, y0 + R), (x1, y1 - R), 255, -1)
    for cx, cy in ((x0 + R, y0 + R), (x1 - R, y0 + R), (x0 + R, y1 - R), (x1 - R, y1 - R)):
        cv2.circle(m, (cx, cy), R, 255, -1, cv2.LINE_AA)
    return m


def _compose(w, h, layers):
    """layers: [(mặt nạ SS lần, màu)] vẽ chồng lên nhau -> ảnh RGBA w x h."""
    rgb = np.zeros((h * SS, w * SS, 3), np.float32)
    alpha = np.zeros((h * SS, w * SS), np.float32)
    for mask, color in layers:
        a = mask.astype(np.float32) / 255
        rgb = rgb * (1 - a[..., None]) + np.array(hex_rgb(color), np.float32) * a[..., None]
        alpha = alpha + a * (1 - alpha)
    # rgb ở đây đã nhân sẵn với alpha (vẽ chồng lên nền đen trong suốt): thu nhỏ ở dạng này rồi chia lại cho alpha.
    # Để nguyên thì điểm ảnh nửa trong suốt ở mép bị pha đen 2 lần -> vệt đen ở góc nút / khung (25/11).
    small = cv2.resize(np.dstack([rgb, alpha * 255]), (w, h), interpolation=cv2.INTER_AREA)
    a = small[..., 3:] / 255
    small[..., :3] = np.where(a > 0, small[..., :3] / np.maximum(a, 1e-6), 0)
    return small


def rounded_rect(w, h, r, fill, border=None, bw=1.0):
    """Ảnh chữ nhật bo góc: nền `fill`, viền `border` dày `bw`."""
    outer = _rounded_mask(w, h, r)
    if not border:
        return _compose(w, h, [(outer, fill)])
    return _compose(w, h, [(outer, border), (_rounded_mask(w, h, r, bw), fill)])


def stretch(img, bx, by, W=None, H=None):
    """Kéo dài phần giữa (đồng màu) của ảnh 9 mảnh tới rộng W / cao H, giữ nguyên viền bx / by. Tk lát phần giữa
    bằng cách vẽ lặp lại: phần giữa chỉ vài điểm ảnh thì mỗi khung lớn phải vẽ hàng nghìn mảnh (17/11: đổi màu nền
    mất 1.1s, mở tool 2.3s); phần giữa đủ lớn thì chỉ vẽ một mảnh."""
    h, w = img.shape[:2]
    if W and W > w:
        img = np.concatenate([img[:, :bx], np.repeat(img[:, bx:bx + 1], W - 2 * bx, axis=1), img[:, w - bx:]], axis=1)
    if H and H > h:
        img = np.concatenate([img[:by], np.repeat(img[by:by + 1], H - 2 * by, axis=0), img[h - by:]], axis=0)
    return img


def switch(w, h, pos, track, knob, border=None, gap=0):
    """Công tắc gạt: rãnh bo tròn + núm tròn; `pos` 0 = tắt (núm bên trái) .. 1 = bật (núm bên phải), số lẻ ở giữa là
    khung hình lúc núm đang trượt. `gap`: khoảng trống trong suốt bên phải."""
    layers = [(_rounded_mask(w, h, h / 2), border or track)]
    if border:
        layers.append((_rounded_mask(w, h, h / 2, 1.0), track))
    knob_mask = np.zeros((h * SS, w * SS), np.uint8)
    rad = (h / 2 - max(2.0, h * 0.18)) * SS
    cx = (h / 2 + (w - h) * pos) * SS
    cv2.circle(knob_mask, (int(cx), int(h / 2 * SS)), int(rad), 255, -1, cv2.LINE_AA)
    layers.append((knob_mask, knob))
    img = _compose(w, h, layers)
    return np.pad(img, ((0, 0), (0, gap), (0, 0))) if gap else img


def checkbox(size, on, fill, border, mark, gap=0, bw=1.3):
    """Ô tích vuông bo góc; khi chọn: tô `fill` và vẽ dấu ✓ màu `mark`."""
    r = size * 0.22
    if on:
        layers = [(_rounded_mask(size, size, r), fill)]
        m = np.zeros((size * SS, size * SS), np.uint8)
        pts = np.array([[0.25, 0.52], [0.43, 0.70], [0.76, 0.33]]) * size * SS
        cv2.polylines(m, [pts.astype(np.int32)], False, 255, max(1, int(size * 0.13 * SS)), cv2.LINE_AA)
        layers.append((m, mark))
    else:
        layers = [(_rounded_mask(size, size, r), border), (_rounded_mask(size, size, r, bw), fill)]
    img = _compose(size, size, layers)
    return np.pad(img, ((0, 0), (0, gap), (0, 0))) if gap else img


def chevron(w, h, color, gap=0, thick=1.4):
    """Mũi tên "v" của ô chọn. `gap`: khoảng trống trong suốt bên phải."""
    m = np.zeros((h * SS, w * SS), np.uint8)
    pts = np.array([[0.15, 0.3], [0.5, 0.72], [0.85, 0.3]]) * [w * SS, h * SS]
    cv2.polylines(m, [pts.astype(np.int32)], False, 255, max(1, int(thick * SS)), cv2.LINE_AA)
    img = _compose(w, h, [(m, color)])
    return np.pad(img, ((0, 0), (0, gap), (0, 0))) if gap else img


def info_icon(size, color, ring=1.2):
    """Biểu tượng ⓘ (vòng tròn mảnh + chữ i) cho nút giải thích cạnh tiêu đề mục."""
    S = size * SS
    ring_mask = np.zeros((S, S), np.uint8)
    c = (S - 1) / 2
    cv2.circle(ring_mask, (int(c), int(c)), int(c - ring * SS / 2), 255, max(1, int(ring * SS)), cv2.LINE_AA)
    glyph = np.zeros((S, S), np.uint8)
    stem = max(1, int(size * 0.13 * SS))
    cv2.circle(glyph, (int(c), int(S * 0.30)), int(stem * 0.62), 255, -1, cv2.LINE_AA)        # chấm
    cv2.line(glyph, (int(c), int(S * 0.45)), (int(c), int(S * 0.73)), 255, stem, cv2.LINE_AA)  # thân
    return _compose(size, size, [(np.maximum(ring_mask, glyph), color)])


def thumb(w, h, bar, color):
    """Con trượt thanh cuộn: thanh bo tròn rộng `bar` ở giữa ảnh rộng `w`."""
    img = rounded_rect(bar, h, bar / 2, color)
    left = (w - bar) // 2
    return np.pad(img, ((0, 0), (left, w - bar - left), (0, 0)))


def underline(w, h, line, color):
    """Tab đang chọn: gạch chân dày `line` ở đáy ảnh, phần trên trong suốt."""
    img = np.zeros((h, w, 4), np.float32)
    img[h - line:, :, :3] = hex_rgb(color)
    img[h - line:, :, 3] = 255
    return img


def png_data(rgba):
    bgra = np.clip(rgba, 0, 255).astype(np.uint8)[..., [2, 1, 0, 3]]
    return base64.b64encode(cv2.imencode('.png', bgra)[1].tobytes())


class Skin:
    """Tạo / cập nhật ảnh và element ttk cho bảng màu hiện tại. Gọi `apply(palette)` mỗi lần đổi màu nền."""

    BUTTONS = ('', 'Accent.', 'Danger.')              # kiểu nút: thường / chính / dừng
    PILLS = ('muted', 'accent', 'ok', 'warn', 'bad')  # màu nhãn trạng thái (khoá trong bảng màu)
    SWITCH_FRAMES = 4                                  # khung hình núm công tắc đang trượt (app.slide_switch)

    def __init__(self, root, style):
        self.root, self.style = root, style
        self.scale = root.winfo_fpixels('1i') / 96
        self.images = {}
        self.colors = None
        self.created = False

    def px(self, n):
        return max(1, int(round(n * self.scale)))

    def _put(self, name, rgba):
        data = png_data(rgba)
        if name in self.images:
            self.images[name].configure(data=data)
        else:
            self.images[name] = tk.PhotoImage(master=self.root, name=f'skin_{name}', data=data)
        return self.images[name]

    def apply(self, c):
        if c == self.colors:                # lúc mở tool, hàm này được gọi hai lần với cùng bảng màu
            return
        self.colors, px = c, self.px
        # nút: 4 trạng thái cho mỗi kiểu
        r = px(5)
        size = 2 * r + px(8)
        colors = {
            '': (c['panel'], c['hover'], c['border'], mix(c['panel'], c['border'], 0.8)),
            'Accent.': (c['gold'], c['gold_hover'], c['gold_hover'], None),
            'Danger.': (c['bad'], mix(c['bad'], c['fg'], 0.15), mix(c['bad'], c['fg'], 0.25), None),
        }
        b = r + px(2)

        def button(fill, border):           # vẽ nhỏ rồi kéo phần giữa ra: Tk chỉ phải vẽ 1 mảnh (xem stretch)
            return stretch(rounded_rect(size, size, r, fill, border), b, b, px(320), px(64))
        disabled = button(mix(c['bg'], c['panel'], 0.5), mix(c['bg'], c['border'], 0.5))
        for kind, (normal, hover, pressed, border) in colors.items():
            self._put(f'{kind}btn', button(normal, border))
            self._put(f'{kind}btn_hover', button(hover, border))
            self._put(f'{kind}btn_pressed', button(pressed, border))
            self._put(f'{kind}btn_disabled', disabled)
        # khung bo góc (mục bên trái, ô số liệu bên phải)
        cr = px(8)
        csize = 2 * cr + px(8)
        cb_ = cr + px(2)
        self._put('card', stretch(rounded_rect(csize, csize, cr, c['card'], mix(c['card'], c['border'], 0.55)),
                                  cb_, cb_, px(720), px(300)))
        # công tắc (Tuỳ chọn) và ô tích (Vật phẩm cần mua)
        sw, sh, gap = px(30), px(16), px(7)
        off_track = mix(c['card'], c['border'], 0.25)
        self._put('sw_on', switch(sw, sh, True, c['accent'], c['accent_fg'], gap=gap))
        for i in range(1, self.SWITCH_FRAMES + 1):      # núm đang trượt: vị trí và màu ở giữa tắt <-> bật
            t = i / (self.SWITCH_FRAMES + 1)
            track, knob, edge = mix(off_track, c['accent'], t), mix(c['muted'], c['accent_fg'], t), mix(c['muted'],
                                                                                                     c['accent'], t)
            self._put(f'sw_anim{i}', switch(sw, sh, t, track, knob, edge, gap=gap))
        self._put('sw_on_hover', switch(sw, sh, True, c['accent_hover'], c['accent_fg'], gap=gap))
        self._put('sw_off', switch(sw, sh, False, off_track, c['muted'], c['muted'], gap=gap))
        self._put('sw_off_hover', switch(sw, sh, False, mix(off_track, c['border'], 0.5), c['fg'], c['fg'], gap=gap))
        self._put('sw_on_disabled', switch(sw, sh, True, c['disabled'], c['card'], gap=gap))
        self._put('sw_off_disabled', switch(sw, sh, False, c['card'], c['disabled'], c['disabled'], gap=gap))
        cb, gap = px(16), px(6)
        self._put('cb_on', checkbox(cb, True, c['accent'], c['accent'], c['accent_fg'], gap))
        self._put('cb_on_hover', checkbox(cb, True, c['accent_hover'], c['accent_hover'], c['accent_fg'], gap))
        self._put('cb_off', checkbox(cb, False, c['card'], c['muted'], None, gap))
        self._put('cb_off_hover', checkbox(cb, False, c['hover'], c['fg'], None, gap))
        self._put('cb_on_disabled', checkbox(cb, True, c['disabled'], c['disabled'], c['card'], gap))
        self._put('cb_off_disabled', checkbox(cb, False, c['card'], c['disabled'], None, gap))
        # ô nhập / ô chọn bo góc: viền sáng màu nhấn khi đang gõ, viền đỏ khi nhập sai
        fr = px(4)
        fsize = 2 * fr + px(8)
        fb = fr + px(2)
        field_border = mix(c['card'], c['border'], 0.8)

        def field(fill, border, bw=1.0):
            return stretch(rounded_rect(fsize, fsize, fr, fill, border, bw), fb, fb, px(240), px(48))
        self._put('field', field(c['panel'], field_border))
        self._put('field_hover', field(c['panel'], mix(field_border, c['fg'], 0.3)))
        self._put('field_focus', field(c['panel'], c['accent'], 1.6))
        self._put('field_disabled', field(mix(c['bg'], c['card'], 0.5), mix(c['card'], c['border'], 0.4)))
        self._put('field_bad', field(c['panel'], c['bad'], 1.6))
        self._put('chevron', chevron(px(10), px(6), c['muted'], gap=px(7)))
        self._put('chevron_disabled', chevron(px(10), px(6), c['disabled'], gap=px(7)))
        # biểu tượng ⓘ cạnh tiêu đề mục (bấm để xem giải thích): xám nhạt, rê chuột thì màu nhấn
        self._put('info', info_icon(px(14), c['muted']))
        self._put('info_hover', info_icon(px(14), c['accent']))
        # thanh cuộn mảnh (không mũi tên) và tab có gạch chân
        tb = px(6)
        self._put('thumb', stretch(thumb(px(12), px(24), px(6), mix(c['panel'], c['muted'], 0.45)), 0, tb, None,
                                   px(400)))
        self._put('thumb_hover', stretch(thumb(px(12), px(24), px(6), mix(c['panel'], c['muted'], 0.8)), 0, tb, None,
                                         px(400)))
        self._put('tab', stretch(underline(px(12), px(12), px(2), c['bg']), px(4), 0, px(160)))
        self._put('tab_hover', stretch(underline(px(12), px(12), px(2), c['border']), px(4), 0, px(160)))
        self._put('tab_selected', stretch(underline(px(12), px(12), px(2), c['gold']), px(4), 0, px(160)))
        # nhãn trạng thái dạng viên thuốc: nền nhạt cùng màu chữ
        ph = px(22)
        for key in self.PILLS:
            self._put(f'pill_{key}', stretch(rounded_rect(ph + px(8), ph, ph / 2, mix(c['bg'], c[key], 0.16)),
                                             ph // 2, 0, px(240)))
        if not self.created:
            self._create(r, cr, fr, ph)
            self.created = True

    def _create(self, r, cr, fr, ph):
        s, im, px = self.style, self.images, self.px
        # ô nhập (Bad.TEntry: viền đỏ khi nhập sai) và ô chọn
        fb = fr + px(2)
        for prefix, normal, focus in (('', 'field', 'field_focus'), ('Bad.', 'field_bad', 'field_bad')):
            s.element_create(f'{prefix}Round.field', 'image', im[normal], ('disabled', im['field_disabled']),
                             ('focus', im[focus]), ('hover', im['field_hover'] if not prefix else im[normal]),
                             border=fb, padding=px(2), width=0, height=0, sticky='nsew')
            s.layout(f'{prefix}TEntry', [(f'{prefix}Round.field', {'sticky': 'nswe', 'children': [
                ('Entry.padding', {'sticky': 'nswe', 'children': [('Entry.textarea', {'sticky': 'nswe'})]})]})])
        s.element_create('Chevron.arrow', 'image', im['chevron'], ('disabled', im['chevron_disabled']), sticky='')
        s.layout('TCombobox', [('Round.field', {'sticky': 'nswe', 'children': [
            ('Chevron.arrow', {'side': 'right', 'sticky': ''}),
            ('Combobox.padding', {'sticky': 'nswe', 'children': [('Combobox.textarea', {'sticky': 'nswe'})]})]})])
        # thanh cuộn: chỉ rãnh + con trượt bo tròn
        s.element_create('Thin.thumb', 'image', im['thumb'], ('pressed', im['thumb_hover']),
                         ('active', im['thumb_hover']), border=(0, px(6), 0, px(6)), height=0, sticky='ns')
        s.layout('Vertical.TScrollbar', [('Vertical.Scrollbar.trough', {'sticky': 'ns', 'children': [
            ('Thin.thumb', {'expand': '1', 'sticky': 'nswe'})]})])
        # tab: gạch chân màu nhấn ở tab đang chọn
        s.element_create('Underline.tab', 'image', im['tab'], ('selected', im['tab_selected']),
                         ('active', im['tab_hover']), border=(px(4), px(2), px(4), px(4)), width=0, height=0,
                         sticky='nsew')
        s.layout('TNotebook.Tab', [('Underline.tab', {'sticky': 'nswe', 'children': [
            ('Notebook.padding', {'side': 'top', 'sticky': 'nswe', 'children': [
                ('Notebook.label', {'side': 'top', 'sticky': ''})]})]})])
        # nhãn trạng thái: '<màu>.Pill.TLabel'
        for key in self.PILLS:
            s.element_create(f'{key}.pill', 'image', im[f'pill_{key}'], border=(ph // 2, ph // 2 - 1),
                             padding=(px(10), px(2)), width=0, sticky='nsew')
            s.layout(f'{key}.Pill.TLabel', [(f'{key}.pill', {'sticky': 'nswe', 'children': [
                ('Label.padding', {'sticky': 'nswe', 'children': [('Label.label', {'sticky': 'nswe'})]})]})])
        border = r + self.px(2)
        for kind in self.BUTTONS:
            s.element_create(f'{kind}Round.button', 'image', im[f'{kind}btn'],
                             ('disabled', im[f'{kind}btn_disabled']), ('pressed', im[f'{kind}btn_pressed']),
                             ('active', im[f'{kind}btn_hover']), border=border, padding=self.px(2), width=0,
                             height=0, sticky='nsew')
            s.layout(f'{kind}TButton', [(f'{kind}Round.button', {'sticky': 'nsew', 'children': [
                ('Button.padding', {'sticky': 'nsew', 'children': [('Button.label', {'sticky': 'nsew'})]})]})])
        s.element_create('Round.card', 'image', im['card'], border=cr + self.px(2), padding=0, width=0, height=0,
                         sticky='nsew')
        s.layout('Card.TFrame', [('Round.card', {'sticky': 'nsew'})])
        for name, prefix in (('Switch', 'sw'), ('Check', 'cb')):
            s.element_create(f'{name}.indicator', 'image', im[f'{prefix}_off'],
                             ('disabled', 'selected', im[f'{prefix}_on_disabled']),
                             ('disabled', im[f'{prefix}_off_disabled']),
                             ('active', 'selected', im[f'{prefix}_on_hover']), ('selected', im[f'{prefix}_on']),
                             ('active', im[f'{prefix}_off_hover']), sticky='')
        switches = [('Switch.TCheckbutton', 'Switch.indicator')]
        for i in range(1, self.SWITCH_FRAMES + 1):      # 'A<i>.Switch.TCheckbutton': khung hình lúc núm đang trượt
            s.element_create(f'SwitchA{i}.indicator', 'image', im[f'sw_anim{i}'], sticky='')
            switches.append((f'A{i}.Switch.TCheckbutton', f'SwitchA{i}.indicator'))
        for style, ind in switches + [('TCheckbutton', 'Check.indicator')]:
            s.layout(style, [('Checkbutton.padding', {'sticky': 'nsew', 'children': [
                (ind, {'side': 'left', 'sticky': ''}),
                ('Checkbutton.label', {'side': 'left', 'sticky': 'nsew'})]})])
