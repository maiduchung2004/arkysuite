"""Nhiều món mục tiêu trên cùng một màn hình (lỗi 14/11: có cả Covenant và Friendship Points thì chỉ mua Covenant).
Khung hình ghép từ ảnh thật: Covenant dòng 1 + Friendship Points dòng 2. Ngay sau khi mua Covenant, nút Buy của
Friendship có thể tạm trông như đã bán (mờ) hoặc bị thông báo che: tool vẫn phải mua Friendship."""
import os
import sys
import threading
import time

from _common import CALIB, e7bot, report

load = lambda name: e7bot.imread(os.path.join(CALIB, name))   # noqa: E731
COV, COV_SOLD, FP = load('shop_covenant.png'), load('shop_covenant_sold.png'), load('shop_friendship.png')
X0 = 320                                    # các dòng của danh sách nằm từ x=320 sang phải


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
        im = COV.copy()
        put(im, 1, band(COV if state['cov'] else COV_SOLD, 1))
        fp_band = band(FP, 1).copy()
        if not state['fp']:
            fp_band[30:80, 801 - X0:939 - X0] = band(COV_SOLD, 1)[30:80, 801 - X0:939 - X0]   # nút Buy xám
        put(im, 2, fp_band)
        if state['bought_at'] and time.time() - state['bought_at'] < transient_secs:
            if transient == 'dim':
                im[212:252, 801:939] = COV_SOLD[103:143, 801:939]
            elif transient == 'cover':
                im[180:290, 330:960] = (225, 225, 225)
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
    both = [('covenant', 123), ('friendship', 232)]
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
