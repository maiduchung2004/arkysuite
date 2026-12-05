"""Ô giới hạn trên giao diện: Refresh tối đa (kèm số Skystone tương ứng), Mua tối đa cạnh từng món, chữ mờ "không giới
hạn" khi ô trống, lưu / mở lại, đọc settings.json cũ chỉ có Skystone tối đa."""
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


def hint_shown(a, key):
    hint = next(h for h in a._hints if h.entry is a.limit_entries[key])
    return bool(hint.hint.place_info()), str(hint.hint.cget('style'))


def run():
    path = os.path.join(ui_data(), 'settings.json')
    with open(path, 'w', encoding='utf-8') as f:
        json.dump({'limits': {}}, f)
    a = new_app(path)
    v, e = a.limit_vars, a.limit_entries
    results = []

    # 05/12: 4 ô (Refresh tối đa + Mua tối đa của 3 món); bỏ ô Skystone tối đa
    results.append(('4 ô giới hạn', list(v) == ['max_covenant', 'max_mystic', 'max_friendship', 'max_refreshes'],
                    str(list(v))))
    results.append(('ô trống -> chữ mờ "không giới hạn"', hint_shown(a, 'max_refreshes') == (True, 'Hint.TLabel')
                    and all(hint_shown(a, k)[0] for k in v), str(hint_shown(a, 'max_refreshes'))))
    v['max_refreshes'].set('333')
    a.root.update()
    results.append(('điền Refresh 333 -> "= 999 Skystone", chữ mờ ẩn',
                    a.sky_equiv.cget('text') == app.t('sky_equiv', n=999) and not hint_shown(a, 'max_refreshes')[0],
                    repr(a.sky_equiv.cget('text'))))
    v['max_refreshes'].set('')
    results.append(('xoá Refresh -> hết số Skystone, chữ mờ hiện lại',
                    a.sky_equiv.cget('text') == '' and hint_shown(a, 'max_refreshes')[0], repr(a.sky_equiv.cget('text'))))
    a.lock_settings(True)
    results.append(('bot đang chạy -> ô khoá, chữ mờ theo nền ô khoá',
                    str(e['max_mystic'].cget('state')) == 'disabled'
                    and hint_shown(a, 'max_mystic') == (True, 'HintOff.TLabel'), str(hint_shown(a, 'max_mystic'))))
    a.lock_settings(False)
    results.append(('bot xong -> ô mở, chữ mờ thường',
                    str(e['max_mystic'].cget('state')) == 'normal'
                    and hint_shown(a, 'max_mystic') == (True, 'Hint.TLabel'), str(hint_shown(a, 'max_mystic'))))

    # gõ / dán: ô số chỉ nhận chữ số + dấu ngăn cách; chữ khác bị chặn
    for key, text, want in (('max_covenant', 'abc', ''), ('max_covenant', '12a', ''), ('max_covenant', '-5', ''),
                            ('max_covenant', '1,000', '1,000'), ('max_mystic', '5M', ''), ('max_mystic', '30', '30')):
        v[key].set('')
        e[key].insert(0, text)
        results.append((f'gõ {text!r} vào {key} -> {want!r}', v[key].get() == want, repr(v[key].get())))
    v['max_covenant'].set('')
    v['max_mystic'].set('2')
    v['max_refreshes'].set('50')

    shown = []
    app.messagebox.showinfo = lambda title, msg, **kw: shown.append((title, msg))
    a.show_limits_help()
    results.append(('nút ? -> hộp giải thích',
                    shown == [(app.t('title_limits_help'), app.t('msg_limits_help'))], str(shown)[:80]))
    shown.clear()
    a.show_tap_help()
    results.append(('nút i ở mục Nâng cao -> giải thích nhịp / vị trí click ngẫu nhiên',
                    shown == [(app.t('title_tap_help'), app.t('msg_tap_help'))], str(shown)[:80]))

    a.save_settings()
    saved = json.load(open(path, encoding='utf-8'))
    results.append(('lưu: số nguyên, không còn ô giữ giới hạn',
                    saved['limits'] == {'max_covenant': 0, 'max_mystic': 2, 'max_friendship': 0, 'max_refreshes': 50}
                    and 'limit_master' not in saved, str(saved['limits'])))
    a.root.destroy()

    b = new_app(path)
    results.append(('mở lại: Refresh 50, Mystic 2',
                    b.limit_vars['max_refreshes'].get() == '50' and b.limit_vars['max_mystic'].get() == '2'
                    and b.sky_equiv.cget('text') == app.t('sky_equiv', n=150),
                    f'{b.limit_vars["max_refreshes"].get()} / {b.limit_vars["max_mystic"].get()}'))
    b.root.destroy()

    # settings.json cũ chỉ đặt Skystone tối đa 100 -> Refresh tối đa 33 (= 99 Skystone, không vượt 100)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump({'limits': {'skystone_budget': 100, 'max_refreshes': 0}, 'limit_master': 'skystone_budget'}, f)
    c = new_app(path)
    results.append(('settings cũ: Skystone 100 -> Refresh 33',
                    c.limit_vars['max_refreshes'].get() == '33', repr(c.limit_vars['max_refreshes'].get())))
    c.root.destroy()
    return report(results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
