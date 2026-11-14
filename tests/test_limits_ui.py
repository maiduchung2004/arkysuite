"""Ô giới hạn trên giao diện: Refresh tối đa <-> Skystone tối đa (khoá lẫn nhau), ô vàng rút gọn K / M, lưu / mở lại."""
import json
import os
import sys
import tempfile

from _common import report
import app


def new_app(settings_path):
    app.SETTINGS = settings_path
    app.App.setup_hotkey = lambda self, *a: True
    a = app.App()
    a.root.update()
    return a


def main():
    path = os.path.join(tempfile.mkdtemp(), 'settings.json')
    with open(path, 'w', encoding='utf-8') as f:
        json.dump({'limits': {}}, f)
    a = new_app(path)
    v, e = a.limit_vars, a.limit_entries
    results = []

    v['max_refreshes'].set('10')
    results.append(('điền Refresh 10 -> Skystone khoá, hiện 30',
                    str(e['skystone_budget'].cget('state')) == 'disabled' and v['skystone_budget'].get() == '30',
                    f'{e["skystone_budget"].cget("state")} / {v["skystone_budget"].get()!r}'))
    v['max_refreshes'].set('')
    results.append(('xoá Refresh -> cả hai mở, Skystone trống',
                    str(e['skystone_budget'].cget('state')) == 'normal' and v['skystone_budget'].get() == '',
                    f'{e["skystone_budget"].cget("state")} / {v["skystone_budget"].get()!r}'))
    v['skystone_budget'].set('100')
    results.append(('điền Skystone 100 -> Refresh khoá, hiện 33',
                    str(e['max_refreshes'].cget('state')) == 'disabled' and v['max_refreshes'].get() == '33',
                    f'{e["max_refreshes"].cget("state")} / {v["max_refreshes"].get()!r}'))
    a.lock_settings(True)
    a.lock_settings(False)
    results.append(('bot chạy xong -> Refresh vẫn khoá', str(e['max_refreshes'].cget('state')) == 'disabled',
                    str(e['max_refreshes'].cget('state'))))

    v['gold_budget'].set('2500000')
    a.shorten_gold('gold_budget')
    results.append(('ô vàng 2500000 -> 2.5M', v['gold_budget'].get() == '2.5M', v['gold_budget'].get()))
    v['gold_reserve'].set('500k')
    a.shorten_gold('gold_reserve')
    results.append(('ô vàng 500k -> 500K', v['gold_reserve'].get() == '500K', v['gold_reserve'].get()))
    v['gold_reserve'].set('abc')
    a.shorten_gold('gold_reserve')
    results.append(('ô vàng nhập sai -> giữ nguyên để sửa', v['gold_reserve'].get() == 'abc', v['gold_reserve'].get()))
    v['gold_reserve'].set('500K')

    shown = []
    app.messagebox.showinfo = lambda title, msg, **kw: shown.append((title, msg))
    a.show_limits_help()
    results.append(('nút ? -> hộp giải thích',
                    shown == [(app.t('title_limits_help'), app.t('msg_limits_help'))], str(shown)[:80]))
    shown.clear()
    a.show_tap_help()
    results.append(('nút i ở mục Tuỳ chọn -> giải thích nhịp / vị trí click ngẫu nhiên',
                    shown == [(app.t('title_tap_help'), app.t('msg_tap_help'))], str(shown)[:80]))

    a.save_settings()
    saved = json.load(open(path, encoding='utf-8'))
    results.append(('lưu: số nguyên + ô đang giữ giới hạn',
                    saved['limits']['gold_budget'] == 2_500_000 and saved['limits']['skystone_budget'] == 100
                    and saved['limit_master'] == 'skystone_budget', str(saved['limits']) + ' ' + saved['limit_master']))
    a.root.destroy()

    b = new_app(path)
    results.append(('mở lại: Skystone 100 giữ giới hạn, Refresh khoá 33, vàng 2.5M',
                    b.limit_vars['skystone_budget'].get() == '100' and b.limit_vars['max_refreshes'].get() == '33'
                    and str(b.limit_entries['max_refreshes'].cget('state')) == 'disabled'
                    and b.limit_vars['gold_budget'].get() == '2.5M',
                    f'{b.limit_vars["skystone_budget"].get()} / {b.limit_vars["max_refreshes"].get()} / '
                    f'{b.limit_vars["gold_budget"].get()}'))
    b.root.destroy()
    return report(results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
