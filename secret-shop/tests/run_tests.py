"""Chạy toàn bộ kiểm tra offline (không đụng tới game):  .venv\\Scripts\\python.exe tests\\run_tests.py"""
import importlib
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import ROOT  # noqa: E402
import check_vision  # noqa: E402

TESTS = ['test_i18n', 'test_parse_int', 'test_limits_ui', 'test_flow', 'test_speed', 'test_resize', 'test_capture_post', 'test_pin',
         'test_multi_buy', 'test_wait_result', 'test_waits', 'test_new_list', 'test_numbers', 'test_multiscale', 'test_group_a', 'test_diag', 'test_ux', 'test_pointer', 'test_tap', 'test_admin', 'test_data', 'test_estimate', 'test_hotkey', 'test_app_ui',
         'test_connection', 'test_lost_connection', 'test_skin', 'test_after_buy', 'test_number_errors', 'test_buy_popup',
         'test_stop_fixes', 'test_history_find', 'test_history_delete',
         'test_pause_settings', 'test_stop_key', 'test_emulator',
         'test_emu_capture', 'test_maatouch', 'test_emu_speed', 'test_planner', 'test_report_ui', 'test_assets_build']


def main():
    results = {}
    print(f'Tool: {ROOT}\n== check_vision')
    results['check_vision'] = check_vision.main() == 0
    for name in TESTS:
        print(f'== {name}')
        results[name] = importlib.import_module(name).main()
    print()
    for name, ok in results.items():
        print(f'{"ĐẠT" if ok else "LỖI"}  {name}')
    return all(results.values())


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
