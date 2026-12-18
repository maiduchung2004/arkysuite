"""Bảng màu dùng chung giữa cửa sổ chung (hub.py) và mọi tool (shared/ui_style.py). Chỉ dùng thư viện có sẵn.

Muốn đổi màu: chỉ sửa BASE bên dưới (cùng tên, cùng giá trị với màu gốc của bản Android trong
android/app/src/main/res/values{,-night}/colors.xml; tests/test_theme.py kiểm hai bên khớp và kiểm độ tương phản).
Các màu còn lại (hover, viền nút đang rê, chữ mờ khi tắt, chú thích...) được pha từ BASE trong _roles(), mỗi tỉ lệ
pha một hằng số, nên đổi một màu gốc thì mọi chỗ dùng nó đổi theo. Tím + mù tạt: Đại ca chọn 18/12.
"""

# Màu gốc của mỗi giao diện (tên như bản Android). primary: tiêu đề, nút chính, link, ô tích, công tắc, tab đang chọn;
# accent (mù tạt): màu nhấn duy nhất còn lại (nút Start, cảnh báo). bar: thanh trên/menu; card: thẻ, nút thường.
BASE = {
    'light': {'bg': '#f5f3fc', 'bar': '#eae6f8', 'card': '#ffffff', 'border': '#cbc5e3', 'fg': '#1c1640', 'muted': '#615b84',
              'primary': '#5b3dbf', 'on_primary': '#ffffff', 'accent': '#d9a846', 'on_accent': '#1c1640',
              'warn': '#7a4f00', 'ok': '#146b30', 'err': '#b5263d'},
    'dark': {'bg': '#1e142b', 'bar': '#291c38', 'card': '#312243', 'border': '#6b5584', 'fg': '#f0f0fc', 'muted': '#b5a7c1',
             'primary': '#b7a3f7', 'on_primary': '#1e142b', 'accent': '#d9a846', 'on_accent': '#1e142b',
             'warn': '#d9a846', 'ok': '#81d8a5', 'err': '#ff8d93'},
}

# Tỉ lệ pha (0 = giữ màu đầu, 1 = thành màu sau), sáng / tối
HOVER = {'light': 0.14, 'dark': 0.12}          # nền khi rê chuột: thẻ pha màu chính
PRIMARY_HOVER = {'light': 0.18, 'dark': 0.25}  # nút màu chính khi rê: tối hơn (sáng) / sáng hơn (tối)
ACCENT_HOVER = {'light': 0.08, 'dark': 0.15}   # nút Start khi rê
DISABLED = 0.45                                # chữ của thứ đang tắt: chữ phụ pha về màu thẻ
MENU_HOVER = {'light': 0.08, 'dark': 0.14}     # mục menu của cửa sổ chung khi rê: thanh menu pha màu chính
SLOT = 0.08                                    # nền ô pre-ban của Draft Helper (chỉ giao diện sáng)


def _mix(a, b, t):
    """Màu giữa a và b (t = 0 -> a, 1 -> b), dạng '#rrggbb'."""
    ra, rb = (tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)) for c in (a, b))
    return '#' + ''.join(f'{round(x + (y - x) * t):02x}' for x, y in zip(ra, rb))


def _roles(theme):
    """Tên màu mà ui_style và các tool dùng, lấy từ BASE. panel: nền nút và thẻ trong; card: nền thẻ ngoài (giao diện
    tối dùng màu thanh để thẻ thấp hơn nút một bậc)."""
    b, dark = BASE[theme], theme == 'dark'
    away = '#ffffff' if dark else '#000000'    # rê chuột: sáng lên ở giao diện tối, tối đi ở giao diện sáng
    tip = BASE['dark']                         # chú thích: cùng một màu tối ở cả hai giao diện (đổi card/primary tối là đổi cả nó)
    return {'bg': b['bg'], 'panel': b['card'], 'card': b['bar'] if dark else b['card'],
            'hover': _mix(b['card'], b['primary'], HOVER[theme]), 'fg': b['fg'], 'muted': b['muted'],
            'disabled': _mix(b['muted'], b['card'], DISABLED), 'border': b['border'],
            'accent': b['primary'], 'accent_fg': b['on_primary'], 'accent_hover': _mix(b['primary'], away, PRIMARY_HOVER[theme]),
            'ok': b['ok'], 'bad': b['err'], 'warn': b['warn'],
            'gold': b['accent'], 'gold_fg': b['on_accent'], 'gold_hover': _mix(b['accent'], away, ACCENT_HOVER[theme]),
            'tip_bg': _mix(tip['card'], tip['primary'], HOVER['dark']), 'tip_fg': tip['fg'],
            'slot': None if dark else _mix(b['card'], b['primary'], SLOT)}


# gold: chỉ nút chính (Start); accent (màu chính): thứ bấm được, công tắc, ô tích, tab đang chọn, thanh tiến độ, viền focus.
# tip_bg / tip_fg: chú thích khi rê chuột (ui_style.Tip). slot: nền ô pre-ban của Draft Helper (None = màu mặc định).
PALETTES = {theme: _roles(theme) for theme in BASE}

_HUB_KEYS = ('bg', 'fg', 'muted', 'border', 'accent', 'accent_fg', 'ok', 'bad', 'warn', 'gold', 'gold_fg', 'panel')
HUB_PALETTES = {theme: {**{k: PALETTES[theme][k] for k in _HUB_KEYS}, 'menu': BASE[theme]['bar'],
                        'hover': _mix(BASE[theme]['bar'], BASE[theme]['primary'], MENU_HOVER[theme])}
                for theme in BASE}
