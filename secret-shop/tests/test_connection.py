"""Game mất kết nối (15/11 03:00): bấm Confirm refresh -> vòng xoay chờ server ~8s -> dải xanh "There was a connection
error. Please try to connect again." (phải chạm vào màn hình, game kết nối lại rồi quay về Secret Shop). Trước đây tool
hết 12s chờ đúng lúc dải hiện ra và báo "Could not verify the refresh". Không đụng tới game thật."""
import glob
import os
import sys
import threading
import time

from _common import CALIB, e7bot, load_frame, report
from build_assets import GAME_COMMON_CALIB
import i18n

LIVE = os.path.join(CALIB, 'epic_seven_1.0.1053')
CONN = GAME_COMMON_CALIB                               # ảnh dải mất kết nối (Steam, đã thu về khung chuẩn)


def load(name):
    return load_frame(os.path.join(CONN if name.startswith('connection_') else LIVE, name))


def run(v, script, which=1, expected=19342, before=19345, timeout=2.0):
    """script(giây kể từ lúc bắt đầu chờ, số lần đã chạm) -> ảnh màn hình game lúc đó."""
    bot = e7bot.ShopBot.__new__(e7bot.ShopBot)
    bot._stop = threading.Event()
    bot.vision = v
    taps, logs = [], []
    t0 = time.time()
    bot.grab = lambda timeout=15.0: script(time.time() - t0, len(taps))
    bot.click = lambda bx, by, check=None: taps.append(((bx, by), round(time.time() - t0, 1)))
    bot.wait_pointer = lambda: False
    bot.log = lambda m, level='info': logs.append(m)
    status, _, val = bot.wait_result(which, expected, lambda im: True, timeout=timeout, before=before)
    return status, val, time.time() - t0, taps, logs


def main():
    results = []
    i18n.set_language('en')
    v = e7bot.Vision()
    error, fadein, loading, shop = (load(n) for n in ('connection_error_countdown2_960x540.png',
                                                      'connection_error_fadein_960x540.png',
                                                      'connection_loading_960x540.png', 'shop_top_fp_1920x1080.png'))

    # nhận diện dải báo mất kết nối: đúng trên ảnh thật, không nhầm với popup Refresh / Buy (cùng kiểu dải) hay ảnh khác
    # mọi ảnh màn hình game (bỏ ui_icons: icon giao diện, không phải ảnh game), thu về khung chuẩn như bot chụp
    others = [f for f in glob.glob(os.path.join(CALIB, '**', '*.png'), recursive=True)
              if 'connection_error' not in os.path.basename(f)
              and 'ui_icons' not in os.path.relpath(f, CALIB).split(os.sep)]
    frames = [(f, load_frame(f)) for f in others]
    # ảnh rộng hơn 16:9 (BlueStacks 18:9 -> 21:9, calib/native_bs_*) thu về cao BASE_H nhưng rộng hơn BASE_W: tọa độ
    # khung 16:9 không áp được lên đó (bản Android kiểm riêng các khung này), nên bỏ khỏi cả tử lẫn mẫu
    wide = {f for f, im in frames if im is not None and im.shape[0] == e7bot.BASE_H and im.shape[1] > e7bot.BASE_W}
    others = [f for f in others if f not in wide]
    frames = [(f, im) for f, im in frames if f not in wide]
    checked = [(f, im) for f, im in frames if im is not None and im.shape[:2] == (e7bot.BASE_H, e7bot.BASE_W)]
    wrong = [os.path.relpath(f, CALIB) for f, im in checked if v.is_connection_error(im)]
    results.append(('nhận ra dải "connection error" (cả lúc vừa hiện), không nhầm popup Refresh / Buy hay ảnh khác',
                    v.is_connection_error(error) and v.is_connection_error(fadein) and len(checked) > 50
                    and len(checked) == len(others) and not wrong,
                    f'{len(checked)}/{len(others)} ảnh khác, nhầm: {wrong}'))
    results.append(('vòng xoay chờ server / dải lỗi -> "shop bị phủ tối"; shop bình thường thì không',
                    v.is_shop_covered(loading) and v.is_shop_covered(error) and not v.is_shop_covered(shop)
                    and not v.is_connection_error(loading), ''))
    x, y = e7bot.CONNECTION_TAP
    results.append(('chỗ chạm để kết nối lại nằm trên dải thông báo', e7bot.CONN_EDGES[0] + 10 < y
                    < e7bot.CONN_EDGES[1] - 10 and 0 < x < e7bot.BASE_W, str(e7bot.CONNECTION_TAP)))

    # như 03:00 nhưng game kết nối lại được: vòng xoay lâu hơn thời gian chờ -> dải lỗi -> chạm -> refresh xong
    def recovers(t, taps):
        if not taps:
            return loading if t < 2.5 else error
        return shop
    status, val, secs, taps, logs = run(v, recovers)
    results.append(('vòng xoay lâu hơn thời gian chờ -> vẫn chờ; dải lỗi -> chạm 1 lần -> có kết quả -> chạy tiếp',
                    status == 'ok' and val == 19342 and len(taps) == 1 and taps[0][0] == e7bot.CONNECTION_TAP
                    and secs > 2.5 and logs == [e7bot.t('log_connection_lost'), e7bot.t('log_reconnected')],
                    f'{status} {val} {secs:.1f}s chạm {taps}'))

    # dải lỗi cứ hiện lại -> chạm lại mỗi 3s, tới hạn chót thì dừng với lỗi "mất kết nối"
    real = e7bot.CONNECTION_WAIT
    e7bot.CONNECTION_WAIT = 7.0
    try:
        status, val, secs, taps, logs = run(v, lambda t, n: error)
    finally:
        e7bot.CONNECTION_WAIT = real
    results.append(('không kết nối lại được -> chạm lại cách nhau >= 3s, tới hạn chót -> trạng thái "connection"',
                    status == 'connection' and 6.5 < secs < 8 and len(taps) == 3
                    and all(b[1] - a[1] >= 2.95 for a, b in zip(taps, taps[1:])), f'{status} {secs:.1f}s chạm {taps}'))

    # 30/11: dải đếm ngược 3-2-1 (game tự thử lại, bỏ qua mọi lần chạm) rồi "Tap to retry" (chờ người chạm). Trước đây
    # tool chỉ chạm một lần lúc đang đếm ngược, không nhận ra kiểu "Tap to retry" nên không chạm lại, hết giờ thì dừng.
    countdown, retry = (load(n) for n in ('connection_error_countdown3_960x540.png',
                                          'connection_error_retry_960x540.png'))
    results.append(('nhận ra dải mất kết nối cả lúc đếm ngược lẫn lúc hiện "Tap to retry"',
                    v.is_connection_error(countdown) and v.is_connection_error(retry) and v.is_shop_covered(retry), ''))
    state = {'taps_at_retry': None}

    def retry_needed(t, n):
        if t < 3.0:
            return countdown                    # chạm lúc này game bỏ qua
        if state['taps_at_retry'] is None:
            state['taps_at_retry'] = n
        return retry if n == state['taps_at_retry'] else shop
    real = e7bot.CONNECTION_WAIT
    e7bot.CONNECTION_WAIT = 10.0
    try:
        status, val, secs, taps, logs = run(v, retry_needed)
    finally:
        e7bot.CONNECTION_WAIT = real
    results.append(('đếm ngược rồi "Tap to retry" -> chạm lại khi hiện "Tap to retry" -> có kết quả -> chạy tiếp',
                    status == 'ok' and val == 19342 and len(taps) >= 2 and taps[-1][1] >= 3.0,
                    f'{status} {val} {secs:.1f}s chạm {taps}'))

    # 30/11 03:16: mất kết nối ngay sau khi bấm nút Refresh (trước popup xác nhận): vòng xoay -> đếm ngược -> "Tap to
    # retry". Trước đây tool chờ popup 2 x 3s rồi dừng "bấm Refresh mà popup không hiện". Giờ: chờ, chạm dải lỗi khi hiện
    # "Tap to retry", shop hiện lại thì bấm Refresh lần nữa -> popup -> chạy tiếp. Không tốn gì: chưa bấm Confirm.
    popup = load_frame(os.path.join(CALIB, 'epic_seven_1.0.1053/popup_refresh_960x540.png'))

    def click_run(script, attempts=2):
        bot = e7bot.ShopBot.__new__(e7bot.ShopBot)
        bot._stop = threading.Event()
        bot.vision = v
        bot.diagnostics = False
        clicks, logs = [], []
        t0 = time.time()
        bot.grab = lambda timeout=15.0: script(time.time() - t0, clicks)
        bot.click = lambda bx, by, check=None: clicks.append(((bx, by), round(time.time() - t0, 1)))
        bot.wait_pointer = lambda: False
        bot.log = lambda m, level='info': logs.append(m)
        img = bot.click_until(e7bot.REFRESH_BTN, v.is_refresh_popup, attempts=attempts, timeout=1.0)
        return img, clicks, logs, time.time() - t0

    def after_refresh_click(t, clicks):
        refresh = [c for c in clicks if c[0] == e7bot.REFRESH_BTN]
        retry_taps = [c for c in clicks if c[0] == e7bot.CONNECTION_TAP and c[1] >= 3.5]
        if len(refresh) >= 2:
            return popup                        # bấm lại sau khi kết nối lại: popup hiện bình thường
        if retry_taps:
            return shop                         # đã chạm "Tap to retry": game kết nối lại, quay về shop (không popup)
        if t < 1.5:
            return loading                      # vòng xoay chờ server
        return countdown if t < 3.5 else retry
    real = e7bot.CONNECTION_WAIT
    e7bot.CONNECTION_WAIT = 10.0
    try:
        img, clicks, logs, secs = click_run(after_refresh_click)
    finally:
        e7bot.CONNECTION_WAIT = real
    refresh = [c for c in clicks if c[0] == e7bot.REFRESH_BTN]
    taps = [c for c in clicks if c[0] == e7bot.CONNECTION_TAP]
    results.append(('mất kết nối ngay sau khi bấm Refresh -> chờ, chạm "Tap to retry", bấm Refresh lại -> có popup',
                    img is popup and len(refresh) == 2 and taps and taps[-1][1] >= 3.5
                    and clicks.index(refresh[1]) > clicks.index(taps[-1]) and e7bot.t('log_connection_lost_btn') in logs,
                    f'{secs:.1f}s {clicks}'))
    img, clicks, logs, secs = click_run(lambda t, c: shop, attempts=2)
    results.append(('popup không hiện, shop vẫn bình thường (không bị phủ) -> như cũ: bấm 2 lần rồi báo lỗi, không chờ thêm',
                    img is None and len(clicks) == 2 and secs < 3.5, f'{secs:.1f}s {clicks}'))

    # kết nối lại nhưng refresh không được thực hiện (Skystone giữ nguyên) -> không bấm lại Refresh, báo "mất kết nối"
    status, val, secs, taps, logs = run(v, lambda t, n: shop if n else error, expected=19339, before=19342)
    results.append(('kết nối lại mà Skystone không đổi -> chờ hết giờ rồi báo "connection" (không bấm lại Refresh)',
                    status == 'connection' and val == 19342 and len(taps) == 1, f'{status} {val} {secs:.1f}s'))
    msg = e7bot.t('err_connection', detail='X')
    results.append(('thông báo lỗi nói rõ game mất kết nối (không phải lỗi tool) + chi tiết số trước / sau',
                    'connection' in msg and msg.endswith('X'), msg[:70]))
    return report(results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
