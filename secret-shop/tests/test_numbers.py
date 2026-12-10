"""Đọc số vàng / Skystone bằng hai bộ đọc của tool (k-NN + so khớp ảnh mẫu nguyên chữ số), không dùng OCR của Windows.
Các khung lỗi thật: OCR của Windows trả về rỗng ("170,080,100"), đọc thiếu ("141" của "141,930,375"), không đọc được
"24,414" ở cửa sổ 960px; k-NN đọc "171,184,100" thành "17" mà vẫn "chắc chắn"."""
import os
import sys
import threading
import time

from _common import CALIB, e7bot, report


def frame(*path):
    return e7bot.imread(os.path.join(CALIB, *path))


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

    # 17/11, cửa sổ 1024px: dấu "+" trắng trên icon Skystone sát con số bị bộ đọc 2 khớp nhầm thành "1" ("119,844")
    img = frame('live_20261117_1024', 'sky_19844_plus_sign.png')
    _, stone_box = v.resource_boxes(img)
    b, both = nr.glyphs.read(img, stone_box), nr.read(img, stone_box)
    results.append(('dấu "+" cạnh số Skystone không bị đọc thành "1": 19,844 (không phải 119,844)',
                    b == 19844 and both == 19844, f'bộ đọc 2 {b} / cả hai {both}'))
    for name, want in (('gold_137542415_sky_20714.png', (137542415, 20714)),
                       ('gold_135974415_sky_20561.png', (135974415, 20561)),
                       ('gold_133068415_sky_20093.png', (133068415, 20093))):
        got = v.read_resources(frame('live_20261117_1024', name))
        results.append((f'cửa sổ 1024px (ảnh thật): đọc đúng {want}', got == want, str(got)))

    # k-NN tách sai, đọc "17" mà vẫn chắc chắn -> bộ đọc 2 đọc đủ số -> phủ quyết (không nhận "17")
    img = frame('live_20261115_960', 'gold_171184100_knn17.png')
    gold_box, _ = v.resource_boxes(img)
    knn, sure, _ = nr.read_knn_ex(img, gold_box)
    results.append(('k-NN đọc nhầm "17" (chắc chắn) -> bộ đọc 2 ra 171,184,100 -> không nhận số nào',
                    (knn, sure) == (17, True) and nr.glyphs.read(img, gold_box) == 171184100
                    and nr.read(img, gold_box) is None, f'k-NN {knn} {sure} / B {nr.glyphs.read(img, gold_box)}'))

    # quy tắc kết hợp: khác nhau -> không nhận; bộ đọc 2 không đọc được -> chỉ nhận khi đúng khít số dự kiến
    img = frame('live_20261115_1280', 'gold_170080100.png')
    gold_box, _ = v.resource_boxes(img)
    real = nr.glyphs.read
    out = {}
    try:
        nr.glyphs.read = lambda _image, _box: 170080101
        out['khác'] = nr.read(img, gold_box, accept=170080100)
        nr.glyphs.read = lambda _image, _box: None
        out['rỗng, không dự kiến'] = nr.read(img, gold_box)
        out['rỗng, đúng dự kiến'] = nr.read(img, gold_box, accept=170080100)
        out['rỗng, dự kiến khác'] = nr.read(img, gold_box, accept=170264100)
    finally:
        nr.glyphs.read = real
    results.append(('bộ đọc 2 ra số khác -> không nhận; không đọc được -> chỉ nhận khi đúng khít số dự kiến',
                    out == {'khác': None, 'rỗng, không dự kiến': None, 'rỗng, đúng dự kiến': 170080100,
                            'rỗng, dự kiến khác': None}, str(out)))

    # ảnh mẫu đủ 10 chữ số; đọc nhanh
    digits = {d for d, _ in nr.glyphs.templates}
    t0 = time.perf_counter()
    for _ in range(50):
        nr.glyphs.read(img, gold_box)
    ms = (time.perf_counter() - t0) * 1000 / 50
    results.append(('ảnh mẫu đủ 0-9, đọc một số < 5 ms', digits == set(range(10)) and ms < 5,
                    f'{len(nr.glyphs.templates)} mẫu, {ms:.2f} ms'))

    # chờ kết quả mua trên khung 02:49 (trước đây: OCR Windows rỗng -> chờ 12s rồi báo lỗi)
    bot = e7bot.ShopBot.__new__(e7bot.ShopBot)
    bot._stop = threading.Event()
    bot.vision = v
    bot.grab = lambda timeout=15.0: img
    t0 = time.time()
    status, _, val = bot.wait_result(0, 170080100, lambda im: not v.buy_available(im, 342), timeout=6.0,
                                     before=170264100)
    secs = time.time() - t0
    results.append(('chờ kết quả mua trên khung lỗi 02:49 -> xác nhận ngay',
                    status == 'ok' and val == 170080100 and secs < 3, f'{status} {val} {secs:.1f}s'))
    return report(results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
