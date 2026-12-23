"""Cases for the white stroke matcher (shared/bot_base.py WhiteIcon) for the Android port, without game pictures: the two
battle AUTO templates put on generated scenery, with the answers of the PC code.

    auto-repeat-battle\\.venv\\Scripts\\python.exe android\\tools\\export_white_icon.py [--out FILE]

-> android/core/src/test/resources/parity/white_icon.json (committed)
"""
import argparse
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, 'shared'))

import cv2  # noqa: E402
import numpy as np  # noqa: E402

from bot_base import WhiteIcon  # noqa: E402

TOOLS = ('auto-repeat-battle', 'auto-labyrinth')
DEFAULT_OUT = os.path.join(HERE, '..', 'core', 'src', 'test', 'resources', 'parity', 'white_icon.json')
W, H = 96, 64
REGION = (8, 0, 90, 60)
SCENERY = ('dark', 'grey', 'bright', 'white', 'steps', 'stripes', 'noise', 'bright_noise')
CASES = (
    [(s, 30, 12, 100, REGION) for s in SCENERY]
    + [(s, 30, 12, percent, REGION) for s in ('dark', 'bright', 'noise') for percent in (33, 60, 80, 85, 86, 90)]
    + [(s, x, y, 100, REGION) for s in ('steps', 'noise') for x, y in ((8, 0), (56, 0), (8, 26), (56, 26), (4, 5), (62, 30))]
    + [('noise', 30, 12, 0, REGION), ('grey', 30, 12, 0, REGION), ('steps', 30, 12, 100, (-20, -5, 200, 200)),
       ('steps', 30, 12, 100, (30, 12, 64, 46)), ('steps', 30, 12, 100, (30, 12, 50, 46)), ('grey', 30, 12, 100, (96, 0, 120, 60))]
)
HALF_CASES = [(s, 30, 12, 100, REGION, *half) for s in SCENERY for half in ((1, 0), (0, 1), (1, 1))]


def scenery(kind):
    y, x = np.mgrid[0:H, 0:W]
    flat = {'dark': 20, 'grey': 110, 'bright': 180, 'white': 235}
    if kind in flat:
        level = np.full((H, W), flat[kind])
    elif kind == 'steps':
        level = 40 + (x + y) // 16 * 20
    elif kind == 'stripes':
        level = np.where((x + 2 * y) // 9 % 2 == 0, 60, 200)
    else:
        level = (x * 7919 + y * 104729 + (x * y) % 251 * 31) % (160 if kind == 'noise' else 90) + (0 if kind == 'noise' else 120)
    return np.minimum(255, np.stack([level, level + 10, level + 20], axis=2)).astype(np.uint8)


def compose(template, kind, x, y, percent):
    picture = scenery(kind)
    h, w = min(template.shape[0], H - y), min(template.shape[1], W - x)
    spot = picture[y:y + h, x:x + w]
    np.maximum(spot, (template[:h, :w].astype(int) * percent // 100).astype(np.uint8), out=spot)
    return picture


def half_step(template, right, down):
    h, w = template.shape[:2]
    padded = np.pad(template.astype(int), ((0, 1), (0, 1), (0, 0)), 'edge')
    parts = [padded[y:y + h, x:x + w] for y in range(down + 1) for x in range(right + 1)]
    return ((sum(parts) + len(parts) // 2) // len(parts)).astype(np.uint8)


def answer(icon, picture, region):
    x0, y0, x1, y1 = max(0, region[0]), max(0, region[1]), min(W, region[2]), min(H, region[3])
    if x1 - x0 < icon.shape[1] or y1 - y0 < icon.shape[0]:
        return None
    score, white, center = icon.locate(picture, (x0, y0, x1, y1))
    return [round(score, 6), round(white, 6), *map(int, center)]


def export(tool):
    template = read_template(tool)
    icon = WhiteIcon(template)
    cases = []
    for kind, x, y, percent, region, right, down in [(*case, 0, 0) for case in CASES] + HALF_CASES:
        picture = compose(half_step(template, right, down), kind, x, y, percent)
        cases.append({'scenery': kind, 'x': x, 'y': y, 'percent': percent, 'region': list(region),
                      'right': right, 'down': down, 'md5': hashlib.md5(picture.tobytes()).hexdigest(), 'answer': answer(icon, picture, region)})
    return cases


def read_template(tool):
    return cv2.imdecode(np.fromfile(os.path.join(REPO, tool, 'assets', 'battle_auto_off.png'), np.uint8), cv2.IMREAD_COLOR)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--out', default=DEFAULT_OUT)
    out = os.path.abspath(parser.parse_args().out)
    doc = {'generator': 'android/tools/export_white_icon.py', 'w': W, 'h': H, 'tools': {tool: export(tool) for tool in TOOLS}}
    with open(out, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(doc, f)
    print(f'{sum(map(len, doc["tools"].values()))} cases -> {out}')


if __name__ == '__main__':
    main()
