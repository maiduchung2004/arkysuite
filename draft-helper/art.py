"""Ảnh tướng dùng để nhận diện: tải về assets/art và dựng thành ma trận mẫu.

- wide: ảnh dọc trên thẻ pick ({code}_l.png, cao 89 px; skin là {code}_sNN_l.png)
- round: icon tròn ở hàng Pre-Ban ({code}_s.png, 112x112)
Nguồn ảnh tướng: kho cộng đồng CeciliaBot/E7Assets-Temp. Tên tướng, tên và hình artifact, set đồ: trang lịch sử đấu
chính thức của game.

Chạy `python art.py` để tải ảnh mới sau mỗi bản cập nhật game (chỉ tải file còn thiếu).
"""
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np

import stove

DATA = stove.DATA          # thư mục dữ liệu (định nghĩa ở stove.py); bản .exe của Arkysuite: %LOCALAPPDATA%\Arkysuite\draft-helper
ART = os.path.join(DATA, 'assets', 'art')
HEROES = os.path.join(DATA, 'assets', 'heroes.json')
ITEMS = os.path.join(DATA, 'assets', 'items.json')
TREE_URL = 'https://api.github.com/repos/CeciliaBot/E7Assets-Temp/git/trees/main?recursive=1'
RAW_URL = 'https://raw.githubusercontent.com/CeciliaBot/E7Assets-Temp/main/assets/face/'
OFFICIAL = 'https://static-pubcomm.onstove.com/'
HERO_URL = OFFICIAL + 'gameRecord/epic7/epic7_hero.json'
ITEM_URL = {'artifacts': OFFICIAL + 'gameRecord/epic7/epic7_artifact.json', 'sets': OFFICIAL + 'gameRecord/epic7/epic7_equip.json'}
ITEM_ART = {'artifacts': OFFICIAL + 'event/live/epic7/guide/wearingStatus/images/artifact/{}_ico.png',
            'sets': OFFICIAL + 'event/live/epic7/guide/wearingStatus/images/sets/{}.png'}
MAX_BYTES = 32 << 20        # file lớn nhất chấp nhận tải (danh sách file của kho ảnh khoảng vài MB)
CODE_RE = re.compile(r'[a-z0-9_]{1,40}')       # mã artifact / set đồ: được dùng làm tên file
FILE_RE = re.compile(r'^assets/face/(c\d{4}(?:_s\d\d)?)_([ls])\.png$')


def fetch(url, timeout=60, max_bytes=None):
    import urllib.request        # chỉ nạp khi tải (~50 ms lúc mở tool)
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


def save_picture(url, path, timeout=60):
    """Tải một ảnh; chỉ ghi ra đĩa khi nội dung đúng là ảnh."""
    data = fetch(url, timeout)
    if not data or cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_UNCHANGED) is None:
        raise ValueError('not an image: ' + url)
    with open(path + '.part', 'wb') as f:
        f.write(data)
    os.replace(path + '.part', path)


def get_all(jobs, get, progress):
    """Chạy get cho mọi việc, vài việc cùng lúc, báo phần đã xong (0-1). Trả về danh sách kết quả."""
    out = []
    with ThreadPoolExecutor(6) as pool:
        for got in pool.map(get, jobs):
            out.append(got)
            progress(len(out) / len(jobs))
    return out


def update(log=print, progress=lambda part: None):
    """Tải tên tướng và các ảnh còn thiếu. Trả về số ảnh mới."""
    heroes = {h['code']: {'name': h['name'], 'element': h['attribute_cd'], 'role': h['job_cd']}
              for h in json.loads(fetch(HERO_URL))['en']}
    os.makedirs(os.path.dirname(HEROES), exist_ok=True)
    with open(HEROES, 'w', encoding='utf-8') as f:
        json.dump(heroes, f, ensure_ascii=False, indent=1, sort_keys=True)
    jobs = []
    for node in json.loads(fetch(TREE_URL))['tree']:
        m = FILE_RE.match(node['path'])
        if not m:
            continue
        code, kind = m.group(1), {'l': 'wide', 's': 'round'}[m.group(2)]
        if kind == 'round' and '_s' in code:      # hàng Pre-Ban không bao giờ hiện skin
            continue
        path = os.path.join(ART, kind, code + '.png')
        if not os.path.exists(path):
            jobs.append((RAW_URL + os.path.basename(node['path']), path))
    for kind in ('wide', 'round'):
        os.makedirs(os.path.join(ART, kind), exist_ok=True)

    get_all(jobs, lambda job: save_picture(*job), progress)
    log(f'{len(heroes)} heroes, {len(jobs)} new pictures')
    return len(jobs)


def update_items(log=print, progress=lambda part: None):
    """Tải tên artifact và set đồ, và các hình còn thiếu (trang chính thức chưa có hình nào thì bỏ qua hình đó)."""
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
    """{'artifacts': {code: tên}, 'sets': {code: tên}}; rỗng nếu chưa tải."""
    try:
        with open(ITEMS, encoding='utf-8') as f:
            return json.load(f)
    except OSError:
        return {'artifacts': {}, 'sets': {}}


def hero_info():
    """{code: {name, element, role}}"""
    with open(HEROES, encoding='utf-8') as f:
        return json.load(f)


def hero_names():
    return {code: h['name'] for code, h in hero_info().items()}


def load_kind(kind):
    """[(code không có hậu tố skin, ảnh BGRA)] theo thứ tự tên file."""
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
