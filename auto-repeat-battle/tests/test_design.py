"""Đợt chỉnh giao diện + âm báo (09/12): âm khi chạy xong (người dùng tự dừng: im lặng; xong: âm xong; lỗi: âm lỗi),
vạch chia hai cột là khung phẳng 1 px, tab đang chọn / không chọn cùng lề (chữ không nhảy), hàng Cỡ game và Ngôn ngữ
trong mục Nâng cao thẳng mép phải với các ô số, tab Lịch sử trống không có dải trống mà có chữ mờ giữa bảng. Phím tắt giả
(không đăng ký phím thật), âm báo giả, dữ liệu tạm, không đụng tới game."""
import json
import os
import shutil
import sys
import tempfile
import tkinter as tk

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import app  # noqa: E402
import rbsc  # noqa: E402
from i18n import t  # noqa: E402
from ui_style import PALETTES, mix  # noqa: E402

sys.stdout.reconfigure(encoding='utf-8')      # in được tiếng Việt cả khi đầu ra bị chuyển sang tệp / ống (pipe)
TMP = tempfile.mkdtemp()
rbsc.SETTINGS, app.LOGS = os.path.join(TMP, 'settings.json'), os.path.join(TMP, 'logs')
rbsc.HISTORY = os.path.join(app.LOGS, 'history.csv')
rbsc.GameWindow.find = lambda self: False     # không bao giờ tìm cửa sổ game thật
app.Hotkey = lambda name, callback: None      # phím tắt giả: không đăng ký phím thật
SOUNDS = []
app.play_sound = SOUNDS.append                # âm báo giả: ghi lại play_sound(ok), không phát tiếng thật
app.flash_taskbar = lambda hwnd: None         # không nháy nút trên thanh tác vụ


def open_app():
    with open(rbsc.SETTINGS, 'w', encoding='utf-8') as f:      # âm báo bật, nền sáng, tiếng Anh
        json.dump({'sound': True, 'theme': 'light', 'language': 'en'}, f)
    root = tk.Tk()
    root.attributes('-alpha', 0.01)
    a = app.App(root)
    root.update()
    return a


def right(w):
    return w.winfo_rootx() + w.winfo_width()


def sound_checks(a):
    results = []
    for outcome, want in (('stopped', []), ('done', [True]), ('failed', [False])):
        SOUNDS.clear()
        a.finish(outcome)
        results.append((f'chạy kết thúc "{outcome}" -> play_sound {want}', SOUNDS == want, str(SOUNDS)))
    a.cfg.sound = False
    SOUNDS.clear()
    a.finish('done')
    results.append(('âm báo tắt -> không phát gì', SOUNDS == [], str(SOUNDS)))
    a.cfg.sound = True
    a.set_state('idle')
    return results


def divider_checks(a):
    results = []
    d = getattr(a, 'divider', None)
    if not isinstance(d, tk.Frame):
        return [('vạch chia hai cột là tk.Frame (self.divider)', False, repr(d))]
    info = d.grid_info()
    results.append(('vạch chia: rộng 1 px, không viền, cột 1, padx 14',
                    (d.cget('width'), d.cget('bd'), d.cget('highlightthickness'), int(info['column']),
                     str(info['padx'])) == (1, 0, 0, 1, '14') and d.winfo_width() == 1,
                    f"{d.cget('width')} {d.cget('bd')} {d.cget('highlightthickness')} col={info['column']} "
                    f"padx={info['padx']} w={d.winfo_width()}"))
    for _ in range(2):
        c = PALETTES[a.cfg.theme]
        want = mix(c['bg'], c['border'], 0.5)
        results.append((f'vạch chia nền {a.cfg.theme}: mix(bg, border, 0.5)', d.cget('bg') == want,
                        f"{d.cget('bg')} / {want}"))
        a.toggle_theme()
        a.root.update()
    return results


def tab_checks(a):
    s = a.style
    pads = [str(s.lookup('TNotebook.Tab', 'padding', state)) for state in (['selected'], ['!selected'], ['active'])]
    return [('tab đang chọn / không chọn / rê chuột cùng lề (chữ tab không nhảy)', len(set(pads)) == 1,
             ' | '.join(pads))]


def advanced_checks(a, lang):
    results = []
    a.advanced.toggle()
    a.root.update()
    try:
        size_row = a.size_box.master
        label, apply_btn = None, None
        for w in size_row.winfo_children():
            if w is not a.size_box and w.winfo_class() == 'TButton':
                apply_btn = w
            elif w.winfo_class() == 'TLabel':
                label = w
        lang_row = a.lang_box.master
        lang_label = next(w for w in lang_row.winfo_children() if w.winfo_class() == 'TLabel')
        edge = right(a.timeout_entry)
        got = right(apply_btn), right(a.lang_box), edge
        results.append((f'[{lang}] mép phải nút Đổi và ô Ngôn ngữ thẳng ô số phía trên', got[0] == got[2] == got[1],
                        str(got)))
        gap = apply_btn.winfo_rootx() - right(a.size_box)
        results.append((f'[{lang}] ô Cỡ game ngay trái nút Đổi, cách 6', gap == 6, str(gap)))
        # 09/12: nút ngắn "Đổi" / "Set" thay "Áp dụng" / "Apply"; chú thích nói rõ việc nó làm, đổi theo ngôn ngữ
        want = {'vi': ('Đổi', 'Đổi cửa sổ game sang cỡ này ngay'), 'en': ('Set', 'Resize the game window to this size now')}
        got = apply_btn.cget('text'), a.apply_tip.text
        results.append((f'[{lang}] nút ngắn {want[lang][0]!r} + chú thích theo ngôn ngữ', got == want[lang], str(got)))
        # 09/12: công tắc "Tự mở lại game khi bị thu nhỏ" trong Nâng cao, mặc định tắt (tool chờ như trước)
        name = {'vi': 'Tự mở lại game khi bị thu nhỏ', 'en': 'Restore the game when minimized'}[lang]
        switches = [w.cget('text') for w in a.advanced.body.winfo_children() if w.winfo_class() == 'TCheckbutton']
        results.append((f'[{lang}] công tắc {name!r} trong Nâng cao, mặc định tắt',
                        name in switches and a.cfg.auto_restore is False, ' | '.join(switches)))
        fits = (right(label) <= a.size_box.winfo_rootx() and right(lang_label) <= a.lang_box.winfo_rootx()
                and size_row.winfo_reqwidth() <= size_row.winfo_width()
                and label.winfo_rootx() == size_row.winfo_rootx() == lang_label.winfo_rootx())
        results.append((f'[{lang}] chữ nằm trái, vừa hàng, không chồng lên ô ({label.cget("text")} / '
                        f'{lang_label.cget("text")})', fits,
                        f'req={size_row.winfo_reqwidth()} w={size_row.winfo_width()}'))
    finally:
        a.advanced.toggle()
        a.root.update()
    return results


def history_checks(a):
    results = []
    tab = a.history.master
    empty = getattr(a, 'history_empty', None)
    scroll = getattr(a, 'history_scroll', None)
    a.load_history()
    a.root.update()
    results.append(('lịch sử trống: không có dải tổng trống phía trên bảng', not a.history_totals.winfo_manager(),
                    a.history_totals.winfo_manager() or 'ẩn'))
    if empty is None or scroll is None:
        return results + [('có self.history_empty và self.history_scroll', False, f'{empty!r} {scroll!r}')]
    info = empty.place_info()
    results.append(('lịch sử trống: chữ mờ "chưa có lần chạy" ở giữa bảng',
                    empty.cget('text') == t('hist_empty') and empty.winfo_manager() == 'place'
                    and (info.get('relx'), info.get('rely'), info.get('anchor')) == ('0.5', '0.5', 'center')
                    and str(info.get('in')) == str(a.history), f"{empty.cget('text')} {info}"))
    c = PALETTES[a.cfg.theme]
    results.append(('chữ mờ: màu muted trên nền bảng', (str(a.style.lookup(empty.cget('style'), 'foreground')),
                                                       str(a.style.lookup(empty.cget('style'), 'background')))
                    == (c['muted'], c['panel']), empty.cget('style')))
    os.makedirs(app.LOGS, exist_ok=True)
    with open(rbsc.HISTORY, 'w', encoding='utf-8', newline='') as f:
        f.write('started,minutes,battles,target,leif,outcome,result\n2026-12-09 10:00:00,3.0,2,2,0,done,ok\n')
    a.load_history()
    a.root.update()
    order = tab.pack_slaves()
    results.append(('có lần chạy: dải tổng hiện lại ngay trên bảng (trước thanh cuộn), chữ mờ ẩn',
                    a.history_totals in order and order.index(a.history_totals) < order.index(scroll)
                    and not empty.winfo_manager() and a.history_totals.cget('text') != '',
                    f'{[str(w).rsplit(".", 1)[-1] for w in order]} empty={empty.winfo_manager() or "ẩn"}'))
    os.remove(rbsc.HISTORY)
    a.load_history()
    a.root.update()
    results.append(('xoá hết lịch sử: dải tổng ẩn lại, chữ mờ hiện lại',
                    not a.history_totals.winfo_manager() and empty.winfo_manager() == 'place', ''))
    return results


def main():
    results = []
    a = open_app()
    try:
        results += sound_checks(a)
        results += divider_checks(a)
        results += tab_checks(a)
        results += advanced_checks(a, 'en')
        a.set_language('vi')
        a.root.update()
        results += advanced_checks(a, 'vi')
        results += history_checks(a)
    finally:
        a.root.destroy()
        shutil.rmtree(TMP, ignore_errors=True)
    for name, ok, detail in results:
        print(f'{"OK  " if ok else "FAIL"} {name}  ({detail})')
    return all(ok for _, ok, _ in results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
