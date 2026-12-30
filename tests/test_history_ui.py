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


if __name__ == '__main__':
    unittest.main()
