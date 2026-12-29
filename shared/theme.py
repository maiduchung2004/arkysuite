"""Change colours only in BASE: same names and values as android/app/src/main/res/values{,-night}/colors.xml.
tests/test_theme.py checks the match and the contrast. Other colours are blended from BASE in _roles()."""

BASE = {
    'light': {'bg': '#f5f3fc', 'bar': '#eae6f8', 'card': '#ffffff', 'border': '#cbc5e3', 'fg': '#1c1640', 'muted': '#615b84',
              'primary': '#5b3dbf', 'on_primary': '#ffffff', 'accent': '#d9a846', 'on_accent': '#1c1640',
              'warn': '#7a4f00', 'ok': '#146b30', 'err': '#b5263d'},
    'dark': {'bg': '#1e142b', 'bar': '#291c38', 'card': '#312243', 'border': '#6b5584', 'fg': '#f0f0fc', 'muted': '#b5a7c1',
             'primary': '#b7a3f7', 'on_primary': '#1e142b', 'accent': '#d9a846', 'on_accent': '#1e142b',
             'warn': '#d9a846', 'ok': '#81d8a5', 'err': '#ff8d93'},
}

HOVER = {'light': 0.14, 'dark': 0.12}
PRIMARY_HOVER = {'light': 0.18, 'dark': 0.25}
ACCENT_HOVER = {'light': 0.08, 'dark': 0.15}
PRESSED = 0.12
DISABLED = 0.45
HINT = {'light': 0.14, 'dark': 0.22}
MENU_HOVER = {'light': 0.08, 'dark': 0.14}
SLOT = 0.08
CARD_LINE = 0.55
OPPONENT = '#d0483e'
OPPONENT_SHIFT = {'light': 0.10, 'dark': 0.25}
BANNED_FG = 0.6
# Corner radius per element kind on PC, px at 100 %. Smaller than Android's and iPhone's on purpose: PC controls
# are about half as tall, so their numbers read as pills here. Every button but the main row takes 'control'.
CORNERS = {'check': 2, 'control': 4, 'card': 8, 'action': 8}


def _mix(a, b, t):
    ra, rb = (tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)) for c in (a, b))
    return '#' + ''.join(f'{round(x + (y - x) * t):02x}' for x, y in zip(ra, rb))


def _roles(theme):
    """card_line matches Android and iOS in both themes (softened in dark, full border in light).
    opp must stay readable on card, bg and panel. Banned cards (banned*) are dark in both themes,
    so they use BASE['dark'] on purpose; tooltips follow the active theme."""
    b, dark = BASE[theme], theme == 'dark'
    away = '#ffffff' if dark else '#000000'
    dark_base = BASE['dark']
    return {'bg': b['bg'], 'panel': b['card'], 'card': b['card'],
            'hover': _mix(b['card'], b['primary'], HOVER[theme]), 'fg': b['fg'], 'muted': b['muted'],
            'hint': _mix(b['muted'], b['card'], HINT[theme]), 'disabled': _mix(b['muted'], b['card'], DISABLED),
            'border': b['border'],
            'card_line': _mix(b['card'], b['border'], CARD_LINE) if dark else b['border'],
            'accent': b['primary'], 'accent_fg': b['on_primary'], 'accent_hover': _mix(b['primary'], away, PRIMARY_HOVER[theme]),
            'ok': b['ok'], 'bad': b['err'], 'warn': b['warn'],
            'gold': b['accent'], 'gold_fg': b['on_accent'], 'gold_hover': _mix(b['accent'], away, ACCENT_HOVER[theme]),
            'tip_bg': _mix(b['card'], b['primary'], HOVER['dark']) if dark else b['card'], 'tip_fg': b['fg'],
            'slot': None if dark else _mix(b['card'], b['primary'], SLOT),
            'opp': _mix(OPPONENT, away, OPPONENT_SHIFT[theme]),
            'banned': dark_base['err'], 'banned_fg': _mix(dark_base['fg'], dark_base['muted'], BANNED_FG), 'banned_bg': dark_base['bar']}


PALETTES = {theme: _roles(theme) for theme in BASE}

_HUB_KEYS = ('bg', 'fg', 'muted', 'hint', 'border', 'card_line', 'accent', 'accent_fg', 'ok', 'bad', 'warn',
             'gold', 'gold_fg', 'gold_hover', 'panel')
HUB_PALETTES = {theme: {**{k: PALETTES[theme][k] for k in _HUB_KEYS}, 'menu': BASE[theme]['bar'],
                        'hover': _mix(BASE[theme]['bar'], BASE[theme]['primary'], MENU_HOVER[theme])}
                for theme in BASE}
