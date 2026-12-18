"""4 nút góc trên bên phải (IconBar) sau mỗi lần bấm âm báo / ghim / màu nền: chữ chú thích nói việc nút sẽ làm khi bấm
lúc đó; nút đang bật tô cả nút màu nhấn (On.Icon.TButton), đang tắt là nút thường (Icon.TButton); chưa ghim thì biểu
tượng là đinh ghim gạch chéo. Nhóm nút liên kết khi tool truyền report= (một nút Báo lỗi mở menu Báo lỗi… / Góp ý…:
link_checks). Phím tắt giả (không đăng ký phím thật), dữ liệu tạm, không đụng tới game."""
import sys
import tkinter as tk

import _common      # trước app / arb: dữ liệu tạm, không tìm game, phím tắt / âm báo giả
from _common import report
from ui_style import BTN_GAP, LINK_GAP, IconBar  # noqa: E402

ON, OFF = 'On.Icon.TButton', 'Icon.TButton'
# tên ảnh = skin_icon_<biểu tượng><màu>: chưa ghim = 'pin_off' (gạch chéo) + '_off' (xám). 'icon_pin_off' là tên bản cũ
# hiện khi chưa ghim (đinh ghim không gạch chéo); nay không nút nào dùng tên này
PIN_OFF = 'icon_pin_off_off'


def open_app():
    # lúc mở: âm báo bật, chưa ghim, nền sáng, tiếng Anh
    return _common.open_app({'sound': True, 'pin_game': False, 'theme': 'light', 'language': 'en'})


def click(a, key):
    a.bar.buttons[key].invoke()
    a.root.update()


def gap(button):
    """Khoảng cách bên trái của nút trong thanh (pack -padx; Tk trả về số, chuỗi '14 0' hoặc tuple)."""
    pad = button.pack_info()['padx']
    return int(str(pad[0] if isinstance(pad, tuple) else pad).split()[0])


def open_menu(button):
    """Bấm nút, lấy menu nó mở ra. tk_popup thật chạy vòng lặp riêng tới khi menu đóng (treo bài test): thay tạm bằng hàm
    chỉ ghi lại menu."""
    menus, real = [], tk.Menu.tk_popup
    tk.Menu.tk_popup = lambda menu, x, y, entry='': menus.append(menu)
    try:
        button.invoke()
    finally:
        tk.Menu.tk_popup = real
    return menus[-1] if menus else None


def menu_labels(menu):
    return [menu.entrycget(i, 'label') for i in range(menu.index('end') + 1)] if menu else []


def link_checks(a):
    """IconBar(report=) (12/12, gộp như bản Android): một nút Báo lỗi (con bọ) nằm giữa GitHub và Ủng hộ, không còn nút Góp ý
    riêng; chú thích EN / VI khi rê chuột; bấm mở menu Báo lỗi… / Góp ý… (EN / VI), mục đầu gọi report('bug'), mục sau
    report('idea'); không có report= thì thanh như cũ; show_links() ẩn / hiện cả nhóm liên kết, giữ thứ tự và khoảng cách.
    Hai thanh dựng riêng bằng Skin thật của tool trong một cửa sổ gần như trong suốt (không dựa vào thanh của app.py); không
    bấm GitHub / Ủng hộ (mở trình duyệt / menu)."""
    results, calls, lang = [], [], ['en']
    top = tk.Toplevel(a.root)
    top.attributes('-alpha', 0.01)
    commands, tips = {k: (lambda: None) for k in IconBar.ORDER}, dict.fromkeys(IconBar.ORDER, '')
    try:
        bar = IconBar(top, a.skin, commands, tips, lang=lambda: lang[0], report=calls.append)
        old = IconBar(top, a.skin, commands, tips, lang=lambda: lang[0])
        bar.frame.pack()
        old.frame.pack()
        a.root.update()
        btn, link = a.skin.px(BTN_GAP), a.skin.px(LINK_GAP)

        def layout(b):
            """(khoá các nút đang hiện theo thứ tự trái sang phải, khoảng cách bên trái từng nút)."""
            keys = [next(k for k, w in b.buttons.items() if w is shown) for shown in b.frame.pack_slaves()]
            return keys, [gap(b.buttons[k]) for k in keys]

        def tip(key):
            """Chữ chú thích sau khi rê chuột vào nút (rời chuột ngay: không mở cửa sổ chú thích)."""
            bar.buttons[key].event_generate('<Enter>')
            text = bar.link_tips[key].text
            bar.buttons[key].event_generate('<Leave>')
            return text

        want = (list(IconBar.ORDER) + ['github', 'report', 'sponsor'], [0, btn, btn, btn, link, btn, btn])
        got = layout(bar)
        results.append(('thanh có report=: GitHub, Báo lỗi, Ủng hộ theo thứ tự đó sau 4 nút, cách 16 rồi 8, không còn nút Góp ý',
                        got == want and bar.links == ['github', 'report', 'sponsor'] and 'feedback' not in bar.buttons,
                        f'{got} | links {bar.links}'))
        image = str(bar.buttons['report'].cget('image')[0])
        results.append(('nút Báo lỗi vẽ con bọ, màu thường', image == 'skin_icon_bug', image))
        got = tip('report')
        results.append(('chú thích tiếng Anh khi rê chuột', got == 'Report a problem or send feedback', got))
        menu = open_menu(bar.buttons['report'])
        got = menu_labels(menu)
        results.append(('bấm Báo lỗi (tiếng Anh) -> menu Report a problem… / Send feedback…',
                        got == ['Report a problem…', 'Send feedback…'], str(got)))
        if menu:
            menu.invoke(0)
            menu.destroy()
        lang[0] = 'vi'
        got = tip('report')
        results.append(('chú thích tiếng Việt khi rê chuột', got == 'Báo lỗi hoặc góp ý', got))
        menu = open_menu(bar.buttons['report'])
        got = menu_labels(menu)
        results.append(('bấm Báo lỗi (tiếng Việt) -> menu Báo lỗi… / Góp ý…', got == ['Báo lỗi…', 'Góp ý…'], str(got)))
        if menu:
            menu.invoke(1)
            menu.destroy()
        results.append(('mục Báo lỗi… -> report("bug"), mục Góp ý… -> report("idea")', calls == ['bug', 'idea'], str(calls)))
        got = layout(old)
        results.append(('thanh không có report=: không có nút Báo lỗi, GitHub rồi Ủng hộ như cũ',
                        got == (list(IconBar.ORDER) + ['github', 'sponsor'], [0, btn, btn, btn, link, btn])
                        and not {'report', 'feedback'} & set(old.buttons), str(got)))
        bar.show_links(False)
        old.show_links(False)
        a.root.update()
        got = layout(bar)[0], layout(old)[0]
        results.append(('show_links(False): ẩn cả nhóm liên kết, 4 nút góc vẫn còn',
                        got == (list(IconBar.ORDER), list(IconBar.ORDER)), str(got)))
        bar.show_links(True)
        old.show_links(True)
        a.root.update()
        got = layout(bar)
        results.append(('show_links(True): hiện lại đúng thứ tự và khoảng cách', got == want and len(old.frame.pack_slaves()) == 6,
                        str(got)))
    except Exception as e:                          # bản cũ: IconBar chưa nhận report= / chưa có show_links
        results.append(('IconBar(report=)', False, repr(e)))
    finally:
        top.destroy()
    return results


def main():
    results = []
    a = open_app()

    def check(name, key, tip, style, image=''):
        """Chữ chú thích (đọc .text, không mở cửa sổ chú thích), kiểu nút, tên ảnh đang hiện (đuôi `image`)."""
        button = a.bar.buttons[key]
        got = a.bar.tips[key].text, button.cget('style'), str(button.cget('image')[0])
        results.append((name, got[:2] == (tip, style) and got[2].endswith(image), ' | '.join(got)))

    try:
        check('mở tool, âm báo đang bật -> chú thích tắt âm báo, cả nút tô màu nhấn', 'sound',
              'Turn off sound alerts (run ended, waiting for you)', ON, 'icon_bell_on')
        check('mở tool, chưa ghim -> chú thích ghim, nút thường, đinh ghim gạch chéo', 'pin',
              'Keep the game window on top', OFF, PIN_OFF)
        check('mở tool, nền sáng -> chú thích chuyển sang nền tối, nút thường', 'theme',
              'Switch to the dark theme', OFF)
        check('nút thanh theo dõi nhỏ (nút hành động) giữ chú thích cũ, nút thường', 'size',
              'Show the small bar (while running)', OFF)
        click(a, 'sound')
        check('bấm tắt âm báo -> chú thích bật âm báo, nút thường', 'sound', 'Turn on sound alerts (run ended, waiting for you)', OFF,
              'icon_bell_off_off')
        click(a, 'pin')
        check('bấm ghim -> chú thích bỏ ghim, cả nút tô màu nhấn, đinh ghim', 'pin',
              'Stop keeping the game window on top', ON, 'icon_pin_on')
        click(a, 'theme')
        check('bấm đổi sang nền tối -> chú thích chuyển sang nền sáng, nút thường', 'theme',
              'Switch to the light theme', OFF)

        a.set_language('vi')                # đang: âm báo tắt, đã ghim, nền tối
        a.root.update()
        check('tiếng Việt, âm báo đang tắt', 'sound', 'Bật âm báo (chạy xong, đang chờ bạn)', OFF)
        check('tiếng Việt, đang ghim', 'pin', 'Bỏ ghim cửa sổ game', ON)
        check('tiếng Việt, nền tối', 'theme', 'Chuyển sang nền sáng', OFF)
        for key in ('sound', 'pin', 'theme'):
            click(a, key)
        check('tiếng Việt, bấm bật lại âm báo', 'sound', 'Tắt âm báo (chạy xong, đang chờ bạn)', ON)
        check('tiếng Việt, bấm bỏ ghim -> đinh ghim gạch chéo', 'pin', 'Ghim cửa sổ game lên trên cùng', OFF, PIN_OFF)
        check('tiếng Việt, bấm về nền sáng', 'theme', 'Chuyển sang nền tối', OFF)
        results += link_checks(a)
    finally:
        a.root.destroy()
    return report(results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
