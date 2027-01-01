import glob
import os
import sys
import threading
import time

from _common import CALIB, shop, load_frame, report
from build_assets import GAME_COMMON_CALIB
import i18n

LIVE = os.path.join(CALIB, 'epic_seven_1.0.1057')
CONN = GAME_COMMON_CALIB


def load(name):
    return load_frame(os.path.join(CONN if name.startswith('connection_') else LIVE, name))


def run(v, script, which=1, expected=19342, before=19345, timeout=2.0, new_list=True):
    """script(seconds since the wait started, taps so far) -> game screen at that moment."""
    bot = shop.ShopBot.__new__(shop.ShopBot)
    bot._stop = threading.Event()
    bot.vision = v
    bot.stats = shop.Stats()
    taps, logs = [], []
    t0 = time.time()
    bot.grab = lambda timeout=15.0: script(time.time() - t0, len(taps))
    bot.click = lambda bx, by, before_tap=None: taps.append(((bx, by), round(time.time() - t0, 1)))
    bot.log = lambda m, level='info': logs.append(m)
    bot.save_debug = lambda img, tag: tag
    try:
        status, _, val = bot.wait_result(which, expected, lambda im: new_list, timeout=timeout, before=before)
    except shop.ConnectionLost:
        status, val = 'connection', None
    return status, val, time.time() - t0, taps, logs


def main():
    results = []
    i18n.set_language('en')
    v = shop.Vision()
    error, fadein, loading, shop_img = (load(n) for n in ('connection_error_countdown2_960x540.png',
                                                      'connection_error_fadein_960x540.png',
                                                      'connection_loading_960x540.png', 'shop_top_fp_1920x1080.png'))

    others = [f for f in glob.glob(os.path.join(CALIB, '**', '*.png'), recursive=True)
              if 'connection_error' not in os.path.basename(f)
              and 'ui_icons' not in os.path.relpath(f, CALIB).split(os.sep)]
    frames = [(f, load_frame(f)) for f in others]
    wide = {f for f, im in frames if im is not None and im.shape[0] == shop.BASE_H and im.shape[1] > shop.BASE_W}
    others = [f for f in others if f not in wide]
    frames = [(f, im) for f, im in frames if f not in wide]
    checked = [(f, im) for f, im in frames if im is not None and im.shape[:2] == (shop.BASE_H, shop.BASE_W)]
    wrong = [os.path.relpath(f, CALIB) for f, im in checked if v.is_connection_error(im)]
    results.append(('nhận ra dải "connection error" (cả lúc vừa hiện), không nhầm popup Refresh / Buy hay ảnh khác',
                    v.is_connection_error(error) and v.is_connection_error(fadein) and len(checked) > 50
                    and len(checked) == len(others) and not wrong,
                    f'{len(checked)}/{len(others)} ảnh khác, nhầm: {wrong}'))
    results.append(('vòng xoay chờ server / dải lỗi -> "shop bị phủ tối"; shop bình thường thì không',
                    v.is_shop_covered(loading) and v.is_shop_covered(error) and not v.is_shop_covered(shop_img)
                    and not v.is_connection_error(loading), ''))
    x, y = shop.CONNECTION_TAP
    results.append(('chỗ chạm để kết nối lại nằm trên dải thông báo', shop.CONN_EDGES[0] + 10 < y
                    < shop.CONN_EDGES[1] - 10 and 0 < x < shop.BASE_W, str(shop.CONNECTION_TAP)))

    def recovers(t, taps):
        if not taps:
            return loading if t < 2.5 else error
        return shop_img
    status, val, secs, taps, logs = run(v, recovers)
    results.append(('vòng xoay lâu hơn thời gian chờ -> vẫn chờ; dải lỗi -> chạm 1 lần -> có kết quả -> chạy tiếp',
                    status == 'ok' and val == 19342 and len(taps) == 1 and taps[0][0] == shop.CONNECTION_TAP
                    and secs > 2.5 and logs == [shop.t('log_connection_lost'), shop.t('log_reconnected')],
                    f'{status} {val} {secs:.1f}s chạm {taps}'))

    real = shop.CONNECTION_WAIT
    shop.CONNECTION_WAIT = 7.0
    try:
        status, val, secs, taps, logs = run(v, lambda t, n: error)
    finally:
        shop.CONNECTION_WAIT = real
    results.append(('không kết nối lại được -> chạm lại sau mỗi CONNECTION_TAP_EVERY giây, tới hạn chót -> trạng thái "connection"',
                    status == 'connection' and 6.5 < secs < 8 and len(taps) == 2
                    and taps[1][1] - taps[0][1] >= shop.CONNECTION_TAP_EVERY - 0.05, f'{status} {secs:.1f}s chạm {taps}'))

    countdown, retry = (load(n) for n in ('connection_error_countdown3_960x540.png',
                                          'connection_error_retry_960x540.png'))
    results.append(('nhận ra dải mất kết nối cả lúc đếm ngược lẫn lúc hiện "Tap to retry"',
                    v.is_connection_error(countdown) and v.is_connection_error(retry) and v.is_shop_covered(retry), ''))
    state = {'taps_at_retry': None}

    def retry_needed(t, n):
        if t < 3.0:
            return countdown
        if state['taps_at_retry'] is None:
            state['taps_at_retry'] = n
        return retry if n == state['taps_at_retry'] else shop_img
    real = shop.CONNECTION_WAIT
    shop.CONNECTION_WAIT = 10.0
    try:
        status, val, secs, taps, logs = run(v, retry_needed)
    finally:
        shop.CONNECTION_WAIT = real
    results.append(('đếm ngược rồi "Tap to retry" -> chạm lại khi hiện "Tap to retry" -> có kết quả -> chạy tiếp',
                    status == 'ok' and val == 19342 and len(taps) >= 2 and taps[-1][1] >= 3.0,
                    f'{status} {val} {secs:.1f}s chạm {taps}'))

    popup = load_frame(os.path.join(CALIB, 'epic_seven_1.0.1057/popup_refresh_960x540.png'))

    def click_run(script):
        bot = shop.ShopBot.__new__(shop.ShopBot)
        bot._stop = threading.Event()
        bot.vision = v
        bot.diagnostics = False
        bot.limits, bot.stats = shop.Limits(), shop.Stats()
        clicks, logs = [], []
        t0 = time.time()
        bot.grab = lambda timeout=15.0: script(time.time() - t0, clicks)
        bot.click = lambda bx, by, **_k: clicks.append(((bx, by), round(time.time() - t0, 1)))
        bot.log = lambda m, level='info': logs.append(m)
        img = bot.click_until(shop.REFRESH_BTN, v.is_refresh_popup)
        return img, clicks, logs, time.time() - t0

    def after_refresh_click(t, clicks):
        refresh = [c for c in clicks if c[0] == shop.REFRESH_BTN]
        retry_taps = [c for c in clicks if c[0] == shop.CONNECTION_TAP and c[1] >= 3.5]
        if len(refresh) >= 2:
            return popup
        if retry_taps:
            return shop_img
        if t < 1.5:
            return loading
        return countdown if t < 3.5 else retry
    real = shop.CONNECTION_WAIT
    shop.CONNECTION_WAIT = 10.0
    try:
        img, clicks, logs, secs = click_run(after_refresh_click)
    finally:
        shop.CONNECTION_WAIT = real
    refresh = [c for c in clicks if c[0] == shop.REFRESH_BTN]
    taps = [c for c in clicks if c[0] == shop.CONNECTION_TAP]
    results.append(('mất kết nối ngay sau khi bấm Refresh -> chờ, chạm "Tap to retry", bấm Refresh lại -> có popup',
                    img is popup and len(refresh) == 2 and taps and taps[-1][1] >= 3.5
                    and clicks.index(refresh[1]) > clicks.index(taps[-1]) and shop.t('log_connection_lost_btn') in logs,
                    f'{secs:.1f}s {clicks}'))
    status, val, secs, taps, logs = run(v, lambda t, n: shop_img if n else error, expected=19339, before=19342, new_list=False)
    results.append(('kết nối lại mà danh sách không đổi -> chờ hết giờ rồi báo "connection" (không bấm lại Refresh)',
                    status == 'connection' and len(taps) == 1, f'{status} {val} {secs:.1f}s'))
    status, val, secs, taps, logs = run(v, lambda t, n: shop_img if n else error, expected=19339, before=19342)
    results.append(('kết nối lại, danh sách đã đổi mà Skystone không đổi -> đã refresh, chỉ con số là sai',
                    status == 'mismatch' and val == 19342 and len(taps) == 1, f'{status} {val} {secs:.1f}s'))
    msg = shop.t('err_connection', detail='X')
    results.append(('thông báo lỗi nói rõ game mất kết nối (không phải lỗi tool) + chi tiết số trước / sau',
                    'connection' in msg and msg.endswith('X'), msg[:70]))
    return report(results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
