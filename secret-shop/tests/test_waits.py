import os
import sys
import time

import numpy as np

from _common import CALIB, shop, load_frame, report, temp_logs
from build_assets import GAME_COMMON_CALIB
import i18n
import run_waits

LIVE = os.path.join(CALIB, 'epic_seven_1.0.1057')
ROW = 340
POINTS = {shop.REFRESH_BTN: 'Refresh', shop.REFRESH_CONFIRM: 'Confirm refresh', shop.REFRESH_CANCEL: 'Cancel refresh',
          shop.BUY_CONFIRM: 'Confirm buy', shop.BUY_CANCEL: 'Cancel buy', shop.CONNECTION_TAP: 'message',
          (shop.BUY_BTN_X, ROW): 'Buy'}
POPUPS = {'Confirm refresh': 'popup_refresh', 'Cancel refresh': 'popup_refresh', 'Confirm buy': 'popup_buy',
          'Cancel buy': 'popup_buy'}
ANSWERS = {'Refresh': [(0.3, 'popup_refresh')], 'Buy': [(0.3, 'popup_buy')],
           'Confirm refresh': [(0.2, 'dark'), (0.6, 'new')], 'Confirm buy': [(0.2, 'dark'), (0.6, 'bought')],
           'Cancel refresh': [(0.2, 'shop')], 'Cancel buy': [(0.2, 'shop')]}
FRAMES = {}
SLOW_LOOK = 0.2


def load_frames():
    def live(name):
        return load_frame(os.path.join(LIVE, f'{name}_1920x1080.png'))
    FRAMES.update(shop=live('shop_top_before_buy'), bought=live('shop_top_after_buy'), old=live('shop_top_fp'),
                  popup_buy=live('popup_buy_friendship'), popup_mystic=live('popup_buy_mystic'),
                  popup_refresh=live('popup_refresh'), bottom=live('shop_bottom'), plain=live('shop_top_after_refresh'),
                  spinner=load_frame(os.path.join(GAME_COMMON_CALIB, 'connection_loading_960x540.png')),
                  dark=(live('shop_top_after_refresh') * 0.3).astype(np.uint8),
                  lost=load_frame(os.path.join(GAME_COMMON_CALIB, 'connection_error_retry_960x540.png')))
    FRAMES['new'] = FRAMES['shop']
    FRAMES['row_grey'] = FRAMES['shop'].copy()
    button = slice(ROW - 14, ROW + 14), slice(shop.BUY_COLOR_X[0] - 10, shop.BUY_COLOR_X[1] + 10)
    FRAMES['row_grey'][button] = FRAMES['bought'][button]
    for name, button_at in (('popup_buy', shop.BUY_CONFIRM), ('popup_refresh', shop.REFRESH_CONFIRM)):
        area = shop.ShopBot._button_area(button_at)
        FRAMES[f'{name}_opening'] = FRAMES[name].copy()
        FRAMES[f'{name}_opening'][area] = (FRAMES[name][area] * 0.6).astype(np.uint8)
    for name in ('popup_buy', 'popup_refresh'):
        FRAMES[f'{name}_dark'] = (FRAMES[name] * 0.4).astype(np.uint8)
        paid = FRAMES[name].copy()
        x0, y0, x1, y1 = shop.BALANCE_REGION
        paid[y0:y1, x0:x1] = np.roll(paid[y0:y1, x0:x1], 7, axis=1)
        FRAMES[f'{name}_paid'] = paid
    noise = np.random.default_rng(3).integers(0, 256, (2, shop.BASE_H, shop.BASE_W, 3), np.uint8)
    FRAMES['unknown'], FRAMES['unknown_other'] = noise
    FRAMES['vision'] = shop.Vision()


class LoadedVision(shop.Vision):
    def __init__(self):
        self.__dict__.update(FRAMES['vision'].__dict__)


class Clock:
    def __init__(self):
        self.now = time.time()

    def time(self):
        return self.now

    monotonic = perf_counter = time

    def sleep(self, secs):
        self.now += secs

    def __getattr__(self, name):
        return getattr(time, name)


class Game:
    """Fake game window: `plan` is the screens by time; `ignored`: how many first taps the game ignores per button."""

    def __init__(self, clock, start, ignored=None, answers=None, on_tap=None, look=0.05):
        self.clock, self.look = clock, look
        self.plan = [(clock.now, start)]
        self.ignored, self.answers, self.on_tap = ignored or {}, {**ANSWERS, **(answers or {})}, on_tap
        self.taps, self.swipes, self.captures = [], [], 0

    def alive(self):
        return True

    def minimized(self):
        return False

    offscreen = minimized

    def content_width(self):
        return shop.BASE_W

    def screen(self):
        return [name for at, name in self.plan if self.clock.now >= at][-1]

    def play(self, steps):
        now = self.clock.now
        self.plan = [(now, self.screen())] + [(now + at, name) for at, name in steps]

    def capture(self):
        self.captures += 1
        self.clock.sleep(self.look)
        name = self.screen()
        if name == 'moving':
            name = 'unknown' if self.captures % 2 else 'unknown_other'
        return FRAMES[name].copy()

    def wheel(self, x, y, notches):
        self.swipes.append((self.screen(), self.clock.now))
        self.play([(0.0, 'plain' if notches > 0 else 'bottom')])

    def drag(self, *args):
        self.swipes.append((self.screen(), self.clock.now))

    def click(self, x, y, hold=None, before_down=None):
        name = POINTS[(x, y)]
        self.pointer_moves(name)
        if before_down:
            before_down()
        self.taps.append((name, self.clock.now, self.screen()))
        nth = len(self.times(name))
        if nth > self.ignored.get(name, 0) and name in self.answers:
            self.play(self.answers[name])
        if self.on_tap:
            self.on_tap(self, name, nth)

    def pointer_moves(self, name):
        """The time between the last check of the tool and the button going down."""

    def times(self, name):
        return [at for n, at, _ in self.taps if n == name]

    def gaps(self, name):
        times = self.times(name)
        return [b - a for a, b in zip(times, times[1:])]


class Run:
    def __init__(self, action, start='shop', adb=False, kind=Game, **game):
        temp_logs()
        real, clock = (shop.time, shop.Vision), Clock()
        shop.time, shop.Vision = clock, LoadedVision
        run_waits.time = clock
        try:
            self.game = kind(clock, start, **game)
            if adb:
                self.game.via_adb = True
            self.logs = []
            self.bot = shop.ShopBot(self.game, shop.Limits(), {'friendship': True}, log=lambda m, level='info': self.logs.append(m),
                                     diagnostics=False, on_finish=lambda r: setattr(self, 'reason', r))
            self.game.bot = self.bot
            self.bot._stop.wait = lambda secs: self.bot.stopping or clock.sleep(secs)
            self.bot.stats.gold, self.bot.stats.skystone = 210685606, 19342
            self.bot._remember = lambda img: None
            began = clock.now
            try:
                self.value = action(self.bot)
                self.outcome = 'ok'
            except Exception as e:
                self.outcome = f'{type(e).__name__}: {e}'
            self.secs = clock.now - began
        finally:
            shop.time, shop.Vision = real
            run_waits.time = time

    def __str__(self):
        taps = [(n, round(t - self.game.taps[0][1], 1)) for n, t, _ in self.game.taps]
        return f'{self.outcome[:60]} | {self.secs:.1f}s | {taps[:8]}'


def buy(bot):
    bot.buy('friendship', ROW, 0.95, 'top')


def refresh(bot):
    bot.stats.gold = None
    bot.refresh({'top': FRAMES['old']})


def cancel_buy(bot):
    return bot.close_popup(shop.BUY_CANCEL, bot.vision.is_buy_popup)[0]


def cancel_refresh(bot):
    return bot.close_popup(shop.REFRESH_CANCEL, bot.vision.is_refresh_popup)[0]


PLACES = {'Buy': (buy, 'shop', 'popup did not appear'), 'Refresh': (refresh, 'old', 'popup did not appear'),
          'Confirm buy': (buy, 'shop', 'popup did not close'), 'Confirm refresh': (refresh, 'old', 'popup did not close'),
          'Cancel buy': (cancel_buy, 'popup_buy', None), 'Cancel refresh': (cancel_refresh, 'popup_refresh', None)}
SPENDS = ('Confirm buy', 'Confirm refresh')
LOST = 'lost its connection'


def counted(run, place):
    S = run.bot.stats
    if place in ('Buy', 'Confirm buy'):
        return S.bought['friendship'] == 1 and S.gold_spent == shop.ITEMS['friendship']['price']
    if place in ('Refresh', 'Confirm refresh'):
        return S.refreshes == 1 and S.skystone_spent == shop.REFRESH_COST
    return run.value is True


def nothing_counted(run):
    S = run.bot.stats
    return not any(S.bought.values()) and S.refreshes == 0 and S.gold_spent == 0


def in_time(gaps):
    return all(shop.ANSWER_WAIT <= gap < shop.ANSWER_WAIT + 0.5 for gap in gaps)


def after_first(place, steps):
    def on_tap(game, name, nth):
        if name == place and nth == 1:
            game.play(steps)
    return on_tap


def tap_cases(place, adb):
    act, start, reason = PLACES[place]
    where = f'{place} ({"giả lập" if adb else "Steam"})'
    out = []
    for ignored in (0, 1, 2):
        r = Run(act, start, adb, ignored={place: ignored})
        out.append((f'{where}: game bỏ qua {ignored} lần bấm -> lần {ignored + 1} được, chỉ tính một lần',
                    r.outcome == 'ok' and len(r.game.times(place)) == ignored + 1 and in_time(r.game.gaps(place)) and counted(r, place), str(r)))
    r = Run(act, start, adb, ignored={place: 99})
    times = r.game.times(place)
    waited = r.game.clock.now - times[0]
    least = shop.SERVER_TIMEOUT if place in SPENDS else shop.TAPS * shop.ANSWER_WAIT
    stopped = reason in r.outcome if reason else r.value is False
    out.append((f'{where}: game bỏ qua mọi lần bấm -> bấm đúng {shop.TAPS} lần rồi dừng như trước, không tính gì',
                stopped and len(times) == shop.TAPS and in_time(r.game.gaps(place)) and least <= waited < least + 1.5
                and nothing_counted(r), f'{waited:.1f}s {r}'))
    late = 6.0 if place in SPENDS else 2.2
    r = Run(act, start, adb, ignored={place: 2}, answers={place: [(late + at, name) for at, name in ANSWERS[place][-1:]]})
    out.append((f'{where}: màn hình đổi muộn {late:g}s sau lần bấm cuối -> vẫn là được',
                r.outcome == 'ok' and len(r.game.times(place)) == shop.TAPS and counted(r, place), str(r)))
    return out


def cover_cases(place):
    act, start, reason = PLACES[place]
    seen = POPUPS.get(place, start)
    dark = f'{seen}_dark' if place in POPUPS else 'dark'
    out = []
    for secs, comes_back in ((shop.UNKNOWN_WAIT - 2, True), (shop.UNKNOWN_WAIT + 5, False)):
        r = Run(act, start, ignored={place: 1}, on_tap=after_first(place, [(0.5, dark), (0.5 + secs, seen)]), look=SLOW_LOOK)
        times = r.game.times(place)
        clean = all(name != dark for n, _, name in r.game.taps if n == place)
        if comes_back:
            ok = r.outcome == 'ok' and len(times) == 2 and times[1] - times[0] >= secs + shop.ANSWER_WAIT and counted(r, place)
        else:
            waited = r.game.clock.now - times[0]
            ok = (reason in r.outcome if reason else r.value is False) and len(times) == 1 and nothing_counted(r) \
                and shop.UNKNOWN_WAIT <= waited < shop.UNKNOWN_WAIT + 1.5
        out.append((f'{place}: bị che {secs:g}s -> không bấm lúc bị che, {"rồi bấm lại" if comes_back else "rồi dừng"}', ok and clean, str(r)))
    return out


def away_cases():
    out = []
    for place in ('Buy', 'Refresh'):
        act, start, reason = PLACES[place]
        for screen, limit in (('lost', shop.CONNECTION_WAIT), ('unknown', shop.UNKNOWN_WAIT), ('moving', shop.UNKNOWN_WAIT)):
            for secs in (limit - 7, limit + 20):
                r = Run(act, start, ignored={place: 1}, on_tap=after_first(place, [(0.5, screen), (0.5 + secs, start)]), look=SLOW_LOOK)
                message = r.game.times('message')
                clean = all((name == 'lost') if n == 'message' else name != screen for n, _, name in r.game.taps)
                gaps = r.game.gaps('message')
                if screen == 'lost':
                    first = message[0] - r.game.times(place)[0]
                    clean = clean and first < 1.5 and all(shop.CONNECTION_TAP_EVERY <= g < shop.CONNECTION_TAP_EVERY + 1 for g in gaps)
                else:
                    clean = clean and not message
                if secs < limit:
                    ok = r.outcome == 'ok' and len(r.game.times(place)) == 2 and counted(r, place)
                else:
                    ok = (LOST if screen == 'lost' else reason) in r.outcome and len(r.game.times(place)) == 1 and limit <= r.secs < limit + 3 and nothing_counted(r)
                out.append((f'{place}: màn hình "{screen}" {secs:g}s -> {"chờ rồi bấm lại" if secs < limit else "dừng"}', ok and clean, str(r)))
    return out


def reconnect_cases():
    out = []
    for place in POPUPS:
        act, start, _ = PLACES[place]
        r = Run(act, start, ignored={place: 1}, look=SLOW_LOOK,
                on_tap=after_first(place, [(0.5, 'lost'), (shop.CONNECTION_WAIT - 7, POPUPS[place])]))
        out.append((f'{place}: mất kết nối khi popup đang mở, có lại thì popup vẫn mở -> bấm lại, chỉ tính một lần',
                    r.outcome == 'ok' and len(r.game.times(place)) == 2 and len(r.game.times('message')) > 5 and counted(r, place)
                    and all(name == POPUPS[place] for n, _, name in r.game.taps if n == place), str(r)))

    def moved(bot):
        return bot.click_until((shop.BUY_BTN_X, ROW), bot.vision.is_buy_popup, same=lambda im: False)
    for screen, outcome in (('lost', 'ShopWasAway'), ('dark', 'ok')):
        r = Run(moved, ignored={'Buy': 99}, on_tap=after_first('Buy', [(0.5, screen), (10.0, 'shop')]))
        out.append((f'Buy: "{screen}" rồi có lại nhưng dòng cũ đã dời chỗ -> không bấm lại, {"quét lại" if screen == "lost" else "dừng"}',
                    r.outcome.startswith(outcome) and len(r.game.times('Buy')) == 1, str(r)))

    r = Run(refresh, 'old', on_tap=after_first('Refresh', [(0.0, 'lost'), (0.08, 'popup_refresh')]))
    out.append(('Refresh: nháy connection dưới 150ms khi popup mở -> bỏ qua, không bấm connection',
                r.outcome == 'ok' and r.game.times('message') == [] and counted(r, 'Refresh'), str(r)))
    return out


def odd_picture_cases():
    out = []
    for at, back in ((2.4, 2.75), (2.45, 2.6), (2.5, 2.9), (2.5, 6.0)):
        r = Run(buy, ignored={'Buy': 1}, on_tap=after_first('Buy', [(at, 'row_grey'), (back, 'shop')]))
        times = r.game.times('Buy')
        out.append((f'Buy: dòng trông như đã bán từ {at:g}s tới {back:g}s -> xem lại rồi bấm lại, không dừng',
                    r.outcome == 'ok' and len(times) == 2 and back <= times[1] - times[0] < back + 0.3 and counted(r, 'Buy'), str(r)))
    r = Run(buy, ignored={'Buy': 1}, on_tap=after_first('Buy', [(2.4, 'row_grey')]))
    out.append((f'Buy: dòng trông như đã bán mãi -> dừng sau {shop.TAPS * shop.ANSWER_WAIT:g}s như trước, không bấm lại',
                'popup did not appear' in r.outcome and len(r.game.times('Buy')) == 1
                and shop.TAPS * shop.ANSWER_WAIT <= r.secs < shop.TAPS * shop.ANSWER_WAIT + 1, str(r)))

    def stopped(game, name, nth):
        game.play([(2.0, 'row_grey')])
        game.bot.stop()
    r = Run(buy, ignored={'Buy': 1}, on_tap=stopped)
    out.append(('Buy: đã bấm Dừng, dòng trông như đã bán -> dừng như trước', r.outcome.startswith('StopRequested') and r.secs < shop.ANSWER_WAIT + 0.5, str(r)))
    for place in PLACES:
        act, start, reason = PLACES[place]
        seen = POPUPS.get(place, start)
        dark = f'{seen}_dark' if place in POPUPS else 'dark'

        def flicker(secs, every):
            return after_first(place, [(every * k + d, name) for k in range(1, 60) for d, name in ((0, dark), (secs, seen))])
        r = Run(act, start, ignored={place: 1}, on_tap=flicker(0.3, 2.0), look=SLOW_LOOK)
        out.append((f'{place}: cứ 2s lại tối một ảnh -> vẫn bấm lại sau {shop.ANSWER_WAIT:g}s',
                    r.outcome == 'ok' and len(r.game.times(place)) == 2 and r.game.gaps(place)[0] < shop.ANSWER_WAIT + 1 and counted(r, place), str(r)))
        r = Run(act, start, ignored={place: 99}, on_tap=flicker(1.0, 3.0), look=SLOW_LOOK)
        waited = r.game.clock.now - r.game.times(place)[0]
        out.append((f'{place}: nút chưa bao giờ hiện đủ {shop.ANSWER_WAIT:g}s -> dừng trong {shop.UNKNOWN_WAIT:g}s',
                    (reason in r.outcome if reason else r.value is False) and len(r.game.times(place)) == 1 and nothing_counted(r)
                    and waited < shop.UNKNOWN_WAIT + 3, f'{waited:.1f}s {r}'))
    return out


def stop_cases():
    out = []
    for place in ('Cancel buy', 'Cancel refresh'):
        act, start, _ = PLACES[place]
        for screen in ('lost', f'{start}_dark'):

            def covered(game, name, nth):
                game.play([(0.3, screen)])
                game.bot.stop()
            r = Run(act, start, ignored={place: 1}, on_tap=covered)
            out.append((f'{place}: đã bấm Dừng rồi hiện "{screen}" -> dừng ngay, không chờ kết nối lại',
                        r.value is False and [n for n, _, _ in r.game.taps] in ([place], [place, 'message']) and r.secs < 3, str(r)))

    def stop_at_refresh(game, name, nth):
        if name == 'Refresh':
            game.bot.stop()
    r = Run(refresh, 'old', answers={'Cancel refresh': [(0.2, 'lost')]}, on_tap=stop_at_refresh)
    out.append(('Refresh: bấm Dừng lúc popup đang mở, bấm Cancel thì mất kết nối -> dừng ngay, chưa tốn gì',
                r.outcome.startswith('StopRequested') and nothing_counted(r) and r.secs < 4 and not r.game.times('Confirm refresh'), str(r)))
    for place in ('Buy', 'Refresh'):
        act, start, _ = PLACES[place]

        def on_tap(game, name, nth):
            game.play([(0.5, 'dark')])
            game.bot.stop()
        r = Run(act, start, ignored={place: 1}, on_tap=on_tap)
        out.append((f'{place}: bấm Dừng khi shop đang bị che -> dừng ngay, không bấm lại',
                    r.outcome.startswith('StopRequested') and len(r.game.taps) == 1 and r.secs < 2, str(r)))
    return out


def spend_cases():
    out = []
    for place in SPENDS:
        act, start, reason = PLACES[place]
        popup = POPUPS[place]

        def once(name, on_tap, extra=lambda r: True):
            r = Run(act, start, ignored={place: 99}, on_tap=on_tap)
            waited = r.game.clock.now - r.game.times(place)[0]
            out.append((f'{place}: {name} -> không bấm lại, chờ đủ {shop.SERVER_TIMEOUT:g}s rồi dừng, báo chưa chắc',
                        reason in r.outcome and 'not known' in r.outcome and len(r.game.times(place)) == 1
                        and shop.SERVER_TIMEOUT <= waited < shop.SERVER_TIMEOUT + 1 and nothing_counted(r), str(r)))
        once('số vàng / Skystone đã đổi', after_first(place, [(1.0, f'{popup}_paid')]))
        once('bấm Dừng trong lúc chờ', lambda game, name, nth: name == place and game.bot.stop())

        def time_up(game, name, nth):
            if name == place:
                game.bot.limits.max_minutes = 1
                game.bot.stats.start -= 120
        once('hết giờ trong lúc chờ', time_up)
        gone = [Run(act, start, ignored={place: 1}, on_tap=after_first(place, [(2.3 + k * 0.05, ANSWERS[place][-1][1])])) for k in range(10)]
        out.append((f'{place}: popup vừa đóng ngay trước lần bấm lại -> là được, không báo lỗi, không bấm vào shop',
                    all(r.outcome == 'ok' and counted(r, place) and all(name == popup for n, _, name in r.game.taps if n == place) for r in gone),
                    str([(len(r.game.times(place)), r.outcome) for r in gone])))
        r = Run(act, start, answers={place: [(0.2, 'lost'), (40, start), (42, 'dark'), (56, 'lost'), (95, ANSWERS[place][-1][1])]}, look=SLOW_LOOK)
        waited = r.game.clock.now - (r.game.times('message') or [0])[0]
        out.append((f'{place}: đang chờ kết quả thì mất kết nối, thấy shop 2s, vòng xoay 14s rồi mất tiếp -> một lần mất, dừng sau {shop.CONNECTION_WAIT:g}s',
                    LOST in r.outcome and len(r.game.times(place)) == 1 and shop.CONNECTION_WAIT <= waited < shop.CONNECTION_WAIT + 1.5, f'{waited:.1f}s {r}'))
        r = Run(act, start, answers={place: [(0.2, 'dark')] + [(9.0 * k + d, s) for k in range(1, 12) for d, s in ((0, start), (0.3, 'dark'))]}, look=SLOW_LOOK)
        waited = r.game.clock.now - r.game.times(place)[0]
        out.append((f'{place}: shop cứ sáng một ảnh mỗi 9s rồi lại tối -> cả lượt chờ không quá {shop.UNKNOWN_WAIT:g}s',
                    'before' in r.outcome and len(r.game.times(place)) == 1 and shop.UNKNOWN_WAIT <= waited < shop.UNKNOWN_WAIT + 1, str(r)))
    r = Run(buy, ignored={'Confirm buy': 99}, on_tap=after_first('Confirm buy', [(1.0, 'popup_mystic')]))
    out.append(('Confirm buy: popup đổi sang món khác -> không bấm lại', len(r.game.times('Confirm buy')) == 1 and 'not known' in r.outcome, str(r)))
    for place, message in (('Confirm buy', 'gold before'), ('Confirm refresh', 'Skystone before')):
        act, start, _ = PLACES[place]
        done = ANSWERS[place][-1][1]
        cases = [('dark', shop.UNKNOWN_WAIT - 2, True), ('dark', shop.UNKNOWN_WAIT + 5, False), ('lost', shop.CONNECTION_WAIT - 7, True),
                 ('lost', shop.CONNECTION_WAIT + 9, False), ('spinner', shop.CONNECTION_WAIT - 7, True), ('spinner', shop.CONNECTION_WAIT + 9, False)]
        for screen, secs, comes_back in cases:
            r = Run(act, start, answers={place: [(0.2, screen), (0.2 + secs, done)]}, look=SLOW_LOOK)
            limit = shop.UNKNOWN_WAIT if screen == 'dark' else shop.CONNECTION_WAIT
            waited = r.game.clock.now - r.game.times(place)[0]
            ok = counted(r, place) and r.outcome == 'ok' if comes_back else limit <= waited < limit + 1.5 and message in r.outcome \
                and (screen == 'dark' or LOST in r.outcome)
            out.append((f'{place}: chờ kết quả, "{screen}" {secs:g}s -> {"có kết quả" if comes_back else "dừng, chưa chắc"}, không bấm Confirm lại',
                        ok and len(r.game.times(place)) == 1 and bool(r.game.times('message')) == (screen == 'lost'), str(r)))
    return out


def popup_open_again_cases():
    out = []
    for place in SPENDS:
        act, start, reason = PLACES[place]
        popup = POPUPS[place]

        def run(ignored, steps, look=0.05, stop_at_tap=False):
            def on_tap(game, name, nth):
                if name == place and nth == 1:
                    game.play(steps)
                    if stop_at_tap:
                        game.bot.stop()
            r = Run(act, start, ignored={place: ignored}, on_tap=on_tap, look=look)
            return r, r.game.times(place), r.game.clock.now - r.game.times(place)[0]

        def refused(times, waited, r):
            return len(times) == 1 and reason in r.outcome and nothing_counted(r) and shop.SERVER_TIMEOUT <= waited < shop.SERVER_TIMEOUT + 1
        for at, secs in ((0.3, 0.1), (1.0, 0.4), (1.0, 3.0), (2.4, 0.2)):
            back = at + secs if secs >= shop.BUTTON_GONE else 0.0
            for ignored in (1, 2):
                r, times, _ = run(ignored, [(at, 'unknown'), (at + secs, popup)])
                ok = r.outcome == 'ok' and counted(r, place) and len(times) == ignored + 1
                out.append((f'{place}: game bỏ qua {ignored} lần bấm, ảnh lạ {secs:g}s ở giây {at:g} rồi popup lại hiện -> bấm lại, chỉ tính một lần',
                            ok and back + shop.ANSWER_WAIT <= times[1] - times[0] < max(at + secs, back + shop.ANSWER_WAIT) + 0.6 and in_time(r.game.gaps(place)[1:]), str(r)))
        r, times, waited = run(99, [(1.0, 'unknown'), (1.2, popup)])
        out.append((f'{place}: ảnh lạ rồi popup vẫn mở mãi -> bấm đúng {shop.TAPS} lần rồi dừng như popup không đóng',
                    len(times) == shop.TAPS and in_time(r.game.gaps(place)) and reason in r.outcome and nothing_counted(r)
                    and shop.SERVER_TIMEOUT <= waited < shop.SERVER_TIMEOUT + 1, f'{waited:.1f}s {r}'))
        for name, screen, stop in (('số vàng / Skystone đã đổi', f'{popup}_paid', False), ('đã bấm Dừng', popup, True)):
            r, times, waited = run(99, [(1.0, 'unknown'), (1.2, screen)], stop_at_tap=stop)
            out.append((f'{place}: ảnh lạ rồi popup lại hiện, {name} -> không bấm lại', refused(times, waited, r), f'{waited:.1f}s {r}'))
        r, times, _ = run(1, [(1.0, 'unknown'), (1.3, 'lost'), (20.0, popup)], look=SLOW_LOOK)
        out.append((f'{place}: ảnh lạ, mất kết nối rồi popup lại hiện -> bấm lại, chỉ tính một lần',
                    r.outcome == 'ok' and counted(r, place) and len(times) == 2 and times[1] - times[0] >= 20 + shop.ANSWER_WAIT and len(r.game.times('message')) == 4, str(r)))
        r, times, waited = run(99, [(3.0 * k + d, name) for k in range(1, 40) for d, name in ((0, 'unknown'), (1.0, popup))], look=SLOW_LOOK)
        out.append((f'{place}: cứ 3s lại 1s ảnh lạ -> dừng trong {shop.UNKNOWN_WAIT:g}s, không bấm lại sớm hơn {shop.ANSWER_WAIT:g}s',
                    r.outcome != 'ok' and nothing_counted(r) and waited < shop.UNKNOWN_WAIT + 3 and all(gap >= shop.ANSWER_WAIT for gap in r.game.gaps(place)), f'{waited:.1f}s {r}'))
    return out


def scan(screen, secs, adb=False):
    state = {'covered': False}

    def run(bot):
        bot.targets = ['covenant']
        real = bot.vision.find_item

        def find_item(img, key):
            if not state['covered'] and bot.vision.list_position(img) == 'bottom':
                state['covered'] = True
                bot.win.swipes_before = len(bot.win.swipes)
                bot.win.play([(0.0, screen), (secs, 'plain')])
                bot.win.back_at = bot.win.clock.now + secs
                return [(0.9, 286, False)]
            return real(img, key)
        bot.vision.find_item = find_item
        bot._run()
    return Run(run, 'plain', adb, on_tap=lambda game, name, nth: name == 'Refresh' and game.bot.stop(), look=SLOW_LOOK)


def scan_cases():
    out = []
    for screen, limit, reason in (('dark', shop.UNKNOWN_WAIT, 'Secret Shop screen not found'), ('unknown', shop.UNKNOWN_WAIT, 'Secret Shop screen not found'),
                                  ('moving', shop.UNKNOWN_WAIT, 'Secret Shop screen not found'), ('spinner', shop.CONNECTION_WAIT, LOST),
                                  ('lost', shop.CONNECTION_WAIT, LOST)):
        for adb in (False, True):
            r = scan(screen, limit - 5, adb)
            again = r.game.swipes[r.game.swipes_before:]
            clean = all(name != screen for name, _ in r.game.swipes) and all((name == 'lost') == (n == 'message') for n, _, name in r.game.taps)
            out.append((f'quét danh sách ({"giả lập" if adb else "Steam"}): "{screen}" {limit - 5:g}s -> không vuốt, không bấm, rồi quét lại từ đầu tới Refresh',
                        clean and [n for n, _, _ in r.game.taps if n != 'message'] == ['Refresh', 'Cancel refresh'] and len(again) >= 2 and again[0][1] >= r.game.back_at
                        and r.reason == 'Stopped by user.', f'{r.reason[:50]} {[n for n, _ in again]} {r}'))
        r = scan(screen, limit + 20)
        out.append((f'quét danh sách: "{screen}" quá {limit:g}s -> dừng, không bấm gì', reason in r.reason
                    and all(n == 'message' for n, _, _ in r.game.taps) and len(r.game.swipes) == r.game.swipes_before, f'{r.reason[:60]} {r}'))
    return out


def opening_cases():
    """The button looks different for the first moments of the popup: the reference picture must not be taken then."""
    out = []
    for place, popup in (('Confirm buy', 'popup_buy'), ('Confirm refresh', 'popup_refresh')):
        opened = 'Buy' if place == 'Confirm buy' else 'Refresh'
        action, start, _ = PLACES[place]
        for adb in (False, True):
            r = Run(action, start, adb, ignored={place: 1}, answers={opened: [(0.0, f'{popup}_opening'), (0.25, popup)]})
            waited = r.game.times(place)[0] - r.game.times(opened)[0]
            out.append((f'{place} ({"giả lập" if adb else "Steam"}): popup đang mở -> đợi mở xong mới lấy ảnh mốc, bấm trượt thì bấm lại',
                        r.outcome == 'ok' and len(r.game.times(place)) == 2 and waited >= shop.CONFIRM_AFTER_SEEN, str(r)))
    return out


def balance_cases():
    bot = shop.ShopBot.__new__(shop.ShopBot)
    near = [np.clip(FRAMES[n].astype(int) + 6, 0, 255).astype(np.uint8) for n in ('popup_buy', 'popup_refresh')]
    buy_diff = bot._button_diff(FRAMES['popup_buy'], FRAMES['popup_buy_dark'], shop.BUY_CONFIRM)
    return [('dải vàng / Skystone dưới popup: cùng số (nhiễu nhỏ) -> như nhau, số khác -> khác',
             bot._same_balance(FRAMES['popup_buy'], near[0]) and bot._same_balance(FRAMES['popup_refresh'], near[1])
             and bot._same_balance(FRAMES['popup_buy'], FRAMES['popup_refresh'])
             and not bot._same_balance(FRAMES['popup_buy'], FRAMES['popup_buy_paid'])
             and not bot._same_balance(FRAMES['popup_refresh'], FRAMES['popup_refresh_paid']), ''),
            ('popup bị che tối -> vùng nút Confirm khác hẳn', buy_diff > 3 * shop.BUTTON_DIFF, f'{buy_diff:.0f}')]


def frozen_cases():
    out = []

    def run_frozen(mode, start, auto_restore, resume_to=None, scroll_freeze=False):
        woke, resets, frozen, resumed = [], [], [None], [False]

        class FrozenGame(Game):
            CAN_FREEZE_CAPTURE = True

            def capture_blocked(self):
                return 'occluded'

            def reset_capture(self):
                resets.append(self.clock.now)

            def wake_no_focus(self):
                woke.append(self.clock.now)
                return True

            def capture(self):
                trigger = bool(self.swipes) if scroll_freeze else bool(self.taps)
                if trigger and not resumed[0]:
                    if frozen[0] is None:
                        frozen[0] = super().capture()
                    if resume_to and woke:
                        resumed[0] = True
                        self.play([(0.0, resume_to)])
                        return super().capture()
                    self.clock.sleep(self.look)
                    return frozen[0].copy()
                return super().capture()

        def action(bot):
            bot.auto_restore = auto_restore
            bot.sleep = bot.nap
            if mode == 'buy':
                buy(bot)
            elif mode == 'refresh':
                refresh(bot)
            elif mode == 'scroll':
                bot.scroll_list(False, img=FRAMES['shop'])

        r = Run(action, start, adb=False, kind=FrozenGame, ignored={'Buy': 99, 'Refresh': 99})
        return r, woke, resets

    r, woke, resets = run_frozen('buy', 'shop', auto_restore=False)
    out.append(('Buy đứng ảnh (auto_restore=False): 1 tap, báo err_picture_frozen',
                'froze' in r.outcome and len(r.game.times('Buy')) == 1 and resets and not woke,
                f'{r.outcome} taps={len(r.game.times("Buy"))}'))

    r, woke, resets = run_frozen('refresh', 'old', auto_restore=False)
    out.append(('Refresh đứng ảnh (auto_restore=False): 1 tap, báo err_picture_frozen',
                'froze' in r.outcome and len(r.game.times('Refresh')) == 1 and resets and not woke,
                f'{r.outcome} taps={len(r.game.times("Refresh"))}'))

    r, woke, resets = run_frozen('buy', 'shop', auto_restore=True, resume_to='popup_buy')
    out.append(('Buy đứng ảnh (auto_restore=True): đánh thức cửa sổ, không bấm mù lần 2',
                bool(woke) and len(r.game.times('Buy')) == 1 and 'froze' not in r.outcome and r.outcome == 'ok',
                f'{r.outcome} taps={len(r.game.times("Buy"))} woke={len(woke)}'))

    r, woke, resets = run_frozen('scroll', 'shop', auto_restore=False, scroll_freeze=True)
    out.append(('scroll_list đứng ảnh: báo err_picture_frozen, không nhận nhầm cuối danh sách',
                'froze' in r.outcome and resets and not woke, r.outcome))
    return out


def scroll_cases():
    class LostScroll(Game):
        def wheel(self, x, y, notches):
            if self.swipes:
                super().wheel(x, y, notches)
            else:
                self.swipes.append((self.screen(), self.clock.now))

    def scroll(to_top, adb, look, before_second=None):
        start = 'bottom' if to_top else 'plain'
        arrived = []

        def action(bot):
            def delay():
                if before_second and len(bot.win.swipes) == 1:
                    bot.win.play(before_second)
            bot.sleep, bot._sleep_delay = bot.nap, delay
            return bot.scroll_list(to_top, on_arrive=lambda im: arrived.append(bot.win.screen()) or im, img=FRAMES[start])
        r = Run(action, start, adb, kind=LostScroll, look=look)
        return r, arrived, f'{r} | cuộn {[(s, round(at - r.game.swipes[0][1], 1)) for s, at in r.game.swipes]}, quét ở {arrived}'
    out = []
    for where, adb, look in (('Steam', False, 0.05), ('giả lập nhanh', True, 0.01), ('giả lập chậm', True, 0.2)):
        for to_top, start, end in ((False, 'plain', 'bottom'), (True, 'bottom', 'plain')):
            r, arrived, detail = scroll(to_top, adb, look)
            swipes = [start, start] + ([] if adb else [end])
            out.append((f'{where}: game bỏ qua lần cuộn {"lên" if to_top else "xuống"} đầu tiên -> cuộn lại, quét một lần ở đúng đầu danh sách',
                        r.outcome == 'ok' and [s for s, _ in r.game.swipes] == swipes and arrived == [end]
                        and r.bot.vision.list_position(r.value) == ('top' if to_top else 'bottom'), detail))
    for look in (0.01, 0.2):
        r, arrived, detail = scroll(False, True, look, [(0.0, 'bottom')])
        out.append((f'giả lập ({look:g}s/ảnh): danh sách tới nơi ngay trước lần vuốt lại -> không vuốt nữa',
                    r.outcome == 'ok' and len(r.game.swipes) == 1 and arrived == ['bottom'], detail))
        r, arrived, detail = scroll(False, True, look, [(0.0, 'dark'), (2.0, 'plain')])
        out.append((f'giả lập ({look:g}s/ảnh): shop bị che ngay trước lần vuốt lại -> không vuốt lên màn hình bị che, quét lại từ đầu',
                    r.outcome.startswith('ShopWasAway') and len(r.game.swipes) == 1 and not arrived, detail))
    return out


class MinimizedGame(Game):
    """The player minimizes the game 0.2 s after `after` for 20 minutes."""
    after, hidden = None, 1200.0

    def minimized(self):
        return any(0.2 <= self.clock.now - at < self.hidden for at in self.times(self.after)[:1])

    def capture(self):
        return None if self.minimized() else super().capture()


def minimized_cases():
    out = []
    for place, (act, start, _) in PLACES.items():
        for ignored in (0, 1):
            kind = type('Hidden', (MinimizedGame,), {'after': place})

            def run_it(bot):
                bot.auto_restore = False
                return act(bot)
            r = Run(run_it, start, kind=kind, ignored={place: ignored})
            run_time = r.game.clock.now - r.bot.stats.start - r.bot.stats.paused_secs
            out.append((f'{place}: game bị thu nhỏ 20 phút sau lần bấm đầu, bỏ qua {ignored} lần -> chờ, rồi chạy tiếp, không tính giờ chạy',
                        r.outcome == 'ok' and counted(r, place) and len(r.game.times(place)) == ignored + 1
                        and run_time < 60, f'{r} | {run_time:.1f}s'))
    return out


class SpinnerGame(Game):
    """Seconds after the first tap on `after`: Stop is pressed at `stop_at`, the game is minimized during `hidden`."""
    after, stop_at, hidden = None, None, (0.0, 0.0)

    def since(self):
        return self.clock.now - self.times(self.after)[0] if self.times(self.after) else -1.0

    def minimized(self):
        return self.hidden[0] <= self.since() < self.hidden[1]

    def capture(self):
        if self.stop_at is not None and self.since() >= self.stop_at:
            self.bot.stop()
        return None if self.minimized() else super().capture()


def spinner_cases():
    """The spinner is a lost connection: no tap, its own time or that of the open loss, all other clocks stand still."""
    out = []

    def run(place, steps, ignored=0, adb=False, look=SLOW_LOOK, on_tap=None, **options):
        kind = type('Spinner', (SpinnerGame,), {'after': place, **options})
        act, start, _ = PLACES[place]
        r = Run(act, start, adb, kind=kind, ignored={place: ignored}, on_tap=on_tap or after_first(place, steps), look=look)
        r.waited = r.game.clock.now - r.game.times(place)[0]
        return r

    def check(name, r, ok):
        out.append((name, ok and all(screen != 'spinner' for _, _, screen in r.game.taps), f'{r.waited:.1f}s {r}'))
    limit = shop.CONNECTION_WAIT
    for place, message in (('Confirm buy', 'gold before'), ('Confirm refresh', 'Skystone before')):
        done = ANSWERS[place][-1][1]
        late = [(0.3, 'dark'), (45, 'spinner'), (61, done)]
        for stop_at in (None, 1.0, 46.0):
            r = run(place, late, stop_at=stop_at)
            check(f'{place}: tối 45s rồi vòng xoay 16s, bấm Dừng ở giây {stop_at} -> vẫn nhận kết quả, tính một lần', r,
                  r.outcome == 'ok' and counted(r, place) and len(r.game.times(place)) == 1)
        for stop_at in (None, 10.0):
            r = run(place, [(0.3, 'spinner')], stop_at=stop_at)
            check(f'{place}: vòng xoay mãi, bấm Dừng ở giây {stop_at} -> dừng sau {limit:g}s vì mất kết nối, báo chưa chắc', r,
                  LOST in r.outcome and message in r.outcome and nothing_counted(r) and limit <= r.waited < limit + 1.5)
    for place, before in (('Buy', 'shop'), ('Refresh', 'old'), ('Confirm buy', 'popup_buy'), ('Confirm refresh', 'popup_refresh')):
        done = ANSWERS[place][-1][1]
        for adb in (False, True):
            where = f'{place} ({"giả lập" if adb else "Steam"})'
            for start in (0.8, *(2.2 + i / 10 for i in range(8))):
                r = run(place, [(start, 'spinner'), (10, before), (12.2, done)], adb=adb, look=0.1)
                late = [at for at in r.game.times(place) if start + 0.15 <= at - r.game.times(place)[0]]
                check(f'{where}: vòng xoay từ giây {start:.1f} đến 10, kết quả ở giây 12,2 -> không bấm lại, tính một lần', r,
                      r.outcome == 'ok' and counted(r, place) and not late)
            blinks = [(0.5 + at, 'spinner' if at % 2 else before) for at in range(400)]
            r = run(place, blinks, 99, adb, on_tap=lambda game, name, nth: nth == 1 and name == place and game.play(blinks))
            check(f'{where}: vòng xoay chớp tắt mỗi giây -> không bấm lại, dừng trong {shop.UNKNOWN_WAIT:g}s của game', r,
                  r.outcome != 'ok' and nothing_counted(r) and len(r.game.times(place)) == 1
                  and r.waited - r.bot.spinner_secs < shop.UNKNOWN_WAIT + 3)
    for place in ('Buy', 'Refresh'):
        start = PLACES[place][1]
        r = run(place, [(0.3, 'lost'), (3, 'unknown'), (50, 'spinner')], ignored=99)
        check(f'{place}: thông báo, màn hình lạ từ giây 3, vòng xoay mãi từ giây 50 -> một lần mất, dừng sau {limit:g}s', r,
              LOST in r.outcome and nothing_counted(r) and limit <= r.waited < limit + 2.5)
        r = run(place, [(0.5, 'unknown'), (50, 'spinner'), (62, start)], ignored=1)
        check(f'{place}: màn hình lạ 50s rồi vòng xoay 12s -> chạy tiếp, giờ chạy có tính vòng xoay', r,
              r.outcome == 'ok' and counted(r, place) and r.bot.stats.paused_secs == 0)
        r = run(place, [(0.0, 'lost'), (40, start), (45, 'spinner')], ignored=99)
        check(f'{place}: thông báo 40s, thấy shop 5s rồi vòng xoay mãi -> một lần mất, dừng sau {limit:g}s', r,
              LOST in r.outcome and nothing_counted(r) and limit <= r.waited < limit + 1.5)
        r = run(place, [(0.0, 'lost'), (3, 'spinner'), (4.5, 'lost'), (10, start)], ignored=1)
        check(f'{place}: vòng xoay giữa hai lần thông báo -> 5s giữa hai lần bấm có tính vòng xoay', r,
              r.outcome == 'ok' and all(shop.CONNECTION_TAP_EVERY <= gap < shop.CONNECTION_TAP_EVERY + 0.5 for gap in r.game.gaps('message'))
              and len(r.game.times('message')) == 2)
        r = run(place, [(0.3, 'spinner')], stop_at=20.0)
        check(f'{place}: bấm Dừng lúc vòng xoay, chưa Confirm -> dừng ngay', r,
              r.outcome.startswith('StopRequested') and len(r.game.taps) == 1 and nothing_counted(r) and 20 <= r.waited < 21)
        r = run(place, [(0.5, 'spinner'), (1240, start)], ignored=1, hidden=(10, 1210))
        check(f'{place}: thu nhỏ 20 phút lúc vòng xoay -> không tính vào {limit:g}s, chạy tiếp', r, r.outcome == 'ok' and counted(r, place))
        r = run(place, [(0.5, 'spinner')], ignored=1, hidden=(10, 1210))
        check(f'{place}: thu nhỏ 20 phút lúc vòng xoay, vòng xoay mãi -> dừng khi thấy đủ {limit:g}s', r,
              LOST in r.outcome and 1200 + limit <= r.waited < 1200 + limit + 2)

        def before_tap(bot, act=PLACES[place][0]):
            bot.win.play([(0.0, 'spinner'), (5.0, 'lost'), (8.0, start)])
            act(bot)
        r = Run(before_tap, start, look=SLOW_LOOK)
        out.append((f'{place}: vòng xoay rồi thông báo ngay trước khi bấm -> chỉ bấm thông báo, quét lại',
                    r.outcome.startswith('ShopWasAway') and {(n, name) for n, _, name in r.game.taps} == {('message', 'lost')}, str(r)))

    class StoppedGame(Game):
        def capture(self):
            if self.captures == 9:
                self.bot.stop()
            return super().capture()
    r = Run(lambda bot: bot._run(), 'spinner', kind=StoppedGame, look=SLOW_LOOK)
    out.append(('mở tool lúc vòng xoay rồi bấm Dừng -> dừng ngay, không báo lỗi', r.reason == 'Stopped by user.' and r.secs < 6, f'{r.reason[:60]} {r}'))
    return out


def main():
    i18n.set_language('en')
    load_frames()
    results = balance_cases()
    for place in PLACES:
        for adb in (False, True):
            results += tap_cases(place, adb)
        results += cover_cases(place)
    return report(results + minimized_cases() + away_cases() + reconnect_cases() + odd_picture_cases() + stop_cases() + spend_cases() + popup_open_again_cases() + opening_cases()
                  + spinner_cases() + scan_cases() + frozen_cases() + scroll_cases())


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
