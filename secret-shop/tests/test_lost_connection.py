"""Cả lần chạy khi game mất kết nối (specs/WAITS.md, W4 "một lần mất hay hai lần"), trên game giả của test_waits: game mất
kết nối hẳn mà shop vẫn thỉnh thoảng hiện ra (có khi sau một vòng xoay dài), mất rồi có lại hai lần, và một ảnh lẻ trông như thông báo. Thêm T5: shop cứ
bị che rồi hiện lại, tool quét lại từ đầu mãi."""
import sys

from _common import e7bot, report
from test_waits import LOST, SLOW_LOOK, Game, Run, load_frames
import i18n

ONE_PICTURE = 'một ảnh'


class LongGame(Game):
    """`plan` là shop thật; thông báo mất kết nối nằm đè lên theo `messages` [(từ, tới)], vòng xoay theo `spinners` [(từ, tới)], thông báo
    chỉ hiện một ảnh ở các giờ `one_picture_at`. Kết nối mất hẳn: `dead_after` là nút làm game mất kết nối, `sight` là shop hiện lại bao lâu
    sau mỗi lần bấm thông báo; có `spinner` thì shop hiện mãi tới khi nút đó được bấm lại: vòng xoay `spinner` giây rồi thông báo."""

    def __init__(self, clock, start, dead_after=None, sight=0.0, spinner=0.0, messages=(), spinners=(), one_picture_at=(), **game):
        super().__init__(clock, start, on_tap=self.tapped, **game)
        self.top, self.gold, self.stone = start, 210685606, 19342
        self.dead_after, self.sight, self.spinner = dead_after, sight, spinner
        self.messages, self.spinners = ([(clock.now + since, clock.now + until) for since, until in spans] for spans in (messages, spinners))
        self.one_picture_at = [clock.now + at for at in one_picture_at]
        self.dead_from = None
        self.hidden_until = self.hidden_picture = 0
        self.shown_picture = None
        self.wrong_taps = []
        self.answers['Confirm refresh'] = []

    def message_shows(self):
        now = self.clock.now
        if self.dead_from is not None and now >= self.dead_from:
            return now >= self.hidden_until and self.captures > self.hidden_picture
        return self.captures == self.shown_picture or any(since <= now < until for since, until in self.messages)

    def capture(self):
        if self.one_picture_at and self.clock.now >= self.one_picture_at[0]:
            self.one_picture_at.pop(0)
            self.shown_picture = self.captures + 1
        return super().capture()

    def screen(self):
        if self.message_shows():
            return 'lost'
        return 'dark' if any(since <= self.clock.now < until for since, until in self.spinners) else super().screen()

    def play(self, steps):
        if self.dead_from is None:
            super().play(steps)

    def die(self):
        self.plan = [(self.clock.now, self.top)]
        self.dead_from = self.clock.now + 0.3
        if self.spinner:
            self.hidden_until = self.dead_from + self.spinner
            self.spinners.append((self.dead_from, self.hidden_until))

    def wheel(self, x, y, notches):
        if self.dead_after == 'swipe' and self.dead_from is None:
            self.die()
        self.swipes.append((self.screen(), self.clock.now))
        self.plan = [(self.clock.now, self.top if notches > 0 else 'bottom')]

    def tapped(self, game, name, nth):
        just_shown = 0 <= self.clock.now - self.hidden_until < 3 * self.look
        if (name == 'message') != self.message_shows() and not just_shown:
            self.wrong_taps.append(name)
        if name == self.dead_after and (self.spinner or self.dead_from is None):
            self.die()
        elif name == 'message' and self.spinner:
            self.hidden_until = float('inf')
        elif name == 'message' and self.sight == ONE_PICTURE:
            self.hidden_picture = self.captures + 1
        elif name == 'message':
            self.hidden_until = self.clock.now + self.sight
        elif name == 'Confirm refresh' and self.dead_from is None:
            self.stone -= e7bot.REFRESH_COST
            self.top = 'plain' if self.top == 'old' else 'old'
            self.play([(0.2, self.top)])


def whole_run(secs=None, start='old', **game):
    def act(bot):
        real = bot.vision.read_resource
        bot.targets = ['friendship' if start == 'shop' else 'covenant']
        bot.vision.read_resource = lambda img, which, expected=None: \
            (bot.win.stone if which else bot.win.gold) if real(img, which, None) is not None else None
        if secs:
            bot.limits.max_minutes = secs / 60
        bot._run()
    return Run(act, start, kind=LongGame, look=SLOW_LOOK, **game)


def dead_connection_cases():
    out = []
    for place, sights in (('swipe', (ONE_PICTURE, 0.3, 1.0, 5.0)), ('Refresh', (ONE_PICTURE, 5.0)), ('Buy', (0.3,)),
                          ('Confirm refresh', (1.0, 5.0)), ('Confirm buy', (ONE_PICTURE,))):
        for sight in sights:
            r = whole_run(start='shop' if 'uy' in place else 'old', dead_after=place, sight=sight)
            waited = r.game.clock.now - r.game.dead_from
            ok = LOST in r.reason and e7bot.CONNECTION_WAIT <= waited <= e7bot.CONNECTION_WAIT + 15
            ok = ok and len(r.game.times('message')) >= 6 and min(r.game.gaps('message')) >= e7bot.CONNECTION_TAP_EVERY
            ok = ok and not r.game.wrong_taps
            ok = ok and len(r.game.times('Confirm refresh')) + len(r.game.times('Confirm buy')) == place.startswith('Confirm')
            out.append((f'mất kết nối hẳn từ lúc {place}, shop hiện {sight} sau mỗi lần bấm thông báo -> dừng vì mất kết nối',
                        ok, f'{waited:.1f}s, {len(r.game.times("message"))} lần bấm thông báo, {r.reason[:60]}'))
    for place, spinners in (('Refresh', (8.0, 14.0)), ('Buy', (10.0,))):
        for spinner in spinners:
            r = whole_run(150, start='shop' if place == 'Buy' else 'old', dead_after=place, spinner=spinner)
            message = r.game.times('message')
            waited = r.game.clock.now - message[0]
            out.append((f'mất kết nối hẳn, mỗi lần bấm {place} là vòng xoay {spinner:g}s rồi thông báo -> dừng vì mất kết nối',
                        LOST in r.reason and e7bot.CONNECTION_WAIT <= waited <= e7bot.CONNECTION_WAIT + 20 and len(message) >= 4
                        and min(r.game.gaps('message')) >= e7bot.CONNECTION_TAP_EVERY, f'{waited:.1f}s, {len(message)} lần bấm thông báo, {r.reason[:60]}'))
    return out


def one_loss_or_two_cases():
    r = whole_run(130, messages=[(5, 45), (65, 105)])
    out = [('mất kết nối 40s, chạy lại 20s, mất 40s nữa -> hai lần mất, vẫn chạy tiếp',
            'time limit reached' in r.reason, f'{r.reason[:60]} | {r.bot.stats.refreshes} refresh')]
    r = whole_run(130, messages=[(5, 45), (55, 95)])
    message = r.game.times('message')
    out.append(('mất kết nối 40s, chạy lại 10s rồi mất tiếp -> vẫn là một lần, dừng sau 60s',
                LOST in r.reason and e7bot.CONNECTION_WAIT - 1 <= r.game.clock.now - message[0] <= e7bot.CONNECTION_WAIT + 2, r.reason[:60]))
    for again, losses in ((65, 'một'), (74, 'hai')):
        r = whole_run(130, messages=[(5, 45), (again, again + 40)], spinners=[(50, 60)])
        out.append((f'mất kết nối 40s, thấy shop {again - 55}s và vòng xoay 10s rồi mất tiếp -> {losses} lần mất',
                    (LOST in r.reason) == (losses == 'một') and (losses == 'một' or 'time limit reached' in r.reason), f'{r.reason[:60]} | {r.secs:.0f}s'))
    r = whole_run(100, messages=[(5, 7), (9, 9.8), (23.5, 74)])
    taps = [at - r.game.clock.now + r.secs for at in r.game.times('message')]
    out.append(('thông báo hiện rồi mất trước khi tới lúc bấm lại (5s) -> không tính là mất kết nối, 15s thấy shop không bị kéo dài',
                'time limit reached' in r.reason and len(taps) > 5 and taps[1] > 23.5, f'{r.reason[:60]} | {[round(at, 1) for at in taps[:3]]}'))
    r = whole_run(180, one_picture_at=range(10, 180, 10))
    out.append(('một ảnh lẻ trông như thông báo mỗi 10s trong 3 phút -> không bấm thông báo, không dừng',
                LOST not in r.reason and r.secs >= 180 and not r.game.times('message') and r.bot.stats.refreshes > 10,
                f'{r.reason[:60]} | {r.bot.stats.refreshes} refresh | {r.secs:.0f}s'))
    return out


def starting_over_cases():
    r = whole_run(300, spinners=[(5 + 9.2 * k, 14 + 9.2 * k) for k in range(40)])
    out = [('shop chỉ hiện một ảnh mỗi 9s -> không quét lại mãi, dừng sau 60s',
            'Secret Shop screen not found' in r.reason and e7bot.UNKNOWN_WAIT <= r.secs < e7bot.UNKNOWN_WAIT + 20, f'{r.secs:.0f}s {r.reason[:60]}')]
    r = whole_run(180, spinners=[(5 + 20 * k, 8 + 20 * k) for k in range(10)])
    out.append(('shop bị che 3s mỗi 20s, ở giữa vẫn refresh được -> không dừng',
                'time limit reached' in r.reason and r.bot.stats.refreshes > 10, f'{r.reason[:60]} | {r.bot.stats.refreshes} refresh'))
    return out


def main():
    i18n.set_language('en')
    load_frames()
    return report(dead_connection_cases() + one_loss_or_two_cases() + starting_over_cases())


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
