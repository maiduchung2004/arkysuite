"""Dựng assets/arkysuite.ico, docs/logo.png và docs/favicon.png từ assets/logo.svg, assets/arky_*.png (cả bộ biểu cảm arky_<mood>_*.png) và hai lớp icon Android mipmap-*/ic_launcher_{foreground,monochrome}.png từ assets/arky.svg bằng Edge (chạy ẩn). Cần OpenCV: draft-helper/.venv/Scripts/python.exe make_logo.py"""
import os
import pathlib
import struct
import subprocess
import tempfile
import time

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
EDGE = os.path.join(os.environ['ProgramFiles(x86)'], 'Microsoft', 'Edge', 'Application', 'msedge.exe')
SIZES, S = (16, 20, 24, 32, 40, 48, 64, 128, 256), 1024
ANDROID_RES = os.path.join(HERE, 'android', 'app', 'src', 'main', 'res')
ANDROID_SIZES, ANDROID_SCALE = {'mdpi': 108, 'hdpi': 162, 'xhdpi': 216, 'xxhdpi': 324, 'xxxhdpi': 432}, 0.58


def render(svg):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        page, out = os.path.join(tmp, 'logo.html'), os.path.join(tmp, 'logo.png')
        with open(page, 'w', encoding='utf-8') as f:
            f.write('<meta charset="utf-8"><style>body{margin:0}svg{display:block}</style>' + svg)
        subprocess.run([EDGE, '--headless=new', '--disable-gpu', '--no-first-run', '--user-data-dir=' + os.path.join(tmp, 'edge'),
                        '--default-background-color=00000000', '--force-device-scale-factor=1', f'--window-size={S},{S}',
                        '--screenshot=' + out, pathlib.Path(page).as_uri()], timeout=60, capture_output=True)
        for _ in range(50):
            if os.path.exists(out) and os.path.getsize(out):
                break
            time.sleep(0.2)
        time.sleep(0.5)
        return cv2.imdecode(np.fromfile(out, np.uint8), cv2.IMREAD_UNCHANGED)


def shrink(picture, n):
    a = picture[..., 3:].astype(np.float32) / 255
    small = cv2.resize(np.dstack([picture[..., :3] * a, a * 255]), (n, n), interpolation=cv2.INTER_AREA)
    small[..., :3] /= np.maximum(small[..., 3:] / 255, 1e-3)
    return small.clip(0, 255).astype(np.uint8)


def ico(pictures):
    """Cỡ tới 64 lưu dạng BMP (mọi chương trình đọc được), cỡ lớn lưu PNG cho nhẹ."""
    head, body = struct.pack('<3H', 0, 1, len(pictures)), b''
    for p in pictures:
        n = len(p)
        if n > 64:
            data = cv2.imencode('.png', p)[1].tobytes()
        else:
            data = struct.pack('<3I2H6I', 40, n, 2 * n, 1, 32, 0, 0, 0, 0, 0, 0) + p[::-1].tobytes() + bytes((n + 31) // 32 * 4 * n)
        head += struct.pack('<4B2H2I', n % 256, n % 256, 0, 0, 1, 32, len(data), 6 + 16 * len(pictures) + len(body))
        body += data
    return head + body


def launcher_layers(picture, n):
    ys, xs = np.nonzero(picture[..., 3] > 8)
    (cx, cy), _ = cv2.minEnclosingCircle(np.column_stack([xs, ys]).astype(np.float32))
    side = round(np.ptp(xs) / ANDROID_SCALE)
    move = np.float32([[1, 0, side / 2 - round(cx)], [0, 1, side / 2 - round(cy)]])
    foreground = shrink(cv2.warpAffine(picture, move, (side, side), flags=cv2.INTER_NEAREST), n)
    monochrome = np.full_like(foreground, 255)
    monochrome[..., 3] = foreground[..., 3]
    return {'foreground': foreground, 'monochrome': monochrome}


INK = '#16325c'
SPARK = (f'<path d="M0 -34 C4 -10 10 -4 34 0 C10 4 4 10 0 34 C-4 10 -10 4 -34 0 C-10 -4 -4 -10 0 -34 Z" fill="#ffe75c" stroke="{INK}" '
         'stroke-width="5" stroke-linejoin="round" transform="translate({x} {y}) scale({s})"/>')


def moods(svg):
    """Bộ biểu cảm của Arky cho cửa sổ chung, đổi mắt / miệng của assets/arky.svg: idle (như cũ), happy (mắt cười, đã là bản mới
    nhất), update (sao lấp lánh, có bản mới), sad (lông mày cụp, miệng mếu, giọt nước mắt: tool dừng vì lỗi, không kiểm tra được)."""
    a, b = svg.index('    <path d="M516 400'), svg.index('    <path d="M508 506')
    c, d = svg.index('    <path d="M641 484'), svg.index('  </g>\n</svg>')
    eyes, mouth = svg[a:b], svg[c:d]
    tear = (f'<path d="M520 508 C512 524 506 536 506 546 C506 560 516 568 528 568 C540 568 548 558 546 546 C544 534 532 522 520 508 Z" '
            f'fill="#a8dcff" stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>')
    faces = {
        'idle': (eyes, mouth),
        'happy': (f'<path d="M514 470 C528 432 574 426 594 466 M731 450 C744 414 786 410 801 446" fill="none" stroke="{INK}" '
                  'stroke-width="12" stroke-linecap="round"/>\n', mouth),
        'update': (eyes + ''.join(SPARK.format(x=x, y=y, s=s) for x, y, s in ((455, 335, 1.3), (410, 430, .8), (880, 300, 1.1))) + '\n',
                   mouth),
        'sad': (eyes + f'<path d="M512 396 C534 388 558 380 584 376 M728 362 C748 360 768 366 786 378" fill="none" stroke="{INK}" '
                'stroke-width="10" stroke-linecap="round"/>' + tear + '\n',
                f'<path d="M646 536 C660 512 694 506 712 526" fill="none" stroke="{INK}" stroke-width="10" stroke-linecap="round"/>\n'),
    }
    return {mood: svg[:a] + e + svg[b:c] + m + svg[d:] for mood, (e, m) in faces.items()}


if __name__ == '__main__':
    with open(os.path.join(HERE, 'assets', 'logo.svg'), encoding='utf-8') as f:
        svg = f.read()
    large = render(svg)
    medium, small = (render(svg.replace('id="large"', 'id="large" display="none"').replace(f'id="{part}" display="none"', f'id="{part}"')) for part in ('medium', 'small'))
    with open(os.path.join(HERE, 'assets', 'arkysuite.ico'), 'wb') as f:
        f.write(ico([shrink(small if n <= 24 else medium if n <= 48 else large, n) for n in SIZES]))
    cv2.imencode('.png', shrink(large, 256))[1].tofile(os.path.join(HERE, 'docs', 'logo.png'))
    cv2.imencode('.png', shrink(medium, 96))[1].tofile(os.path.join(HERE, 'docs', 'favicon.png'))
    with open(os.path.join(HERE, 'docs', 'favicon.ico'), 'wb') as f:
        f.write(ico([shrink(small if n <= 24 else medium, n) for n in (16, 32, 48)]))
    with open(os.path.join(HERE, 'assets', 'arky.svg'), encoding='utf-8') as f:
        arky = f.read()
    for mood, face in moods(arky).items():
        picture = render(face.replace('width="540" height="535"', f'width="{S}" height="{S}"'))
        if mood == 'idle':
            for density, n in ANDROID_SIZES.items():
                for layer, image in launcher_layers(picture, n).items():
                    cv2.imencode('.png', image)[1].tofile(os.path.join(ANDROID_RES, f'mipmap-{density}', f'ic_launcher_{layer}.png'))
        for n in (144, 180, 216, 288):
            cv2.imencode('.png', shrink(picture, n))[1].tofile(os.path.join(HERE, 'assets', f'arky_{n}.png' if mood == 'idle' else f'arky_{mood}_{n}.png'))
