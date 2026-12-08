"""4 nút góc trên bên phải (IconBar) sau mỗi lần bấm âm báo / ghim / màu nền: chữ chú thích nói việc nút sẽ làm khi bấm
lúc đó; nút đang bật tô cả nút màu nhấn (On.Icon.TButton), đang tắt là nút thường (Icon.TButton); chưa ghim thì biểu
tượng là đinh ghim gạch chéo. Nhóm nút liên kết khi tool truyền report= (Báo lỗi, Góp ý: link_checks). Phím tắt giả (không
đăng ký phím thật), dữ liệu tạm, không đụng tới game."""
import json
import os
import shutil
import sys
import tempfile
import tkinter as tk

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import app  # noqa: E402
import rbsc  # noqa: E402
from ui_style import IconBar  # noqa: E402

sys.stdout.reconfigure(encoding='utf-8')      # in được tiếng Việt cả khi đầu ra bị chuyển sang tệp / ống (pipe)
TMP = tempfile.mkdtemp()
rbsc.SETTINGS, app.LOGS = os.path.join(TMP, 'settings.json'), os.path.join(TMP, 'logs')
rbsc.HISTORY = os.path.join(app.LOGS, 'history.csv')
rbsc.GameWindow.find = lambda self: False     # không bao giờ tìm cửa sổ game thật
app.Hotkey = lambda name, callback: None      # phím tắt giả: không đăng ký phím thật
app.play_sound = lambda ok: None              # bật lại âm báo: không phát tiếng thật
ON, OFF = 'On.Icon.TButton', 'Icon.TButton'
# tên ảnh = skin_icon_<biểu tượng><màu>: chưa ghim = 'pin_off' (gạch chéo) + '_off' (xám). 'icon_pin_off' là tên bản cũ
# hiện khi chưa ghim (đinh ghim không gạch chéo); nay không nút nào dùng tên này
PIN_OFF = 'icon_pin_off_off'


def open_app():
    with open(rbsc.SETTINGS, 'w', encoding='utf-8') as f:      # lúc mở: âm báo bật, chưa ghim, nền sáng, tiếng Anh
        json.dump({'sound': True, 'pin_game': False, 'theme': 'light', 'language': 'en'}, f)
    root = tk.Tk()
    root.attributes('-alpha', 0.01)
    a = app.App(root)
    root.update()
    return a


def click(a, key):
    a.bar.buttons[key].invoke()
    a.root.update()


def gap(button):
    """Khoảng cách bên trái của nút trong thanh (pack -padx; Tk trả về số, chuỗi '14 0' hoặc tuple)."""
    pad = button.pack_info()['padx']
    return int(str(pad[0] if isinstance(pad, tuple) else pad).split()[0])


def link_checks(a):
    """IconBar(report=) (08/12): nút Báo lỗi (con bọ) và Góp ý (bong bóng thoại) nằm giữa GitHub và Ủng hộ, cùng khoảng
    cách; chú thích EN / VI khi rê chuột; bấm gọi report('bug') / report('idea'); không có report= thì thanh như cũ;
    show_links() ẩn / hiện cả nhóm liên kết, giữ thứ tự và khoảng cách. Hai thanh dựng riêng bằng Skin thật của tool trong
    một cửa sổ gần như trong suốt (không dựa vào thanh của app.py); không bấm GitHub / Ủng hộ (mở trình duyệt / menu)."""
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
        px5, px14 = a.skin.px(5), a.skin.px(14)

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

        want = (list(IconBar.ORDER) + ['github', 'report', 'feedback', 'sponsor'], [0, px5, px5, px5, px14, px5, px5, px5])
        got = layout(bar)
        results.append(('thanh có report=: GitHub, Báo lỗi, Góp ý, Ủng hộ theo thứ tự đó sau 4 nút, cách 14 rồi 5',
                        got == want, str(got)))
        images = [str(bar.buttons[k].cget('image')[0]) for k in ('report', 'feedback')]
        results.append(('nút Báo lỗi vẽ con bọ, nút Góp ý vẽ bong bóng thoại, màu thường',
                        images == ['skin_icon_bug', 'skin_icon_comment'], ' | '.join(images)))
        got = tip('report'), tip('feedback')
        results.append(('chú thích tiếng Anh khi rê chuột', got == ('Report a problem', 'Send feedback'), ' | '.join(got)))
        lang[0] = 'vi'
        got = tip('report'), tip('feedback')
        results.append(('chú thích tiếng Việt khi rê chuột', got == ('Báo lỗi', 'Góp ý'), ' | '.join(got)))
        bar.buttons['report'].invoke()
        bar.buttons['feedback'].invoke()
        results.append(('bấm Báo lỗi -> report("bug"), bấm Góp ý -> report("idea")', calls == ['bug', 'idea'], str(calls)))
        got = layout(old)
        results.append(('thanh không có report=: không có 2 nút mới, GitHub rồi Ủng hộ như cũ',
                        got == (list(IconBar.ORDER) + ['github', 'sponsor'], [0, px5, px5, px5, px14, px5])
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
              'Turn off the sound when a run ends', ON, 'icon_bell_on')
        check('mở tool, chưa ghim -> chú thích ghim, nút thường, đinh ghim gạch chéo', 'pin',
              'Keep the game window on top', OFF, PIN_OFF)
        check('mở tool, nền sáng -> chú thích chuyển sang nền tối, nút thường', 'theme',
              'Switch to the dark theme', OFF)
        check('nút thanh theo dõi nhỏ (nút hành động) giữ chú thích cũ, nút thường', 'size',
              'Show the small bar (while running)', OFF)
        click(a, 'sound')
        check('bấm tắt âm báo -> chú thích bật âm báo, nút thường', 'sound', 'Turn on the sound when a run ends', OFF,
              'icon_bell_off_off')
        click(a, 'pin')
        check('bấm ghim -> chú thích bỏ ghim, cả nút tô màu nhấn, đinh ghim', 'pin',
              'Stop keeping the game window on top', ON, 'icon_pin_on')
        click(a, 'theme')
        check('bấm đổi sang nền tối -> chú thích chuyển sang nền sáng, nút thường', 'theme',
              'Switch to the light theme', OFF)

        a.set_language('vi')                # đang: âm báo tắt, đã ghim, nền tối
        a.root.update()
        check('tiếng Việt, âm báo đang tắt', 'sound', 'Bật âm báo khi chạy xong', OFF)
        check('tiếng Việt, đang ghim', 'pin', 'Bỏ ghim cửa sổ game', ON)
        check('tiếng Việt, nền tối', 'theme', 'Chuyển sang nền sáng', OFF)
        for key in ('sound', 'pin', 'theme'):
            click(a, key)
        check('tiếng Việt, bấm bật lại âm báo', 'sound', 'Tắt âm báo khi chạy xong', ON)
        check('tiếng Việt, bấm bỏ ghim -> đinh ghim gạch chéo', 'pin', 'Ghim cửa sổ game lên trên cùng', OFF, PIN_OFF)
        check('tiếng Việt, bấm về nền sáng', 'theme', 'Chuyển sang nền tối', OFF)
        results += link_checks(a)
    finally:
        a.root.destroy()
        shutil.rmtree(TMP, ignore_errors=True)
    for name, ok, detail in results:
        print(f'{"OK  " if ok else "FAIL"} {name}  ({detail})')
    return all(ok for _, ok, _ in results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
