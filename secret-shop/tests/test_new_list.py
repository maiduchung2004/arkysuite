"""Nhận ra danh sách mới sau refresh (lỗi 15/11: hai danh sách liên tiếp giống nhau nhiều dòng -> so trung bình cả cột
chỉ chênh dưới 5 -> tool tưởng chưa đổi, chờ hết 12 giây rồi báo "không xác nhận được refresh")."""
import os
import sys

import numpy as np

from _common import CALIB, e7bot, load_frame, report


def main():
    v = e7bot.Vision()
    bot = e7bot.ShopBot.__new__(e7bot.ShopBot)
    a = load_frame(os.path.join(CALIB, 'shop_1.png'))
    other = load_frame(os.path.join(CALIB, 'shop_covenant.png'))
    # danh sách "mới" chỉ khác danh sách cũ đúng một dòng (dòng 2 thay icon khác)
    b = a.copy()
    # ô icon dòng 2 (đỉnh y=185: đồng vàng 180 + 5) lấy từ ô icon dòng 1 của ảnh khác (đỉnh y=76: đồng vàng 71 + 5)
    x0, x1, size = e7bot.ICON_X, e7bot.ICON_X + e7bot.ICON_SIZE, e7bot.ICON_SIZE
    b[185:185 + size, x0:x1] = other[76:76 + size, x0:x1]
    whole = float(np.abs(bot._small(a) - bot._small(b)).mean())
    results = [
        ('chỉ đổi 1 dòng: cách cũ (trung bình cả cột) không nhận ra', whole < 5, f'chênh {whole:.2f}'),
        ('chỉ đổi 1 dòng: so từng ô icon -> nhận ra danh sách mới', v.icons_changed(v.row_icons(a), v.row_icons(b)), ''),
        ('cùng một danh sách -> không coi là mới', not v.icons_changed(v.row_icons(a), v.row_icons(a.copy())), ''),
        ('hai danh sách thật khác nhau -> mới', v.icons_changed(v.row_icons(a), v.row_icons(other)), ''),
    ]
    live = sorted(os.listdir(os.path.join(CALIB, 'live_20261114')))
    f1, f2 = (load_frame(os.path.join(CALIB, 'live_20261114', n)) for n in live[:2])
    results.append(('hai khung liền nhau của cùng danh sách (nền có vệt sáng trôi) -> không coi là mới',
                    not v.icons_changed(v.row_icons(f1), v.row_icons(f2)), ''))
    return report(results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
