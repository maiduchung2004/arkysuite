"""Only one tool taps the game at a time (hub_link.TapRight)."""
import ctypes
import os
import re
import subprocess
import sys
import threading
import time
import unittest
from ctypes import wintypes
from unittest import mock

import hub_link
from hub_link import TapRight

HOLD = '''import sys, threading, time
sys.path.insert(0, sys.argv[1])
from hub_link import TapRight
TapRight.NAME = sys.argv[2]
with TapRight() as right:
    print('held' if right else 'busy', flush=True)
    thread = threading.Thread(target=sys.stdin.readline)
    thread.start()
    right.until(thread)
thread.join()
TapRight._last.join()
print('freed', flush=True)
sys.stdin.readline()
'''


def taken():
    with TapRight() as right:
        return not right


class TapRightTest(unittest.TestCase):
    def setUp(self):
        for name, value in (('NAME', f'Local\\ArkysuiteTapping_{os.getpid()}_{self.id()}'), ('_last', None)):
            patch = mock.patch.object(TapRight, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def other_process(self):
        proc = subprocess.Popen([sys.executable, '-c', HOLD, os.path.dirname(hub_link.__file__), TapRight.NAME],
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.addCleanup(proc.communicate)
        self.addCleanup(proc.kill)
        self.assertEqual(proc.stdout.readline().strip(), 'held')
        return proc

    def test_another_process_holds_it_until_its_run_ends(self):
        proc = self.other_process()
        self.assertTrue(taken())
        self.assertTrue(taken())
        proc.stdin.write('\n')
        proc.stdin.flush()
        self.assertEqual(proc.stdout.readline().strip(), 'freed')
        self.assertFalse(taken())

    def test_a_killed_tool_frees_it(self):
        proc = self.other_process()
        self.assertTrue(taken())
        proc.kill()
        proc.wait()
        self.assertFalse(taken())

    def test_a_failed_start_frees_it(self):
        with self.assertRaises(OSError):
            with TapRight() as right:
                self.assertTrue(right)
                raise OSError
        self.assertFalse(taken())

    def test_an_error_in_the_window_after_the_start_keeps_it(self):
        end = threading.Event()
        self.addCleanup(end.set)
        with mock.patch.object(TapRight, 'LAST_RUN_WAIT', 0.05):
            with self.assertRaises(OSError):
                with TapRight() as right:
                    thread = threading.Thread(target=end.wait)
                    thread.start()
                    right.until(thread)
                    raise OSError
            self.assertTrue(taken())

    def test_every_tool_hands_it_over_right_after_its_thread_starts(self):
        root = os.path.dirname(os.path.dirname(hub_link.__file__))
        for tool, runs in {'secret-shop': 2, 'auto-repeat-battle': 1, 'idle-forge': 1, 'auto-labyrinth': 1, 'auto-arena': 1}.items():
            with self.subTest(tool), open(os.path.join(root, tool, 'app.py'), encoding='utf-8') as f:
                source = f.read()
                self.assertEqual(source.count('TapRight() as right'), runs)
                self.assertEqual(len(re.findall(r'\.start\(\)\n +right\.until\(', source)), runs)

    def test_the_next_run_of_the_same_tool_waits_for_the_last_thread(self):
        with TapRight() as right:
            thread = threading.Thread(target=time.sleep, args=(0.3,))
            thread.start()
            right.until(thread)
        self.assertFalse(taken())
        self.assertFalse(thread.is_alive())

    def test_a_run_of_this_tool_still_going_keeps_it(self):
        end = threading.Event()
        self.addCleanup(end.set)
        with mock.patch.object(TapRight, 'LAST_RUN_WAIT', 0.05):
            with TapRight() as right:
                thread = threading.Thread(target=end.wait)
                thread.start()
                right.until(thread)
            self.assertTrue(taken())

    def test_a_tool_running_as_administrator_counts_as_busy(self):
        class Security(ctypes.Structure):
            _fields_ = [('size', wintypes.DWORD), ('descriptor', ctypes.c_void_p), ('inherit', wintypes.BOOL)]
        security = Security(ctypes.sizeof(Security))
        self.assertTrue(ctypes.windll.advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW(
            'D:', 1, ctypes.byref(security, Security.descriptor.offset), None))
        kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel32.CreateMutexW.restype = ctypes.c_void_p
        handle = kernel32.CreateMutexW(ctypes.byref(security), False, TapRight.NAME)
        self.assertTrue(handle)
        self.assertTrue(taken())
        self.assertEqual(ctypes.get_last_error(), 5)
        kernel32.CloseHandle(wintypes.HANDLE(handle))
        self.assertFalse(taken())

    def test_the_message_names_the_tool_when_the_hub_knows_it(self):
        self.assertEqual(hub_link.other_tool(mock.Mock(blocked='Idle Forge'), 'en'), 'Idle Forge')
        for hub in (None, mock.Mock(blocked=None), mock.Mock(blocked=object())):
            self.assertEqual(hub_link.other_tool(hub, 'en'), 'Another Arkysuite tool')
            self.assertEqual(hub_link.other_tool(hub, 'vi'), 'Một công cụ Arkysuite khác')


if __name__ == '__main__':
    unittest.main()
