"""Emulator screens from 4:3 to 32:9: the Leif number across two picture sources, the cutscene marks, and where taps land."""
import os
import sys
from types import SimpleNamespace

import cv2
import numpy as np

import _common  # noqa: F401
import arb
import run_waits
from _common import report
from base_layout import to_base
from build_assets import ALL_NATIVE_SIZES, native_frame
from test_cutscene import HINT, RING, VIDEO, Game, near, run
from test_fade_in import SteppedClock, SteppedStop

SOURCE_SIZES = ((1440, 1080), (1728, 1080), (1280, 720), (1920, 1080), (2340, 1080), (2520, 1080))
SOURCE_CHECK_SIZES = ((1440, 1080), (1512, 1080), (1620, 1080), (1726, 1080), (1728, 1080), (1280, 720), (1440, 810),
                      (1600, 900), (1920, 1080), (2160, 1080), (2340, 1080), (2400, 1080), (2520, 1080))
SMALL_WINDOWS = (((1440, 1080), 971), ((1440, 1080), 961), ((1728, 1080), 976), ((1620, 1080), 1006), ((1440, 1080), 723),
                 ((1920, 1080), 723), ((1920, 1080), 801), ((1280, 720), 741), ((1280, 720), 1011), ((2340, 1080), 887),
                 ((2520, 1080), 954))
CUTSCENE_SIZES = ((1080, 1080), (1440, 1080), (1728, 1080), (2160, 1080), (2400, 1080), (2520, 1080), (3840, 1080))
BUTTONS = {
    'stage_ready': ((arb.STAGE_READY, 'R'),), 'supporter': ((arb.SELECT_TEAM, 'R'),), 'ready': ((arb.START_BTN, 'R'),),
    'quick_battling': ((arb.QUICK_TOGGLE, 'R'),),
    'purchase_energy': ((arb.PE_CANCEL, 'C'), (arb.PE_LEIF_OPTION, 'C'), (arb.PE_BUY, 'C')),
    'skip_popup_story': ((arb.SKIP_CONFIRM, 'C'),), 'friendly_portal_popup': ((arb.STOP_EXPLORING_BTN, 'C'),),
    'result': ((arb.RESULT_CONFIRM, 'R'),), 'try_again': ((arb.TRY_AGAIN, 'R'), (arb.LEAVE_BTN, 'L')),
    'friend_request': ((arb.FRIEND_CANCEL, 'C'),), 'wanted_poster': ((arb.WANTED_CONFIRM, 'C'),),
    'connection_unlocked': ((arb.OK_POPUP_BTN, 'C'),),
}


def raw_picture(name):
    return cv2.imdecode(np.fromfile(native_frame(name), np.uint8), cv2.IMREAD_COLOR)


def device(size):
    win = arb.EmuWindow.__new__(arb.EmuWindow)
    win.size = size
    return win


def on_screen(frame, size):
    """A saved 16:9 frame as a `size` screen shows it: its content in the middle, black around it."""
    w, h = size
    scale = min(w / arb.BASE_W, h / arb.BASE_H)
    raw = np.zeros((h, w, 3), np.uint8)
    cw, ch = round(arb.BASE_W * scale), round(arb.BASE_H * scale)
    x, y = (w - cw) // 2, (h - ch) // 2
    raw[y:y + ch, x:x + cw] = cv2.resize(frame, (cw, ch), interpolation=cv2.INTER_LINEAR)
    return raw


def number_box(raw, dx=0):
    """Where the Leif number is on the device. `dx`: arb.PE_STONE_DX for the Skystone number."""
    img = to_base(raw)
    x0, y0, x1, y1 = arb.shift_reg(arb.PE_LEIF_OWNED, arb.layout(img)[1] + dx, img.shape[1])
    win = device(raw.shape[1::-1])
    return *win._to_device(x0, y0 - 1), *win._to_device(x1, y1)


def other_number(raw, source=-2, target=-1, dx=0):
    """The same popup with the digit `source` copied over the digit `target` (counted from the end)."""
    ax, ay, bx, by = number_box(raw, dx)
    part, out = raw[ay:by, ax:bx].astype(int), raw.copy()
    ink = part[..., 1] - part[..., 0]
    edges = np.flatnonzero(np.diff(np.r_[False, (ink - np.median(ink) > 60).any(axis=0), False].astype(int)))
    digits = [(ax + a - 1, ax + b + 1) for a, b in edges.reshape(-1, 2)]
    (a, b), (c, d) = digits[source], digits[target]
    width = min(b - a, d - c)
    out[ay:by, c:c + width] = raw[ay:by, a:a + width]
    return out


def green(part):
    return part[..., 1].astype(float) - part[..., 0]


def colours(part):
    """(background, text) of a number."""
    return np.median(part.reshape(-1, 3), axis=0), part.reshape(-1, 3)[np.argmax(green(part))].astype(float)


def leif_from_stones(raw, dark=False):
    """The Skystone number in the place of the Leif number: real pixels of more digits. `dark`: on the background and in
    the colour of the Leif number."""
    (ax, ay, bx, by), (sx, *_), out = number_box(raw), number_box(raw, arb.PE_STONE_DX), raw.copy()
    part = raw[ay:by, sx:sx + bx - ax]
    if dark:
        (back, text), (leif_back, leif_text) = map(colours, (part, raw[ay:by, ax:bx]))
        ink = np.clip((green(part) - green(back)) / (green(text) - green(back)), 0, 1)
        part = np.round(leif_back + (leif_text - leif_back) * ink[..., None])
    out[ay:by, ax:bx] = part
    return out


def steps(size):
    """(name, popup, the same popup with one digit a step lower) for the two steps that look most alike."""
    nine, six = (raw_picture(f'{name}_{size[0]}x{size[1]}.png') for name in ('insufficient_energy', 'purchase_energy'))
    for dark in (False, True):
        for name, raw, source, target in (('18914 -> 18814', nine, -4, -3), ('3576 -> 3575', six, -3, -1)):
            yield name + ' nền tối' * dark, leif_from_stones(raw, dark), \
                leif_from_stones(other_number(raw, source, target, arb.PE_STONE_DX), dark)


def source_width(raw, size):
    """Width of the window picture whose Leif number, scaled without the device size, differs most from a screencap."""
    w, h = size

    def number(raw):
        x0, y0, x1, y1 = arb.shift_reg(arb.PE_LEIF_OWNED, arb.layout(to_base(raw, size))[1], arb.MAX_CONTENT_W * 2)
        return cv2.cvtColor(to_base(raw)[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY)
    full = number(raw)
    widths = [x for x in range(960, min(w, 1900), 20) if x * h / w >= arb.BASE_H]
    return max(widths, key=lambda x: arb.Vision.changed_px(full, number(small(raw, x, size))))


def small(raw, width, size, how=cv2.INTER_AREA):
    return cv2.resize(raw, (width, round(width * size[1] / size[0])), interpolation=how)


class Popup(arb.EmuWindow):
    """The Energy popup. `answers`: what each Buy tap does. `sources`: where the pictures come from, in turn: 0 a screencap,
    1 the emulator window; `after`: the same once Buy was tapped. `native`: the screencap the tool asks for works;
    `native_after`: the same once Buy was tapped. `frozen`: the window keeps the picture from before the first Buy.
    `memu`: pictures come from the window only."""
    via_adb = True

    def __init__(self, size, answers, sources=(1, 0), after=None, native=True, width=None, numbers=None,
                 native_after=None, frozen=False, memu=False):
        self.size, self.answers, self.sources, self.after, self.native = size, list(answers), sources, after, native
        self.native_after, self.frozen, self.memu = native if native_after is None else native_after, frozen, memu
        popup, ready = (raw_picture(f'{name}_{size[0]}x{size[1]}.png') for name in ('insufficient_energy', 'ready'))
        self.width = width or source_width(popup, size)
        old, new = numbers or (popup, other_number(popup))
        self.pictures = {'ignored': old, 'number': new, 'bought': ready}
        self.shown, self.looks, self.taps = 'ignored', -1, []
        self.scaled = {name: (raw, small(raw, self.width, size)) for name, raw in self.pictures.items()}
        self._fast_checked = False
        self.serial = self.hwnd = None
        self.grabber = SimpleNamespace(native=self.scaled['ignored'][1].shape[1::-1])

    def _needs_window(self):
        return self.memu

    def alive(self):
        return True

    def minimized(self):
        return False

    def cursor_on_game(self):
        return None

    def capture_raw(self):
        self.looks += 1
        source = self.sources[self.looks % len(self.sources)]
        return self.scaled['ignored' if self.frozen and source else self.shown][source]

    def capture_native(self):
        return self.scaled[self.shown][0] if self.native else None

    def click(self, bx, by, hold=0, before_down=None):
        before_down()
        self.taps.append(self._to_device(bx, by))
        self.shown = self.answers.pop(0)
        self.sources, self.native = self.after or self.sources, self.native_after


def buy(size, answers, **kw):
    """The limit for an unknown end of the purchase is cut to 10 s: a second Buy comes after 2.5 s or never."""
    clock = SteppedClock()
    real_time, real_wait = arb.time, arb.UNKNOWN_WAIT
    arb.time = run_waits.time = clock
    arb.UNKNOWN_WAIT = 10.0
    try:
        game = Popup(size, answers, **kw)
        bot = arb.RepeatBot(game, arb.Settings(buy_energy_with_leif=True, max_leif=1), on_log=lambda *_: None)
        bot._stop = SteppedStop(clock)
        try:
            bot.handle_energy_popup(bot.grab())
            code = ''
        except arb.BotError as e:
            code = e.code
        return game, bot, code
    finally:
        arb.time = run_waits.time = real_time
        arb.UNKNOWN_WAIT = real_wait


def leif_cases():
    for size in SOURCE_SIZES:
        name = f'{size[0]}x{size[1]}'
        for first, sources in (('cửa sổ', (1, 0)), ('screencap', (0, 1)), ('riêng cửa sổ', (1,))):
            game, bot, code = buy(size, ('ignored', 'bought'), sources=sources)
            yield (len(game.taps), bot.leif_used, code) == (2, 1, ''), \
                f'{name}, ảnh đầu từ {first}: cú Mua bị bỏ qua được bấm lại đúng một lần', \
                (game.width, game.taps, bot.leif_used, code)
            buy_x = size[0] / 2 + (arb.PE_BUY[0] - 480) * min(size[0] / 960, size[1] / 540)
            yield all(abs(x - buy_x) <= 2 for x, _ in game.taps), f'{name}: bấm đúng nút Mua', (buy_x, game.taps)
            game, bot, code = buy(size, ('number', 'bought'), sources=sources)
            yield (len(game.taps), bot.leif_used, code) == (1, 0, 'err_after_buy'), \
                f'{name}, ảnh đầu từ {first}: số Leif đã đổi thì không bấm Mua lần hai', \
                (game.taps, bot.leif_used, code)


def lower_number_cases():
    """Buy worked, the number went one step down, and the popup stays: never a second Buy. An ignored Buy gets one."""
    for size, width in SMALL_WINDOWS:
        for step, *numbers in steps(size):
            for name, kw in (('chỉ cửa sổ', {'sources': (1,)}), ('hai nguồn xen kẽ', {}),
                             ('sau cú bấm chỉ còn screencap', {'sources': (1,), 'after': (0,)}),
                             ('nguồn chưa thấy trước cú bấm', {'sources': (1,), 'after': (0,), 'native': False})
                             )[:4 if (size, width) == SMALL_WINDOWS[0] else 1]:
                game, bot, code = buy(size, ('number', 'bought'), width=width, numbers=numbers, **kw)
                yield (len(game.taps), bot.leif_used, code) == (1, 0, 'err_after_buy'), \
                    f'{size} cửa sổ rộng {width}, {step}, {name}: chỉ một cú Mua', (game.taps, bot.leif_used, code)
            game, bot, code = buy(size, ('ignored', 'bought'), width=width, numbers=numbers)
            yield (len(game.taps), bot.leif_used, code) == (2, 1, ''), \
                f'{size} cửa sổ rộng {width}, {step}, hai nguồn xen kẽ: cú Mua bị bỏ qua được bấm lại đúng một lần', \
                (game.taps, bot.leif_used, code)


def repeated_buy_cases():
    """A repeated Buy needs a screencap with the old number; the first screencap normally comes only after the tap."""
    lost, again = (1, 0, 'err_after_buy'), (2, 1, '')
    for size in ((1440, 1080), (1280, 720), (1920, 1080)):
        for name, answers, kw, want in (
                ('cú Mua bị bỏ qua, screencap chỉ xen vào sau cú bấm: bấm lại đúng một lần', ('ignored', 'bought'),
                 {'after': (1, 0)}, again),
                ('cú Mua bị bỏ qua, screencap hỏng sau cú bấm: dừng, không bấm lại', ('ignored', 'bought'),
                 {'native_after': False}, lost),
                ('cửa sổ đứng ở số cũ, screencap hiện số mới: chỉ một cú Mua', ('number',) * 3, {'frozen': True}, lost),
                ('cửa sổ đứng ở số cũ, screencap hỏng sau cú bấm: chỉ một cú Mua', ('number',) * 3,
                 {'frozen': True, 'native_after': False}, lost),
                ('cửa sổ đứng ở số cũ, popup đã đóng: chỉ một cú Mua', ('bought',) * 3, {'frozen': True}, lost),
                ('MEmu không có screencap, cú Mua bị bỏ qua: bấm lại đúng một lần', ('ignored', 'bought'),
                 {'native': False, 'memu': True}, again)):
            game, bot, code = buy(size, answers, sources=(1,), **kw)
            yield (len(game.taps), bot.leif_used, code) == want, f'{size}, {name}', (game.taps, bot.leif_used, code)


def same_window_cases():
    for size in SOURCE_CHECK_SIZES:
        least = (999,)
        for step, *numbers in steps(size):
            for width in range(max(720, round(405 * size[0] / size[1])), min(size[0], 1900) + 1, 9):
                for how in (cv2.INTER_AREA, cv2.INTER_LINEAR):
                    old, new = (arb.Vision.owned_leif(to_base(small(raw, width, size, how), size)) for raw in numbers)
                    least = min(least, (arb.Vision.changed_px(old, new, arb.OWNED_CHANGED_LEVEL_EMU), step, width))
        yield least[0] >= arb.OWNED_CHANGED_PX, f'{size}: số giảm một nấc luôn khác ở mọi cỡ cửa sổ', least


def button_at(raw, point):
    """What the device shows around `point`, at the scale of the base frame."""
    h, w = raw.shape[:2]
    scale = min(w / arb.BASE_W, h / arb.BASE_H)
    x, y = point
    rx, ry = round(24 * scale), round(10 * scale)
    return cv2.resize(raw[y - ry:y + ry, x - rx:x + rx], (48, 20), interpolation=cv2.INTER_AREA)


def tap_cases():
    for name, points in BUTTONS.items():
        twin, scores = raw_picture(f'{name}_1920x1080.png'), {}
        for z in ALL_NATIVE_SIZES:
            raw = raw_picture(f'{name}_{z}.png')
            for point, anchor in points:
                want = button_at(twin, device((1920, 1080))._to_device(*point))
                got = button_at(raw, device(raw.shape[1::-1])._to_device(*arb.RepeatBot._pt(point, anchor, to_base(raw))))
                scores[z, point] = round(float(cv2.matchTemplate(got, want, cv2.TM_CCOEFF_NORMED)[0, 0]), 2)
        yield min(scores.values()) > 0.7, f'{name}: bấm trúng cùng nút như ở 16:9 trên {len(ALL_NATIVE_SIZES)} cỡ', \
            min(scores.items(), key=lambda item: item[1])


class ShapedGame(Game):
    """The cutscene game of test_cutscene on a screen of another shape."""
    def __init__(self, size):
        super().__init__()
        self.size, self.stage = size, to_base(raw_picture(f'stage_ready_{size[0]}x{size[1]}.png'))

    def capture(self):
        return self.stage.copy() if self.state == 'stage' else to_base(on_screen(super().capture(), self.size), self.size)


def cutscene_cases():
    vision = arb.Vision()
    for size in CUTSCENE_SIZES:
        shown = [to_base(on_screen(im, size), size) for im in (HINT, RING, VIDEO)]
        yield [vision.is_cutscene(im) for im in shown] == [True, True, False] and not any(map(vision.screen, shown)), \
            f'{size}: nhận ra cutscene', [vision.cutscene_marks(im) for im in shown]
    for size in ((1440, 1080), (2520, 1080)):
        game = ShapedGame(size)
        run(game, secs=14.0, until=lambda: bool(game.holds))
        middle = arb.layout(game.capture())[1]
        yield bool(game.holds) and near(game.holds[0][:2], (arb.CUTSCENE_PRESS[0] + middle, arb.CUTSCENE_PRESS[1]), (0, 0)) \
            and all(near(p, (arb.CUTSCENE_TAP[0] + middle, arb.CUTSCENE_TAP[1]), (0, 0)) for p in game.blind()), \
            f'{size}: chạm và giữ đúng chỗ', (game.blind(), game.holds)


def main():
    if not os.path.isfile(native_frame('purchase_energy_2520x1080.png')):
        print('  (bỏ qua: không có ảnh calib)')
        return True
    return report([(name, ok, detail) for cases in (leif_cases, lower_number_cases, repeated_buy_cases, same_window_cases, tap_cases,
                                                   cutscene_cases)
                   for ok, name, detail in cases()])


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
