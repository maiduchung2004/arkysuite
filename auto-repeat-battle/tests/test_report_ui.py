"""Báo lỗi / Góp ý trong Auto Repeat Battle (08/12, shared/report.py):
- 1 nút ở góc trên (con bọ, gộp Báo lỗi + Góp ý như bản Android, 12/12) nằm giữa GitHub và Ủng hộ, chú thích tiếng Anh /
  tiếng Việt khi rê chuột; bấm mở menu Báo lỗi… / Góp ý…;
- chọn một mục mở cửa sổ báo lỗi của tool: thông tin kỹ thuật riêng (cỡ cửa sổ game, cài đặt chạy, lý do dừng gần nhất), màu nền và
  ngôn ngữ đang dùng, file báo lỗi = log của 3 lần chạy gần nhất + logs/app_error.log (không có ảnh game);
- lỗi bất ngờ trong giao diện: vẫn ghi logs/app_error.log, mời báo lỗi một lần mỗi lần chạy, không bao giờ mời khi đang
  chạy (khi đó: hộp thoại báo lỗi cũ, và lần mời vẫn còn cho lỗi sau);
- trong cửa sổ chung: menu của nút góc mở cửa sổ báo lỗi của chính tool, chỉ một cửa sổ (menu Báo lỗi… / Góp ý… dưới Arky đã bỏ, 08/12);
- ô khoá (vd. ô Mua tối đa của hàng Leif) mờ theo màu c['disabled'] của bảng màu, như Secret Shop, ở cả nền sáng và tối;
- thanh nút rộng thêm vẫn vừa cỡ cửa sổ cố định (TOOL_SIZE) ở tỉ lệ 100 % và 150 %, cả hai ngôn ngữ, mọi chữ trạng thái;
- chế độ Giả lập + mở Nâng cao vẫn vừa chiều cao TOOL_SIZE (dư >= 4 px) ở 100 % / 150 %, cả hai ngôn ngữ, mọi trạng thái
  của thẻ Game.
Phím tắt giả (không đăng ký phím thật), dữ liệu tạm (cả %LOCALAPPDATA%), không đụng tới game. Không mở trình duyệt, không
chạy chương trình nào, không chép vào clipboard thật (report.open_link / copy_text / reveal, webbrowser.open và
subprocess.Popen là hàm giả); hộp thoại là hàm giả; mọi cửa sổ con gần như trong suốt; menu của nút góc không hiện thật
(choose: tk_popup giả)."""
import json
import os
import subprocess
import sys
import threading
import time
import tkinter as tk
import zipfile
from tkinter import messagebox
from types import SimpleNamespace

import _common      # trước app / arb: dữ liệu tạm (cả %LOCALAPPDATA%), không tìm game, phím tắt / âm báo giả
from _common import DATA
from fakes import FakeHub, sandbox_report  # noqa: E402
import i18n  # noqa: E402
import arb  # noqa: E402
import report  # noqa: E402
from hub_link import TOOL_SIZE, VERSION  # noqa: E402
from ui_style import PALETTES, IconBar  # noqa: E402

app = _common.setup_app()
KEY = 'auto-repeat-battle'
# report.open_link / copy_text / reveal, webbrowser.open, messagebox.askyesno giả (tests/fakes.py): REC.opened, REC.copied,
# REC.revealed, REC.browser, REC.asked = (tiêu đề, lời hỏi, icon); REC.answer = câu trả lời của hộp thoại "Báo lỗi này?"
REC = SimpleNamespace(answer=False)
for _patch in sandbox_report(REC):
    _patch.start()
POPEN, shown = [], []
subprocess.Popen = lambda *args, **kw: POPEN.append(args)
messagebox.showerror = lambda *args, **kw: shown.append((args, kw))


def started():
    """Mọi lần mở trình duyệt / Explorer / chương trình (phải luôn rỗng)."""
    return REC.browser + [('reveal', path) for path in REC.revealed] + [('Popen', args) for args in POPEN]


real_top = tk.Toplevel.__init__


def faint(self, *args, **kw):                 # cửa sổ con (cửa sổ báo lỗi, chú thích) gần như trong suốt
    real_top(self, *args, **kw)
    self.attributes('-alpha', 0.01)


tk.Toplevel.__init__ = faint

# `tk scaling` đặt ở một cửa sổ Tk còn giữ cho cửa sổ mở sau trong cùng tiến trình: chữ mặc định (ô nhập, ô chọn) của cửa
# sổ sau dựng sai cỡ, đo cỡ thấp hơn thật (150 % rồi 150 %: thấp 26 px). Đọc độ phóng gốc trước mọi cửa sổ khác, đặt lại
# trước mỗi lần mở tool để đo cỡ (reset_scaling).
_first = tk.Tk()
NATIVE_SCALING = float(_first.tk.call('tk', 'scaling'))
_first.destroy()


def reset_scaling():
    """Trả `tk scaling` về độ phóng gốc: cửa sổ mở sau dựng chữ như khi mở tool lần đầu trong một tiến trình mới."""
    root = tk.Tk()
    root.tk.call('tk', 'scaling', NATIVE_SCALING)
    root.destroy()


def open_app(lang='en', scaling=None):
    """Mở tool như main(): report_callback_exception = report_error. scaling: điểm ảnh mỗi point của Tk (96 dpi = 100 %:
    96 / 72; 144 dpi = 150 %: 2.0), đặt trước khi dựng giao diện như khi Windows phóng to màn hình."""
    return _common.open_app({'language': lang, 'theme': 'light', 'pin_game': False, 'runs': 25, 'tap_delay': True},
                            scaling, report_errors=True)


def pump(a, done, secs=10.0):
    end = time.time() + secs
    while not done() and time.time() < end:
        a.root.update()
        time.sleep(0.02)
    return done()


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(text)


def choose(button, index):
    """Bấm nút Báo lỗi rồi chọn mục `index` của menu (0 = Báo lỗi…, 1 = Góp ý…); trả về chữ các mục. tk_popup thật chạy vòng
    lặp riêng tới khi menu đóng (treo bài test): thay tạm bằng hàm chỉ ghi lại menu."""
    menus, real = [], tk.Menu.tk_popup
    tk.Menu.tk_popup = lambda menu, x, y, entry='': menus.append(menu)
    try:
        button.invoke()
    finally:
        tk.Menu.tk_popup = real
    menu = menus[-1]
    labels = [menu.entrycget(i, 'label') for i in range(menu.index('end') + 1)]
    if index is not None:
        menu.invoke(index)
    menu.destroy()
    return labels


def safe(results, name, check):
    """Chạy một nhóm kiểm tra; lỗi (vd. bản cũ: thanh chưa có nút Báo lỗi) thành một dòng FAIL, không dừng cả bài."""
    try:
        check()
    except Exception as e:
        results.append((name, False, repr(e)))


def bar_checks(a, results):
    bar = a.bar
    order = [next(k for k, w in bar.buttons.items() if w is slave) for slave in bar.frame.pack_slaves()]
    results.append(('thanh của tool: GitHub, Báo lỗi, Ủng hộ sau 4 nút góc (không còn nút Góp ý riêng)',
                    order == list(IconBar.ORDER) + ['github', 'report', 'sponsor'] and 'feedback' not in bar.buttons,
                    str(order)))
    image = str(bar.buttons['report'].cget('image')[0])
    results.append(('nút Báo lỗi vẽ con bọ', image == 'skin_icon_bug', image))

    def tip():
        bar.buttons['report'].event_generate('<Enter>')
        text = bar.link_tips['report'].text
        bar.buttons['report'].event_generate('<Leave>')     # rời chuột ngay: không mở cửa sổ chú thích
        return text
    got = tip()
    results.append(('chú thích tiếng Anh khi rê chuột', got == 'Report a problem or send feedback', got))
    got = choose(bar.buttons['report'], None)
    results.append(('bấm Báo lỗi -> menu Report a problem… / Send feedback…', got == ['Report a problem…', 'Send feedback…'],
                    str(got)))
    a.set_language('vi')
    a.root.update()
    got = tip()
    results.append(('đổi sang tiếng Việt -> chú thích tiếng Việt', got == 'Báo lỗi hoặc góp ý', got))
    got = choose(bar.buttons['report'], None)
    results.append(('đổi sang tiếng Việt -> menu Báo lỗi… / Góp ý…', got == ['Báo lỗi…', 'Góp ý…'], str(got)))


def window_checks(a, results):
    """Đang tiếng Việt (bar_checks đổi). Có lịch sử một lần chạy lỗi, 4 log lần chạy, logs/app_error.log, và cửa sổ chung đã
    biết có bản mới hơn."""
    write(arb.HISTORY, 'started,minutes,battles,target,leif,outcome,result\n'
                        '2026-12-07 10:00:00,1.0,1,5,0,failed,Unknown screen.\n')
    for day in (1, 2, 3, 4):
        write(os.path.join(app.LOGS, f'run_2026120{day}_100000.log'), f'10:00:0{day} run {day}\n')
    write(os.path.join(app.LOGS, 'app_error.log'), '--- 2026-12-07 10:00:00\nTraceback: old error\n')
    write(os.path.join(os.environ['LOCALAPPDATA'], 'Arkysuite', 'settings.json'), json.dumps({'latest': '9.9.9'}))
    REC.opened.clear()
    REC.copied.clear()
    choose(a.bar.buttons['report'], 0)
    win = report.window(KEY)
    rw = win.report
    results.append(('menu Báo lỗi… -> cửa sổ Báo lỗi của tool, tiếng Việt, theo cửa sổ tool',
                    (rw.kind, win.title(), rw.ctx['tool'], rw.c is a.skin.colors) == ('bug', 'Báo lỗi', 'Auto Repeat Battle', True),
                    f'{rw.kind} | {win.title()} | {rw.ctx["tool"]}'))
    details = rw.widgets['details_box'].get('1.0', 'end')
    want = [f'Arkysuite {VERSION} (from source) · Auto Repeat Battle · language vi', 'Game window: not found', 'Run state: idle',
            'Run settings: runs: 25, max_minutes: 0', 'tap_delay: true', 'Options: pin_game: false',
            'stop_hotkey: f8, theme: light', 'Last stop: failed: Unknown screen.', 'Last error: none']
    missing = [w for w in want if w not in details]
    results.append(('thông tin kỹ thuật: phiên bản, cỡ cửa sổ game, trạng thái, cài đặt chạy, lý do dừng gần nhất',
                    not missing, f'thiếu {missing}' if missing else details.strip().replace('\n', ' / ')))
    # form gửi trong app (20/12): không câu giới thiệu; ô tích Gửi kèm file báo lỗi và nút Xem ▸ cùng một dòng; ô chữ đóng sẵn
    box, toggle = rw.widgets['details_box'], rw.widgets.get('details_toggle')
    same_row = toggle is not None and rw.widgets['attach'].master is toggle.master
    results.append(('cửa sổ gọn: không câu giới thiệu, ô tích Gửi kèm file báo lỗi + Xem ▸ một dòng, ô thông tin kỹ thuật đóng sẵn',
                    'intro' not in rw.widgets and same_row and not box.master.winfo_manager()
                    and toggle.cget('text') == 'Xem ▸', f'{toggle.cget("text") if toggle else "không có nút Xem"} | '
                    f'ô chữ {"hiện" if box.master.winfo_manager() else "ẩn"}'))
    if toggle is not None:
        a.root.update()                         # nút chữ phải hiện rồi mới nhận cú bấm chuột giả
        toggle.event_generate('<Button-1>')
        a.root.update()
        shown = (box.winfo_ismapped(), toggle.cget('text'))
        toggle.focus_force()                    # phím Enter tới nút chữ đang được chọn (focus)
        toggle.event_generate('<Return>')
        a.root.update()
        results.append(('bấm Xem ▸ -> ô thông tin kỹ thuật hiện, chữ thành Ẩn ▾; Enter -> ẩn lại',
                        shown == (True, 'Ẩn ▾') and not box.master.winfo_manager() and toggle.cget('text') == 'Xem ▸',
                        f'sau khi bấm {shown}, sau Enter {toggle.cget("text")}'))
    labels = [rw.widgets[k].cget('text') for k in ('summary_label', 'what_label', 'contact_label', 'send', 'cancel', 'github')]
    results.append(('form Báo lỗi: Tóm tắt, Chuyện gì đã xảy ra?, Email, Gửi / Huỷ, liên kết GitHub (tiếng Việt)',
                    labels == ['Tóm tắt', 'Chuyện gì đã xảy ra? (không bắt buộc)', 'Email để tác giả trả lời (không bắt buộc)',
                               'Gửi', 'Huỷ', 'Báo công khai trên GitHub'], str(labels)))
    old = rw.widgets.get('old_version')
    results.append(('cửa sổ chung đã biết bản 9.9.9 -> nhắc cập nhật trước', old is not None and '9.9.9' in old.cget('text'),
                    old.cget('text') if old else 'không có'))
    results.append(('ô tích Gửi kèm file báo lỗi (tích sẵn) và ô tích ảnh game (không tích sẵn)',
                    'file_pictures' in rw.widgets and rw.attach.get() and not rw.pictures.get(), ', '.join(sorted(rw.widgets))))

    diag_dir = os.path.join(arb.DIAG, 'run_20261204_100000')
    os.makedirs(diag_dir, exist_ok=True)
    open(os.path.join(arb.LOGS, '20261204_100000_unknown.png'), 'wb').write(b'png')
    open(os.path.join(diag_dir, '01_100000_-0.5s.jpg'), 'wb').write(b'jpg')

    files = []                                  # make_zip gọi make_file ở luồng riêng: thử đúng như vậy
    worker = threading.Thread(target=lambda: files.extend(rw.ctx['make_file'](False)))
    worker.start()
    worker.join(10)
    names = [arc for arc, _, _ in files]
    results.append(('file báo lỗi: 3 log lần chạy mới nhất + logs/app_error.log, đều là chữ (luồng riêng)',
                    names == ['logs/run_20261202_100000.log', 'logs/run_20261203_100000.log', 'logs/run_20261204_100000.log',
                              'logs/app_error.log'] and all(is_text for _, _, is_text in files), str(names)))
    pic_names = [arc for arc, _, _ in rw.ctx['make_file'](True)]
    results.append(('file báo lỗi có tích ảnh game -> thêm ảnh lỗi và ảnh diag',
                    'logs/20261204_100000_unknown.png' in pic_names
                    and 'logs/diag/run_20261204_100000/01_100000_-0.5s.jpg' in pic_names, str(pic_names)))
    rw.github()                                 # Báo công khai trên GitHub: tạo file (luồng riêng), mở form, mở thư mục
    made = pump(a, lambda: rw.file_job is None and bool(REC.opened))
    inside = []
    if made and rw.file:
        with zipfile.ZipFile(rw.file) as z:
            inside = sorted(z.namelist())
    results.append(('Báo công khai trên GitHub -> zip trong <thư mục dữ liệu tạm>\\reports, có details.txt và đúng các file '
                    'trên; mở thư mục chứa file',
                    made and os.path.dirname(rw.file or '') == os.path.join(DATA, 'reports')
                    and inside == sorted(names + ['details.txt']) and REC.revealed == [rw.file], f'{rw.file} {inside}'))
    REC.revealed.clear()                        # Explorer giả (report.reveal): không tính là mở chương trình thật
    url = REC.opened[-1] if REC.opened else ''
    results.append(('Báo công khai trên GitHub -> form bug.yml, tiêu đề [Auto Repeat Battle], có thông tin kỹ thuật',
                    url.startswith(report.ISSUE_URL + '?template=bug.yml&title=%5BAuto%20Repeat%20Battle%5D%20&tool=Auto%20'
                                   f'Repeat%20Battle&version={VERSION}&env=') and 'labels=' not in url, url[:160]))
    clip = REC.copied[-1] if REC.copied else ''
    hint = i18n.STRINGS['hint']['vi']           # dòng đầu của nhật ký tự đổi theo ngôn ngữ đang chọn (tiếng Việt)
    results.append(('clipboard: thông tin kỹ thuật + các dòng nhật ký cuối của tool',
                    'Game window: not found' in clip and f'Last log lines:\n{hint}' in clip, clip[-120:].replace('\n', ' / ')))

    a.toggle_theme()                            # nền tối: cửa sổ Góp ý mở theo màu nền đang dùng
    a.root.update()
    choose(a.bar.buttons['report'], 1)
    new = report.window(KEY)
    results.append(('menu Góp ý… -> cửa sổ Báo lỗi đóng, cửa sổ Góp ý mở theo nền tối',
                    new is not None and new.report.kind == 'idea' and not win.winfo_exists()
                    and new.report.c['bg'] == PALETTES['dark']['bg'] and new.title() == 'Góp ý',
                    f'{new.report.kind if new else None} | {new.title() if new else ""}'))
    opened = len(REC.opened)
    new.report.widgets['idea'].insert('1.0', 'Thêm hẹn giờ dừng')
    new.report.widgets['send'].invoke()         # chạy từ mã nguồn (test): không gửi, báo một dòng, chữ giữ nguyên
    status = new.report.status.cget('text')
    results.append(('Góp ý -> Gửi khi chạy từ mã nguồn: không gửi, báo "Bản thử nghiệm không gửi báo lỗi", chữ giữ nguyên',
                    status == 'Bản thử nghiệm không gửi báo lỗi. Hãy báo trên GitHub.' and len(REC.opened) == opened
                    and new.report.value('idea') == 'Thêm hẹn giờ dừng', status))
    new.report.close()
    a.toggle_theme()
    results.append(('không mở trình duyệt / chương trình thật nào', started() == [], str(started())))


def error_checks(a, results):
    """Lỗi trong một hàm của giao diện (Tk gọi report_callback_exception = app.report_error)."""
    log = os.path.join(app.LOGS, 'app_error.log')

    def fail(error):
        def boom():
            raise error
        before = len(REC.asked), len(shown)
        a.root.after(0, boom)
        pump(a, lambda: (len(REC.asked), len(shown)) != before, secs=5)

    report._prompts.clear()
    REC.asked.clear()
    shown.clear()
    REC.answer = False
    REC.mute = False
    a.set_language('en')
    a.root.update()
    fail(ValueError('boom one'))
    with open(log, encoding='utf-8') as f:
        logged = f.read()
    ok = len(REC.asked) == 1 and not shown and 'ValueError: boom one' in logged
    title, message, icon = REC.asked[0] if REC.asked else (None, '', None)
    results.append(('lỗi đầu tiên -> ghi app_error.log như cũ, hỏi "Report this problem?" (biểu tượng lỗi), không hộp thoại cũ',
                    ok and title == 'Auto Repeat Battle' and icon == 'error'
                    and message.startswith('Something went wrong: ValueError: boom one\n\nReport this problem?'),
                    str((title, message))[:160]))
    results.append(('trả lời Không -> không mở cửa sổ báo lỗi', report.window(KEY) is None, str(report.window(KEY))))
    REC.mute = True
    fail(KeyError('boom two'))
    results.append(('lỗi thứ hai (tích Không hỏi lại hôm nay) -> hỏi xong tắt hết ngày',
                    len(REC.asked) == 2 and report.is_muted_today(a.report_ctx), str(len(REC.asked))))
    REC.mute = False
    fail(KeyError('boom muted'))
    results.append(('lỗi khi đã chọn Không hỏi lại hôm nay -> không hỏi, hộp thoại báo lỗi cũ',
                    len(REC.asked) == 2 and len(shown) == 1, str(shown)[:160]))
    mute_path = report._mute_path(a.report_ctx)
    if mute_path and os.path.exists(mute_path):
        os.remove(mute_path)
    a.state = 'running'                       # đang chạy: không bật cửa sổ nào đè lên game
    fail(RuntimeError('boom three'))
    results.append(('đang chạy -> không hỏi, hộp thoại báo lỗi cũ', len(REC.asked) == 2 and len(shown) == 2,
                    f'hỏi {len(REC.asked)}, hộp thoại cũ {len(shown)}'))
    a.state = 'idle'
    REC.answer = True
    fail(ZeroDivisionError('boom four'))
    win = report.window(KEY)
    details = win.report.widgets['details_box'].get('1.0', 'end') if win else ''
    results.append(('chạy xong, lỗi kế tiếp -> vẫn hỏi (lần đang chạy không tính); Có -> cửa sổ Báo lỗi kèm lỗi đó',
                    len(REC.asked) == 3 and len(shown) == 2 and win is not None and win.report.kind == 'bug'
                    and 'Last error: ZeroDivisionError: boom four' in details and 'in boom' in details,
                    details[details.find('Last error'):][:160].replace('\n', ' / ')))
    if win:
        win.report.close()


def entry_checks(a, results):
    """Ô khoá (ô Mua tối đa của hàng Leif khi chưa bật mua) mờ theo c['disabled'] như Secret Shop (bản cũ: c['muted'])."""
    a.buy_var.set(False)
    a.update_leif_row()
    for _ in range(2):                          # nền hiện tại, rồi nền kia; cuối cùng trở về nền ban đầu
        theme, c = a.cfg.theme, a.palette()
        got = [str(color) for state, color in ((tuple(str(s) for s in m[:-1]), m[-1])
                                               for m in a.style.map('TEntry', 'foreground')) if state == ('disabled',)]
        results.append((f'nền {theme}: ô khoá (TEntry disabled) mờ theo c["disabled"] {c["disabled"]}',
                        got == [c['disabled']] and a.leif_entry.instate(['disabled']), f'{got} (muted {c["muted"]})'))
        a.toggle_theme()
        a.root.update()


def hub_checks(results):
    """Tool đang chạy trong cửa sổ chung: menu của nút góc mở cửa sổ báo lỗi của chính tool (đủ thông tin, file báo lỗi, ngôn ngữ
    chung), bấm lại vẫn chỉ một cửa sổ. Menu Báo lỗi… / Góp ý… dưới Arky đã bỏ (08/12): tool không còn đặt hub.on_report."""
    with open(arb.SETTINGS, 'w', encoding='utf-8') as f:
        json.dump({'language': 'en', 'theme': 'light', 'pin_game': False}, f)
    hub = FakeHub('vi')
    try:
        a = app.App(hub)
        hub.update()
        results.append(('trong cửa sổ chung: tool không còn nhận menu Báo lỗi / Góp ý (không đặt hub.on_report)',
                        a.hub is hub and 'on_report' not in vars(hub), str(sorted(k for k in vars(hub) if k.startswith('on_')))))
        choose(a.bar.buttons['report'], 0)
        hub.update()
        win = report.window(KEY)
        rw = win.report if win else None
        results.append(('menu Báo lỗi… trong cửa sổ chung -> cửa sổ Báo lỗi của tool (thông tin của tool, file báo lỗi, ngôn ngữ chung)',
                        rw is not None and (rw.kind, win.title(), rw.ctx is a.report_ctx, rw.c is a.skin.colors)
                        == ('bug', 'Báo lỗi', True, True) and 'attach' in rw.widgets,
                        f'{rw.kind} | {win.title()} | {rw.ctx["tool"]}' if rw else 'không có cửa sổ'))
        choose(a.bar.buttons['report'], 0)      # chọn lại Báo lỗi… ở nút góc: vẫn chỉ một cửa sổ báo lỗi
        hub.update()
        # cửa sổ còn ở trang đầu được dựng lại cho thông tin mới (report.open_report), nhưng vẫn chỉ có một cửa sổ
        opened = [w for w in hub.winfo_children() if getattr(w, 'report', None) and w.winfo_exists()]
        results.append(('chọn lại Báo lỗi… -> vẫn đúng một cửa sổ Báo lỗi',
                        len(opened) == 1 and report.window(KEY) is opened[0] and opened[0].report.kind == 'bug',
                        str(opened)))
        choose(a.bar.buttons['report'], 1)
        hub.update()
        new = report.window(KEY)
        results.append(('menu Góp ý… trong cửa sổ chung -> cửa sổ Góp ý của tool', new is not None and new.report.kind == 'idea'
                        and new.title() == 'Góp ý', f'{new.report.kind} | {new.title()}' if new else 'không có cửa sổ'))
        if new:
            new.report.close()
    finally:
        hub.destroy()
    results.append(('không mở trình duyệt / chương trình thật nào (cửa sổ chung)', started() == [], str(started())))


def width_checks(results):
    """Cỡ cửa sổ cố định = TOOL_SIZE x tỉ lệ; hàng trên (chữ trạng thái + thanh nút) phải vừa bề rộng đó với mọi chữ trạng
    thái, nếu không cửa sổ sẽ rộng ra (fit_window chỉ tăng)."""
    statuses = [key for key in i18n.STRINGS if key.startswith('st_')]
    for label, scaling in (('100 %', 96 / 72), ('150 %', 2.0)):
        for lang in ('en', 'vi'):
            reset_scaling()
            a = open_app(lang, scaling)
            try:
                px, header = a.skin.px, a.bar.frame.master
                room = header.winfo_width()             # bề rộng hàng trên trong cửa sổ cỡ cố định
                too_wide = []
                for key in statuses:
                    a.status_label.config(text=f'●  {app.t(key)}')
                    a.root.update_idletasks()
                    if header.winfo_reqwidth() > room:
                        too_wide.append(key)
                a.status_label.config(text=f'●  {app.t("st_waiting")}')
                a.root.update()
                pill = a.status_label.winfo_x() + a.status_label.winfo_width()
                mapped = a.bar.buttons['report'].winfo_ismapped()
                results.append((f'{label} {lang}: nút Báo lỗi hiện, hàng trên vừa cửa sổ, cửa sổ vẫn đúng cỡ chung',
                                mapped and not too_wide and a.bar.frame.winfo_x() >= pill
                                and a.root.winfo_reqwidth() <= px(TOOL_SIZE[0]) and a._min_size[0] == px(TOOL_SIZE[0])
                                and a.root.winfo_width() == px(TOOL_SIZE[0]),
                                f'tỉ lệ {a.skin.scale:.2f}, hàng trên cần {header.winfo_reqwidth()}/{room} px, thanh nút '
                                f'{a.bar.frame.winfo_reqwidth()} px, cửa sổ {a.root.winfo_width()} (cỡ chung {px(TOOL_SIZE[0])}), '
                                f'quá rộng: {too_wide}'))
            finally:
                a.root.destroy()


# mọi trạng thái của thẻ Game ở chế độ Giả lập: (tên, lỗi của AdbGame, thấy máy, tên giả lập, Địa chỉ ADB tự nhập)
EMU_STATES = (('không thấy giả lập + Cách bật ADB', 'adb_no_emulator', False, None, ''),
              ('BlueStacks tắt ADB + nút Bật ADB giúp tôi', 'adb_off_bluestacks', False, None, ''),
              ('giả lập chặn ADB', 'adb_refused', False, None, ''),
              ('Địa chỉ ADB tự nhập, máy chưa kết nối', 'adb_preferred_missing', False, None, '127.0.0.1:5555'),
              ('thấy BlueStacks', None, True, 'BlueStacks', ''),
              ('thấy MEmu (thêm ô tự mở lại cửa sổ)', None, True, 'MEmu', ''))


def emulator_height_checks(results):
    """Chế độ Giả lập + mở Nâng cao là lúc cột trái cao nhất: mọi trạng thái của thẻ Game vẫn vừa chiều cao cỡ chung
    TOOL_SIZE, còn dư >= 4 px, ở 100 % / 150 %, cả hai ngôn ngữ (nếu không cửa sổ cao hơn cỡ chung)."""
    for label, scaling in (('100 %', 96 / 72), ('150 %', 2.0)):
        for lang in ('en', 'vi'):
            reset_scaling()
            a = _common.open_app({'language': lang, 'theme': 'light', 'pin_game': False, 'source': 'emulator'}, scaling,
                                 report_errors=True)
            try:
                pump(a, lambda: not a.emu.searching, 5)
                if not a.advanced.opened:
                    a.advanced.toggle()
                e, w, px = a.emu, a.emu.emu_window, a.skin.px
                heights = []
                for name, problem, found, emulator, address in EMU_STATES:
                    e.adb_var.set(address)
                    w.problem, e.window_found = problem, found
                    if emulator:
                        w.emulator, w.size = emulator, (1920, 1080)
                    e.show_emulator_status()
                    for _ in range(8):
                        a.root.update()
                    heights.append((a.root.winfo_reqheight(), name))
                need, name = max(heights)
                results.append((f'{label} {lang}: Giả lập + mở Nâng cao, mọi trạng thái thẻ Game vừa chiều cao cỡ chung, '
                                f'dư >= 4 px', need <= px(TOOL_SIZE[1]) - px(4),
                                f'cao nhất {need} px ({name}), cỡ chung {px(TOOL_SIZE[1])}'))
            finally:
                a.root.destroy()


def main():
    results = []
    a = open_app('en')
    try:
        safe(results, 'nút Báo lỗi / Góp ý trên thanh của tool', lambda: bar_checks(a, results))
        safe(results, 'cửa sổ Báo lỗi / Góp ý của tool', lambda: window_checks(a, results))
        safe(results, 'mời báo lỗi sau lỗi bất ngờ', lambda: error_checks(a, results))
        safe(results, 'ô khoá mờ theo c["disabled"]', lambda: entry_checks(a, results))
    finally:
        a.root.destroy()
    safe(results, 'nút Báo lỗi / Góp ý trong cửa sổ chung', lambda: hub_checks(results))
    safe(results, 'bề rộng ở 100 % / 150 %', lambda: width_checks(results))
    safe(results, 'chiều cao ở chế độ Giả lập + Nâng cao', lambda: emulator_height_checks(results))
    return _common.report(results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
