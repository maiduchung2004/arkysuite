import gzip
import hashlib
import json
import os
import re
import string
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import run_tests                                                                # noqa: E402
from _common import widened                                                     # noqa: E402
import advisor                                                                  # noqa: E402
import app                                                                      # noqa: E402
import art                                                                      # noqa: E402
import i18n                                                                     # noqa: E402
import screens                                                                  # noqa: E402
import test_screens                                                             # noqa: E402
import tracker                                                                  # noqa: E402
import train                                                                    # noqa: E402
import vision                                                                   # noqa: E402
import watch                                                                    # noqa: E402
from phone_export import ExportError, draft_templates, json_bytes, pack_arrays                                # noqa: E402
from tracker import SIDES, Draft, other                                         # noqa: E402

SEED = 20261223
FIXTURES = test_screens.FIXTURES
MENUS = os.path.join(os.path.dirname(os.path.dirname(HERE)), 'calib', 'game_common')
CALIB = os.path.join(os.path.dirname(HERE), 'calib')
BOARDS_PER_STEP = 3
SYNTHETIC_FRAMES = 56
TOO_CLOSE = 0.0005
SIMULATED_MATCHES = 24
LOBBY_RUNS = 40


def write(folder, model, pictures, log):
    reader = vision.DraftVision()
    for name, part in (('words', lambda: write_words(folder)), ('heroes', lambda: write_heroes(folder)),
                       ('model', lambda: write_model(folder, model, reader)), ('pictures', lambda: write_pictures(folder, pictures)),
                       ('templates', lambda: write_templates(folder, pictures)), ('vision', lambda: write_vision(folder, reader, pictures)),
                       ('screens', lambda: write_screens(folder, reader)), ('tracker', lambda: write_tracker(folder)),
                       ('advisor', lambda: write_advisor(folder)), ('watch', lambda: write_watch(folder, reader))):
        log(f'tests/{name}: {part()}')


def write_gz(folder, name, value):
    folder.write(f'tests/{name}.json.gz', gzip.compress(json_bytes(value), mtime=0))


def write_png(folder, name, img):
    folder.write(f'tests/{name}.png', cv2.imencode('.png', img)[1].tobytes())


def decode(data, flag=cv2.IMREAD_COLOR):
    return cv2.imdecode(np.frombuffer(data, np.uint8), flag)


def android_text(text, args):
    out = []
    for literal, name, _, _ in string.Formatter().parse(text):
        out.append(literal.replace('%', '%%') if args else literal)
        if name is not None:
            out.append(f'%{args.index(name) + 1}$s')
    return ''.join(out)


def words():
    out = {}
    for key, texts in i18n.STRINGS.items():
        fields = [(name, spec) for _, name, spec, _ in string.Formatter().parse(texts['en']) if name is not None]
        if not any(spec for _, spec in fields):
            args = list(dict.fromkeys(name for name, _ in fields))
            out[key] = {'args': args, **{lang: android_text(texts[lang], args) for lang in ('en', 'vi')}}
    return out


WORDS = words()


def write_words(folder):
    folder.write_json('tests/words.json', WORDS, indent=1)
    return f'{len(WORDS)} keys'


def write_heroes(folder):
    names = art.hero_names()
    listed = app.App.heroes(SimpleNamespace(names=names))
    info = art.hero_info()
    groups = {f'{element}.{role}': [code for code, _ in listed if (info[code]['element'], info[code]['role']) == (element, role)]
              for element in advisor.ELEMENTS for role in advisor.ROLES}
    stars = {s: [code for code, _ in listed if info[code].get('stars') == int(s)] for s in advisor.STARS}
    folder.write_json('tests/heroes.json', {'listed': listed, 'groups': groups, 'stars': stars,
                                            'elements': advisor.ELEMENTS, 'roles': advisor.ROLES}, indent=1)
    return f'{len(names)} heroes, {len(listed)} listed, largest group {max(map(len, groups.values()))}'


def array_facts(array):
    array = np.asarray(array)
    if array.dtype.kind == 'U':
        return {'shape': list(array.shape), 'texts': array.ravel().tolist()}
    wide = array.astype('<f4' if array.dtype.kind == 'f' else '<i4')
    flat = wide.ravel()
    at = sorted({0, flat.size - 1, *np.random.default_rng(SEED).integers(0, flat.size, 12).tolist()})
    return {'shape': list(array.shape), 'sha256': hashlib.sha256(wide.tobytes()).hexdigest(), 'samples': [[i, flat[i].item()] for i in at]}


def write_model(folder, model, reader):
    halves = np.arange(65536, dtype=np.uint16).view(np.float16)
    halves = halves[~np.isnan(halves)]
    labels = {**reader.labels, **screens.ScreenReader().templates}
    folder.write_json('tests/model.json', {
        'arrays': {name: array_facts(array) for name, array in model.items()}, 'half_floats': array_facts(halves),
        'labels': {name: [img.shape[1], img.shape[0], hashlib.md5(img.tobytes()).hexdigest()] for name, img in labels.items()}}, indent=1)
    return f'{len(model)} arrays, {halves.size} half floats, {len(labels)} labels'


def bgra(data):
    img = decode(data, cv2.IMREAD_UNCHANGED)
    if img.ndim == 2:
        return cv2.cvtColor(img, cv2.COLOR_GRAY2BGRA)
    return cv2.cvtColor(img, cv2.COLOR_BGR2BGRA) if img.shape[2] == 3 else img


def of_kind(pictures, ending):
    return [(name, bgra(data)) for name, data in pictures if name.endswith(ending)]


def write_pictures(folder, pictures):
    facts = []
    for name, data in pictures:
        img = bgra(data)
        folder.write('tests/pictures/' + name, data)
        facts.append({'name': name, 'kind': 'wide' if name.endswith('_l.png') else 'round', 'code': name[:5], 'width': img.shape[1],
                      'height': img.shape[0], 'bgra_md5': hashlib.md5(img.tobytes()).hexdigest()})
    folder.write_json('tests/pictures.json', facts, indent=1)
    return f'{len(facts)} pictures'


def write_templates(folder, pictures):
    parts, arrays = draft_templates(of_kind(pictures, '_l.png'), of_kind(pictures, '_s.png')), {}
    for name, (files, patches, masks) in parts.items():
        exact = np.arange(0, len(files), 20, dtype=np.int32)
        arrays.update({f'{name}.pictures': files, f'{name}.patches': np.clip(np.rint(patches), 0, 255).astype(np.uint8),
                       f'{name}.masks': masks.astype(np.uint8), f'{name}.exact_rows': exact, f'{name}.exact_patches': patches[exact]})
    folder.write('tests/templates.bin', pack_arrays(arrays))
    return ', '.join(f'{name} {len(files)} of {patches.shape[2]}x{patches.shape[1]}' for name, (files, patches, _) in parts.items())


def pictures_of(match):
    return {side: list(match['picks'][side]) for side in SIDES}


def frame_case(reader, name, canon, knowns, source=None):
    stage, score = reader.label(canon)
    readings, match = [], vision.Matcher.match
    for known in knowns:
        found = []

        def noted(*args, **kwargs):
            found.append(match(*args, **kwargs))
            return found[-1]
        with mock.patch.object(vision.Matcher, 'match', noted):
            reading = reader.read(canon, known, (canon, stage, score))
        readings.append({'known': known, 'reading': reading, 'matches': [[*m[:4], *(m[4] or (None, None))] for m in found]})
    return {'name': name, 'source': source, 'canon': f'vision/{name}_canon.png', 'width': canon.shape[1], 'stage': stage,
            'stage_score': score, 'canon_md5': hashlib.md5(canon.tobytes()).hexdigest(), 'readings': readings}


def real_frames():
    for file in FIXTURES:
        img, name = run_tests.image(file), file.split('.')[0]
        full = cv2.resize(img, (1920, 1080), interpolation=cv2.INTER_AREA)
        yield f'{name}_1280x720', img, True
        yield f'{name}_2400x1080', widened(full), True
        yield f'{name}_1920x1080', full, False
        for size in ((1224, 689), (2560, 1440)):
            yield f'{name}_{size[0]}x{size[1]}', cv2.resize(img, size, interpolation=cv2.INTER_AREA), False


def paint(screen, picture, x, y, light):
    alpha = np.clip(picture[..., 3:] / 255, 0, 1)
    area = screen[y:y + picture.shape[0], x:x + picture.shape[1]]
    area[:] = (area * (1 - alpha) + picture[..., :3] * alpha) * light


def synthetic_frames(reader, pictures):
    rng = np.random.default_rng(SEED)
    wide, icons = of_kind(pictures, '_l.png'), of_kind(pictures, '_s.png')
    order, icon_order = rng.permutation(len(wide)), rng.permutation(len(icons))
    lights = (1.0, 1.0, 1.0, 0.8, 0.55, 0.3, 0.12)
    for n in range(SYNTHETIC_FRAMES):
        width, known = (1902, 2378)[n % 2], {side: [None] * 5 for side in SIDES}
        bar = round(vision.side_bar(width, vision.REF_H))
        screen = np.full((vision.REF_H, width, 3), (34, 29, 45), np.float32)
        for k in range(10):
            side, i = SIDES[k // 5], k % 5
            name, img = wide[order[(n * 10 + k) % len(wide)]]
            known[side][i] = name[:5]
            if rng.random() < 0.08:
                continue
            w = round(img.shape[1] * vision.ART_H / img.shape[0])
            card = cv2.resize(img, (w, vision.ART_H), interpolation=cv2.INTER_CUBIC).astype(np.float32)
            card, x = (card[:, ::-1], bar + vision.ART_LEFT) if side == 'me' else (card, width - bar - vision.REF_W + vision.ART_RIGHT - w)
            paint(screen, card, x, vision.CARD_TOP[i], rng.choice(lights))
        for i, x in enumerate(vision.PREBAN_X):
            icon = cv2.resize(icons[icon_order[(n * 4 + i) % len(icons)]][1], (vision.PREBAN_D,) * 2, interpolation=cv2.INTER_AREA)
            left = round(width / 2 + (x - vision.REF_W / 2) - vision.PREBAN_D / 2)
            paint(screen, icon, left, round(vision.PREBAN_Y - vision.PREBAN_D / 2), rng.choice((1.0, 1.0, 0.7)))
        canon = cv2.resize(screen, (round(width * vision.CANON_H / vision.REF_H), vision.CANON_H), interpolation=cv2.INTER_AREA)
        lit = np.abs(canon - np.float32((34, 29, 45))).max(axis=2) > 2
        canon[lit] += rng.normal(0, 3, (int(lit.sum()), 3))
        canon = np.clip(np.rint(canon), 0, 255).astype(np.uint8)
        label = reader.labels[vision.LABELS[n % 4 if n % 8 == 7 else n % 2]]
        x = round(canon.shape[1] / 2 + (vision.LABEL_BOX[0] - vision.REF_W / 2) * vision.S) + 4
        y = round(vision.LABEL_BOX[2] * vision.S) + 3
        canon[y:y + label.shape[0], x:x + label.shape[1]] = label[..., None]
        yield f'synthetic_{n:02d}', canon, known


def calib_pictures(reader, root):
    screen_reader, out = screens.ScreenReader(), []
    for folder, _, names in sorted(os.walk(root)):
        for name in sorted(n for n in names if n.endswith('.png') and '_aside_' not in n):
            path = os.path.join(folder, name)
            canon = reader.canon(cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_COLOR))
            if canon is not None:
                stage, score = reader.label(canon)
                out.append({'file': os.path.relpath(path, root).replace(os.sep, '/'), 'stage': stage, 'stage_score': score,
                            **screen_reader.read(canon, stage), 'reading': reader.read(canon, None, (canon, stage, score))})
    return out


def close_to_a_limit(frame):
    out = [abs(frame['stage_score'] - vision.LABEL_MIN)]
    for reading in frame['readings']:
        for n, (_, score, gap, gain, known_score, known_gain) in enumerate(reading['matches']):
            if n < 10:
                limits = ((score, vision.HERO_MIN), (gap, vision.HERO_GAP), *((gain, x) for x in (
                    vision.CARD_GAIN_MIN, vision.CARD_GAIN_HELD, vision.CARD_GAIN_LOCKED))) if score > vision.HERO_MIN - TOO_CLOSE else ()
                if known_score is not None:
                    limits += (known_score, vision.DIM_MIN), (known_gain, vision.CARD_GAIN_HELD)
            else:
                gap_limit = vision.PREBAN_HIGH_SCORE_GAP if score >= vision.PREBAN_HIGH_SCORE else vision.PREBAN_GAP
                limits = (score, vision.PREBAN_MIN), (score, vision.PREBAN_HIGH_SCORE), (gap, gap_limit), (gain, vision.PREBAN_GAIN_MIN)
            out += [abs(value - limit) for value, limit in limits]
    return min(out) < TOO_CLOSE


def write_vision(folder, reader, pictures):
    truth, frames = pictures_of(run_tests.fixture('match.json')), []
    for name, img, with_source in real_frames():
        source = f'vision/{name}.png' if with_source else None
        if source:
            write_png(folder, f'vision/{name}', img)
        canon = reader.canon(img)
        write_png(folder, f'vision/{name}_canon', canon)
        frames.append(frame_case(reader, name, canon, (None, truth), source))
    left_out = []
    for name, canon, known in synthetic_frames(reader, pictures):
        frame = frame_case(reader, name, canon, (None, known))
        if close_to_a_limit(frame):
            left_out.append(name)
            continue
        write_png(folder, f'vision/{name}_canon', canon)
        frames.append(frame)
    menus, drafts = calib_pictures(reader, MENUS), calib_pictures(reader, CALIB)
    folder.write_json('tests/vision.json', {'frames': frames, 'menus': menus, 'drafts': drafts})
    cards = [card for frame in frames for reading in frame['readings'] if reading['reading'] for side in SIDES for card in reading['reading'][side]]
    states = {state: sum(card['state'] == state for card in cards) for state in ('locked', 'held', 'dark', 'empty')}
    return f"{len(frames)} pictures, {len(cards)} card answers {states}, {len(menus)} menu pictures ({sum(m['stage'] is not None or m['screen'] is not None for m in menus)} read), {len(drafts)} pictures of real drafts, left out within {TOO_CLOSE} of a limit: {left_out}"


def screen_pictures(case):
    template, cut = case.template, test_screens
    for n, (pills, rank) in enumerate(((('me',), 'silver'), (('opp',), 'master'), ((), 'silver'), (('me', 'opp'), None))):
        yield f'vs_{n}', case.vs_screen(pills, rank), 'label'
    yield 'vs_placement', case.vs_screen(('me',), 'placement'), 'label'
    yield 'preban', case.preban_screen(), 'label'
    yield 'preban_no_pill', case.preban_screen(pill=False), 'label'
    yield 'preban_over_ready', case.preban_screen(), 'ready'
    yield 'preban_in_my_turn', case.preban_screen(), 'my_turn'
    for name, img in (('pill_vs', case.vs_screen()), ('pill_preban', case.preban_screen())):
        (x, y), (rows, columns) = cut.PLACE[name], cut.FIRST_WORD[name]
        img[y + rows.start:y + rows.stop, x + columns.start:x + columns.stop] = 250
        yield f'{name}_without_first', img, 'label'
    board = case.empty_board()
    yield 'empty_board', board, 'label'
    yield 'empty_board_in_my_turn', board, 'my_turn'
    coloured = board.copy()
    coloured[170:222, 30:100] = (30, 60, 160)
    yield 'board_with_a_coloured_slot', coloured, 'label'
    for name, img in case.fixtures.items():
        yield 'real_' + name.split('.')[0], img, 'label'
    for height in (480, 720, 1080, 1440):
        yield f'vs_{height}', cut.resized(case.vs_screen(), height), 'label'
        yield f'preban_{height}', cut.resized(case.preban_screen(), height), 'label'
        yield f'board_{height}', cut.resized(case.fixtures['09_pick.jpg'], height), 'label'
    for name, img in (('vs', case.vs_screen()), ('preban', case.preban_screen())):
        yield f'{name}_wide', cv2.copyMakeBorder(img, 0, 0, 120, 120, cv2.BORDER_CONSTANT), 'label'
    noise = np.random.default_rng(1).integers(0, 255, (cut.HEIGHT, cut.WIDTH, 3), np.uint8)
    for value in (0, 128, 255):
        yield f'flat_{value}', np.full_like(noise, value), 'label'
    yield 'noise', noise, 'label'
    for name in ('vs_logo', 'pill_vs', 'preban_title', 'preban_time'):
        alone = np.full((cut.HEIGHT, cut.WIDTH, 3), 90, np.uint8)
        cut.paste(alone, template(name), cut.PLACE[name])
        yield f'only_{name}', alone, 'label'
    silver = template('rank_silver')
    for name, text in (('number_after', np.hstack([silver, cut.number('1')])), ('number_before', np.hstack([cut.number('12'), silver]))):
        yield f'vs_rank_{name}', case.vs_screen(rank=text), 'label'


def header_pictures(case):
    number = test_screens.number
    for rank in screens.RANKS:
        word = case.template('rank_' + rank)
        for side in SIDES:
            for name, text in (('alone', word), ('number_after', np.hstack([word, number('12')])),
                               ('number_before', np.hstack([number('7'), word])), ('only_number', number('12'))):
                img = case.empty_board()
                case.paste_rank(img, text, side)
                yield f'header_{rank}_{side}_{name}', img, side


def write_screens(folder, reader):
    case = test_screens.Screens()
    case.vision, case.reader = reader, screens.ScreenReader()
    case.fixtures = {name: test_screens.load(name) for name in FIXTURES}
    shown, headers = [], []
    for name, img, stage in screen_pictures(case):
        canon = reader.canon(img)
        label, score = reader.label(canon)
        stage = label if stage == 'label' else stage
        write_png(folder, f'screens/{name}', canon)
        shown.append({'name': name, 'canon': f'screens/{name}.png', 'label': label, 'label_score': score, 'stage': stage,
                      'vs_logo_score': case.reader.vs_logo_score(canon), 'expected': case.reader.read(canon, stage)})
    for name, canon, side in header_pictures(case):
        write_png(folder, f'screens/{name}', canon)
        headers.append({'name': name, 'canon': f'screens/{name}.png', 'side': side, 'rank': case.reader.header_rank(canon, side)})
    folder.write_json('tests/screens.json', {'screens': shown, 'headers': headers}, indent=1)
    kinds = [s['expected']['screen'] for s in shown]
    return f"{len(shown)} screens {({str(k): kinds.count(k) for k in dict.fromkeys(kinds)})}, {len(headers)} rank headers"


def clean_reading(reading):
    if reading is None:
        return None
    card = lambda c: {'hero': c['hero'], 'state': c['state'], 'guess': c.get('guess'), 'score': c.get('score', 0.0), 'gap': c.get('gap', 0.0),
                      'gain': c.get('gain', 0.0), 'dimmed': c['dimmed']}
    preban = lambda p: {'hero': p['hero'], 'guess': p.get('guess'), 'score': p.get('score', 0.0), 'gap': p.get('gap', 0.0), 'gain': p.get('gain', 0.0)}
    return {'stage': reading['stage'], **{side: [card(c) for c in reading[side]] for side in SIDES},
            'prebans': None if reading['prebans'] is None else [preban(p) for p in reading['prebans']]}


def slot_name(key):
    return key if isinstance(key, str) else '.'.join(map(str, key))


class Recording:
    def __init__(self):
        self.cases, self.trackers, self.readings, self.test, self.depth = [], [], {}, '', 0

    def reading_number(self, reading):
        if reading is None:
            return None
        return self.readings.setdefault(json.dumps(clean_reading(reading)), len(self.readings))

    def tracker(self, name=None):
        return RecordedTracker(self, name or f'{self.test} {sum(c["name"].startswith(self.test) for c in self.cases) + 1}')

    def owner(self, draft):
        return next((t for t in reversed(self.trackers) if t.draft is draft), None)

    def corrected(self, real):
        def correct(draft, key, value):
            self.depth += 1
            try:
                real(draft, key, value)
            finally:
                self.depth -= 1
            owner = self.owner(draft)
            if owner and not self.depth:
                owner.note({'correct': slot_name(key), 'value': value}, draft.last)
        return correct

    def run_pc_tests(self, *classes):
        recording = self

        class Result(unittest.TextTestResult):
            def startTest(self, test):
                recording.test = test.id().split('.', 1)[-1]
                super().startTest(test)

        with (mock.patch.object(run_tests, 'Tracker', self.tracker), mock.patch.object(Draft, 'correct', self.corrected(Draft.correct)),
              open(os.devnull, 'w', encoding='utf-8') as quiet):
            suite = unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromTestCase(c) for c in classes)
            result = unittest.TextTestRunner(stream=quiet, resultclass=Result).run(suite)
        if not result.wasSuccessful() or not result.testsRun:
            raise RuntimeError('the PC tests fail: ' + '\n'.join(text for _, text in result.failures + result.errors))


class RecordedTracker(tracker.Tracker):
    def __init__(self, recording, name):
        super().__init__()
        self.recording, self.steps, self.drafts, self.turns = recording, [], [], []
        self.ended = self.shown = None
        recording.cases.append({'name': name, 'steps': self.steps})
        recording.trackers.append(self)

    def update(self, t, reading):
        number = self.recording.reading_number(reading)
        events = super().update(t, reading)
        for kind, data in events:
            if kind == 'end':
                self.ended = data
        self.note({'t': t, 'reading': number, 'events': [self.event(*event) for event in events]}, t)
        return events

    def label(self, side):
        self.draft.label_first = side
        self.note({'label_first': side}, self.draft.last)

    def event(self, kind, data):
        if kind == 'end':
            return {'kind': kind, 'draft': self.number(self.drafts, data), 'first_pick': data.first_pick, 'prebans': data.prebans,
                    'picks': {side: list(data.picks[side]) for side in SIDES}, 'banned': dict(data.banned), 'complete': data.complete()}
        if kind == 'start':
            return {'kind': kind, 'draft': self.number(self.drafts, data)}
        if kind == 'pick':
            return {'kind': kind, 'side': data[0], 'card': data[1], 'hero': data[2]}
        return {'kind': kind, 'side': data[0], 'hero': data[1]} if kind == 'banned' else {'kind': kind, 'stage': data}

    @staticmethod
    def number(seen, thing):
        if not any(thing is s for s in seen):
            seen.append(thing)
        return next(i for i, s in enumerate(seen) if thing is s)

    def state(self):
        d = self.draft
        if d is None:
            return None
        guessed = {slot_name(key): d.guesses(key) for key in d._guesses}
        turn = d.turn and {'number': self.number(self.turns, d.turn), 'stage': d.turn.stage, 'start': d.turn.start, 'cards': d.turn.cards}
        after_break = self.ended and {'same_match': tracker.same_match(self.ended, d), 'same_turn': tracker.same_turn(self.ended, d)}
        return {'draft': self.number(self.drafts, d), 'start': d.start, 'stage': d.stage, 'stage_since': d.stage_since, 'changed': d.changed,
                'first_pick': d.first_pick, 'picks': {s: list(d.picks[s]) for s in SIDES}, 'held': {s: list(d.held[s]) for s in SIDES},
                'prebans': d.prebans, 'banned': dict(d.banned), 'turn': turn, 'guesses': guessed, 'after_break': after_break}

    def note(self, step, now):
        d, state = self.draft, self.state()
        if d is not None:
            left = tracker.time_left(d, now)
            step.update(read_at=d.last, time_left=left, time_low=tracker.time_low(d, left))
        text = json.dumps(state)
        if text != self.shown:
            step['state'], self.shown = state, text
        self.steps.append(step)


class SimulatedMatch:
    def __init__(self, rng, codes, start):
        self.rng, self.codes = rng, codes
        heroes = [str(h) for h in rng.permutation(codes)[:14]]
        self.prebans, picks = heroes[:4], heroes[4:]
        self.first = SIDES[rng.integers(2)]
        self.cards = {side: [None] * 5 for side in SIDES}
        self.ban = {side: int(rng.choice(train.BANNABLE)) for side in SIDES}
        self.plan, t = [], start
        for role, size in tracker.TURNS:
            side = self.first if role == 'first' else other(self.first)
            length = float(rng.uniform(3, 16)) * size
            for _ in range(size):
                slot = sum(s == side for _, s, _, _ in self.plan)
                self.plan.append((t + length * (len(self.plan) % 2 + 1) / 2 if size == 2 else t + length, side, slot, picks.pop()))
            t += length
            self.plan[-1] = (t, *self.plan[-1][1:])
        self.ban_from, self.ready_from = t, t + float(rng.uniform(4, 12))
        self.end = self.ready_from + float(rng.uniform(4, 12))
        self.hidden = sorted(rng.uniform(start, t, 2)) if rng.random() < 0.5 else (0.0, 0.0)
        self.hidden = self.hidden[0], min(self.hidden[1], self.hidden[0] + 6)

    def stage(self, t):
        if t >= self.ready_from:
            return 'ready'
        if t >= self.ban_from:
            return 'ban'
        side = next(side for at, side, _, _ in self.plan if t < at)
        return 'my_turn' if side == 'me' else 'opp_turn'

    def reading(self, t):
        rng, stage = self.rng, self.stage(t)
        lag = float(rng.uniform(0, 0.6))
        shown = {(side, slot): hero for at, side, slot, hero in self.plan if at + (lag if side == 'opp' else 0) <= t}
        coming = next(((side, slot) for at, side, slot, _ in self.plan if t < at), None)
        out = {'stage': str(rng.choice(('my_turn', 'opp_turn', 'ban', 'ready'))) if rng.random() < 0.02 else stage}
        for side in SIDES:
            out[side] = [self.card(shown.get((side, i)), (side, i) == coming, stage == 'ready' and t > self.ready_from + 1 and self.ban[side] == i,
                                   self.hidden[0] <= t < self.hidden[1]) for i in range(5)]
        out['prebans'] = [self.preban(hero) for hero in self.prebans] if out['stage'] in ('my_turn', 'opp_turn') else None
        return out

    def other_hero(self):
        return str(self.rng.choice(self.codes))

    def card(self, hero, coming, banned, hidden):
        rng, luck = self.rng, self.rng.random()
        cell = {'hero': None, 'state': 'empty', 'guess': self.other_hero(), 'score': round(float(rng.uniform(0.3, 0.78)), 3), 'gap': 0.01,
                'gain': round(float(rng.uniform(0, 0.1)), 2), 'dimmed': False}
        if hidden or (hero is None and not coming):
            return cell
        if hero is None:
            return {**cell, 'hero': self.other_hero(), 'state': 'held', 'score': 0.91, 'gap': 0.2, 'gain': 0.5} if luck < 0.4 else cell
        if banned:
            return {**cell, 'guess': hero, 'score': 0.7, 'gain': 0.25, 'dimmed': True} if luck < 0.7 else {
                **cell, 'hero': hero, 'state': 'dark', 'guess': hero, 'score': 0.88, 'gap': 0.1, 'gain': 0.3, 'dimmed': True}
        if luck < 0.05:
            return {**cell, 'guess': hero if luck < 0.03 else self.other_hero(), 'gain': round(float(rng.uniform(0.2, 0.9)), 2)}
        name = self.other_hero() if luck < 0.06 else hero
        return {**cell, 'hero': name, 'state': 'locked', 'guess': name, 'score': 0.96, 'gap': 0.3, 'gain': 0.95}

    def preban(self, hero):
        luck = self.rng.random()
        if luck < 0.15:
            return {'hero': None, 'guess': hero if luck < 0.1 else self.other_hero(), 'score': round(float(self.rng.uniform(0.4, 0.85)), 3),
                    'gap': 0.02, 'gain': round(float(self.rng.uniform(0.2, 0.9)), 2)}
        name = self.other_hero() if luck < 0.16 else hero
        return {'hero': name, 'guess': name, 'score': 0.97, 'gap': 0.3, 'gain': 0.98}


def random_correction(rng, codes):
    side, card = SIDES[rng.integers(2)], int(rng.integers(5))
    hero = None if rng.random() < 0.3 else str(rng.choice(codes))
    return [(('pick', side, card), hero), (('preban', side, card % 2), hero), ('first_pick', SIDES[card % 2] if hero else None)][rng.integers(3)]


def simulate(recording):
    codes = [str(c) for c in advisor.Advisor().codes[2:]]
    for n in range(SIMULATED_MATCHES):
        rng = np.random.default_rng((SEED, n))
        followed, t = recording.tracker(f'simulated {n + 1}'), 0.0
        period = float(rng.choice((0.25, 0.5, 1.0)))
        with mock.patch.object(Draft, 'correct', recording.corrected(Draft.correct)):
            for _ in range(2):
                match = SimulatedMatch(rng, codes, t + 1.0)
                while t < match.end:
                    t += period * float(rng.choice((1.0, 1.0, 1.0, 1.1, 1.3)))
                    if rng.random() < 0.01:
                        t += float(rng.choice((1.5, 2.5, 5.0, 14.0)))
                    before = followed.draft
                    followed.update(t, None if rng.random() < 0.03 or t < match.plan[0][0] - 60 else match.reading(t))
                    if followed.draft is not before and followed.draft is not None and rng.random() < 0.5:
                        followed.label(SIDES[rng.integers(2)])
                    if n % 2 and followed.draft is not None and rng.random() < 0.02:
                        followed.draft.correct(*random_correction(rng, codes))
                if rng.random() < 0.6:
                    for _ in range(int(14 / period)):
                        t += period
                        followed.update(t, None)


def draft_facts(d):
    return {'start': d.start, 'last': d.last, 'stage': d.stage, 'picks': {s: list(d.picks[s]) for s in SIDES}, 'read_prebans': d.read_prebans,
            'fixed': sorted(slot_name(key) for key in d.fixed)}


def lobby_runs():
    sees = [{'screen': s, 'first_pick': f, 'rank': r} for s in ('vs', 'preban', 'empty_board', None) for f in ('me', 'opp', None)
            for r in ('silver', 'master', None) if not (s is None and f)]
    runs = []
    for n in range(LOBBY_RUNS):
        rng, watch, t, steps, lobbies = np.random.default_rng((SEED, n)), screens.LobbyWatch(), 0.0, [], []
        draft, seen = Draft(0), sees[0]
        for _ in range(70):
            luck = rng.random()
            step = {'do': 'started' if luck < 0.03 else 'follow' if luck < 0.12 else 'feed'}
            if step['do'] == 'started':
                draft = Draft(t)
                watch.started(draft)
            elif step['do'] == 'follow':
                watch.follow(draft)
            else:
                t += float(rng.choice((0.25, 0.25, 0.25, 1.0, 4.5, 5.5, 20.0, 46.0), p=(0.3, 0.2, 0.2, 0.12, 0.06, 0.06, 0.04, 0.02)))
                seen = seen if rng.random() < 0.6 else sees[rng.integers(len(sees))]
                watch.feed(t, seen)
                step.update(t=t, seen=seen)
            lobby = watch.lobby
            step['lobby'] = lobby and {'number': RecordedTracker.number(lobbies, lobby), 'last': lobby.last, 'screen': lobby.screen,
                                       'first_pick': lobby.first_pick, 'rank': lobby.rank}
            step['draft'] = {'label_first': draft.label_first, 'rank': draft.rank}
            steps.append(step)
        runs.append(steps)
    return runs


def write_tracker(folder):
    recording, compared, real = Recording(), [], tracker.same_match

    def same_match(old, new):
        answer = real(old, new)
        compared.append({'old': draft_facts(old), 'new': draft_facts(new), 'same_match': answer})
        return answer
    with mock.patch.object(run_tests, 'same_match', same_match):
        recording.run_pc_tests(run_tests.FirstPicker, run_tests.Tracking, run_tests.TurnClock, run_tests.Corrections)
    simulate(recording)
    first = [{'turn': turn, 'me': a, 'opp': b, 'first': tracker.first_picker(turn, a, b)} for turn in SIDES for a in range(6) for b in range(6)]
    for case in recording.cases:
        case['marks_bans_by_hand'] = any('banned' in step.get('correct', '') for step in case['steps'])
    write_gz(folder, 'tracker', {'readings': [json.loads(text) for text in recording.readings], 'cases': recording.cases})
    folder.write_json('tests/tracker_rules.json', {'first_picker': first, 'same_match': compared, 'reads_truth': run_tests.fixture('reads_truth.json')})
    runs = lobby_runs()
    write_gz(folder, 'lobby', {'runs': runs})
    ends = [e for case in recording.cases for step in case['steps'] for e in step.get('events', ()) if e['kind'] == 'end']
    return (f"{len(recording.cases)} cases, {sum(len(c['steps']) for c in recording.cases)} steps, {len(recording.readings)} readings, "
            f"{len(ends)} ended drafts ({sum(e['complete'] for e in ends)} complete), {len(compared)} match comparisons, {len(runs)} lobby runs, "
            f"{sum(c['marks_bans_by_hand'] for c in recording.cases)} cases mark a ban by hand")


def phrase(key, **values):
    return f'\x02{json.dumps([key, [str(values[name]) for name in WORDS[key]["args"]]])}\x03'


def phrases(text):
    if re.sub('\x02.*?\x03', '', text).strip():
        raise ValueError(f'text without a key: {text!r}')
    return [{'key': key, 'args': args} for key, args in map(json.loads, re.findall('\x02(.*?)\x03', text))]


def one_phrase(text):
    found = phrases(text)
    if len(found) > 1:
        raise ValueError(f'more than one text: {text!r}')
    return found[0] if found else None


def advice_row(adviser, kind, row):
    if kind == 'preban':
        return {'hero': row['hero'], 'first': row['first'], 'second': row['second'], 'first_text': f"{row['first']:.0%}",
                'second_text': f"{row['second']:.0%}"}
    out = {'hero': row['hero'], 'share': row['share'], 'win_change': row['win_change'], 'matches': row['matches'],
           'sample': advisor.sample_key(row['matches']) or None, 'win_change_text': f"{row['win_change'] * 100:+.1f}"}
    if kind == 'ban':
        return {**out, 'win': row['win'], 'win_text': f"{row['win']:.0%}", 'reason': one_phrase(advisor.ban_reason(adviser, row))}
    return {**out, 'ban_rate': row['ban_rate'], 'threat': advisor.threat_key(row['win_change']), 'top_reason': one_phrase(advisor.top_reason(adviser, row)),
            'reasons': [{'kind': why, 'hero': hero, 'matches': n, 'win_rate': rate} for why, hero, n, rate in row['reasons']]}


def expected_advice(adviser, d):
    with mock.patch.object(advisor, 't', phrase):
        v = advisor.view(adviser, d)
        out = {'kind': v['kind'], 'title': one_phrase(v['title']), 'lead': one_phrase(v['lead']), 'notes': phrases(v['note']),
               'rows': [advice_row(adviser, v['kind'], row) for row in v['rows']]}
        if v['kind'] in ('pick', 'opp_pick'):
            out.update(pairs=v['pairs'], mates=v['mates'], mates_title=one_phrase(v['mates_title']), replies=v['replies'],
                       warn_prebans=v['warn_prebans'])
        if v['kind'] == 'ban':
            out['risk'] = v['risk']
    if v['kind'] == 'prepare':
        raise ValueError('this board belongs to the page the phone does not have')
    if d is not None:
        out.update(next_turn=advisor.next_turn(d), unread=advisor.unread(d), win_chance=advisor.win_chance(adviser, d))
    return out


UNKNOWN_HERO = 'c9999'


class Boards:
    def __init__(self):
        self.adviser, self.rng, self.cases = advisor.Advisor(), np.random.default_rng(SEED), []
        self.newcomers = sorted(set(self.adviser.info) - set(self.adviser.codes)) or [UNKNOWN_HERO]
        self.played = np.asarray(self.adviser.m['n_hero'][0], float)

    def draw(self, chance, gone, count=1):
        chance = np.array(chance, float)
        chance[self.adviser._ids(gone)] = 0
        return [self.adviser.codes[h] for h in self.rng.choice(self.adviser.n, count, replace=False, p=chance / chance.sum())]

    def context(self, name):
        a, rng = self.adviser, self.rng
        out = {'my_grade': None, 'opp_grade': None, 'rule': None, 'owned': []}
        if 'ranks' in name:
            out.update(my_grade=str(rng.choice(a.grades)), opp_grade=str(rng.choice(a.grades)))
        if 'rule' in name:
            out['rule'] = str(rng.choice(a.rules))
        if 'own' in name:
            out['owned'] = sorted(self.draw(self.played + 50, (), int(rng.choice((8, 40, 150)))))
        return out

    def played_draft(self, first, steps, context):
        a = self.adviser
        self.use(context)
        d = Draft(0)
        d.correct('first_pick', first)
        prebans = self.draw(np.asarray(a.m['preban'], float).max(0) + 1e-4, (), 4)
        for i, hero in enumerate(prebans):
            d.correct(('preban', SIDES[i // 2], i % 2), hero)
        for role, slot in train.ORDER[:steps]:
            side = first if role == 0 else other(first)
            mine, theirs = (a._ids(d.picks[s]) for s in (side, other(side)))
            share = a._shares(role, mine, theirs, a._ids(prebans), slot, a.grade[side])
            d.correct(('pick', side, slot), self.draw(np.where(share >= np.sort(share)[-40], share, 0), ())[0])
        if steps < 10:
            role = train.ORDER[steps][0]
            d.stage = 'my_turn' if (role == 0) == (first == 'me') else 'opp_turn'
        else:
            d.stage = 'ban'
        return d

    def use(self, context):
        self.adviser.set_context(context['my_grade'], context['opp_grade'], context['rule'])
        self.adviser.set_owned(context['owned'])

    def add(self, name, d, context):
        self.use(context)
        board = d and {'first_pick': d.first_pick, 'picks': {s: list(d.picks[s]) for s in SIDES}, 'prebans': d.prebans, 'banned': dict(d.banned),
                       'stage': d.stage, 'read_at': d.last, 'changed_at': d.changed, 'upcoming': d.upcoming}
        self.cases.append({'name': name, 'context': context, 'board': board, 'expected': expected_advice(self.adviser, d)})

    def add_every_step(self):
        for first in SIDES:
            for steps in range(11):
                for name in ('plain', 'ranks', 'rule', 'own', 'ranks rule', 'ranks rule own'):
                    for n in range(BOARDS_PER_STEP):
                        context = self.context(name)
                        self.add(f'{first} first, {steps} picks, {name} {n + 1}', self.played_draft(first, steps, context), context)

    def add_before_the_draft(self):
        for name in ('plain', 'ranks rule'):
            context = self.context(name)
            self.add(f'no draft, {name}', None, context)
            for first in (None, *SIDES):
                d = Draft(0)
                d.upcoming, d.label_first = True, first
                self.add(f'upcoming, first {first}, {name}', d, context)
        d = Draft(0)
        d.correct('first_pick', 'me')
        self.add('nothing known but who picks first', d, self.context('plain'))
        for stage in ('my_turn', 'opp_turn'):
            d = Draft(0)
            d.stage = stage
            self.add(f'{stage}, first pick not known', d, self.context('plain'))

    def add_with_holes(self):
        for n in range(80):
            context = self.context(('plain', 'own', 'ranks rule own', 'ranks')[n % 4])
            steps, first = int(self.rng.integers(1, 11)), SIDES[n // 4 % 2]
            d = self.played_draft(first, steps, context)
            for side in SIDES:
                for i in range(5):
                    if d.picks[side][i] and self.rng.random() < 0.25:
                        d.correct(('pick', side, i), None if self.rng.random() < 0.7 else str(self.rng.choice(self.newcomers)))
                for i in range(2):
                    if self.rng.random() < 0.3:
                        d.correct(('preban', side, i), str(self.rng.choice(self.newcomers)) if self.rng.random() < 0.3 else None)
            d.stage = str(self.rng.choice(('my_turn', 'opp_turn', 'ban'))) if n % 3 == 0 else d.stage
            d.changed, d.last = 10.0, 10.0 + float(self.rng.choice((0.5, 2.0, 2.25, 9.0)))
            if n % 10 == 9:
                d.fixed.pop('first_pick')
            self.add(f'holes {n + 1}', d, context)

    def add_special(self):
        for first in SIDES:
            for steps in (1, 3, 4, 5, 8):
                d = self.played_draft(first, steps, self.context('plain'))
                taken = [h for s in SIDES for h in (*d.picks[s], *d.prebans[s]) if h]
                self.add(f'{first} first, {steps} picks, no hero of the list fits', d, {**self.context('plain'), 'owned': sorted(taken)})
            for banned in ((1, None), (None, 3), (0, None)):
                d = self.played_draft(first, 10, self.context('plain'))
                for side, card in zip(SIDES, banned):
                    d.correct(('banned', side), card)
                self.add(f'{first} first, ten picks, banned {banned}', d, self.context('plain'))

    def add_rare_heroes(self):
        games, plain = self.adviser.m['n_hero'][0], self.context('plain')
        never, seldom = games < advisor.MIN_PAIR, (games >= advisor.MIN_PAIR) & (games < advisor.MIN_DETAIL)
        for first in SIDES:
            for name, heroes in (('fewer than 30', never), ('30 to 99', seldom)):
                own = {**plain, 'owned': sorted(self.adviser.codes[h] for h in np.flatnonzero(heroes))}
                for steps in range(10):
                    d = self.played_draft(first, steps, plain)
                    if d.stage == 'my_turn':
                        self.add(f'{first} first, {steps} picks, own list of heroes with {name} matches', d, own)
            for n in range(4):
                d = self.played_draft(first, 10, plain)
                for card, heroes in ((0, never), (3, seldom)):
                    d.correct(('pick', 'opp', card), str(self.rng.choice(np.array(self.adviser.codes)[heroes])))
                self.add(f'{first} first, ten picks, the opponent has rare heroes {n + 1}', d, plain)


def write_advisor(folder):
    i18n.set_language('en')
    boards = Boards()
    boards.add_every_step()
    boards.add_before_the_draft()
    boards.add_with_holes()
    boards.add_special()
    boards.add_rare_heroes()
    samples = {row.get('sample') for case in boards.cases for row in case['expected']['rows']}
    if not {'sample_none', 'sample_low'} <= samples:
        raise ExportError(f'no board shows a small sample: {samples}')
    write_gz(folder, 'advisor', {'cases': boards.cases})
    kinds = [case['expected']['kind'] for case in boards.cases]
    return f'{len(kinds)} boards {({kind: kinds.count(kind) for kind in dict.fromkeys(kinds)})}'


def watch_runs():
    before = (('screens/flat_0', 4), ('screens/vs_0', 8), ('screens/preban', 8), ('screens/empty_board', 4))
    after = (('screens/flat_0', 60),)
    for size in ('1280x720', '2400x1080'):
        draft = tuple((f'vision/{name.split(".")[0]}_{size}_canon', 12) for name in FIXTURES)
        yield f'draft only {size}', (*draft, *after)
        yield f'from the VS screen {size}', (*before, *draft, *after)
        filled = (('pick', 'opp', 2), 'c2071'), (('pick', 'opp', 4), 'c5190')
        yield f'two cards corrected at the final ban {size}', (*draft[:3], (*draft[2], filled), *after)
    yield 'lobby without a draft', (*before, ('screens/flat_0', 190), ('screens/vs_1', 6))


def write_watch(folder, reader):
    adviser, runs = advisor.Advisor(), []
    for name, plan in watch_runs():
        with tempfile.TemporaryDirectory() as logs, mock.patch.object(vision.DraftVision, '__init__',
                                                                              lambda self: self.__dict__.update(reader.__dict__)):
            recorder = watch.Recorder(logs, lambda text: None, looks=os.path.join(logs, 'looks.json'), ask_pictures=False)
            t, steps, shown = 0.0, [], None
            for picture, count, *corrections in plan:
                for key, value in (*corrections, ())[0]:
                    recorder.tracker.draft.correct(key, value)
                    steps.append({'correct': slot_name(key), 'value': value})
                img = decode(np.fromfile(folder.path(f'tests/{picture}.png'), np.uint8).tobytes())
                for _ in range(count):
                    t += watch.ACTIVE
                    fast = recorder.feed(t, img)
                    d, lobby = recorder.tracker.draft, recorder.lobby
                    board = d
                    if lobby and d is None:
                        board = Draft(0)
                        board.upcoming, board.label_first = True, lobby.first_pick
                    ready = d is not None and advisor.finished(d)
                    advice = {'kind': 'prepare'} if ready else expected_advice(adviser, board)
                    step = {'t': t, 'picture': picture + '.png', 'fast': fast, 'stage': d and d.stage, 'drafting': d is not None,
                            'first_pick': board and board.first_pick, 'rank': d.rank if d else lobby and lobby.rank,
                            'lobby': lobby and lobby.screen, 'time_left': d and tracker.time_left(d, t)}
                    if advice != shown:
                        step['advice'] = shown = advice
                    steps.append(step)
        runs.append({'name': name, 'steps': steps})
    folder.write_json('tests/watch.json', {'runs': runs})
    return f"{len(runs)} runs, {sum(len(run['steps']) for run in runs)} steps"
