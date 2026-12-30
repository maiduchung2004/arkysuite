import csv
import os
import string
import sys
import tempfile
import unittest
from unittest import mock

SHARED = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'shared')
if SHARED not in sys.path:
    sys.path.insert(0, SHARED)

import history_ui  # noqa: E402


class HistoryUiTest(unittest.TestCase):
    def test_texts_have_en_and_vi_with_matching_placeholders(self):
        for key, entry in history_ui.TEXTS.items():
            self.assertEqual(set(entry), {'en', 'vi'}, key)
            en_fields = {name for _, name, _, _ in string.Formatter().parse(entry['en']) if name}
            vi_fields = {name for _, name, _, _ in string.Formatter().parse(entry['vi']) if name}
            self.assertEqual(en_fields, vi_fields, key)

    def test_delete_csv_preserves_bom_old_header_extra_cols_and_duplicates(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, 'history.csv')
            raw = (
                'started,minutes,sold,outcome,result\r\n'
                '2026-12-01 10:00:00,1.0,5,done,ok\r\n'
                '2026-12-01 10:00:00,1.0,5,done,ok\r\n'
                '2026-12-01 11:00:00,2.0,9,stopped,user,extra\r\n'
            ).encode('utf-8-sig')
            with open(path, 'wb') as f:
                f.write(raw)
            with open(path, encoding='utf-8-sig', newline='') as f:
                rows = list(csv.DictReader(f))
            # Delete one copy of the duplicate row
            before, after, removed = history_ui.delete_csv_history(path, [rows[0]])
            self.assertEqual(removed, 1)
            self.assertTrue(after.startswith(b'\xef\xbb\xbf'))
            with open(path, encoding='utf-8-sig', newline='') as f:
                left = list(csv.DictReader(f))
            self.assertEqual(len(left), 2)
            self.assertEqual(left[0]['started'], '2026-12-01 10:00:00')
            self.assertEqual(left[1][None], ['extra'])
            # Restore succeeds when file unchanged
            self.assertTrue(history_ui.restore_file(path, before, after))
            with open(path, 'rb') as f:
                self.assertEqual(f.read(), raw)
            # External edit blocks undo
            before2, after2, removed2 = history_ui.delete_csv_history(path, [rows[2]])
            self.assertEqual(removed2, 1)
            with open(path, 'ab') as f:
                f.write(b'2026-12-01 12:00:00,1.0,1,done,new\r\n')
            self.assertFalse(history_ui.restore_file(path, before2, after2))

    def test_append_and_read_csv_history_ansi_newline_schema_and_pending_merge(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, 'history.csv')
            pending = history_ui.pending_history_path(path)
            fields = ['started', 'minutes', 'note', 'extra']
            # Old schema saved as Windows ANSI without trailing newline
            with open(path, 'wb') as f:
                f.write('started,minutes,note\r\n2026-12-01 10:00:00,1.0,Café'.encode('cp1252'))
            self.assertTrue(history_ui.append_csv_history(
                path, fields, {'started': '2026-12-01 11:00:00', 'minutes': '2.0', 'note': 'ok', 'extra': '9'}))
            with open(path, 'rb') as f:
                raw = f.read()
            self.assertTrue(raw.startswith(b'\xef\xbb\xbf'))
            rows = history_ui.read_csv_history(path)
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[1]['note'], 'Café')
            self.assertEqual(rows[0]['extra'], '9')
            # Locked history.csv writes to history_pending.csv and notifies callback
            notices = []
            real_open = open

            def fail_main_append(target, mode='r', *args, **kwargs):
                if target == path and 'a' in mode:
                    raise PermissionError('locked')
                return real_open(target, mode, *args, **kwargs)

            with mock.patch('builtins.open', side_effect=fail_main_append):
                ok = history_ui.append_csv_history(
                    path, fields, {'started': '2026-12-01 12:00:00', 'minutes': '3.0', 'note': 'locked', 'extra': '1'},
                    on_pending=notices.append)
            self.assertFalse(ok)
            self.assertEqual(notices, [pending])
            self.assertTrue(os.path.exists(pending))
            self.assertEqual(history_ui.read_csv_history(path)[0]['note'], 'locked')
            # Next unlocked write merges pending and deletes sidecar
            self.assertTrue(history_ui.append_csv_history(
                path, fields, {'started': '2026-12-01 13:00:00', 'minutes': '4.0', 'note': 'after', 'extra': '2'}))
            self.assertFalse(os.path.exists(pending))
            self.assertEqual([r['note'] for r in history_ui.read_csv_history(path)],
                             ['after', 'locked', 'ok', 'Café'])

    def test_delete_and_restore_csv_history_all_with_pending_and_rollback(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, 'history.csv')
            pending = history_ui.pending_history_path(path)
            fields = ['started', 'note']
            history_ui.append_csv_history(path, fields, {'started': '2026-12-01 10:00:00', 'note': 'r1'})
            history_ui.append_csv_history(pending, fields, {'started': '2026-12-01 11:00:00', 'note': 'p1'})
            orig_main = history_ui.snapshot_file(path)
            orig_pending = history_ui.snapshot_file(pending)
            rows = history_ui.read_csv_history(path)
            # Deleting the only pending row removes the pending file
            before, after, removed = history_ui.delete_csv_history_all(path, [rows[0]])
            self.assertEqual(removed, 1)
            self.assertFalse(os.path.exists(pending))
            self.assertEqual(history_ui.snapshot_file(path), orig_main)
            self.assertTrue(history_ui.restore_csv_history_all(before, after))
            self.assertEqual(history_ui.snapshot_file(pending), orig_pending)
            # Rollback leaves original files intact if writing one side fails with PermissionError
            real_write = history_ui.write_file_bytes

            def fail_main_only(target, data):
                if target == path:
                    raise PermissionError('locked')
                return real_write(target, data)

            with mock.patch.object(history_ui, 'write_file_bytes', side_effect=fail_main_only):
                with self.assertRaises(PermissionError):
                    history_ui.delete_csv_history_all(path, rows)
            self.assertEqual(history_ui.snapshot_file(path), orig_main)
            self.assertEqual(history_ui.snapshot_file(pending), orig_pending)

    def test_clamp_columns_never_exceeds_tree_width(self):
        import tkinter as tk
        from tkinter import ttk
        from types import SimpleNamespace
        root = tk.Tk()
        root.withdraw()
        try:
            cols = ('c1', 'c2', 'c3', 'c4', 'c5')
            tree = ttk.Treeview(root, columns=cols, show='headings')
            widths = (100, 80, 90, 80, 90)
            for c, w in zip(cols, widths):
                tree.column(c, width=w, minwidth=w, stretch=False)
            tree.place(x=0, y=0, width=600, height=200)
            root.update()
            on_press, on_motion, on_release = history_ui.clamp_columns(tree)
            with mock.patch.object(tree, 'identify_region', return_value='separator'), \
                    mock.patch.object(tree, 'identify_column', return_value='#3'):
                self.assertEqual(on_press(SimpleNamespace(x=270, y=10)), 'break')
            self.assertEqual(on_motion(SimpleNamespace(x=770, y=10)), 'break')
            got = [int(tree.column(c, 'width')) for c in cols]
            self.assertLessEqual(sum(got), tree.winfo_width())
            for w, m in zip(got, widths):
                self.assertGreaterEqual(w, m)
            self.assertEqual(on_release(SimpleNamespace(x=770, y=10)), 'break')
            with mock.patch.object(tree, 'identify_region', return_value='separator'), \
                    mock.patch.object(tree, 'identify_column', return_value='#3'):
                on_press(SimpleNamespace(x=270, y=10))
            on_motion(SimpleNamespace(x=-230, y=10))
            got = [int(tree.column(c, 'width')) for c in cols]
            self.assertGreaterEqual(got[2], widths[2])
            self.assertLessEqual(sum(got), tree.winfo_width())
            on_release(SimpleNamespace(x=-230, y=10))
            before = [int(tree.column(c, 'width')) for c in cols]
            with mock.patch.object(tree, 'identify_region', return_value='separator'), \
                    mock.patch.object(tree, 'identify_column', return_value='#5'):
                self.assertEqual(on_press(SimpleNamespace(x=600, y=10)), 'break')
            on_motion(SimpleNamespace(x=800, y=10))
            self.assertEqual([int(tree.column(c, 'width')) for c in cols], before)
        finally:
            root.destroy()

    def test_show_menu_only_opens_on_history_row(self):
        import tkinter as tk
        from tkinter import ttk
        from types import SimpleNamespace
        root = tk.Tk()
        root.withdraw()
        try:
            tree = ttk.Treeview(root, columns=('started',), show='headings')
            r1 = tree.insert('', 'end', values=('2026-12-30 10:00',))
            r2 = tree.insert('', 'end', values=('2026-12-30 11:00',))
            r3 = tree.insert('', 'end', values=('2026-12-30 12:00',))
            tree.selection_set(r1)
            fake_popup = SimpleNamespace(
                config=lambda **kw: None,
                delete=lambda *a: None,
                add_command=lambda **kw: None,
                tk_popup=mock.Mock(),
                grab_release=mock.Mock(),
            )
            fake_app = SimpleNamespace(
                history=tree,
                history_popup=fake_popup,
                report_selected_history=lambda: None,
                skin=SimpleNamespace(colors={'card': '#312243', 'fg': '#f0e8ff', 'hover': '#46325e', 'disabled': '#888888'}),
            )
            ev = SimpleNamespace(y=150, x_root=100, y_root=200)
            with mock.patch.object(tree, 'identify_row', return_value=''):
                self.assertEqual(history_ui.show_menu(fake_app, ev, 'Report'), 'break')
            fake_popup.tk_popup.assert_not_called()
            with mock.patch.object(tree, 'identify_row', return_value=r2):
                self.assertEqual(history_ui.show_menu(fake_app, ev, 'Report'), 'break')
            self.assertEqual(tree.selection(), (r2,))
            self.assertEqual(fake_popup.tk_popup.call_count, 1)
            tree.selection_set((r1, r3))
            with mock.patch.object(tree, 'identify_row', return_value=r3):
                self.assertEqual(history_ui.show_menu(fake_app, ev, 'Report'), 'break')
            self.assertEqual(set(tree.selection()), {r1, r3})
            self.assertEqual(fake_popup.tk_popup.call_count, 2)
        finally:
            root.destroy()


if __name__ == '__main__':
    unittest.main()
