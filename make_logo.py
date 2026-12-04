"""Dựng assets/arkysuite.ico, docs/logo.png và docs/favicon.png từ assets/logo.svg, assets/arky_*.png từ docs/arky.svg bằng Edge (chạy ẩn). Cần OpenCV: draft-helper/.venv/Scripts/python.exe make_logo.py"""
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


def render(svg):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        page, out = os.path.join(tmp, 'logo.html'), os.path.join(tmp, 'logo.png')
        with open(page, 'w', encoding='utf-8') as f:
            f.write('<meta charset="utf-8"><style>body{margin:0}svg{display:block}</style>' + svg)
        subprocess.run([EDGE, '--headless=new', '--disable-gpu', '--no-first-run', '--user-data-dir=' + os.path.join(tmp, 'edge'),
                        '--default-background-color=00000000', '--force-device-scale-factor=1', f'--window-size={S},{S}',
                        '--screenshot=' + out, pathlib.Path(page).as_uri()], timeout=60, capture_output=True)
        for _ in range(50):                         # Edge có lúc trả về trước khi ghi xong ảnh
            if os.path.exists(out) and os.path.getsize(out):
                break
            time.sleep(0.2)
        time.sleep(0.5)
        return cv2.imread(out, cv2.IMREAD_UNCHANGED)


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


if __name__ == '__main__':
    with open(os.path.join(HERE, 'assets', 'logo.svg'), encoding='utf-8') as f:
        svg = f.read()
    large = render(svg)
    medium, small = (render(svg.replace('id="large"', 'id="large" display="none"').replace(f'id="{part}" display="none"', f'id="{part}"')) for part in ('medium', 'small'))
    with open(os.path.join(HERE, 'assets', 'arkysuite.ico'), 'wb') as f:
        f.write(ico([shrink(small if n <= 24 else medium if n <= 48 else large, n) for n in SIZES]))
    cv2.imwrite(os.path.join(HERE, 'docs', 'logo.png'), shrink(large, 256))
    cv2.imwrite(os.path.join(HERE, 'docs', 'favicon.png'), shrink(medium, 96))
    with open(os.path.join(HERE, 'docs', 'arky.svg'), encoding='utf-8') as f:
        arky = render(f.read().replace('width="540" height="535"', f'width="{S}" height="{S}"'))
    for n in (144, 180, 216, 288):                      # ARKY_SIZES trong hub.py
        cv2.imwrite(os.path.join(HERE, 'assets', f'arky_{n}.png'), shrink(arky, n))
