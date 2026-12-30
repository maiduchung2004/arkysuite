import glob
import os
import platform
import re
import sys
import time
from datetime import datetime, timedelta

import report
import run_log

LOG_NAME = re.compile(r'run_(\d{8}_\d{6})\.log')
PICTURE_TIME = re.compile(r'(\d{8}_\d{6})(?!\d)')
END_CODE = re.compile(r'end: result=\S+ code=([A-Za-z0-9_.-]{1,60}) ')
END_RESULT = re.compile(r'end: result=(\S+)')
END_BYTES = 8000
LOG_KEEP_RUNS = 20
STOP_PICTURES_KEEP = 20
ID_FORMAT, HISTORY_FORMAT = '%Y%m%d_%H%M%S', '%Y-%m-%d %H:%M:%S'
FIELD_SEPARATOR = ' | '
APP_FIELD = 'Arkysuite '
LINE_START = re.compile(r'\d\d:\d\d:\d\d\.\d{3} \[INFO\] ')
NEWEST_RUNS = 3
ERROR_DAYS = 7
START_GAP = timedelta(seconds=60)
PICTURE_DELAY = timedelta(seconds=90)
MAX_PICTURES, MAX_PICTURE_BYTES = 12, 3_000_000
SMALL_JPEG = 400_000
SEND_WIDTH = 1920


class Run:
    def __init__(self, started, log=None, reason='', failed=False, seconds=None):
        self.started, self.log, self.reason, self.failed, self.seconds = started, log, reason, failed, seconds

    @property
    def id(self):
        return LOG_NAME.fullmatch(os.path.basename(self.log)).group(1) if self.log else f'{self.started:{ID_FORMAT}}'

    @property
    def ended(self):
        if self.seconds is None and self.log:
            try:
                return max(self.started, datetime.fromtimestamp(os.path.getmtime(self.log)))
            except OSError:
                pass
        return self.started + timedelta(seconds=self.seconds or 0)

    def header(self):
        """{label: value} from the first log line; {} if the log is gone or has no such line. Logs written before
        25/12/2026 have the line without time, level and build."""
        try:
            with open(self.log or '', encoding='utf-8') as f:
                fields = LINE_START.sub('', f.readline(8000), count=1).rstrip('\n').split(FIELD_SEPARATOR)
        except (OSError, UnicodeDecodeError):
            return {}
        if not fields[0].startswith(APP_FIELD):
            return {}
        version, _, build = fields[0][len(APP_FIELD):].partition(' (')
        return dict([('Version', version), ('Build', build.rstrip(')'))] + [f.split(': ', 1) for f in fields[1:] if ': ' in f])

    def end_code(self):
        """'' without an end line (the process died, or an older log) and for a run that ended without a code."""
        try:
            with open(self.log or '', 'rb') as f:
                f.seek(max(0, os.path.getsize(self.log) - END_BYTES))
                found = END_CODE.findall(f.read().decode('utf-8', 'replace'))
        except OSError:
            return ''
        return found[-1] if found and found[-1] != '-' else ''


def utc_offset():
    zone = time.strftime('%z')
    return f'UTC{zone[:3]}:{zone[3:]}'


def _log_is_failed(path):
    """Logs without an end line (process died mid-run) count as failed so they stay in the failure bucket."""
    try:
        with open(path, 'rb') as f:
            f.seek(max(0, os.path.getsize(path) - END_BYTES))
            found = END_RESULT.findall(f.read().decode('utf-8', 'replace'))
    except OSError:
        return True
    return True if not found else found[-1] == 'failed'


def prune_logs(logs, keep=LOG_KEEP_RUNS, keep_pictures=STOP_PICTURES_KEEP, active=None):
    """Keep the newest `keep` failed and `keep` non-failed run_*.log files separately, plus `keep_pictures`
    newest timestamped stop PNG pairs (<stem>.png + <stem>_raw.png) directly in `logs`."""
    if not logs or not os.path.isdir(logs):
        return
    active_norm = os.path.normcase(os.path.abspath(active)) if active else None
    try:
        entries = os.listdir(logs)
    except OSError:
        return
    log_names = sorted((name for name in entries if LOG_NAME.fullmatch(name)), reverse=True)
    kept = {True: 0, False: 0}
    for name in log_names:
        path = os.path.join(logs, name)
        is_active = active_norm is not None and os.path.normcase(os.path.abspath(path)) == active_norm
        failed = False if is_active else _log_is_failed(path)
        kept[failed] += 1
        if not is_active and kept[failed] > keep:
            try:
                os.remove(path)
            except OSError:
                pass
    groups = {}
    for name in entries:
        if not name.lower().endswith('.png'):
            continue
        match = PICTURE_TIME.search(name)
        if not match:
            continue
        stem = name[:-4]
        base = stem[:-4] if stem.endswith('_raw') else stem
        key = (match.group(1), base)
        groups.setdefault(key, []).append(os.path.join(logs, name))
    for key in sorted(groups, reverse=True)[keep_pictures:]:
        for path in groups[key]:
            try:
                os.remove(path)
            except OSError:
                pass


def start_log(path, version, tool, game, language, settings):
    build = 'exe' if getattr(sys, 'frozen', False) else 'source'
    fields = [f'{APP_FIELD}{version} ({build})', f'Tool: {tool}', f'Device: Windows {platform.version()}', f'Game: {game}',
              f'Time zone: {utc_offset()}', f'Language: {language}', f'Settings: {settings}']
    try:
        folder = os.path.dirname(path) or '.'
        os.makedirs(folder, exist_ok=True)
        with open(path, 'a', encoding='utf-8') as f:
            f.write(run_log.line(FIELD_SEPARATOR.join(fields)))
        prune_logs(folder, active=path)
    except OSError:
        pass


def _time(value, *formats):
    for pattern in formats:
        try:
            return datetime.strptime(value, pattern)
        except (TypeError, ValueError):
            pass
    return None


def _seconds(minutes):
    try:
        return round(float(minutes) * 60)
    except (TypeError, ValueError):
        return None


def table_rows(rows):
    return [(r.get('started'), r.get('minutes'), r.get('result'), r.get('outcome') == 'failed') for r in rows]


def all_runs(logs, history, running=False):
    """Returns runs newest first. `history` (any order): [(start, minutes, stop reason, stopped by error?)]."""
    try:
        found = {m.group(1): os.path.join(logs, m.group(0)) for m in map(LOG_NAME.fullmatch, os.listdir(logs)) if m}
    except OSError:
        found = {}
    files = {when: path for run_id, path in found.items() if (when := _time(run_id, ID_FORMAT))}
    runs = []
    for started, minutes, reason, failed in history:
        when = _time(started, HISTORY_FORMAT, HISTORY_FORMAT[:-3])
        if when is None:
            continue
        near = max((t for t in files if when - START_GAP <= t <= when + timedelta(seconds=2)), default=None)
        runs.append(Run(when, files.pop(near, None), str(reason or ''), bool(failed), _seconds(minutes)))
    for when, path in files.items():
        now_running = running and when == max(files)
        runs.append(Run(when, path, 'still running' if now_running else 'no result recorded'))
    return sorted(runs, key=lambda run: run.started, reverse=True)


def reported(runs, now=None, selected=None):
    if selected:
        chosen = next((run for run in runs if run.id == selected), None)
        if chosen is not None:
            return chosen
    oldest = (now or datetime.now()) - timedelta(days=ERROR_DAYS)
    return next((run for run in runs if run.failed and run.ended >= oldest), runs[0] if runs else None)


def sent(runs, now=None, selected=None):
    picked, target = runs[:NEWEST_RUNS], reported(runs, now, selected=selected)
    return picked + [target] if target and target not in picked else picked


def _short_reason(text, limit=42):
    text = ' '.join(str(text or '').split())
    return text if len(text) <= limit else text[:limit - 1].rstrip() + '…'


def short_duration(seconds, lang='en'):
    secs = max(0, int(round(seconds)))
    if secs >= 3600:
        return f'{secs // 3600}h {(secs % 3600) // 60}{"p" if lang == "vi" else "m"}'
    if secs >= 60:
        return f'{secs // 60}{"p" if lang == "vi" else "m"} {secs % 60}s'
    return f'{secs}s'


def run_choices(runs, lang='en', limit=20, include_id=None):
    """Returns ([(run_id, label), ...], default_id) newest first. Appends include_id if it is older than limit."""
    default_id = reported(runs).id if runs else None
    chosen = list(runs[:limit])
    if include_id and not any(run.id == include_id for run in chosen):
        extra = next((run for run in runs if run.id == include_id), None)
        if extra is not None:
            chosen.append(extra)
    names = {
        'still running': 'Đang chạy' if lang == 'vi' else 'Still running',
        'no result recorded': 'Chưa ghi kết quả' if lang == 'vi' else 'No result recorded',
    }
    items = []
    for run in chosen:
        reason = names.get(run.reason, run.reason) or names['no result recorded']
        if run.seconds is not None:
            label = f'{run.started:%d/%m %H:%M} · {short_duration(run.seconds, lang)} · {_short_reason(reason, 28)}'
        else:
            label = f'{run.started:%d/%m %H:%M} · {_short_reason(reason, 34)}'
        items.append((run.id, label))
    return items, default_id


def find_run_id(runs, started_text):
    """Matches a History row's start time or run filename stem to a Run.id, or None."""
    if not started_text:
        return None
    raw = str(started_text).strip()
    if raw.startswith('run_'):
        raw = raw[4:]
    for run in runs:
        if run.id == raw:
            return run.id
    when = _time(raw, HISTORY_FORMAT, HISTORY_FORMAT[:-3])
    if when is None:
        return None
    exact = next((run for run in runs if run.started == when), None)
    if exact is not None:
        return exact.id
    if len(raw) <= 16:
        minute = next((run for run in runs if run.started.replace(second=0, microsecond=0) == when), None)
        if minute is not None:
            return minute.id
    return None


def stop_lines(runs, version, now=None, selected=None):
    run = reported(runs, now, selected=selected)
    if run is None:
        return [('Stop', 'no run yet')]
    after = '' if run.seconds is None else f' · after {run.seconds} s'
    lines = [('Stop', f'{run.reason} · run {run.started:{HISTORY_FORMAT}} ({utc_offset()}){after}')]
    code = run.end_code()
    if code:
        lines.append(('Stop code', code))
    if run is not runs[0]:
        lines.append(('Newest run', f'{runs[0].started:{HISTORY_FORMAT}} · {runs[0].reason}'))
    header = run.header()
    if header.get('Version', version) != version:
        lines.append(('Version in that run', header['Version']))
    lines += [(f'{label} in that run', header[label]) for label in ('Game', 'Settings') if label in header]
    if run.log is None:
        lines.append(('Log', 'missing'))
    return lines


def log_files(logs, runs, now=None, selected=None):
    """Returns [(name in zip, path)]."""
    paths = [run.log for run in reversed(sent(runs, now, selected=selected)) if run.log]
    paths += glob.glob(os.path.join(logs, 'history*.csv')) + [os.path.join(logs, 'app_error.log')]
    return [('logs/' + os.path.basename(path), path) for path in paths if os.path.isfile(path)]


def _last_screenshot(logs, run):
    shots = []
    for path in glob.glob(os.path.join(logs, '*.png')):
        stamp = PICTURE_TIME.search(os.path.basename(path))
        when = stamp and _time(stamp.group(1), ID_FORMAT)
        if when and run.started - timedelta(seconds=1) <= when <= run.ended + PICTURE_DELAY:
            shots.append((when, path.endswith('_raw.png'), path))
    return [path for _, _, path in sorted(shots, reverse=True)[:1]]


def _frames(logs, run):
    return sorted(glob.glob(os.path.join(logs, 'diag', f'*_{run.id}', '*.jpg')), reverse=True)


def _picture_paths(logs, runs, now, selected=None):
    target = reported(runs, now, selected=selected)
    if target is None:
        return []
    own = _last_screenshot(logs, target) + _frames(logs, target)
    if selected and target.id == selected:
        return list(dict.fromkeys(own[:MAX_PICTURES]))
    others = [(_last_screenshot(logs, run) + _frames(logs, run))[:1] for run in sent(runs, now)
              if run is not target and run.failed]
    others = [path for paths in others for path in paths]
    return list(dict.fromkeys(own[:MAX_PICTURES - len(others)] + others))


def _jpeg(path):
    import cv2
    import numpy as np
    try:
        data = np.fromfile(path, np.uint8)
    except OSError:
        return None
    if path.endswith('.jpg') and 0 < data.size <= SMALL_JPEG:
        return data.tobytes()
    image = cv2.imdecode(data, cv2.IMREAD_COLOR) if data.size else None
    if image is None:
        return None
    ok, small = cv2.imencode('.jpg', fitted(image, SEND_WIDTH, image.shape[0]), [cv2.IMWRITE_JPEG_QUALITY, 85])
    return small.tobytes() if ok else None


def fitted(image, max_w, max_h):
    import cv2
    h, w = image.shape[:2]
    part = min(1, max_w / w, max_h / h)
    if part == 1:
        return image
    return cv2.resize(image, (max(1, int(w * part)), max(1, int(h * part))), interpolation=cv2.INTER_AREA)


def as_png(data, max_w, max_h):
    import cv2
    import numpy as np
    image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    return cv2.imencode('.png', fitted(image, max_w, max_h), [cv2.IMWRITE_PNG_COMPRESSION, 1])[1].tobytes()


def pictures(logs, runs, now=None, selected=None):
    """The stop picture of the reported run comes first."""
    shots, used = [], 0
    for path in _picture_paths(logs, runs, now, selected=selected):
        data = _jpeg(path)
        if data is None or used + len(data) > MAX_PICTURE_BYTES:
            continue
        used += len(data)
        name = os.path.splitext(os.path.relpath(path, logs).replace(os.sep, '/'))[0]
        shots.append(report.Shot(name, '', f'pictures/{name}.jpg', data, as_png))
    return shots
