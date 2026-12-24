import itertools
import math
import tkinter as tk
from tkinter import font as tkfont

from report import mix, rgb

BUTTON_RADIUS, FIELD_RADIUS, BOX_RADIUS = 4, 4, 8
BUTTON_PAD = 16, 8
HOVER = 0.12


def _triangle_distance(x, y, points):
    """Khoảng cách có dấu từ (x, y) tới tam giác (âm: bên trong)."""
    edges = [(points[(i + 1) % 3][0] - points[i][0], points[(i + 1) % 3][1] - points[i][1]) for i in range(3)]
    turn = 1 if edges[0][0] * edges[2][1] - edges[0][1] * edges[2][0] > 0 else -1
    near, side = math.inf, math.inf
    for (ax, ay), (ex, ey) in zip(points, edges):
        vx, vy = x - ax, y - ay
        k = min(1, max(0, (vx * ex + vy * ey) / (ex * ex + ey * ey)))
        near = min(near, (vx - ex * k) ** 2 + (vy - ey * k) ** 2)
        side = min(side, turn * (vx * ey - vy * ex))
    return -math.sqrt(near) if side > 0 else math.sqrt(near)


def _corner_distance(x, y, w, h, radius):
    """Khoảng cách có dấu từ giữa điểm ảnh (x, y) tới mép khung w x h bo góc `radius` (âm: bên trong)."""
    qx, qy = abs(x + 0.5 - w / 2) - w / 2 + radius, abs(y + 0.5 - h / 2) - h / 2 + radius
    return math.hypot(max(qx, 0), max(qy, 0)) + min(max(qx, qy), 0) - radius


def _cover(distance):
    """Phần điểm ảnh nằm trong hình có mép cách giữa điểm ảnh `distance` (âm: giữa điểm ảnh ở bên trong)."""
    return min(1, max(0, 0.5 - distance))


def _blend(outer, inner, ring, back, edge, fill, mark):
    return '#' + ''.join(f'{round((b * (1 - outer) + e * (outer - inner) + f * inner) * (1 - ring) + m * ring):02x}'
                         for b, e, f, m in zip(back, edge, fill, mark))


def rounded_image(master, w, h, radius, back, fill, edge=None, tail=None, ring=None):
    """Khung bo góc khử răng cưa, vẽ bằng Python thuần (cửa sổ chung không dùng thư viện ngoài). back: màu phía sau; edge: viền 1 px;
    tail = (x trái, x phải, x mũi, cao): đuôi bong bóng thoại ở cạnh dưới, mũi chỉ xuống, thân khung cao h - cao; ring = (màu,
    thụt vào, dày): vòng chọn bằng phím nằm trong khung."""
    body = h - (tail[3] if tail else 0)
    tri = ((tail[0], body - radius - 2), (tail[1], body - radius - 2), (tail[2], h)) if tail else None
    mark, inset, thick = ring or (fill, 0, 0)
    colors, shades = (rgb(back), rgb(edge or fill), rgb(fill), rgb(mark)), {}
    corner, half = max(radius, inset + thick) + 1, (w + 1) // 2

    def shade(x, y):
        d = _corner_distance(x, y, w, body, radius)
        if tri and y + 1 >= tri[0][1] and min(p[0] for p in tri) - 1 <= x <= max(p[0] for p in tri) + 1:
            d = min(d, _triangle_distance(x + 0.5, y + 0.5, tri))
        cover = _cover(d), _cover(d + 1 if edge else d), _cover(d + inset) - _cover(d + inset + thick)
        if cover not in shades:
            shades[cover] = _blend(*cover, *colors)
        return shades[cover]

    def row(y):
        if tri and y + 1 >= tri[0][1]:
            return [shade(x, y) for x in range(w)]
        left = [shade(x, y) for x in range(min(corner, half))]
        left += left[-1:] * (half - len(left))
        return left + left[:w // 2][::-1]
    straight = row(corner) if 2 * corner < body else None
    rows = [straight if straight and corner <= y < body - corner and not (tri and y + 1 >= tri[0][1]) else row(y) for y in range(h)]
    image, top = tk.PhotoImage(master=master, width=w, height=h), 0
    for cells, same in itertools.groupby(rows):
        bottom = top + len(list(same))
        image.put('{' + ' '.join(cells) + '}', to=(0, top, w, bottom))
        top = bottom
    return image


def rounded_picture(picture, radius, behind, edge):
    """Bản sao của ảnh `picture` đã bo góc và có viền 1 px màu `edge`; `behind`: màu phía sau góc."""
    w, h = picture.width(), picture.height()
    image = picture.copy()
    for box in ((0, 0, w, 1), (0, h - 1, w, h), (0, 0, 1, h), (w - 1, 0, w, h)):
        image.put(edge, to=box)
    corner, behind, edge = min(radius + 1, w // 2, h // 2), rgb(behind), rgb(edge)
    for x, y in itertools.product(range(corner), repeat=2):
        d = _corner_distance(x, y, w, h, radius)
        if d > -1.5:
            for px, py in ((x, y), (w - 1 - x, y), (x, h - 1 - y), (w - 1 - x, h - 1 - y)):
                fill = picture.get(px, py)
                image.put(_blend(_cover(d), _cover(d + 1), 0, behind, edge, fill, fill), to=(px, py))
    return image


class RoundButton(tk.Label):
    """Nút phẳng bo góc (nhãn có ảnh nền: tk.Button của Windows vẽ thêm viền chấm vuông khi được chọn và gạch chéo lên ảnh khi bị
    khoá). Đổi chữ hay trạng thái thì tự vẽ lại, bị kéo giãn cũng vậy; `chars`: rộng ít nhất ngần ấy ký tự.
    `look` (đổi bằng recolor): behind (màu phía sau), fill, fore, edge (viền), hot (nền khi rê chuột), ring (vòng khi được chọn),
    off = (nền, viền, chữ) khi bị khoá."""

    def __init__(self, parent, text, font, command, px, chars=0, **look):
        super().__init__(parent, text=text, font=font, bd=0, highlightthickness=0, padx=0, pady=0, compound='center')
        self._command, self._off = command, False
        self._letters, self._radius, self._ring = tkfont.Font(root=parent, font=font), px(BUTTON_RADIUS), (px(2), px(1))
        self._pad, self._chars, self._look = tuple(map(px, BUTTON_PAD)), chars, look
        self._area, self._faces, self._hot, self._focused, self._pressed = None, {}, False, False, False
        for event, change in (('<Enter>', {'_hot': True}), ('<Leave>', {'_hot': False}),
                              ('<FocusIn>', {'_focused': True}), ('<FocusOut>', {'_focused': False})):
            self.bind(event, lambda _event, change=change: self._note(change), add='+')
        self.bind('<Configure>', self._stretched, add='+')
        self.bind('<ButtonPress-1>', lambda _event: self.__dict__.update(_pressed=True), add='+')
        self.bind('<ButtonRelease-1>', self._released, add='+')
        self.bind('<space>', lambda _event: self.invoke() or 'break', add='+')
        self._paint()

    def configure(self, text=None, state=None):
        self._off = self._off if state is None else state == 'disabled'
        if text is not None:
            super().configure(text=text)
        self._paint()

    def cget(self, key):
        return ('disabled' if self._off else 'normal') if key == 'state' else super().cget(key)

    __getitem__ = cget

    def invoke(self):
        if not self._off:
            self._command()

    def _released(self, event):
        pressed, self._pressed = self._pressed, False
        if pressed and 0 <= event.x < self.winfo_width() and 0 <= event.y < self.winfo_height():
            self.invoke()

    def recolor(self, **look):
        self._look, self._faces = look, {}
        self._paint()

    def _note(self, change):
        self.__dict__.update(change)
        self._paint()

    def _stretched(self, event):
        if (event.width, event.height) != self._area:
            self._area, self._faces = (event.width, event.height), {}
            self._paint()

    def _paint(self):
        look, off = self._look, self._off
        wide = max(self._letters.measure(self['text']), self._chars * self._letters.measure('0')) + 2 * self._pad[0]
        size = wide, self._letters.metrics('linespace') + 2 * self._pad[1]
        fill, edge, fore = look['fill'], look.get('edge'), look['fore']
        fill = (look.get('hot') or mix(fill, fore, HOVER)) if self._hot else fill
        if off:
            fill, edge, fore = look['off']
        ring = (look.get('ring') or fore, *self._ring) if self._focused and not off else None
        face = self._area or size, fill, edge, ring
        if face not in self._faces:
            self._faces[face] = rounded_image(self, *face[0], self._radius, look['behind'], fill, edge, ring=ring)
        super().configure(image=self._faces[face], width=size[0], height=size[1], bg=look['behind'], fg=fore,
                          cursor='arrow' if off else 'hand2', takefocus=not off)


class RoundBox(tk.Canvas):
    """Khung bo góc chứa widget khác. Đặt widget con cách mép ít nhất `inset` điểm ảnh, không thì nó che mất góc."""

    def __init__(self, parent, behind, fill, edge, px, radius=BOX_RADIUS):
        super().__init__(parent, bg=behind, bd=0, highlightthickness=0)
        self._look, self._edge, self._radius, self._faces = (behind, fill), edge, px(radius), {}
        self.inset = math.ceil(self._radius - 0.5 - (self._radius - 1.5) / math.sqrt(2))
        self._back = self.create_image(0, 0, anchor='nw')
        self.bind('<Configure>', lambda _event: self._draw())

    def set_edge(self, color):
        self._edge = color
        self._draw()

    def _draw(self):
        size = self.winfo_width(), self.winfo_height()
        if self._faces.get('size') != size:
            self._faces = {'size': size}
        if self._edge not in self._faces:
            self._faces[self._edge] = rounded_image(self, *size, self._radius, *self._look, self._edge)
        self.itemconfigure(self._back, image=self._faces[self._edge])
