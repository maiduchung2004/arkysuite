"""The real emulator window class on raw pictures of every size in calib/: same decisions as the 16:9 twin, taps on the
buttons of the raw picture, and whole runs on a device that only understands device pixels."""
import collections
import glob
import os
import re
import sys

import cv2
import numpy as np

from _common import CALIB, report, shop, temp_logs
from build_assets import GAME_COMMON_CALIB, NATIVE
from test_multiscale import decisions, same
from test_waits import FRAMES, Clock, LoadedVision
import i18n
import run_waits

LIVE = os.path.join(CALIB, NATIVE)
TWINS = ('1920x1080', '1280x720', '960x540')
NAME = re.compile(r'(.+)_(\d+)x(\d+)\.png$')
OTHER_SIZES = ((1080, 1080), (1280, 1024), (3840, 1080), (1920, 540), (1680, 720), (1600, 720), (1280, 800), (1366, 768))
RUN_SIZES = ((1440, 1080), (1728, 1080), (2160, 1080), (2400, 1080), (2520, 1080), (1920, 1080))


def read(path):
    return cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)


def raw(name, size):
    return read(os.path.join(LIVE, f'{name}_{size[0]}x{size[1]}.png'))


class Screen(shop.ShopEmuWindow):
    """An emulator screen showing one raw picture; `sent` holds what reached the device."""

    def __init__(self, img=None):
        super().__init__()
        self.img, self.sent, self.touch = img, [], self

    def alive(self):
        return True

    def minimized(self):
        return False

    offscreen = minimized

    def prepare(self):
        return None

    def cursor_on_game(self):
        return None

    def _start_touch(self):
        pass

    def capture_raw(self):
        self.size = self.img.shape[1], self.img.shape[0]
        return self.img

    def tap(self, x, y, hold, before_down=None):
        if before_down:
            before_down()
        self.sent.append((x, y))

    def swipe(self, x0, y0, x1, y1, ms):
        self.sent += [(x0, y0), (x1, y1)]


def on_screen(size, x, y):
    """Where the game draws a centred base point (measured live): scaled by the 16:9 rectangle that fits the screen."""
    w, h = size
    scale = min(w / shop.BASE_W, h / shop.BASE_H)
    return w / 2 + (x - shop.BASE_W / 2) * scale, h / 2 + (y - shop.BASE_H / 2) * scale


def padded(img, size):
    """A 16:9 picture as the centre of a screen of another shape."""
    w, h = size
    cw, ch = (w, round(w * 9 / 16)) if w / h < 16 / 9 else (round(h * 16 / 9), h)
    out = np.zeros((h, w, 3), np.uint8)
    x, y = (w - cw) // 2, (h - ch) // 2
    out[y:y + ch, x:x + cw] = cv2.resize(img, (cw, ch), interpolation=cv2.INTER_AREA)
    return out


def groups():
    """{(folder, name): {size: path}} of the pictures saved at several sizes, one of them 16:9."""
    out = {}
    for folder in (LIVE, GAME_COMMON_CALIB):
        for path in sorted(glob.glob(os.path.join(folder, '*.png'))):
            m = NAME.match(os.path.basename(path))
            if m:
                out.setdefault((folder, m[1]), {})[f'{m[2]}x{m[3]}'] = path
    return {k: v for k, v in out.items() if len(v) > 1 and any(t in v for t in TWINS)}


def sizes_of(name):
    found = [NAME.match(os.path.basename(p)) for p in glob.glob(os.path.join(LIVE, f'{name}_*x*.png'))]
    return sorted((int(m[2]), int(m[3])) for m in found if m and m[1] == name)


def seen(v, bot, img, name):
    """`name` picks the checks of test_multiscale.decisions."""
    d = decisions(v, bot, img, name)
    d.update(loading=v.is_loading(img), notice=v.has_notice(img), buy_clear=v.is_buy_popup_clear(img), refresh_clear=v.is_refresh_popup_clear(img))
    if name.startswith('popup_buy_'):
        d['popup_items'] = [k for k in shop.ITEMS if v.popup_item_score(img, k) >= shop.POPUP_ITEM_THRESHOLD]
    return d


def decision_cases(v, bot):
    wrong, counts = [], collections.Counter()
    for (folder, name), paths in groups().items():
        twin = next(t for t in TWINS if t in paths)
        want = seen(v, bot, Screen(read(paths[twin])).capture(), name)
        if folder != LIVE:
            del want['covered'], want['notice']     # the same message over other screens; notice: only asked in the shop
        for size, path in paths.items():
            got = seen(v, bot, Screen(read(path)).capture(), name)
            if not same([want, got]):
                wrong.append(f'{name}_{size}: {got} != {want}')
            if folder == LIVE:
                counts[size] += 1
    return [('mọi cỡ ảnh calib: màn hình, dòng, món, bảng, tiền giống ảnh 16:9 cùng màn hình', not wrong, '; '.join(wrong[:4])),
            ('đủ 15 cỡ, mỗi cỡ ít nhất 14 màn hình Secret Shop', len(counts) == 15 and min(counts.values()) >= 14, str(dict(counts)))]


def known_screens(v):
    """Absolute checks, so a twin that is wrong too cannot hide an error."""
    wrong, sizes = [], sizes_of('popup_buy_mystic')
    for w, h in sizes:
        def view(name):
            return Screen(raw(name, (w, h))).capture()
        for key in shop.ITEMS:
            img = view(f'popup_buy_{key}')
            items = [k for k in shop.ITEMS if v.popup_item_score(img, k) >= shop.POPUP_ITEM_THRESHOLD]
            if not v.is_buy_popup_clear(img) or items != [key] or v.is_shop(img) or v.is_refresh_popup(img):
                wrong.append(f'popup_buy_{key} {w}x{h}')
        img = view('popup_refresh')
        if not v.is_refresh_popup_clear(img) or v.is_buy_popup(img) or v.is_shop(img):
            wrong.append(f'popup_refresh {w}x{h}')
        for name, stock in (('shop_top_mystic', True), ('shop_top_mystic_sold', False)):
            hits = [(abs(by - 231) <= 2, bool(ok)) for _, by, ok in v.find_item(view(name), 'mystic')]
            if hits != [(True, stock)]:
                wrong.append(f'{name} {w}x{h} {hits}')
        if v.read_resources(view('shop_top_mystic')) != (210281606, 19264):
            wrong.append(f'money {w}x{h}')
        lost = Screen(read(os.path.join(GAME_COMMON_CALIB, f'connection_error_retry_{w}x{h}.png'))).capture()
        if not v.is_connection_error(lost) or v.is_shop(lost):
            wrong.append(f'connection_error {w}x{h}')
    return [('mọi cỡ: bảng mua đúng món, bảng làm mới, còn hàng / đã bán, tiền, mất kết nối', not wrong and len(sizes) == 15, '; '.join(wrong[:6]))]


def area(img, box, margin):
    """A button with `margin` base px around it, cut from the raw picture at the pixels taps are sent to."""
    emu, (cx, cy, w, h) = Screen(img), box
    emu.capture()
    w, h = round(w) + 2 * margin, round(h) + 2 * margin
    (x0, y0), (x1, y1) = emu._to_device(cx - w / 2, cy - h / 2), emu._to_device(cx + w / 2, cy + h / 2)
    return cv2.resize(img[y0:y1, x0:x1], (w, h), interpolation=cv2.INTER_AREA)


def tap_cases(v, bot):
    """The button of the 16:9 twin is found at the place taps go to, and every corner of the tap box stays on it."""
    spots = {}
    for name, button in (('popup_refresh', shop.REFRESH_CONFIRM), ('popup_refresh', shop.REFRESH_CANCEL),
                         ('popup_buy_mystic', shop.BUY_CONFIRM), ('popup_buy_mystic', shop.BUY_CANCEL),
                         ('shop_bottom', shop.REFRESH_BTN)):
        spots.setdefault(name, []).append(shop.BUTTON_BOXES[button])
    cx, dy, w, h = shop.BUY_ROW_BOX
    for name in ('shop_top_mystic', 'shop_bottom'):
        rows = bot.row_states(Screen(raw(name, (1920, 1080))).capture())
        spots.setdefault(name, []).extend((cx, by + dy, w, h) for by in rows)
    worst, off, points, edge = {}, [], 0, 10
    for name, boxes in spots.items():
        twin = raw(name, (1920, 1080))
        for size in sizes_of(name):
            img, emu = raw(name, size), Screen()
            emu.size = size
            for cx, cy, w, h in boxes:
                near = area(img, (cx, cy, w, h), edge)
                _, score, _, at = cv2.minMaxLoc(cv2.matchTemplate(near, area(twin, (cx, cy, w, h), 0), cv2.TM_CCOEFF_NORMED))
                worst[size] = min(worst.get(size, 1.0), score)
                if max(abs(at[0] - edge), abs(at[1] - edge)) > 2:
                    off.append((name, size, (cx, cy), at))
                for fx in (-0.5, 0, 0.5):
                    for fy in (-0.5, 0, 0.5):
                        x, y = cx + fx * w * shop.TAP_BOX, cy + fy * h * shop.TAP_BOX
                        points += 1
                        emu.sent.clear()
                        emu.click(x, y)
                        px, py = emu.sent[0]
                        mx, my = on_screen(size, x, y)
                        if abs(px - mx) > 1.5 or abs(py - my) > 1.5:
                            off.append((name, size, (x, y), (px, py), (round(mx, 1), round(my, 1))))
    low = {s: round(x, 2) for s, x in worst.items() if x < 0.8}
    return [(f'{points} điểm bấm (Buy từng dòng, Refresh, Confirm, Cancel) nằm trên đúng nút của ảnh gốc ở {len(worst)} cỡ',
             len(worst) == 15 and not low and not off, f'{low} {off[:3]}')]


def mapping_cases(v, bot):
    """Shapes without real pictures: a 16:9 picture as the centre of the screen, as measured live."""
    wrong = []
    pictures = ((raw('shop_top_mystic', (1920, 1080)), 'shop_top'), (raw('popup_buy_mystic', (1920, 1080)), 'popup_buy_mystic'))
    want = [seen(v, bot, Screen(img).capture(), name) for img, name in pictures]
    for size in OTHER_SIZES:
        got = [seen(v, bot, Screen(padded(img, size)).capture(), name) for img, name in pictures]
        if not all(same([a, b]) for a, b in zip(want, got)):
            wrong.append(f'{size}: {got}')
    for size in (*OTHER_SIZES, *sizes_of('shop_top_mystic')):
        emu = Screen()
        emu.size = size
        points = [b[:2] for b in shop.BUTTON_BOXES.values()] + [shop.CONNECTION_TAP, shop.LIST_POINT]
        for x, y in points:
            emu.click(x, y)
        x, y = shop.LIST_POINT
        emu.wheel(x, y, 5)
        emu.wheel(x, y, -5)
        emu.drag(636.0, 400.0, 200.0)
        points += [(x, y), (x, min(539, y + 300)), (x, y), (x, max(0, y - 300)), (636, 400), (636, 200)]
        for (x, y), (px, py) in zip(points, emu.sent):
            mx, my = on_screen(size, x, y)
            if abs(px - mx) > 1.5 or abs(py - my) > 1.5 or not (0 <= px < size[0] and 0 <= py < size[1]):
                wrong.append(f'{size} {(x, y)} -> {(px, py)}, want {(round(mx, 1), round(my, 1))}')
        if len(emu.sent) != len(points):
            wrong.append(f'{size}: {len(emu.sent)} sent')
    out = [('1:1, 5:4, 32:9 và mọi cỡ ảnh calib: đọc đúng, bấm và kéo đúng chỗ', not wrong, '; '.join(wrong[:3]))]

    wrong = []
    for device in ((2400, 1080), (2340, 1080), (2520, 1080), (1440, 1080)):
        img = raw('shop_top_mystic', device)
        for w in (1283, 1501, 1777):
            for extra in (-1, 0, 1):
                small = cv2.resize(img, (w, round(w * device[1] / device[0]) + extra), interpolation=cv2.INTER_AREA)
                emu = Screen(small)
                emu.size, emu.capture_raw = device, lambda small=small: small
                hits = v.find_item(emu.capture(), 'mystic')
                if [(abs(by - 231) <= 2, bool(ok)) for _, by, ok in hits] != [(True, True)]:
                    wrong.append(f'{device} at {w}{extra:+d}: {hits}')
    out.append(('chụp qua cửa sổ nhỏ hơn màn hình, lệch 1 px -> vẫn đúng dòng', not wrong, '; '.join(wrong[:3])))

    emu = Screen(raw('shop_top_mystic', (2400, 1080)))
    first = emu._to_device(*shop.REFRESH_BTN)
    emu.capture()
    out.append(('chưa chụp lần nào -> lấy cỡ màn hình trước khi bấm', first == emu._to_device(*shop.REFRESH_BTN), str(first)))
    small = shop.scan_once(Screen(cv2.resize(raw('shop_top_mystic', (2400, 1080)), (880, 396), interpolation=cv2.INTER_AREA)))
    out.append(('màn hình rộng nhưng thấp dưới 405 px -> báo quá nhỏ',
                small == i18n.t('scan_small', min=shop.MIN_CONTENT_W, min_h=shop.MIN_CONTENT_H), small))
    return out


def picture_cases():
    """Debug pictures keep the whole screen next to what the tool saw."""
    temp_logs()
    bot = shop.ShopBot(Screen(raw('shop_top_mystic', (2400, 1080))), shop.Limits(), {'mystic': True}, log=lambda *a, **k: None)
    img = bot.grab()
    bot.diag(img, 'aspect')
    diag = glob.glob(os.path.join(shop.LOGS, 'diag', '*', '*aspect*'))
    path = bot.save_debug(img, 'aspect')
    view, whole = read(path), read(path[:-4] + '_raw.png')
    with open(bot.logfile, encoding='utf-8') as f:
        log = f.read()
    return [('ảnh lỗi: ảnh tool nhìn + ảnh gốc cả màn hình, nhật ký có cỡ gốc', view.shape == (540, 960, 3)
             and whole.shape == (1080, 2400, 3) and 'raw=2400x1080' in log and len(diag) == 1
             and read(diag[0]).shape == view.shape, f'{view.shape} {whole.shape} {diag}')]


class Device(Screen):
    """The game on a device: two lists (the second after a refresh), each with a top and a bottom half. It knows only
    device pixels and where the game draws its buttons there."""

    LISTS = ((('shop_top_mystic', 'shop_top_mystic_sold', {'mystic': 231}), ('shop_bottom', None, {})),
             (('shop_top_fp_covenant', 'shop_top_fp_covenant_sold', {'covenant': 449, 'friendship': 231}),
              ('shop_bottom_fp_mystic', 'shop_bottom_fp_mystic_sold', {'mystic': 395, 'friendship': 503})))

    def __init__(self, size, clock):
        super().__init__()
        self.size, self.clock = size, clock
        names = {n for halves in self.LISTS for half in halves for n in half[:2] if n}
        self.pics = {n: raw(n, size) for n in names | {'popup_refresh', *(f'popup_buy_{k}' for k in shop.ITEMS)}}
        self.round, self.half, self.popup, self.item = 0, 1, None, None
        self.bought, self.refreshes, self.strays = [], 0, []

    def capture_raw(self):
        self.clock.sleep(0.05)
        if self.popup:
            return self.pics[self.popup]
        fresh, sold, rows = self.LISTS[self.round][self.half]
        left = [by for key, by in rows.items() if (self.round, self.half, key) not in self.bought]
        if len(left) == len(rows):
            return self.pics[fresh]
        img = self.pics[sold].copy()
        for by in left:
            y0, y1 = (round(on_screen(self.size, 0, y)[1]) for y in (by - 54, by + 30))
            img[y0:y1] = self.pics[fresh][y0:y1]
        return img

    def hit(self, x, y, box):
        cx, cy, w, h = box
        (x0, y0), (x1, y1) = on_screen(self.size, cx - w / 2, cy - h / 2), on_screen(self.size, cx + w / 2, cy + h / 2)
        return x0 <= x <= x1 and y0 <= y <= y1

    def tap(self, x, y, hold, before_down=None):
        if before_down:
            before_down()
        boxes = shop.BUTTON_BOXES
        if self.popup == 'popup_refresh' and self.hit(x, y, boxes[shop.REFRESH_CONFIRM]):
            self.refreshes += 1
            self.round, self.half, self.popup = self.round + 1, 0, None
        elif self.popup and self.popup != 'popup_refresh' and self.hit(x, y, boxes[shop.BUY_CONFIRM]):
            self.bought.append((self.round, self.half, self.item))
            self.popup = None
        elif not self.popup and self.hit(x, y, boxes[shop.REFRESH_BTN]):
            self.popup = 'popup_refresh'
        else:
            cx, dy, w, h = shop.BUY_ROW_BOX
            rows = {} if self.popup else self.LISTS[self.round][self.half][2]
            self.item = next((key for key, by in rows.items() if self.hit(x, y, (cx, by + dy, w, h))
                              and (self.round, self.half, key) not in self.bought), None)
            if self.item:
                self.popup = f'popup_buy_{self.item}'
            else:
                self.strays.append((x, y, self.popup))

    def swipe(self, x0, y0, x1, y1, ms):
        left, right = on_screen(self.size, 330, 0)[0], on_screen(self.size, 950, 0)[0]
        if self.popup or not left < x0 == x1 < right:
            self.strays.append((x0, y0, x1, y1))
        elif abs(y1 - y0) > self.size[1] / 10:
            self.half = 0 if y1 > y0 else 1


def whole_run(size, v):
    temp_logs()
    clock, logs = Clock(), []
    real = shop.time, shop.Vision, shop.ShopBot.write_history, shop.keep_awake
    shop.time = run_waits.time = clock
    FRAMES['vision'] = v
    shop.Vision, shop.keep_awake = LoadedVision, (lambda on: None)
    shop.ShopBot.write_history = lambda self, reason: None
    try:
        device = Device(size, clock)
        bot = shop.ShopBot(device, shop.Limits(max_refreshes=1), {k: True for k in shop.ITEMS},
                           log=lambda m, level='info': logs.append(m), tap_offset=True, diagnostics=False)
        bot._stop.wait = lambda secs: bot.stopping or clock.sleep(secs)
        bot._run()
    finally:
        shop.time, shop.Vision, shop.ShopBot.write_history, shop.keep_awake = real
        run_waits.time = real[0]
    return device, bot, logs


def run_cases(v):
    out, want = [], [(0, 0, 'mystic'), (1, 0, 'covenant'), (1, 0, 'friendship'), (1, 1, 'mystic'), (1, 1, 'friendship')]
    for size in RUN_SIZES:
        device, bot, logs = whole_run(size, v)
        ok = device.bought == want and device.refreshes == 1 and not device.strays and not bot.failed
        out.append((f'cả lượt {size[0]}x{size[1]}: mỗi món mua đúng một lần, làm mới 1 lần, không bấm lệch', ok,
                    '' if ok else f'{device.bought} {device.refreshes} {device.strays} {logs[-6:]}'))
    return out


def main():
    if not sizes_of('shop_top_mystic'):
        print(f'  (bỏ qua: không có ảnh gốc calib/{NATIVE})')
        return True
    temp_logs()
    v = shop.Vision()
    bot = shop.ShopBot.__new__(shop.ShopBot)
    bot.vision = v
    return report(decision_cases(v, bot) + known_screens(v) + tap_cases(v, bot) + mapping_cases(v, bot) + picture_cases()
                  + run_cases(v))


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
