"""Chuột thật trên cửa sổ game: đang di chuyển thì tạm dừng, đứng yên / rời đi thì tiếp tục, di chuyển mãi thì dừng."""
import sys
import time

from _common import Done, FakeWindow, e7bot, load_frame, report, temp_logs


def make_bot(cursor):
    """cursor(t) -> vị trí chuột trên game (hoặc None) tại giây thứ t kể từ khi tạo bot."""
    temp_logs()
    win = FakeWindow('epic_seven_1.0.1053/shop_top_fp_960x540.png', 'epic_seven_1.0.1053/shop_bottom_960x540.png')
    t0 = time.time()
    win.cursor_on_game = lambda: cursor(time.time() - t0)
    logs, states = [], []
    bot = e7bot.ShopBot(win, e7bot.Limits(), {'friendship': True}, log=lambda m, level='info': logs.append(level),
                        on_stats=lambda s: states.append(s.status))
    return bot, win, logs, states


def click_time(bot):
    start = time.time()
    try:
        bot.click(100, 100)
    except Done:
        pass
    return time.time() - start


def main():
    results = []
    bot, win, logs, _ = make_bot(lambda t: None)
    took = click_time(bot)
    results.append(('chuột ở ngoài game -> bấm ngay', took < 0.2 and win.clicks, f'{took:.2f}s'))

    bot, win, logs, _ = make_bot(lambda t: (500, 400))
    took = click_time(bot)
    results.append(('chuột nằm yên trên game từ đầu -> bấm ngay', took < 0.2 and 'warn' not in logs, f'{took:.2f}s'))

    # di chuyển 0.6s (mỗi 50ms một chỗ) rồi đứng yên -> bấm sau khi đứng yên đủ POINTER_STILL giây
    bot, win, logs, states = make_bot(lambda t: (500 + int(min(t, 0.6) * 1000) // 50, 400))
    bot.watch_pointer()
    time.sleep(0.1)
    took = click_time(bot)
    want = 0.5 + e7bot.POINTER_STILL
    results.append(('chuột đang di chuyển -> chờ tới khi đứng yên 1s rồi mới bấm',
                    want - 0.2 < took < want + 0.5 and win.clicks and 'warn' in logs, f'{took:.2f}s (cần ~{want:.1f}s)'))
    results.append(('trạng thái "tạm dừng" được báo rồi xoá', 'pointer' in states and states[-1] is None, str(states)))

    # di chuyển rồi rời khỏi game -> tiếp tục ngay khi rời đi
    bot, win, logs, _ = make_bot(lambda t: (500 + int(t * 1000) // 50, 400) if t < 0.5 else None)
    bot.watch_pointer()
    time.sleep(0.1)
    took = click_time(bot)
    results.append(('chuột rời khỏi game -> tiếp tục ngay', 0.2 < took < 0.8 and win.clicks, f'{took:.2f}s'))

    # di chuyển liên tục -> dừng vì lỗi sau POINTER_TIMEOUT giây (rút ngắn cho test)
    old = e7bot.POINTER_TIMEOUT
    e7bot.POINTER_TIMEOUT = 1.0
    try:
        bot, win, logs, _ = make_bot(lambda t: (500 + int(t * 1000) // 50, 400))
        bot.watch_pointer()
        time.sleep(0.1)
        try:
            bot.click(100, 100)
            error = None
        except e7bot.BotError as e:
            error = str(e)
        results.append(('di chuyển liên tục -> dừng, không bấm', error is not None and not win.clicks, error))
    finally:
        e7bot.POINTER_TIMEOUT = old

    # bấm Dừng trong lúc đang chờ -> dừng theo yêu cầu (không phải lỗi)
    bot, win, logs, _ = make_bot(lambda t: (500 + int(t * 1000) // 50, 400))
    bot.watch_pointer()
    time.sleep(0.1)
    bot.stop()
    try:
        bot.click(100, 100)
        kind = 'bấm'
    except e7bot.StopRequested:
        kind = 'StopRequested'
    except Exception as e:
        kind = repr(e)
    results.append(('bấm Dừng khi đang chờ chuột -> dừng theo yêu cầu', kind == 'StopRequested', kind))

    # đang chờ chuột thì người dùng đóng popup mua -> không bấm Confirm vào màn hình khác
    bot, win, logs, _ = make_bot(lambda t: (500 + int(min(t, 0.4) * 1000) // 50, 400))
    win.frames['popup'] = load_frame(f'{e7bot.ROOT}/calib/epic_seven_1.0.1053/popup_buy_friendship_960x540.png')
    win.pos = 'popup'
    bot.watch_pointer()
    time.sleep(0.1)
    real_watch = bot.watch_pointer

    def watch_and_close():          # 0.3s sau khi bắt đầu chờ: popup bị đóng, về danh sách shop
        real_watch()
        if time.time() - start > 0.3:
            win.pos = 'top'
    bot.watch_pointer = watch_and_close
    start = time.time()
    try:
        bot.close_popup(e7bot.BUY_CONFIRM, bot.vision.is_buy_popup)
        outcome = 'bấm'
    except e7bot.BotError as e:
        outcome = str(e)
    results.append(('popup bị đóng trong lúc chờ chuột -> dừng, không bấm Confirm',
                    not win.clicks and outcome != 'bấm', outcome[:70]))

    # game bị thu nhỏ trong lúc chờ chuột -> tự mở lại rồi mới bấm (không báo lỗi)
    bot, win, logs, _ = make_bot(lambda t: (500 + int(min(t, 0.4) * 1000) // 50, 400))
    state = {'min': False, 'restored': 0}
    win.minimized = lambda: state['min']
    real_capture = win.capture
    win.capture = lambda: None if state['min'] else real_capture()
    win.restore_no_focus = lambda: state.update(min=False, restored=state['restored'] + 1)
    bot.watch_pointer()
    time.sleep(0.1)
    real_watch2 = bot.watch_pointer

    def watch_and_minimize():
        real_watch2()
        if not state['restored'] and time.time() - start > 0.3:
            state['min'] = True
    bot.watch_pointer = watch_and_minimize
    start = time.time()
    try:
        bot.click(100, 100)
        outcome = 'không bấm'
    except Done:
        outcome = 'bấm'
    except e7bot.BotError as e:
        outcome = str(e)
    results.append(('game bị thu nhỏ trong lúc chờ chuột -> tự mở lại rồi bấm', outcome == 'bấm'
                    and state['restored'] == 1, f'{outcome}, mở lại {state["restored"]} lần'))

    # bấm Dừng khi bot đang chờ cửa sổ game bị thu nhỏ -> dừng theo yêu cầu, không phải lỗi
    temp_logs()
    win = FakeWindow('epic_seven_1.0.1053/shop_top_fp_960x540.png', 'epic_seven_1.0.1053/shop_bottom_960x540.png')
    win.minimized = lambda: True
    win.capture = lambda: None
    out = {}
    bot = e7bot.ShopBot(win, e7bot.Limits(), {'friendship': True}, auto_restore=False, log=lambda *a: None,
                        on_finish=lambda r: out.setdefault('reason', r))
    bot.start()
    time.sleep(0.8)
    bot.stop()
    bot.thread.join(5)
    results.append(('bấm Dừng khi đang chờ game bị thu nhỏ -> dừng theo yêu cầu, không phải lỗi',
                    not bot.failed and out.get('reason') == e7bot.t('stop_user'), str(out.get('reason'))))
    return report(results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
