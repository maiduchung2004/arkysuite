"""Đồ giả dùng chung cho bộ test của cửa sổ chung và các tool (chỉ cho test, không nằm trong bản .exe).

- FakeHub: cửa sổ gốc như khi tool nằm trong cửa sổ chung, nhưng không nhúng, không đọc stdin, ghi lại tin gửi đi.
- sandbox_report(rec): các mock.patch giữ cửa sổ Báo lỗi / Góp ý (shared/report.py) trong hộp cát: không mở trình duyệt,
  không đụng clipboard hay Explorer, không bật hộp thoại hỏi thật, không gửi báo lỗi đi đâu (report.feedback_url trả None:
  bấm Gửi chỉ hiện dòng "Bản thử nghiệm không gửi báo lỗi"). Quy tắc "test không bao giờ chạm trình duyệt / clipboard
  thật / chỗ nhận báo lỗi" nằm ở một chỗ này.
Một bộ test dùng: sys.path thêm thư mục tests/ ở gốc repo, rồi `from fakes import FakeHub, sandbox_report`."""
import os
import sys
import tkinter as tk
import webbrowser
from unittest import mock

SHARED = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'shared')
if SHARED not in sys.path:
    sys.path.append(SHARED)
import hub_link     # noqa: E402
import report       # noqa: E402


class FakeHub(hub_link.EmbeddedRoot):
    """Cửa sổ gốc như khi tool nằm trong cửa sổ chung (app.App thấy self.hub), nhưng là một cửa sổ Tk thường: không nhúng vào
    khung nào, không đọc stdin, không giữ máy thức; tin nhắn gửi cho cửa sổ chung được ghi lại thay vì ghi ra stdout."""

    def __init__(self, lang):
        tk.Tk.__init__(self)
        self.attributes('-alpha', 0.01)
        self.theme, self.on_theme = 'light', lambda value: None
        self.language, self.on_language = lang, lambda value: None
        self.sound, self.on_sound = None, lambda value: None
        self.pin_game, self.on_pin_game = None, lambda value: None
        self.topmost, self.on_topmost = None, lambda value: None
        self.blocked, self.gone = None, False
        self._on_close, self._sent, self.messages = self.destroy, {}, []

    def _send(self, message):
        self.messages.append(message)


def sandbox_report(rec, browser_ok=True, ask=True):
    """Danh sách mock.patch (chưa start) cho cửa sổ Báo lỗi / Góp ý. Ghi lại vào `rec` (SimpleNamespace hay chính TestCase;
    thiếu danh sách nào thì tạo): rec.opened (đường dẫn report.open_link), rec.copied (chữ chép vào clipboard), rec.revealed
    (file mở trong Explorer), rec.browser (webbrowser.open), rec.asked ((tiêu đề, lời hỏi, icon) của messagebox.askyesno).
    report.open_link và webbrowser.open trả về rec.browser_ok nếu có (đổi được giữa chừng), không thì `browser_ok`.
    ask: True = askyesno trả về rec.answer (mặc định False); một hàm = dùng hàm đó; False = không thay askyesno.
    Không gửi gì: report.feedback_url trả None (kể cả khi ARKYSUITE_FEEDBACK_URL đang đặt trong môi trường).
    Dùng: for p in sandbox_report(self): p.start(); self.addCleanup(p.stop)."""
    for name in ('opened', 'copied', 'revealed', 'browser', 'asked'):
        if not isinstance(getattr(rec, name, None), list):
            setattr(rec, name, [])

    def ok():
        return getattr(rec, 'browser_ok', browser_ok)

    def _prompt(parent, ctx, colors, lang, message, error_text):
        title = ctx.get('tool', 'Arkysuite')
        if callable(ask):
            if ask(title, message, icon='error', parent=parent):
                report.open_report(parent, 'bug', ctx, colors, lang, error=error_text)
            return None
        rec.asked.append((title, message, 'error'))
        if getattr(rec, 'mute', False):
            report.mute_today(ctx)
        if getattr(rec, 'answer', False):
            report.open_report(parent, 'bug', ctx, colors, lang, error=error_text)
        return None
    patches = [mock.patch.object(report, 'open_link', lambda url: rec.opened.append(url) or ok()),
               mock.patch.object(report, 'copy_text', lambda widget, value: rec.copied.append(value)),
               mock.patch.object(report, 'reveal', lambda path: rec.revealed.append(path)),
               mock.patch.object(webbrowser, 'open', lambda url, *a, **k: rec.browser.append(url) or ok()),
               mock.patch.object(report, 'feedback_url', lambda: None)]
    if ask:
        patches.append(mock.patch.object(report, '_open_prompt', _prompt))
    return patches
