"""Theo dõi draft World Arena từ cửa sổ game và lưu từng trận vào logs/drafts/. Giao diện (app.py) chạy phần này ở nền.

    python watch.py                     # không cần giao diện: in diễn biến và gợi ý ra console, Ctrl+C để dừng
    python watch.py --video tran.mp4    # chạy thử trên một video quay toàn màn hình game

Mỗi trận là một thư mục: draft.json (pre-ban, 10 pick theo thứ tự, ban sau draft) và ảnh chụp tại mỗi thay đổi.
Chỉ lưu ảnh khi đang ở màn draft.
"""
import argparse
import ctypes
import datetime
import json
import os
import sys
import threading
import time

import cv2

import advisor
import art
import vision
from i18n import t
from tracker import Tracker

OUT = os.path.join(os.environ.get('ARKYSUITE_DATA') or os.path.dirname(os.path.abspath(__file__)), 'logs', 'drafts')
IDLE, ACTIVE = 1.0, 0.25            # giây giữa hai lần đọc khi chưa / đang draft
STAGE_TEXT = {'my_turn': 'your turn', 'opp_turn': "opponent's turn", 'ban': 'final ban', 'ready': 'formation'}
SIDE_TEXT = {'me': 'YOU', 'opp': 'OPP'}


class Recorder:
    """Nhận từng khung hình; báo diễn biến qua `log` và lưu trận.

    `lock` giữ cho giao diện đọc / sửa trận (tracker.draft) không chen vào giữa một lần đọc.
    """

    def __init__(self, out=OUT, log=print, adviser=None):
        self.vision, self.tracker, self.adviser = vision.DraftVision(), Tracker(), adviser
        self.out, self.log = out, log
        self.lock = threading.RLock()
        self.frames = 0
        self._shown = None

    def name(self, code):
        return self.vision.names.get(code, code) if code else '?'

    def feed(self, t, img):
        """Trả về True nếu đang trong một trận draft. Đọc ảnh (15-20 ms) nằm ngoài `lock`: giao diện không phải chờ."""
        with self.lock:
            known = self.tracker.known and {s: list(cards) for s, cards in self.tracker.known.items()}
        reading = self.vision.read(img, known) if img is not None else None
        with self.lock:
            for kind, data in self.tracker.update(t, reading):
                if kind == 'end':
                    self.finish(data)
                elif kind == 'start':
                    data.folder = os.path.join(self.out, datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f')[:-3])
                    os.makedirs(data.folder)
                    self.frames = 0
                    self.log('--- new draft ---')
                else:
                    self._save(img, kind)
                    self._print(kind, data)
            if self.adviser and self.tracker.draft:
                self._advise(self.tracker.draft)
            return self.tracker.draft is not None

    def _advise(self, d):
        """In gợi ý khi nội dung đổi; chỉ cho lượt của mình và lúc ban."""
        if d.stage in ('my_turn', 'ban'):
            v = advisor.view(self.adviser, d)
            if v['kind'] in ('pick', 'ban') and v != self._shown:
                self._shown = v
                self.log('\n'.join('    > ' + x for x in advisor.lines(self.adviser, v)))

    def _save(self, img, kind):
        self.frames += 1
        ok, buf = cv2.imencode('.jpg', img, [cv2.IMWRITE_JPEG_QUALITY, 93])
        if ok:
            buf.tofile(os.path.join(self.tracker.draft.folder, f'{self.frames:02d}_{kind}.jpg'))

    def _print(self, kind, data):
        d = self.tracker.draft
        if kind == 'stage':
            self.log(f'[{STAGE_TEXT[data]}]')
        elif kind == 'pick':
            side, i, hero = data
            self.log(f'  {SIDE_TEXT[side]} pick #{d.pick_no(side, i) or "?"}: {self.name(hero)}')
        elif kind == 'banned':
            side, hero = data
            self.log(f'  {SIDE_TEXT[side]} hero banned: {self.name(hero)}')

    def write(self, d):
        result = d.to_dict()
        result['names'] = {c: self.name(c) for s in ('me', 'opp') for c in result['picks'][s] + result['prebans'][s] if c}
        result['saved_at'] = datetime.datetime.now().isoformat(timespec='seconds')
        with open(os.path.join(d.folder, 'draft.json'), 'w', encoding='utf-8') as f:
            json.dump(result, f, ensure_ascii=False, indent=1)
        return result

    def finish(self, d):
        result = self.write(d)
        pb = result['prebans']
        self.log(f"pre-bans  YOU: {', '.join(map(self.name, pb['me']))} | OPP: {', '.join(map(self.name, pb['opp']))}")
        self.log(f"--- draft {'complete' if result['complete'] else 'INCOMPLETE'}: {d.folder} ---")

    def close(self):
        with self.lock:
            if self.tracker.draft:
                self.finish(self.tracker.draft)
                self.tracker.draft = None


def status_text(code, value):
    """Chữ của một tình trạng (mã như watch_game, thêm 'loading', 'error', 'video', 'ended'): value là cỡ cửa sổ (rộng, cao),
    lỗi, hoặc tên video."""
    if code in ('video', 'ended'):
        return value
    w, h = value if isinstance(value, tuple) else (None, None)
    return t('watch_' + code, w=w, h=h, error=value)


def watch_game(rec, status=None, stop=None):
    """Chạy tới khi `stop` (threading.Event) bật. status(mã, cỡ cửa sổ game hoặc None) được gọi mỗi khi tình trạng cửa sổ
    game đổi."""
    import gamewin
    status, stop = status or (lambda code, value: rec.log(status_text(code, value))), stop or threading.Event()
    game, last = gamewin.GameWindow(), None
    while not stop.is_set():
        img = game.capture() if game.alive() or game.find() else None
        if not game.alive():
            now = 'no_game', None
        elif img is None:
            now = 'hidden', None
        elif vision.DraftVision.canon(img) is None:
            now = 'bad_size', (img.shape[1], img.shape[0])
        else:
            now = 'ok', (img.shape[1], img.shape[0])
        if now != last:
            status(*now)
            last = now
        stop.wait(ACTIVE if rec.feed(time.monotonic(), img) else IDLE)


def watch_video(rec, path, stop=None, speed=None):
    """speed: số lần nhanh hơn thời gian thật; None = nhanh hết mức."""
    stop, cap = stop or threading.Event(), cv2.VideoCapture(path)
    fps = cap.get(cv2.CAP_PROP_FPS)
    step, n, start = max(1, round(fps * ACTIVE)), 0, time.monotonic()
    while not stop.is_set() and cap.grab():
        if n % step == 0:
            if speed:
                stop.wait(max(0, start + n / fps / speed - time.monotonic()))
            rec.feed(n / fps, cap.retrieve()[1])
        n += 1
    cap.release()


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8', line_buffering=True)
    ap = argparse.ArgumentParser()
    ap.add_argument('--video')
    ap.add_argument('--out', default=OUT)
    a = ap.parse_args()
    ctypes.windll.user32.SetProcessDPIAware()
    adviser = None
    if os.path.exists(advisor.MODEL):
        adviser = advisor.Advisor(owned=advisor.read_owned(art.hero_names()))
        print('\n'.join(advisor.lines(adviser, advisor.view(adviser, None))))
    else:
        print('No suggestions: data/model.npz is missing. Run: python stove.py, then python train.py')
    recorder = Recorder(a.out, adviser=adviser)
    try:
        watch_video(recorder, a.video) if a.video else watch_game(recorder)
    except KeyboardInterrupt:
        pass
    finally:
        recorder.close()
