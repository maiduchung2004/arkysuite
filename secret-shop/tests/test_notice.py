"""A Steam notification over the bottom right corner hides the last row, and the server spinner starts a lost connection."""
import glob
import os
import sys

import numpy as np

import test_waits as waits
from _common import CALIB, load_frame, report, shop
from build_assets import GAME_COMMON_CALIB
from steam_window import connection_loading
import i18n

LIVE = os.path.join(CALIB, 'epic_seven_1.0.1057')
CORNER = slice(453, shop.BASE_H), slice(606, shop.BASE_W)
LAST_ROW = 503
LONGER = shop.NOTICE_WAIT + 30


def load_middle(path):
    """The 16:9 middle of a wide screen, as the phone tool sees it."""
    img = load_frame(path)
    x = (img.shape[1] - shop.BASE_W) // 2
    return img[:, x:x + shop.BASE_W]


def load_frames():
    waits.load_frames()
    noticed = load_frame(os.path.join(LIVE, 'shop_bottom_notification_960x540.png'))
    waits.FRAMES['notified'] = noticed
    for name in ('plain', 'bottom'):
        waits.FRAMES[f'{name}_notified'] = waits.FRAMES[name].copy()
        waits.FRAMES[f'{name}_notified'][CORNER] = noticed[CORNER]


class Shop(waits.Game):
    """A notification from second `at` for `secs`, over whatever the game shows."""
    at = secs = 0.0

    def __init__(self, clock, start, **game):
        super().__init__(clock, start, **game)
        self.first = clock.now
        self.wheels = []

    def notified(self):
        return self.at <= self.clock.now - self.first < self.at + self.secs

    def capture(self):
        img = super().capture()
        if self.notified() and self.screen() in ('plain', 'bottom'):
            img[CORNER] = waits.FRAMES['notified'][CORNER]
        return img

    def wheel(self, x, y, notches):
        self.wheels.append(self.notified())
        super().wheel(x, y, notches)


def notification(at, secs):
    return type('Notified', (Shop,), {'at': at, 'secs': secs})


def scroll(at, secs):
    return waits.Run(lambda bot: bot.scroll_list(False, img=bot.grab()), 'plain', kind=notification(at, secs))


def scroll_cases():
    out = []
    for at, secs in ((0.0, 5.5), (0.1, 5.5), (0.3, 5.5), (0.6, 5.5)):
        r = scroll(at, secs)
        out.append((f'thông báo hiện ở giây {at:g} trong {secs:g}s -> chờ nó tắt rồi nhận ra cuối danh sách',
                    r.outcome == 'ok' and r.bot.vision.list_position(r.value) == 'bottom' and r.secs < secs + 3
                    and len(r.game.wheels) <= 4, f'{r} {r.game.wheels}'))
    r = scroll(0.0, LONGER)
    waited = sum('notification closes' in m or 'waiting for it to close' in m for m in r.logs)
    out.append((f'thông báo không tắt -> chỉ chờ một lần {shop.NOTICE_WAIT:g}s rồi báo lỗi có nhắc thông báo',
                'A notification may cover' in r.outcome and waited == 1 and shop.NOTICE_WAIT <= r.secs < shop.NOTICE_WAIT + 12, str(r)))
    r = scroll(0.0, 0.0)
    out.append(('không có thông báo -> không chờ thêm', r.outcome == 'ok' and r.secs < 3 and not r.logs, f'{r} {r.logs}'))
    return out


def stop_case():
    def action(bot):
        real = bot.nap

        def nap(secs):
            bot.win.notified() and bot.stop()
            real(secs)
        bot.nap = nap
        bot.scroll_list(False, img=bot.grab())
    r = waits.Run(action, 'plain', kind=notification(0.0, LONGER))
    return [('bấm Dừng trong lúc chờ thông báo tắt -> dừng ngay', r.outcome.startswith('StopRequested') and r.secs < 2, str(r))]


def last_row_case():
    """The Buy button of the last row is under the notification: its colour reads as sold."""
    found = []

    def action(bot):
        bot.vision.find_item = lambda img, key: [(0.99, LAST_ROW, bot.vision.buy_available(img, LAST_ROW))]
        bot.baseline = lambda which, img=None: None
        bot.wait_restored = lambda before, img, by, bought=(): img

        def buy(key, by, score, list_end):
            found.append((by, bot.win.notified()))
            bot.targets = []
            return bot.grab()
        bot.buy = buy
        bot.scan_and_buy(bot.grab(), 'bottom')
    r = waits.Run(action, 'bottom', kind=notification(0.0, 5.5))
    return [('nút Buy của hàng cuối bị thông báo che -> chờ rồi mua, không coi là đã bán', r.outcome == 'ok' and found == [(LAST_ROW, False)], f'{r} {found}')]


def picture_cases():
    vision, frames = waits.FRAMES['vision'], waits.FRAMES
    out = [('ảnh thật có thông báo -> nhận ra, cuối danh sách chưa nhận ra được',
            vision.has_notice(frames['notified']) and vision.is_shop(frames['notified'])
            and vision.list_position(frames['notified']) == 'middle', ''),
           ('hàng cuối: nút Buy bị che trông như đã bán', vision.buy_available(frames['bottom'], LAST_ROW)
            and not vision.buy_available(frames['bottom_notified'], LAST_ROW), '')]
    spinners = sorted(glob.glob(os.path.join(GAME_COMMON_CALIB, 'connection_loading_*.png')))
    out.append(('vòng chờ server: nhận ra, không nhầm với bảng mất kết nối', len(spinners) == 2 and all(
        vision.is_loading(im) and vision.is_shop_covered(im) and not vision.is_connection_error(im) for im in map(load_middle, spinners)), str(len(spinners))))
    others = [p for size in ('960x540', '1280x720', '1920x1080', '2400x1080') for folder in (LIVE, GAME_COMMON_CALIB)
              for p in glob.glob(os.path.join(folder, f'*_{size}.png'))
              if os.path.basename(p).startswith(('shop_', 'popup_', 'connection_error')) and 'notification' not in p]
    wrong = []
    for path in others:
        img = load_frame(path)
        if vision.is_loading(img) or vision.has_notice(img):
            wrong.append(os.path.basename(path))
        elif vision.is_loading((img * 0.3).astype(np.uint8)):
            wrong.append(os.path.basename(path) + ' dark')
    out.append((f'{len(others)} ảnh shop / popup / mất kết nối khác -> không có vòng chờ, không có thông báo', len(others) > 40 and not wrong, str(wrong[:5])))
    pictures = [p for folder in (CALIB, GAME_COMMON_CALIB) for p in glob.glob(os.path.join(folder, '**', '*.png'), recursive=True)]
    seen = {os.path.basename(p) for p in pictures for im in [load_frame(p)] if connection_loading(im, im.shape[1])}
    out.append((f'vòng chờ server được tìm trên mọi ảnh: trong {len(pictures)} ảnh chỉ có đúng {len(spinners)} ảnh vòng xoay',
                seen == {os.path.basename(p) for p in spinners}, str(seen)))
    return out


def main():
    i18n.set_language('en')
    load_frames()
    return report(picture_cases() + scroll_cases() + stop_case() + last_row_case())


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
