"""Chẩn đoán: lưu khung hình khi có lỗi (luôn), quanh mỗi lần mua / refresh (luôn từ 09/12; bài thử tắt được), chỉ giữ 5 lần chạy gần nhất,
và nút Tạo file của cửa sổ Báo lỗi nén đủ thứ cần thiết vào một file zip. Không đụng tới game thật."""
import glob
import json
import os
import sys
import zipfile

import numpy as np

from _common import FakeWindow, e7bot, load_frame, report, scratch, temp_logs
import app
import report as shared_report      # shared/report.py (report của _common là hàm in kết quả)


def run_bot(diagnostics):
    logs = temp_logs()
    win = FakeWindow('epic_seven_1.0.1053/shop_top_fp_960x540.png', 'epic_seven_1.0.1053/shop_bottom_960x540.png')      # bấm Buy -> FakeWindow báo lỗi (Done)
    bot = e7bot.ShopBot(win, e7bot.Limits(), {'friendship': True}, log=lambda *a: None, diagnostics=diagnostics)
    bot._run()
    return logs, sorted(os.path.basename(p) for p in glob.glob(os.path.join(logs, 'diag', 'run_*', '*.jpg')))


def banner_case(covered, unread, stop_at=None):
    """read_steady(0) trên ảnh shop thật, đồng hồ giả: `covered` lần đọc đầu không thấy icon vàng / Skystone (banner che
    thanh trên), `unread` lần đọc đầu không ra số (mỗi lần tốn 1,5 s). `stop_at`: bấm Dừng khi đồng hồ giả tới giây đó.
    Trả về (số đọc được / None / 'stopped', số dòng cảnh báo wait_banner, số giây giả đã trôi, bot)."""
    from unittest import mock
    logs = []
    win = FakeWindow('epic_seven_1.0.1053/shop_top_fp_960x540.png', 'epic_seven_1.0.1053/shop_bottom_960x540.png')
    bot = e7bot.ShopBot(win, e7bot.Limits(), {'friendship': True}, log=lambda m, lv='info': logs.append((lv, m)),
                        diagnostics=False)
    clock = {'t': 0.0, 'reads': 0}
    orig_read, orig_boxes = bot.vision.read_resource, bot.vision.resource_boxes

    def read(im, which, expected=None):
        clock['reads'] += 1
        if clock['reads'] <= unread:
            clock['t'] += 1.5
            return None
        return orig_read(im, which, expected)

    def boxes(im):
        return (None, None) if clock['reads'] <= covered else orig_boxes(im)

    def nap(secs):
        clock['t'] += secs
        if stop_at is not None and clock['t'] >= stop_at:
            bot.stop()
    bot.vision.read_resource, bot.vision.resource_boxes, bot.nap = read, boxes, nap
    with mock.patch.object(e7bot.time, 'time', side_effect=lambda: clock['t']):
        try:
            got = bot.read_steady(0, timeout=4.0)
        except e7bot.StopRequested:
            got = 'stopped'
    waits = sum(lv == 'warn' and e7bot.t('wait_banner') in m for lv, m in logs)
    return got, waits, clock['t'], bot


def main():
    results = []
    # 09/12: bỏ công tắc "Lưu ảnh chẩn đoán", tool luôn lưu (app tạo ShopBot không truyền diagnostics); quét thử thì không
    default = e7bot.ShopBot(FakeWindow('epic_seven_1.0.1053/shop_top_after_refresh_1920x1080.png', 'epic_seven_1.0.1053/shop_bottom_960x540.png'), e7bot.Limits(), {}, log=lambda *a: None)
    results.append(('mặc định luôn lưu ảnh quanh mỗi lần mua / refresh (không còn công tắc)', default.diagnostics is True,
                    str(default.diagnostics)))
    logs, off = run_bot(False)
    results.append(('lỗi khi đang chạy (tắt chẩn đoán) -> vẫn lưu khung hình (tới ~15 giây) trước lỗi',
                    off and all('_error_' in f for f in off) and len(off) <= e7bot.RECENT_FRAMES, f'{len(off)} ảnh'))
    logs, on = run_bot(True)
    results.append(('chẩn đoán (mặc định) -> lưu thêm khung hình lúc quyết định mua', any('buy_friendship_decision' in f for f in on),
                    ', '.join(on[:3])))
    text = open(glob.glob(os.path.join(logs, 'run_*.log'))[0], encoding='utf-8').read()
    results.append(('log ghi trạng thái chẩn đoán + nơi lưu ảnh lỗi', 'diagnostics=True' in text
                    and 'frames before the error' in text, ''))

    # chỉ giữ ảnh của 5 lần chạy gần nhất
    for i in range(7):
        os.makedirs(os.path.join(logs, 'diag', f'run_2026010{i}_000000'), exist_ok=True)
    bot = e7bot.ShopBot(FakeWindow('epic_seven_1.0.1053/shop_top_after_refresh_1920x1080.png', 'epic_seven_1.0.1053/shop_bottom_960x540.png'), e7bot.Limits(), {}, log=lambda *a: None)
    bot._open_logfile()
    bot._logfile.close()
    kept = sorted(os.path.basename(p) for p in glob.glob(os.path.join(logs, 'diag', 'run_*')))
    results.append(('mở lần chạy mới -> chỉ giữ 4 thư mục ảnh cũ gần nhất (+ lần này = 5)', len(kept) == 4, kept))

    # ảnh lúc lỗi phủ ~15 giây (đủ cho lần chờ refresh dài nhất 12 giây)
    results.append(('ảnh lúc lỗi phủ ít nhất 12 giây trước lỗi',
                    e7bot.RECENT_FRAMES * e7bot.RECENT_EVERY >= e7bot.SERVER_TIMEOUT, ''))

    # lưu cuốn chiếu: đầy thì xoá ảnh cũ nhất, ảnh lúc lỗi không bị xoá
    temp_logs()
    real_max = e7bot.DIAG_MAX_IMAGES
    e7bot.DIAG_MAX_IMAGES = 5
    try:
        bot = e7bot.ShopBot(FakeWindow('epic_seven_1.0.1053/shop_top_after_refresh_1920x1080.png', 'epic_seven_1.0.1053/shop_bottom_960x540.png'), e7bot.Limits(), {}, log=lambda *a: None,
                            diagnostics=True)
        img = load_frame(os.path.join(os.path.dirname(e7bot.ASSETS), 'calib', 'epic_seven_1.0.1053/shop_top_after_refresh_1920x1080.png'))
        for _ in range(3):
            bot._remember(img)
            bot._recent_at = 0
        bot.dump_recent()
        for i in range(8):
            bot.diag(img, f'frame{i}')
        names = sorted(os.listdir(bot._diag_dir))
    finally:
        e7bot.DIAG_MAX_IMAGES = real_max
    normal = [n for n in names if 'frame' in n]
    results.append(('đầy 5 ảnh -> giữ 5 ảnh mới nhất (frame3..frame7), 3 ảnh lúc lỗi vẫn còn',
                    [n.split('_')[-1] for n in normal] == [f'frame{i}.jpg' for i in range(3, 8)]
                    and sum('_error_' in n for n in names) == 3, ', '.join(names)))

    # Quét thử không lưu ảnh chẩn đoán: không mở log nên không dọn logs/diag, một thư mục mới sẽ đẩy ảnh của lần chạy thật
    seen = []

    class Spy(e7bot.ShopBot):
        def __init__(self, *a, **kw):
            seen.append(kw.get('diagnostics', True))
            raise RuntimeError('spy')
    real_bot, e7bot.ShopBot = e7bot.ShopBot, Spy
    try:
        e7bot.scan_once(FakeWindow('epic_seven_1.0.1053/shop_top_after_refresh_1920x1080.png', 'epic_seven_1.0.1053/shop_bottom_960x540.png'))
    except RuntimeError:
        pass
    finally:
        e7bot.ShopBot = real_bot
    results.append(('Quét thử tạo ShopBot với diagnostics=False', seen == [False], str(seen)))

    # file báo lỗi chỉ lấy ảnh lúc lỗi + 60 ảnh mới nhất
    logs = temp_logs()
    run_dir = os.path.join(logs, 'diag', 'run_20261115_120000')
    os.makedirs(run_dir)
    for i in range(100):
        e7bot.imwrite_jpg(os.path.join(run_dir, f'{i:04d}_120000_refresh_result.jpg'), img)
    for i in range(5):
        e7bot.imwrite_jpg(os.path.join(run_dir, f'{100 + i:04d}_120000_error_-{i}.00s.jpg'), img)
    home = os.path.join(os.environ['USERPROFILE'], 'x')
    with open(os.path.join(logs, 'run_20261115_120000.log'), 'w', encoding='utf-8') as f:
        f.write(f'x {home}')

    # file báo lỗi (cửa sổ Báo lỗi -> Tạo file): app.report_files chọn file, report.make_zip che và nén
    data = scratch()
    real = e7bot.DATA, app.selftest, app.SETTINGS
    e7bot.DATA, app.SETTINGS = data, os.path.join(data, 'settings.json')
    app.selftest = lambda: open(os.path.join(data, 'selftest.txt'), 'w').write('selftest ok') and 0
    with open(app.SETTINGS, 'w') as f:
        json.dump({'theme': 'dark', 'path': home}, f)
    with open(os.path.join(logs, 'history.csv'), 'w', encoding='utf-8-sig') as f:
        f.write('h\n')
    try:
        jpgs = [arc for arc, _, is_text in app.report_files(True) if not is_text]
        path = shared_report.make_zip({'key': 'secret-shop', 'data': data, 'make_file': app.report_files}, True,
                                      details='details')
    finally:
        e7bot.DATA, app.selftest, app.SETTINGS = real
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        kept = z.read('settings.txt').decode() + z.read('logs/run_20261115_120000.log').decode()
    results.append(('file báo lỗi không có tên người dùng Windows (log: %USERPROFILE%, cài đặt: chỉ các khoá đã chọn)',
                    'theme: dark' in kept and 'path' not in kept and os.environ['USERPROFILE'] not in kept
                    and '%USERPROFILE%' + os.sep + 'x' in kept, kept[-200:]))
    results.append(('file báo lỗi -> zip có selftest, settings, history, log chạy, ảnh chẩn đoán',
                    path.startswith(os.path.join(data, 'reports')) and {'selftest.txt', 'settings.txt',
                                                                        'logs/history.csv'} <= set(names)
                    and any(n.startswith('logs/run_') and n.endswith('.log') for n in names)
                    and any(n.startswith('logs/diag/') and n.endswith('.jpg') for n in names),
                    f'{len(names)} file'))
    results.append(('file báo lỗi gọn: 5 ảnh lúc lỗi + 60 ảnh chẩn đoán mới nhất (không lấy cả 100)',
                    len(jpgs) == 65 and sum('_error_' in n for n in jpgs) == 5
                    and not any('0039_' in n for n in jpgs) and any('0099_' in n for n in jpgs), f'{len(jpgs)} ảnh'))

    raw_logs = []
    win = FakeWindow('epic_seven_1.0.1053/shop_top_fp_960x540.png', 'epic_seven_1.0.1053/shop_bottom_960x540.png')
    win.last_raw = np.zeros((1080, 1920, 3), np.uint8)
    bot = e7bot.ShopBot(win, e7bot.Limits(), {'friendship': True},
                        log=lambda msg, level='info': raw_logs.append(msg), diagnostics=True)
    saved = bot.save_debug(np.zeros((e7bot.BASE_H, e7bot.BASE_W, 3), np.uint8), 'unknown')
    results.append(('save_debug ghi dòng [diag] và lưu ảnh *_raw.png khi cỡ gốc khác base',
                    os.path.isfile(saved[:-4] + '_raw.png')
                    and any('[diag] unknown frame=960x540 raw=1920x1080 shop=' in m for m in raw_logs),
                    str(raw_logs[-1:])))

    slow_logs = temp_logs()
    slow_win = FakeWindow('epic_seven_1.0.1053/shop_top_fp_960x540.png', 'epic_seven_1.0.1053/shop_bottom_960x540.png')
    real_cap = slow_win.capture
    slow_win.capture = lambda: (__import__('time').sleep(0.55), real_cap())[1]
    slow_bot = e7bot.ShopBot(slow_win, e7bot.Limits(), {'friendship': True}, log=lambda *a: None, diagnostics=True)
    slow_bot._open_logfile()
    try:
        slow_bot.grab(timeout=2.0)
    finally:
        slow_bot._logfile.close()
    with open(os.path.join(slow_logs, f'run_{slow_bot._run_id}.log'), encoding='utf-8') as f:
        slow_text = f.read()
    results.append(('grab() chụp chậm > 500ms ghi dòng [slow] capture= vào run_*.log',
                    '[slow] capture=' in slow_text, slow_text[-200:]))

    got, waits, secs, b_bot = banner_case(covered=4, unread=4)
    results.append(('read_steady: banner che icon trên thanh trên -> chờ thêm một lần, đọc được khi banner tắt',
                    got is not None and waits == 1 and b_bot.stats.status is None, f'bal={got} cảnh báo={waits}'))
    got, waits, secs, _ = banner_case(covered=0, unread=10_000)
    results.append(('read_steady: thấy icon mà số không đọc được -> không chờ thêm, không báo banner',
                    got is None and waits == 0 and secs < 4.0 + 1.5 + 0.5, f'bal={got} cảnh báo={waits} {secs:.2f}s'))
    got, waits, secs, b_bot = banner_case(covered=10_000, unread=10_000, stop_at=6.0)
    results.append(('read_steady: bấm Dừng trong lúc chờ banner -> dừng ngay, không chờ hết 8 s',
                    got == 'stopped' and waits == 1 and secs < 7.0 and b_bot.stats.status is None,
                    f'{got} cảnh báo={waits} {secs:.2f}s status={b_bot.stats.status}'))
    return report(results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
