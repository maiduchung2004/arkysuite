"""Báo lỗi / Góp ý trong Auto Repeat Battle (08/12, shared/report.py):
- 2 nút ở góc trên (con bọ, bong bóng thoại) nằm giữa GitHub và Ủng hộ, chú thích tiếng Anh / tiếng Việt khi rê chuột;
- bấm mở cửa sổ báo lỗi của tool: thông tin kỹ thuật riêng (cỡ cửa sổ game, cài đặt chạy, lý do dừng gần nhất), màu nền và
  ngôn ngữ đang dùng, file báo lỗi = log của 3 lần chạy gần nhất + logs/app_error.log (không có ảnh game);
- lỗi bất ngờ trong giao diện: vẫn ghi logs/app_error.log, mời báo lỗi một lần mỗi lần chạy, không bao giờ mời khi đang
  chạy (khi đó: hộp thoại báo lỗi cũ, và lần mời vẫn còn cho lỗi sau);
- trong cửa sổ chung: nút góc mở cửa sổ báo lỗi của chính tool, chỉ một cửa sổ (menu Báo lỗi… / Góp ý… dưới Arky đã bỏ, 08/12);
- ô khoá (vd. ô Mua tối đa của hàng Leif) mờ theo màu c['disabled'] của bảng màu, như Secret Shop, ở cả nền sáng và tối;
- thanh nút rộng thêm vẫn vừa cỡ cửa sổ cố định (TOOL_SIZE) ở tỉ lệ 100 % và 150 %, cả hai ngôn ngữ, mọi chữ trạng thái.
Phím tắt giả (không đăng ký phím thật), dữ liệu tạm (cả %LOCALAPPDATA%), không đụng tới game. Không mở trình duyệt, không
chạy chương trình nào, không chép vào clipboard thật (report.open_link / copy_text / reveal, webbrowser.open và
subprocess.Popen là hàm giả); hộp thoại là hàm giả; mọi cửa sổ con gần như trong suốt."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
import webbrowser
import zipfile
from tkinter import messagebox

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
TMP = tempfile.mkdtemp()
os.environ['LOCALAPPDATA'] = os.path.join(TMP, 'localappdata')     # report.latest_known không đọc cài đặt thật của cửa sổ chung
import app  # noqa: E402
import i18n  # noqa: E402
import rbsc  # noqa: E402
import report  # noqa: E402
from hub_link import TOOL_SIZE, VERSION  # noqa: E402
from ui_style import PALETTES, IconBar  # noqa: E402

sys.stdout.reconfigure(encoding='utf-8')      # in được tiếng Việt cả khi đầu ra bị chuyển sang tệp / ống (pipe)
DATA = os.path.join(TMP, 'data')
rbsc.SETTINGS, app.LOGS, app.DATA = os.path.join(TMP, 'settings.json'), os.path.join(DATA, 'logs'), DATA
rbsc.HISTORY = os.path.join(app.LOGS, 'history.csv')
rbsc.GameWindow.find = lambda self: False     # không bao giờ tìm cửa sổ game thật
app.Hotkey = lambda name, callback: None      # phím tắt giả: không đăng ký phím thật
app.play_sound = lambda ok: None
KEY = 'auto-repeat-battle'
opened, copied, started, asked, shown = [], [], [], [], []
answer = [False]                              # câu trả lời của hộp thoại "Báo lỗi này?"
report.open_link = lambda url: opened.append(url) or True
report.copy_text = lambda widget, value: copied.append(value)
report.reveal = lambda path: started.append(('reveal', path))
webbrowser.open = lambda *args, **kw: started.append(('webbrowser.open', args)) or True
subprocess.Popen = lambda *args, **kw: started.append(('Popen', args))
messagebox.askyesno = lambda *args, **kw: asked.append((args, kw)) or answer[0]
messagebox.showerror = lambda *args, **kw: shown.append((args, kw))
real_top = tk.Toplevel.__init__


def faint(self, *args, **kw):                 # cửa sổ con (cửa sổ báo lỗi, chú thích) gần như trong suốt
    real_top(self, *args, **kw)
    self.attributes('-alpha', 0.01)


tk.Toplevel.__init__ = faint


def open_app(lang='en', scaling=None):
    """Mở tool như main(): report_callback_exception = report_error. scaling: điểm ảnh mỗi point của Tk (96 dpi = 100 %:
    96 / 72; 144 dpi = 150 %: 2.0), đặt trước khi dựng giao diện như khi Windows phóng to màn hình."""
    with open(rbsc.SETTINGS, 'w', encoding='utf-8') as f:
        json.dump({'language': lang, 'theme': 'light', 'pin_game': False, 'runs': 25, 'tap_delay': True}, f)
    root = tk.Tk()
    if scaling:
        root.tk.call('tk', 'scaling', scaling)
    root.attributes('-alpha', 0.01)
    root.report_callback_exception = app.report_error
    a = app.App(root)
    root.update()
    return a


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


def safe(results, name, check):
    """Chạy một nhóm kiểm tra; lỗi (vd. bản cũ: thanh chưa có nút Báo lỗi) thành một dòng FAIL, không dừng cả bài."""
    try:
        check()
    except Exception as e:
        results.append((name, False, repr(e)))


def bar_checks(a, results):
    bar = a.bar
    order = [next(k for k, w in bar.buttons.items() if w is slave) for slave in bar.frame.pack_slaves()]
    results.append(('thanh của tool: GitHub, Báo lỗi, Góp ý, Ủng hộ sau 4 nút góc',
                    order == list(IconBar.ORDER) + ['github', 'report', 'feedback', 'sponsor'], str(order)))
    images = [str(bar.buttons[k].cget('image')[0]) for k in ('report', 'feedback')]
    results.append(('nút Báo lỗi vẽ con bọ, nút Góp ý vẽ bong bóng thoại', images == ['skin_icon_bug', 'skin_icon_comment'],
                    ' | '.join(images)))

    def tips():
        got = []
        for key in ('report', 'feedback'):
            bar.buttons[key].event_generate('<Enter>')
            got.append(bar.link_tips[key].text)
            bar.buttons[key].event_generate('<Leave>')     # rời chuột ngay: không mở cửa sổ chú thích
        return tuple(got)
    got = tips()
    results.append(('chú thích tiếng Anh khi rê chuột', got == ('Report a problem', 'Send feedback'), ' | '.join(got)))
    a.set_language('vi')
    a.root.update()
    got = tips()
    results.append(('đổi sang tiếng Việt -> chú thích tiếng Việt', got == ('Báo lỗi', 'Góp ý'), ' | '.join(got)))


def window_checks(a, results):
    """Đang tiếng Việt (bar_checks đổi). Có lịch sử một lần chạy lỗi, 4 log lần chạy, logs/app_error.log, và cửa sổ chung đã
    biết có bản mới hơn."""
    write(rbsc.HISTORY, 'started,minutes,battles,target,leif,outcome,result\n'
                        '2026-12-07 10:00:00,1.0,1,5,0,failed,Unknown screen.\n')
    for day in (1, 2, 3, 4):
        write(os.path.join(app.LOGS, f'run_2026120{day}_100000.log'), f'10:00:0{day} run {day}\n')
    write(os.path.join(app.LOGS, 'app_error.log'), '--- 2026-12-07 10:00:00\nTraceback: old error\n')
    write(os.path.join(os.environ['LOCALAPPDATA'], 'Arkysuite', 'settings.json'), json.dumps({'latest': '9.9.9'}))
    opened.clear()
    copied.clear()
    a.bar.buttons['report'].invoke()
    win = report.window(KEY)
    rw = win.report
    results.append(('bấm Báo lỗi -> cửa sổ Báo lỗi của tool, tiếng Việt, theo cửa sổ tool',
                    (rw.kind, win.title(), rw.ctx['tool'], rw.c is a.skin.colors) == ('bug', 'Báo lỗi', 'Auto Repeat Battle', True),
                    f'{rw.kind} | {win.title()} | {rw.ctx["tool"]}'))
    details = rw.widgets['details_box'].get('1.0', 'end')
    want = [f'Arkysuite {VERSION} (from source) · Auto Repeat Battle · language vi', 'Game window: not found', 'Run state: idle',
            'Run settings: runs: 25, max_minutes: 0', 'tap_delay: true', 'Options: window_size: 1280x720, pin_game: false',
            'stop_hotkey: f8, theme: light', 'Last stop: failed: Unknown screen.', 'Last error: none']
    missing = [w for w in want if w not in details]
    results.append(('thông tin kỹ thuật: phiên bản, cỡ cửa sổ game, trạng thái, cài đặt chạy, lý do dừng gần nhất',
                    not missing, f'thiếu {missing}' if missing else details.strip().replace('\n', ' / ')))
    # cửa sổ gọn (08/12): không câu giới thiệu; ô tích, ghi chú đã che tên và nút Xem ▸ cùng một dòng; ô chữ đóng sẵn
    box, toggle = rw.widgets['details_box'], rw.widgets.get('details_toggle')
    same_row = toggle is not None and rw.widgets['details_include'].master is toggle.master \
        is rw.widgets['details_scrubbed'].master
    results.append(('cửa sổ gọn: không câu giới thiệu, ô tích + "đã che tên" + Xem ▸ một dòng, ô thông tin kỹ thuật đóng sẵn',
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
    file_row = rw.widgets['file_title'].master
    results.append(('File log (không bắt buộc) và nút Tạo file cùng một dòng',
                    rw.widgets['file_title'].cget('text') == 'File log (không bắt buộc)'
                    and rw.widgets['file_create'].master.master is file_row, rw.widgets['file_title'].cget('text')))
    old = rw.widgets.get('old_version')
    results.append(('cửa sổ chung đã biết bản 9.9.9 -> nhắc cập nhật trước', old is not None and '9.9.9' in old.cget('text'),
                    old.cget('text') if old else 'không có'))
    results.append(('có phần file báo lỗi, không có ô tích ảnh game',
                    'file_create' in rw.widgets and 'file_pictures' not in rw.widgets, ', '.join(sorted(rw.widgets))))

    files = []                                  # make_zip gọi make_file ở luồng riêng: thử đúng như vậy
    worker = threading.Thread(target=lambda: files.extend(rw.ctx['make_file'](False)))
    worker.start()
    worker.join(10)
    names = [arc for arc, _, _ in files]
    results.append(('file báo lỗi: 3 log lần chạy mới nhất + logs/app_error.log, đều là chữ (luồng riêng)',
                    names == ['logs/run_20261202_100000.log', 'logs/run_20261203_100000.log', 'logs/run_20261204_100000.log',
                              'logs/app_error.log'] and all(is_text for _, _, is_text in files), str(names)))
    rw.widgets['file_create'].invoke()
    made = pump(a, lambda: rw.file is not None or rw.widgets['file_done'].cget('fg') == a.skin.colors['bad'])
    inside = []
    if made and rw.file:
        with zipfile.ZipFile(rw.file) as z:
            inside = sorted(z.namelist())
    results.append(('Tạo file -> zip trong <thư mục dữ liệu tạm>\\reports, có details.txt và đúng các file trên',
                    made and os.path.dirname(rw.file or '') == os.path.join(DATA, 'reports')
                    and inside == sorted(names + ['details.txt']), f'{rw.file} {inside}'))
    # lượt 2 (08/12): không tiêu đề trong cửa sổ; sau khi tạo file: nút thành Tạo lại, dòng báo không có tên file
    done, label = rw.widgets['file_done'].cget('text'), rw.widgets['file_create'].cget('text')
    results.append(('không tiêu đề trong cửa sổ; đã tạo file -> nút "Tạo lại", dòng báo ngắn không có tên file',
                    'heading' not in rw.widgets and label == 'Tạo lại' and done.startswith('Đã tạo file (')
                    and done.endswith(' MB). Đính kèm vào form.') and os.path.basename(rw.file or '?') not in done,
                    f'{label} | {done}'))

    rw.go('github')
    url = opened[-1] if opened else ''
    results.append(('Tiếp tục trên GitHub -> form bug.yml, tiêu đề [Auto Repeat Battle], có thông tin kỹ thuật',
                    url.startswith(report.ISSUE_URL + '?template=bug.yml&title=%5BAuto%20Repeat%20Battle%5D%20&tool=Auto%20'
                                   f'Repeat%20Battle&version={VERSION}&env=') and 'labels=' not in url, url[:160]))
    clip = copied[-1] if copied else ''
    hint = i18n.STRINGS['hint']['en']           # dòng đầu của nhật ký, viết lúc mở tool (tiếng Anh)
    results.append(('clipboard: thông tin kỹ thuật + các dòng nhật ký cuối của tool',
                    'Game window: not found' in clip and f'Last log lines:\n{hint}' in clip, clip[-120:].replace('\n', ' / ')))

    a.toggle_theme()                            # nền tối: cửa sổ Góp ý mở theo màu nền đang dùng
    a.root.update()
    a.bar.buttons['feedback'].invoke()
    new = report.window(KEY)
    results.append(('bấm Góp ý -> cửa sổ Báo lỗi đóng, cửa sổ Góp ý mở theo nền tối',
                    new is not None and new.report.kind == 'idea' and not win.winfo_exists()
                    and new.report.c['bg'] == PALETTES['dark']['bg'] and new.title() == 'Góp ý',
                    f'{new.report.kind if new else None} | {new.title() if new else ""}'))
    new.report.go('private')
    url = opened[-1]
    results.append(('Gửi riêng -> trang báo lỗi, loại góp ý, tiếng Việt, không có thông tin kỹ thuật',
                    url.startswith(f'{report.REPORT_PAGE}#go=private&kind=idea&tool=Auto%20Repeat%20Battle&version={VERSION}'
                                   '&lang=vi') and '&env=' not in url, url))
    new.report.close()
    a.toggle_theme()
    results.append(('không mở trình duyệt / chương trình thật nào', started == [], str(started)))


def error_checks(a, results):
    """Lỗi trong một hàm của giao diện (Tk gọi report_callback_exception = app.report_error)."""
    log = os.path.join(app.LOGS, 'app_error.log')

    def fail(error):
        def boom():
            raise error
        before = len(asked), len(shown)
        a.root.after(0, boom)
        pump(a, lambda: (len(asked), len(shown)) != before, secs=5)

    report._asked.clear()
    asked.clear()
    shown.clear()
    answer[0] = False
    a.set_language('en')
    a.root.update()
    fail(ValueError('boom one'))
    with open(log, encoding='utf-8') as f:
        logged = f.read()
    ok = len(asked) == 1 and not shown and 'ValueError: boom one' in logged
    args, kw = asked[0] if asked else ((), {})
    results.append(('lỗi đầu tiên -> ghi app_error.log như cũ, hỏi "Report this problem?" (biểu tượng lỗi), không hộp thoại cũ',
                    ok and args[:1] == ('Auto Repeat Battle',) and kw.get('icon') == 'error'
                    and args[1].startswith('Something went wrong: ValueError: boom one\n\nReport this problem?'),
                    str(args)[:160]))
    results.append(('trả lời Không -> không mở cửa sổ báo lỗi', report.window(KEY) is None, str(report.window(KEY))))
    fail(KeyError('boom two'))
    results.append(('lỗi thứ hai cùng lần chạy -> không hỏi lại, hộp thoại báo lỗi cũ',
                    len(asked) == 1 and len(shown) == 1 and shown[0][0] == (app.t('title_error'),
                                                                            f"KeyError('boom two')\n{app.t('err_details')}"),
                    str(shown)[:160]))
    report._asked.clear()                     # lần chạy mới của tool
    a.state = 'running'                       # đang chạy: không bật cửa sổ nào đè lên game
    fail(RuntimeError('boom three'))
    results.append(('đang chạy -> không hỏi, hộp thoại báo lỗi cũ', len(asked) == 1 and len(shown) == 2,
                    f'hỏi {len(asked)}, hộp thoại cũ {len(shown)}'))
    a.state = 'idle'
    answer[0] = True
    fail(ZeroDivisionError('boom four'))
    win = report.window(KEY)
    details = win.report.widgets['details_box'].get('1.0', 'end') if win else ''
    results.append(('chạy xong, lỗi kế tiếp -> vẫn hỏi (lần đang chạy không tính); Có -> cửa sổ Báo lỗi kèm lỗi đó',
                    len(asked) == 2 and len(shown) == 2 and win is not None and win.report.kind == 'bug'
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


class FakeHub(app.EmbeddedRoot):
    """Cửa sổ gốc như khi tool nằm trong cửa sổ chung (app.App thấy self.hub), nhưng là một cửa sổ Tk thường: không nhúng vào
    khung nào, không đọc stdin, không giữ máy thức; tin nhắn gửi cho cửa sổ chung được ghi lại thay vì ghi ra stdout."""

    def __init__(self, lang):
        tk.Tk.__init__(self)
        self.attributes('-alpha', 0.01)
        self.theme, self.on_theme = 'light', lambda value: None
        self.language, self.on_language = lang, lambda value: None
        self.blocked, self.gone = None, False
        self._on_close, self._sent, self.messages = self.destroy, {}, []

    def _send(self, message):
        self.messages.append(message)


def hub_checks(results):
    """Tool đang chạy trong cửa sổ chung: nút góc mở cửa sổ báo lỗi của chính tool (đủ thông tin, file báo lỗi, ngôn ngữ
    chung), bấm lại vẫn chỉ một cửa sổ. Menu Báo lỗi… / Góp ý… dưới Arky đã bỏ (08/12): tool không còn đặt hub.on_report."""
    with open(rbsc.SETTINGS, 'w', encoding='utf-8') as f:
        json.dump({'language': 'en', 'theme': 'light', 'pin_game': False}, f)
    hub = FakeHub('vi')
    try:
        a = app.App(hub)
        hub.update()
        results.append(('trong cửa sổ chung: tool không còn nhận menu Báo lỗi / Góp ý (không đặt hub.on_report)',
                        a.hub is hub and 'on_report' not in vars(hub), str(sorted(k for k in vars(hub) if k.startswith('on_')))))
        a.bar.buttons['report'].invoke()
        hub.update()
        win = report.window(KEY)
        rw = win.report if win else None
        results.append(('nút Báo lỗi trong cửa sổ chung -> cửa sổ Báo lỗi của tool (thông tin của tool, file báo lỗi, ngôn ngữ chung)',
                        rw is not None and (rw.kind, win.title(), rw.ctx is a.report_ctx, rw.c is a.skin.colors)
                        == ('bug', 'Báo lỗi', True, True) and 'file_create' in rw.widgets,
                        f'{rw.kind} | {win.title()} | {rw.ctx["tool"]}' if rw else 'không có cửa sổ'))
        a.bar.buttons['report'].invoke()        # bấm lại nút góc: vẫn chỉ một cửa sổ báo lỗi
        hub.update()
        # cửa sổ còn ở trang đầu được dựng lại cho thông tin mới (report.open_report), nhưng vẫn chỉ có một cửa sổ
        opened = [w for w in hub.winfo_children() if getattr(w, 'report', None) and w.winfo_exists()]
        results.append(('bấm lại nút góc -> vẫn đúng một cửa sổ Báo lỗi',
                        len(opened) == 1 and report.window(KEY) is opened[0] and opened[0].report.kind == 'bug',
                        str(opened)))
        a.bar.buttons['feedback'].invoke()
        hub.update()
        new = report.window(KEY)
        results.append(('nút Góp ý trong cửa sổ chung -> cửa sổ Góp ý của tool', new is not None and new.report.kind == 'idea'
                        and new.title() == 'Góp ý', f'{new.report.kind} | {new.title()}' if new else 'không có cửa sổ'))
        if new:
            new.report.close()
    finally:
        hub.destroy()
    results.append(('không mở trình duyệt / chương trình thật nào (cửa sổ chung)', started == [], str(started)))


def width_checks(results):
    """Cỡ cửa sổ cố định = TOOL_SIZE x tỉ lệ; hàng trên (chữ trạng thái + thanh nút) phải vừa bề rộng đó với mọi chữ trạng
    thái, nếu không cửa sổ sẽ rộng ra (fit_window chỉ tăng)."""
    statuses = [key for key in i18n.STRINGS if key.startswith('st_')]
    for label, scaling in (('100 %', 96 / 72), ('150 %', 2.0)):
        for lang in ('en', 'vi'):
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
                mapped = all(a.bar.buttons[k].winfo_ismapped() for k in ('report', 'feedback'))
                results.append((f'{label} {lang}: 2 nút mới hiện, hàng trên vừa cửa sổ, cửa sổ vẫn đúng cỡ chung',
                                mapped and not too_wide and a.bar.frame.winfo_x() >= pill
                                and a.root.winfo_reqwidth() <= px(TOOL_SIZE[0]) and a._min_size[0] == px(TOOL_SIZE[0])
                                and a.root.winfo_width() == px(TOOL_SIZE[0]),
                                f'tỉ lệ {a.skin.scale:.2f}, hàng trên cần {header.winfo_reqwidth()}/{room} px, thanh nút '
                                f'{a.bar.frame.winfo_reqwidth()} px, cửa sổ {a.root.winfo_width()} (cỡ chung {px(TOOL_SIZE[0])}), '
                                f'quá rộng: {too_wide}'))
            finally:
                a.root.destroy()


def main():
    results = []
    try:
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
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    for name, ok, detail in results:
        print(f'{"OK  " if ok else "FAIL"} {name}  ({detail})')
    return bool(results) and all(ok for _, ok, _ in results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
