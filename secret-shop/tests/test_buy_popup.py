"""Popup mua hiện dần (19/11, cửa sổ 960px): tool nhận ra popup khi nó còn trong suốt (chồng lên danh sách phía sau),
kiểm tra món ngay trên khung đó -> 0.76 < 0.80 -> báo nhầm "không phải Mystic Medals" rồi dừng. Khung ngay sau: 0.886.
Giờ món không khớp thì xem lại trên khung mới (tối đa POPUP_RECHECK giây). Không đụng tới game thật."""
import os
import sys
import threading
import time

from _common import CALIB, e7bot, load_frame, report

LIVE = os.path.join(CALIB, 'regressions')


class Reached(Exception):
    pass


def run(v, first, later):
    """Mua Mystic: click_until trả về `first`, các lần chụp sau trả về `later`. Dừng ngay sau bước kiểm tra món."""
    bot = e7bot.ShopBot.__new__(e7bot.ShopBot)
    bot.limits = e7bot.Limits()
    bot._stop = threading.Event()
    bot.vision = v
    bot.diagnostics = False
    bot.stats = e7bot.Stats()
    bot.stats.gold = 91237868
    saved, traces = [], []
    bot.log = lambda *a, **k: None
    bot.trace = traces.append
    bot.save_debug = lambda img, tag: saved.append(tag) or tag
    bot.grab = lambda timeout=15.0: later
    bot.click_until = lambda point, cond, **k: first

    def close_popup(point, is_popup, check=None, **k):
        if point == e7bot.BUY_CONFIRM:
            raise Reached()             # qua được bước kiểm tra món -> sắp bấm Buy trong popup
        return True, later
    bot.close_popup = close_popup
    t0 = time.time()
    try:
        bot.buy('mystic', 231, 0.98)
        outcome = 'không dừng'
    except Reached:
        outcome = 'mua tiếp'
    except e7bot.BotError as e:
        outcome = 'báo lỗi: ' + str(e)[:60]
    return outcome, saved, traces, time.time() - t0


def main():
    results = []
    v = e7bot.Vision()
    fading = load_frame(os.path.join(LIVE, 'popup_mystic_fading_in.png'))
    opened = load_frame(os.path.join(CALIB, 'epic_seven_1.0.1053', 'popup_buy_mystic_960x540.png'))
    results.append(('ảnh thật: popup đang hiện dần khớp Mystic < 0.80, popup đã hiện hẳn >= 0.80',
                    v.popup_item_score(fading, 'mystic') < e7bot.POPUP_ITEM_THRESHOLD
                    <= v.popup_item_score(opened, 'mystic'),
                    f'{v.popup_item_score(fading, "mystic"):.3f} / {v.popup_item_score(opened, "mystic"):.3f}'))

    outcome, saved, traces, secs = run(v, fading, opened)
    results.append(('popup chụp lúc đang hiện dần -> xem lại khung mới, đúng Mystic -> mua tiếp (không báo "sai món")',
                    outcome == 'mua tiếp' and not saved and secs < 0.5, f'{outcome} {secs:.2f}s {traces}'))

    wrong = load_frame(os.path.join(CALIB, 'epic_seven_1.0.1053/popup_buy_friendship_960x540.png'))     # popup của món khác (Friendship)
    outcome, saved, traces, secs = run(v, wrong, wrong)
    results.append(('popup đúng là món khác -> sau tối đa 1s vẫn không khớp -> huỷ, báo "sai món" như cũ',
                    outcome.startswith('báo lỗi') and saved == ['buy_wrong_item']
                    and e7bot.POPUP_RECHECK <= secs < e7bot.POPUP_RECHECK + 0.6, f'{outcome} {secs:.2f}s'))
    return report(results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
