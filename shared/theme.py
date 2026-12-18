"""Bảng màu dùng chung giữa cửa sổ chung (hub.py) và mọi tool (shared/ui_style.py). Chỉ dùng thư viện có sẵn."""

# gold: chỉ nút chính (Start); accent (xanh Arky): thứ bấm được, công tắc, ô tích, tab đang chọn, thanh tiến độ, viền focus.
# tip_bg / tip_fg: chú thích khi rê chuột (ui_style.Tip), cùng một màu tối ở cả hai giao diện như trước.
PALETTES = {
    'light': {'bg': '#f5f3fc', 'panel': '#ffffff', 'card': '#ffffff', 'hover': '#e8e4f7', 'fg': '#1c1640', 'muted': '#615b84', 'disabled': '#a29dbb',
              'border': '#cbc5e3', 'accent': '#2359b3', 'accent_fg': '#ffffff', 'accent_hover': '#1b4a98', 'ok': '#146b30', 'bad': '#b5263d',
              'warn': '#8c4a00', 'gold': '#f5b21a', 'gold_fg': '#1c1640', 'gold_hover': '#e3a00a', 'tip_bg': '#362e6c', 'tip_fg': '#f0f0fc',
              'slot': '#e9eef7'},                               # slot: nền ô pre-ban của Draft Helper (None = màu mặc định)
    'dark': {'bg': '#181336', 'panel': '#282154', 'card': '#211b48', 'hover': '#362e6c', 'fg': '#f0f0fc', 'muted': '#aaa8d0', 'disabled': '#7671a2',
             'border': '#5d549a', 'accent': '#8fcbff', 'accent_fg': '#181336', 'accent_hover': '#b5deff', 'ok': '#81d8a5', 'bad': '#ff8d93',
             'warn': '#ffb766', 'gold': '#ffc83d', 'gold_fg': '#181336', 'gold_hover': '#ffd873', 'tip_bg': '#362e6c', 'tip_fg': '#f0f0fc',
             'slot': None},
}

_HUB_KEYS = ('bg', 'fg', 'muted', 'border', 'accent', 'ok', 'bad', 'warn', 'gold', 'gold_fg', 'panel')
HUB_PALETTES = {
    'light': {**{k: PALETTES['light'][k] for k in _HUB_KEYS}, 'menu': '#eae6f8', 'hover': '#dcd6f1'},
    'dark': {**{k: PALETTES['dark'][k] for k in _HUB_KEYS}, 'menu': '#211b48', 'hover': PALETTES['dark']['hover']},
}
