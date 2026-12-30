"""Shared hero metadata and round portrait cache used by Draft Helper and Auto Arena.

Both tools share Draft Helper's downloaded cache (`assets/heroes.json`, `assets/art/round/{code}.png`).
Arena skin round icons are stored separately in `assets/art/round_skins/{code}_sNN.png` so Draft
Helper's `assets/art/round/` cache key stays untouched.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
import os
import re

import cv2
import numpy as np

from opt_in import default_dir

TREE_URL = 'https://api.github.com/repos/CeciliaBot/E7Assets-Temp/git/trees/main?recursive=1'
RAW_URL = 'https://raw.githubusercontent.com/CeciliaBot/E7Assets-Temp/main/assets/face/'
OFFICIAL = 'https://static-pubcomm.onstove.com/'
HERO_URL = OFFICIAL + 'gameRecord/epic7/epic7_hero.json'
MAX_BYTES = 32 << 20
CODE_RE = re.compile(r'[a-z0-9_]{1,40}')
FILE_RE = re.compile(r'^assets/face/(c\d{4}(?:_s\d\d)?)_([ls])\.png$')

ELEMENTS = {'fire': 'Fire', 'ice': 'Ice', 'wind': 'Earth', 'light': 'Light', 'dark': 'Dark'}
ROLES = {'knight': 'Knight', 'warrior': 'Warrior', 'assassin': 'Thief', 'ranger': 'Ranger',
         'mage': 'Mage', 'manauser': 'Soul Weaver'}
STARS = ('3', '4', '5')
FILTERS = (('element', 'Element', tuple(ELEMENTS)),
           ('role', 'Class', tuple(ROLES)),
           ('stars', 'Grade', tuple(reversed(STARS))))

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_DRAFT_ROOT = os.path.join(_REPO_ROOT, 'draft-helper')


def hero_data_dir():
    """Shared Draft Helper data directory containing assets/heroes.json and assets/art/."""
    env = os.environ.get('ARKYSUITE_HERO_DATA')
    if env:
        return env
    return os.path.join(default_dir(), 'draft-helper')


def shipped_heroes_path():
    return os.path.join(_DRAFT_ROOT, 'assets', 'heroes.json')


def badge_icons_dir():
    return os.path.join(_DRAFT_ROOT, 'assets', 'icons')


def heroes_path(data_dir=None):
    return os.path.join(data_dir or hero_data_dir(), 'assets', 'heroes.json')


def art_dir(data_dir=None):
    return os.path.join(data_dir or hero_data_dir(), 'assets', 'art')


def round_dir(data_dir=None):
    return os.path.join(art_dir(data_dir), 'round')


def round_skins_dir(data_dir=None):
    return os.path.join(art_dir(data_dir), 'round_skins')


def round_icon_path(code, data_dir=None):
    if not code or not CODE_RE.fullmatch(code):
        return ''
    return os.path.join(round_dir(data_dir), code + '.png')


def skin_round_paths(code, data_dir=None):
    """Sorted list of downloaded skin round icons for `code` (from assets/art/round_skins/)."""
    folder = round_skins_dir(data_dir)
    if not code or not CODE_RE.fullmatch(code) or not os.path.isdir(folder):
        return []
    prefix = code + '_s'
    return [os.path.join(folder, name) for name in sorted(os.listdir(folder))
            if name.startswith(prefix) and name.endswith('.png')]


def read_bgra(path):
    try:
        img = cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_UNCHANGED)
    except (OSError, cv2.error):
        return None
    if img is None:
        return None
    if img.ndim == 2:
        return cv2.cvtColor(img, cv2.COLOR_GRAY2BGRA)
    if img.shape[2] == 3:
        return cv2.cvtColor(img, cv2.COLOR_BGR2BGRA)
    return img


def load_round_icon(code, data_dir=None):
    path = round_icon_path(code, data_dir)
    return read_bgra(path) if path and os.path.isfile(path) else None


def load_hero_round_variants(code, data_dir=None):
    """Returns [(variant_id, BGRA)] for `code` (base icon first, then any cached skin icons)."""
    out = []
    base = load_round_icon(code, data_dir)
    if base is not None:
        out.append((code, base))
    for path in skin_round_paths(code, data_dir):
        img = read_bgra(path)
        if img is not None:
            out.append((os.path.splitext(os.path.basename(path))[0], img))
    return out


def fetch(url, timeout=60, max_bytes=None):
    import urllib.request
    limit = MAX_BYTES if max_bytes is None else max_bytes
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    chunks, total = [], 0
    with urllib.request.urlopen(req, timeout=timeout) as r:
        while total <= limit:
            chunk = r.read(min(1 << 20, limit + 1 - total))
            if not chunk:
                break
            chunks.append(chunk)
            total += len(chunk)
    if total > limit:
        raise ValueError('too large: ' + url)
    return b''.join(chunks)


def save_picture(url, path, timeout=60, fetch_fn=fetch):
    """Writes to disk only when the content really is an image."""
    data = fetch_fn(url, timeout)
    if not data or cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_UNCHANGED) is None:
        raise ValueError('not an image: ' + url)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + '.part', 'wb') as f:
        f.write(data)
    os.replace(path + '.part', path)


def get_all(jobs, get, progress):
    if not jobs:
        return []
    out = []
    with ThreadPoolExecutor(6) as pool:
        for got in pool.map(get, jobs):
            out.append(got)
            progress(len(out) / len(jobs))
    return out


def hero_entry(h):
    entry = {'name': h['name'], 'element': h['attribute_cd'], 'role': h['job_cd']}
    grade = h.get('grade')
    if type(grade) is not bool and str(grade) in ('3', '4', '5'):
        entry['stars'] = int(grade)
    return entry


def update_heroes(heroes_file=None, log=print, fetch_fn=fetch):
    target = heroes_file or heroes_path()
    heroes = {h['code']: hero_entry(h) for h in json.loads(fetch_fn(HERO_URL))['en']}
    if not heroes:
        raise ValueError('empty hero list')
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target + '.part', 'w', encoding='utf-8') as f:
        json.dump(heroes, f, ensure_ascii=False, indent=1, sort_keys=True)
    os.replace(target + '.part', target)
    log(f'{len(heroes)} heroes')
    return len(heroes)


def update_round_art(data_dir=None, log=print, progress=lambda part: None, include_skins=True, fetch_fn=fetch):
    """Download heroes.json + base round icons (shared with Draft Helper) and optional skin round icons."""
    base_dir = data_dir or hero_data_dir()
    n_heroes = update_heroes(heroes_file=heroes_path(base_dir), log=lambda _: None, fetch_fn=fetch_fn)
    r_dir = round_dir(base_dir)
    s_dir = round_skins_dir(base_dir)
    os.makedirs(r_dir, exist_ok=True)
    if include_skins:
        os.makedirs(s_dir, exist_ok=True)
    jobs = []
    for node in json.loads(fetch_fn(TREE_URL))['tree']:
        m = FILE_RE.match(node['path'])
        if not m or m.group(2) != 's':
            continue
        code = m.group(1)
        if '_s' in code:
            if not include_skins:
                continue
            path = os.path.join(s_dir, code + '.png')
        else:
            path = os.path.join(r_dir, code + '.png')
        if not os.path.exists(path):
            jobs.append((RAW_URL + os.path.basename(node['path']), path))
    get_all(jobs, lambda job: save_picture(*job, fetch_fn=fetch_fn), progress)
    log(f'{n_heroes} heroes, {len(jobs)} new pictures')
    return len(jobs)


def hero_info(heroes_file=None, shipped_file=None):
    """{code: {name, element, role, stars?}} with fallback to shipped Draft Helper metadata for stars."""
    target = heroes_file or heroes_path()
    with open(target, encoding='utf-8') as f:
        heroes = json.load(f)
    if any('stars' not in h for h in heroes.values()):
        fallback_path = shipped_file or shipped_heroes_path()
        if os.path.normcase(os.path.abspath(fallback_path)) != os.path.normcase(os.path.abspath(target)):
            try:
                with open(fallback_path, encoding='utf-8') as f:
                    fallback = json.load(f)
            except (OSError, ValueError):
                fallback = {}
            for code, h in heroes.items():
                if 'stars' not in h and (stars := fallback.get(code, {}).get('stars')) is not None:
                    h['stars'] = stars
    return heroes


def hero_names(heroes_file=None, shipped_file=None):
    return {code: h['name'] for code, h in hero_info(heroes_file, shipped_file).items()}


def has_round_icons(data_dir=None):
    folder = round_dir(data_dir)
    if not os.path.isdir(folder):
        return False
    return any(name.endswith('.png') for name in os.listdir(folder))
