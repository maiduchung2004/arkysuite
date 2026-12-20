"""Đợt chỉnh giao diện + âm báo (09/12): âm khi chạy xong (người dùng tự dừng: im lặng; xong: âm xong; lỗi: âm lỗi),
vạch chia hai cột là khung phẳng 1 px, tab đang chọn / không chọn cùng lề (chữ không nhảy), hàng Cỡ game và Ngôn ngữ
trong mục Nâng cao thẳng mép phải với các ô số, tab Lịch sử trống không có dải trống mà có chữ mờ giữa bảng. Phím tắt giả
(không đăng ký phím thật), âm báo giả, dữ liệu tạm, không đụng tới game."""
import json
import os
import sys
import tkinter as tk
from unittest import mock

import _common      # trước app / arb: dữ liệu tạm, không tìm game, phím tắt / âm báo giả
from _common import SOUNDS, report
import arb  # noqa: E402
from i18n import STRINGS, t  # noqa: E402
from ui_style import BTN_GAP, PALETTES, mix  # noqa: E402

app = _common.setup_app()


def open_app():
    return _common.open_app({'sound': True, 'theme': 'light', 'language': 'en'})     # âm báo bật, nền sáng, tiếng Anh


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


def divider_checks(a):
    results = []
    d = getattr(a, 'divider', None)
    if not isinstance(d, tk.Frame):
        return [('vạch chia hai cột là tk.Frame (self.divider)', False, repr(d))]
    info = d.grid_info()
    pad = a.skin.px(app.DIVIDER_GAP)
    results.append((f'vạch chia: rộng 1 px, không viền, cột 1, padx {pad}',
                    (d.cget('width'), d.cget('bd'), d.cget('highlightthickness'), int(info['column']),
                     str(info['padx'])) == (1, 0, 0, 1, str(pad)) and d.winfo_width() == 1,
                    f"{d.cget('width')} {d.cget('bd')} {d.cget('highlightthickness')} col={info['column']} "
                    f"padx={info['padx']} w={d.winfo_width()}"))
    for _ in range(2):
        c = PALETTES[a.cfg.theme]
        want = mix(c['bg'], c['border'], 0.5)
        results.append((f'vạch chia nền {a.cfg.theme}: mix(bg, border, 0.5)', d.cget('bg') == want,
                        f"{d.cget('bg')} / {want}"))
        a.toggle_theme()
        a.root.update()
    return results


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
        # 20/12: bỏ hẳn hàng Cỡ game (cỡ tự đổi khi bấm Bắt đầu): Nâng cao không còn ô chọn cỡ, hàng Ngôn ngữ vẫn thẳng ô số
        def walk(w):
            for k in w.winfo_children():
                yield k
                yield from walk(k)
        combos = [w for w in walk(a.advanced.body) if w.winfo_class() == 'TCombobox']
        lang_row = a.lang_box.master
        lang_label = next(w for w in lang_row.winfo_children() if w.winfo_class() == 'TLabel')
        edge = right(a.timeout_entry)
        got = right(a.lang_box), edge
        results.append((f'[{lang}] mép phải ô Ngôn ngữ thẳng ô số phía trên', got[0] == got[1], str(got)))
        results.append((f'[{lang}] Nâng cao không còn ô chọn Cỡ game (chỉ còn ô Ngôn ngữ)',
                        combos == [a.lang_box] and not hasattr(a, 'size_box') and not hasattr(a, 'on_size_selected')
                        and 'size_label' not in STRINGS and not hasattr(a.cfg, 'window_size'),
                        f'combos={len(combos)}'))
        # 20/12: ⓘ của hai tuỳ chọn bấm ngẫu nhiên nằm ngay sau tiêu đề Nâng cao, không còn ở dòng "Vị trí bấm ngẫu nhiên"
        adv = a.advanced
        shown = []
        offset_row = next(w for w in adv.body.winfo_children() if w.winfo_class() == 'TCheckbutton'
                          and w.cget('text') == t('opt_tap_offset'))
        was = adv.opened
        with mock.patch('tkinter.messagebox.showinfo', lambda *args, **kw: shown.append(args)):
            adv.info.invoke()
            a.root.update()
        results.append((f'[{lang}] ⓘ ngay sau tiêu đề Nâng cao, ô tuỳ chọn không còn ⓘ, bấm ⓘ không gập / mở',
                        adv.info is not None and adv.info.master is adv.head
                        and adv.head.pack_slaves()[:3] == [adv.arrow, adv.label, adv.info]
                        and offset_row.master is adv.body and adv.opened == was
                        and shown == [(t('title_tap_help'), t('msg_tap_help'))],
                        f'opened={adv.opened} shown={[s[0] for s in shown]}'))
        # 09/12: "Tự mở lại game khi bị thu nhỏ" trong Nâng cao, mặc định tắt (tool chờ như trước). 17/12: là ô tích
        # (chỉ có tác dụng khi bấm Bắt đầu, UX.md §1), không phải công tắc
        name = {'vi': 'Tự mở lại game khi bị thu nhỏ', 'en': 'Restore the game when minimized'}[lang]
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
        fits = (right(lang_label) <= a.lang_box.winfo_rootx() and lang_row.winfo_reqwidth() <= lang_row.winfo_width()
                and lang_label.winfo_rootx() == lang_row.winfo_rootx())
        results.append((f'[{lang}] chữ nằm trái, vừa hàng, không chồng lên ô ({lang_label.cget("text")})', fits,
                        f'req={lang_row.winfo_reqwidth()} w={lang_row.winfo_width()}'))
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
    return results


def leif_checks():
    """17/12 (như bản Android): ô tích "Mua năng lượng bằng Leif" + ⓘ, dưới là hàng "Leif tối đa" chỉ mở khi ô tích bật;
    mặc định 1 cho người cài mới, người đã lưu giữ đúng số đã lưu (kể cả 0 = không giới hạn, ô trống "vô hạn")."""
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
            results.append((f'[{lang}] ô tích {box!r} (không phải công tắc), nút ⓘ cùng hàng',
                            check.cget('text') == box and str(check.cget('style')) == 'TCheckbutton' and len(info) == 1,
                            f"{check.cget('text')} {check.cget('style')} ⓘ={len(info)}"))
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
            a.leif_var.set('3')
            results.append((f'[{lang}] gõ 3 -> lưu 3', a.save_settings() and a.cfg.max_leif == 3, str(a.cfg.max_leif)))
        finally:
            a.root.destroy()
    return results


def waiting_checks(a):
    """Nhãn trạng thái 1-2 chữ ("Đang chờ"); lý do (game thu nhỏ, xếp đội Story Team) hiện ở dòng dưới thanh tiến độ."""
    import types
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
    """150 %, Giả lập chưa kết nối, đổi en -> vi: dòng trạng thái (tự xuống dòng theo bề rộng, shared/emu_source.py)
    không được tự đòi bề rộng, nếu không root.update() có thể không bao giờ xong (đã gặp ở Idle Forge). Mở lại lần nữa
    (single_instance) phải nhận ra cửa sổ chính với mọi tiêu đề có nguồn ("... - Steam" / "... - Giả lập")."""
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
        for job in a.root.tk.call('after', 'info'):     # việc hẹn giờ còn chờ không chạy sau khi đóng cửa sổ
            a.root.after_cancel(job)
        a.root.tk.call('tk', 'scaling', 96 / 72)        # tỉ lệ Tk chung cả tiến trình: các kiểm tra sau chạy ở 100 %
        a.root.destroy()
    return results


def resize_checks(a):
    """20/12: không còn ô Cỡ game; ensure_game_size() tự đổi cửa sổ game không 16:9 / hẹp hơn 960 về cỡ 16:9 do auto_size chọn."""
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
    # settings.json cũ còn trường window_size vẫn nạp được (trường bị bỏ qua)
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
        results += waiting_checks(a)
        results += sound_checks(a)
        results += divider_checks(a)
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
