"""Xoá lịch sử (08/12): xoá từng lần chạy / nhiều lần chạy rồi Hoàn tác đúng từng byte, Xoá tất cả hỏi lại trước,
file cũ 8 cột / lưu kiểu ANSI / dòng đang chờ ghi (history_pending.csv), file đang mở trong Excel thì báo lỗi và không
file nào bị đổi, nút khoá khi bot đang chạy, phím Delete / Ctrl+Z, menu chuột phải, hộp thoại hỏi lại."""
import csv
import os
import sys
import tkinter as tk
from tkinter import ttk
from types import SimpleNamespace

import win32con
import win32file

from _common import e7bot, pump, report, temp_logs, ui_data

HEADER = ['Bắt đầu', 'Phút', 'Refresh', 'Skystone', 'Vàng', 'Covenant', 'Mystic', 'Friendship', 'Lý do dừng']
R1 = ['2026-12-01 10:00:00', '5.0', '10', '30', '1000000', '0', '0', '7', 'Reached 10 refreshes.']
R2 = ['2026-12-02 11:00:00', '6.0', '20', '60', '2000000', '1', '0', '14', 'Reached 20 refreshes.']
R4 = ['2026-12-03 12:00:00', '7.5', '30', '90', '3000000', '1', '1', '21', 'Stopped by user.']
R5 = ['2026-12-04 13:00:00', '1.0', '3', '9', '0', '0', '0', '2', 'Pending run.']


def write_csv(path, rows, encoding='utf-8-sig'):
    with open(path, 'w', newline='', encoding=encoding, errors='replace') as f:
        csv.writer(f).writerows(rows)
    return read_bytes(path)


def read_bytes(path):
    try:
        with open(path, 'rb') as f:
            return f.read()
    except FileNotFoundError:
        return None


def lock(path):
    """Mở file như Excel: người khác chỉ được đọc, không được ghi / thay thế / xoá."""
    return win32file.CreateFile(path, win32con.GENERIC_READ, win32file.FILE_SHARE_READ, None,
                                win32con.OPEN_EXISTING, 0, None)


def bot_with(refreshes):
    bot = e7bot.ShopBot.__new__(e7bot.ShopBot)
    bot.stats = e7bot.Stats()
    bot.stats.refreshes = refreshes
    bot.log = lambda m, level='info': None
    return bot


def file_tests(results):
    logs = temp_logs()
    path = os.path.join(logs, 'history.csv')
    pending = os.path.join(logs, e7bot.HISTORY_PENDING)
    original = write_csv(path, [HEADER, R1, R2, R2, R4])        # R2 hai lần: hai lần chạy giống hệt nhau
    results.append(('đọc lịch sử: mới nhất trước', e7bot.read_history() == [R4, R2, R2, R1], ''))

    before, after, removed = e7bot.delete_history([R1])
    raw = read_bytes(path)
    results.append(('xoá một dòng -> chỉ mất dòng đó, giữ tiêu đề, vẫn UTF-8 có BOM',
                    removed == 1 and e7bot.read_history() == [R4, R2, R2] and raw.startswith(b'\xef\xbb\xbf')
                    and raw.decode('utf-8-sig').splitlines()[0] == ','.join(HEADER), f'{removed}'))
    ok = e7bot.restore_history(before, after)
    results.append(('Hoàn tác -> file đúng từng byte như trước khi xoá', ok and read_bytes(path) == original, ''))

    before, after, removed = e7bot.delete_history([R2])
    results.append(('hai lần chạy giống hệt, chọn một -> xoá một, còn một',
                    removed == 1 and e7bot.read_history() == [R4, R2, R1], str(e7bot.read_history())))
    e7bot.restore_history(before, after)
    before, after, removed = e7bot.delete_history([R2, R2, R4])
    results.append(('chọn nhiều dòng (cả hai dòng giống nhau) -> xoá hết các dòng đó',
                    removed == 3 and e7bot.read_history() == [R1], str(e7bot.read_history())))
    e7bot.restore_history(before, after)

    before, after, removed = e7bot.delete_history([R5])
    results.append(('dòng không có trong file -> không xoá gì, không ghi lại file',
                    removed == 0 and before == after and read_bytes(path) == original, ''))

    # dòng đang chờ ghi (history.csv đã từng bị Excel khoá) cũng xoá / hoàn tác được
    pending_raw = write_csv(pending, [HEADER, R5])
    results.append(('dòng đang chờ ghi hiện trong lịch sử', e7bot.read_history()[0] == R5, ''))
    before, after, removed = e7bot.delete_history([R5])
    results.append(('xoá dòng đang chờ ghi -> file chờ hết dòng thì xoá luôn, history.csv không đổi một byte',
                    removed == 1 and not os.path.exists(pending) and read_bytes(path) == original, ''))
    ok = e7bot.restore_history(before, after)
    results.append(('Hoàn tác -> file chờ ghi trở lại đúng từng byte', ok and read_bytes(pending) == pending_raw, ''))

    # một file bị khoá giữa chừng: file đã ghi được trả lại như cũ, không file nào đổi một nửa
    h = lock(pending)
    try:
        try:
            e7bot.delete_history([R5, R1])
            error = None
        except PermissionError as e:
            error = e
    finally:
        h.Close()
    leftovers = [n for n in os.listdir(logs) if n.endswith('.tmp')]
    results.append(('file chờ ghi đang bị khoá -> PermissionError, history.csv đã ghi được trả lại như cũ, không .tmp',
                    error is not None and read_bytes(path) == original and read_bytes(pending) == pending_raw
                    and not leftovers, f'{error!r}, {leftovers}'))
    h = lock(path)
    try:
        try:
            e7bot.delete_history([R1])
            error = None
        except PermissionError as e:
            error = e
    finally:
        h.Close()
    results.append(('history.csv đang mở trong Excel -> PermissionError, không đổi gì',
                    error is not None and read_bytes(path) == original and read_bytes(pending) == pending_raw,
                    repr(error)))
    os.remove(pending)

    # sau khi xoá, bot ghi thêm một lần chạy -> không hoàn tác nữa (sẽ làm mất lần chạy mới)
    before, after, removed = e7bot.delete_history([R1])
    bot_with(42).write_history('new run')
    ok = e7bot.restore_history(before, after)
    rows = e7bot.read_history()
    results.append(('có lần chạy mới sau khi xoá -> không hoàn tác, giữ lần chạy mới',
                    ok is False and rows[0][2] == '42' and R1 not in rows, str([r[2] for r in rows])))

    # file cũ 8 cột (chưa có Friendship): xoá -> thành 9 cột như khi bot ghi thêm; hoàn tác -> lại đúng file cũ
    old8 = write_csv(path, [HEADER[:7] + HEADER[8:], R1[:7] + R1[8:], R4[:7] + R4[8:]])
    rows = e7bot.read_history()
    before, after, removed = e7bot.delete_history([rows[1]])
    with open(path, encoding='utf-8-sig', newline='') as f:
        table = list(csv.reader(f))
    results.append(('file cũ 8 cột -> xoá được, thêm cột Friendship (để trống) như khi ghi',
                    removed == 1 and table == [HEADER, R4[:7] + [''] + R4[8:]], str(table)))
    ok = e7bot.restore_history(before, after)
    results.append(('file cũ 8 cột -> Hoàn tác trả lại đúng từng byte', ok and read_bytes(path) == old8, ''))

    # Excel lưu lại kiểu ANSI: xoá -> ghi lại thành UTF-8, chữ có dấu còn nguyên
    write_csv(path, [HEADER[:1] + ['Phut'] + HEADER[2:], R1[:8] + ['Café stop'], R4], encoding='cp1252')
    e7bot.delete_history([R4])
    raw = read_bytes(path)
    results.append(('file lưu kiểu ANSI -> xoá xong thành UTF-8, giữ chữ có dấu của dòng còn lại',
                    raw.startswith(b'\xef\xbb\xbf') and e7bot.read_history() == [R1[:8] + ['Café stop']],
                    str(e7bot.read_history())))

    # xoá tất cả (dòng chờ ghi cũng xoá): chỉ còn dòng tiêu đề
    write_csv(path, [HEADER, R1, R2, R4])
    write_csv(pending, [HEADER, R5])
    before, after, removed = e7bot.delete_history(e7bot.read_history(limit=None))
    with open(path, encoding='utf-8-sig', newline='') as f:
        table = list(csv.reader(f))
    results.append(('xoá tất cả -> history.csv chỉ còn tiêu đề, không còn file chờ ghi',
                    removed == 4 and table == [HEADER] and not os.path.exists(pending) and not e7bot.read_history(),
                    str(table)))


def descendants(widget):
    for child in widget.winfo_children():
        yield child
        yield from descendants(child)


def answer_confirm(a, title, act, seen):
    """Khi hộp thoại hỏi lại `title` hiện ra: ghi lại chữ / kiểu nút / nút được chọn sẵn vào `seen`, rồi `act(hộp thoại,
    nút chính, nút Huỷ)`. Không thấy hộp thoại trong 5 giây thì đóng mọi cửa sổ con (test không bao giờ treo)."""
    tries = [0]

    def close_all():
        for w in a.root.winfo_children():
            if isinstance(w, tk.Toplevel) and w.winfo_exists():
                w.destroy()

    def poll():
        dialogs = [w for w in a.root.winfo_children() if isinstance(w, tk.Toplevel) and w.title() == title]
        if not dialogs:
            tries[0] += 1
            if tries[0] < 100:
                a.root.after(50, poll)
            else:
                close_all()                 # không thấy hộp thoại: không để test treo
            return
        dlg = dialogs[0]
        dlg.update()
        buttons = {str(b.cget('text')): b for b in descendants(dlg) if isinstance(b, ttk.Button)}
        yes, no = buttons.get(a_t('btn_delete_all')), buttons.get(a_t('btn_cancel'))
        seen.update(texts=[w.cget('text') for w in descendants(dlg) if isinstance(w, tk.Label)],
                    danger=yes is not None and str(yes.cget('style')) == 'Dlg.Danger.TButton',
                    cancel_first=no is not None and str(dlg.tk.call('focus', '-lastfor', dlg)) == str(no),
                    modal=str(dlg.grab_current()) == str(dlg), bg=dlg.cget('bg'))
        try:
            act(dlg, yes, no)
        finally:                            # hộp thoại vẫn mở sau khi trả lời: đóng (confirm trả về False, test báo FAIL)
            a.root.after(500, lambda: dlg.winfo_exists() and dlg.destroy())
    a.root.after(50, poll)


def a_t(key, **kw):
    import app
    return app.t(key, **kw)


def ui_tests(results):
    import app
    language = app.i18n.get_language()          # trả lại ngôn ngữ cũ cho các test chạy sau trong cùng tiến trình
    ui_data({'language': 'en', 'theme': 'dark'})
    os.makedirs(e7bot.LOGS)
    path = os.path.join(e7bot.LOGS, 'history.csv')
    original = write_csv(path, [HEADER, R1, R2, R4])
    errors = []
    real_error = app.messagebox.showerror
    app.messagebox.showerror = lambda title, msg, **k: errors.append(msg)
    real_popup = tk.Menu.tk_popup
    menus = []
    tk.Menu.tk_popup = lambda menu, x, y, entry='': menus.append(
        [(menu.entrycget(i, 'label'), str(menu.entrycget(i, 'state')), menu.entrycget(i, 'accelerator'))
         for i in range(menu.index('end') + 1)])
    a = None
    try:
        a = app.App()
        a.tabs.select(1)                # tab Lịch sử (bảng phải hiện thì mới nhận phím được)
        pump(a.root, 0.3)
        tree = a.history
        rows = tree.get_children()
        results.append(('mở tab: 3 lần chạy, nút Xoá khoá (chưa chọn dòng), Xoá tất cả mở, nút Xoá có hình thùng rác',
                        len(rows) == 3 and a.hist_delete_btn.instate(['disabled'])
                        and not a.hist_delete_all_btn.instate(['disabled'])
                        and 'skin_btn_trash' in str(a.hist_delete_btn.cget('image')), str(len(rows))))
        results.append(('nút Xoá đang tắt -> chú thích nói vì sao ("Select one or more runs first…")',
                        a.hist_tips[0].text == a_t('tip_hist_pick_first')
                        and a.hist_tips[1].text == a_t('tip_hist_delete_all'), a.hist_tips[0].text))
        # 08/12: Xoá, Xoá tất cả chuyển xuống hàng dưới bảng, cạnh Mở thư mục dữ liệu (một khung, bên phải); bỏ nút Báo lỗi
        actions = a.hist_delete_btn.master
        order = [str(b.cget('text')) for b in actions.pack_slaves()]
        results.append(('hàng dưới bảng: Delete, Delete all, Open data folder cùng một khung bên phải dòng lý do',
                        actions is a.hist_delete_all_btn.master and actions.master is a.history_reason.master
                        and actions.pack_info().get('side') == 'right'
                        and order == [a_t('btn_hist_delete'), a_t('btn_hist_delete_all'), a_t('btn_open_data')],
                        str(order)))

        def report_buttons():
            tab = a.root.nametowidget(a.tabs.tabs()[1])
            return [str(b.cget('text')) for b in descendants(tab) if isinstance(b, (ttk.Button, tk.Button))
                    and str(b.cget('text')) in ('Report a problem', 'Báo lỗi')]
        results.append(('tab History không còn nút "Report a problem"', report_buttons() == [], str(report_buttons())))

        tree.selection_set(rows[0])
        pump(a.root, 0.2)
        results.append(('chọn một dòng -> nút Xoá mở, chú thích "Delete the selected runs", dòng dưới bảng là lý do dừng',
                        not a.hist_delete_btn.instate(['disabled']) and a.history_reason.cget('text') == R4[8]
                        and a.hist_tips[0].text == a_t('tip_hist_delete'), a.history_reason.cget('text')))
        a.hist_delete_btn.invoke()
        pump(a.root, 0.2)
        results.append(('bấm Xoá -> mất dòng đó ngay (không hỏi), số tổng tính lại',
                        len(tree.get_children()) == 2 and a.totals['runs'] == 2 and a.totals['refresh'] == 30
                        and not errors and e7bot.read_history() == [R2, R1], f'{a.totals}, {errors}'))
        results.append(('sau khi xoá: "Deleted 1 run." + nút Undo cạnh đó, bàn phím quay về bảng, đứng ở dòng kế tiếp',
                        a.history_reason.cget('text') == a_t('hist_deleted_one') and a.undo_btn.winfo_manager() == 'pack'
                        and str(a.root.tk.call('focus', '-lastfor', a.root)) == str(tree)
                        and tree.focus() == tree.get_children()[0], a.history_reason.cget('text')))
        a.undo_btn.invoke()
        pump(a.root, 0.2)
        back = [tree.item(iid, 'values')[0] for iid in tree.selection()]
        results.append(('bấm Undo -> lần chạy trở lại và được chọn lại, file đúng từng byte, "Restored 1 run.", Undo ẩn',
                        len(tree.get_children()) == 3 and read_bytes(path) == original and a.totals['runs'] == 3
                        and back == [R4[0][:16]] and a.history_reason.cget('text') == a_t('hist_restored_one')
                        and not a.undo_btn.winfo_manager(), f'{a.history_reason.cget("text")}, {back}'))

        tree.selection_set(())
        pump(a.root, 0.1)
        tree.selection_set(tree.selection() or tree.get_children()[0])
        pump(a.root, 0.2)
        results.append(('sau Undo, bấm lại vào dòng vừa khôi phục -> hiện lý do dừng của dòng đó',
                        a.history_reason.cget('text') == R4[8], a.history_reason.cget('text')))
        rows = tree.get_children()
        tree.selection_set(rows[:2])
        pump(a.root, 0.2)
        results.append(('chọn 2 dòng (Ctrl / Shift) -> "2 runs selected."',
                        a.history_reason.cget('text') == a_t('hist_selected', n=2), a.history_reason.cget('text')))
        tree.focus_force()
        tree.update()
        tree.event_generate('<Delete>')
        pump(a.root, 0.2)
        results.append(('phím Delete -> xoá cả 2 dòng đang chọn, "Deleted 2 runs."',
                        e7bot.read_history() == [R1] and a.history_reason.cget('text') == a_t('hist_deleted', n=2),
                        a.history_reason.cget('text')))
        deleted = e7bot.read_history() == [R1]
        tree.focus_force()
        tree.update()
        tree.event_generate('<Control-z>')
        pump(a.root, 0.2)
        back = sorted(tree.item(iid, 'values')[0] for iid in tree.selection())
        results.append(('Ctrl+Z -> hoàn tác lần xoá, file đúng từng byte, chọn lại 2 dòng, "Restored 2 runs."',
                        deleted and read_bytes(path) == original and len(tree.get_children()) == 3
                        and back == sorted([R4[0][:16], R2[0][:16]])
                        and a.history_reason.cget('text') == a_t('hist_restored', n=2), f'{back}'))
        tree.focus_force()
        tree.update()
        tree.event_generate('<Escape>')
        pump(a.root, 0.2)
        results.append(('Esc -> bỏ chọn', not tree.selection(), str(tree.selection())))
        tree.focus_force()
        tree.update()
        tree.event_generate('<Control-a>')
        pump(a.root, 0.2)
        results.append(('Ctrl+A -> chọn hết các dòng', len(tree.selection()) == 3, str(len(tree.selection()))))

        # chọn dòng khác sau khi xoá: dòng "Đã xoá" và nút Hoàn tác biến mất (lần xoá đó thôi hoàn tác)
        tree.selection_set(tree.get_children()[0])
        pump(a.root, 0.1)
        a.delete_selected_history()
        pump(a.root, 0.2)
        shown = a.history_undo is not None and a.undo_btn.winfo_manager() == 'pack' and len(e7bot.read_history()) == 2
        tree.selection_set(tree.get_children()[0])
        pump(a.root, 0.2)
        results.append(('chọn dòng khác sau khi xoá -> nút Undo ẩn, không còn hoàn tác',
                        shown and a.history_undo is None and not a.undo_btn.winfo_manager(), str(shown)))
        write_csv(path, [HEADER, R1, R2, R4])
        a.load_history()
        pump(a.root, 0.1)

        # menu chuột phải: bấm vào dòng chưa chọn -> chọn riêng dòng đó; chỉ có Xoá (Xoá tất cả chỉ ở nút); dùng lại một menu
        tree.selection_set(())
        pump(a.root, 0.1)
        rows = tree.get_children()
        tree.see(rows[1])
        tree.update()
        box = tree.bbox(rows[1])
        if box:
            a.history_menu(SimpleNamespace(y=box[1] + box[3] // 2, x_root=0, y_root=0))
            a.history_menu(SimpleNamespace(y=box[1] + box[3] // 2, x_root=0, y_root=0))
        own_menus = [w for w in tree.winfo_children() if isinstance(w, tk.Menu)]
        results.append(('chuột phải vào một dòng -> chọn dòng đó; menu chỉ có Delete (Del); một menu dùng lại',
                        bool(box) and tree.selection() == (rows[1],) and len(own_menus) == 1 and len(menus) == 2
                        and menus[0] == [(a_t('btn_hist_delete'), 'normal', 'Del')], f'{box}, {menus[:1]}'))
        tree.selection_set(rows[:2])
        pump(a.root, 0.1)
        if box:
            a.history_menu(SimpleNamespace(y=box[1] + box[3] // 2, x_root=0, y_root=0))      # dòng 2 đã nằm trong lựa chọn
        results.append(('chọn 2 dòng rồi bấm phải -> giữ lựa chọn, menu "Delete 2 runs"',
                        len(tree.selection()) == 2 and menus[-1] == [(a_t('menu_hist_delete_n', n=2), 'normal', 'Del')],
                        str(menus[-1])))
        tree.selection_set(())
        pump(a.root, 0.1)
        count = len(menus)
        a.history_menu(SimpleNamespace(y=10000, x_root=0, y_root=0))                     # chỗ trống, chưa chọn gì
        results.append(('bấm phải vào chỗ trống khi chưa chọn dòng -> không hiện menu', len(menus) == count, ''))
        tree.selection_set(rows[1])
        pump(a.root, 0.1)

        # bot đang chạy: bot ghi thêm một dòng lúc dừng -> khoá cả hai nút, phím tắt và menu
        a.bot = SimpleNamespace(stats=e7bot.Stats(), failed=False)
        a.show_history_reason()
        asked = []
        a.ask_delete_all = lambda: asked.append(1) or True
        a.delete_selected_history()
        a.delete_all_history()
        a.history_menu(SimpleNamespace(y=box[1] + box[3] // 2 if box else 0, x_root=0, y_root=0))
        locked = (a.hist_delete_btn.instate(['disabled']) and a.hist_delete_all_btn.instate(['disabled'])
                  and len(e7bot.read_history()) == 3 and not asked
                  and [s for _, s, _ in menus[-1]] == ['disabled']
                  and a.hist_tips[0].text == a.hist_tips[1].text == a_t('tip_hist_running'))
        a.bot = None
        a.show_history_reason()
        results.append(('bot đang chạy -> nút Xoá / Xoá tất cả / menu đều khoá, chú thích "Not available while…", '
                        'không xoá gì; dừng -> mở lại', locked and not a.hist_delete_btn.instate(['disabled']),
                        str(menus[-1])))

        # file bị sửa ngoài tool sau khi bảng được nạp (Excel lưu '10.8' thành '10.80'...) -> không xoá gì, báo lỗi, nạp lại
        tree.selection_set(tree.get_children()[0])
        pump(a.root, 0.1)
        before_edit = read_bytes(path)
        write_csv(path, [HEADER, R1, R2, R4[:1] + ['7.50'] + R4[2:]])
        edited = read_bytes(path)
        a.delete_selected_history()
        pump(a.root, 0.1)
        results.append(('file bị sửa ngoài tool -> không xoá gì, báo "changed outside the tool", bảng nạp lại',
                        errors == [a_t('err_history_stale')] and read_bytes(path) == edited
                        and tree.item(tree.get_children()[0], 'values')[1] == '7.50' and a.history_undo is None,
                        str(errors)))
        errors.clear()
        with open(path, 'wb') as f:
            f.write(before_edit)
        a.load_history()
        pump(a.root, 0.1)

        # history.csv đang mở trong Excel -> báo lỗi, bảng và file không đổi
        tree.selection_set(tree.get_children()[0])
        pump(a.root, 0.1)
        h = lock(path)
        try:
            a.delete_selected_history()
        finally:
            h.Close()
        pump(a.root, 0.1)
        results.append(('history.csv đang mở trong Excel -> hộp lỗi "Close it, then try again", không đổi gì',
                        errors == [a_t('err_history_locked')] and len(tree.get_children()) == 3
                        and len(e7bot.read_history()) == 3, str(errors)))
        errors.clear()

        # có lần chạy mới sau khi xoá -> Undo báo không hoàn tác được, giữ lần chạy mới
        tree.selection_set(tree.get_children()[-1])
        pump(a.root, 0.1)
        a.delete_selected_history()
        pump(a.root, 0.1)
        bot_with(77).write_history('new run')
        a.undo_btn.invoke()
        pump(a.root, 0.1)
        rows = e7bot.read_history()
        results.append(('lịch sử đổi sau khi xoá -> Undo báo lỗi, không ghi đè lần chạy mới, nút Undo ẩn',
                        errors == [a_t('err_history_changed')] and rows[0][2] == '77' and len(rows) == 3
                        and not a.undo_btn.winfo_manager() and len(tree.get_children()) == 3, str(errors)))
        errors.clear()

        # hộp thoại hỏi lại của Xoá tất cả (hàm thật): đúng chữ, nút chính màu đỏ, Huỷ được chọn sẵn, Esc / đóng = Huỷ
        T = a.totals
        seen, answers = {}, []
        answer_confirm(a, a_t('title_delete_all'), lambda dlg, yes, no: no.invoke(), seen)
        answers.append(app.App.ask_delete_all(a))
        msg = a_t('msg_delete_all', runs=T['runs'], refresh=T['refresh'])
        results.append(('Xoá tất cả… hỏi lại: tiêu đề + "Delete all 3 runs (… refreshes)…", nút chính đỏ, Cancel chọn sẵn',
                        seen.get('texts') == [a_t('title_delete_all'), msg] and seen.get('danger')
                        and seen.get('cancel_first') and seen.get('modal') and seen.get('bg') == a.skin.colors['bg'],
                        str(seen)))
        answer_confirm(a, a_t('title_delete_all'), lambda dlg, yes, no: yes.invoke(), {})
        answers.append(app.App.ask_delete_all(a))
        one = {}
        a.totals, saved = {'runs': 1, 'refresh': 10}, a.totals
        answer_confirm(a, a_t('title_delete_all'), lambda dlg, yes, no: no.invoke(), one)
        app.App.ask_delete_all(a)
        a.totals = saved
        results.append(('chỉ còn 1 lần chạy -> câu hỏi số ít ("The only run (10 refreshes)…")',
                        one.get('texts', [None, None])[1] == a_t('msg_delete_all_one', refresh=10), str(one.get('texts'))))

        def escape(dlg, yes, no):
            dlg.focus_force()
            dlg.update()
            dlg.event_generate('<Escape>')
        answer_confirm(a, a_t('title_delete_all'), escape, {})
        answers.append(app.App.ask_delete_all(a))
        answer_confirm(a, a_t('title_delete_all'),
                       lambda dlg, yes, no: dlg.tk.call(dlg.protocol('WM_DELETE_WINDOW')), {})
        answers.append(app.App.ask_delete_all(a))
        results.append(('hộp thoại: Cancel -> không, Delete all -> có, Esc -> không, nút đóng X -> không',
                        answers == [False, True, False, False] and len(tree.get_children()) == 3, str(answers)))

        # Xoá tất cả: Huỷ -> không xoá; đồng ý -> xoá hết, số tổng về 0, có Undo (trả lại đúng từng byte)
        full = read_bytes(path)
        asked.clear()
        a.ask_delete_all = lambda: asked.append(1) or False
        a.hist_delete_all_btn.invoke()
        pump(a.root, 0.1)
        kept = len(asked) == 1 and len(e7bot.read_history()) == 3
        a.ask_delete_all = lambda: True
        a.hist_delete_all_btn.invoke()
        pump(a.root, 0.2)
        results.append(('Xoá tất cả: Cancel -> giữ nguyên; đồng ý -> bảng trống, hết số tổng, "Deleted 3 runs." + Undo',
                        kept and not tree.get_children() and not e7bot.read_history() and a.totals['runs'] == 0
                        and a.history_totals.cget('text') == '' and a.history_reason.cget('text') == a_t('hist_deleted', n=3)
                        and a.undo_btn.winfo_manager() == 'pack' and a.hist_delete_all_btn.instate(['disabled'])
                        and a.hist_delete_btn.instate(['disabled']) and a.hist_tips[1].text == a_t('tip_hist_none'),
                        a.history_reason.cget('text')))

        # đổi ngôn ngữ: chữ nút, chú thích, dòng dưới bảng theo ngôn ngữ mới
        a.lang_var.set('vi')
        a.change_language()
        pump(a.root, 0.1)
        results.append(('đổi sang tiếng Việt -> nút "Xoá" / "Xoá tất cả…", chú thích, dòng "Đã xoá 3 lần chạy." + Hoàn tác',
                        a.hist_delete_btn.cget('text') == 'Xoá' and a.hist_delete_all_btn.cget('text') == 'Xoá tất cả'
                        and a.hist_tips[0].text == app.t('tip_hist_pick_first') and a.undo_btn.cget('text') == 'Hoàn tác'
                        and a.history_reason.cget('text') == 'Đã xoá 3 lần chạy.', a.history_reason.cget('text')))
        results.append(('tab Lịch sử (tiếng Việt) không còn nút "Báo lỗi"', report_buttons() == [], str(report_buttons())))

        a.undo_btn.invoke()
        pump(a.root, 0.2)
        results.append(('Hoàn tác sau Xoá tất cả -> cả 3 lần chạy trở lại, file đúng từng byte, "Đã khôi phục 3 lần chạy."',
                        read_bytes(path) == full and len(tree.get_children()) == 3 and a.totals['runs'] == 3
                        and len(tree.selection()) == 3 and a.history_reason.cget('text') == 'Đã khôi phục 3 lần chạy.',
                        a.history_reason.cget('text')))
    finally:
        app.messagebox.showerror = real_error
        tk.Menu.tk_popup = real_popup
        app.i18n.set_language(language)
        if a is not None:
            a.root.destroy()


def main():
    results = []
    file_tests(results)
    ui_tests(results)
    return report(results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
