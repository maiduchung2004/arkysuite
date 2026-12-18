"""Sau khi mua, chờ danh sách trở lại như trước (17/11, cửa sổ 1024px): vệt sáng trôi trên nền shop lướt qua khe giữa
các icon -> tool so cả cột icon tưởng bị che, chờ hết 2s (16 lần / 333 refresh). Giờ chỉ so từng ô icon vật phẩm.
Ảnh thật: before_buy_light_streak (lúc quyết định mua Friendship) / after_buy_light_streak (sau khi mua, có vệt sáng)."""
import os
import sys
import threading
import time

from _common import CALIB, e7bot, load_frame, report

LIVE = os.path.join(CALIB, 'epic_seven_1.0.1053')


def make_bot(v, frames):
    """frames(t giây kể từ lúc bắt đầu chờ) -> ảnh màn hình."""
    bot = e7bot.ShopBot.__new__(e7bot.ShopBot)
    bot._stop = threading.Event()
    bot.vision = v
    bot.diagnostics = False
    traces = []
    bot.trace = traces.append
    bot.save_debug = lambda img, tag: tag
    t0 = time.time()
    bot.grab = lambda timeout=15.0: frames(time.time() - t0)
    return bot, traces


def main():
    results = []
    v = e7bot.Vision()
    before = load_frame(os.path.join(LIVE, 'shop_top_before_buy_1920x1080.png'))
    after = load_frame(os.path.join(LIVE, 'shop_top_after_buy_1920x1080.png'))
    by = v.find_item(before, 'friendship')[0][1]

    bot, traces = make_bot(v, lambda t: after)
    t0 = time.time()
    bot.wait_restored(before, after, by)
    secs = time.time() - t0
    results.append(('có vệt sáng trên nền sau khi mua -> không coi là bị che, quét tiếp ngay (trước: chờ hết 2s)',
                    secs < 0.3 and not any('not back' in m for m in traces), f'{secs:.2f}s {traces}'))

    # một ô icon (dòng khác dòng vừa mua) bị thông báo che 0.6s -> chờ tới khi hết che rồi mới quét tiếp
    covered = after.copy()
    other = min((y for y in v.row_icons(after) if abs(y + e7bot.COIN_TO_BUY - by) > 60), key=lambda y: abs(y - 200))
    top = other + e7bot.COIN_TO_BUY - e7bot.BUY_BTN_DY
    covered[top:top + e7bot.ICON_SIZE, e7bot.ICON_X:e7bot.ICON_X + e7bot.ICON_SIZE] = (40, 40, 40)
    bot, traces = make_bot(v, lambda t: covered if t < 0.6 else after)
    t0 = time.time()
    bot.wait_restored(before, covered, by)
    secs = time.time() - t0
    results.append(('ô icon dòng khác bị che -> chờ tới khi hết che (~0.6s) rồi mới quét tiếp',
                    0.55 < secs < 1.2 and any('back to normal' in m for m in traces), f'{secs:.2f}s'))

    bot, traces = make_bot(v, lambda t: covered)
    t0 = time.time()
    bot.wait_restored(before, covered, by, timeout=0.5)
    secs = time.time() - t0
    results.append(('bị che mãi -> chờ hết giờ, ghi lại "icons covered=True"',
                    0.5 <= secs < 1.0 and any('icons covered=True' in m for m in traces), f'{secs:.2f}s'))

    # giới hạn chờ mặc định: Steam 1.5 s (đo 322 lần mua: tối đa 1.08 s), giả lập (ADB) giữ 2.0 s
    for adb, limit in ((False, e7bot.POST_BUY_SETTLE), (True, e7bot.POST_BUY_SETTLE_ADB)):
        bot, traces = make_bot(v, lambda t: covered)
        bot.adb, bot._grab_secs = adb, 0.0
        t0 = time.time()
        bot.wait_restored(before, covered, by)
        secs = time.time() - t0
        results.append((f'bị che mãi, {"giả lập" if adb else "Steam"} -> chờ hết {limit:.1f}s rồi quét tiếp',
                        limit <= secs < limit + 0.4 and any(f'not back to normal {limit:.1f}s' in m for m in traces),
                        f'{secs:.2f}s'))
    results.append(('giới hạn chờ sau khi mua: Steam 1.5s, giả lập 2.0s',
                    (e7bot.POST_BUY_SETTLE, e7bot.POST_BUY_SETTLE_ADB) == (1.5, 2.0),
                    f'{e7bot.POST_BUY_SETTLE}/{e7bot.POST_BUY_SETTLE_ADB}'))

    # 19/11, cửa sổ 960px: mua Covenant rồi Friendship ngay trong một lượt quét; lúc chụp ảnh trước khi mua Friendship,
    # icon Covenant còn đang mờ dần sang xám -> sau khi mua Friendship tool tưởng bị che, chờ hết 2s (5 lần / phiên)
    live = os.path.join(CALIB, 'regressions')
    first = load_frame(os.path.join(live, 'before_first_buy.png'))
    before2 = load_frame(os.path.join(live, 'before_second_buy.png'))
    after2 = load_frame(os.path.join(live, 'after_two_buys.png'))
    cov_by = v.find_item(first, 'covenant')[0][1]
    fp_by = v.find_item(before2, 'friendship')[0][1]
    bot, traces = make_bot(v, lambda t: after2)
    t0 = time.time()
    bot.wait_restored(before2, after2, fp_by, [cov_by, fp_by])
    secs = time.time() - t0
    old, old_traces = make_bot(v, lambda t: after2)
    old.wait_restored(before2, after2, fp_by, timeout=0.3)         # cách cũ: chỉ bỏ qua dòng vừa mua
    results.append(('mua 2 món liền nhau -> bỏ qua cả dòng mua trước (icon đang mờ dần), quét tiếp ngay',
                    secs < 0.3 and any('icons covered=True' in m for m in old_traces),
                    f'{secs:.2f}s (cách cũ: {old_traces[-1][:60] if old_traces else ""})'))
    return report(results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
