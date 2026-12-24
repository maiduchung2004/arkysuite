"""Chờ kết quả refresh / mua (lỗi 14/11 22:47: Skystone đếm dần 24,447 -> 24,444, dừng ở 24,445 vài khung hình sau khi
danh sách mới đã hiện được hơn 1.5s -> tool báo nhầm "trừ sai"). Số đọc được giả lập theo thời gian."""
import sys
import threading
import time
from unittest.mock import Mock

import numpy as np

from _common import e7bot, report

IMG = np.zeros((e7bot.BASE_H, e7bot.BASE_W, 3), np.uint8)


def run(script, before=24447, cost=3, timeout=4.0):
    """script: [(đến giây thứ, số đọc được)] tính từ lúc bắt đầu chờ (danh sách mới đã hiện, đứng yên)."""
    bot = e7bot.ShopBot.__new__(e7bot.ShopBot)
    bot._stop = threading.Event()
    t0 = time.time()

    def value():
        t = time.time() - t0
        return next((v for until, v in script if t < until), script[-1][1])

    class Vision:
        def is_shop(self, img):
            return True

        def is_shop_covered(self, img):
            return False

        def read_resource(self, img, which, expected=None):
            return value()
    bot.vision = Vision()
    bot.grab = lambda timeout=15.0: (time.sleep(0.017), IMG)[1]
    status, _, val = bot.wait_result(1, before - cost, lambda im: True, timeout=timeout, before=before)
    return status, val, time.time() - t0


def main():
    results = []
    status, val, secs = run([(1.6, 24447), (1.8, 24446), (2.2, 24445), (99, 24444)])
    results.append(('server chậm + đếm dần dừng ở 24,445 -> chờ tới 24,444, không báo lỗi', status == 'ok' and val == 24444,
                    f'{status} {val} {secs:.1f}s'))
    status, val, secs = run([(0.2, 24447), (99, 24444)])
    results.append(('bình thường -> xong ngay khi thấy 24,444', status == 'ok' and secs < 0.8, f'{status} {secs:.1f}s'))
    status, val, secs = run([(0.2, 24447), (99, 24441)])
    results.append(('bị trừ quá (24,441 = trừ 6) -> báo lỗi sau ~1.5s', status == 'mismatch' and val == 24441
                    and secs < 2.5, f'{status} {val} {secs:.1f}s'))
    status, val, secs = run([(99, 24447)], timeout=3.0)
    results.append(('danh sách đã đổi mà số không đổi -> chờ tới hết giờ rồi coi là số sai (không bấm lại)', status == 'mismatch'
                    and val == 24447, f'{status} {val} {secs:.1f}s'))
    status, val, secs = run([(99, 24447)], timeout=1.0)
    results.append(('shop mới ổn định chưa đủ lâu khi hết giờ -> chưa xác nhận được', status == 'timeout', f'{status} {val}'))
    status, val, secs = run([(99, None)])
    results.append(('không đọc được số nào -> unread sau ~2s', status == 'unread' and val is None and secs < 3, f'{status} {secs:.1f}s'))
    status, val, secs = run([(0.2, 24447), (99, 24450)])
    results.append(('số lớn hơn trước (đọc sai) -> báo lỗi', status == 'mismatch', f'{status} {val}'))
    bot = e7bot.ShopBot.__new__(e7bot.ShopBot)
    frames = [IMG.copy() for _ in range(3)]
    bot.grab = Mock(side_effect=frames)
    bot.nap = lambda interval: None
    bot.vision = Mock()
    bot.vision.is_shop.return_value = True
    bot.vision.is_shop_covered.return_value = False
    bot.vision.read_resource.return_value = 24444
    status, img, val = bot.wait_result(1, 24444, lambda im: True, first_frame=IMG)
    reads = bot.vision.read_resource.call_args_list
    results.append(('ảnh popup vừa đóng làm mốc, vẫn cần ba khung mới khớp số Skystone',
                    status == 'ok' and img is frames[-1] and val == 24444 and bot.grab.call_count == 3
                    and len(reads) == 3 and all(call.args[0] is frame for call, frame in zip(reads, frames)),
                    f'{status}, chụp {bot.grab.call_count} lần, đọc {len(reads)} lần'))
    return report(results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
