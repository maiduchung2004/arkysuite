"""History selection, report/delete/undo controls, storage helpers and right-click menu for PC tools."""

import collections
import csv
import io
import os


HISTORY_PENDING = 'history_pending.csv'

TEXTS = {
    'btn_open_data': {'en': 'Open data folder', 'vi': 'Mở thư mục dữ liệu'},
    'err_open_data': {'en': 'Could not open the data folder: {e}', 'vi': 'Không mở được thư mục dữ liệu: {e}'},
    'btn_hist_report': {'en': 'Report', 'vi': 'Báo lỗi'},
    'tip_hist_report': {'en': 'Report a problem with the selected run', 'vi': 'Báo lỗi cho lần chạy đang chọn'},
    'tip_hist_report_one': {'en': 'Select one run to report', 'vi': 'Chọn một lần chạy để báo lỗi'},
    'btn_hist_delete': {'en': 'Delete', 'vi': 'Xoá'},
    'btn_hist_delete_all': {'en': 'Delete all', 'vi': 'Xoá tất cả'},
    'tip_hist_delete': {'en': 'Delete the selected runs (Delete key)', 'vi': 'Xoá các lần chạy đang chọn (phím Delete)'},
    'tip_hist_delete_all': {'en': 'Delete every run in History', 'vi': 'Xoá mọi lần chạy trong Lịch sử'},
    'tip_hist_pick_first': {'en': 'Select one or more runs first (Ctrl or Shift + click for several)',
                            'vi': 'Chọn trước một hoặc nhiều lần chạy (Ctrl / Shift + bấm để chọn nhiều)'},
    'tip_hist_none': {'en': 'History is empty', 'vi': 'Lịch sử đang trống'},
    'tip_hist_running': {'en': 'Not available while the tool is running', 'vi': 'Không dùng được khi tool đang chạy'},
    'menu_hist_delete_n': {'en': 'Delete {n} runs', 'vi': 'Xoá {n} lần chạy'},
    'hist_selected': {'en': '{n} runs selected.', 'vi': 'Đã chọn {n} lần chạy.'},
    'hist_deleted_one': {'en': 'Deleted 1 run.', 'vi': 'Đã xoá 1 lần chạy.'},
    'hist_deleted': {'en': 'Deleted {n:,} runs.', 'vi': 'Đã xoá {n:,} lần chạy.'},
    'hist_restored_one': {'en': 'Restored 1 run.', 'vi': 'Đã khôi phục 1 lần chạy.'},
    'hist_restored': {'en': 'Restored {n:,} runs.', 'vi': 'Đã khôi phục {n:,} lần chạy.'},
    'btn_undo': {'en': 'Undo', 'vi': 'Hoàn tác'},
    'title_delete_all': {'en': 'Delete all history?', 'vi': 'Xoá toàn bộ lịch sử?'},
    'msg_delete_all': {
        'en': 'All {runs:,} runs will be deleted from History, and the totals start again from zero. '
              'Logs and screenshots are kept; nothing changes in the game. Right after, Undo brings them back.',
        'vi': 'Cả {runs:,} lần chạy sẽ bị xoá khỏi Lịch sử, các số tổng tính lại từ đầu. '
              'Nhật ký và ảnh vẫn được giữ; trong game không có gì thay đổi. Ngay sau đó, bấm Hoàn tác để lấy lại.'},
    'msg_delete_all_one': {
        'en': 'The only run will be deleted from History, and the totals start again from zero. '
              'Logs and screenshots are kept; nothing changes in the game. Right after, Undo brings it back.',
        'vi': 'Lần chạy duy nhất sẽ bị xoá khỏi Lịch sử, các số tổng tính lại từ đầu. '
              'Nhật ký và ảnh vẫn được giữ; trong game không có gì thay đổi. Ngay sau đó, bấm Hoàn tác để lấy lại.'},
    'btn_delete_all': {'en': 'Delete all', 'vi': 'Xoá tất cả'},
    'btn_cancel': {'en': 'Cancel', 'vi': 'Huỷ'},
    'err_history_locked': {
        'en': 'history.csv is open in another program (Excel?). Close it, then try again.',
        'vi': 'history.csv đang mở trong chương trình khác (Excel?). Đóng file đó rồi thử lại.'},
    'err_history_changed': {
        'en': 'Cannot undo: the history changed after the delete.',
        'vi': 'Không hoàn tác được: lịch sử đã thay đổi sau khi xoá.'},
    'err_history_stale': {
        'en': 'The history was changed outside the tool, so nothing was deleted. The table has been reloaded: '
              'select the runs again, then delete.',
        'vi': 'Lịch sử đã bị sửa ngoài tool nên chưa xoá gì. Bảng đã được nạp lại: hãy chọn lại rồi xoá.'},
    'err_history_delete': {'en': 'Could not change the history: {e}', 'vi': 'Không sửa được lịch sử: {e}'},
    'log_history_pending': {
        'en': 'history.csv is open in another program (Excel?) - this run was saved to {path} for now and will be '
              'merged next time.',
        'vi': 'history.csv đang mở ở chương trình khác (Excel?) - lần chạy này được lưu tạm vào {path}, lần chạy sau '
              'tự gộp lại.'},
}


def snapshot_file(path):
    """Returns file bytes, or None if the file does not exist."""
    try:
        with open(path, 'rb') as f:
            return f.read()
    except FileNotFoundError:
        return None


def write_file_bytes(path, data):
    """Writes atomically via a temp file and os.replace; data=None removes the file. PermissionError if locked."""
    if data is None:
        if os.path.exists(path):
            os.remove(path)
        return
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    tmp = path + '.tmp'
    try:
        with open(tmp, 'wb') as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def row_key(row):
    """Deterministic hashable key for a CSV dict row or string/tuple row."""
    if isinstance(row, dict):
        items = []
        for k, v in row.items():
            key = '' if k is None else str(k)
            if isinstance(v, list):
                val = tuple(str(x) for x in v)
            else:
                val = None if v is None else str(v)
            items.append((key, k is None, val))
        items.sort()
        return ('dict', tuple(items))
    if isinstance(row, (tuple, list)):
        return ('seq', tuple(str(x) for x in row))
    return ('val', str(row))


def _dict_from_cells(header, cells):
    """Build the same dict structure as csv.DictReader for a single row of cells."""
    row = {}
    for i, name in enumerate(header):
        row[name] = cells[i] if i < len(cells) else None
    if len(cells) > len(header):
        row[None] = list(cells[len(header):])
    return row


def delete_csv_history(path, rows):
    """Remove exactly one matching line per given row (newest first). Returns (before, after, removed).
    Preserves BOM, old headers, extra columns and duplicate rows. Raises PermissionError if locked."""
    before = snapshot_file(path)
    if before is None:
        return None, None, 0
    bom = before.startswith(b'\xef\xbb\xbf')
    text = before.decode('utf-8-sig')
    table = list(csv.reader(io.StringIO(text, newline='')))
    if not table:
        return before, before, 0
    header, body = table[0], table[1:]
    want = collections.Counter(row_key(r) for r in rows)
    keep = []
    removed = 0
    for cells in reversed(body):
        k = row_key(_dict_from_cells(header, cells))
        if want[k] > 0:
            want[k] -= 1
            removed += 1
            continue
        keep.append(cells)
    if removed == 0:
        return before, before, 0
    out = io.StringIO(newline='')
    csv.writer(out).writerows([header] + keep[::-1])
    after = out.getvalue().encode('utf-8-sig' if bom else 'utf-8')
    write_file_bytes(path, after)
    return before, after, removed


def pending_history_path(path):
    """Sidecar file used when `path` is locked (e.g. open in Excel)."""
    stem = os.path.splitext(os.path.basename(path))[0]
    return os.path.join(os.path.dirname(path), f'{stem}_pending.csv')


def _read_csv_bytes(raw):
    """Return (table rows, is_utf8). Falls back to Windows ANSI (mbcs) when Excel resaved the file."""
    try:
        text, is_utf8 = raw.decode('utf-8-sig'), True
    except UnicodeDecodeError:
        text, is_utf8 = raw.decode('mbcs', errors='replace'), False
    return list(csv.reader(io.StringIO(text, newline=''))), is_utf8


def read_csv_history(path, limit=200):
    """Read dict rows from `path` and its pending sidecar, newest first."""
    rows = []
    for target in (path, pending_history_path(path)):
        raw = snapshot_file(target)
        if raw is None:
            continue
        try:
            table, _ = _read_csv_bytes(raw)
        except csv.Error:
            continue
        if not table:
            continue
        header = table[0]
        for cells in table[1:]:
            rows.append(_dict_from_cells(header, cells))
    rows.reverse()
    return rows[:limit] if limit else rows


def _dict_rows_from_table(table):
    if not table:
        return []
    header = table[0]
    return [_dict_from_cells(header, cells) for cells in table[1:]]


def _encode_dict_rows(fieldnames, rows, encoding='utf-8'):
    out = io.StringIO(newline='')
    writer = csv.DictWriter(out, fieldnames=fieldnames, extrasaction='ignore')
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue().encode(encoding)


def append_csv_history(path, fieldnames, row, *, on_pending=None):
    """Append a row to `path`, merging pending rows, upgrading schema/ANSI encoding, and falling back to
    the pending sidecar when locked by another program. Returns True if written to `path`."""
    fieldnames = list(fieldnames)
    clean_row = {k: '' if row.get(k) is None else row.get(k) for k in fieldnames}
    pending = pending_history_path(path)
    pending_rows = []
    pending_raw = snapshot_file(pending)
    if pending_raw is not None:
        try:
            pending_table, _ = _read_csv_bytes(pending_raw)
            pending_rows = _dict_rows_from_table(pending_table)
        except csv.Error:
            pending_rows = []
    to_add = pending_rows + [clean_row]
    try:
        folder = os.path.dirname(path)
        if folder:
            os.makedirs(folder, exist_ok=True)
        before = snapshot_file(path)
        if before is not None and pending_raw is None and before.endswith(b'\n'):
            table, is_utf8 = _read_csv_bytes(before)
            if is_utf8 and table and table[0] == fieldnames:
                with open(path, 'a', newline='', encoding='utf-8') as f:
                    csv.DictWriter(f, fieldnames=fieldnames, extrasaction='ignore').writerow(clean_row)
                return True
        existing_rows = []
        encoding = 'utf-8'
        if before is not None:
            table, is_utf8 = _read_csv_bytes(before)
            existing_rows = _dict_rows_from_table(table)
            if before.startswith(b'\xef\xbb\xbf') or not is_utf8:
                encoding = 'utf-8-sig'
        write_file_bytes(path, _encode_dict_rows(fieldnames, existing_rows + to_add, encoding=encoding))
    except PermissionError:
        try:
            write_file_bytes(pending, _encode_dict_rows(fieldnames, to_add, encoding='utf-8'))
            if on_pending is not None:
                on_pending(pending)
        except OSError:
            pass
        return False
    except (OSError, csv.Error):
        return False
    if pending_raw is not None and os.path.exists(pending):
        try:
            os.remove(pending)
        except OSError:
            pass
    return True


def _write_snapshot(old, new):
    """All-or-nothing snapshot write: rolls back already written files if another file raises PermissionError."""
    written = []
    try:
        for target, data in new.items():
            if data != old.get(target):
                write_file_bytes(target, data)
                written.append(target)
    except PermissionError:
        for target in written:
            write_file_bytes(target, old.get(target))
        raise


def delete_csv_history_all(path, rows):
    """Delete matching rows newest-first across `path` and its pending sidecar. Returns (before, after, removed).
    Decodes ANSI files to UTF-8 with BOM and deletes an empty pending file. Raises PermissionError if locked."""
    pending = pending_history_path(path)
    files = (path, pending)
    before = {target: snapshot_file(target) for target in files}
    want = collections.Counter(row_key(r) for r in rows)
    after = {}
    removed = 0
    for target in reversed(files):
        raw = before[target]
        if raw is None:
            after[target] = None
            continue
        bom = raw.startswith(b'\xef\xbb\xbf')
        table, is_utf8 = _read_csv_bytes(raw)
        if not table:
            after[target] = raw
            continue
        header, body = table[0], table[1:]
        keep = []
        file_removed = 0
        for cells in reversed(body):
            k = row_key(_dict_from_cells(header, cells))
            if want[k] > 0:
                want[k] -= 1
                file_removed += 1
                removed += 1
                continue
            keep.append(cells)
        if file_removed == 0:
            after[target] = raw
            continue
        if not keep and target == pending:
            after[target] = None
            continue
        out = io.StringIO(newline='')
        csv.writer(out).writerows([header] + keep[::-1])
        encoding = 'utf-8-sig' if (bom or not is_utf8) else 'utf-8'
        after[target] = out.getvalue().encode(encoding)
    after = {target: after[target] for target in files}
    _write_snapshot(before, after)
    return before, after, removed


def restore_csv_history_all(before, after):
    """Restore snapshot `before` across `path` and pending sidecar only if current files still match `after`."""
    if {target: snapshot_file(target) for target in after} != after:
        return False
    _write_snapshot(after, before)
    return True


def restore_file(path, before, after):
    """Restore `before` only if the file still matches `after` (no new run or external edit)."""
    if snapshot_file(path) != after:
        return False
    write_file_bytes(path, before)
    return True


def build_footer(app, tab, *, open_data_cmd):
    """Build Secret Shop's History footer bar inside `tab` and initialize History UI state on `app`."""
    from tkinter import ttk
    from ui_style import BAR_GAP, INSET, PANE_PAD, Tip

    px = app.skin.px
    bottom = ttk.Frame(tab, style='Log.TFrame', padding=app.skin.pad((INSET - PANE_PAD, 8, INSET - PANE_PAD, 4)))
    bottom.pack(side='bottom', fill='x')
    ttk.Frame(tab, style='PaneLine.TFrame', height=1).pack(side='bottom', fill='x')
    actions = app.history_actions = ttk.Frame(bottom, style='Log.TFrame')
    actions.pack(side='right')
    app.hist_report_btn = app._tr(ttk.Button(actions, command=app.report_selected_history, style='Ghost.Log.TButton'),
                                  'btn_hist_report')
    app.hist_report_btn.pack(side='left', padx=(0, px(BAR_GAP)))
    app.hist_report_tip = Tip(app.hist_report_btn, '')
    app.hist_delete_btn = app._tr(ttk.Button(actions, command=app.delete_selected_history,
                                             style='DangerGhost.Log.TButton'), 'btn_hist_delete')
    app.hist_delete_btn.pack(side='left')
    ttk.Frame(actions, style='PaneLine.TFrame', width=1, height=px(14)).pack(side='left', padx=px(8))
    app.hist_delete_all_btn = app._tr(ttk.Button(actions, command=app.delete_all_history,
                                                 style='DangerGhost.Log.TButton'), 'btn_hist_delete_all')
    app.hist_delete_all_btn.pack(side='left')
    app.hist_tips = (Tip(app.hist_delete_btn, ''), Tip(app.hist_delete_all_btn, ''))
    app.open_data_btn = app._tr(ttk.Button(actions, command=open_data_cmd, style='Log.TButton'), 'btn_open_data')
    app.open_data_btn.pack(side='left', padx=(px(10), 0))
    app.history_reason = ttk.Label(bottom, text='', style='Log.Muted.TLabel', wraplength=300, justify='left')
    app.history_reason.pack(side='left')
    app.undo_btn = app._tr(ttk.Button(bottom, command=app.undo_history_delete, style='Log.TButton'), 'btn_undo')
    bottom.bind('<Configure>', lambda e: app.history_reason.config(wraplength=max(
        px(120), e.width - actions.winfo_reqwidth() - app.undo_btn.winfo_reqwidth() - px(24))))
    app.history_reasons = {}
    app.history_rows = {}
    app.history_run_ids = {}
    app.history_undo = None
    app.history_note = None
    app.history_popup = None
    app.history_marked = set()
    app.history_total_runs = 0
    return bottom


def clamp_columns(tree):
    """Keep interactive Treeview column dragging inside the widget width (never past the right border)."""
    drag = None

    def on_press(event):
        nonlocal drag
        if tree.identify_region(event.x, event.y) != 'separator':
            return None
        col_str = tree.identify_column(event.x)
        if not col_str.startswith('#'):
            return 'break'
        cols = list(tree['columns'])
        idx = int(col_str[1:]) - 1
        if idx < 0 or idx >= len(cols) - 1:
            return 'break'
        widths = [int(tree.column(c, 'width')) for c in cols]
        mins = [int(tree.column(c, 'minwidth')) for c in cols]
        drag = (idx, event.x, widths, mins, tree.winfo_width())
        return 'break'

    def on_motion(event):
        if drag is None:
            return None
        idx, start_x, orig, mins, avail = drag
        cols = list(tree['columns'])
        dx = event.x - start_x
        new_w = list(orig)
        slack = max(0, avail - sum(orig))
        if dx > 0:
            avail_right = slack + sum(max(0, orig[j] - mins[j]) for j in range(idx + 1, len(cols)))
            grow = min(dx, avail_right)
            new_w[idx] = orig[idx] + grow
            need = max(0, grow - slack)
            for j in range(idx + 1, len(cols)):
                if need <= 0:
                    break
                take = min(need, max(0, new_w[j] - mins[j]))
                new_w[j] -= take
                need -= take
        elif dx < 0:
            shrink = min(-dx, max(0, orig[idx] - mins[idx]))
            new_w[idx] = orig[idx] - shrink
            new_w[idx + 1] = orig[idx + 1] + shrink
        for c, w in zip(cols, new_w):
            tree.column(c, width=w)
        return 'break'

    def on_release(_event):
        nonlocal drag
        if drag is None:
            return None
        drag = None
        return 'break'

    tree.bind('<Button-1>', on_press, add='+')
    tree.bind('<B1-Motion>', on_motion, add='+')
    tree.bind('<ButtonRelease-1>', on_release, add='+')
    return on_press, on_motion, on_release


def bind_tree(app):
    """Bind standard History Treeview shortcuts and right-click menu."""
    tree = app.history
    tree.bind('<<TreeviewSelect>>', lambda _e: app.on_history_select())
    tree.bind('<Delete>', lambda _e: app.delete_selected_history())
    for key in ('a', 'A'):
        tree.bind(f'<Control-{key}>', lambda _e: tree.selection_set(tree.get_children()) or 'break')
    for key in ('z', 'Z'):
        tree.bind(f'<Control-{key}>', lambda _e: app.undo_history_delete())
    tree.bind('<Escape>', lambda _e: tree.selection_set(()))
    tree.bind('<Button-3>', app.history_menu)
    clamp_columns(tree)


def update_report(app, count, report_tip, select_tip):
    one = count == 1
    app.hist_report_btn.state(['!disabled' if one else 'disabled'])
    app.hist_report_tip.text = report_tip if one else select_tip


def forget_undo(app):
    app.history_undo = app.history_note = None
    app.history_marked = set()


def on_select(app):
    """<<TreeviewSelect>> also fires with an empty selection during reload after delete, so only a user's
    row selection clears the Undo line."""
    selected = app.history.selection()
    if selected and set(selected) != app.history_marked:
        forget_undo(app)
    app.show_history_reason()


def update_buttons(app, busy, translate):
    idle, chosen = not busy, app.history.selection()
    selected = bool(chosen)
    update_report(app, len(chosen), translate('tip_hist_report'), translate('tip_hist_report_one'))
    app.hist_delete_btn.state(['!disabled' if idle and selected else 'disabled'])
    app.hist_delete_all_btn.state(['!disabled' if idle and app.history_rows else 'disabled'])
    if not idle:
        tips = translate('tip_hist_running'), translate('tip_hist_running')
    else:
        tips = (translate('tip_hist_delete') if selected else translate('tip_hist_pick_first'),
                translate('tip_hist_delete_all') if app.history_rows else translate('tip_hist_none'))
    app.hist_tips[0].text, app.hist_tips[1].text = tips


def show_reason(app, prompt, report_tip, select_tip):
    selected = app.history.selection()
    if selected:
        text = app.history_reasons.get(selected[0], '')
    else:
        text = prompt if app.history_reasons else ''
    app.history_reason.config(text=text)
    update_report(app, len(selected), report_tip, select_tip)


def show_reason_with_undo(app, busy, prompt, translate):
    selected = app.history.selection()
    if app.history_note and (not selected or set(selected) == app.history_marked):
        kind, n = app.history_note
        if kind == 'deleted':
            text = translate('hist_deleted_one' if n == 1 else 'hist_deleted', n=n)
        else:
            text = translate('hist_restored_one' if n == 1 else 'hist_restored', n=n)
    elif len(selected) > 1:
        text = translate('hist_selected', n=len(selected))
    elif selected:
        text = app.history_reasons.get(selected[0], '')
    else:
        text = prompt if app.history_reasons else ''
    app.history_reason.config(text=text)
    if app.history_undo and not selected and not busy:
        if not app.undo_btn.winfo_manager():
            app.undo_btn.pack(side='left', padx=(app.skin.px(8), 0), after=app.history_reason)
    elif app.undo_btn.winfo_manager():
        app.undo_btn.pack_forget()
    update_buttons(app, busy, translate)


def show_menu(app, event, report_label, add_actions=None):
    tree = app.history
    row = tree.identify_row(event.y)
    if not row:
        return 'break'
    selected = tree.selection()
    if row not in selected:
        tree.selection_set(row)
        tree.focus(row)
        selected = tree.selection()
    if not selected:
        return 'break'

    from flat_menu import FlatMenu, mix_color
    if app.history_popup is None:
        app.history_popup = FlatMenu(tree, tearoff=0, bd=0)
    menu = app.history_popup
    c = app.skin.colors
    menu.config(bg=c['card'], fg=c['fg'], activebackground=c['hover'], activeforeground=c['fg'],
                disabledforeground=c['disabled'], border=mix_color(c['card'], c['fg'], 0.28))
    menu.delete(0, 'end')
    menu.add_command(label=report_label, command=app.report_selected_history,
                     state='normal' if len(selected) == 1 else 'disabled')
    if add_actions:
        add_actions(menu, len(selected))
    try:
        menu.tk_popup(event.x_root, event.y_root)
    finally:
        menu.grab_release()
    return 'break'


def show_menu_with_delete(app, event, busy, translate):
    def add_delete(menu, count):
        update_buttons(app, busy, translate)
        menu.add_separator()
        label = translate('menu_hist_delete_n', n=count) if count > 1 else translate('btn_hist_delete')
        menu.add_command(label=label, command=app.delete_selected_history,
                         state='disabled' if busy else 'normal')

    return show_menu(app, event, translate('btn_hist_report'), add_delete)


def confirm_delete_all(app, runs, translate):
    from ui_style import confirm
    return confirm(app.root, app.skin.colors, translate('title_delete_all'),
                   translate('msg_delete_all_one' if runs == 1 else 'msg_delete_all', runs=runs),
                   translate('btn_delete_all'), translate('btn_cancel'))


def delete_rows(app, rows, *, busy, delete_fn, reload_fn, translate, undo=True, locked_key='err_history_locked'):
    if busy:
        return
    import message_box as messagebox
    try:
        before, after, removed = delete_fn(rows)
    except PermissionError:
        messagebox.showerror(translate('title_error'), translate(locked_key), parent=app.root)
        return
    except OSError as e:
        messagebox.showerror(translate('title_error'), translate('err_history_delete', e=e), parent=app.root)
        return
    first = min((app.history.index(iid) for iid in app.history.selection()), default=0)
    forget_undo(app)
    if rows and not removed:
        reload_fn()
        app.history.focus_set()
        messagebox.showerror(translate('title_error'), translate('err_history_stale'), parent=app.root)
        return
    app.history_undo = (before, after, removed, rows) if undo and removed else None
    app.history_note = ('deleted', removed)
    reload_fn()
    kids = app.history.get_children()
    if kids:
        app.history.focus(kids[min(first, len(kids) - 1)])
    app.history.focus_set()


def undo_delete(app, *, busy, restore_fn, reload_fn, translate, locked_key='err_history_locked'):
    if busy or not app.history_undo:
        return
    import message_box as messagebox
    before, after, removed, rows = app.history_undo
    try:
        ok = restore_fn(before, after)
    except PermissionError:
        messagebox.showerror(translate('title_error'), translate(locked_key), parent=app.root)
        return
    except OSError as e:
        messagebox.showerror(translate('title_error'), translate('err_history_delete', e=e), parent=app.root)
        return
    forget_undo(app)
    if not ok:
        messagebox.showerror(translate('title_error'), translate('err_history_changed'), parent=app.root)
        reload_fn()
        app.history.focus_set()
        return
    app.history_note = ('restored', removed)
    reload_fn()
    want = collections.Counter(row_key(row) for row in rows)
    back = []
    for iid, row in app.history_rows.items():
        k = row_key(row)
        if want[k] > 0:
            want[k] -= 1
            back.append(iid)
    app.history_marked = set(back)
    if back:
        app.history.selection_set(back)
        app.history.focus(back[0])
        app.history.see(back[0])
    app.history.focus_set()
    app.show_history_reason()
    app.history.after_idle(lambda: setattr(app, 'history_marked', set()))
