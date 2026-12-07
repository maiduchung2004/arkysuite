"""4 nút góc trên bên phải (IconBar) sau mỗi lần bấm âm báo / ghim / màu nền: chữ chú thích nói việc nút sẽ làm khi bấm
lúc đó; nút đang bật tô cả nút màu nhấn (On.Icon.TButton), đang tắt là nút thường (Icon.TButton); chưa ghim thì biểu
tượng là đinh ghim gạch chéo. Phím tắt giả (không đăng ký phím thật), dữ liệu tạm, không đụng tới game."""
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
    finally:
        a.root.destroy()
        shutil.rmtree(TMP, ignore_errors=True)
    for name, ok, detail in results:
        print(f'{"OK  " if ok else "FAIL"} {name}  ({detail})')
    return all(ok for _, ok, _ in results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
