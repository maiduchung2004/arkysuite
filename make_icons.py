"""Dựng biểu tượng tool từ hình của game và glyph Labyrinth, giữ nguyên màu và bóng như ở sảnh (assets/glyphs, xem SOURCE.md): "??" của Secret
Shop (vẽ lại thành SVG để nét ở mọi cỡ), nút Battle, nút Arena, biểu tượng trang bị và búa với đe của Idle Forge (SVG). Hình được cắt sát, đặt khít lưới điểm
ảnh, thu nhỏ rồi làm nét nhẹ theo từng cỡ. Ghi assets/{shop,repeat,draft,gear,forge,labyrinth}_{n}.png và bản cho giao diện sáng
{tên}_light_{n}.png: bỏ bóng sẵn có của hình gốc (mỗi hình đậm nhạt khác nhau) rồi thêm cùng một bóng cho cả 6 hình, để hình bạc
không bị nhạt trên nền sáng và các tool đậm nhạt như nhau (mức bóng chọn để Auto Repeat Battle trông như trước).
Cần OpenCV và Edge (dựng SVG): draft-helper/.venv/Scripts/python.exe make_icons.py"""
import os
import re

import cv2
import numpy as np

import make_logo

HERE = os.path.dirname(os.path.abspath(__file__))
SIZES = (16, 20, 24, 28, 32, 40, 48)
TOOLS = ('shop', 'repeat', 'draft', 'gear', 'forge', 'labyrinth')
SHARPEN = {16: 0.6, 20: 0.5, 24: 0.4, 28: 0.35, 32: 0.3, 40: 0.2, 48: 0.15}   # unsharp mask sau khi thu nhỏ: cỡ nhỏ mạnh hơn
PAD = 3                                         # lề trong suốt quanh hình để bóng giao diện sáng không bị cắt ở viền
SHADOW, SHADOW_ALPHA = (68, 56, 43), 0.84       # BGR: xám xanh đậm như bóng "??" ở sảnh; một mức chung cho giao diện sáng
HALO = 0.01                                     # bản sáng giữ phần hình trong HALO x cạnh dài quanh phần sáng, bỏ bóng sẵn có ngoài đó


def source(name):
    """Ảnh BGRA float (alpha nhân sẵn) của hình gốc, cắt sát phần có hình (cả bóng)."""
    path = os.path.join(HERE, 'assets', 'glyphs', name)
    if os.path.exists(path + '.svg'):
        with open(path + '.svg', encoding='utf-8') as f:
            im = make_logo.render(re.sub(r'width="\d+" height="\d+"', f'width="{make_logo.S}" height="{make_logo.S}"', f.read(), count=1))
    else:
        im = cv2.imdecode(np.fromfile(path + '.png', np.uint8), cv2.IMREAD_UNCHANGED)
    im = im.astype(np.float32)
    ys, xs = np.nonzero(im[..., 3] > 8)
    im = im[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    im[..., :3] *= im[..., 3:] / 255
    return im


def without_halo(picture):
    """Bỏ bóng sẵn có quanh hình (phần tối ở ngoài phần sáng, rộng hẹp đậm nhạt khác nhau giữa các hình), giữ nét tối bên trong."""
    a = picture[..., 3] / 255
    lum = (picture[..., :3] / np.maximum(a[..., None], 1e-3)).mean(axis=2)
    bright = ((a > 0.5) & (lum > 110)).astype(np.uint8)
    r = max(1, round(HALO * max(picture.shape[:2])))
    keep = cv2.dilate(bright, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))).astype(np.float32)
    # giữ nguyên khung ảnh gốc (không cắt lại sát hình): hình bản sáng thu nhỏ đúng tỉ lệ như bản tối, không to hơn
    return picture * np.clip(cv2.GaussianBlur(keep, (0, 0), max(0.5, r / 3)), 0, 1)[..., None]


def icon(picture, n, light=False):
    h, w = picture.shape[:2]
    k = n / max(h, w)
    size = max(1, round(w * k)), max(1, round(h * k))                       # cạnh tròn số điểm ảnh, đặt ở lề tròn số
    small = cv2.resize(picture, size, interpolation=cv2.INTER_AREA)
    blur = cv2.GaussianBlur(small, (0, 0), 0.7)
    small = small + SHARPEN[n] * (small - blur)
    small[..., 3] = small[..., 3].clip(0, 255)
    small[..., :3] = small[..., :3].clip(0, small[..., 3:])                  # màu nhân sẵn không vượt alpha
    canvas = n + 2 * PAD
    out = np.zeros((canvas, canvas, 4), np.float32)
    y, x = (canvas - size[1]) // 2, (canvas - size[0]) // 2
    out[y:y + size[1], x:x + size[0]] = small
    if light:                                   # bóng loang 1 px quanh hình, lệch xuống 1 px, mờ 0,7 px, nằm dưới hình
        spread = cv2.dilate(out[..., 3], np.ones((3, 3), np.uint8))
        shifted = np.zeros_like(spread)
        shifted[1:] = spread[:-1]
        shade = cv2.GaussianBlur(shifted, (0, 0), 0.7) / 255 * SHADOW_ALPHA
        under = np.dstack([np.array(SHADOW, np.float32) * shade[..., None], shade * 255])
        out = out + under * (1 - out[..., 3:] / 255)
    out[..., :3] /= np.maximum(out[..., 3:] / 255, 1e-3)
    return out.round().clip(0, 255).astype(np.uint8)


if __name__ == '__main__':
    for name in TOOLS:
        picture = source(name)
        plain = without_halo(picture)
        for n in SIZES:
            cv2.imencode('.png', icon(picture, n))[1].tofile(os.path.join(HERE, 'assets', f'{name}_{n}.png'))
            cv2.imencode('.png', icon(plain, n, light=True))[1].tofile(os.path.join(HERE, 'assets', f'{name}_light_{n}.png'))
