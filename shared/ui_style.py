"""Ảnh bo tròn cho giao diện (nút, công tắc, ô tích, khung): vẽ lúc chạy bằng OpenCV theo bảng màu và độ phóng màn
hình, rồi gắn vào ttk làm "image element". Không cần file ảnh hay thư viện giao diện nào khác.
Phần trong suốt của ảnh hiện màu `background` của style, nên mỗi vùng nền (nền cửa sổ / nền khung) chỉ cần đặt
`background` đúng, không phải vẽ ảnh riêng. Riêng 3 biểu tượng GitHub / Báo lỗi (gồm cả Góp ý) / Ủng hộ lấy mặt nạ từ
assets/icon_*.png."""
import base64
import ctypes
import os
import tkinter as tk
import winsound
from tkinter import ttk

import cv2
import numpy as np

import support

SS = 4          # vẽ to gấp 4 rồi thu nhỏ: viền mịn
# gold: nút chính (Start), thanh tiến độ, tab đang chọn; accent (xanh Arky): công tắc, ô tích, chữ nổi bật. Giữ khớp với PALETTES trong hub.py
PALETTES = {
    'light': {'bg': '#f5f3fc', 'panel': '#ffffff', 'card': '#ffffff', 'hover': '#e8e4f7', 'fg': '#1c1640', 'muted': '#615b84', 'disabled': '#a29dbb',
              'border': '#cbc5e3', 'accent': '#2359b3', 'accent_fg': '#ffffff', 'accent_hover': '#1b4a98', 'ok': '#146b30', 'bad': '#b5263d',
              'warn': '#8c4a00', 'gold': '#f5b21a', 'gold_fg': '#1c1640', 'gold_hover': '#e3a00a',
              'slot': '#e9eef7'},                               # slot: nền ô pre-ban của Draft Helper (None = màu mặc định)
    'dark': {'bg': '#181336', 'panel': '#282154', 'card': '#211b48', 'hover': '#362e6c', 'fg': '#f0f0fc', 'muted': '#aaa8d0', 'disabled': '#7671a2',
             'border': '#5d549a', 'accent': '#8fcbff', 'accent_fg': '#181336', 'accent_hover': '#b5deff', 'ok': '#81d8a5', 'bad': '#ff8d93',
             'warn': '#ffb766', 'gold': '#ffc83d', 'gold_fg': '#181336', 'gold_hover': '#ffd873', 'slot': None}}
THEME_ICON = {'light': 'moon', 'dark': 'sun'}   # nút đổi màu nền trên thanh 4 nút (IconBar): đang Sáng -> mặt trăng, đang Tối -> mặt trời
BAR_ICONS = ('bell', 'bell_off', 'pin', 'pin_off', 'shrink', 'expand', 'sun', 'moon', 'pause', 'play', 'github', 'heart', 'bug')
MASK_ICONS = ('github', 'heart', 'bug')     # vẽ sẵn thành mặt nạ trong assets/icon_<tên>.png (Octicons, MIT; con bọ:
#                                                         Material Symbols, Apache 2.0)
ASSETS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'assets')
FONT = 'Segoe UI'


def dark_title_bar(window, dark):
    """Thanh tiêu đề tối / sáng (Windows 10 2004+), cùng màu nền cửa sổ (Windows 11); không hỗ trợ thì bỏ qua."""
    import report                                   # chỉ thư viện có sẵn; nạp lúc dùng như confirm()
    report.title_bar(window, PALETTES['dark' if dark else 'light'])


def apply_base_styles(style, c, font=FONT):
    """Phần ttk.Style chung của mọi tool (gọi trong apply_theme, sau theme_use('clam') và Skin.apply): style gốc '.',
    nhãn, khung bo góc, nút, ô nhập, ô chọn trong thẻ, nhãn trạng thái dạng viên thuốc. Mỗi tool thêm style riêng sau đó."""
    s = style
    s.configure('.', background=c['bg'], foreground=c['fg'], fieldbackground=c['panel'], bordercolor=c['border'],
                lightcolor=c['bg'], darkcolor=c['bg'], troughcolor=c['hover'], insertcolor=c['fg'],
                selectbackground=c['accent'], selectforeground=c['accent_fg'], focuscolor=c['bg'], font=(font, 9))
    s.map('.', foreground=[('disabled', c['disabled'])])
    # 'clam' tự đổi `background` khi khoá / rê chuột / bấm (xám rất sáng). Với ảnh bo tròn, `background` là màu ở
    # 4 góc trong suốt -> hiện vệt trắng ở góc (17/11: nút Pause / Stop khi khoá). Bỏ hết, màu góc luôn = màu nền.
    for name in ('.', 'TButton', 'TEntry', 'TCombobox', 'TNotebook.Tab'):
        s.map(name, background=[])
    s.configure('TLabel', background=c['bg'], foreground=c['fg'])
    # khung bo góc: ảnh vẽ sẵn (Skin); `background` = màu hiện ở 4 góc ngoài khung = nền cửa sổ
    s.configure('Card.TFrame', background=c['bg'])
    s.configure('CardInner.TFrame', background=c['card'])
    s.configure('Card.TLabel', background=c['card'], foreground=c['fg'])
    for key in Skin.PILLS:          # nhãn trạng thái dạng viên thuốc
        s.configure(f'{key}.Pill.TLabel', background=c['bg'], foreground=c[key], padding=0, font=(font + ' Semibold', 9))
    # nút bo tròn (ảnh vẽ sẵn, đổi màu khi rê chuột / bấm); `background` = màu ở 4 góc = nền nơi đặt nút
    s.configure('TButton', background=c['bg'], foreground=c['fg'], padding=(8, 2), width=0)    # nút vừa chữ
    s.map('TButton', foreground=[('disabled', c['disabled'])])
    s.configure('Card.TButton', background=c['card'])
    s.configure('Icon.TButton', padding=(5, 4))       # nút ảnh biểu tượng: 4 nút góc trên
    s.configure('TEntry', background=c['card'], foreground=c['fg'], insertcolor=c['fg'], padding=(4, 1))
    s.configure('Card.TCombobox', background=c['card'])


def color_dropdown(box, c):
    """Tô danh sách thả xuống của ô chọn `box` (Listbox riêng của Tk, không theo ttk.Style) theo bảng màu c."""
    listbox = f'{box.tk.call("ttk::combobox::PopdownWindow", box)}.f.l'
    box.tk.call(listbox, 'configure', '-background', c['panel'], '-foreground', c['fg'],
                '-selectbackground', c['accent'], '-selectforeground', c['accent_fg'])


def flash_taskbar(hwnd, count=0):
    """Nhấp nháy biểu tượng trên taskbar. count=0: tới khi người dùng mở cửa sổ (để biết tool đã dừng); count>0: nháy
    đúng `count` lần rồi thôi (chỉ gọi người dùng một lần, không phải lỗi)."""
    class FLASHWINFO(ctypes.Structure):
        _fields_ = [('cbSize', ctypes.c_uint), ('hwnd', ctypes.c_void_p), ('dwFlags', ctypes.c_uint),
                    ('uCount', ctypes.c_uint), ('dwTimeout', ctypes.c_uint)]
    flags = 0x3 if count else 0x3 | 0xC         # FLASHW_ALL (+ FLASHW_TIMERNOFG: tới khi cửa sổ lên trước)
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


SWITCH_DELAYS = (16, 20, 28, 36)    # ms giữa các khung núm công tắc: nhanh lúc đầu, chậm dần (ease-out), tổng ~100 ms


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
                widget.config(style='Switch.TCheckbutton')      # khung cuối: ảnh bật / tắt theo trạng thái thật
                return
            widget.config(style=f'A{i + 1 if on else frames - i}.Switch.TCheckbutton')
            widget._slide_job = widget.after(SWITCH_DELAYS[i], step, i + 1)
        except tk.TclError:             # cửa sổ đã đóng giữa chừng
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


def _slash(m, p, stroke, S):
    """Gạch chéo 'tắt' dùng chung cho 'bell_off' và 'pin_off': nét mảnh 7%, khe hở 10% mỗi bên."""
    slash = max(1, int(round(0.07 * S)))
    cv2.line(m, p(0.1, 0.1), p(0.9, 0.9), 0, slash + 2 * int(round(0.10 * S)), cv2.LINE_AA)
    stroke([(0.13, 0.13), (0.87, 0.87)], slash)


def bar_icon(kind, size, color):
    """Biểu tượng nét đậm cho 4 nút góc trên bên phải: 'bell' / 'bell_off' (âm báo bật / tắt), 'pin' / 'pin_off' (ghim / bỏ ghim),
    'shrink' (thu gọn: 4 góc hướng vào), 'expand' (mở lại cửa sổ đầy đủ: khung có mũi tên chỉ ra), 'sun' / 'moon' (đổi màu
    nền); thêm 'pause' / 'play' cho thanh theo dõi nhỏ; 'github' (Invertocat), 'heart' (Ủng hộ) lấy từ Octicons (MIT); 'bug'
    (Báo lỗi / Góp ý: con bọ bug_report) lấy từ Material Symbols (Apache 2.0), vẽ sẵn thành mặt nạ 256 px trong
    assets/icon_<kind>.png."""
    S = size * SS
    if kind in MASK_ICONS:
        # imdecode + np.fromfile: cv2.imread không mở được đường dẫn có chữ tiếng Việt (Arkysuite cài trong thư mục user)
        mask = cv2.imdecode(np.fromfile(os.path.join(ASSETS, f'icon_{kind}.png'), np.uint8), cv2.IMREAD_UNCHANGED)[..., 3]
        return _compose(size, size, [(cv2.resize(mask, (S, S), interpolation=cv2.INTER_AREA), color)])
    m = np.zeros((S, S), np.uint8)
    lw = max(1, int(round(0.11 * S)))

    def p(x, y):
        return int(round(x * S)), int(round(y * S))

    def stroke(points, width=lw):                   # nét đậm, đầu và chỗ gấp tròn
        pts = [p(*q) for q in points]
        cv2.polylines(m, [np.array(pts, np.int32)], False, 255, width, cv2.LINE_AA)
        for q in pts:
            cv2.circle(m, q, width // 2, 255, -1, cv2.LINE_AA)

    if kind in ('bell', 'bell_off'):
        dome = cv2.ellipse2Poly(p(0.5, 0.47), (int(0.25 * S), int(0.30 * S)), 0, 180, 360, 5)
        body = np.vstack([[p(0.15, 0.77)], [p(0.25, 0.63)], dome, [p(0.75, 0.63)], [p(0.85, 0.77)]]).astype(np.int32)
        cv2.fillPoly(m, [body], 255, cv2.LINE_AA)
        cv2.circle(m, p(0.5, 0.86), int(0.08 * S), 255, -1, cv2.LINE_AA)        # quả lắc
        cv2.circle(m, p(0.5, 0.15), int(0.055 * S), 255, -1, cv2.LINE_AA)       # núm trên đỉnh
        if kind == 'bell_off':                      # gạch chéo mảnh, khe hở rộng: cùng kiểu với 'pin_off'
            _slash(m, p, stroke, S)
    elif kind in ('pin', 'pin_off'):                # đinh ghim đứng (như 'keep' của Material); nghiêng 45° thì gạch chéo thành dấu ×
        cv2.fillPoly(m, [np.array([p(0.31, 0.10), p(0.69, 0.10), p(0.69, 0.21), p(0.31, 0.21)], np.int32)], 255,
                     cv2.LINE_AA)
        cv2.fillPoly(m, [np.array([p(0.39, 0.21), p(0.61, 0.21), p(0.63, 0.46), p(0.37, 0.46)], np.int32)], 255,
                     cv2.LINE_AA)
        cv2.fillPoly(m, [np.array([p(0.37, 0.46), p(0.63, 0.46), p(0.79, 0.59), p(0.21, 0.59)], np.int32)], 255,
                     cv2.LINE_AA)
        stroke([(0.5, 0.59), (0.5, 0.93)], max(1, int(round(0.075 * S))))
        if kind == 'pin_off':                       # gạch chéo mảnh, khe hở rộng hai bên: nét gạch không dính vào đinh ghim
            _slash(m, p, stroke, S)                 # (gạch dày làm đinh ghim trông béo ra, Đại ca 12/12)
    elif kind == 'shrink':
        a, b = 0.16, 0.38
        for sx, sy in ((1, 1), (-1, 1), (1, -1), (-1, -1)):       # một góc, lật ra 4 góc
            def f(x, y):
                return (x if sx > 0 else 1 - x), (y if sy > 0 else 1 - y)
            stroke([f(a, b), f(b, b), f(b, a)])     # góc vuông nằm gần giữa, hai cạnh hướng ra mép
    elif kind == 'expand':                          # khung cửa sổ hở góc trên phải, mũi tên từ giữa chỉ ra góc đó
        stroke([(0.40, 0.30), (0.16, 0.30), (0.16, 0.84), (0.70, 0.84), (0.70, 0.60)])
        stroke([(0.44, 0.56), (0.84, 0.16)])
        stroke([(0.58, 0.16), (0.84, 0.16), (0.84, 0.42)])
    elif kind == 'pause':                           # hai vạch đứng bo tròn
        for x in (0.34, 0.66):
            stroke([(x, 0.22), (x, 0.78)], max(1, int(round(0.16 * S))))
    elif kind == 'play':                            # tam giác đặc, góc bo tròn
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
    elif kind == 'trash':                           # thùng rác (nút Xoá): nắp + quai, thân thon dần, hai vạch dọc
        stroke([(0.14, 0.25), (0.86, 0.25)])
        stroke([(0.37, 0.25), (0.40, 0.12), (0.60, 0.12), (0.63, 0.25)], max(1, int(round(0.09 * S))))
        stroke([(0.24, 0.35), (0.30, 0.89), (0.70, 0.89), (0.76, 0.35)])
        for top, bottom in (((0.43, 0.45), (0.44, 0.77)), ((0.57, 0.45), (0.56, 0.77))):
            stroke([top, bottom], max(1, int(round(0.08 * S))))
    return _compose(size, size, [(m, color)])


def arrow_icon(size, color, down):
    """Tam giác nhỏ ▸ / ▾ của mục gập / mở (Expander)."""
    S = size * SS
    m = np.zeros((S, S), np.uint8)
    pts = [(0.3, 0.38), (0.7, 0.38), (0.5, 0.66)] if down else [(0.38, 0.28), (0.66, 0.5), (0.38, 0.72)]
    cv2.fillPoly(m, [np.array([(int(x * S), int(y * S)) for x, y in pts], np.int32)], 255, cv2.LINE_AA)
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
    return base64.b64encode(cv2.imencode('.png', bgra)[1].tobytes())


class Skin:
    """Tạo / cập nhật ảnh và element ttk cho bảng màu hiện tại. Gọi `apply(palette)` mỗi lần đổi màu nền."""

    BUTTONS = ('', 'Accent.', 'Danger.')              # kiểu nút: thường / chính / dừng
    PILLS = ('muted', 'accent', 'ok', 'warn', 'bad')  # màu nhãn trạng thái (khoá trong bảng màu)
    SWITCH_FRAMES = 4                                  # khung hình núm công tắc đang trượt (slide_switch)

    def __init__(self, root, style):
        self.root, self.style = root, style
        self.scale = root.winfo_fpixels('1i') / 96
        self.images = {}
        self.colors = None
        self.created = False
        self._drawn = {}        # bảng màu đã vẽ -> {tên ảnh: dữ liệu PNG}: đổi lại bảng màu đó thì không vẽ lại

    def px(self, n):
        return max(1, int(round(n * self.scale)))

    def bar_image(self, kind):
        """Ảnh biểu tượng `kind` (BAR_ICONS) cho một nút, kèm ảnh mờ khi nút bị khoá."""
        return self.images[f'icon_{kind}'], 'disabled', self.images[f'icon_{kind}_dis']

    def _put(self, name, rgba):
        data = self._drawing[name] = png_data(rgba)
        if name in self.images:
            self.images[name].configure(data=data)
        else:
            self.images[name] = tk.PhotoImage(master=self.root, name=f'skin_{name}', data=data)
        return self.images[name]

    def apply(self, c):
        if c == self.colors:                # lúc mở tool, hàm này được gọi hai lần với cùng bảng màu
            return
        self.colors, px = c, self.px
        self._styles(c)
        palette = tuple(sorted(c.items()))
        if palette in self._drawn:              # bảng màu đã vẽ một lần (đổi nền qua lại): dùng lại ảnh đã vẽ
            for name, data in self._drawn[palette].items():
                self.images[name].configure(data=data)
            return
        self._drawing = {}
        # nút: 4 trạng thái cho mỗi kiểu
        r = px(5)
        size = 2 * r + px(8)
        colors = {
            '': (c['panel'], c['hover'], c['border'], mix(c['panel'], c['border'], 0.8)),
            'Accent.': (c['gold'], c['gold_hover'], c['gold_hover'], None),
            'Danger.': (c['bad'], mix(c['bad'], c['fg'], 0.15), mix(c['bad'], c['fg'], 0.25), None),
            'IconOn.': (c['accent'], c['accent_hover'], c['accent_hover'], None),     # nút bật / tắt đang bật (IconBar)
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
        # nút chia đoạn (chọn một trong vài lựa chọn luôn hiện đủ, vd. Steam / Giả lập): rãnh lõm, đoạn đang chọn nổi
        # lên bằng nền sáng hơn (Apple HIG segmented control, Fluent SegmentedControl); không dùng màu nhấn
        sr = px(5)
        ssize, sb = 2 * sr + px(8), sr + px(2)
        track = mix(c['card'], c['bg'], 0.6)

        def seg(fill, border=None):
            return stretch(rounded_rect(ssize, ssize, sr, fill, border), sb, sb, px(240), px(48))
        self._put('seg_track', seg(track, mix(c['card'], c['border'], 0.55)))
        self._put('seg_on', seg(c['panel'], mix(c['panel'], c['border'], 0.8)))
        self._put('seg_off', seg(track))
        self._put('seg_off_hover', seg(mix(track, c['panel'], 0.45)))
        self._put('seg_on_disabled', seg(mix(track, c['panel'], 0.4)))
        self._put('chevron_disabled', chevron(px(10), px(6), c['disabled'], gap=px(7)))
        # biểu tượng ⓘ cạnh tiêu đề mục (bấm để xem giải thích): xám nhạt, rê chuột thì màu nhấn
        self._put('info', info_icon(px(14), c['muted']))
        self._put('info_hover', info_icon(px(14), c['accent']))
        # 4 nút góc trên bên phải (IconBar): thường / bật (trên nút tô màu nhấn) / tắt (xám) / khoá
        tones = {'': mix(c['fg'], c['muted'], 0.3), '_on': c['accent_fg'], '_off': c['muted'], '_dis': c['disabled']}
        for kind in BAR_ICONS:
            for suffix, color in tones.items():
                self._put(f'icon_{kind}{suffix}', bar_icon(kind, px(18), color))
        self._put('icon_github', bar_icon('github', px(18), c['fg']))      # logo GitHub chỉ được trắng / đen (brand.github.com)
        # biểu tượng nhỏ đứng trước chữ của nút thường (vd. thùng rác của nút Xoá): màu chữ / mờ khi khoá, chừa khe tới chữ
        for name, color in (('', mix(c['fg'], c['muted'], 0.3)), ('_dis', c['disabled'])):
            self._put(f'btn_trash{name}', np.pad(bar_icon('trash', px(14), color), ((0, 0), (0, px(5)), (0, 0))))
        self._put('arrow_right', arrow_icon(px(12), c['muted'], False))     # mục gập / mở (Expander)
        self._put('arrow_down', arrow_icon(px(12), c['muted'], True))
        # thanh cuộn mảnh (không mũi tên) và tab có gạch chân
        tb = px(6)
        self._put('thumb', stretch(thumb(px(12), px(24), px(6), mix(c['panel'], c['muted'], 0.45)), 0, tb, None,
                                   px(400)))
        self._put('thumb_hover', stretch(thumb(px(12), px(24), px(6), mix(c['panel'], c['muted'], 0.8)), 0, tb, None,
                                         px(400)))
        self._put('tab', stretch(underline(px(12), px(12), px(2), c['bg']), px(4), 0, px(160)))
        self._put('tab_hover', stretch(underline(px(12), px(12), px(2), c['border']), px(4), 0, px(160)))
        self._put('tab_selected', stretch(underline(px(12), px(12), px(2), c['gold']), px(4), 0, px(160)))
        # thanh tiến độ: rãnh mảnh bo tròn, nhạt khi chưa chạy; phần đã chạy màu vàng
        bh = px(6)
        self._put('pbar_trough', stretch(rounded_rect(px(24), bh, bh / 2, mix(c['bg'], c['hover'], 0.7)), px(3), 0, px(400)))
        self._put('pbar', stretch(rounded_rect(px(24), bh, bh / 2, c['gold']), px(3), 0, px(400)))
        # nhãn trạng thái dạng viên thuốc: nền nhạt cùng màu chữ
        ph = px(22)
        for key in self.PILLS:
            self._put(f'pill_{key}', stretch(rounded_rect(ph + px(8), ph, ph / 2, mix(c['bg'], c[key], 0.16)),
                                             ph // 2, 0, px(240)))
        self._drawn[palette] = self._drawing
        if not self.created:
            self._create(r, cr, fr, ph)
            self.created = True

    def _styles(self, c):
        """Style chữ theo bảng màu (không cần ảnh)."""
        px = self.px
        # góc trong suốt của mỗi đoạn lộ màu rãnh, góc của rãnh lộ màu thẻ: cả nút đọc thành một khối bo tròn
        self.style.configure('Seg.TRadiobutton', foreground=c['muted'], background=mix(c['card'], c['bg'], 0.6),
                             font=(FONT, 9), anchor='center', padding=(px(12), px(2)))
        self.style.configure('SegTrack.TFrame', background=c['card'])
        self.style.map('Seg.TRadiobutton', foreground=[('disabled', c['disabled']), ('selected', c['fg']),
                                                       ('active', c['fg'])])
        # chữ mờ trong ô nhập trống (Placeholder): nền = nền ô nhập, ô bị khoá thì nền ô khoá
        self.style.configure('Hint.TLabel', background=c['panel'], foreground=c['disabled'], font=(FONT, 8))
        self.style.configure('HintOff.TLabel', background=mix(c['bg'], c['card'], 0.5), foreground=c['disabled'],
                             font=(FONT, 8))
        self.style.configure('Link.TLabel', background=c['card'], foreground=c['muted'], font=(FONT, 9))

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
        s.element_create('Run.trough', 'image', im['pbar_trough'], border=(px(3), 0), sticky='ew')
        s.element_create('Run.pbar', 'image', im['pbar'], border=(px(3), 0), sticky='nsw')
        s.layout('Run.Horizontal.TProgressbar', [('Run.trough', {'sticky': 'ew', 'children': [
            ('Run.pbar', {'side': 'left', 'sticky': 'ns'})]})])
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
        # nút bật / tắt đang bật: cả nút tô màu nhấn (WinUI ToggleButton, Apple HIG toggles); tên con của Icon.TButton để
        # giữ padding mà mỗi tool đặt cho Icon.TButton
        s.element_create('IconOn.button', 'image', im['IconOn.btn'], ('disabled', im['IconOn.btn_disabled']),
                         ('pressed', im['IconOn.btn_pressed']), ('active', im['IconOn.btn_hover']), border=border,
                         padding=self.px(2), width=0, height=0, sticky='nsew')
        s.layout('On.Icon.TButton', [('IconOn.button', {'sticky': 'nsew', 'children': [
            ('Button.padding', {'sticky': 'nsew', 'children': [('Button.label', {'sticky': 'nsew'})]})]})])
        sb = self.px(5) + self.px(2)
        s.element_create('Seg.track', 'image', im['seg_track'], border=sb, padding=self.px(2), width=0, height=0,
                         sticky='nsew')
        s.layout('SegTrack.TFrame', [('Seg.track', {'sticky': 'nsew'})])
        s.element_create('Seg.button', 'image', im['seg_off'], ('disabled', 'selected', im['seg_on_disabled']),
                         ('disabled', im['seg_off']), ('selected', im['seg_on']), ('active', im['seg_off_hover']),
                         border=sb, padding=0, width=0, height=0, sticky='nsew')
        s.layout('Seg.TRadiobutton', [('Seg.button', {'sticky': 'nsew', 'children': [
            ('Radiobutton.padding', {'sticky': 'nsew', 'children': [('Radiobutton.label', {'sticky': ''})]})]})])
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


def confirm(widget, colors, title, message, action, cancel, danger=True):
    """Hộp thoại hỏi lại trước một việc khó đảo ngược (Fluent ContentDialog, Apple HIG alert): tiêu đề là câu hỏi, nút
    chính gọi đúng tên việc (vd. "Xoá tất cả", màu đỏ khi `danger`), nút Huỷ bên phải và được chọn sẵn; Esc, Enter trên
    nút Huỷ hay đóng cửa sổ đều là Huỷ. Cùng màu với tool, nằm giữa cửa sổ tool, chặn tool tới khi trả lời (modal).
    Trả về True nếu bấm nút chính."""
    from report import ReportWindow         # vùng dùng được của màn hình chứa tool (report không import module này)
    c, owner = colors, widget.winfo_toplevel()
    scale = owner.winfo_fpixels('1i') / 96          # cỡ theo độ phóng màn hình, như Skin

    def px(n):
        return max(1, round(n * scale))
    win = tk.Toplevel(owner, bg=c['bg'], padx=px(20), pady=px(16))
    win.withdraw()                          # đặt đúng chỗ rồi mới hiện (không loé ở góc màn hình)
    win.title(title)
    win.resizable(False, False)
    win.transient(owner)
    answer = []

    def choose(ok):
        if ok:
            answer.append(True)
        win.destroy()
    tk.Label(win, text=title, bg=c['bg'], fg=c['fg'], font=(FONT + ' Semibold', 11), anchor='w',
             justify='left').pack(fill='x')
    tk.Label(win, text=message, bg=c['bg'], fg=c['muted'], font=(FONT, 9), wraplength=px(360), anchor='w',
             justify='left').pack(fill='x', pady=(px(6), px(16)))
    # nút đang được chọn (phím Enter bấm nút đó) có viền: thấy rõ Huỷ được chọn sẵn, Tab sang nút chính cũng thấy
    s = ttk.Style(win)
    for kind in ('', 'Danger.'):
        s.layout(f'Dlg.{kind}TButton', [(f'{kind}Round.button', {'sticky': 'nsew', 'children': [
            ('Button.focus', {'sticky': 'nsew', 'children': [
                ('Button.padding', {'sticky': 'nsew', 'children': [('Button.label', {'sticky': 'nsew'})]})]})]})])
        s.configure(f'Dlg.{kind}TButton', focuscolor=c['fg'] if kind else c['accent'], focusthickness=1)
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
    left, top, right, bottom = ReportWindow.work_area(owner)       # giữ trong màn hình của tool, không tràn mép
    x, y = max(left, min(x, right - w)), max(top, min(y, bottom - h - px(40)))
    win.geometry(f'+{x}+{y}')
    win.deiconify()
    no.focus_set()
    win.grab_set()
    owner.wait_window(win)
    return bool(answer)


class Tip:
    """Chú thích nhỏ khi rê chuột vào một widget. Đổi chữ: gán `text`. Mặc định một dòng, canh mép phải theo widget;
    `wrap` (px): xuống dòng khi dài hơn, `left=True`: canh mép trái (widget ở cột trái, chú thích dài)."""

    def __init__(self, widget, text, wrap=0, left=False):
        self.widget, self.text, self.win, self.job = widget, text, None, None
        self.wrap, self.left = wrap, left
        widget.bind('<Enter>', lambda e: self._later(), add='+')
        widget.bind('<Leave>', lambda e: self._hide(), add='+')
        widget.bind('<ButtonPress>', lambda e: self._hide(), add='+')

    def _later(self):
        self._hide()
        self.job = self.widget.after(500, self._show)

    def _show(self):
        self.job = None
        if not self.text:
            return
        self.win = tk.Toplevel(self.widget)
        self.win.overrideredirect(True)
        self.win.attributes('-topmost', True)
        tk.Label(self.win, text=self.text, bg='#362e6c', fg='#f0f0fc', font=(FONT, 8), padx=6, pady=2,
                 wraplength=self.wrap, justify='left').pack()
        self.win.update_idletasks()
        x = self.widget.winfo_rootx()
        if not self.left:
            x += self.widget.winfo_width() - self.win.winfo_reqwidth()
        self.win.geometry(f'+{x}+{self.widget.winfo_rooty() + self.widget.winfo_height() + 4}')

    def _hide(self):
        if self.job:
            self.widget.after_cancel(self.job)
            self.job = None
        if self.win:
            self.win.destroy()
            self.win = None


class IconBar:
    """Nút cố định ở góc trên bên phải của mọi tool, từ trái sang: âm báo, ghim, thu gọn / hiện đủ, màu nền; cách ra một
    khoảng là nhóm nút liên kết chung của Arkysuite: GitHub, Báo lỗi / Góp ý, Ủng hộ (support.py).
    `commands`, `tips`: dict theo khoá ORDER. show() đặt biểu tượng (BAR_ICONS), bật / tắt và khoá / mở từng nút; nút đang
    bật được tô cả nút màu nhấn, chú thích (tip) nói việc nút sẽ làm khi bấm lúc đó.
    `lang`: hàm trả về ngôn ngữ đang dùng, cho chữ chú thích và menu của các nút liên kết.
    `report`: hàm report(kind) mở cửa sổ Báo lỗi ('bug') / Góp ý ('idea') của tool (report.open_report); nút con bọ (khoá
    'report') mở menu chọn một trong hai (như bản Android). None thì không có nút này. show_links() ẩn / hiện cả nhóm liên kết."""
    ORDER = ('sound', 'pin', 'size', 'theme')

    def __init__(self, parent, skin, commands, tips, lang=lambda: 'en', report=None):
        self.skin, self.buttons, self.tips, self.lang = skin, {}, {}, lang
        self.frame = ttk.Frame(parent)
        for key in self.ORDER:
            button = ttk.Button(self.frame, style='Icon.TButton', command=commands[key], takefocus=False)
            button.pack(side='left', padx=(skin.px(5) if self.buttons else 0, 0))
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
        return self.skin.px(14) if key == 'github' else self.skin.px(5)     # nhóm riêng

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
        """on: True = đang bật (cả nút tô màu nhấn), False = đang tắt (biểu tượng xám), None = nút hành động."""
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
        self.head.pack(fill='x', pady=(skin.px(6), 0))
        self.arrow = ttk.Label(self.head, style='Link.TLabel')
        self.arrow.pack(side='left')
        self.label = ttk.Label(self.head, style='Link.TLabel')
        self.label.pack(side='left', padx=(skin.px(3), 0))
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
            # thân thụt vào thẳng với chữ của dòng tiêu đề (sau mũi tên + khe 3 px): nhìn là biết thuộc mục gập / mở
            indent = self.arrow.winfo_reqwidth() + self.skin.px(3)
            self.body.pack(fill='x', after=self.head, pady=(self.skin.px(4), 0), padx=(indent, 0))
        else:
            self.body.pack_forget()


class Placeholder:
    """Chữ mờ trong ô nhập khi ô trống và không đang gõ (ví dụ "no limit"); không đụng tới nội dung ô.
    Gọi refresh() sau khi khoá / mở ô (nền chữ theo nền ô)."""

    def __init__(self, entry, var, text=''):
        self.entry, self.var = entry, var
        self.hint = ttk.Label(entry, text=text, style='Hint.TLabel', cursor='xterm')
        self.hint.bind('<Button-1>', lambda e: entry.instate(['disabled']) or entry.focus_set())     # ô khoá: không vào gõ
        var.trace_add('write', lambda *a: self.refresh())
        entry.bind('<FocusIn>', lambda e: self.refresh(), add='+')
        entry.bind('<FocusOut>', lambda e: self.refresh(), add='+')
        self.refresh()

    def refresh(self):
        try:
            typing = self.entry.focus_get() is self.entry
        except (KeyError, tk.TclError):         # focus_get lỗi khi tiêu điểm nằm ở cửa sổ thả xuống của ô chọn
            typing = False
        if self.var.get() or typing:
            self.hint.place_forget()
            return
        self.hint.configure(style='HintOff.TLabel' if self.entry.instate(['disabled']) else 'Hint.TLabel')
        self.hint.place(relx=1.0, x=-6, rely=0.5, anchor='e')
