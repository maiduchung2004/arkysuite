"""Dùng chung cho các test: đường dẫn tool, cửa sổ game giả lập bằng ảnh trong calib/."""
import os
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CALIB = os.path.join(ROOT, 'calib')
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import e7bot  # noqa: E402


class Done(Exception):
    """Dừng bot ngay khi nó bấm chuột (test chỉ cần biết bot định bấm vào đâu)."""


class FakeWindow:
    """Cửa sổ game giả: cuộn lên -> ảnh 'top', cuộn xuống -> ảnh 'bottom'. Không đụng tới game thật."""

    def __init__(self, top, bottom, start='bottom'):
        self.frames = {'top': e7bot.imread(os.path.join(CALIB, top)),
                       'bottom': e7bot.imread(os.path.join(CALIB, bottom))}
        self.pos = start
        self.clicks = []

    def alive(self):
        return True

    def minimized(self):
        return False

    def offscreen(self):
        return False

    def content_width(self):
        return e7bot.BASE_W

    def capture(self):
        time.sleep(0.017)               # PrintWindow thật mất ~17 ms
        return self.frames[self.pos].copy()

    def wheel(self, x, y, notches):
        self.pos = 'top' if notches > 0 else 'bottom'

    def drag(self, *args):
        pass

    def click(self, x, y, hold=e7bot.CLICK_HOLD):
        self.clicks.append((x, y))
        raise Done()


def temp_logs():
    """Cho bot ghi logs/history vào thư mục tạm thay vì logs/ thật."""
    e7bot.LOGS = tempfile.mkdtemp()
    return e7bot.LOGS


def report(results):
    """results: [(tên, đạt?, chi tiết)] -> in ra, trả về True nếu tất cả đạt."""
    for name, ok, detail in results:
        print(f'  {"PASS" if ok else "FAIL"}  {name}' + (f'  ({detail})' if detail else ''))
    return all(ok for _, ok, _ in results)
