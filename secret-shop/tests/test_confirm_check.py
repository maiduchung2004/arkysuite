"""The first Confirm that spends goes out only on a picture taken after the button settled and after the random delay."""
import glob
import os
import sys

import numpy as np

from _common import CALIB, load_frame, report, shop
from build_assets import simulate_window
from test_waits import FRAMES, LOST, Game, Run, buy, counted, in_time, load_frames, nothing_counted, refresh
import i18n

BACKENDS = (('Steam', False, 0.02), ('giả lập nhanh', True, 0.01), ('giả lập chậm', True, 0.2))
PLACES = {'Confirm buy': (buy, 'shop', 'popup_buy', 'Buy', shop.BUY_CONFIRM),
          'Confirm refresh': (refresh, 'old', 'popup_refresh', 'Refresh', shop.REFRESH_CONFIRM)}
OPENS = {'Buy': 'popup_buy', 'Refresh': 'popup_refresh'}
BACK = 3.0
MOMENTS = {'settling': 'lúc nút đang đứng lại', 'settled': 'ngay sau khi nút đứng yên', 'delay': 'trong nhịp chờ ngẫu nhiên'}


class MouseGame(Game):
    """The real mouse moves over the game for 0.6 s from the popup opening on."""

    def cursor_on_game(self):
        opened = [at for name, at, _ in self.taps if name in OPENS]
        return (500 + int(min(self.clock.now - opened[0], 0.6) * 1000) // 20, 400) if opened else (500, 400)


def go(place, backend=BACKENDS[0], moment='settled', steps=(), mouse=False, on_change=None, look=None, **game):
    """`steps`: the screens from `moment` on. Adds `clicks`: (button, pictures taken inside click(), age of the last one)."""
    act, start, _, _, confirm = PLACES[place]
    _, adb, backend_look = backend
    clicks = []

    def action(bot):
        game, changed = bot.win, []

        def change():
            if not changed:
                changed.append(True)
                if steps:
                    game.play(steps)
                if on_change:
                    on_change(bot)
        real_settled, real_click, real_send = bot.wait_settled, bot.click, game.click

        def wait_settled(point, **k):
            if point == confirm and moment == 'settling':
                change()
            img = real_settled(point, **k)
            if point == confirm and moment == 'settled':
                change()
            return img

        def tap_delay(secs=None):
            game.clock.sleep(secs or 0.0)
            if bot.asked == confirm:
                change()
            return bot._stop.is_set()

        def click(x, y, **k):
            bot.asked, before = (x, y), game.captures
            sent = real_click(x, y, **k)
            if sent:
                clicks.append((game.taps[-1][0], bot.taken - before, bot.age))
            return sent

        def send(x, y, **k):
            bot.taken, bot.age = game.captures, game.clock.now - bot._picture_at
            real_send(x, y, **k)
        bot.asked = None
        bot.wait_settled, bot.click, game.click = wait_settled, click, send
        if moment == 'delay':
            bot.tap_delay = True
            bot._stop.wait = tap_delay
        act(bot)
    r = Run(action, start, adb, kind=MouseGame if mouse else Game, look=look or backend_look, **game)
    r.clicks = clicks
    return r


def names(r):
    return [name for name, _, _ in r.game.taps]


def title(place, backend, moment, mouse, what):
    return f'{place} ({backend[0]}{", chờ chuột" if mouse else ""}): {what} {MOMENTS[moment]}'


def everywhere():
    for place in PLACES:
        for backend in BACKENDS:
            for moment in MOMENTS:
                for mouse in (False, True):
                    if not (mouse and moment == 'delay'):
                        yield place, backend, moment, mouse


def unchanged_cases():
    out = []
    for place, backend, moment, mouse in everywhere():
        r = go(place, backend, moment, mouse=mouse)
        _, _, popup, opener, _ = PLACES[place]
        pictures = {name: n for name, n, _ in r.clicks}
        idle = 0 if backend[1] else 1
        ok = (r.outcome == 'ok' and names(r) == [opener, place] and counted(r, place) and r.game.taps[1][2] == popup
              and pictures == {opener: idle, place: 1} and r.clicks[1][2] == 0.0)
        out.append((title(place, backend, moment, mouse, 'popup giữ nguyên -> đúng một Confirm trên ảnh vừa chụp, nút khác không chụp thêm,'),
                    ok, f'{r} {r.clicks}'))
    return out


def closed_cases():
    out = []
    for place, backend, moment, mouse in everywhere():
        _, start, _, opener, _ = PLACES[place]
        r = go(place, backend, moment, [(0.0, start)], mouse)
        out.append((title(place, backend, moment, mouse, 'popup tự đóng -> không bấm gì, quét lại,'),
                    r.outcome.startswith('ShopWasAway') and names(r) == [opener] and nothing_counted(r) and r.secs < 5, str(r)))
    return out


def other_item_cases():
    out = []
    for place, backend, moment, mouse in everywhere():
        if place == 'Confirm buy':
            r = go(place, backend, moment, [(0.0, 'popup_mystic')], mouse)
            out.append((title(place, backend, moment, mouse, 'popup đổi sang món khác -> bấm Cancel một lần, báo sai món,'),
                        'is not Friendship Points' in r.outcome and 'cancelled' in r.outcome and nothing_counted(r)
                        and [(n, s) for n, _, s in r.game.taps] == [('Buy', 'shop'), ('Cancel buy', 'popup_mystic')]
                        and r.clicks[1][2] == 0.0 and shop.POPUP_RECHECK <= r.secs < shop.POPUP_RECHECK + 4, str(r)))
    where = 'Confirm buy: '
    r = go('Confirm buy', steps=[(0.0, 'popup_mystic'), (0.5, 'popup_buy')])
    out.append((where + 'món khác chỉ hiện 0,5s rồi đúng món -> mua một lần', r.outcome == 'ok' and names(r) == ['Buy', 'Confirm buy']
                and r.game.taps[1][2] == 'popup_buy' and counted(r, 'Confirm buy'), str(r)))
    r = go('Confirm buy', steps=[(0.0, 'dark'), (3.0, 'popup_mystic')])
    out.append((where + 'bị che rồi hiện món khác -> bấm Cancel, báo sai món', 'is not Friendship Points' in r.outcome
                and names(r) == ['Buy', 'Cancel buy'] and r.game.taps[1][2] == 'popup_mystic' and nothing_counted(r), str(r)))
    r = go('Confirm buy', steps=[(0.0, 'popup_mystic_dark')], look=0.2)
    out.append((where + 'món khác nhưng nút Cancel bị che tối -> không bấm gì, dừng sau thời hạn chờ', 'screen changed' in r.outcome
                and names(r) == ['Buy'] and nothing_counted(r) and shop.UNKNOWN_WAIT <= r.secs < shop.UNKNOWN_WAIT + 2, str(r)))
    for backend in BACKENDS[:2]:
        for at in (shop.POPUP_RECHECK + 0.02, shop.POPUP_RECHECK + 0.1):
            r = go('Confirm buy', backend, steps=[(0.0, 'popup_mystic'), (at, 'shop')])
            out.append((where + f'({backend[0]}) món khác tự đóng ở giây {at:g} -> không bấm Cancel vào shop',
                        names(r) == ['Buy'] and nothing_counted(r) and r.outcome != 'ok', str(r)))
    r = go('Confirm refresh', steps=[(0.0, 'popup_buy')], look=0.2)
    out.append(('Confirm refresh: popup đổi thành popup mua -> không bấm gì, dừng sau thời hạn chờ', 'screen changed' in r.outcome
                and names(r) == ['Refresh'] and nothing_counted(r) and shop.UNKNOWN_WAIT <= r.secs < shop.UNKNOWN_WAIT + 2, str(r)))
    return out


def covered_cases():
    out = []
    for place in PLACES:
        _, _, popup, opener, _ = PLACES[place]
        for backend in (BACKENDS[0], BACKENDS[2]):
            for moment, mouse in (('settling', False), ('settled', False), ('settled', True), ('delay', False)):
                for screen in ('dark', 'lost', 'unknown', f'{popup}_dark', f'{popup}_loading'):
                    r = go(place, backend, moment, [(0.0, screen), (BACK, popup)], mouse, look=max(backend[2], 0.1))
                    rest = [(n, s) for n, _, s in r.game.taps if n != 'message']
                    message = [s for n, _, s in r.game.taps if n == 'message']
                    out.append((title(place, backend, moment, mouse, f'"{screen}" {BACK:g}s rồi popup trở lại -> chỉ bấm Confirm sau đó, một lần,'),
                                r.outcome == 'ok' and rest == [(opener, PLACES[place][1]), (place, popup)] and counted(r, place)
                                and set(message) == ({'lost'} if screen == 'lost' else set()), str(r)))
        for screen, limit, reason in (('dark', shop.UNKNOWN_WAIT, 'screen changed'), (f'{popup}_dark', shop.UNKNOWN_WAIT, 'screen changed'),
                                      ('unknown', shop.UNKNOWN_WAIT, 'screen changed'),
                                      ('moving', shop.UNKNOWN_WAIT, 'screen changed'), ('lost', shop.CONNECTION_WAIT, LOST)):
            r = go(place, steps=[(0.0, screen), (limit + 10, popup)], look=0.2)
            out.append((f'{place}: "{screen}" quá {limit:g}s -> không bấm Confirm hay Cancel, dừng', reason in r.outcome
                        and [n for n in names(r) if n != 'message'] == [opener] and nothing_counted(r) and limit <= r.secs < limit + 3, str(r)))
    return out


def ignored_cases():
    """The game ignores the first Confirm after a cover."""
    out = []
    for place in PLACES:
        _, _, popup, opener, _ = PLACES[place]
        for backend in (BACKENDS[0], BACKENDS[2]):
            for moment, steps, what in (
                    ('settling', [(0.0, 'dark'), (BACK, popup)], 'bị che'),
                    ('settling', [(0.0, f'{popup}_loading'), (BACK, popup)], 'bị phủ tối'),
                    ('settled', [(0.0, 'dark'), (BACK, f'{popup}_fading'), (BACK + 0.3, popup)], 'bị che, sáng dần lại')):
                r = go(place, backend, moment, steps, ignored={place: 1})
                out.append((title(place, backend, moment, False, f'{what}, game bỏ qua Confirm đầu -> bấm lại đúng một lần,'),
                            r.outcome == 'ok' and names(r) == [opener, place, place] and in_time(r.game.gaps(place)) and counted(r, place)
                            and {s for _, _, s in r.game.taps[1:]} <= {popup, f'{popup}_fading'}, str(r)))

            def paid(game, name, nth):
                if name == place:
                    game.play([(0.5, f'{popup}_paid')])
            r = go(place, backend, 'settling', [(0.0, 'dark'), (BACK, popup)], ignored={place: 9}, on_tap=paid)
            out.append((title(place, backend, 'settling', False, 'bị che, số dư đổi sau Confirm đầu -> không bấm lại,'),
                        names(r) == [opener, place] and nothing_counted(r) and 'popup did not close' in r.outcome, str(r)))
    return out


def clear_popup_cases():
    """Only sizes the tool recognises: wider than 16:9 the squeezed picture never matches a popup."""
    v, out = FRAMES['vision'], []
    for kind, matches, clear in (('buy', v.is_buy_popup, v.is_buy_popup_clear), ('refresh', v.is_refresh_popup, v.is_refresh_popup_clear)):
        frames = {}
        for path in glob.glob(os.path.join(CALIB, 'epic_seven_*', f'popup_{kind}*.png')):
            name, img = os.path.basename(path), load_frame(path)
            if img.shape[:2] != (shop.BASE_H, shop.BASE_W):
                continue
            frames[name] = img
            if name.endswith('_1920x1080.png'):
                raw = shop.imread(path)
                frames.update({f'{name} thu về {w}': simulate_window(raw, w) for w in (shop.MIN_CONTENT_W, 800, 1024, 1366, 1600)})
        wrong = [n for n, im in frames.items() if not (matches(im) and clear(im))]
        out.append((f'popup {kind}: mọi ảnh thật còn sáng, mọi cỡ -> được bấm Confirm', len(frames) >= 15 and not wrong,
                    f'{len(frames)} ảnh, sai: {wrong}'))
        wrong = [n for n, im in frames.items() if clear((im * 0.6).astype(np.uint8))]
        out.append((f'popup {kind}: mọi ảnh thật bị phủ tối -> không được bấm Confirm', bool(frames) and not wrong, f'sai: {wrong}'))
    return out


def stop_and_time_cases():
    out = []

    def time_up(bot, left=0.0):
        bot.limits.max_minutes = 1
        bot.stats.start = bot.win.clock.now - 60 + left

    def stop_later(bot):
        game, real, at = bot.win, bot.win.capture, bot.win.clock.now + 1.0

        def capture():
            if game.clock.now >= at:
                bot.stop()
            return real()
        game.capture = capture
    for place, (_, _, popup, opener, _) in PLACES.items():
        cancel = place.replace('Confirm', 'Cancel')
        r = go(place, steps=[(0.0, 'dark'), (3.0, popup)], on_change=lambda bot: time_up(bot, 1.0))
        out.append((f'{place}: hết giờ trong lúc bị che, popup trở lại -> bấm Cancel, không bấm Confirm',
                    r.outcome.startswith('ShopTimeUp') and names(r) == [opener, cancel] and r.game.taps[1][2] == popup and nothing_counted(r), str(r)))
        r = go(place, steps=[(0.0, 'dark')], on_change=stop_later)
        out.append((f'{place}: bấm Dừng trong lúc bị che -> dừng ngay, không bấm gì thêm',
                    r.outcome.startswith('StopRequested') and nothing_counted(r) and names(r) == [opener] and r.secs < 3, str(r)))
        r = go(place, moment='delay', on_change=time_up)
        out.append((f'{place}: hết giờ trong nhịp chờ ngẫu nhiên, popup còn nguyên -> bấm Cancel, không bấm Confirm',
                    r.outcome.startswith('ShopTimeUp') and names(r) == [opener, cancel] and nothing_counted(r), str(r)))

    class StopAtTheButton(Game):
        def pointer_moves(self, name):
            if name == self.place and len(self.times(name)) == self.nth:
                self.bot.stop()
    for place, (act, start, _, opener, _) in PLACES.items():
        cancel = place.replace('Confirm', 'Cancel')
        for nth in (0, 1):
            StopAtTheButton.place, StopAtTheButton.nth = place, nth
            r = Run(act, start, kind=StopAtTheButton, ignored={place: nth})
            if place == 'Confirm buy' and nth == 0:
                ok = names(r) == [opener, place] and counted(r, place)
            elif nth == 0:
                ok = names(r) == [opener, cancel] and nothing_counted(r) and r.outcome.startswith('StopRequested')
            else:
                ok = names(r) == [opener, place] and nothing_counted(r)
            out.append((f'{place}: Stop pressed while the pointer moves to tap {nth + 1} -> '
                        f'{"finishes the Buy" if place == "Confirm buy" and nth == 0 else "this tap is not sent"}', ok, str(r)))
    return out


def add_covered_popups():
    """`_loading`: darkened as much as the real loading picture, with its spinner on top."""
    FRAMES['popup_mystic_dark'] = (FRAMES['popup_mystic'] * 0.4).astype('uint8')
    spinner_at = slice(225, 312), slice(445, 515)
    spinner = FRAMES['dark'][spinner_at].astype(np.float32)
    share = np.clip((spinner.max(2, keepdims=True) - 60) / 120, 0, 1)
    dim = FRAMES['vision']._shop_mark(FRAMES['dark'])[1]
    for name in OPENS.values():
        FRAMES[f'{name}_fading'] = (FRAMES[name] * 0.8).astype(np.uint8)
        loading = FRAMES[name] * dim
        loading[spinner_at] = loading[spinner_at] * (1 - share) + spinner * share
        FRAMES[f'{name}_loading'] = loading.astype(np.uint8)


def main():
    i18n.set_language('en')
    load_frames()
    add_covered_popups()
    return report(unchanged_cases() + closed_cases() + other_item_cases() + covered_cases() + ignored_cases() + clear_popup_cases()
                  + stop_and_time_cases())


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
