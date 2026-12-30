import json
import os
import sys
import types
from unittest import mock

import _common
from _common import SOUNDS, report
import arb  # noqa: E402
from i18n import STRINGS, t  # noqa: E402
from fakes import look_checks  # noqa: E402
from ui_style import COL_GAP, PALETTES  # noqa: E402

app = _common.setup_app()


def open_app():
    return _common.open_app({'sound': True, 'theme': 'light', 'language': 'en'})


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


def show_run(a):
    bot = types.SimpleNamespace(cfg=a.cfg, waiting=False, waiting_reason='', pause_requested=False, paused=False,
                                runs_done=2, leif_used=0, result=None, elapsed=lambda: 30.0)
    saved, a.bot, a.state = a.bot, bot, 'running'
    try:
        a.render()
    finally:
        a.bot, a.state = saved, 'idle'
        a.render()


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
        def walk(w):
            for k in w.winfo_children():
                yield k
                yield from walk(k)
        combos = [w for w in walk(a.advanced.body) if w.winfo_class() == 'TCombobox']
        edge = right(a.timeout_entry)
        got = right(a.hotkey_btn), edge
        results.append((f'[{lang}] mép phải nút Phím tắt dừng thẳng ô số phía trên', got[0] == got[1], str(got)))
        results.append((f'[{lang}] Nâng cao không còn ô Ngôn ngữ hay Cỡ game (ô Ngôn ngữ ở thanh trên)',
                        not combos and not hasattr(a, 'size_box') and not hasattr(a, 'on_size_selected')
                        and 'size_label' not in STRINGS and not hasattr(a.cfg, 'window_size')
                        and a.lang_box.winfo_ismapped() and a.lang_box.master is not a.advanced.body,
                        f'combos={len(combos)}'))
        adv = a.advanced
        opt_head = a.options_help_btn.master
        opt_body = opt_head.master.winfo_children()[1]
        shown = []
        offset_row = next(w for w in opt_body.winfo_children() if w.winfo_class() == 'TCheckbutton'
                          and w.cget('text') == t('opt_tap_offset'))
        was = adv.opened
        with mock.patch.object(app, 'show_help', lambda widget, colors, *words: shown.append(words[:2])):
            a.options_help_btn.invoke()
            a.root.update()
        results.append((f'[{lang}] ⓘ ngay sau tiêu đề Tuỳ chọn, Nâng cao không còn ⓘ, bấm ⓘ không gập / mở',
                        a.options_help_btn is not None and not hasattr(adv, 'info')
                        and len(opt_head.pack_slaves()) >= 2 and opt_head.pack_slaves()[1] is a.options_help_btn
                        and offset_row.master is opt_body and adv.opened == was
                        and shown == [(t('sec_options'), t('msg_options_help'))],
                        f'opened={adv.opened} shown={[s[0] for s in shown]}'))
        name = {'vi': 'Tự mở lại game khi thu nhỏ hoặc bị che', 'en': 'Restore game when minimized or covered'}[lang]
        switches = []
        stack = [a.advanced.body]
        while stack:
            parent = stack.pop()
            for w in parent.winfo_children():
                if not w.winfo_manager():
                    continue
                if w.winfo_class() == 'TCheckbutton':
                    switches.append(w.cget('text') + ('' if str(w.cget('style')) in ('', 'TCheckbutton') else ' (công tắc)'))
                else:
                    stack.append(w)
        results.append((f'[{lang}] ô tích {name!r} trong Nâng cao, mặc định tắt',
                        name in switches and a.cfg.auto_restore is False, ' | '.join(switches)))
        hotkey_row = a.hotkey_btn.master
        hotkey_label = next(w for w in hotkey_row.winfo_children() if w.winfo_class() == 'TLabel')
        fits = (right(hotkey_label) <= a.hotkey_btn.winfo_rootx() and hotkey_row.winfo_reqwidth() <= hotkey_row.winfo_width()
                and hotkey_label.winfo_rootx() == hotkey_row.winfo_rootx())
        results.append((f'[{lang}] chữ nằm trái, vừa hàng, không chồng lên nút ({hotkey_label.cget("text")})', fits,
                        f'req={hotkey_row.winfo_reqwidth()} w={hotkey_row.winfo_width()}'))
        prev_source = a.source_var.get()
        a.source_var.set('emulator')
        a.emu.show_source()
        a.root.update()
        adb_w, hotkey_w = a.emu.adb_entry.winfo_width(), a.hotkey_btn.winfo_width()
        a.source_var.set(prev_source)
        a.emu.show_source()
        a.root.update()
        results.append((f'[{lang}] Giả lập: nút Phím tắt dừng cùng bề rộng ô Địa chỉ ADB',
                        adb_w > 0 and adb_w == hotkey_w, f'adb={adb_w} hotkey={hotkey_w}'))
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
    with open(arb.HISTORY, 'w', encoding='utf-8', newline='') as f:
        f.write('started,minutes,battles,target,leif,outcome,result\n2026-12-09 10:00:00,3.0,2,2,0,done,ok\n')
    a.load_history()
    a.root.update()
    order = tab.pack_slaves()
    results.append(('có lần chạy: dải tổng hiện lại ngay trên bảng (trước thanh cuộn), chữ mờ ẩn',
                    a.history_totals in order and order.index(a.history_totals) < order.index(scroll)
                    and not empty.winfo_manager() and a.history_totals.cget('text') != '',
                    f'{[str(w).rsplit(".", 1)[-1] for w in order]} empty={empty.winfo_manager() or "ẩn"}'))
    os.remove(arb.HISTORY)
    a.load_history()
    a.root.update()
    results.append(('xoá hết lịch sử: dải tổng ẩn lại, chữ mờ hiện lại',
                    not a.history_totals.winfo_manager() and empty.winfo_manager() == 'place', ''))
    # Delete, Delete all (cancel + confirm), Undo, external edit, and running lock
    with open(arb.HISTORY, 'w', encoding='utf-8', newline='') as f:
        f.write('started,minutes,battles,target,leif,outcome,result,mode\n'
                '2026-12-09 10:00:00,3.0,2,2,0,done,r1,repeat\n'
                '2026-12-09 11:00:00,4.0,3,3,0,done,r2,repeat\n'
                '2026-12-09 12:00:00,5.0,4,4,0,done,r3,repeat\n')
    a.load_history()
    a.root.update()
    ids = a.history.get_children()
    a.history.selection_set(ids[:2])
    a.on_history_select()
    a.root.update()
    multi_ok = (a.hist_report_btn.instate(['disabled'])
                and not a.hist_delete_btn.instate(['disabled'])
                and not a.hist_delete_all_btn.instate(['disabled']))
    results.append(('chọn 2 dòng: Báo lỗi tắt, Xoá và Xoá tất cả bật', multi_ok, ''))
    a.hist_delete_btn.invoke()
    a.root.update()
    del_ok = len(a.history.get_children()) == 1 and bool(a.undo_btn.winfo_manager())
    results.append(('bấm Xoá: còn 1 dòng và hiện Hoàn tác', del_ok, str(len(a.history.get_children()))))
    a.undo_btn.invoke()
    a.root.update()
    undo_ok = len(a.history.get_children()) == 3 and len(a.history.selection()) == 2
    results.append(('bấm Hoàn tác: khôi phục đủ 3 dòng và chọn lại 2 dòng', undo_ok, str(len(a.history.get_children()))))
    a.ask_delete_all = lambda: False
    a.hist_delete_all_btn.invoke()
    a.root.update()
    results.append(('Xoá tất cả bấm Huỷ: giữ nguyên 3 dòng', len(a.history.get_children()) == 3, ''))
    a.ask_delete_all = lambda: True
    a.hist_delete_all_btn.invoke()
    a.root.update()
    results.append(('Xoá tất cả xác nhận: bảng trống và hiện Hoàn tác',
                    len(a.history.get_children()) == 0 and bool(a.undo_btn.winfo_manager()), ''))
    a.undo_btn.invoke()
    a.root.update()
    a.state = 'running'
    a.show_history_reason()
    busy_ok = a.hist_delete_btn.instate(['disabled']) and a.hist_delete_all_btn.instate(['disabled'])
    a.state = 'idle'
    a.show_history_reason()
    results.append(('đang chạy: khoá nút Xoá và Xoá tất cả', busy_ok, ''))
    os.remove(arb.HISTORY)
    a.load_history()
    a.root.update()
    return results


def leif_checks():
    results = [('Settings() mặc định: Leif tối đa 1, số trận 10', (arb.Settings().max_leif, arb.Settings().runs) == (1, 10),
                f'{arb.Settings().max_leif} {arb.Settings().runs}')]
    for saved, want in (({'max_leif': 0}, 0), ({}, 1), ({'max_leif': 5}, 5)):
        with open(_common.SETTINGS, 'w', encoding='utf-8') as f:
            json.dump(saved, f)
        got = arb.Settings.load().max_leif
        results.append((f'settings.json {saved or "không có max_leif"} -> max_leif {want}', got == want, str(got)))
    for lang, label, box in (('vi', 'Leif tối đa', 'Mua năng lượng bằng Leif'), ('en', 'Max Leif', 'Buy Energy with Leif')):
        a = _common.open_app({'language': lang, 'max_leif': 0, 'buy_energy_with_leif': False})
        try:
            check = next(w for w, key, _ in a._texts if key == 'opt_buy_energy')
            row = check.master
            info = [w for w in row.winfo_children() if str(w.cget('style')) == 'Info.TButton']
            results.append((f'[{lang}] ô tích {box!r} (không phải công tắc), không có nút ⓘ cùng hàng',
                            check.cget('text') == box and str(check.cget('style')) == 'TCheckbutton' and not check.cget('image') and not info,
                            f"{check.cget('text')} {check.cget('style')} ⓘ={len(info)}"))
            for section, message in (('sec_modes', 'msg_modes_help'), ('sec_limits', 'msg_limits_help')):
                title = next(w for w, key, _ in a._texts if key == section)
                slaves = title.master.pack_slaves()
                shown = []
                with mock.patch.object(app, 'show_help', lambda widget, colors, *words: shown.append(words[:2])):
                    if len(slaves) == 2 and str(slaves[1].cget('style')) == 'Info.TButton':
                        slaves[1].invoke()
                results.append((f'[{lang}] ⓘ ngay sau tiêu đề {title.cget("text")}, bấm ra đúng giải thích',
                                slaves[0] is title and shown == [(t(section), t(message))],
                                f'{len(slaves)} {[s[0] for s in shown]}'))
            a.state = 'running'
            a.show_tracker()
            pictures = [str(w.cget('image')) for w in (a.leif_label, a.card_values['leif'], a.tr_leif)]
            a.hide_tracker()
            a.state = 'idle'
            results.append((f'[{lang}] Leif follows the limit label and appears in the tile and tracker',
                            all(pictures) and str(a.leif_label.cget('compound')) == 'right', str(pictures)))
            hint = next(h for h in a._hints if h.entry is a.leif_entry)
            off = (a.leif_label.cget('text'), a.leif_entry.instate(['disabled']), a.leif_label.instate(['disabled']),
                   a.leif_var.get(), bool(hint.hint.place_info()))
            results.append((f'[{lang}] ô tích tắt: hàng {label!r} khoá (chữ + ô), max_leif 0 -> ô trống, không hiện "vô hạn"',
                            off == (label, True, True, '', False), str(off)))
            a.buy_var.set(True)
            a.root.update()
            on = (a.leif_entry.instate(['!disabled']) and a.leif_label.instate(['!disabled'])
                  and bool(hint.hint.place_info()) and hint.hint.cget('text') == t('ph_no_limit'))
            ok = a.save_settings()
            results.append((f'[{lang}] bật ô tích: hàng mở, ô trống hiện "vô hạn" và lưu thành 0 (không giới hạn)',
                            on and ok and a.cfg.max_leif == 0 and a.cfg.buy_energy_with_leif, f'{on} {ok} {a.cfg.max_leif}'))
            for value, expected, expected_tip in [
                ('1', '80', t('stamina_equiv', n='80')),
                ('25', '2,000', t('stamina_equiv', n='2,000')),
                ('12500', '1M', t('stamina_equiv', n='1,000,000')),
                ('999999', '≈80M', t('stamina_equiv', n='79,999,920')),
                ('12500000', '1B', t('stamina_equiv', n='1,000,000,000')),
                ('99999999', '≈8B', t('stamina_equiv', n='7,999,999,920')),
                ('', '', ''),
            ]:
                a.leif_var.set(value)
                shown = a.stamina.cget('text') if a.stamina.grid_info() else ''
                results.append((f'[{lang}] {value!r} Leif -> {expected!r} Stamina',
                                shown == expected and a.stamina_tip.text == expected_tip
                                and bool(a.stamina.cget('image')),
                                f'{shown!r} tip={a.stamina_tip.text!r}'))
            a.leif_var.set('3')
            results.append((f'[{lang}] gõ 3 -> lưu 3', a.save_settings() and a.cfg.max_leif == 3, str(a.cfg.max_leif)))
        finally:
            a.root.destroy()
    return results


def waiting_checks(a):
    results = []
    bot = types.SimpleNamespace(cfg=a.cfg, waiting=True, waiting_reason='', pause_requested=False, paused=False,
                                runs_done=2, leif_used=0, result=None, elapsed=lambda: 30.0)
    saved, a.bot, a.state = a.bot, bot, 'running'
    try:
        for reason, want in (('', 'The game is minimized.'), ('story_team', 'Arrange your team and press Start Quest.')):
            bot.waiting_reason = reason
            a.render()
            got = a.status_label.cget('text'), a.progress_label.cget('text')
            results.append((f'chờ ({reason or "game thu nhỏ"}): nhãn "● Waiting", lý do ở dòng tiến độ',
                            got == ('● Waiting', want), str(got)))
    finally:
        a.bot, a.state = saved, 'idle'
        a.render()
    got = a.status_label.cget('text'), a.progress_label.cget('text')
    results.append(('chưa chạy: nhãn "● Not started", dòng tiến độ để trống',
                    got == ('● Not started', ''), str(got)))
    return results


def emulator_ui_checks():
    """The wrapping status line (shared/emu_source.py) must not request its own width, or root.update() may never
    return."""
    results = []
    a = _common.open_app({'language': 'en', 'source': 'emulator'}, scaling=2.0)
    try:
        import time
        end = time.time() + 5
        while a.emu.searching and time.time() < end:
            a.root.update()
            time.sleep(0.02)
        a.set_language('vi')
        a.root.update()
        text = a.emu.win_label.cget('text')
        results.append(('150 %, Giả lập, đổi en -> vi: không đứng giao diện, dòng Game đổi chữ',
                        a.emu.win_label.cget('width') == 1 and text.startswith('● ') and 'giả lập' in text.lower(),
                        text))
        box = a.emu.device_box
        box.configure(state='normal')
        for lang in ('vi', 'en'):
            a.set_language(lang)
            cut = []
            for name in ('BlueStacks · emulator-5554', 'BlueStacks · 127.0.0.1:5555', 'MuMu · 127.0.0.1:16384',
                         t('emu_choice_offline', name='BlueStacks')):
                box.set(name)
                box.xview_moveto(0)
                a.root.update()
                if box.xview() != (0.0, 1.0):
                    cut.append(name)
            results.append((f'[{lang}] ô chọn giả lập hiện đủ tên máy, không cụt', not cut and box.winfo_ismapped(),
                            f'rộng {box.winfo_width()}, cụt {cut}'))
        titles = []
        real = app.hub_link.single_instance
        app.hub_link.single_instance = lambda name, t, **kw: titles.extend(t) or 1
        try:
            app.single_instance()
        finally:
            app.hub_link.single_instance = real
        shown = []
        for lang in ('vi', 'en'):
            a.set_language(lang)
            for source in ('emulator', 'steam'):
                a.source_var.set(source)
                a.show_title()
                shown.append(a.root.title())
        results.append(('mở lần hai: nhận ra cửa sổ chính với mọi tiêu đề (Steam / Giả lập, vi / en) và thanh theo dõi',
                        all(s in titles for s in shown) and app.APP_TITLE in titles, f'{shown} / {titles}'))
    finally:
        for job in a.root.tk.call('after', 'info'):
            a.root.after_cancel(job)
        a.root.tk.call('tk', 'scaling', 96 / 72)
        a.root.destroy()
    return results


def resize_checks(a):
    results = []

    class Win:
        def __init__(self, cw, ch):
            self.size, self.calls = (cw, ch), []

        def minimized(self):
            return False

        def client_size(self):
            return self.size

        def set_client_size(self, w, h, shrink=False):
            self.calls.append((w, h, shrink))
            self.size = (w, h)

    class FakeEmu:
        def __init__(self, win):
            self.window = win

        def find_window(self):
            return True

    real_emu = a.emu
    try:
        for size, want in (((800, 600), (960, 540, True)), ((1500, 900), (1488, 837, True)), ((1280, 720), None)):
            win = Win(*size)
            a.emu = FakeEmu(win)
            ok = a.ensure_game_size()
            results.append((f'cửa sổ game {size[0]}x{size[1]} -> set_client_size{want if want else " không gọi"}',
                            ok is True and win.calls == ([want] if want else []), f'{win.calls}'))
    finally:
        a.emu = real_emu
    with open(_common.SETTINGS, 'w', encoding='utf-8') as f:
        json.dump({'window_size': [1280, 720], 'runs': 7}, f)
    results.append(('settings.json cũ có window_size -> nạp bình thường, trường bị bỏ qua',
                    arb.Settings.load().runs == 7, ''))
    return results


def main():
    results = emulator_ui_checks()
    results += leif_checks()
    a = open_app()
    try:
        results += look_checks(a, a.skin.px(COL_GAP), lambda: show_run(a))
        results += waiting_checks(a)
        results += sound_checks(a)
        results += tab_checks(a)
        results += advanced_checks(a, 'en')
        en_hint = a.log_box.get('1.0', 'end').strip()
        a.set_language('vi')
        a.root.update()
        vi_hint = a.log_box.get('1.0', 'end').strip()
        results.append(('đổi ngôn ngữ -> câu hướng dẫn đầu tiên trong Log đổi theo',
                        'strong enough' in en_hint and 'đủ mạnh' in vi_hint and en_hint != vi_hint,
                        f'{en_hint[:35]} -> {vi_hint[:35]}'))
        a.runs_var.set('')
        ok_unlim = a.save_settings()
        results.append(('ô số trận để trống -> lưu thành 0 (chạy vô hạn)',
                        ok_unlim and a.cfg.runs == 0, f'ok={ok_unlim} runs={a.cfg.runs}'))
        results += advanced_checks(a, 'vi')
        results += history_checks(a)
        results += resize_checks(a)
    finally:
        a.root.destroy()
    return report(results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
