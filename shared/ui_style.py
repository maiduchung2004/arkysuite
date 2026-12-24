"""Ảnh bo tròn cho giao diện (nút, công tắc, ô tích, khung): vẽ lúc chạy bằng OpenCV theo bảng màu và độ phóng màn
hình, rồi gắn vào ttk làm "image element". Không cần file ảnh hay thư viện giao diện nào khác.
Phần trong suốt của ảnh hiện màu `background` của style, nên mỗi vùng nền (nền cửa sổ / nền khung) chỉ cần đặt
`background` đúng, không phải vẽ ảnh riêng. Riêng 3 biểu tượng GitHub / Báo lỗi (gồm cả Góp ý) / Ủng hộ lấy mặt nạ từ
assets/icon_*.png."""
import base64
import ctypes
import os
import sys
import tkinter as tk
import winsound
from tkinter import font as tkfont
from tkinter import ttk

import cv2
import numpy as np

import support
from flat_menu import round_popup
from numfmt import NO_DATA
from theme import PALETTES

SS = 4
THEME_ICON = {'light': 'moon', 'dark': 'sun'}
BAR_ICONS = ('bell', 'bell_off', 'pin', 'pin_off', 'shrink', 'expand', 'sun', 'moon', 'pause', 'play', 'github', 'heart', 'bug')
MASK_ICONS = ('github', 'heart', 'bug')
ASSETS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'assets')
FONT = 'Segoe UI'
FONT_BODY = (FONT, -12)
FONT_STRONG = (FONT + ' Semibold', -14)
FONT_HEADING = ('Be Vietnam Pro SemiBold', -15)
FONT_FILES = ('BeVietnamPro-SemiBold.ttf',)
_fonts_loaded = False
FONT_VALUE = (FONT + ' Semibold', -20)
MARGIN = (16, 8, 16, 8)
CARD_PAD = (16, 8, 16, 8)
CARD_GAP = 4
BTN_GAP = 8
BAR_GAP = 4
TITLE_GAP = 8
TILE_PAD = (12, 8, 12, 8)
INSET = 12
PANE_PAD = 3
ICON_TINT = 0.18
ICON_TINT_HOVER = 0.28
LEFT_COL = 296
COL_GAP = 16
ADV_FIELD_W = 120
LINK_GAP = 12
STATUS_DOT = '● '
FOCUS_CLASSES = ('TButton', 'TCheckbutton', 'TRadiobutton')


def font_px(spec, scale):
    """FONT_* (cỡ âm = điểm ảnh ở 100 %) -> cùng font ở độ phóng `scale` của màn hình; phần sau cỡ (vd 'underline') giữ
    nguyên."""
    return (spec[0], -max(1, round(-spec[1] * scale))) + tuple(spec[2:])


def status_text(text):
    """Chữ nhãn trạng thái của mọi tool: một chấm + chữ, vd '● Đang chạy'."""
    return STATUS_DOT + text


def track_keyboard_focus(root):
    """Viền focus chỉ hiện khi người dùng đi bằng Tab / Shift+Tab, không hiện sau khi bấm chuột (như Windows và
    :focus-visible của web). Widget nhận focus bằng phím được gắn trạng thái 'user1'; element Round.focus của Skin chỉ hiện
    viền ở trạng thái đó. Skin gọi một lần cho mỗi cửa sổ gốc."""
    by = {'key': False}

    def mark(widget):
        try:
            if widget.winfo_class() in FOCUS_CLASSES:
                widget.state(['user1' if by['key'] else '!user1'])
        except (AttributeError, tk.TclError):
            pass

    def focus_in(event):
        try:
            root.after_idle(mark, event.widget)
        except tk.TclError:
            pass
    for virtual in ('<<NextWindow>>', '<<PrevWindow>>'):
        root.bind_all(virtual, lambda e: by.update(key=True), add='+')
    root.bind_all('<ButtonPress>', lambda e: by.update(key=False), add='+')
    root.bind_all('<FocusIn>', focus_in, add='+')


def dark_title_bar(window, dark):
    """Thanh tiêu đề tối / sáng (Windows 10 2004+), cùng màu nền cửa sổ (Windows 11); không hỗ trợ thì bỏ qua."""
    import report
    report.title_bar(window, PALETTES['dark' if dark else 'light'])


def load_fonts():
    """Nạp các phông đi kèm (FONT_FILES) cho riêng tiến trình này (FR_PRIVATE: không cài vào Windows, không cần quyền
    quản trị). Gọi được nhiều lần, chỉ nạp một lần."""
    global _fonts_loaded
    if not _fonts_loaded:
        _fonts_loaded = True
        for name in FONT_FILES:
            ctypes.windll.gdi32.AddFontResourceExW(os.path.join(ASSETS, name), 0x10, 0)


def apply_base_styles(style, c, font=FONT):
    """Phần ttk.Style chung của mọi tool (gọi trong apply_theme, sau theme_use('clam') và Skin.apply): style gốc '.',
    nhãn, tiêu đề thẻ, khung bo góc, nút (cả nút ⓘ), ô nhập, ô chọn trong thẻ, nhãn trạng thái dạng viên thuốc, dải nút
    cùng màu nhật ký (Log.*), khung bo góc của tab (Pane.TFrame). Mỗi tool thêm style riêng sau đó, nhưng không đặt lại
    Section.TLabel hay Info.TButton."""
    s = style
    scale = s.master.winfo_fpixels('1i') / 96

    def fnt(spec):
        return font_px(spec, scale)
    s.configure('.', background=c['bg'], foreground=c['fg'], fieldbackground=c['panel'], bordercolor=c['border'],
                lightcolor=c['bg'], darkcolor=c['bg'], troughcolor=c['hover'], insertcolor=c['fg'],
                selectbackground=c['accent'], selectforeground=c['accent_fg'],
                font=fnt((font,) + FONT_BODY[1:]))
    s.map('.', foreground=[('disabled', c['disabled'])])
    for name in ('.', 'TButton', 'TEntry', 'TCombobox', 'TNotebook.Tab'):
        s.map(name, background=[])
    s.configure('TLabel', background=c['bg'], foreground=c['fg'])
    s.configure('Card.TFrame', background=c['bg'])
    s.configure('Pane.TFrame', background=c['bg'])
    s.configure('Card.Pane.TFrame', background=c['card'])
    s.configure('TNotebook', background=c['bg'], tabmargins=0)
    s.configure('CardInner.TFrame', background=c['card'])
    s.configure('Card.TLabel', background=c['card'], foreground=c['fg'])
    load_fonts()
    heading = FONT_HEADING if FONT_HEADING[0] in tkfont.families(s.master) else FONT_STRONG
    s.configure('Section.TLabel', background=c['card'], foreground=c['accent'], font=fnt(heading), borderwidth=0,
                padding=(0, -round(scale), 0, 0))
    s.configure('TitleNote.TLabel', background=c['card'], foreground=c['muted'], borderwidth=0, padding=0)
    s.configure('NoData.CardValue.TLabel', foreground=c['muted'])
    s.configure('Log.TFrame', background=c['panel'])
    s.configure('Log.Muted.TLabel', background=c['panel'], foreground=c['muted'])
    for key in Skin.PILLS:
        s.configure(f'{key}.Pill.TLabel', background=c['bg'], foreground=c[key], padding=0,
                    font=fnt((font + ' Semibold', -12)))
    s.configure('TButton', background=c['bg'], foreground=c['fg'], padding=(7, 1), width=0)
    s.map('TButton', foreground=[('disabled', c['disabled'])])
    s.configure('Card.TButton', background=c['card'])
    s.configure('Log.TButton', background=c['panel'])
    s.configure('Icon.TButton', padding=(5, 4))
    s.layout('Info.TButton', [('Button.background', {'sticky': 'nswe', 'children': [('Round.focus', {
        'sticky': 'nswe', 'children': [('Button.padding', {'sticky': 'nswe', 'children': [
            ('Button.label', {'sticky': 'nswe'})]})]})]})])
    s.configure('Info.TButton', background=c['card'], padding=max(1, round(4 * scale)))
    s.configure('TEntry', background=c['card'], foreground=c['fg'], insertcolor=c['fg'], padding=(4, 1))
    s.configure('Card.TCombobox', background=c['card'])
    s.configure('TCheckbutton', background=c['card'], foreground=c['fg'], padding=(0, 2, 0, 1))
    s.map('TCheckbutton', background=[('active', c['card'])], foreground=[('disabled', c['disabled'])])


def title_note(head):
    """Nhãn chữ nhỏ ở góc phải hàng tiêu đề thẻ (vd "Mua tối đa"), cùng đường chân chữ với tiêu đề (Section.TLabel to
    hơn): neo đáy rồi nâng lên đúng phần chân chữ (descent) tiêu đề dài hơn. Tính từ FONT_HEADING / FONT_BODY (như
    apply_base_styles) nên gọi được cả trước apply_theme."""
    load_fonts()
    scale = head.winfo_fpixels('1i') / 96
    heading = FONT_HEADING if FONT_HEADING[0] in tkfont.families(head) else FONT_STRONG

    def descent(spec):
        return tkfont.Font(root=head, font=font_px(spec, scale)).metrics('descent')
    label = ttk.Label(head, style='TitleNote.TLabel')
    label.pack(side='right', anchor='s', pady=(0, max(0, descent(heading) - descent(FONT_BODY))))
    return label


def show_value(label, text):
    """Chữ của số lớn trong thẻ số liệu (CardValue.TLabel): dấu NO_DATA khi chưa có số liệu dùng màu phụ, có số thì về màu
    chữ thường."""
    label.configure(text=text, style='NoData.CardValue.TLabel' if text == NO_DATA else 'CardValue.TLabel')


def color_dropdown(box, c):
    """Tô danh sách thả xuống của ô chọn `box` (Listbox riêng của Tk, không theo ttk.Style) theo bảng màu c, bo góc khi hiện."""
    popdown = box.tk.call('ttk::combobox::PopdownWindow', box)
    box.tk.call(f'{popdown}.f.l', 'configure', '-background', c['panel'], '-foreground', c['fg'],
                '-selectbackground', c['accent'], '-selectforeground', c['accent_fg'])
    box.popdown_edge = c['border']
    if not box.tk.call('bind', popdown, '<Map>'):
        shown = box.register(lambda: round_popup(int(box.tk.call('winfo', 'id', popdown), 16), box.popdown_edge))
        box.tk.call('bind', popdown, '<Map>', shown)


def flash_taskbar(hwnd, count=0):
    """Nhấp nháy biểu tượng trên taskbar. count=0: tới khi người dùng mở cửa sổ (để biết tool đã dừng); count>0: nháy
    đúng `count` lần rồi thôi (chỉ gọi người dùng một lần, không phải lỗi)."""
    class FLASHWINFO(ctypes.Structure):
        _fields_ = [('cbSize', ctypes.c_uint), ('hwnd', ctypes.c_void_p), ('dwFlags', ctypes.c_uint),
                    ('uCount', ctypes.c_uint), ('dwTimeout', ctypes.c_uint)]
    flags = 0x3 if count else 0x3 | 0xC
    try:
        info = FLASHWINFO(ctypes.sizeof(FLASHWINFO), hwnd, flags, count, 0)
        ctypes.windll.user32.FlashWindowEx(ctypes.byref(info))
    except (OSError, AttributeError):
        pass


def attention(hwnd, sound=True):
    """Gọi người dùng một lần khi tool đang chờ họ (vd. chưa thấy cửa sổ game): nháy taskbar 3 lần và phát
    assets/attention.wav (một nốt nhẹ, khác âm chạy xong / lỗi; make_sounds.py). `sound`: theo công tắc âm báo của tool."""
    flash_taskbar(hwnd, count=3)
    if sound:
        play_file(os.path.join(ASSETS, 'attention.wav'))


def animations_on():
    """Windows đang bật hiệu ứng chuyển động (Cài đặt > Trợ năng > Hiệu ứng hình ảnh > Hiệu ứng hoạt ảnh,
    SPI_GETCLIENTAREAANIMATION). Tắt thì công tắc đổi ngay, không trượt. Không đọc được: coi như bật."""
    flag = ctypes.c_int(1)
    try:
        if ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(flag), 0):
            return bool(flag.value)
    except (OSError, AttributeError):
        pass
    return True


SWITCH_DELAYS = (16, 20, 28, 36)


def slide_switch(widget, on):
    """Núm công tắc `widget` (ttk.Checkbutton kiểu Switch) trượt sang bật (on) / tắt qua Skin.SWITCH_FRAMES khung hình
    trong ~100 ms. Bấm liên tục: huỷ lượt trượt cũ rồi trượt từ đầu theo trạng thái mới. Windows tắt hiệu ứng: đổi ngay."""
    job = getattr(widget, '_slide_job', None)
    if job:
        try:
            widget.after_cancel(job)
        except tk.TclError:
            pass
    widget._slide_job = None
    frames = Skin.SWITCH_FRAMES

    def step(i):
        try:
            if i >= frames:
                widget._slide_job = None
                widget.config(style='Switch.TCheckbutton')
                return
            widget.config(style=f'A{i + 1 if on else frames - i}.Switch.TCheckbutton')
            widget._slide_job = widget.after(SWITCH_DELAYS[i], step, i + 1)
        except tk.TclError:
            pass
    step(frames if not animations_on() else 0)


def play_file(path):
    """Phát một file WAV, không chờ. SND_NODEFAULT: thiếu file thì không phát tiếng mặc định của Windows. Trả về False khi
    không phát được."""
    try:
        winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        return True
    except RuntimeError:
        return False


def play_sound(ok):
    """Âm báo chạy xong (ok) / dừng vì lỗi: assets/done.wav, assets/error.wav (make_sounds.py), không dùng âm của Windows:
    tuỳ máy, âm báo lỗi của Windows có khi để trống (im lặng) và hay trùng với âm báo xong. Thiếu file: tiếng bíp của Windows."""
    if not play_file(os.path.join(ASSETS, 'done.wav' if ok else 'error.wav')):
        try:
            winsound.MessageBeep(winsound.MB_ICONASTERISK if ok else winsound.MB_ICONHAND)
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


def rounded_ring(size, r, color):
    """Ảnh size x size: chỉ có viền bo góc dày 1 px, giữa trong suốt."""
    return _compose(size, size, [(cv2.subtract(_rounded_mask(size, size, r), _rounded_mask(size, size, r, 1.0)), color)])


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


def checkbox(size, on, fill, border, mark, gap=0):
    """Ô tích vuông bo góc; khi chọn: tô `fill` và vẽ dấu ✓ màu `mark`."""
    r = size * 0.22
    if on:
        layers = [(_rounded_mask(size, size, r), fill)]
        m = np.zeros((size * SS, size * SS), np.uint8)
        pts = np.array([[0.25, 0.52], [0.43, 0.70], [0.76, 0.33]]) * size * SS
        cv2.polylines(m, [pts.astype(np.int32)], False, 255, max(1, int(size * 0.13 * SS)), cv2.LINE_AA)
        layers.append((m, mark))
    else:
        layers = [(_rounded_mask(size, size, r), border), (_rounded_mask(size, size, r, 1.0), fill)]
    img = _compose(size, size, layers)
    return np.pad(img, ((0, 0), (0, gap), (0, 0))) if gap else img


def chevron(w, h, color, gap=0, thick=1.4):
    """Mũi tên "v" của ô chọn. `gap`: khoảng trống trong suốt bên phải."""
    m = np.zeros((h * SS, w * SS), np.uint8)
    pts = np.array([[0.15, 0.3], [0.5, 0.72], [0.85, 0.3]]) * [w * SS, h * SS]
    cv2.polylines(m, [pts.astype(np.int32)], False, 255, max(1, int(thick * SS)), cv2.LINE_AA)
    img = _compose(w, h, [(m, color)])
    return np.pad(img, ((0, 0), (0, gap), (0, 0))) if gap else img


def info_icon(size, color, ring=1.0):
    """Biểu tượng ⓘ (vòng tròn mảnh + chữ i) căn giữa tuyệt đối theo toạ độ thực cho nút giải thích cạnh tiêu đề mục."""
    S = size * SS
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32)
    c = (S - 1) / 2.0
    dx = xx - c
    half_ring = ring * SS / 2.0
    r_mid = c - half_ring
    ring_d = np.abs(np.hypot(dx, yy - c) - r_mid) - half_ring
    ring_a = np.clip(0.5 - ring_d, 0.0, 1.0)
    stem_r = max(0.5, size * 0.042 * SS)
    dot_r = max(0.6, size * 0.048 * SS)
    dot_y = c - size * 0.215 * SS
    dot_d = np.hypot(dx, yy - dot_y) - dot_r
    stem_y0 = c - size * 0.03 * SS
    stem_y1 = c + size * 0.23 * SS
    stem_d = np.hypot(dx, yy - np.clip(yy, stem_y0, stem_y1)) - stem_r
    glyph_a = np.clip(0.5 - np.minimum(dot_d, stem_d), 0.0, 1.0)
    mask = np.clip(np.maximum(ring_a, glyph_a) * 255.0, 0, 255).astype(np.uint8)
    return _compose(size, size, [(mask, color)])


def _slash(m, p, stroke, S):
    """Gạch chéo 'tắt' dùng chung cho 'bell_off' và 'pin_off': nét mảnh 7%, khe hở 10% mỗi bên."""
    slash = max(1, int(round(0.07 * S)))
    cv2.line(m, p(0.1, 0.1), p(0.9, 0.9), 0, slash + 2 * int(round(0.10 * S)), cv2.LINE_AA)
    stroke([(0.13, 0.13), (0.87, 0.87)], slash)


_MASK_PNG_CACHE = {}
_BAR_MASK_CACHE = {}


def _tint_mask(alpha, color):
    """Tô màu `color` lên mặt nạ alpha (h, w) uint8/float32 -> ảnh RGBA float32; khớp _compose 1 lớp."""
    h, w = alpha.shape
    out = np.zeros((h, w, 4), np.float32)
    a = alpha.astype(np.float32)
    nz = a > 0
    out[nz, :3] = hex_rgb(color)
    out[:, :, 3] = a
    return out


def _bar_mask(kind, size):
    """Mặt nạ alpha (size, size) của biểu tượng thanh công cụ: vẽ vector / đọc PNG đúng 1 lần cho mọi màu."""
    key = (kind, size)
    cached = _BAR_MASK_CACHE.get(key)
    if cached is not None:
        return cached
    if kind in MASK_ICONS:
        raw = _MASK_PNG_CACHE.get(kind)
        if raw is None:
            raw = cv2.imdecode(np.fromfile(os.path.join(ASSETS, f'icon_{kind}.png'), np.uint8), cv2.IMREAD_UNCHANGED)[..., 3]
            _MASK_PNG_CACHE[kind] = raw
        res = cv2.resize(raw, (size, size), interpolation=cv2.INTER_AREA)
        _BAR_MASK_CACHE[key] = res
        return res
    S = size * SS
    m = np.zeros((S, S), np.uint8)
    lw = max(1, int(round(0.11 * S)))

    def p(x, y):
        return int(round(x * S)), int(round(y * S))

    def stroke(points, width=lw):
        pts = [p(*q) for q in points]
        cv2.polylines(m, [np.array(pts, np.int32)], False, 255, width, cv2.LINE_AA)
        for q in pts:
            cv2.circle(m, q, width // 2, 255, -1, cv2.LINE_AA)

    if kind in ('bell', 'bell_off'):
        dome = cv2.ellipse2Poly(p(0.5, 0.47), (int(0.25 * S), int(0.30 * S)), 0, 180, 360, 5)
        body = np.vstack([[p(0.15, 0.77)], [p(0.25, 0.63)], dome, [p(0.75, 0.63)], [p(0.85, 0.77)]]).astype(np.int32)
        cv2.fillPoly(m, [body], 255, cv2.LINE_AA)
        cv2.circle(m, p(0.5, 0.86), int(0.08 * S), 255, -1, cv2.LINE_AA)
        cv2.circle(m, p(0.5, 0.15), int(0.055 * S), 255, -1, cv2.LINE_AA)
        if kind == 'bell_off':
            _slash(m, p, stroke, S)
    elif kind in ('pin', 'pin_off'):
        cv2.fillPoly(m, [np.array([p(0.31, 0.10), p(0.69, 0.10), p(0.69, 0.21), p(0.31, 0.21)], np.int32)], 255,
                     cv2.LINE_AA)
        cv2.fillPoly(m, [np.array([p(0.39, 0.21), p(0.61, 0.21), p(0.63, 0.46), p(0.37, 0.46)], np.int32)], 255,
                     cv2.LINE_AA)
        cv2.fillPoly(m, [np.array([p(0.37, 0.46), p(0.63, 0.46), p(0.79, 0.59), p(0.21, 0.59)], np.int32)], 255,
                     cv2.LINE_AA)
        stroke([(0.5, 0.59), (0.5, 0.93)], max(1, int(round(0.075 * S))))
        if kind == 'pin_off':
            _slash(m, p, stroke, S)
    elif kind == 'shrink':
        a, b = 0.16, 0.38
        for sx, sy in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
            def f(x, y):
                return (x if sx > 0 else 1 - x), (y if sy > 0 else 1 - y)
            stroke([f(a, b), f(b, b), f(b, a)])
    elif kind == 'expand':
        stroke([(0.40, 0.30), (0.16, 0.30), (0.16, 0.84), (0.70, 0.84), (0.70, 0.60)])
        stroke([(0.44, 0.56), (0.84, 0.16)])
        stroke([(0.58, 0.16), (0.84, 0.16), (0.84, 0.42)])
    elif kind == 'pause':
        for x in (0.34, 0.66):
            stroke([(x, 0.22), (x, 0.78)], max(1, int(round(0.16 * S))))
    elif kind == 'play':
        tri = [(0.32, 0.2), (0.8, 0.5), (0.32, 0.8)]
        cv2.fillPoly(m, [np.array([p(*q) for q in tri], np.int32)], 255, cv2.LINE_AA)
        stroke(tri + [tri[0]])
    elif kind == 'sun':
        cv2.circle(m, p(0.5, 0.5), int(0.19 * S), 255, -1, cv2.LINE_AA)
        for i in range(8):
            ang = i * np.pi / 4
            c, s = np.cos(ang), np.sin(ang)
            stroke([(0.5 + 0.32 * c, 0.5 + 0.32 * s), (0.5 + 0.43 * c, 0.5 + 0.43 * s)],
                   max(1, int(round(0.09 * S))))
    elif kind == 'moon':
        cv2.circle(m, p(0.46, 0.54), int(0.37 * S), 255, -1, cv2.LINE_AA)
        cv2.circle(m, p(0.66, 0.36), int(0.31 * S), 0, -1, cv2.LINE_AA)
    elif kind == 'trash':
        stroke([(0.14, 0.25), (0.86, 0.25)])
        stroke([(0.37, 0.25), (0.40, 0.12), (0.60, 0.12), (0.63, 0.25)], max(1, int(round(0.09 * S))))
        stroke([(0.24, 0.35), (0.30, 0.89), (0.70, 0.89), (0.76, 0.35)])
        for top, bottom in (((0.43, 0.45), (0.44, 0.77)), ((0.57, 0.45), (0.56, 0.77))):
            stroke([top, bottom], max(1, int(round(0.08 * S))))
    res = cv2.resize(m, (size, size), interpolation=cv2.INTER_AREA)
    _BAR_MASK_CACHE[key] = res
    return res


def bar_icon(kind, size, color):
    """Biểu tượng nét đậm cho 4 nút góc trên bên phải: 'bell' / 'bell_off' (âm báo bật / tắt), 'pin' / 'pin_off' (ghim / bỏ ghim),
    'shrink' (thu gọn: 4 góc hướng vào), 'expand' (mở lại cửa sổ đầy đủ: khung có mũi tên chỉ ra), 'sun' / 'moon' (đổi màu
    nền); thêm 'pause' / 'play' cho thanh theo dõi nhỏ; 'github' (Invertocat), 'heart' (Ủng hộ) lấy từ Octicons (MIT); 'bug'
    (Báo lỗi / Góp ý: con bọ bug_report) lấy từ Material Symbols (Apache 2.0), vẽ sẵn thành mặt nạ 256 px trong
    assets/icon_<kind>.png."""
    return _tint_mask(_bar_mask(kind, size), color)


def arrow_icon(size, color, down):
    """Chevron mảnh bo tròn đầu (› / ⌄) của mục gập / mở (Expander), đồng bộ với icon ⓘ và Android."""
    S = size * SS
    m = np.zeros((S, S), np.uint8)
    pts = ([(0.22, 0.36), (0.50, 0.64), (0.78, 0.36)] if down
           else [(0.36, 0.22), (0.64, 0.50), (0.36, 0.78)])
    pts_arr = np.array([(x * S, y * S) for x, y in pts], np.float32)
    thick = max(1, int(round(1.5 * SS * (size / 12))))
    for (x1, y1), (x2, y2) in zip(pts_arr, pts_arr[1:]):
        cv2.line(m, (int(round(x1)), int(round(y1))), (int(round(x2)), int(round(y2))), 255, thick, cv2.LINE_AA)
    return _compose(size, size, [(m, color)])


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
    return base64.b64encode(cv2.imencode('.png', bgra, [cv2.IMWRITE_PNG_COMPRESSION, 1])[1].tobytes())


class Skin:
    """Tạo / cập nhật ảnh và element ttk cho bảng màu hiện tại. Gọi `apply(palette)` mỗi lần đổi màu nền."""

    BUTTONS = ('', 'Accent.', 'Danger.')
    PILLS = ('muted', 'accent', 'ok', 'warn', 'bad')
    SWITCH_FRAMES = 4
    ITEM_ICON_SIZES = (16, 20, 24, 32, 40, 48)

    def __init__(self, root, style):
        self.root, self.style = root, style
        self.scale = root.winfo_fpixels('1i') / 96
        self.images = {}
        self.colors = None
        self.created = False
        self._drawn = {}
        self._item_icons = {}
        track_keyboard_focus(root)

    def px(self, n):
        return max(1, int(round(n * self.scale)))

    def pad(self, values):
        """Một bộ khoảng cách (vd MARGIN, CARD_PAD) theo độ phóng màn hình."""
        return tuple(self.px(n) for n in values)

    def pane(self, parent, style='Pane.TFrame'):
        """Khung bo góc nền panel cho nhật ký và bảng lịch sử; chừa PANE_PAD quanh mép để widget bên trong không che mất góc."""
        return ttk.Frame(parent, style=style, padding=self.px(PANE_PAD))

    def font(self, spec):
        """FONT_BODY / FONT_STRONG / FONT_VALUE (hay một bộ (họ font, cỡ âm, ...) khác) theo độ phóng màn hình."""
        return font_px(spec, self.scale)

    @staticmethod
    def button_fills(c):
        """Nền nút theo kiểu: {kiểu: (thường, rê chuột, đang bấm)}."""
        return {'': (c['panel'], c['hover'], c['border']),
                'Accent.': (c['gold'], c['gold_hover'], c['gold_hover']),
                'Danger.': (c['bad'], mix(c['bad'], c['fg'], 0.15), mix(c['bad'], c['fg'], 0.25)),
                'IconOn.': (mix(c['bg'], c['accent'], ICON_TINT),) + (mix(c['bg'], c['accent'], ICON_TINT_HOVER),) * 2}

    def bar_image(self, kind):
        """Ảnh biểu tượng `kind` (BAR_ICONS) cho một nút, kèm ảnh mờ khi nút bị khoá."""
        return self.images[f'icon_{kind}'], 'disabled', self.images[f'icon_{kind}_dis']

    def item_icon(self, assets, name, size, gap=0, box=None, lead=0):
        """Icon tài nguyên (<assets>/ui) ở cỡ làm sẵn gần nhất với `size` theo độ phóng màn hình, thêm `gap` điểm ảnh trong
        suốt bên phải (khoảng cách tới chữ) và `lead` bên trái. `box`: đặt icon giữa một ô rộng cố định (để các dòng
        chữ đứng sau icon thẳng hàng dù icon rộng hẹp khác nhau). Thiếu file thì trả về '' (giao diện vẫn chạy, chỉ
        không có icon)."""
        key = (assets, name, size, gap, box, lead)
        if key not in self._item_icons:
            px = min(self.ITEM_ICON_SIZES, key=lambda n: abs(n - size * self.scale))
            try:
                img = tk.PhotoImage(master=self.root, file=os.path.join(assets, 'ui', f'{name}_{px}.png'))
                if gap or box or lead:
                    width = max(img.width(), round(box * px / size)) if box else img.width()
                    left = round(lead * self.scale)
                    padded = tk.PhotoImage(master=self.root, width=left + width + round(gap * self.scale), height=img.height())
                    padded.tk.call(padded, 'copy', img, '-to', left + (width - img.width()) // 2, 0)
                    img = padded
            except tk.TclError:
                img = ''
            self._item_icons[key] = img
        return self._item_icons[key]

    def _put_data(self, name, data):
        self._drawing[name] = data
        if name in self.images:
            self.images[name].configure(data=data)
        else:
            self.images[name] = tk.PhotoImage(master=self.root, name=f'skin_{name}', data=data)
        return self.images[name]

    def _put(self, name, rgba):
        return self._put_data(name, png_data(rgba))

    def apply(self, c):
        if c == self.colors:
            return
        self.colors, px = c, self.px
        Tip.colors = c
        self._styles(c)
        palette = tuple(sorted(c.items()))
        if palette in self._drawn:
            for name, data in self._drawn[palette].items():
                self.images[name].configure(data=data)
            return
        self._drawing = {}
        r = px(4)
        size = 2 * r + px(8)
        borders = {'': mix(c['panel'], c['border'], 0.8)}
        hover_borders = {**borders, 'IconOn.': c['accent']}
        b = r + px(2)

        def button(fill, border):
            return stretch(rounded_rect(size, size, r, fill, border), b, b, px(320), px(64))
        disabled_data = png_data(button(mix(c['bg'], c['panel'], 0.5), mix(c['bg'], c['border'], 0.5)))
        for kind, (normal, hover, pressed) in self.button_fills(c).items():
            self._put(f'{kind}btn', button(normal, borders.get(kind)))
            border = hover_borders.get(kind)
            self._put(f'{kind}btn_hover', button(hover, border))
            self._put(f'{kind}btn_pressed', button(pressed, border))
            self._put_data(f'{kind}btn_disabled', disabled_data)
        for kind, color in (('', c['accent']), ('Accent.', c['gold_fg']), ('Danger.', c['accent_fg'])):
            self._put(f'{kind}ring', stretch(rounded_ring(size, r - px(2), color), b, b, px(320), px(64)))
        self._put('ring_none', np.zeros((size, size, 4), np.float32))
        self._put('icon_btn', np.zeros((size, size, 4), np.float32))
        cr = px(8)
        csize = 2 * cr + px(8)
        cb_ = cr + px(2)
        self._put('card', stretch(rounded_rect(csize, csize, cr, c['card'], c['card_line']),
                                  cb_, cb_, px(720), px(300)))
        self._put('pane', stretch(rounded_rect(csize, csize, cr, c['panel'], c['card_line']),
                                  cb_, cb_, px(720), px(300)))
        sw, sh, gap = px(30), px(16), px(7)
        off_track = mix(c['card'], c['border'], 0.25)
        field_border = mix(c['card'], c['muted'], 0.75)
        self._put('sw_on', switch(sw, sh, True, c['accent'], c['accent_fg'], gap=gap))
        for i in range(1, self.SWITCH_FRAMES + 1):
            t = i / (self.SWITCH_FRAMES + 1)
            track, knob, edge = (mix(a, b, t) for a, b in ((off_track, c['accent']), (c['muted'], c['accent_fg']),
                                                           (field_border, c['accent'])))
            self._put(f'sw_anim{i}', switch(sw, sh, t, track, knob, edge, gap=gap))
        self._put('sw_on_hover', switch(sw, sh, True, c['accent_hover'], c['accent_fg'], gap=gap))
        self._put('sw_off', switch(sw, sh, False, off_track, c['muted'], field_border, gap=gap))
        self._put('sw_off_hover', switch(sw, sh, False, mix(off_track, c['border'], 0.5), c['fg'], c['fg'], gap=gap))
        self._put('sw_on_disabled', switch(sw, sh, True, c['disabled'], c['card'], gap=gap))
        self._put('sw_off_disabled', switch(sw, sh, False, c['card'], c['disabled'], c['disabled'], gap=gap))
        cb, gap = px(16), px(6)
        self._put('cb_on', checkbox(cb, True, c['accent'], c['accent'], c['accent_fg'], gap))
        self._put('cb_on_hover', checkbox(cb, True, c['accent_hover'], c['accent_hover'], c['accent_fg'], gap))
        self._put('cb_off', checkbox(cb, False, c['card'], field_border, None, gap))
        self._put('cb_off_hover', checkbox(cb, False, c['hover'], c['fg'], None, gap))
        self._put('cb_on_disabled', checkbox(cb, True, c['disabled'], c['disabled'], c['card'], gap))
        self._put('cb_off_disabled', checkbox(cb, False, c['card'], c['disabled'], None, gap))
        fr = px(4)
        fsize = 2 * fr + px(8)
        fb = fr + px(2)

        def field(fill, border, bw=1.0):
            return stretch(rounded_rect(fsize, fsize, fr, fill, border, bw), fb, fb, px(240), px(48))
        self._put('field', field(c['panel'], field_border))
        self._put('field_hover', field(c['panel'], mix(field_border, c['fg'], 0.3)))
        self._put('field_focus', field(c['panel'], c['accent'], 1.6))
        self._put('field_disabled', field(mix(c['bg'], c['card'], 0.5), mix(c['card'], c['border'], 0.4)))
        self._put('field_bad', field(c['panel'], c['bad'], 1.6))
        self._put('chevron', chevron(px(10), px(6), c['muted'], gap=px(7)))
        sr = r
        ssize, sb = 2 * sr + px(8), sr + px(2)
        track = mix(c['card'], c['bg'], 0.6)

        def seg(fill, border=None):
            return stretch(rounded_rect(ssize, ssize, sr, fill, border), sb, sb, px(240), px(48))
        self._put('seg_track', seg(track, c['card_line']))
        self._put('seg_on', seg(c['panel'], c['accent']))
        self._put('seg_off', seg(track))
        self._put('seg_off_hover', seg(mix(track, c['panel'], 0.45)))
        self._put('seg_on_disabled', seg(mix(track, c['panel'], 0.4), mix(track, c['accent'], 0.5)))
        self._put('chevron_disabled', chevron(px(10), px(6), c['disabled'], gap=px(7)))
        self._put('info', info_icon(px(14), c['muted']))
        self._put('info_hover', info_icon(px(14), c['accent']))
        tones = {'': mix(c['fg'], c['muted'], 0.3), '_on': c['accent'], '_off': c['muted'], '_dis': c['disabled']}
        for kind in BAR_ICONS:
            for suffix, color in tones.items():
                self._put(f'icon_{kind}{suffix}', bar_icon(kind, px(18), color))
        self._put('icon_github', bar_icon('github', px(18), c['fg']))
        for name, color in (('', mix(c['fg'], c['muted'], 0.3)), ('_dis', c['disabled'])):
            self._put(f'btn_trash{name}', np.pad(bar_icon('trash', px(14), color), ((0, 0), (0, px(5)), (0, 0))))
        self._put('arrow_right', arrow_icon(px(12), c['muted'], False))
        self._put('arrow_down', arrow_icon(px(12), c['muted'], True))
        tb = px(6)
        self._put('thumb', stretch(thumb(px(12), px(24), px(6), mix(c['panel'], c['muted'], 0.7)), 0, tb, None,
                                   px(400)))
        self._put('thumb_hover', stretch(thumb(px(12), px(24), px(6), mix(c['panel'], c['muted'], 0.9)), 0, tb, None,
                                         px(400)))
        self._put('thumb_none', np.zeros((px(24), px(12), 4), np.float32))
        self._put('tab', stretch(underline(px(12), px(12), px(2), c['bg']), px(4), 0, px(160)))
        self._put('tab_hover', stretch(underline(px(12), px(12), px(2), c['border']), px(4), 0, px(160)))
        self._put('tab_selected', stretch(underline(px(12), px(12), px(2), c['accent']), px(4), 0, px(160)))
        bh = px(6)
        self._put('pbar_trough', stretch(rounded_rect(px(24), bh, bh / 2, c['hover']), px(3), 0, px(400)))
        self._put('pbar', stretch(rounded_rect(px(24), bh, bh / 2, c['accent']), px(3), 0, px(400)))
        ph = px(22)
        for key in self.PILLS:
            self._put(f'pill_{key}', stretch(rounded_rect(ph + px(8), ph, ph / 2, mix(c['bg'], c[key], 0.12)),
                                             ph // 2, 0, px(240)))
        self._drawn[palette] = self._drawing
        if not self.created:
            self._create(r, cr, fr, ph)
            self.created = True

    def _styles(self, c):
        """Style chữ theo bảng màu (không cần ảnh)."""
        px = self.px
        self.style.configure('Seg.TRadiobutton', foreground=c['muted'], background=mix(c['card'], c['bg'], 0.6),
                             font=self.font(FONT_BODY), anchor='center', padding=(px(11), px(1)))
        self.style.configure('SegTrack.TFrame', background=c['card'])
        self.style.map('Seg.TRadiobutton', foreground=[('disabled', c['disabled']), ('selected', c['fg']),
                                                       ('active', c['fg'])])
        self.style.configure('Hint.TLabel', background=c['panel'], foreground=c['hint'], font=self.font(FONT_BODY),
                             borderwidth=0, padding=0)
        self.style.configure('HintOff.TLabel', background=mix(c['bg'], c['card'], 0.5), foreground=c['disabled'],
                             font=self.font(FONT_BODY), borderwidth=0, padding=0)
        self.style.configure('Link.TLabel', background=c['card'], foreground=c['muted'], font=self.font(FONT_BODY))

    def _create(self, r, cr, fr, ph):
        s, im, px = self.style, self.images, self.px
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
        s.element_create('Thin.thumb', 'image', im['thumb'], ('disabled', im['thumb_none']),
                         ('pressed', im['thumb_hover']), ('active', im['thumb_hover']), border=(0, px(6), 0, px(6)),
                         height=0, sticky='ns')
        s.layout('Vertical.TScrollbar', [('Vertical.Scrollbar.trough', {'sticky': 'ns', 'children': [
            ('Thin.thumb', {'expand': '1', 'sticky': 'nswe'})]})])
        s.element_create('Run.trough', 'image', im['pbar_trough'], border=(px(3), 0), sticky='ew')
        s.element_create('Run.pbar', 'image', im['pbar'], border=(px(3), 0), sticky='nswe')
        s.layout('Run.Horizontal.TProgressbar', [('Run.trough', {'sticky': 'ew', 'children': [
            ('Run.pbar', {'side': 'left', 'sticky': 'ns'})]})])
        s.element_create('Underline.tab', 'image', im['tab'], ('selected', im['tab_selected']),
                         ('active', im['tab_hover']), border=(px(4), px(2), px(4), px(4)), width=0, height=0,
                         sticky='nsew')
        s.layout('TNotebook', [])
        s.layout('TNotebook.Tab', [('Underline.tab', {'sticky': 'nswe', 'children': [
            ('Notebook.padding', {'side': 'top', 'sticky': 'nswe', 'children': [
                ('Notebook.label', {'side': 'top', 'sticky': ''})]})]})])
        for key in self.PILLS:
            s.element_create(f'{key}.pill', 'image', im[f'pill_{key}'], border=(ph // 2, ph // 2 - 1),
                             padding=(px(10), px(2)), width=0, sticky='nsew')
            s.layout(f'{key}.Pill.TLabel', [(f'{key}.pill', {'sticky': 'nswe', 'children': [
                ('Label.padding', {'sticky': 'nswe', 'children': [('Label.label', {'sticky': 'nswe'})]})]})])
        border = r + self.px(2)

        def label(focus=''):
            node = ('Button.padding', {'sticky': 'nsew', 'children': [('Button.label', {'sticky': 'nsew'})]})
            return [(focus, {'sticky': 'nsew', 'children': [node]})] if focus else [node]
        for kind in self.BUTTONS:
            for prefix, states in (('', ('focus', 'user1')), ('Dlg.', ('focus',))):
                s.element_create(f'{prefix}{kind}Round.focus', 'image', im['ring_none'], (*states, '!disabled', im[f'{kind}ring']),
                                 border=border, padding=1, width=0, height=0, sticky='nsew')
            s.element_create(f'{kind}Round.button', 'image', im[f'{kind}btn'],
                             ('disabled', im[f'{kind}btn_disabled']), ('pressed', im[f'{kind}btn_pressed']),
                             ('active', im[f'{kind}btn_hover']), border=border, padding=self.px(2), width=0,
                             height=0, sticky='nsew')
            for prefix in ('', 'Dlg.'):
                s.layout(f'{prefix}{kind}TButton', [(f'{kind}Round.button', {
                    'sticky': 'nsew', 'children': label(f'{prefix}{kind}Round.focus')})])
        s.element_create('Icon.button', 'image', im['icon_btn'], ('disabled', im['icon_btn']), ('pressed', im['btn_pressed']),
                         ('active', im['btn_hover']), border=border, padding=self.px(2), width=0, height=0,
                         sticky='nsew')
        s.layout('Icon.TButton', [('Icon.button', {'sticky': 'nsew', 'children': label()})])
        s.element_create('IconOn.button', 'image', im['IconOn.btn'], ('disabled', im['icon_btn']),
                         ('pressed', im['IconOn.btn_pressed']), ('active', im['IconOn.btn_hover']), border=border,
                         padding=self.px(2), width=0, height=0, sticky='nsew')
        s.layout('On.Icon.TButton', [('IconOn.button', {'sticky': 'nsew', 'children': label()})])
        sb = border
        s.element_create('Seg.track', 'image', im['seg_track'], border=sb, padding=self.px(2), width=0, height=0,
                         sticky='nsew')
        s.layout('SegTrack.TFrame', [('Seg.track', {'sticky': 'nsew'})])
        s.element_create('Seg.button', 'image', im['seg_off'], ('disabled', 'selected', im['seg_on_disabled']),
                         ('disabled', im['seg_off']), ('selected', im['seg_on']), ('active', im['seg_off_hover']),
                         border=sb, padding=0, width=0, height=0, sticky='nsew')
        s.layout('Seg.TRadiobutton', [('Seg.button', {'sticky': 'nsew', 'children': [
            ('Radiobutton.padding', {'sticky': 'nsew', 'children': [('Round.focus', {'sticky': '', 'children': [
                ('Radiobutton.label', {'sticky': ''})]})]})]})])
        s.element_create('Round.card', 'image', im['card'], border=cr + self.px(2), padding=0, width=0, height=0,
                         sticky='nsew')
        s.layout('Card.TFrame', [('Round.card', {'sticky': 'nsew'})])
        s.element_create('Round.pane', 'image', im['pane'], border=cr + self.px(2), padding=0, width=0, height=0,
                         sticky='nsew')
        s.layout('Pane.TFrame', [('Round.pane', {'sticky': 'nsew'})])
        for name, prefix in (('Switch', 'sw'), ('Check', 'cb')):
            s.element_create(f'{name}.indicator', 'image', im[f'{prefix}_off'],
                             ('disabled', 'selected', im[f'{prefix}_on_disabled']),
                             ('disabled', im[f'{prefix}_off_disabled']),
                             ('active', 'selected', im[f'{prefix}_on_hover']), ('selected', im[f'{prefix}_on']),
                             ('active', im[f'{prefix}_off_hover']), sticky='')
        switches = [('Switch.TCheckbutton', 'Switch.indicator')]
        for i in range(1, self.SWITCH_FRAMES + 1):
            s.element_create(f'SwitchA{i}.indicator', 'image', im[f'sw_anim{i}'], sticky='')
            switches.append((f'A{i}.Switch.TCheckbutton', f'SwitchA{i}.indicator'))
        for style, ind in switches + [('TCheckbutton', 'Check.indicator')]:
            s.layout(style, [('Checkbutton.padding', {'sticky': 'nsew', 'children': [
                (ind, {'side': 'left', 'sticky': ''}),
                ('Round.focus', {'side': 'left', 'sticky': 'w', 'children': [
                    ('Checkbutton.label', {'sticky': 'nsew'})]})]})])


def confirm(widget, colors, title, message, action, cancel, danger=True):
    """Hộp thoại hỏi lại trước một việc khó đảo ngược (Fluent ContentDialog, Apple HIG alert): tiêu đề là câu hỏi, nút
    chính gọi đúng tên việc (vd. "Xoá tất cả", màu đỏ khi `danger`), nút Huỷ bên phải và được chọn sẵn; Esc, Enter trên
    nút Huỷ hay đóng cửa sổ đều là Huỷ. Cùng màu với tool, nằm giữa cửa sổ tool, chặn tool tới khi trả lời (modal).
    Trả về True nếu bấm nút chính."""
    from report import ReportWindow
    c, owner = colors, widget.winfo_toplevel()
    scale = owner.winfo_fpixels('1i') / 96

    def px(n):
        return max(1, round(n * scale))
    win = tk.Toplevel(owner, bg=c['bg'], padx=px(20), pady=px(16))
    win.withdraw()
    win.title(title)
    win.resizable(False, False)
    win.transient(owner)
    answer = []

    def choose(ok):
        if ok:
            answer.append(True)
        win.destroy()
    tk.Label(win, text=title, bg=c['bg'], fg=c['fg'], font=font_px(FONT_STRONG, scale), anchor='w',
             justify='left').pack(fill='x')
    tk.Label(win, text=message, bg=c['bg'], fg=c['muted'], font=font_px(FONT_BODY, scale), wraplength=px(360),
             anchor='w', justify='left').pack(fill='x', pady=(px(8), px(16)))
    row = ttk.Frame(win)
    row.pack(fill='x')
    no = ttk.Button(row, text=cancel, command=lambda: choose(False), style='Dlg.TButton')
    no.pack(side='right')
    yes = ttk.Button(row, text=action, command=lambda: choose(True),
                     style='Dlg.Danger.TButton' if danger else 'Dlg.TButton')
    yes.pack(side='right', padx=(0, px(8)))
    for button in (yes, no):
        button.bind('<Return>', lambda e, b=button: b.invoke())
    win.bind('<Escape>', lambda e: choose(False))
    win.protocol('WM_DELETE_WINDOW', lambda: choose(False))
    dark_title_bar(win, c['bg'] == PALETTES['dark']['bg'])
    win.update_idletasks()
    w, h = win.winfo_reqwidth(), win.winfo_reqheight()
    x = owner.winfo_rootx() + (owner.winfo_width() - w) // 2
    y = owner.winfo_rooty() + (owner.winfo_height() - h) // 3
    left, top, right, bottom = ReportWindow.work_area(owner)
    x, y = max(left, min(x, right - w)), max(top, min(y, bottom - h - px(40)))
    win.geometry(f'+{x}+{y}')
    win.deiconify()
    no.focus_set()
    win.grab_set()
    owner.wait_window(win)
    return bool(answer)


class Tip:
    """Chú thích nhỏ khi rê chuột vào một widget. Đổi chữ: gán `text`. Mặc định một dòng, canh mép phải theo widget;
    `wrap` (px): xuống dòng khi dài hơn, `left=True`: canh mép trái (widget ở cột trái, chú thích dài).
    `tag`: chú thích cho các hình mang nhãn `tag` của một canvas (Draft Helper), hiện cạnh con trỏ chuột.
    Màu theo vai trò tip_bg / tip_fg của bảng màu Skin đang dùng (Skin.apply gán Tip.colors), chữ FONT_BODY."""
    colors = PALETTES['light']

    def __init__(self, widget, text, wrap=0, left=False, tag=None):
        self.widget, self.text, self.win, self.job = widget, text, None, None
        self.wrap, self.left, self.tag = wrap, left, tag
        bind = (lambda seq, func, add: widget.tag_bind(tag, seq, func, add)) if tag else widget.bind
        bind('<Enter>', lambda e: self._later(), '+')
        bind('<Leave>', lambda e: self._hide(), '+')
        bind('<ButtonPress>', lambda e: self._hide(), '+')
        widget.bind('<Destroy>', lambda e: e.widget is widget and self._hide(), add='+')

    def _later(self):
        self._hide()
        self.job = self.widget.after(500, self._show)

    def _show(self):
        self.job = None
        if not self.text:
            return
        scale = self.widget.winfo_fpixels('1i') / 96

        def px(n):
            return max(1, round(n * scale))
        self.win = tk.Toplevel(self.widget)
        self.win.overrideredirect(True)
        self.win.attributes('-topmost', True)
        back, edge = self.colors['tip_bg'], mix(self.colors['tip_bg'], self.colors['tip_fg'], 0.28)
        label = tk.Label(self.win, text=self.text, bg=back, fg=self.colors['tip_fg'],
                         font=font_px(FONT_BODY, scale), padx=px(8), pady=px(4), wraplength=self.wrap,
                         justify='left', highlightthickness=1, highlightbackground=edge)
        label.pack()
        self.win.update_idletasks()
        if round_popup(self.win.winfo_id(), edge, small=True):
            label.configure(highlightbackground=back)
        if self.tag:
            self.win.geometry(f'+{self.widget.winfo_pointerx() + px(12)}+{self.widget.winfo_pointery() + px(18)}')
            return
        x = self.widget.winfo_rootx()
        if not self.left:
            x += self.widget.winfo_width() - self.win.winfo_reqwidth()
        self.win.geometry(f'+{x}+{self.widget.winfo_rooty() + self.widget.winfo_height() + px(4)}')

    def _hide(self):
        if self.job:
            self.widget.after_cancel(self.job)
            self.job = None
        if self.win:
            self.win.destroy()
            self.win = None


INFO_GAP = 1


def animations_enabled():
    """Tôn trọng chế độ giảm chuyển động của Windows; tắt hẳn trong test và công cụ chụp ảnh."""
    if 'unittest' in sys.modules or os.environ.get('ARKYSUITE_NO_ANIM') == '1':
        return False
    try:
        import ctypes
        val = ctypes.c_int(1)
        ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(val), 0)
        return bool(val.value)
    except Exception:
        return False


def theme_transition(root, apply_fn, duration_ms=240):
    """Đổi giao diện sáng/tối mượt (~240 ms) bằng nhịp mờ nhẹ alpha của cửa sổ; bỏ qua ngay trong test/giảm chuyển động."""
    if not animations_enabled():
        apply_fn()
        return
    try:
        if root.state() != 'normal' or not root.winfo_ismapped() or float(root.attributes('-alpha')) < 0.99:
            apply_fn()
            return
    except (tk.TclError, ValueError):
        apply_fn()
        return

    old_jobs = getattr(root, '_theme_anim_jobs', ())
    for job in old_jobs:
        try:
            root.after_cancel(job)
        except tk.TclError:
            pass
    jobs = []
    root._theme_anim_jobs = jobs

    def set_alpha(a):
        try:
            root.attributes('-alpha', a)
        except tk.TclError:
            pass

    def finish():
        set_alpha(1.0)
        root._theme_anim_jobs = ()

    dip = max(1, duration_ms // 4)
    rise = max(1, duration_ms - dip)
    down = (0.94, 0.88, 0.84)
    up = (0.87, 0.91, 0.95, 0.98, 0.995, 1.0)
    for i, a in enumerate(down, 1):
        jobs.append(root.after(int(dip * i / len(down)), lambda v=a: set_alpha(v)))

    def swap():
        try:
            apply_fn()
        except Exception:
            finish()
            raise
    jobs.append(root.after(dip, swap))
    for i, a in enumerate(up, 1):
        t = dip + int(rise * i / len(up))
        jobs.append(root.after(t, (finish if i == len(up) else (lambda v=a: set_alpha(v)))))


def info_button(parent, skin, command, lang):
    """Nút ⓘ (bấm để xem giải thích) cạnh tiêu đề thẻ hay cạnh một tuỳ chọn: vùng bấm 24 x 24 (Info.TButton), đi tới
    được bằng Tab, rê chuột thì ⓘ màu nhấn và hiện chú thích "Xem giải thích". `command`: việc khi bấm (vd hộp giải
    thích); `lang`: hàm trả về ngôn ngữ đang dùng. Trả về nút, tool tự pack / grid (khe tới chữ trước: px(INFO_GAP))."""
    im = skin.images
    button = ttk.Button(parent, image=(im['info'], 'active', im['info_hover']), style='Info.TButton', cursor='hand2',
                        command=command)
    tip = Tip(button, '')
    button.bind('<Enter>', lambda e: setattr(tip, 'text', support.text('tip_info', lang())), add='+')
    return button


class IconBar:
    """Nút cố định ở góc trên bên phải của mọi tool, từ trái sang: âm báo, ghim, thu gọn / hiện đủ, màu nền; cách ra một
    khoảng là nhóm nút liên kết chung của Arkysuite: GitHub, Báo lỗi / Góp ý, Ủng hộ (support.py).
    `commands`, `tips`: dict theo khoá ORDER. show() đặt biểu tượng (BAR_ICONS), bật / tắt và khoá / mở từng nút; nút chỉ
    có biểu tượng, khung hiện khi rê chuột, nút đang bật có biểu tượng màu nhấn trên nền tím nhạt; chú thích
    (tip) nói việc nút sẽ làm khi bấm lúc đó.
    `lang`: hàm trả về ngôn ngữ đang dùng, cho chữ chú thích và menu của các nút liên kết.
    `report`: hàm report(kind) mở cửa sổ Báo lỗi ('bug') / Góp ý ('idea') của tool (report.open_report); nút con bọ (khoá
    'report') mở menu của support.report_menu (như bản Android). None thì không có nút này. show_links() ẩn / hiện cả nhóm liên kết."""
    ORDER = ('sound', 'pin', 'size', 'theme')

    def __init__(self, parent, skin, commands, tips, lang=lambda: 'en', report=None):
        self.skin, self.buttons, self.tips, self.lang = skin, {}, {}, lang
        self.frame = ttk.Frame(parent)
        for key in self.ORDER:
            button = ttk.Button(self.frame, style='Icon.TButton', command=commands[key], takefocus=False)
            button.pack(side='left', padx=(skin.px(BAR_GAP) if self.buttons else 0, 0))
            self.buttons[key], self.tips[key] = button, Tip(button, tips[key])
        self.link_tips = {}
        links = [('github', 'github', support.open_repo)]
        self.report = report
        if report:
            links.append(('report', 'bug', self.report_menu))
        self.links = [key for key, _, _ in links + [('sponsor', None, None)]]
        for key, icon, command in links + [('sponsor', 'heart', self.support)]:
            button = ttk.Button(self.frame, style='Icon.TButton', command=command, takefocus=False)
            button.pack(side='left', padx=(self.link_gap(key), 0))
            tip = self.link_tips[key] = Tip(button, '')
            button.bind('<Enter>', lambda e, k=key, w=tip: setattr(w, 'text', support.text('tip_' + k, self.lang())), add='+')
            self.buttons[key] = button
            self.show(key, icon)

    def link_gap(self, key):
        return self.skin.px(LINK_GAP if key == 'github' else BAR_GAP)

    def show_links(self, visible):
        """Ẩn / hiện cả nhóm nút liên kết (GitHub, Báo lỗi / Góp ý, Ủng hộ), giữ thứ tự và khoảng cách (vd. cửa sổ thu gọn)."""
        for key in self.links:
            self.buttons[key].pack_forget()
            if visible:
                self.buttons[key].pack(side='left', padx=(self.link_gap(key), 0))

    def support(self):
        support.support_menu(self.buttons['sponsor'], self.skin.colors, self.lang())

    def report_menu(self):
        return support.report_menu(self.buttons['report'], self.skin.colors, self.lang(), self.report)

    def show(self, key, icon, on=None, enabled=True, tip=None):
        """on: True = đang bật (biểu tượng màu nhấn trên nền tím nhạt), False = đang tắt (biểu tượng xám), None = nút hành động."""
        im, button = self.skin.images, self.buttons[key]
        tone = '' if on is None else '_on' if on else '_off'
        button.configure(style='On.Icon.TButton' if on else 'Icon.TButton',
                         image=(im[f'icon_{icon}{tone}'], 'disabled', im[f'icon_{icon}_dis']))
        button.state(['!disabled' if enabled else 'disabled'])
        if tip is not None:
            self.tips[key].text = tip


class Expander:
    """Mục gập / mở (mặc định gập) trong một khung: dòng "▸ <chữ>", bấm để hiện / ẩn `body`. Tool tự đặt chữ cho
    `label` (để dịch được). on_toggle(đang mở) gọi sau mỗi lần bấm."""

    def __init__(self, parent, skin, opened=False, on_toggle=None, inner='CardInner.TFrame'):
        self.skin, self.opened, self.on_toggle = skin, opened, on_toggle
        self.head = ttk.Frame(parent, style=inner, cursor='hand2')
        self.head.pack(fill='x', pady=(skin.px(8), 0))
        self.arrow = ttk.Label(self.head, style='Link.TLabel')
        self.arrow.pack(side='left')
        self.label = ttk.Label(self.head, style='Link.TLabel')
        self.label.pack(side='left', padx=(skin.px(4), 0))
        self.body = ttk.Frame(parent, style=inner)
        for widget in (self.head, self.arrow, self.label):
            widget.bind('<Button-1>', lambda e: self.toggle())
        self.show()

    def toggle(self):
        self.opened = not self.opened
        self.show()
        if self.on_toggle:
            self.on_toggle(self.opened)

    def show(self):
        self.arrow.configure(image=self.skin.images['arrow_down' if self.opened else 'arrow_right'])
        if self.opened:
            indent = self.arrow.winfo_reqwidth() + self.skin.px(4)
            self.body.pack(fill='x', after=self.head, pady=(self.skin.px(4), 0), padx=(indent, 0))
        else:
            self.body.pack_forget()


class CollapsibleSection:
    """Mục gập / mở dạng thẻ riêng ở cột trái: tiêu đề Section.TLabel bên trái, chevron bên phải, nội dung thẳng mép trái."""

    def __init__(self, parent, skin, opened=False, on_toggle=None):
        self.skin, self.opened, self.on_toggle = skin, opened, on_toggle
        self.frame = ttk.Frame(parent, style='Card.TFrame', padding=skin.pad(CARD_PAD))
        self.frame.pack(fill='x', pady=(0, skin.px(CARD_GAP)))
        self.head = ttk.Frame(self.frame, style='CardInner.TFrame', cursor='hand2')
        self.head.pack(fill='x')
        self.label = ttk.Label(self.head, style='Section.TLabel', cursor='hand2')
        self.label.pack(side='left')
        self.arrow = ttk.Label(self.head, style='Card.TLabel', cursor='hand2')
        self.arrow.pack(side='right')
        self.body = ttk.Frame(self.frame, style='CardInner.TFrame')
        for widget in (self.head, self.label, self.arrow):
            widget.bind('<Button-1>', lambda e: self.toggle())
        self.show()

    def toggle(self):
        self.opened = not self.opened
        self.show()
        if self.on_toggle:
            self.on_toggle(self.opened)

    def show(self):
        self.arrow.configure(image=self.skin.images['arrow_down' if self.opened else 'arrow_right'])
        if self.opened:
            self.body.pack(fill='x', after=self.head, pady=(self.skin.px(TITLE_GAP), 0))
        else:
            self.body.pack_forget()


class Placeholder:
    """Chữ mờ trong ô nhập khi ô trống và không đang gõ (ví dụ "no limit"); không đụng tới nội dung ô.
    Gọi refresh() sau khi khoá / mở ô (nền chữ theo nền ô). `off`: hàm trả về True khi ô bị tắt theo tuỳ chọn của nó
    (vd bỏ tích món, tắt mua bằng Leif): giới hạn không dùng tới nên ẩn chữ; ô chỉ khoá lúc đang chạy thì chữ vẫn hiện.
    Nhãn thấp hơn ô EDGE điểm ảnh mỗi phía để không che viền ô."""
    EDGE = 2

    def __init__(self, entry, var, text='', off=None):
        self.entry, self.var, self.off = entry, var, off
        self.hint = ttk.Label(entry, text=text, style='Hint.TLabel', cursor='xterm')
        self.hint.bind('<Button-1>', lambda e: entry.instate(['disabled']) or entry.focus_set())
        var.trace_add('write', lambda *a: self.refresh())
        entry.bind('<FocusIn>', lambda e: self.refresh(), add='+')
        entry.bind('<FocusOut>', lambda e: self.refresh(), add='+')
        self.refresh()

    def refresh(self):
        try:
            typing = self.entry.focus_get() is self.entry
        except (KeyError, tk.TclError):
            typing = False
        if self.var.get() or typing or (self.off and self.off()):
            self.hint.place_forget()
            return
        self.hint.configure(style='HintOff.TLabel' if self.entry.instate(['disabled']) else 'Hint.TLabel')
        self.hint.place(relx=1.0, x=-6, y=self.EDGE, relheight=1.0, height=-2 * self.EDGE, anchor='ne')
