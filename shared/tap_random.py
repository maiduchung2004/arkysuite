"""Shared random tap delay, hold, and offset helpers (specs/WAITS.md §5)."""
from __future__ import annotations

import math
import random

# (lo, hi, mode) in seconds
SHOP_DELAY = (0.080, 0.260, 0.140)
SHOP_HOLD = (0.050, 0.110, 0.080)
TOOL_DELAY = (0.150, 0.450, 0.250)
TOOL_HOLD = (0.060, 0.130, 0.095)

TAP_BOX = 0.8
TAP_OFFSET = (40, 10)
SCROLL_OFFSET = (25, 25)


def tri(lo: float, hi: float, mode: float | None = None, u_fn=random.random) -> float:
    """One-draw inverse-CDF triangular sample in [lo, hi] (symmetric when mode is None)."""
    if hi <= lo:
        return float(lo)
    m = (lo + hi) / 2.0 if mode is None else min(max(mode, lo), hi)
    u = float(u_fn())
    if u <= 0.0:
        return float(lo)
    if u >= 1.0:
        return float(hi)
    span = hi - lo
    fc = (m - lo) / span
    if u < fc:
        return lo + math.sqrt(u * span * (m - lo))
    return hi - math.sqrt((1.0 - u) * span * (hi - m))


def delay_s(enabled: bool, shop: bool = False, base: float = 0.0, u_fn=random.random) -> float:
    """Pre-tap wait in seconds: base + triangular extra delay when enabled."""
    if not enabled:
        return base
    return base + tri(*(SHOP_DELAY if shop else TOOL_DELAY), u_fn=u_fn)


def hold_s(enabled: bool, shop: bool = False, u_fn=random.random) -> float | None:
    """Hold duration in seconds when enabled, else None so the input layer keeps its platform minimum."""
    if not enabled:
        return None
    return tri(*(SHOP_HOLD if shop else TOOL_HOLD), u_fn=u_fn)


def jitter(bx: float, by: float, spread: tuple[float, float], enabled: bool = True,
           u_fn=random.random) -> tuple[float, float]:
    """Symmetric triangular offset within +/-spread around (bx, by)."""
    if not enabled:
        return float(bx), float(by)
    dx, dy = spread
    return (
        bx + (tri(-dx, dx, 0.0, u_fn) if dx > 0 else 0.0),
        by + (tri(-dy, dy, 0.0, u_fn) if dy > 0 else 0.0),
    )


def jitter_box(cx: float, cy: float, w: float, h: float, enabled: bool = True,
               min_y: float | None = None, u_fn=random.random) -> tuple[float, float]:
    """Symmetric triangular offset inside the inner TAP_BOX share of a button box."""
    x, y = jitter(cx, cy, (w * TAP_BOX / 2.0, h * TAP_BOX / 2.0), enabled=enabled, u_fn=u_fn)
    if min_y is not None and y < min_y:
        y = float(min_y)
    return x, y


def scroll_shift(enabled: bool, u_fn=random.random) -> tuple[float, float]:
    """Symmetric triangular (dx, dy) shift for scroll/swipe start points."""
    if not enabled:
        return 0.0, 0.0
    return jitter(0.0, 0.0, SCROLL_OFFSET, enabled=True, u_fn=u_fn)


def shift_drag_y(by0: float, by1: float, dy: float, max_y: float) -> tuple[float, float]:
    """Shift both drag endpoints by dy, clamped to [0, max_y] while preserving drag length when possible."""
    lo = min(by0, by1)
    hi = max(by0, by1)
    clamped_dy = max(-lo, min(max_y - hi, dy))
    return by0 + clamped_dy, by1 + clamped_dy
