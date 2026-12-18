"""Ghi hình (Recorder, nút Record / arb.py --record) trên cửa sổ game giả: phải lưu ảnh "màn hình đổi" và ảnh ngay trước
cú bấm chuột trái (kèm dòng trong clicks.csv). Dữ liệu tạm, chuột giả, không đụng tới game.

python tests/test_recorder.py
"""
import csv
import os
import sys

import _common  # noqa: F401  (trước arb: dữ liệu tạm, không tìm cửa sổ game, chặn adb thật)
import arb
import numpy as np
from _common import TMP, report

SCREEN_A = np.zeros((540, 960, 3), np.uint8)
SCREEN_B = np.full((540, 960, 3), 200, np.uint8)
CAPTURES = 12               # ~2.4 s với Recorder.EVERY = 0.2 s
CLICK_AT = 2                # chuột trái giữ trong lúc khung thứ 2 là khung mới nhất


class FakeWindow:
    def __init__(self):
        self.captures = 0
        self.rec = None

    def alive(self):
        return True

    def cursor_on_game(self):
        return 480, 270

    def to_base(self, x, y):
        return x // 2, y // 2

    def capture(self):
        self.captures += 1
        if self.captures >= CAPTURES:
            self.rec.stop()
        return (SCREEN_A if self.captures <= 3 else SCREEN_B).copy()


class FakeMouse:
    """Thay win32api trong arb: chuột trái chỉ được giữ khi khung CLICK_AT là khung mới nhất."""

    def __init__(self, win):
        self.win = win

    def GetAsyncKeyState(self, key):
        return 0x8000 if key == 0x01 and self.win.captures == CLICK_AT else 0


def main():
    win = FakeWindow()
    arb.CALIB = os.path.join(TMP, 'calib')
    arb.Recorder.STOP_FLAG = os.path.join(TMP, 'stop_record.flag')
    arb.Recorder.MAX_MINUTES = 0.25      # vòng lặp không chụp (lỗi cũ) thì tự dừng sau 15 s thay vì 30 phút
    arb.win32api = FakeMouse(win)
    logs = []
    rec = arb.Recorder(win, on_log=lambda m, level: logs.append(m))
    win.rec = rec
    rec._run()
    files = sorted(os.listdir(rec.folder))
    screens = [f for f in files if f.endswith('_screen.png')]
    clicks = [f for f in files if '_click_' in f]
    with open(os.path.join(rec.folder, 'clicks.csv'), encoding='utf-8') as f:
        rows = list(csv.reader(f))
    return report([
        ('Recorder chụp trong vòng lặp', win.captures >= CAPTURES, f'{win.captures} lần chụp'),
        ('lưu ảnh màn hình đổi (khung đầu + khi đổi màn)', len(screens) == 2, str(screens)),
        ('lưu ảnh trước cú bấm, tên có toạ độ khung chuẩn',
         len(clicks) == 1 and clicks[0].endswith('_click_240_135.png'), str(clicks)),
        ('clicks.csv có tiêu đề + 1 dòng', len(rows) == 2 and rows[1][1:3] == ['240', '135'] and rows[1][3] in clicks,
         str(rows)),
        ('đếm đúng số ảnh đã lưu', rec.saved == len(screens) + len(clicks), f'saved={rec.saved}'),
    ])


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
