"""Art in assets/art: wide = pick card portrait ({code}_l.png, 89 px high; skins {code}_sNN_l.png),
round = Pre-Ban icon ({code}_s.png, 112x112). Source: community repo CeciliaBot/E7Assets-Temp."""
import json
import os
import sys

import cv2
import numpy as np

import stove
import sys as _sys

_SHARED = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'shared')
if _SHARED not in _sys.path:
    _sys.path.append(_SHARED)
import hero_art  # noqa: E402

DATA = stove.DATA
ART = os.path.join(DATA, 'assets', 'art')
HEROES = os.path.join(DATA, 'assets', 'heroes.json')
ITEMS = os.path.join(DATA, 'assets', 'items.json')
TREE_URL = hero_art.TREE_URL
RAW_URL = hero_art.RAW_URL
OFFICIAL = hero_art.OFFICIAL
HERO_URL = hero_art.HERO_URL
ITEM_URL = {'artifacts': OFFICIAL + 'gameRecord/epic7/epic7_artifact.json', 'sets': OFFICIAL + 'gameRecord/epic7/epic7_equip.json'}
ITEM_ART = {'artifacts': OFFICIAL + 'event/live/epic7/guide/wearingStatus/images/artifact/{}_ico.png',
            'sets': OFFICIAL + 'event/live/epic7/guide/wearingStatus/images/sets/{}.png'}
MAX_BYTES = hero_art.MAX_BYTES
CODE_RE = hero_art.CODE_RE
FILE_RE = hero_art.FILE_RE


def fetch(url, timeout=60, max_bytes=None):
    return hero_art.fetch(url, timeout=timeout, max_bytes=MAX_BYTES if max_bytes is None else max_bytes)


def save_picture(url, path, timeout=60):
    """Writes to disk only when the content really is an image."""
    return hero_art.save_picture(url, path, timeout, fetch_fn=fetch)


get_all = hero_art.get_all
_hero_entry = hero_art.hero_entry


def update_heroes(log=print):
    return hero_art.update_heroes(heroes_file=HEROES, log=log, fetch_fn=fetch)


def update(log=print, progress=lambda part: None):
    n_heroes = update_heroes(log=lambda _: None)
    jobs = []
    for node in json.loads(fetch(TREE_URL))['tree']:
        m = FILE_RE.match(node['path'])
        if not m:
            continue
        code, kind = m.group(1), {'l': 'wide', 's': 'round'}[m.group(2)]
        if kind == 'round' and '_s' in code:
            continue
        path = os.path.join(ART, kind, code + '.png')
        if not os.path.exists(path):
            jobs.append((RAW_URL + os.path.basename(node['path']), path))
    for kind in ('wide', 'round'):
        os.makedirs(os.path.join(ART, kind), exist_ok=True)

    get_all(jobs, lambda job: save_picture(*job), progress)
    log(f'{n_heroes} heroes, {len(jobs)} new pictures')
    return len(jobs)


def update_items(log=print, progress=lambda part: None):
    items, jobs = {}, []
    for kind, url in ITEM_URL.items():
        items[kind] = {x['code']: x['name'].removesuffix(' Set') for x in json.loads(fetch(url))['en']
                       if x['name'] and CODE_RE.fullmatch(x['code'])}
        os.makedirs(os.path.join(ART, kind), exist_ok=True)
        for code in sorted(items[kind]):
            path = os.path.join(ART, kind, code + '.png')
            if not os.path.exists(path):
                jobs.append((ITEM_ART[kind].format(code), path))

    def get(job):
        try:
            save_picture(*job, 20)
        except (OSError, ValueError):
            return False
        return True

    new = sum(get_all(jobs, get, progress))
    with open(ITEMS, 'w', encoding='utf-8') as f:
        json.dump(items, f, ensure_ascii=False, indent=1, sort_keys=True)
    log(f"{len(items['artifacts'])} artifacts, {len(items['sets'])} sets, {new} new pictures")


def item_names():
    """{'artifacts': {code: name}, 'sets': {code: name}}; empty if not downloaded yet."""
    try:
        with open(ITEMS, encoding='utf-8') as f:
            return json.load(f)
    except OSError:
        return {'artifacts': {}, 'sets': {}}


def hero_info():
    """{code: {name, element, role, stars?}}"""
    return hero_art.hero_info(heroes_file=HEROES, shipped_file=os.path.join(stove.HERE, 'assets', 'heroes.json'))


def hero_names():
    return {code: h['name'] for code, h in hero_info().items()}


def load_kind(kind):
    """[(code without skin suffix, BGRA image)] in file name order."""
    folder = os.path.join(ART, kind)
    out = []
    for name in sorted(os.listdir(folder)):
        if not name.endswith('.png'):
            continue
        img = cv2.imdecode(np.fromfile(os.path.join(folder, name), np.uint8), cv2.IMREAD_UNCHANGED)
        if img.ndim == 2:
            img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGRA)
        elif img.shape[2] == 3:
            img = cv2.cvtColor(img, cv2.COLOR_BGR2BGRA)
        out.append((name[:5], img))
    return out


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    update()
    update_items()
