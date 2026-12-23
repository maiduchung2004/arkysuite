"""Ghi lại ô nào của trận draft tool đọc chưa chắc (hoặc bị sửa tay), và ảnh đã lưu nào có ô đó.

Collector chạy trong Recorder, dưới `lock` của nó, và ghi doubts.json vào thư mục của trận khi trận kết thúc. Ngoài ra chỉ luồng
giao diện đổi file này (cả khi người dùng bỏ một ảnh giữa trận). Ô được viết như trong draft.json: 'pick.opp.2',
'preban.me.0', 'banned.me', 'first_pick'; thêm 'rank' và 'rule'.
"""
import base64
import json
import os
import re
from collections import defaultdict, namedtuple

import cv2
import numpy as np

import vision
from tracker import GUARD, PICK_NO, SIDES

SETTLED_READS = 8
WEAK_SCORE, WEAK_GAP = 0.87, 0.15
CONFLICT_READS = 8
PREBAN_WAIT = 3.0
BAN_SETTLE = 1.0
READY_WAIT = 4.0
MAX_PER_MATCH, MAX_PER_OFFER = 3, 6
SAME_LOOK, SAME_RANK = 0.92, 0.90
LOOK_SIZE, KEPT_LOOKS = 16, 200
SEND_MAX_W, SEND_QUALITY = 1280, 80

TURNS = ('my_turn', 'opp_turn')
LAST_CARD = 4
REASONS = ('corrected', 'replaced', 'unread', 'weak', 'conflict', 'rank', 'rule', 'first')
STATES = ('new', 'offered', 'sent', 'removed', 'hidden')
FILE_NAME = 'doubts.json'
DRAFT_DIR_RE = re.compile(r'^\d{8}_\d{6}(?:_\d{3})?$')
PICTURE_RE = re.compile(r'^\d+_\w+\.jpg$')
PICK_CELLS = tuple(('pick', side, i) for side in SIDES for i in range(5))
PREBAN_CELLS = tuple(('preban', side, i) for side in SIDES for i in range(2))
BANNED_CELLS = tuple(('banned', side) for side in SIDES)

Picture = namedtuple('Picture', 'folder file state marks')


def cell_name(cell):
    return cell if isinstance(cell, str) else '.'.join(map(str, cell))


def corrected_cell(key):
    """Ô mà Draft.correct(key, ...) sửa."""
    return ('banned', key[1]) if key[0] == 'not_banned' else key


def _load_picture(path):
    try:
        return cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_COLOR)
    except (OSError, cv2.error):
        return None


def _small(area):
    gray = cv2.cvtColor(area, cv2.COLOR_BGR2GRAY)
    return cv2.resize(gray, (LOOK_SIZE, LOOK_SIZE), interpolation=cv2.INTER_AREA)


def hero_look(canon, cell):
    """Hình xám LOOK_SIZE x LOOK_SIZE của một thẻ hoặc một pre-ban."""
    kind, side, i = cell
    scale = vision.S
    if kind == 'preban':
        x, anchor, y = vision.PREBAN_X[SIDES.index(side) * 2 + i], 'c', vision.PREBAN_Y
        w = h = vision.PREBAN_D * 0.7
    else:
        x0, x1, y0, y1 = vision.PATCH[side, i == GUARD]
        x, anchor, y = (x0 + x1) / 2, 'l' if side == 'me' else 'r', vision.CARD_TOP[i] + (y0 + y1) / 2
        w, h = x1 - x0, y1 - y0
    centre = vision.DraftVision._x(canon, x, anchor), y * scale
    return _small(cv2.getRectSubPix(canon, (round(w * scale), round(h * scale)), centre))


def rank_look(masker, canon):
    """Hình của chữ hạng đối thủ trong đúng ô masker chừa lại (không dính tên); None nếu masker không chừa chữ nào."""
    window = masker.rank_window(canon, 'opp')
    if window is None:
        return None
    x0, x1, anchor, y0, y1 = window
    left, right = (round(vision.DraftVision._x(canon, x, anchor)) for x in (x0, x1))
    return _small(canon[round(y0 * vision.S):round(y1 * vision.S), left:right])


def likeness(a, b):
    a, b = (look.astype(np.float32) - look.mean() for look in (a, b))
    size = float(np.linalg.norm(a) * np.linalg.norm(b))
    return float((a * b).sum()) / size if size else 0.0


def pack_look(look):
    return base64.b64encode(look.tobytes()).decode('ascii')


def unpack_look(text):
    """None nếu không phải một hình đã gói bằng pack_look."""
    try:
        raw = base64.b64decode(text, validate=True)
    except (ValueError, TypeError):
        return None
    return np.frombuffer(raw, np.uint8).reshape(LOOK_SIZE, LOOK_SIZE) if len(raw) == LOOK_SIZE ** 2 else None


def look_kind(cell):
    """Hai hình chỉ so được với nhau khi cắt từ cùng loại ô."""
    if cell[0] == 'pick':
        return f"{cell[1]}{'_guard' if cell[2] == GUARD else ''}"
    return cell if isinstance(cell, str) else cell[0]


def _write_json(path, data):
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def read_looks(path):
    """[[loại ô, hình đã gói]] của các ô đã từng giữ lại, cũ nhất ở trước."""
    try:
        with open(path, encoding='utf-8') as f:
            return [[kind, text] for kind, text in json.load(f) if isinstance(kind, str) and unpack_look(text) is not None]
    except (OSError, ValueError, TypeError):
        return []


def _load(folder):
    """Nội dung doubts.json của một trận; không có hoặc file hỏng thì các danh sách rỗng. 'removed': ảnh không có đánh dấu mà người dùng
    đã bỏ khỏi báo lỗi."""
    try:
        with open(os.path.join(folder, FILE_NAME), encoding='utf-8') as f:
            data = json.load(f)
        files = {name: state for name, state in data['files'].items() if PICTURE_RE.fullmatch(name) and state in STATES}
        marks = [mark for mark in data['marks']
                 if isinstance(mark['cell'], str) and mark['why'] in REASONS and mark['file'] in files]
        removed = [name for name in data.get('removed', ()) if PICTURE_RE.fullmatch(name)]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {'marks': [], 'files': {}, 'removed': []}
    return {**data, 'marks': marks, 'files': files, 'removed': removed}


def read(folder):
    """Như _load; None nếu trận không có đánh dấu nào."""
    data = _load(folder)
    return data if data['marks'] else None


def _rewrite(folder, data):
    """Ghi lại doubts.json; không còn đánh dấu và ảnh đã bỏ nào thì xoá file."""
    path = os.path.join(folder, FILE_NAME)
    used = {mark['file'] for mark in data['marks']}
    data['removed'] = sorted({*data['removed'], *(name for name, state in data['files'].items() if state == 'removed')} - used)
    data['files'] = {name: state for name, state in data['files'].items() if name in used}
    try:
        if data['marks'] or data['removed']:
            _write_json(path, data)
        else:
            os.remove(path)
    except OSError:
        return False
    return True


def draft_folders(out):
    """Thư mục các trận đã ghi, mới nhất ở trước."""
    try:
        names = sorted(os.listdir(out), reverse=True)
    except OSError:
        return []
    return [os.path.join(out, name) for name in names if DRAFT_DIR_RE.fullmatch(name)]


def waiting(out):
    """Các ảnh còn có thể hỏi gửi ('new' hoặc 'offered'), mới nhất ở trước, tối đa MAX_PER_OFFER."""
    found = []
    for folder in draft_folders(out):
        data = read(folder)
        for name in sorted(data['files'], key=lambda name: int(name.partition('_')[0]), reverse=True) if data else ():
            state = data['files'][name]
            if state in ('new', 'offered') and os.path.isfile(os.path.join(folder, name)):
                found.append(Picture(folder, name, state, [mark for mark in data['marks'] if mark['file'] == name]))
                if len(found) == MAX_PER_OFFER:
                    return found
    return found


def set_state(pictures, state):
    """Đổi trạng thái của các ảnh [(thư mục, file, ...)]."""
    names = defaultdict(set)
    for picture in pictures:
        names[picture[0]].add(picture[1])
    for folder, changed in names.items():
        data = _load(folder)
        marked = changed & set(data['files'])
        plain = {name for name in changed - marked if PICTURE_RE.fullmatch(name)} if state == 'removed' else set()
        if marked or plain:
            data['files'].update(dict.fromkeys(marked, state))
            data['removed'] += plain
            _rewrite(folder, data)


def recorded(out):
    """Mọi ảnh đã lưu của các trận, mới nhất ở trước, trừ những ảnh người dùng đã bỏ khỏi báo lỗi."""
    for folder in draft_folders(out):
        try:
            names = [name for name in os.listdir(folder) if PICTURE_RE.fullmatch(name)]
        except OSError:
            continue
        data = _load(folder)
        for name in sorted(names, key=lambda name: int(name.partition('_')[0]), reverse=True):
            state = data['files'].get(name)
            if state != 'removed' and name not in data['removed']:
                yield Picture(folder, name, state, [mark for mark in data['marks'] if mark['file'] == name])


def sendable(masker, picture):
    """Các byte JPEG đã che tên của một ảnh đã lưu, rộng tối đa SEND_MAX_W; None nếu không được gửi ảnh này."""
    img = _load_picture(os.path.join(picture.folder, picture.file))
    if img is None:
        return None
    masked = masker.mask(img)
    only_rank = bool(picture.marks) and all(mark['why'] == 'rank' for mark in picture.marks)
    if masked.image is None or (only_rank and not masked.ranks['opp']):
        return None
    ok, data = cv2.imencode('.jpg', _fitted(masked.image, SEND_MAX_W, masked.image.shape[0]), [cv2.IMWRITE_JPEG_QUALITY, SEND_QUALITY])
    return data.tobytes() if ok else None


def as_png(data, max_w, max_h):
    """Ảnh PNG giải ra từ đúng các byte JPEG `data`, vừa khung max_w x max_h, không phóng to."""
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    return cv2.imencode('.png', _fitted(img, max_w, max_h), [cv2.IMWRITE_PNG_COMPRESSION, 1])[1].tobytes()


def _fitted(img, max_w, max_h):
    h, w = img.shape[:2]
    part = min(1, max_w / w, max_h / h)
    return img if part == 1 else cv2.resize(img, (max(1, int(w * part)), max(1, int(h * part))), interpolation=cv2.INTER_AREA)


def read_draft(folder):
    """Nội dung draft.json của một trận; {} nếu chưa có hoặc file hỏng."""
    try:
        with open(os.path.join(folder, 'draft.json'), encoding='utf-8') as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def pick_no(folder, side, i):
    """Thẻ thứ i của một bên là pick số mấy trong trận đã ghi; None nếu trận chưa rõ bên nào pick trước."""
    first = read_draft(folder).get('first_pick')
    return PICK_NO['first' if side == first else 'second'][i] if first in SIDES else None


def zip_texts(folder, names):
    """[(tên file, chữ)] đi kèm các ảnh `names` của một trận khi gửi: không có giờ ghi trận, và chỉ các đánh dấu của những ảnh này."""
    draft, data = read_draft(folder), read(folder)
    draft.pop('saved_at', None)
    marks = [{key: value for key, value in mark.items() if key != 'look'} for mark in data['marks'] if mark['file'] in names] if data else []
    out = [('draft.json', draft)] if draft else []
    if marks:
        out.append((FILE_NAME, {'version': data.get('version'), 'window': data.get('window'), 'marks': marks}))
    return [(name, json.dumps(value, ensure_ascii=False, indent=1)) for name, value in out]


def fill(d, key):
    """Trận đã ghi xong, người dùng vừa sửa ô `key`: chỉ ô tool đã không đọc được mới ghi thêm giá trị người dùng điền."""
    data = read(d.folder) if d.folder else None
    if not data:
        return
    cell = corrected_cell(key)
    marks = [mark for mark in data['marks'] if mark['cell'] == cell_name(cell) and mark['why'] in ('unread', 'first')]
    for mark in marks:
        mark['set'] = shown_value(d, cell)
    if marks:
        _rewrite(d.folder, data)


def drop_unread(folder, looks_path):
    """Bỏ các ô không đọc được vì lúc đó chưa có ảnh tướng, và quên hình của chúng để trận sau còn hỏi nếu vẫn không đọc được."""
    data = read(folder)
    if not data:
        return
    dropped = [mark for mark in data['marks'] if _missing_art(mark)]
    if not dropped:
        return
    data['marks'] = [mark for mark in data['marks'] if not _missing_art(mark)]
    if _rewrite(folder, data):
        forgotten = {mark.get('look') for mark in dropped}
        looks = read_looks(looks_path)
        kept = [item for item in looks if item[1] not in forgotten]
        if len(kept) != len(looks):
            _save_looks(looks_path, kept)


def _missing_art(mark):
    return mark['why'] == 'unread' or (mark['why'] == 'corrected' and mark.get('read') is None and mark['cell'] != 'first_pick')


def _save_looks(path, looks):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        _write_json(path, looks[-KEPT_LOOKS:])
    except OSError:
        pass


def shown_value(d, cell):
    """Giá trị đang hiện trên bàn: mã tướng, hoặc bên pick trước."""
    if cell == 'first_pick':
        return d.first_pick
    if cell[0] == 'banned':
        return None if d.banned[cell[1]] is None else d.picks[cell[1]][d.banned[cell[1]]]
    return (d.picks if cell[0] == 'pick' else d.prebans)[cell[1]][cell[2]]


def tool_value(d, cell):
    """Giá trị tool tự đọc, không tính phần sửa tay."""
    if cell == 'first_pick':
        return d.read_first_pick
    if cell[0] == 'banned':
        seen = d.seen_banned[cell[1]]
        return None if seen is None else d.seen[cell[1]][seen] or d.picks[cell[1]][seen]
    return d.seen[cell[1]][cell[2]] if cell[0] == 'pick' else d.read_prebans[SIDES.index(cell[1]) * 2 + cell[2]]


class Collector:
    """masker: mask.Masker. looks_path: data/doubt_looks.json. enabled = False: không đánh dấu và không lưu thêm ảnh."""

    def __init__(self, masker, looks_path, version='', enabled=True):
        self.masker, self.looks_path, self.version, self.enabled = masker, looks_path, version, enabled
        self.start(None)

    def start(self, draft):
        self.draft = draft
        self.window = None
        self.files = []
        self.new_file = self.final_file = None
        self.final_asked = False
        self.reads = defaultdict(list)
        self.unsure = {}
        self.accepted = defaultdict(list)
        self.touched = {}
        self.rule = None
        self.began_empty = None
        self.stage_seen = {}
        self.prebans_due = self.picks_due = self.ban_due = False
        self.rank = self.rank_picture = None
        self.rank_run = 0
        self.rank_settled = False
        self.art_arrived = False

    def saved(self, name, reading):
        """Recorder vừa ghi ảnh `name` của lần đọc `reading`; gọi trước feed() của lần đọc đó."""
        if self.draft is None:
            return
        self.files.append((name, reading['stage']))
        self.new_file = name
        if name.endswith('_final.jpg'):
            self.final_file = name

    def corrected(self, d, key):
        """Người dùng vừa sửa ô `key` của `d`: trận đang theo dõi, trận đã xong, hoặc bàn tự điền."""
        if d is self.draft:
            self.touched[corrected_cell(key)] = True
        else:
            fill(d, key)

    def rule_chosen(self, rule):
        """Người dùng vừa chọn luật Warfare trong lúc đang draft; None = bỏ chọn."""
        self.rule = rule

    def new_art(self, d):
        """Lần kiểm tra ảnh do trận `d` gọi đã tải về ảnh mới."""
        if d is self.draft:
            self.art_arrived = True
        elif d.folder:
            drop_unread(d.folder, self.looks_path)

    def feed(self, t, reading, img=None, canon=None, rank=None):
        """Gọi sau mỗi Tracker.update. canon, rank: ảnh đã chỉnh cỡ và hạng đối thủ của lần đọc này. Trả về True đúng một lần mỗi trận, khi
        cần lưu ảnh NN_final.jpg."""
        d, new_file, self.new_file = self.draft, self.new_file, None
        if d is None or reading is None or d.last != t:
            return False
        stage = reading['stage']
        if img is not None:
            self.window = [img.shape[1], img.shape[0]]
        if self.began_empty is None:
            self.began_empty = not any(card['state'] == 'locked' for side in SIDES for card in reading[side])
        self.stage_seen.setdefault(d.stage, t)
        self.prebans_due |= stage in TURNS and t - d.start >= PREBAN_WAIT
        self.ban_due |= stage == 'ready' and t - self.stage_seen.get('ready', t) >= READY_WAIT
        ban_settled = stage == d.stage == 'ban' and t - d.stage_since >= BAN_SETTLE
        self.picks_due |= ban_settled or (self.ban_due and 'ban' in self.stage_seen)
        self._keep_reads(reading)
        for cell in PICK_CELLS:
            hero, history = tool_value(d, cell), self.accepted[cell]
            if hero and (not history or history[-1][0] != hero):
                history.append((hero, new_file))
        if self.enabled and stage in TURNS and canon is not None and not self.rank_settled:
            self._watch_rank(canon, rank)
        if self.final_asked or not self.enabled or not ban_settled:
            return False
        self.final_asked = True
        return True

    def _keep_reads(self, reading):
        cards = [(cell, reading[cell[1]][cell[2]]) for cell in PICK_CELLS]
        cards += zip(PREBAN_CELLS, reading['prebans'] or ())
        for cell, card in cards:
            numbers = card['score'], card['gap'], card['gain']
            read = (card['hero'] is not None if cell[0] == 'preban'
                    else card['state'] == 'locked' and card['hero'] == tool_value(self.draft, cell))
            if read and len(self.reads[cell]) < SETTLED_READS:
                self.reads[cell].append(numbers)
            elif card['hero'] is None and reading['stage'] != 'ready':
                self.unsure[cell] = numbers

    def _watch_rank(self, canon, rank):
        picture = None if rank else rank_look(self.masker, canon)
        same = rank == self.rank and (picture is None) == (self.rank_picture is None) and (
            picture is None or likeness(picture, self.rank_picture) >= SAME_RANK)
        self.rank_run = self.rank_run + 1 if same else 1
        self.rank, self.rank_picture = rank, picture
        self.rank_settled = self.rank_run >= SETTLED_READS and (rank is not None or picture is not None)

    def finish(self, d):
        """Trận `d` kết thúc: ghi doubts.json nếu có ô cần đánh dấu. Trả về số ảnh mới có thể hỏi gửi."""
        count = 0
        if d is self.draft and d.folder and self.enabled:
            removed = _load(d.folder)['removed']
            marks, files, looks = self._keep(self._found())
            files.update(dict.fromkeys(set(files) & set(removed), 'removed'))
            if marks:
                try:
                    _write_json(os.path.join(d.folder, FILE_NAME),
                                {'version': self.version, 'window': self.window, 'marks': marks, 'files': files,
                                 'removed': [name for name in removed if name not in files]})
                except OSError:
                    pass
                else:
                    count = sum(state == 'new' for state in files.values())
                    if looks:
                        _save_looks(self.looks_path, read_looks(self.looks_path) + looks)
        self.start(None)
        return count

    def _not_read(self):
        """Các ô tool đáng lẽ đã phải đọc được mà không đọc được."""
        d = self.draft
        due = PREBAN_CELLS if self.prebans_due else ()
        due += PICK_CELLS if self.picks_due else ()
        due += BANNED_CELLS if self.ban_due else ()
        return [cell for cell in due if (d.seen_banned[cell[1]] if cell[0] == 'banned' else tool_value(d, cell)) is None]

    def _first_unknown(self):
        return self.draft.read_first_pick is None and bool(self.began_empty) and 'ban' in self.stage_seen

    def _correction(self, cell, unread):
        """(tool đọc, người dùng đặt) nếu phần sửa tay còn đó và khác điều tool đọc; None nếu không."""
        d = self.draft
        if cell[0] == 'banned':
            read, value = d.seen_banned[cell[1]], d.fixed.get(cell)
            if value is None and (read is None or not d.fixed.get(('not_banned', cell[1], read))):
                return None
        else:
            read, value = tool_value(d, cell), d.fixed.get(cell)
            if value is None:
                return None
        if read == value or (read is None and cell not in unread):
            return None
        return tool_value(d, cell), shown_value(d, cell)

    def _found(self):
        """[(ô, đánh dấu)] theo thứ tự ưu tiên của REASONS, mỗi ô một đánh dấu."""
        d, found = self.draft, {}

        def add(cell, why, read=None, value=None, file=None, **more):
            name = file or self._file_for(cell)
            if name and cell not in found:
                found[cell] = {'cell': cell_name(cell), 'why': why, 'file': name, 'stage': dict(self.files)[name],
                               'read': read, 'set': value, **more, **self._numbers(cell)}
        unread = self._not_read()
        for cell in self.touched:
            if values := self._correction(cell, unread + ['first_pick'] * self._first_unknown()):
                add(cell, 'corrected', *values)
        for cell, history in self.accepted.items():
            wrong = next(((hero, file) for hero, file in history if hero != history[-1][0]), None)
            if wrong:
                add(cell, 'replaced', wrong[0], file=wrong[1], later=history[-1][0])
        if not self.art_arrived:
            for cell in unread:
                add(cell, 'unread')
        else:
            found = {cell: mark for cell, mark in found.items() if not _missing_art(mark)}
        for cell, reads in self.reads.items():
            if len(reads) == SETTLED_READS:
                score, gap, _ = self._medians(reads)
                if score < WEAK_SCORE and gap < WEAK_GAP:
                    add(cell, 'weak', tool_value(d, cell))
        for cell, votes in zip(PREBAN_CELLS, d._prebans):
            top = votes.most_common(2)
            if len(top) > 1 and top[1][1] >= CONFLICT_READS:
                add(cell, 'conflict', top[0][0], later=top[1][0])
        if self.rank_settled and self.rank is None:
            add('rank', 'rank')
        if self.rule:
            add('rule', 'rule', value=self.rule)
        if self._first_unknown():
            add('first_pick', 'first')
        return list(found.items())

    @staticmethod
    def _medians(reads):
        return tuple(sorted(column)[len(reads) // 2] for column in zip(*reads))

    def _numbers(self, cell):
        reads = self.reads.get(cell)
        numbers = self._medians(reads) if reads else self.unsure.get(cell)
        return dict(zip(('score', 'gap', 'gain'), numbers)) if numbers else {}

    def _file_for(self, cell):
        turns, bans, ready = ([name for name, stage in self.files if stage in stages] for stages in (TURNS, ('ban',), ('ready',)))
        if cell == 'first_pick':
            return turns[0] if turns else None
        if cell[0] == 'banned':
            return ready[-1] if ready else None
        if cell[0] == 'pick' and cell[2] == LAST_CARD:
            turns = [self.final_file] if self.final_file else bans or turns
        return turns[-1] if turns else None

    def _keep(self, found):
        """Lọc theo số ảnh mỗi trận và bỏ những gì đã có ở trận trước: (đánh dấu, trạng thái từng ảnh, hình cần nhớ)."""
        marks, files, looks, pictures = [], {}, [], {}
        known = [(kind, unpack_look(text)) for kind, text in read_looks(self.looks_path)] if found else []
        for cell, mark in found:
            name = mark['file']
            if name not in pictures:
                pictures[name] = self._open(name)
            canon, masked = pictures[name]
            if canon is None:
                continue
            hidden = masked.image is None
            if cell == 'rank':
                look = rank_look(self.masker, canon)
                if look is None or (not hidden and not masked.ranks['opp']):
                    continue
            else:
                look = hero_look(canon, cell) if cell[0] in ('pick', 'preban') else None
            if look is None:
                if self._asked_before(mark):
                    continue
            else:
                limit = SAME_RANK if cell == 'rank' else SAME_LOOK
                if any(kind == look_kind(cell) and likeness(look, other) >= limit for kind, other in known):
                    continue
                mark['look'] = pack_look(look)
            if not hidden and name not in files and sum(state == 'new' for state in files.values()) >= MAX_PER_MATCH:
                continue
            marks.append(mark)
            files[name] = 'hidden' if hidden else 'new'
            if look is not None and not hidden:
                looks.append([look_kind(cell), mark['look']])
        return marks, files, looks

    def _open(self, name):
        img = _load_picture(os.path.join(self.draft.folder, name))
        canon = None if img is None else self.masker.vision.canon(img)
        return canon, None if canon is None else self.masker.mask(img)

    def _asked_before(self, mark):
        """Trận khác đang giữ một ảnh chưa gửi với cùng lý do và cùng giá trị."""
        same = lambda other: all(other.get(key) == mark[key] for key in ('cell', 'why', 'read', 'set'))
        for folder in draft_folders(os.path.dirname(self.draft.folder)):
            data = read(folder) if folder != self.draft.folder else None
            if data and any(same(other) and data['files'][other['file']] in ('new', 'offered', 'removed') for other in data['marks']):
                return True
        return False
