"""Windows notification area icon, driven by Tk's existing message loop."""

import ctypes
from collections import deque
from ctypes import wintypes as w


user32 = ctypes.windll.user32
shell32 = ctypes.windll.shell32
comctl32 = ctypes.windll.comctl32
CALLBACK = ctypes.WINFUNCTYPE(w.LPARAM, w.HWND, w.UINT, w.WPARAM, w.LPARAM, w.WPARAM, w.WPARAM)
MESSAGE = 0x8001
REOPEN = 0x8002
WINDOW_TITLE = 'Arkysuite notification area'


def reopen():
    user32.FindWindowW.argtypes = [w.LPCWSTR, w.LPCWSTR]
    user32.FindWindowW.restype = w.HWND
    user32.PostMessageW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
    window = user32.FindWindowW('Static', WINDOW_TITLE)
    if window:
        user32.PostMessageW(window, REOPEN, 0, 0)


class NotifyIcon(ctypes.Structure):
    _fields_ = [
        ('size', w.DWORD), ('window', w.HWND), ('id', w.UINT), ('flags', w.UINT),
        ('message', w.UINT), ('icon', w.HICON), ('tip', w.WCHAR * 128),
        ('state', w.DWORD), ('state_mask', w.DWORD), ('info', w.WCHAR * 256),
        ('timeout', w.UINT), ('title', w.WCHAR * 64), ('info_flags', w.DWORD),
        ('guid', ctypes.c_byte * 16), ('balloon_icon', w.HICON),
    ]


class Tray:
    def __init__(self, root, icon_path, on_open, on_menu, on_reminder, on_reopen):
        self.root, self.on_open, self.on_menu, self.on_reminder = root, on_open, on_menu, on_reminder
        self.on_reopen = on_reopen
        self.visible = False
        self.pending = deque()
        self.taskbar_created = user32.RegisterWindowMessageW('TaskbarCreated')
        user32.CreateWindowExW.argtypes = [w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, *([ctypes.c_int] * 4),
                                           w.HWND, w.HMENU, w.HINSTANCE, w.LPVOID]
        user32.CreateWindowExW.restype = w.HWND
        user32.LoadImageW.argtypes = [w.HINSTANCE, w.LPCWSTR, w.UINT, ctypes.c_int, ctypes.c_int, w.UINT]
        user32.LoadImageW.restype = w.HANDLE
        user32.DestroyWindow.argtypes = [w.HWND]
        user32.DestroyIcon.argtypes = [w.HICON]
        user32.SetForegroundWindow.argtypes = [w.HWND]
        comctl32.SetWindowSubclass.argtypes = [w.HWND, CALLBACK, w.WPARAM, w.WPARAM]
        comctl32.RemoveWindowSubclass.argtypes = [w.HWND, CALLBACK, w.WPARAM]
        comctl32.DefSubclassProc.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
        comctl32.DefSubclassProc.restype = w.LPARAM
        shell32.Shell_NotifyIconW.argtypes = [w.DWORD, ctypes.POINTER(NotifyIcon)]
        self.window = user32.CreateWindowExW(0, 'Static', WINDOW_TITLE, 0, 0, 0, 0, 0, None, None, None, None)
        self.icon = user32.LoadImageW(None, icon_path, 1, 0, 0, 0x50)  # IMAGE_ICON, LR_LOADFROMFILE | LR_DEFAULTSIZE
        self.callback = CALLBACK(self.dispatch)
        if not self.window or not self.icon or not comctl32.SetWindowSubclass(self.window, self.callback, 1, 0):
            self.close()
            raise OSError('Could not create notification area icon')

    def data(self, flags):
        return NotifyIcon(size=ctypes.sizeof(NotifyIcon), window=self.window, id=1, flags=flags,
                          message=MESSAGE, icon=self.icon, tip='Arkysuite')

    def show(self):
        if not self.visible:
            self.visible = bool(shell32.Shell_NotifyIconW(0, self.data(0x7)))  # NIM_ADD, NIF_MESSAGE | NIF_ICON | NIF_TIP
        return self.visible

    def notify(self, title, body):
        if not self.show():
            return False
        data = self.data(0x10)  # NIF_INFO
        data.title, data.info = title[:63], body[:255]
        data.info_flags, data.balloon_icon = 0x24, self.icon  # NIIF_USER | NIIF_LARGE_ICON
        return bool(shell32.Shell_NotifyIconW(1, data))  # NIM_MODIFY

    def dispatch(self, window, message, wparam, lparam, *_):
        # Tk may be pumping Windows messages here. Defer all Tk calls to Hub.poll.
        if message == REOPEN:
            self.pending.append(self.on_reopen)
            return 0
        if message == MESSAGE:
            action = {0x0202: self.on_open, 0x0205: self.show_menu, 0x0405: self.on_reminder}.get(lparam)
            if action:
                self.pending.append(action)
            return 0
        if message == self.taskbar_created and self.visible:
            self.visible = False
            self.pending.append(self.recreate)
        return comctl32.DefSubclassProc(window, message, wparam, lparam)

    def poll(self):
        while self.pending and self.window:
            self.pending.popleft()()

    def recreate(self):
        if self.window and not self.show() and self.root.state() == 'withdrawn':
            self.on_open()

    def show_menu(self):
        if self.window:
            user32.SetForegroundWindow(self.window)
            self.on_menu(*self.root.winfo_pointerxy())

    def close(self):
        if self.window:
            if self.visible:
                shell32.Shell_NotifyIconW(2, self.data(0))  # NIM_DELETE
                self.visible = False
            comctl32.RemoveWindowSubclass(self.window, self.callback, 1)
            user32.DestroyWindow(self.window)
            self.window = None
        if self.icon:
            user32.DestroyIcon(self.icon)
            self.icon = None
