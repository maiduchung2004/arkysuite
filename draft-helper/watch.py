"""Theo dõi draft World Arena từ cửa sổ game và lưu từng trận vào logs/drafts/. Giao diện (app.py) chạy phần này ở nền.

    python watch.py                     # không cần giao diện: in diễn biến và gợi ý ra console, Ctrl+C để dừng
    python watch.py --video tran.mp4    # chạy thử trên một video quay toàn màn hình game

Mỗi trận là một thư mục: draft.json (pre-ban, 10 pick theo thứ tự, ban sau draft) và ảnh chụp tại mỗi thay đổi.
Chỉ lưu ảnh khi đang ở màn draft.
"""
import argparse
import ctypes
import datetime
from itertools import zip_longest
import json
import os
import re
import shutil
import sys
import threading
import time

import cv2
import numpy as np

import advisor
import art
import stove
import vision
from i18n import t
from tracker import Tracker

OUT = os.path.join(stove.DATA, 'logs', 'drafts')
IDLE, ACTIVE = 1.0, 0.25
KEEP_DRAFTS = 30
MAX_DRAFTS_BYTES = 300 << 20
MAX_SHOT_H = 1080
SHOT_QUALITY = 88
REPORT_MAX_W = 1280
REPORT_QUALITY = 80
DRAFT_DIR_RE = re.compile(r'^\d{8}_\d{6}(?:_\d{3})?$')
STAGE_TEXT = {'my_turn': 'your turn', 'opp_turn': "opponent's turn", 'ban': 'final ban', 'ready': 'formation'}
SIDE_TEXT = {'me': 'YOU', 'opp': 'OPP'}


def _folder_size(path):
    total = 0
    for dp, _, fns in os.walk(path):
        for fn in fns:
            try:
                total += os.path.getsize(os.path.join(dp, fn))
            except OSError:
                pass
    return total


def prune_drafts(out=OUT, keep=KEEP_DRAFTS, max_bytes=MAX_DRAFTS_BYTES, active=None):
    """Dọn các thư mục trận draft cũ quá số lượng `keep` hoặc tổng dung lượng `max_bytes`.
    Luôn chừa lại thư mục `active` (trận đang ghi) và không đụng thư mục / file lạ."""
    if not os.path.isdir(out):
        return
    active_abs = os.path.abspath(active) if active else None
    try:
        names = os.listdir(out)
    except OSError:
        return
    dirs = []
    for name in sorted(names, reverse=True):
        if not DRAFT_DIR_RE.fullmatch(name):
            continue
        path = os.path.join(out, name)
        if not os.path.isdir(path):
            continue
        if active_abs and os.path.abspath(path) == active_abs:
            continue
        dirs.append(path)
    kept = used = 0
    for path in dirs:
        size = _folder_size(path)
        if kept < keep and (kept == 0 or used + size <= max_bytes):
            kept += 1
            used += size
        else:
            shutil.rmtree(path, ignore_errors=True)


def write_draft(d, names):
    result = d.to_dict()
    result['names'] = {c: names.get(c, c) for s in ('me', 'opp') for c in result['picks'][s] + result['prebans'][s] if c}
    result['saved_at'] = datetime.datetime.now().isoformat(timespec='seconds')
    with open(os.path.join(d.folder, 'draft.json'), 'w', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=1)
    return result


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
            saved = False
            for kind, data in self.tracker.update(t, reading):
                if kind == 'end':
                    self.finish(data)
                elif kind == 'start':
                    data.folder = os.path.join(self.out, datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f')[:-3])
                    os.makedirs(data.folder)
                    self.frames = 0
                    saved = False
                    prune_drafts(self.out, active=data.folder)
                    self.log('--- new draft ---')
                else:
                    if not saved:
                        self._save(img, kind)
                        saved = True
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
        if img.shape[0] > MAX_SHOT_H:
            w = round(img.shape[1] * MAX_SHOT_H / img.shape[0])
            img = cv2.resize(img, (w, MAX_SHOT_H), interpolation=cv2.INTER_AREA)
        ok, buf = cv2.imencode('.jpg', img, [cv2.IMWRITE_JPEG_QUALITY, SHOT_QUALITY])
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

    def finish(self, d):
        result = write_draft(d, self.vision.names)
        pb = result['prebans']
        self.log(f"pre-bans  YOU: {', '.join(map(self.name, pb['me']))} | OPP: {', '.join(map(self.name, pb['opp']))}")
        self.log(f"--- draft {'complete' if result['complete'] else 'INCOMPLETE'}: {d.folder} ---")
        prune_drafts(self.out)

    def close(self):
        with self.lock:
            if self.tracker.draft:
                self.finish(self.tracker.draft)
                self.tracker.draft = None


def _report_frames(frames):
    """Ảnh đầu, cuối và một lượt pick giữa trận, rồi mới tới các ảnh còn lại."""
    frames.sort(key=lambda item: int(os.path.basename(item[0]).split('_', 1)[0]))
    first = frames.pop(0)
    last = frames.pop() if frames else None
    mid = None
    if frames:
        picks = [f for f in frames if f[0].endswith('_pick.jpg')] or frames
        mid = picks[len(picks) // 2]
        frames.remove(mid)
    return [first, last, mid, *frames]


def prepare_shots(shots):
    """Lần lượt lấy cùng một mốc ở từng trận, từ trận mới nhất. Chỉ nén khi ZIP cần thêm ảnh."""
    groups = {}
    for arc, src in shots:
        folder, _, name = arc.rpartition('/')
        if name.partition('_')[0].isdecimal():
            groups.setdefault(folder, []).append((arc, src))
    matches = [_report_frames(groups[key]) for key in sorted(groups, reverse=True)]
    for group in zip_longest(*matches):
        for item in group:
            if not item:
                continue
            arc, src = item
            try:
                raw = np.fromfile(src, np.uint8)
                img = cv2.imdecode(raw, cv2.IMREAD_COLOR) if raw.size else None
                if img is None:
                    continue
                h, w = img.shape[:2]
                if w > REPORT_MAX_W:
                    size = (REPORT_MAX_W, max(1, round(h * REPORT_MAX_W / w)))
                    img = cv2.resize(img, size, interpolation=cv2.INTER_AREA)
                ok, buf = cv2.imencode('.jpg', img, [cv2.IMWRITE_JPEG_QUALITY, REPORT_QUALITY])
            except (OSError, cv2.error):
                continue
            if ok:
                yield arc, buf.tobytes()


def status_text(code, value):
    """Chữ của một tình trạng (mã như watch_game, thêm 'loading', 'error', 'video', 'ended'): value là cỡ cửa sổ (rộng, cao),
    lỗi, hoặc tên video."""
    if code in ('video', 'ended'):
        return value
    w, h = value if isinstance(value, tuple) else (None, None)
    return t('watch_' + code, w=w, h=h, error=value)


def watch_game(rec, status=None, stop=None, source='steam'):
    """Chạy tới khi `stop` (threading.Event) bật. status(mã, cỡ cửa sổ game hoặc None) được gọi mỗi khi tình trạng cửa sổ
    game đổi."""
    import gamewin
    status, stop = status or (lambda code, value: rec.log(status_text(code, value))), stop or threading.Event()
    game = gamewin.BlueStacksWindow() if source == 'emulator' else gamewin.GameWindow()
    last = None
    try:
        while not stop.is_set():
            img = game.capture() if game.alive() or game.find() else None
            if stop.is_set():
                break
            if source == 'emulator' and img is None:
                now = ('emu_adb_off' if game.problem == 'adb_off_bluestacks' else 'emu_wait'), None
            elif not game.alive():
                now = 'no_game', None
            elif img is None:
                now = 'hidden', None
            elif not vision.DraftVision.fits(img):
                now = 'bad_size', (img.shape[1], img.shape[0])
            else:
                now = 'ok', (img.shape[1], img.shape[0])
            if now != last:
                status(*now)
                last = now
            stop.wait(ACTIVE if rec.feed(time.monotonic(), img) else IDLE)
    finally:
        if source == 'emulator':
            game.close()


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
