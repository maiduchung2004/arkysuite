"""Ô giới hạn trên giao diện: Refresh tối đa <-> Skystone tối đa (khoá lẫn nhau), ô vàng rút gọn K / M, lưu / mở lại."""
import json
import os
import sys

from _common import report, ui_data
import app


def new_app(settings_path):
    app.SETTINGS = settings_path
    a = app.App()
    a.root.update()
    return a


def main():
    real_find = app.GameWindow.find
    app.GameWindow.find = lambda self: False        # không tìm cửa sổ game thật (game có thể đang mở)
    try:
        return run()
    finally:
        app.GameWindow.find = real_find


def run():
    path = os.path.join(ui_data(), 'settings.json')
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

    # 30/11: chỉ còn 5 ô (bỏ Chạy tối đa / Vàng tối đa / Giữ lại Skystone / Giữ lại vàng)
    results.append(('chỉ còn 5 ô giới hạn', list(v) == ['max_refreshes', 'skystone_budget', 'max_covenant',
                                                        'max_mystic', 'max_friendship'], str(list(v))))

    # gõ / dán: ô số chỉ nhận chữ số + dấu ngăn cách; chữ khác bị chặn
    for key, text, want in (('max_covenant', 'abc', ''), ('max_covenant', '12a', ''), ('max_covenant', '-5', ''),
                            ('max_covenant', '1,000', '1,000'), ('max_mystic', '5M', ''), ('max_mystic', '30', '30')):
        v[key].set('')
        e[key].insert(0, text)
        results.append((f'gõ {text!r} vào {key} -> {want!r}', v[key].get() == want, repr(v[key].get())))
    v['max_covenant'].set('')
    v['max_mystic'].set('2')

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
                    saved['limits']['max_mystic'] == 2 and saved['limits']['skystone_budget'] == 100
                    and saved['limit_master'] == 'skystone_budget', str(saved['limits']) + ' ' + saved['limit_master']))
    a.root.destroy()

    b = new_app(path)
    results.append(('mở lại: Skystone 100 giữ giới hạn, Refresh khoá 33, Mystic 2',
                    b.limit_vars['skystone_budget'].get() == '100' and b.limit_vars['max_refreshes'].get() == '33'
                    and str(b.limit_entries['max_refreshes'].cget('state')) == 'disabled'
                    and b.limit_vars['max_mystic'].get() == '2',
                    f'{b.limit_vars["skystone_budget"].get()} / {b.limit_vars["max_refreshes"].get()} / '
                    f'{b.limit_vars["max_mystic"].get()}'))
    b.root.destroy()
    return report(results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
