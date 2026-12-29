import argparse
import hashlib
import io
import json
import os
import re
import struct
import subprocess
import sys
import time
import zipfile

import cv2
import numpy as np

import advisor
import art
import screens
import vision

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), 'android', 'draft-data')
PUBLISH = os.path.join(os.path.dirname(HERE), 'build', 'draft-data', 'v1')
PUBLISHED = ('info.json', 'model.bin', 'heroes.json', 'pictures.json')
MAX_ZIP = 8 * 1024 * 1024
MODEL_FORMAT, INFO_FORMAT = 1, 1
API = 'https://api.github.com/repos/CeciliaBot/E7Assets-Temp/git/'
API_PAUSE = 2.0
FOLDER = 'assets/face/'
ENDINGS = {'wide': '_l.png', 'round': '_s.png'}
ARRAY_TYPES = {'u1': 1, 'i4': 2, 'f2': 3, 'f4': 4, 'text': 5}
WIN_MODELS = ('v5_', 'v4_')
MODEL_ARRAYS = ('codes', 'grades', 'rules', 'pick', 'preban', *(k + part for k in WIN_MODELS for part in ('bias', 'hero', 'ally', 'enemy')),
                'ban_hero', 'ban_slot', 'ban_team', 'ban_other', 'n_hero', 'n_ally', 'n_enemy', 'n_bannable', 'n_banned')
OWN_FILES = {'pictures.json', 'model.bin', 'info.json'}
FIRST_STEP_TEMPLATES = 16
GRAY = np.float32([0.114, 0.587, 0.299])
ALWAYS_ZERO = tuple(k + part for k in WIN_MODELS for part in ('grade', 'grade_any', 'rule'))
USAGE = """Make the data files of the Android Draft Helper in android/draft-data/.

  python phone_export.py              ask GitHub twice which pictures exist, then write everything
  python phone_export.py --offline    no network: keep the pictures.json that is already there (without one, everything
                                      else is written and the run ends with an error)
  python phone_export.py --check      write nothing: read the files back and compare them with the PC tool
  python phone_export.py --publish    check like --check, then write latest.json and the data zip that phones download to
                                      build/draft-data/v1/ (scripts/release/publish_draft_data.py puts them on GitHub)
  python phone_export.py --publish-from-assets REPO [--publish-to DIR]
                                      build latest.json and the data zip directly from an E7Assets-Temp checkout
                                      and the trained model in data/ (used by GitHub Actions)
  python phone_export.py --check-prefilter FOLDER
                                      write nothing: read every draft picture below FOLDER (such as logs/drafts of the PC
                                      tool) as the PC does and as the phone does, and count the different answers"""


class ExportError(Exception):
    pass


class Folder:
    def __init__(self, root):
        self.root, self.names, self.changed = root, set(), 0

    def path(self, name):
        return os.path.join(self.root, *name.split('/'))

    def write(self, name, data):
        path = self.path(name)
        self.names.add(os.path.normcase(os.path.abspath(path)))
        if os.path.exists(path):
            with open(path, 'rb') as f:
                if f.read() == data:
                    return
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path + '.part', 'wb') as f:
            f.write(data)
        os.replace(path + '.part', path)
        self.changed += 1

    def write_json(self, name, value, indent=None):
        self.write(name, json_bytes(value, indent))

    def remove_others(self):
        for folder, _, names in os.walk(self.root, topdown=False):
            for name in names:
                path = os.path.join(folder, name)
                if os.path.normcase(os.path.abspath(path)) not in self.names:
                    os.remove(path)
            if folder != self.root and not os.listdir(folder):
                os.rmdir(folder)


def json_bytes(value, indent=None):
    return (json.dumps(value, ensure_ascii=False, indent=indent, separators=None if indent else (',', ':')) + '\n').encode('utf-8')


def read_bytes(path):
    with open(path, 'rb') as f:
        return f.read()


def pack_arrays(arrays):
    out = [b'E7DM', struct.pack('<HH', MODEL_FORMAT, len(arrays))]
    for name, array in arrays.items():
        array = np.asarray(array)
        kind = 'text' if array.dtype.kind == 'U' else array.dtype.str[1:]
        out.append(struct.pack('B', len(name)) + name.encode('ascii') + struct.pack('BB', ARRAY_TYPES[kind], array.ndim))
        out.append(struct.pack(f'<{array.ndim}I', *array.shape))
        if kind == 'text':
            texts = [text.encode('utf-8') for text in array.ravel().tolist()]
            out.append(b''.join(struct.pack('<H', len(text)) + text for text in texts))
        else:
            out.append(array.astype('<' + kind).tobytes())
    return b''.join(out)


def unpack_arrays(data):
    at = 0

    def take(size):
        nonlocal at
        if at + size > len(data):
            raise ExportError('array file is cut off')
        at += size
        return data[at - size:at]

    if take(4) != b'E7DM':
        raise ExportError('not an array file')
    file_format, count = struct.unpack('<HH', take(4))
    if file_format != MODEL_FORMAT:
        raise ExportError(f'array file format {file_format}')
    kinds, out = {number: kind for kind, number in ARRAY_TYPES.items()}, {}
    for _ in range(count):
        name = take(take(1)[0]).decode('ascii')
        kind, dimensions = take(2)
        shape = struct.unpack(f'<{dimensions}I', take(4 * dimensions))
        size = int(np.prod(shape, dtype=np.int64))
        if kinds[kind] == 'text':
            texts = [take(struct.unpack('<H', take(2))[0]).decode('utf-8') for _ in range(size)]
            out[name] = np.array(texts, dtype=str).reshape(shape)
        else:
            dtype = np.dtype('<' + kinds[kind])
            out[name] = np.frombuffer(take(size * dtype.itemsize), dtype).reshape(shape)
    if at != len(data):
        raise ExportError('array file has extra bytes')
    return out


def pack_image(img):
    height, width = img.shape[:2]
    channels = 1 if img.ndim == 2 else img.shape[2]
    return b'E7IM' + struct.pack('<BBHHH', 1, channels, width, height, 0) + np.ascontiguousarray(img, np.uint8).tobytes()


def model_arrays():
    with np.load(advisor.MODEL) as f:
        model = {name: f[name] for name in f.files}
    not_zero = [name for name in ALWAYS_ZERO if name in model and model[name].any()]
    if not_zero:
        raise ExportError(f"the win models now use rank or rule ({', '.join(not_zero)}): the phone leaves these arrays out")
    arrays = {name: model[name] for name in MODEL_ARRAYS}
    heroes = json.loads(read_bytes(os.path.join(os.path.dirname(advisor.MODEL), 'gear.json')))['heroes']
    for name, field in (('gear_first', 'first'), ('gear_n', 'n')):
        arrays[name] = np.array([heroes.get(str(code), {}).get(field, 0) for code in model['codes']], np.int32)
    return model, arrays


def label_images():
    if vision.CANON_H != 540:
        raise ExportError(f'the PC reads pictures {vision.CANON_H} px high, the phone 540')
    return {**vision.DraftVision().labels, **screens.ScreenReader().templates}


def local_pictures():
    out = []
    for kind, ending in ENDINGS.items():
        folder = os.path.join(art.ART, kind)
        for name in sorted(os.listdir(folder)):
            if name.endswith('.png'):
                out.append((name[:-len('.png')] + ending, read_bytes(os.path.join(folder, name))))
    return out


def git_hash(data):
    return hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest()


def ask_github():
    commit = json.loads(art.fetch(API + 'ref/heads/main'))['object']['sha']
    time.sleep(API_PAUSE)
    return commit, json.loads(art.fetch(API + f'trees/{commit}?recursive=1'))


def remote_pictures(tree):
    out = {}
    for node in tree['tree']:
        found = art.FILE_RE.match(node['path'])
        if found and not (found.group(2) == 's' and '_s' in found.group(1)):
            out[node['path'][len(FOLDER):]] = node['size'], node['sha']
    return out


def compare_pictures(local, remote):
    missing = [name for name, _ in local if name not in remote]
    changed = [name for name, data in local if name in remote and remote[name] != (len(data), git_hash(data))]
    return missing, changed, sorted(set(remote) - {name for name, _ in local})


def picture_entries(local):
    return [{'name': name, 'size': len(data), 'sha256': hashlib.sha256(data).hexdigest()} for name, data in local]


def online_picture_list(local, log):
    commit, tree = ask_github()
    missing, changed, newer = compare_pictures(local, remote_pictures(tree))
    if tree.get('truncated'):
        log('GitHub cut the file list: pictures that the PC tool does not have yet cannot be counted')
    if missing or changed:
        raise ExportError(f'update the pictures in the PC tool first: {len(missing)} not in the collection {missing[:5]}, '
                          f'{len(changed)} different {changed[:5]}')
    if newer:
        log(f'{len(newer)} pictures of the collection are not in the PC tool yet: {newer[:10]}')
    return {'commit': commit, 'files': picture_entries(local)}


def saved_picture_list(local, out):
    path = os.path.join(out, 'pictures.json')
    if not os.path.exists(path):
        return None
    saved = json.loads(read_bytes(path))
    if saved['files'] != picture_entries(local):
        raise ExportError('pictures.json does not match the pictures of the PC tool: run without --offline')
    return saved


def export(out, offline, log):
    if os.path.exists(out) and os.listdir(out) and not OWN_FILES & set(os.listdir(out)):
        raise ExportError(f'{out} holds other files, and the export would delete them: choose an empty folder')
    local = local_pictures()
    pictures = saved_picture_list(local, out) if offline else online_picture_list(local, log)
    model, arrays = model_arrays()
    packed = pack_arrays(arrays)
    folder = Folder(out)
    if pictures:
        folder.write_json('pictures.json', pictures, indent=1)
    folder.write('model.bin', packed)
    first_day, last_day = map(str, model['days'])
    folder.write_json('info.json', {'format': INFO_FORMAT, 'matches': int(model['matches']), 'first_day': first_day,
                                    'last_day': last_day, 'model_sha256': hashlib.sha256(packed).hexdigest()}, indent=1)
    folder.write('heroes.json', read_bytes(art.HEROES))
    for name, img in label_images().items():
        folder.write(f'labels/{name}.img', pack_image(img))
    icons = os.path.join(HERE, 'assets', 'icons')
    for name in sorted(os.listdir(icons)):
        folder.write(f'icons/{name}', read_bytes(os.path.join(icons, name)))
    sys.path.append(os.path.join(HERE, 'tests'))
    import phone_cases
    phone_cases.write(folder, arrays, local, log)
    folder.remove_others()
    log(f'{len(folder.names)} files in {out}, {folder.changed} written')
    if not pictures:
        raise ExportError('pictures.json is missing, so the app treats the data as not there: run once without --offline')


def check(out, log):
    problems = []

    def expect(ok, text):
        log(('ok    ' if ok else 'WRONG ') + text)
        if not ok:
            problems.append(text)

    packed = read_bytes(os.path.join(out, 'model.bin'))
    info = json.loads(read_bytes(os.path.join(out, 'info.json')))
    got = unpack_arrays(packed)
    with np.load(advisor.MODEL) as model:
        same = [name for name in MODEL_ARRAYS if name in got and got[name].dtype.kind == model[name].dtype.kind
                and got[name].shape == model[name].shape and np.array_equal(got[name], model[name])]
        expect(same == list(MODEL_ARRAYS), f'model.bin: {len(same)} of {len(MODEL_ARRAYS)} arrays equal model.npz')
        expect(not any(model[name].any() for name in ALWAYS_ZERO if name in model.files), 'rank and rule arrays of the win models are zero')
        expect([info['matches'], info['first_day'], info['last_day']] == [int(model['matches']), *map(str, model['days'])],
               f"info.json: {info['matches']} matches, {info['first_day']} to {info['last_day']}")
    _, arrays = model_arrays()
    expect(all(np.array_equal(got[name], arrays[name]) for name in ('gear_first', 'gear_n')), 'model.bin: first and n equal gear.json')
    expect(info['model_sha256'] == hashlib.sha256(packed).hexdigest(), 'info.json: SHA-256 of model.bin')
    local, path = picture_entries(local_pictures()), os.path.join(out, 'pictures.json')
    files = json.loads(read_bytes(path))['files'] if os.path.exists(path) else []
    expect(files == local, f'pictures.json: {len(files)} files, the PC tool has {len(local)} ({sum(f["size"] for f in local)} bytes)')
    expect(read_bytes(os.path.join(out, 'heroes.json')) == read_bytes(art.HEROES), 'heroes.json equals the PC file')
    labels = label_images()
    expect(sorted(os.listdir(os.path.join(out, 'labels'))) == sorted(name + '.img' for name in labels)
           and all(read_bytes(os.path.join(out, 'labels', name + '.img')) == pack_image(img) for name, img in labels.items()),
           f'labels: {len(labels)} pictures equal the ones the PC tool loads')
    if problems:
        raise ExportError(f'{len(problems)} checks failed')


def bundle(files):
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name, data in files.items():
            z.writestr(zipfile.ZipInfo(name), data, zipfile.ZIP_DEFLATED, 9)
    return out.getvalue()


def publish_files(files, to, log):
    packed = bundle(files)
    if len(packed) > MAX_ZIP:
        raise ExportError(f'the zip is {len(packed)} bytes, and the app refuses more than {MAX_ZIP}')
    digest = hashlib.sha256(packed).hexdigest()
    name = f'data-{digest[:16]}.zip'
    folder = Folder(to)
    folder.write(name, packed)
    folder.write_json('latest.json', {**json.loads(files['info.json']), 'file': name, 'size': len(packed), 'sha256': digest}, indent=1)
    folder.remove_others()
    log(f'{to}: latest.json and {name}, {len(packed)} bytes')


def publish(out, to, log):
    publish_files({name: read_bytes(os.path.join(out, name)) for name in PUBLISHED}, to, log)


def pictures_from_repo(repo_dir, min_pictures=500):
    done = subprocess.run(['git', '-C', repo_dir, 'rev-parse', 'HEAD'], capture_output=True, text=True)
    if done.returncode != 0:
        raise ExportError(f'cannot read git commit of {repo_dir}: {done.stderr.strip()}')
    commit = done.stdout.strip()
    if not re.fullmatch(r'[0-9a-f]{40}', commit):
        raise ExportError(f'invalid commit SHA in {repo_dir}: {commit!r}')
    face_dir = os.path.join(repo_dir, 'assets', 'face')
    if not os.path.isdir(face_dir):
        raise ExportError(f'missing assets/face in {repo_dir}')
    groups = {'wide': [], 'round': []}
    for name in os.listdir(face_dir):
        found = art.FILE_RE.match('assets/face/' + name)
        if not found or (found.group(2) == 's' and '_s' in found.group(1)):
            continue
        kind = 'wide' if found.group(2) == 'l' else 'round'
        groups[kind].append((found.group(1) + '.png', name))
    collected = []
    for kind in ('wide', 'round'):
        for _, name in sorted(groups[kind]):
            data = read_bytes(os.path.join(face_dir, name))
            if not data or cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_UNCHANGED) is None:
                raise ExportError(f'bad image: {name}')
            collected.append((name, data))
    if len(collected) < min_pictures:
        raise ExportError(f'too few pictures in {repo_dir}: {len(collected)} < {min_pictures}')
    return {'commit': commit, 'files': picture_entries(collected)}


def publish_from_assets(assets_repo, to, log, min_pictures=500):
    pictures = pictures_from_repo(assets_repo, min_pictures=min_pictures)
    model, arrays = model_arrays()
    packed = pack_arrays(arrays)
    got = unpack_arrays(packed)
    if set(got) != set(arrays):
        raise ExportError('model.bin round-trip key mismatch')
    for name, arr in arrays.items():
        arr = np.asarray(arr)
        if got[name].dtype.kind != arr.dtype.kind or got[name].shape != arr.shape or not np.array_equal(got[name], arr):
            raise ExportError(f'model.bin round-trip mismatch for {name}')
    first_day, last_day = map(str, model['days'])
    info = {'format': INFO_FORMAT, 'matches': int(model['matches']), 'first_day': first_day,
            'last_day': last_day, 'model_sha256': hashlib.sha256(packed).hexdigest()}
    heroes_bytes = read_bytes(art.HEROES)
    heroes = json.loads(heroes_bytes)
    if not isinstance(heroes, dict) or not heroes:
        raise ExportError('heroes.json is empty or invalid')
    publish_files({
        'info.json': json_bytes(info, indent=1),
        'model.bin': packed,
        'heroes.json': heroes_bytes,
        'pictures.json': json_bytes(pictures, indent=1),
    }, to, log)


def half_gray(patches):
    height, width = patches.shape[1] // 2, patches.shape[2] // 2
    return (patches @ GRAY)[:, :2 * height, :2 * width].reshape(len(patches), height, 2, width, 2).mean((2, 4))


class PhoneMatcher(vision.Matcher):
    def __init__(self, codes, patches, masks, reach):
        patches = np.clip(np.rint(patches), 0, 255).astype(np.float32)
        super().__init__(codes, patches, masks, reach)
        self.patches, self.masks = patches, masks
        small = half_gray(patches)
        self.small_size = height, width = small.shape[1:]
        inside = masks[:, :2 * height, :2 * width].reshape(len(codes), height, 2, width, 2).all((2, 4))
        self.small_mask = inside.reshape(len(codes), -1).astype(np.float32)
        self.small_n = self.small_mask.sum(1)
        flat = small.reshape(len(codes), -1)
        self.small_tmpl = (flat - ((flat * self.small_mask).sum(1) / self.small_n)[:, None]) * self.small_mask
        self.small_norm2 = (self.small_tmpl ** 2).sum(1)

    def first_step(self, canon, cx, cy):
        width, height = self.size
        gray = cv2.getRectSubPix(canon, (width + 2 * self.reach, height + 2 * self.reach), (cx, cy)).astype(np.float32) @ GRAY
        blocks = (gray[:-1, :-1] + gray[:-1, 1:] + gray[1:, :-1] + gray[1:, 1:]) / 4
        small_height, small_width = self.small_size
        steps = range(2 * self.reach + 1)
        windows = np.stack([blocks[y:y + 2 * small_height:2, x:x + 2 * small_width:2].ravel() for y in steps for x in steps], 1)
        total, squares = self.small_mask @ windows, self.small_mask @ windows ** 2
        spread = np.maximum(squares - total ** 2 / self.small_n[:, None], self.small_n[:, None])
        return (self.small_tmpl @ windows / np.sqrt(self.small_norm2[:, None] * spread)).max(1)

    def match(self, canon, cx, cy, known=None):
        chosen = np.zeros(len(self.codes), bool)
        chosen[np.argsort(-self.first_step(canon, cx, cy), kind='stable')[:FIRST_STEP_TEMPLATES]] = True
        chosen |= self.codes == known
        return vision.Matcher(self.codes[chosen], self.patches[chosen], self.masks[chosen], self.reach).match(canon, cx, cy, known)


def phone_reader(templates):
    reader = vision.DraftVision()
    reader.cards = {key: PhoneMatcher(*templates[vision._part_name(key)], reach=2) for key in vision.PATCH}
    reader.prebans = PhoneMatcher(*templates['preban'], reach=2)
    return reader


def draft_templates(wide, icons):
    return {**{vision._part_name(key): vision.DraftVision._card_parts(wide, *key) for key in vision.PATCH},
            'preban': vision.DraftVision._preban_parts(icons)}


def reading_slots(reading):
    slots = {f'{side} card {i + 1}': card for side in ('me', 'opp') for i, card in enumerate(reading[side])}
    slots.update({f'pre-ban {i + 1}': preban for i, preban in enumerate(reading['prebans'] or [])})
    return {slot: (found['hero'], found.get('state'), found.get('dimmed')) for slot, found in slots.items()}


def check_prefilter(root, log):
    if not os.path.isdir(root):
        raise ExportError(f'no such folder: {root}')
    pc, phone = vision.DraftVision(), phone_reader(draft_templates(art.load_kind('wide'), art.load_kind('round')))
    pictures = slots = read = different = 0
    seen = set()
    for folder, folders, names in os.walk(root):
        folders.sort()
        known = {side: [None] * 5 for side in ('me', 'opp')}
        for name in sorted(name for name in names if name.lower().endswith(('.jpg', '.png'))):
            path = os.path.join(folder, name)
            img = cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_COLOR)
            glance = None if img is None else pc.glance(img)
            if glance is None or glance[1] is None or hashlib.sha256(img.tobytes()).digest() in seen:
                continue
            seen.add(hashlib.sha256(img.tobytes()).digest())
            pictures += 1
            expected = pc.read(img, known, glance)
            answers, got = reading_slots(expected), reading_slots(phone.read(img, known, glance))
            slots += len(answers)
            read += sum(hero is not None for hero, *_ in answers.values())
            for slot, answer in answers.items():
                if got[slot] != answer:
                    different += 1
                    log(f'WRONG {os.path.relpath(path, root)} {slot}: PC {answer}, phone {got[slot]}')
            known = {side: [card['hero'] or old for card, old in zip(expected[side], known[side])] for side in known}
    log(f'{pictures} different draft pictures, {slots} cards and pre-bans, {read} read by the PC, {different} different answers')
    if not pictures:
        raise ExportError('no draft picture found')
    if different:
        raise ExportError(f'{different} different answers: the exact step needs more than {FIRST_STEP_TEMPLATES} templates')


def main():
    parser = argparse.ArgumentParser(usage=USAGE)
    parser.add_argument('--offline', action='store_true')
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--publish', action='store_true')
    parser.add_argument('--publish-from-assets', metavar='REPO')
    parser.add_argument('--publish-to', default=PUBLISH)
    parser.add_argument('--check-prefilter', metavar='FOLDER')
    parser.add_argument('--out', default=OUT)
    args = parser.parse_args()
    cv2.setNumThreads(4)
    try:
        if args.check_prefilter:
            check_prefilter(args.check_prefilter, print)
        elif args.publish_from_assets:
            publish_from_assets(args.publish_from_assets, args.publish_to, print)
        elif args.check or args.publish:
            check(args.out, print)
            if args.publish:
                publish(args.out, args.publish_to, print)
        else:
            export(args.out, args.offline, print)
    except ExportError as error:
        sys.exit(f'phone_export: {error}')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8', line_buffering=True)
    main()
