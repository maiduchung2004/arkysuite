"""Vẽ biểu tượng Draft Helper (hai cột thẻ xanh / đỏ), Auto Repeat Battle (hai mũi tên vòng) và Gear Check (viên ngọc cắt mặt) vào assets/. Cần OpenCV: draft-helper/.venv/Scripts/python.exe make_icons.py"""
import os

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
S, BLUE, RED, FAINT = 480, (235, 150, 70, 255), (90, 90, 235, 255), 0.42
img = np.zeros((S, S, 4), np.uint8)
for x, color, strong in ((40, BLUE, (0, 1)), (262, RED, (0, 2))):
    for i in range(3):
        y = 40 + i * 138
        c = color if i in strong else tuple(int(v * FAINT) for v in color[:3]) + (255,)
        r = 26
        cv2.rectangle(img, (x + r, y), (x + 178 - r, y + 118), c, -1)
        cv2.rectangle(img, (x, y + r), (x + 178, y + 118 - r), c, -1)
        for cx, cy in ((x + r, y + r), (x + 178 - r, y + r), (x + r, y + 118 - r), (x + 178 - r, y + 118 - r)):
            cv2.circle(img, (cx, cy), r, c, -1)
loop, R = np.zeros((S, S, 4), np.uint8), 165
for start, color in ((200, (90, 190, 255, 255)), (20, (70, 150, 245, 255))):
    cv2.ellipse(loop, (S // 2, S // 2), (R, R), 0, start, start + 125, color, 62)
    a = np.radians(start + 125)
    tip, out = np.array([-np.sin(a), np.cos(a)]), np.array([np.cos(a), np.sin(a)])
    mid = np.array([S / 2, S / 2]) + R * out
    cv2.fillPoly(loop, [np.array([mid + 88 * out, mid - 88 * out, mid + 118 * tip]).astype(np.int32)], color)
gem = np.zeros((S, S, 4), np.uint8)
TOP, MID, BOT = 70, 175, 430                # viên ngọc: mặt trên phẳng, thân nhọn xuống dưới
L, R2, TL, TR = 30, 450, 130, 350
pts = lambda *p: np.array(p, np.int32)
cv2.fillPoly(gem, [pts((TL, TOP), (TR, TOP), (R2, MID), (S // 2, BOT), (L, MID))], (95, 60, 215, 255))         # thân đỏ đậm
cv2.fillPoly(gem, [pts((TL, TOP), (TR, TOP), (R2, MID), (L, MID))], (130, 95, 245, 255))                     # mặt trên sáng hơn
cv2.fillPoly(gem, [pts((S // 2 - 70, TOP), (S // 2 + 70, TOP), (S // 2 + 110, MID), (S // 2 - 110, MID))], (175, 150, 255, 255))
cv2.fillPoly(gem, [pts((S // 2 - 110, MID), (S // 2 + 110, MID), (S // 2, BOT))], (120, 80, 235, 255))        # mặt giữa thân
for name, picture in (('draft', img), ('repeat', loop), ('gear', gem)):
    for n in (24, 32, 40, 48):
        a = picture[..., 3:].astype(np.float32) / 255
        small = cv2.resize(np.dstack([picture[..., :3] * a, a * 255]), (n, n), interpolation=cv2.INTER_AREA)
        small[..., :3] /= np.maximum(small[..., 3:] / 255, 1e-3)
        cv2.imwrite(os.path.join(HERE, 'assets', f'{name}_{n}.png'), small.clip(0, 255).astype(np.uint8))
