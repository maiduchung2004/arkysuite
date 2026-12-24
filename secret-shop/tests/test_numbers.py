"""Đọc số vàng / Skystone bằng hai bộ đọc của tool (k-NN + so khớp ảnh mẫu nguyên chữ số), không dùng OCR của Windows.
Các khung lỗi thật: OCR của Windows trả về rỗng ("170,080,100"), đọc thiếu ("141" của "141,930,375"), không đọc được
"24,414" ở cửa sổ 960px; k-NN đọc "171,184,100" thành "17" mà vẫn "chắc chắn"."""
import glob
import itertools
import os
import random
import sys
import threading
import time

import cv2
import numpy as np

from _common import CALIB, e7bot, load_frame, report
import ocr
from build_assets import NATIVE, NATIVE_SIZES, simulate_window


def frame(*path):
    return load_frame(os.path.join(CALIB, *path))


MADE_UP_PER_SIZE = 60


def digit_strips(v, raw):
    """{ký tự: [dải ảnh gốc]} cắt từ hai con số trên ảnh cửa sổ `raw`, và tỉ lệ ảnh gốc / khung chuẩn."""
    h, w = raw.shape[:2]
    wide, tall = min(w, round(h * 16 / 9)), min(h, round(w * 9 / 16))
    left, top = (w - wide) // 2, (h - tall) // 2
    raw = raw[top:top + tall, left:left + wide]
    scale = wide / e7bot.BASE_W
    base = cv2.resize(raw, (e7bot.BASE_W, e7bot.BASE_H), interpolation=cv2.INTER_AREA)
    strips = {}
    for box in v.resource_boxes(base):
        value = box and v.numbers.read(base, box)
        if not value:
            continue
        shown = f'{value:,}'
        x0, x1 = ocr.segment_ex(base, box)[1]
        a, b = int((x0 - 3) * scale), int((x1 + 3) * scale)
        y0, y1 = int(box[1] * scale), int(box[3] * scale)
        mask = (raw[y0:y1, a:b].min(axis=2) > ocr.WHITE_THRESHOLD).astype(np.uint8)
        n, _, st, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
        spans = sorted((int(st[i][0]), int(st[i][0] + st[i][2])) for i in range(1, n) if st[i][4] >= 4)
        if len(spans) != len(shown):
            continue
        cuts = [max(0, spans[0][0] - 2)] + [(p[1] + q[0] + 1) // 2 for p, q in zip(spans, spans[1:])] + [spans[-1][1] + 2]
        pad = int(4 * scale)
        for ch, p, q in zip(shown, cuts, cuts[1:]):
            strips.setdefault(ch, []).append(raw[y0 - pad:y1 + pad, a + p:a + q])
    return strips, scale


def background(part):
    return part[np.arange(part.shape[0]), part.min(axis=2).argmin(axis=1)][:, None]


def made_up_strips(v, count):
    """(cỡ, số thật, ảnh dải số, vùng số) của `count` số mỗi cỡ, luôn cùng một dãy. Ghép số ngẫu nhiên từ chữ số thật của từng cỡ cửa sổ rồi thu về khung chuẩn như bot chụp: ảnh calib chỉ có vài
    con số, còn lỗi đọc phụ thuộc chữ số đứng cạnh nhau và vị trí lẻ của chúng."""
    rng = random.Random(2412)
    for size in ('960x540', '1280x720', '1440x810', '1600x900', '1920x1080', '1440x1080', '1512x1080', '1620x1080', '1726x1080',
                 '1728x1080', '1800x1080', '2160x1080', '2340x1080', '2400x1080', '2520x1080'):
        strips, scale = {}, 1.0
        for name in ('shop_top_fp', 'shop_bottom', 'shop_top_fp_covenant'):
            path = os.path.join(CALIB, NATIVE, f'{name}_{size}.png')
            if os.path.isfile(path):
                found, scale = digit_strips(v, cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_COLOR))
                for ch, cuts in found.items():
                    strips.setdefault(ch, []).extend(cuts)
        digits = sorted(set(strips) - {','})
        if len(digits) < 5 or ',' not in strips:
            print(f'  (bỏ qua số ghép {size}: thiếu ảnh gốc)')
            continue
        for _ in range(count):
            value = int(rng.choice([d for d in digits if d != '0']) + ''.join(rng.choice(digits) for _ in range(rng.randint(3, 8))))
            parts = [rng.choice(strips[ch]) for ch in f'{value:,}']
            rows = min(p.shape[0] for p in parts)
            parts = [p[:rows] for p in parts]
            lead = round(4 * scale) + rng.randint(0, round(3 * scale) - 1)
            strip = np.hstack([np.repeat(background(parts[0]), lead, 1), *parts, np.repeat(background(parts[-1]), round(20 * scale), 1)])
            w, h = int(strip.shape[1] / scale), int(rows / scale)
            small = cv2.resize(strip[:round(h * scale), :round(w * scale)], (w, h), interpolation=cv2.INTER_AREA)
            yield size, value, small, (0, 4, w, h - 4)


def made_up_numbers(v):
    results = []
    for size, made in itertools.groupby(made_up_strips(v, MADE_UP_PER_SIZE), key=lambda m: m[0]):
        wrong, unread = [], []
        for _, value, small, box in made:
            got = v.numbers.read(small, box)
            (wrong if got is not None and got != value else unread if got is None else []).append((value, got))
        results.append((f'số ghép ngẫu nhiên {size}: không bao giờ đọc sai, đọc được ít nhất 98 %',
                        not wrong and len(unread) <= MADE_UP_PER_SIZE * 0.02, f'sai {wrong[:3]}, không đọc {unread[:3]}'))
    return results


def main():
    results = []
    v = e7bot.Vision()
    nr = v.numbers

    cases = [(('regressions', 'skystone_24414.png'), (172656100, 24414)),
             (('regressions', 'gold_170080100.png'), (170080100, 23811)),
             (('regressions', 'gold_141930375_partial.png'), (141930375, 21169))]
    for path, want in cases:
        img = frame(*path)
        got = v.read_resources(img)
        results.append((f'khung lỗi {path[-1]}: đọc đúng {want}', got == want, str(got)))
        individual = tuple(v.read_resource(img, which, expected) for which, expected in enumerate(want))
        results.append((f'khung lỗi {path[-1]}: đọc riêng từng tài nguyên', individual == want, str(individual)))

    img = frame('regressions', 'sky_19844_plus_sign.png')
    _, stone_box = v.resource_boxes(img)
    b, both = nr.glyphs.read(img, stone_box), nr.read(img, stone_box)
    results.append(('dấu "+" cạnh số Skystone không bị đọc thành "1": 19,844 hoặc không đọc (không bao giờ 119,844)',
                    b in (19844, None) and both in (19844, None), f'bộ đọc 2 {b} / cả hai {both}'))
    native = [n for n in (f'shop_top_fp_{s}.png' for s in NATIVE_SIZES) if os.path.isfile(os.path.join(CALIB, NATIVE, n))]
    if native:
        got = []
        for n in native:
            img = frame(NATIVE, n)
            _, stone_box = v.resource_boxes(img)
            got.append((nr.glyphs.read(img, stone_box), nr.read(img, stone_box)))
        results.append((f'dấu "+" cạnh số Skystone, ảnh gốc {len(native)} cỡ cửa sổ: đọc đúng 19,342',
                        len(native) == len(NATIVE_SIZES) and all(g == (19342, 19342) for g in got), str(got)))
        got = []
        for n in ('shop_top_fp', 'shop_bottom'):
            src = cv2.imdecode(np.fromfile(os.path.join(CALIB, NATIVE, f'{n}_1920x1080.png'), dtype=np.uint8),
                               cv2.IMREAD_COLOR)
            img = simulate_window(src, 1024)
            _, stone_box = v.resource_boxes(img)
            got.append((nr.glyphs.read(img, stone_box), nr.read(img, stone_box)))
        results.append(('dấu "+" cạnh số Skystone, cửa sổ 1024px mô phỏng từ ảnh gốc 1920x1080: đọc đúng 19,342',
                        all(g == (19342, 19342) for g in got), str(got)))
    else:
        print('  (bỏ qua: không có ảnh gốc calib/epic_seven_1.0.1053)')
    for name, want in (('gold_137542415_sky_20714.png', (137542415, 20714)),
                       ('gold_135974415_sky_20561.png', (135974415, 20561)),
                       ('gold_133068415_sky_20093.png', (133068415, 20093))):
        got = v.read_resources(frame('regressions', name))
        results.append((f'cửa sổ 1024px (ảnh thật): đọc đúng {want}', got == want, str(got)))

    img = frame('regressions', 'gold_171184100_knn17.png')
    gold_box, _ = v.resource_boxes(img)
    knn, sure, _ = nr.read_knn_ex(img, gold_box)
    results.append(('khung k-NN từng đọc nhầm "17": không nhận số sai (171,184,100 hoặc không đọc)',
                    nr.read(img, gold_box) in (171184100, None),
                    f'k-NN {knn} {sure} / B {nr.glyphs.read(img, gold_box)} / cả hai {nr.read(img, gold_box)}'))

    img = frame('regressions', 'gold_170080100.png')
    gold_box, _ = v.resource_boxes(img)
    glyph = nr.glyphs.read(img, gold_box)
    try:
        nr._read_knn_margins = lambda _image, _box, _joined=False: (17, [1.0, 1.0], None)
        veto = (nr.read(img, gold_box), nr.read(img, gold_box, accept=17))
    finally:
        nr.__dict__.pop('_read_knn_margins', None)
    results.append(('k-NN chắc chắn đọc sai "17", bộ đọc 2 đọc đủ số -> phủ quyết (không nhận)',
                    glyph == 170080100 and veto == (None, None), f'bộ đọc 2 {glyph} / cả hai {veto}'))
    real = nr.glyphs.read_ex
    out = {}
    try:
        nr.glyphs.read_ex = lambda _image, _box: (170080101, [0.2] * 9)
        out['khác'] = nr.read(img, gold_box, accept=170080100)
        nr.glyphs.read_ex = lambda _image, _box: (None, None)
        out['rỗng, không dự kiến'] = nr.read(img, gold_box)
        out['rỗng, đúng dự kiến'] = nr.read(img, gold_box, accept=170080100)
        out['rỗng, dự kiến khác'] = nr.read(img, gold_box, accept=170264100)
    finally:
        nr.glyphs.read_ex = real
    results.append(('bộ đọc 2 ra số khác -> không nhận; không đọc được -> chỉ nhận khi đúng khít số dự kiến',
                    out == {'khác': None, 'rỗng, không dự kiến': None, 'rỗng, đúng dự kiến': 170080100,
                            'rỗng, dự kiến khác': None}, str(out)))

    def knn_gap(gaps):
        return lambda _image, _box, _joined=False: (170080100, gaps, None)
    weak = [0.1] * 8 + [0.005]
    strong, low = nr.GLYPH_SURE + 0.005, nr.GLYPH_SURE - 0.005
    out = {}
    try:
        for name, gaps, glyph in (('cùng số, cách 0.015', [0.015] * 9, (170080100, [0.05] * 9)),
                                  ('cùng số, cách 0.005', [0.005] * 9, (170080100, [0.05] * 9)),
                                  ('cùng số, cách 0.005, bộ 2 không độ cách', [0.005] * 9, (170080100, None)),
                                  ('khác số, cách 0.015', [0.015] * 9, (170080101, [0.2] * 9)),
                                  ('rỗng, cách 0.015', [0.015] * 9, (None, None)),
                                  ('chữ số yếu, bộ 2 chắc chữ số đó', weak, (170080100, [0.05] * 8 + [strong])),
                                  ('chữ số yếu, bộ 2 dưới GLYPH_SURE', weak, (170080100, [0.2] * 8 + [low])),
                                  ('chữ số yếu, bộ 2 chắc chữ số khác', weak, (170080100, [strong] + [0.05] * 8)),
                                  ('chữ số yếu, bộ 2 chắc nhưng khác số', weak, (170080101, [0.2] * 9))):
            nr._read_knn_margins = knn_gap(gaps)
            nr.glyphs.read_ex = lambda _image, _box, glyph=glyph: glyph
            out[name] = (nr.read(img, gold_box), nr.read(img, gold_box, accept=170080100))
    finally:
        nr.__dict__.pop('_read_knn_margins', None)
        nr.glyphs.read_ex = real
    results.append(('k-NN chưa chắc chắn + bộ đọc 2 cùng số -> nhận khi cách >= AGREE_MARGIN hoặc bộ đọc 2 chắc đúng chữ '
                    'số yếu (>= GLYPH_SURE); khác / rỗng -> không nhận',
                    out == {'cùng số, cách 0.015': (170080100, 170080100), 'cùng số, cách 0.005': (None, None),
                            'cùng số, cách 0.005, bộ 2 không độ cách': (None, None),
                            'khác số, cách 0.015': (None, None), 'rỗng, cách 0.015': (None, None),
                            'chữ số yếu, bộ 2 chắc chữ số đó': (170080100, 170080100),
                            'chữ số yếu, bộ 2 dưới GLYPH_SURE': (None, None),
                            'chữ số yếu, bộ 2 chắc chữ số khác': (None, None),
                            'chữ số yếu, bộ 2 chắc nhưng khác số': (None, None)}, str(out)))
    knn_val, _, _ = nr.read_knn_ex(img, gold_box)
    n_digits = len(str(knn_val)) if knn_val is not None else 0
    lists = (nr.read_knn_ex(img, gold_box, [0.0] * n_digits)[1], nr.read_knn_ex(img, gold_box, [0.0] * (n_digits - 1))[1],
             nr.read_knn_ex(img, gold_box, [0.0] * (n_digits + 1))[1],
             nr.read_knn_ex(img, gold_box, [0.0] * 4 + [np.inf] + [0.0] * (n_digits - 5))[1])
    results.append(('k-NN mức riêng từng chữ số: đúng số chữ số -> theo mức của từng chữ số; thiếu / thừa -> không chắc '
                    'chắn', n_digits == 9 and lists == (True, False, False, False), f'{knn_val} {lists}'))

    digits = {d for d, _ in nr.glyphs.templates}
    t0 = time.perf_counter()
    for _ in range(50):
        nr.glyphs.read(img, gold_box)
    ms = (time.perf_counter() - t0) * 1000 / 50
    results.append(('ảnh mẫu đủ 0-9, đọc một số < 5 ms', digits == set(range(10)) and ms < 5,
                    f'{len(nr.glyphs.templates)} mẫu, {ms:.2f} ms'))

    def knn_old(image, box):
        tokens, extent = ocr.segment_ex(image, box)
        if not tokens:
            return None, False, None
        text, sure = '', True
        for kind, vec in tokens:
            if kind == ',':
                text += ','
                continue
            d = np.abs(nr.X - vec).mean(axis=1)
            i = int(d.argmin())
            best = int(nr.Y[i])
            if d[nr.Y != best].min() - d[i] < nr.MIN_MARGIN:
                sure = False
            text += str(best)
        if not ocr.NUMBER_RE.match(text):
            return None, False, None
        return int(text.replace(',', '')), sure, extent

    pngs = sorted(glob.glob(os.path.join(CALIB, '**', '*.png'), recursive=True))
    frames = [(os.path.relpath(p, CALIB), lambda p=p: load_frame(p)) for p in pngs]
    for p in pngs:
        if os.path.basename(p) in ('shop_top_1920x1080.png', 'shop_bottom_1920x1080.png'):
            frames.append((os.path.relpath(p, CALIB) + '@1024', lambda p=p: simulate_window(
                cv2.imdecode(np.fromfile(p, dtype=np.uint8), cv2.IMREAD_COLOR), 1024)))
    n_digits, n_boxes, diff = 0, 0, []
    for path, load in frames:
        image = load()
        for box in v.resource_boxes(image):
            if box is None:
                continue
            n_boxes += 1
            if nr.read_knn_ex(image, box) != knn_old(image, box):
                diff.append(path)
            for kind, vec in ocr.segment(image, box):
                if kind != 'd':
                    continue
                n_digits += 1
                old, new = np.abs(nr.X - vec).mean(axis=1), nr.distances(vec)
                if old.dtype != new.dtype or not np.array_equal(old, new):
                    diff.append(path)
    if pngs:
        results.append((f'k-NN nhanh giống hệt cách tính cũ: {len(frames)} ảnh, {n_boxes} vùng số, {n_digits} chữ số',
                        n_digits > 0 and not diff, ', '.join(sorted(set(diff))[:5])))
    else:
        print('  (bỏ qua: không có calib/)')

    bot = e7bot.ShopBot.__new__(e7bot.ShopBot)
    bot._stop = threading.Event()
    bot.vision = v
    bot.grab = lambda timeout=15.0: img
    t0 = time.time()
    status, _, val = bot.wait_result(0, 170080100, lambda im: not v.buy_available(im, 340), timeout=6.0,
                                     before=170264100)
    secs = time.time() - t0
    results.append(('chờ kết quả mua trên khung lỗi 02:49 -> xác nhận ngay',
                    status == 'ok' and val == 170080100 and secs < 3, f'{status} {val} {secs:.1f}s'))

    syn = frame('regressions', 'gold_170080100.png').copy()
    gbox, _ = v.resource_boxes(syn)
    gx0, gy0, gx1, gy1 = gbox
    syn[gy0 + 2:gy1 - 2, gx1 - 5:gx1 - 2] = 45
    results.append(('vệt nền tối sau chữ số cuối không làm GlyphReader trượt số',
                    nr.glyphs.read(syn, gbox) == 170080100 and nr.read(syn, gbox) == 170080100,
                    f'glyph={nr.glyphs.read(syn, gbox)} read={nr.read(syn, gbox)}'))
    comma = os.path.join(CALIB, 'regressions', 'shop_top_gold_comma_1792x828.png')
    if os.path.isfile(comma):
        img = frame('regressions', os.path.basename(comma))
        got = v.read_resources(img), nr.glyphs.read(img, v.resource_boxes(img)[0])
        results.append(('dấu phẩy mờ không bị bộ đọc 2 nhận thành "1" (iPhone 11, 24/12)',
                        got == ((55284424, 5630), 55284424), str(got)))
    results += made_up_numbers(v)
    dark_bg = os.path.join(CALIB, NATIVE, 'shop_gold_dark_bg_1728x1080.png')
    if os.path.isfile(dark_bg):
        src = cv2.imdecode(np.fromfile(dark_bg, dtype=np.uint8), cv2.IMREAD_COLOR)
        ch = round(src.shape[1] * 9 / 16)
        cy = (src.shape[0] - ch) // 2
        base = cv2.resize(src[cy:cy + ch, :], (960, 540), interpolation=cv2.INTER_AREA)
        results.append(('calib 1728x1080 nền tối sau Gold -> đọc đúng 8,346,509',
                        v.read_resources(base) == (8346509, 3885), str(v.read_resources(base))))
    return report(results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
