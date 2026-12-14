"""Nhiều món mục tiêu trên cùng một màn hình (lỗi 14/11: có cả Covenant và Friendship Points thì chỉ mua Covenant).
Khung hình ghép từ ảnh thật: Covenant dòng 1 + Friendship Points dòng 2. Ngay sau khi mua Covenant, nút Buy của
Friendship có thể tạm trông như đã bán (mờ) hoặc bị thông báo che: tool vẫn phải mua Friendship."""
import os
import sys
import threading
import time

from _common import CALIB, e7bot, load_frame, report

load = lambda name: load_frame(os.path.join(CALIB, name))   # noqa: E731
COV = load('epic_seven_1.0.1053/shop_top_fp_covenant_960x540.png')
COV_SOLD = load('epic_seven_1.0.1053/shop_top_covenant_sold_960x540.png')
FP = load('epic_seven_1.0.1053/shop_top_fp_960x540.png')
BASE = load('epic_seven_1.0.1053/shop_top_after_refresh_1920x1080.png')
X0 = 318                                    # các dòng của danh sách nằm từ x=318 sang phải
# dòng 1 bắt đầu ở y=68 (đồng vàng dòng 1 ở y=71 trên ảnh thu về khung chuẩn), dòng sau cách 109 (đồng vàng y 71 -> 180)


def band(img, row):
    y0 = 68 + 109 * (row - 1)
    return img[y0:y0 + 109, X0:]


def put(dst, row, src):
    y0 = 68 + 109 * (row - 1)
    dst[y0:y0 + 109, X0:] = src


def run(transient=None, fp_sold=False, transient_secs=0.4):
    """transient: None / 'dim' (nút Buy của Friendship trông như đã bán) / 'cover' (thông báo che dòng Friendship)
    trong `transient_secs` giây ngay sau khi mua Covenant. Trả về (các món đã mua, thời gian quét)."""
    state = {'cov': True, 'fp': not fp_sold, 'bought_at': None}

    def frame():
        im = BASE.copy()
        put(im, 1, band(COV, 4) if state['cov'] else band(COV_SOLD, 3))
        fp_band = band(FP, 2).copy()
        if not state['fp']:
            fp_band[30:80, 796 - X0:934 - X0] = band(COV_SOLD, 3)[30:80, 796 - X0:934 - X0]   # nút Buy xám
        put(im, 2, fp_band)
        if state['bought_at'] and time.time() - state['bought_at'] < transient_secs:
            if transient == 'dim':
                im[211:251, 796:934] = COV_SOLD[320:360, 796:934]       # nút Buy x 796-934
            elif transient == 'cover':
                im[179:288, 328:e7bot.BASE_W] = (225, 225, 225)
        return im

    bot = e7bot.ShopBot.__new__(e7bot.ShopBot)
    bot.vision = VISION
    bot.limits, bot.stats = e7bot.Limits(), e7bot.Stats()
    bot.stats.gold = 10 ** 9
    bot.targets = ['covenant', 'mystic', 'friendship']
    bot._stop, bot._log, bot._logfile = threading.Event(), (lambda *a: None), None
    bot.baseline = lambda which, img=None: 10 ** 9
    bot.grab = lambda timeout=15.0: (time.sleep(0.017), frame())[1]
    bot.save_debug = lambda img, tag: 'x.png'
    bought = []

    def buy(key, by, score):
        bought.append((key, by))
        state['cov' if key == 'covenant' else 'fp'] = False
        state['bought_at'] = time.time()
        return frame()
    bot.buy = buy
    start = time.time()
    bot.scan_and_buy(frame())
    return bought, time.time() - start


def main():
    global VISION
    VISION = e7bot.Vision()
    results = []
    both = [('covenant', 122), ('friendship', 231)]     # nút Buy dòng 1 / 2: đồng vàng 71 / 180 + COIN_TO_BUY
    bought, secs = run()
    results.append(('Covenant + Friendship cùng màn hình -> mua cả hai, không chờ thêm', bought == both and secs < 0.3,
                    f'{bought} {secs:.2f}s'))
    bought, secs = run('dim')
    results.append(('sau khi mua Covenant, nút Buy của Friendship mờ 0.4s -> vẫn mua Friendship', bought == both,
                    f'{bought} {secs:.2f}s'))
    bought, secs = run('cover')
    results.append(('sau khi mua Covenant, thông báo che dòng Friendship 0.4s -> vẫn mua Friendship', bought == both,
                    f'{bought} {secs:.2f}s'))
    bought, secs = run('dim', transient_secs=1.5)
    results.append(('nút mờ 1.5s (lâu hơn bình thường) -> vẫn mua Friendship', bought == both, f'{bought} {secs:.2f}s'))
    bought, secs = run(fp_sold=True)
    results.append(('Friendship đã bán từ trước -> chỉ mua Covenant, xem lại tối đa ~0.5s',
                    bought == both[:1] and secs < 1.0, f'{bought} {secs:.2f}s'))
    return report(results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
