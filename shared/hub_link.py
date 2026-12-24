"""Cho phép tool hiện bên trong cửa sổ chung Arkysuite. Cửa sổ chung và mọi tool cùng dùng file này.

Cửa sổ chung mở tool bằng `app.py --embed <mã khung> <light|dark>`, ngôn ngữ ('en' / 'vi') ở biến môi trường ARKYSUITE_LANGUAGE.
Hai bên nói chuyện qua stdin / stdout, mỗi dòng một JSON.
Tool -> cửa sổ chung: {"ready": true}, {"status": ["ok", "Running"]}, {"theme": "dark"}, {"language": "vi"}, {"sound": true}, {"pin_game": false}, {"topmost": true}, {"compact": true},
{"hidden": true}, {"resizable": false}, {"minsize": [w, h]}, {"busy": true} (đang tự bấm vào game), {"stay": true} (người dùng chọn
không đóng tool), {"loading": true} (đang tải dữ liệu trước khi mở giao diện: tắt ngang được, lần sau tải tiếp),
{"used": true} (Draft Helper, Gear Check: người dùng vừa dùng tool thật, tính như một lượt chạy),
{"asks_to_report": true} (lượt vừa xong mời báo lỗi: cửa sổ chung để câu hỏi gửi dữ liệu lần sau).
Cửa sổ chung -> tool: {"theme": "dark"}, {"language": "vi"}, {"blocked": "Secret Shop"} (tool kia đang tự bấm vào game; null = hết), {"close": true},
{"report": "bug" | "idea"} (menu Báo lỗi… / Góp ý… dưới Arky: tool mở cửa sổ Báo lỗi / Góp ý của chính nó).
"""
import ctypes
import json
import os
import queue
import threading
import time
import tkinter as tk
from ctypes import wintypes


GONE_WAIT = 100

APP_ID = 'Arkysuite'
VERSION = '1.9.0'
WINDOW_SIZE, MENU_W = (1280, 720), 184
TOOL_SIZE = (WINDOW_SIZE[0] - MENU_W, WINDOW_SIZE[1])
PINNED = 'E7ToolsTopmostBefore'


def remember_topmost(hwnd, topmost):
    """Trước khi ghim cửa sổ game: ghi trạng thái gốc lên chính cửa sổ đó, để nhiều tool cùng ghim vẫn trả về đúng như ban đầu."""
    if not ctypes.windll.user32.GetPropW(wintypes.HWND(hwnd), PINNED):
        ctypes.windll.user32.SetPropW(wintypes.HWND(hwnd), PINNED, wintypes.HANDLE(2 if topmost else 1))


def topmost_before(hwnd):
    """Khi bỏ ghim: trạng thái gốc (True / False), None nếu tool khác đã trả lại rồi."""
    return {1: False, 2: True}.get(ctypes.windll.user32.RemovePropW(wintypes.HWND(hwnd), PINNED))


_MUTEXES = []


def single_instance(name, titles, prefix=False, tk_only=True, visible_only=True, front=True, on_fail=None):
    """Chỉ chạy một cửa sổ chung / một tool (hai tool cùng điều khiển một game sẽ bấm loạn). Lần đầu: trả về handle mutex
    `name` (giữ ở _MUTEXES tới khi thoát). Đã có bản đang chạy: đưa cửa sổ của nó lên trước (front) và trả về None.
    Cửa sổ cần tìm: tiêu đề đúng một trong `titles` (prefix: bắt đầu bằng), lớp 'TkTopLevel' (tk_only: không nhầm trình
    duyệt đang mở trang cùng tên), đang hiện (visible_only: cửa sổ chung đang ẩn = Secret Shop đang hiện thanh theo dõi
    nhỏ), không thuộc tiến trình này; lấy cửa sổ đầu tiên theo thứ tự trên màn hình. Chỉ dùng ctypes (cửa sổ chung và
    Gear Check không có pywin32). Không tạo được mutex (lỗi khác 183, vd. bản kia chạy quyền admin): trả về `on_fail`
    (Secret Shop / Auto Repeat Battle truyền True để vẫn mở như trước)."""
    kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    mutex = kernel32.CreateMutexW(None, False, name)
    if ctypes.get_last_error() != 183:
        if not mutex:
            return on_fail
        _MUTEXES.append(mutex)
        return mutex
    if front:
        user32, pid, found = ctypes.windll.user32, os.getpid(), []
        titles = (titles,) if isinstance(titles, str) else tuple(titles)

        def check(hwnd, _):
            buf, owner = ctypes.create_unicode_buffer(512), wintypes.DWORD()
            if tk_only and (not user32.GetClassNameW(hwnd, buf, 512) or buf.value != 'TkTopLevel'):
                return True
            user32.GetWindowTextW(hwnd, buf, 512)
            if not (buf.value.startswith(titles) if prefix else buf.value in titles):
                return True
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
            if owner.value == pid or (visible_only and not user32.IsWindowVisible(hwnd)):
                return True
            found.append(hwnd)
            return False
        try:
            user32.EnumWindows(ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)(check), 0)
        except (OSError, ctypes.ArgumentError):
            pass
        for hwnd in found:
            user32.ShowWindow(hwnd, 9)
            user32.SetForegroundWindow(hwnd)
    return None


def use_logo(root, folder):
    """Logo của cửa sổ chung cho mọi cửa sổ của `root`, và gộp chúng vào một nút trên thanh tác vụ."""
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
        root.iconbitmap(default=os.path.join(folder, 'assets', 'arkysuite.ico'))
    except (OSError, AttributeError, tk.TclError):
        pass


def keep_awake(root):
    """Khi cửa sổ của hai tiến trình lồng nhau, đồng hồ của Tk (after) có lúc ngừng cho tới khi có thông điệp kế tiếp: đo được
    tới 68 giây sau khi một chương trình khác chụp cửa sổ bằng PrintWindow. Gửi một thông điệp rỗng (WM_NULL) đều đặn để
    đánh thức nó."""
    hwnd = root.winfo_id()

    def beat():
        while ctypes.windll.user32.PostMessageW(hwnd, 0, 0, 0):
            time.sleep(0.1)
    threading.Thread(target=beat, daemon=True).start()


def _env_bool(name):
    v = os.environ.get(name)
    return None if v is None else v == '1'


class EmbeddedRoot(tk.Tk):
    """Cửa sổ gốc của tool khi nằm trong cửa sổ chung. Lệnh về cửa sổ (ẩn, hiện, ghim, vị trí, đóng) được chuyển cho cửa sổ
    chung, nên phần còn lại của tool gọi chúng như khi chạy riêng."""

    def __init__(self, frame, theme):
        super().__init__(use=frame)
        use_logo(self, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        self.theme, self.on_theme = theme, lambda value: None
        self.language = os.environ.get('ARKYSUITE_LANGUAGE')
        self.on_language = lambda value: None
        self.sound, self.on_sound = _env_bool('ARKYSUITE_SOUND'), lambda value: None
        self.pin_game, self.on_pin_game = _env_bool('ARKYSUITE_PIN_GAME'), lambda value: None
        self.topmost, self.on_topmost = _env_bool('ARKYSUITE_TOPMOST'), lambda value: None
        self.active, self.on_active = True, lambda value: None
        self.blocked, self.gone = None, False
        self._on_close, self._sent, self._inbox = self.destroy, {}, queue.Queue()
        threading.Thread(target=self._read, daemon=True).start()
        self.after(1, lambda: self.report(ready=True))
        self._poll()
        keep_awake(self)

    def report(self, **state):
        """Báo trạng thái; chỉ gửi những mục đã đổi so với lần trước."""
        changed = {k: v for k, v in state.items() if k not in self._sent or self._sent[k] != v}
        if changed:
            self._sent.update(changed)
            self._send(changed)

    @staticmethod
    def _send(message):
        try:
            os.write(1, (json.dumps(message) + '\n').encode())
        except OSError:
            pass

    def _read(self):
        rest, data = b'', b' '
        while data:
            try:
                data = os.read(0, 4096)
            except OSError:
                data = b''
            *lines, rest = (rest + data).split(b'\n')
            for line in lines:
                self._inbox.put(json.loads(line))
        self._inbox.put({'close': True, 'gone': True})
        time.sleep(GONE_WAIT)
        os._exit(1)

    def _poll(self):
        self.after(100, self._poll)
        while not self._inbox.empty():
            message = self._inbox.get()
            if 'theme' in message:
                self.on_theme(message['theme'])
            if 'language' in message:
                self.language = message['language']
                self.on_language(message['language'])
            if 'sound' in message:
                self.sound = bool(message['sound'])
                self.on_sound(self.sound)
            if 'pin_game' in message:
                self.pin_game = bool(message['pin_game'])
                self.on_pin_game(self.pin_game)
            if 'topmost' in message:
                self.topmost = bool(message['topmost'])
                self.on_topmost(self.topmost)
            if 'active' in message:
                self.active = bool(message['active'])
                self.on_active(self.active)
            if 'blocked' in message:
                self.blocked = message['blocked']
            if message.get('usage_stats') is False:
                import usage_stats
                usage_stats.cancel_pending()
            if 'error_reports' in message:
                import error_reports
                error_reports.cancel_pending()
            if message.get('close'):
                self.gone = 'gone' in message
                if self._on_close() is False:
                    self._send({'stay': True})
                return

    def _outer(self):
        rect = wintypes.RECT()
        ctypes.windll.user32.GetWindowRect(ctypes.windll.user32.GetAncestor(self.winfo_id(), 2), ctypes.byref(rect))
        return rect

    def winfo_x(self):
        return self._outer().left

    def winfo_y(self):
        return self._outer().top

    def withdraw(self):
        self.report(hidden=True)

    def deiconify(self):
        self.report(hidden=False)

    def geometry(self, value=None):
        return super().geometry() if value is None else None

    def title(self, string=None):
        """Tiêu đề do cửa sổ chung giữ: Tk gửi tiêu đề của cửa sổ nhúng lên cửa sổ chứa nó, nên tool đặt tiêu đề (vd "Auto Repeat
        Battle - Giả lập") sẽ đè tên cửa sổ chung, kể cả khi đang xem tool khác. Chỉ đọc, bỏ qua lệnh đặt."""
        return super().title() if string is None else None

    wm_title = title

    def minsize(self, width=None, height=None):
        self.report(minsize=[width, height])

    def resizable(self, width=None, height=None):
        self.report(resizable=bool(width))

    def attributes(self, *args):
        if len(args) == 2 and args[0] == '-topmost':
            return self.report(topmost=bool(args[1]))
        return super().attributes(*args)

    def protocol(self, name=None, func=None):
        if name == 'WM_DELETE_WINDOW':
            self._on_close = func
