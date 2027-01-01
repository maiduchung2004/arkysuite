"""Can the draft reader understand pictures from an iPhone? Reads every picture in a folder and prints what it sees.

    python iphone_check.py <folder>

Each picture is read as it is, turned by 180 degrees, and with 0 to 24 units (1/540 of the height) cut off on both
sides. The last lines show the cut and direction with the most heroes read. Makes no change to the pictures.
"""
import argparse
import os
import sys

import cv2
import numpy as np

import art
import screens
import vision
from gamewin import trimmed
from tracker import SIDES

MAX_TRIM = 24
PICTURES = ('.png', '.jpg', '.jpeg')


def load(path):
    return cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_COLOR)


def turned(img, upside_down):
    return cv2.rotate(img, cv2.ROTATE_180) if upside_down else img


def heroes_read(board):
    return 0 if board is None else sum(card['hero'] is not None for side in SIDES for card in board[side])


def trims_with_most_heroes(reader, img):
    counts = {}
    for units in range(MAX_TRIM + 1):
        cut = trimmed(img, units)
        if vision.DraftVision.fits(cut):
            counts[units] = heroes_read(reader.read(cut))
    return counts


def slot_text(slot, name):
    if slot['hero']:
        return name(slot['hero'])
    if slot.get('state') == 'empty' and slot['gain'] < vision.CARD_GAIN_MIN:
        return '-'
    return f"? {name(slot['guess'])} score {slot['score']} gap {slot['gap']}"


def describe(reader, screen_reader, img, name):
    glance = reader.glance(img)
    if glance is None:
        return [f'  portrait or too small: {img.shape[1]} x {img.shape[0]}']
    canon, stage, score = glance
    screen = screen_reader.read(canon, stage)
    lines = [f'  stage {stage} (score {score:.3f}), screen {screen["screen"]}, first pick {screen["first_pick"]}, rank {screen["rank"]}']
    board = reader.read(img, glance=glance)
    if board:
        lines += [f'  {side}: ' + ' | '.join(slot_text(card, name) for card in board[side]) for side in SIDES]
        if board['prebans']:
            lines.append('  pre-bans: ' + ' | '.join(slot_text(circle, name) for circle in board['prebans']))
    return lines


def check(folder, reader, screen_reader, name=str, out=print):
    totals = {}
    files = sorted(f for f in os.listdir(folder) if f.lower().endswith(PICTURES))
    for file in files:
        img = load(os.path.join(folder, file))
        if img is None:
            out(f'{file}: broken picture')
            continue
        out(f'{file}: {img.shape[1]} x {img.shape[0]}')
        directions = [upside_down for upside_down in (False, True) if (seen := reader.glance(turned(img, upside_down)))
                      and (seen[1] or screen_reader.read(seen[0], seen[1])['screen'])]
        for upside_down in directions or [False]:
            if upside_down:
                out('  turned by 180 degrees:')
            out('\n'.join(describe(reader, screen_reader, turned(img, upside_down), name)))
        for upside_down in directions:
            for units, count in trims_with_most_heroes(reader, turned(img, upside_down)).items():
                totals[upside_down, units] = totals.get((upside_down, units), 0) + count
    if not files:
        out('No pictures in this folder.')
        return None
    if not totals or not max(totals.values()):
        out('No hero was read at any cut or direction.')
        return None
    most = max(totals.values())
    for upside_down in (False, True):
        cuts = [units for (side, units), count in totals.items() if side == upside_down and count == most]
        if cuts:
            out(f'Most heroes ({most}) read {"turned by 180 degrees" if upside_down else "as sent"}, '
                f'cut {min(cuts)} to {max(cuts)} units on each side: {", ".join(map(str, cuts))}')
    return min((key for key, count in totals.items() if count == most), key=lambda key: (key[0], key[1]))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('folder')
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(encoding='utf-8')
    names = art.hero_names()
    found = check(args.folder, vision.DraftVision(), screens.ScreenReader(), lambda code: names.get(code, code))
    return 0 if found else 1


if __name__ == '__main__':
    raise SystemExit(main())
