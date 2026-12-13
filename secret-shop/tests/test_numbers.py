"""Đọc số vàng / Skystone bằng hai bộ đọc của tool (k-NN + so khớp ảnh mẫu nguyên chữ số), không dùng OCR của Windows.
Các khung lỗi thật: OCR của Windows trả về rỗng ("170,080,100"), đọc thiếu ("141" của "141,930,375"), không đọc được
"24,414" ở cửa sổ 960px; k-NN đọc "171,184,100" thành "17" mà vẫn "chắc chắn"."""
import glob
import os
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


def main():
    results = []
    v = e7bot.Vision()
    nr = v.numbers

    cases = [(('live_20261115_960', 'skystone_24414.png'), (172656100, 24414)),
             (('live_20261115_1280', 'gold_170080100.png'), (170080100, 23811)),
             (('live_20261115_1280', 'gold_141930375_partial.png'), (141930375, 21169))]
    for path, want in cases:
        img = frame(*path)
        got = v.read_resources(img)
        results.append((f'khung lỗi {path[-1]}: đọc đúng {want}', got == want, str(got)))
        individual = tuple(v.read_resource(img, which, expected) for which, expected in enumerate(want))
        results.append((f'khung lỗi {path[-1]}: đọc riêng từng tài nguyên', individual == want, str(individual)))

    # 17/11, cửa sổ 1024px: dấu "+" trắng trên icon Skystone sát con số bị bộ đọc 2 khớp nhầm thành "1" ("119,844").
    # Ảnh này lưu ở khung cũ 966x543; thu về khung chuẩn 960x540 là thu nhỏ lần hai, nét số "1" mảnh tối dưới ngưỡng
    # nên không còn đọc được: chỉ được không đọc, không bao giờ ra 119,844. Dấu "+" cũng nằm sát số Skystone trên ảnh
    # chụp gốc 12/12 (4 cỡ cửa sổ, và cửa sổ 1024px mô phỏng từ ảnh 1920x1080): ở đó phải đọc đúng 19,065.
    # TODO(base960): kiểm tra tạm, nới từ "đúng 19,844" -> chụp gốc một khung 1024x576 có dấu "+" cạnh số Skystone ở
    # lần chạy thật được duyệt tới (calib/, AGENTS.md 5.6) rồi đòi đọc đúng chính xác trên khung đó.
    img = frame('live_20261117_1024', 'sky_19844_plus_sign.png')
    _, stone_box = v.resource_boxes(img)
    b, both = nr.glyphs.read(img, stone_box), nr.read(img, stone_box)
    results.append(('dấu "+" cạnh số Skystone không bị đọc thành "1": 19,844 hoặc không đọc (không bao giờ 119,844)',
                    b in (19844, None) and both in (19844, None), f'bộ đọc 2 {b} / cả hai {both}'))
    native = [n for n in (f'shop_top_{s}.png' for s in NATIVE_SIZES) if os.path.isfile(os.path.join(CALIB, NATIVE, n))]
    if native:
        got = []
        for n in native:
            img = frame(NATIVE, n)
            _, stone_box = v.resource_boxes(img)
            got.append((nr.glyphs.read(img, stone_box), nr.read(img, stone_box)))
        results.append((f'dấu "+" cạnh số Skystone, ảnh gốc {len(native)} cỡ cửa sổ: đọc đúng 19,065',
                        len(native) == len(NATIVE_SIZES) and all(g == (19065, 19065) for g in got), str(got)))
        got = []
        for n in ('shop_top', 'shop_bottom'):
            src = cv2.imdecode(np.fromfile(os.path.join(CALIB, NATIVE, f'{n}_1920x1080.png'), dtype=np.uint8),
                               cv2.IMREAD_COLOR)
            img = simulate_window(src, 1024)
            _, stone_box = v.resource_boxes(img)
            got.append((nr.glyphs.read(img, stone_box), nr.read(img, stone_box)))
        results.append(('dấu "+" cạnh số Skystone, cửa sổ 1024px mô phỏng từ ảnh gốc 1920x1080: đọc đúng 19,065',
                        all(g == (19065, 19065) for g in got), str(got)))
    else:
        print('  (bỏ qua: không có ảnh gốc calib/native_20261212)')
    for name, want in (('gold_137542415_sky_20714.png', (137542415, 20714)),
                       ('gold_135974415_sky_20561.png', (135974415, 20561)),
                       ('gold_133068415_sky_20093.png', (133068415, 20093))):
        got = v.read_resources(frame('live_20261117_1024', name))
        results.append((f'cửa sổ 1024px (ảnh thật): đọc đúng {want}', got == want, str(got)))

    # 15/11: k-NN tách sai, đọc "17" mà vẫn chắc chắn -> bộ đọc 2 đọc đủ số -> phủ quyết (không nhận "17"). Ảnh lưu ở
    # khung cũ 966x543, thu về khung chuẩn (thu nhỏ lần hai) thì cả hai bộ đều không tách được số: chỉ còn kiểm tra là
    # không nhận số sai; cách phủ quyết được kiểm tra ngay dưới bằng k-NN giả chắc chắn đọc "17" trên khung thật.
    # TODO(base960): kiểm tra tạm, nới từ "k-NN đọc 17 chắc chắn" -> thay bằng khung chụp gốc ở khung chuẩn mới khi gặp
    # lại lỗi k-NN đọc thiếu chữ số trong lần chạy thật được duyệt.
    img = frame('live_20261115_960', 'gold_171184100_knn17.png')
    gold_box, _ = v.resource_boxes(img)
    knn, sure, _ = nr.read_knn_ex(img, gold_box)
    results.append(('khung k-NN từng đọc nhầm "17": không nhận số sai (171,184,100 hoặc không đọc)',
                    nr.read(img, gold_box) in (171184100, None),
                    f'k-NN {knn} {sure} / B {nr.glyphs.read(img, gold_box)} / cả hai {nr.read(img, gold_box)}'))

    # quy tắc kết hợp: khác nhau -> không nhận; bộ đọc 2 không đọc được -> chỉ nhận khi đúng khít số dự kiến
    img = frame('live_20261115_1280', 'gold_170080100.png')
    gold_box, _ = v.resource_boxes(img)
    # phủ quyết: k-NN (giả) chắc chắn đọc "17", bộ đọc 2 thật đọc đủ 170,080,100 -> không nhận, kể cả khi dự kiến 17
    real_knn = nr.read_knn_ex
    glyph = nr.glyphs.read(img, gold_box)
    try:
        nr.read_knn_ex = lambda _image, _box: (17, True, None)
        veto = (nr.read(img, gold_box), nr.read(img, gold_box, accept=17))
    finally:
        nr.read_knn_ex = real_knn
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

    # 13/12 (tablet 1512x1080): k-NN chưa chắc chắn (một chữ số cách lựa chọn thứ hai < MIN_MARGIN) mà bộ đọc 2 đọc ra
    # đúng cùng số -> nhận nếu mọi chữ số cách ít nhất AGREE_MARGIN; dưới mức đó, bộ đọc 2 khác hoặc rỗng -> không nhận.
    # 13/12 (tablet 1512 / 1800x1080, vàng 205,452,924 sau refresh): một chữ số k-NN cách < AGREE_MARGIN -> vẫn nhận nếu
    # chính chữ số đó ở bộ đọc 2 cách ít nhất GLYPH_SURE; chữ số khác (không phải chữ số yếu) chắc ở bộ đọc 2 thì không đủ
    def knn_gap(gaps):
        def fake(_image, _box, margin=None):
            m = nr.MIN_MARGIN if margin is None else margin
            need = m if isinstance(m, list) else [m] * len(gaps)
            return 170080100, len(need) == len(gaps) and all(g >= n for g, n in zip(gaps, need)), None
        return fake
    weak = [0.1] * 8 + [0.005]                          # chữ số cuối k-NN cách 0.005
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
            nr.read_knn_ex = knn_gap(gaps)
            nr.glyphs.read_ex = lambda _image, _box, glyph=glyph: glyph
            out[name] = (nr.read(img, gold_box), nr.read(img, gold_box, accept=170080100))
    finally:
        nr.read_knn_ex = real_knn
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
    # k-NN thật với mức riêng từng chữ số: danh sách khác số chữ số -> không chắc chắn (không ghép lệch)
    knn_val, _, _ = nr.read_knn_ex(img, gold_box)
    n_digits = len(str(knn_val)) if knn_val is not None else 0
    lists = (nr.read_knn_ex(img, gold_box, [0.0] * n_digits)[1], nr.read_knn_ex(img, gold_box, [0.0] * (n_digits - 1))[1],
             nr.read_knn_ex(img, gold_box, [0.0] * (n_digits + 1))[1],
             nr.read_knn_ex(img, gold_box, [0.0] * 4 + [np.inf] + [0.0] * (n_digits - 5))[1])
    results.append(('k-NN mức riêng từng chữ số: đúng số chữ số -> theo mức của từng chữ số; thiếu / thừa -> không chắc '
                    'chắn', n_digits == 9 and lists == (True, False, False, False), f'{knn_val} {lists}'))

    # ảnh mẫu đủ 10 chữ số; đọc nhanh
    digits = {d for d, _ in nr.glyphs.templates}
    t0 = time.perf_counter()
    for _ in range(50):
        nr.glyphs.read(img, gold_box)
    ms = (time.perf_counter() - t0) * 1000 / 50
    results.append(('ảnh mẫu đủ 0-9, đọc một số < 5 ms', digits == set(range(10)) and ms < 5,
                    f'{len(nr.glyphs.templates)} mẫu, {ms:.2f} ms'))

    # k-NN tính khoảng cách trong vùng nhớ dựng sẵn (nhanh hơn ~3 lần): mọi khoảng cách, chữ số chọn, độ cách biệt và
    # kết quả read_knn_ex phải giống hệt từng bit cách tính cũ, trên mọi chữ số của mọi ảnh trong calib/.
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
    for p in pngs:      # cửa sổ 1024px mô phỏng từ ảnh gốc 1920x1080 (như kiểm tra dấu "+" ở trên)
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

    # chờ kết quả mua trên khung 02:49 (trước đây: OCR Windows rỗng -> chờ 12s rồi báo lỗi)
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

    # 14/12 (tablet 1728x1080 / 1440x1080): vệt nền tối (dưới WHITE_THRESHOLD) ngay sau chữ số cuối cùng từng bị
    # GlyphReader khớp nhầm thành chữ số '1' rồi loại cả số vì chiều cao sai -> vẫn đọc đúng số Gold.
    syn = frame('live_20261115_1280', 'gold_170080100.png').copy()
    gbox, _ = v.resource_boxes(syn)
    gx0, gy0, gx1, gy1 = gbox
    syn[gy0 + 2:gy1 - 2, gx1 - 5:gx1 - 2] = 45
    results.append(('vệt nền tối sau chữ số cuối không làm GlyphReader trượt số',
                    nr.glyphs.read(syn, gbox) == 170080100 and nr.read(syn, gbox) == 170080100,
                    f'glyph={nr.glyphs.read(syn, gbox)} read={nr.read(syn, gbox)}'))
    dark_bg = os.path.join(CALIB, NATIVE.replace('native_20261212', 'native_bs_20261213'), 'shop_gold_dark_bg_1728x1080.png')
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
