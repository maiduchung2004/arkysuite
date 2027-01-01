"""Cut screen markers from local calibration captures."""

import argparse
from pathlib import Path

import cv2

from vision import MARKERS, ROOT, read_image, to_base


def build(calib, common, output):
    output.mkdir(parents=True, exist_ok=True)
    repeat = ROOT.parent / 'auto-repeat-battle' / 'calib' / calib.name
    sources = {'popup_date_changed': common, 'connection_error_retry': common, 'tap_close_friendship': repeat}
    for name, (state, (x0, y0, x1, y1), _) in MARKERS.items():
        source = sources.get(state, calib)
        size = '1920x1080' if state in ('popup_date_changed', 'popup_purchase_flags_friendship') else '960x540'
        frame = to_base(read_image(source / f'{state}_{size}.png'))
        ok, encoded = cv2.imencode('.png', frame[y0:y1, x0:x1])
        if not ok:
            raise ValueError(f'Could not encode {name}')
        encoded.tofile(output / f'{name}.png')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    version = 'epic_seven_1.0.1057'
    build(ROOT / 'calib' / version, ROOT.parent / 'calib' / 'game_common' / version, args.output)


if __name__ == '__main__':
    main()
