"""Nhịp / vị trí click ngẫu nhiên: tắt thì bấm đúng điểm, bật thì lệch trong giới hạn và nghỉ trong khoảng đã định."""
import os
import sys
import time

from _common import FakeWindow, e7bot, load_frame, report, temp_logs


def clicks(tap_delay, tap_offset, n, point=(500, 300)):
    temp_logs()
    win = FakeWindow('epic_seven_1.0.1053/shop_top_fp_960x540.png', 'epic_seven_1.0.1053/shop_bottom_960x540.png')
    out = []
    win.click = lambda x, y, hold=e7bot.CLICK_HOLD: out.append((x, y, hold, time.perf_counter()))
    bot = e7bot.ShopBot(win, e7bot.Limits(), {'friendship': True}, log=lambda *a: None,
                        tap_delay=tap_delay, tap_offset=tap_offset)
    starts = []
    for _ in range(n):
        starts.append(time.perf_counter())
        bot.click(*point)
    return out, starts


def main():
    results = []
    out, _ = clicks(False, False, 20)
    results.append(('mặc định tắt -> bấm đúng điểm, giữ chuột cố định',
                    all((x, y, h) == (500, 300, e7bot.CLICK_HOLD) for x, y, h, _ in out), ''))

    # vị trí ngẫu nhiên: đều trong ô 80% x 80% quanh tâm từng nút (BUTTON_BOXES / BUY_ROW_BOX)
    boxes = {'Buy từng dòng': ((e7bot.BUY_BTN_X, 300), (e7bot.BUY_ROW_BOX[0], 300 + e7bot.BUY_ROW_BOX[1])
                               + e7bot.BUY_ROW_BOX[2:])}
    names = {e7bot.REFRESH_BTN: 'Refresh', e7bot.REFRESH_CONFIRM: 'Confirm refresh', e7bot.BUY_CONFIRM: 'Buy (popup)',
             e7bot.BUY_CANCEL: 'Cancel (popup)', e7bot.REFRESH_CANCEL: 'Cancel refresh'}
    boxes.update({names[p]: (p, b) for p, b in e7bot.BUTTON_BOXES.items()})
    for name, (point, (cx, cy, w, h)) in boxes.items():
        out, _ = clicks(False, True, 400, point)
        dx = [(x - cx) / (w * e7bot.TAP_BOX / 2) for x, _, _, _ in out]
        dy = [(y - cy) / (h * e7bot.TAP_BOX / 2) for _, y, _, _ in out]
        inside = max(map(abs, dx + dy)) <= 1
        spread = min(dx) < -0.9 and max(dx) > 0.9 and min(dy) < -0.9 and max(dy) > 0.9
        results.append((f'{name}: click đều trong ô 80% quanh tâm nút ({w * 0.8:.0f} x {h * 0.8:.0f})',
                        inside and spread and len({(round(x), round(y)) for x, y, _, _ in out}) > 100,
                        f'x {min(dx):+.2f}..{max(dx):+.2f}, y {min(dy):+.2f}..{max(dy):+.2f} (đơn vị: nửa ô)'))

        # 4 góc ô bấm nằm trong nút hình viên thuốc (bo tròn bán kính h/2: chặt hơn góc thật của nút)
        hw, hh, r = w / 2, h / 2, h / 2
        corners = [(sx * w * e7bot.TAP_BOX / 2, sy * h * e7bot.TAP_BOX / 2) for sx in (-1, 1) for sy in (-1, 1)]
        ok = all(abs(y) <= hh and (abs(x) <= hw - r or ((abs(x) - (hw - r)) ** 2 + y ** 2) ** 0.5 <= r)
                 for x, y in corners)
        results.append((f'{name}: 4 góc ô bấm nằm trong mép nút đã đo', ok, ''))

    # trên ảnh thật: 4 góc ô bấm của nút Buy từng dòng và nút Buy trong popup đều trên nền xanh lá của nút
    v = e7bot.Vision()
    calib = os.path.join(os.path.dirname(e7bot.ASSETS), 'calib')
    img = load_frame(os.path.join(calib, 'epic_seven_1.0.1053/shop_top_fp_960x540.png'))
    by = v.find_item(img, 'friendship')[0][1]
    pop = load_frame(os.path.join(calib, 'epic_seven_1.0.1053/popup_buy_friendship_960x540.png'))
    for name, im, (cx, cy, w, h) in (
            ('Buy từng dòng', img, (e7bot.BUY_ROW_BOX[0], by + e7bot.BUY_ROW_BOX[1]) + e7bot.BUY_ROW_BOX[2:]),
            ('Buy (popup)', pop, e7bot.BUTTON_BOXES[e7bot.BUY_CONFIRM])):
        corners = [(cx + sx * w * e7bot.TAP_BOX / 2, cy + sy * h * e7bot.TAP_BOX / 2) for sx in (-1, 1)
                   for sy in (-1, 1)]
        # góc sát ô giá / số lượng tối màu: xét điểm sáng nhất quanh góc (±2px) có sắc xanh lá
        green = [any(int(g) - int(r) > 10 for b, g, r in im[int(y) - 2:int(y) + 3, int(x) - 2:int(x) + 3]
                     .reshape(-1, 3)) for x, y in corners]
        results.append((f'{name}: 4 góc ô bấm trên ảnh thật đều thuộc nút xanh', all(green),
                        str([(round(x), round(y)) for x, y in corners])))

    # không bao giờ bấm lên thanh tiêu đề, kể cả dòng sát mép trên
    out, _ = clicks(False, True, 200, (e7bot.BUY_BTN_X, 50))
    results.append(('Buy dòng sát mép trên -> không bấm cao hơn LIST_TOP_Y',
                    min(y for _, y, _, _ in out) >= e7bot.LIST_TOP_Y, ''))

    out, starts = clicks(True, False, 15)
    waits = [c[3] - s for c, s in zip(out, starts)]
    holds = [h for _, _, h, _ in out]
    lo, hi = e7bot.TAP_DELAY
    # mỗi lần bấm còn tốn ~17ms chụp màn hình giả (FakeWindow.capture)
    results.append(('nhịp ngẫu nhiên -> nghỉ trong khoảng 0.10-0.20s trước mỗi click',
                    all(lo <= w <= hi + 0.1 for w in waits) and max(waits) - min(waits) > 0.03,
                    f'{min(waits):.2f}..{max(waits):.2f}s'))
    results.append(('nhịp ngẫu nhiên -> thời gian giữ chuột trong khoảng 0.10-0.20s',
                    all(e7bot.TAP_HOLD[0] <= h <= e7bot.TAP_HOLD[1] for h in holds), ''))
    return report(results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
