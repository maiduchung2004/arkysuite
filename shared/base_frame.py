"""All screenshots are scaled to BASE_W x BASE_H (wider than 16:9 keeps BASE_H); tool coordinates use this frame.
Change numbers only here (Android: ShopLayout.PC_W / PC_H); never hard-code 960 / 540 elsewhere. 960x540
divides exactly: 1280x720 (x3/4), 1440x810 (x2/3), 1920x1080 (x1/2), 2400x1080 -> 1200x540."""
BASE_W, BASE_H = 960, 540
MAX_CONTENT_W = 1184


def sharp_width(w, h):
    """Width of the 16:9 picture with the same detail as a w x h one: a wide picture is scaled by its height."""
    return min(w, round(h * BASE_W / BASE_H))
