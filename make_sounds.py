"""Dựng âm báo của các tool (WAV mono 16 bit 44,1 kHz), cùng một tiếng gõ chuông nhỏ (mallet) nên nghe như một bộ:
- assets/done.wav: chạy xong (Secret Shop, Auto Repeat Battle, Draft Helper cập nhật dữ liệu xong): ba nốt đi lên C6-E6-G6;
- assets/error.wav: dừng vì lỗi, cần xem lại: hai nốt đi xuống quãng ba thứ A5-F#5, chậm hơn, ấm hơn, không như còi báo động;
- draft-helper/assets/turn.wav: tới lượt mình pick: hai nốt đi lên quãng năm G5-D6;
- draft-helper/assets/ban.wav: tới lúc ban: hai tiếng gõ cùng một nốt D6, nhanh.
- assets/attention.wav: tool đang chờ người dùng (vd. chưa thấy cửa sổ game), không phải lỗi: một nốt E6 ngân, nhỏ hơn.
Năm âm khác nhau ở hướng đi (lên ba nốt / xuống / lên hai nốt / đứng yên / một nốt), nhịp và âm vực, để nghe là biết mà không cần nhìn.
Theo hướng dẫn âm thanh của Windows (learn.microsoft.com/windows/win32/uxguide/vis-sound): dưới 1 giây, 600 Hz - 2 kHz, vào
và tắt mềm, nhỏ vừa (đỉnh khoảng -12 dBFS, cỡ âm của Windows). Chạy: python make_sounds.py"""
import os
import wave

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SR = 44100
MALLET = ((1, 1.0, 1.0), (2, 0.18, 0.5), (4, 0.06, 0.25))     # (bậc hoạ âm, độ lớn, tắt nhanh hơn bao nhiêu): sáng, như chuông nhỏ
WARM = ((1, 1.0, 1.0), (2, 0.30, 0.6), (3, 0.10, 0.4))         # không có bậc 4: ấm hơn, cho âm lỗi
SOUNDS = {
    # tên: (các nốt (bắt đầu s, tần số Hz, thời gian tắt s, thời gian vào s), độ dài s, đỉnh dBFS, hoạ âm)
    'assets/done.wav': (((0.000, 1046.50, 0.10, 0.005), (0.085, 1318.51, 0.10, 0.005), (0.170, 1567.98, 0.20, 0.005)), 0.60, -12, MALLET),
    'assets/error.wav': (((0.000, 880.00, 0.14, 0.012), (0.180, 739.99, 0.26, 0.012)), 0.75, -11, WARM),
    'draft-helper/assets/turn.wav': (((0.000, 783.99, 0.09, 0.005), (0.120, 1174.66, 0.20, 0.005)), 0.55, -12, MALLET),
    'assets/attention.wav': (((0.000, 1318.51, 0.22, 0.006),), 0.50, -14, MALLET),
    'draft-helper/assets/ban.wav': (((0.000, 1174.66, 0.06, 0.004), (0.110, 1174.66, 0.12, 0.004)), 0.45, -12, MALLET),
}


def note(f, n, tau, attack, partials):
    t = np.arange(n) / SR
    env = np.minimum(t / attack, 1.0) * np.exp(-t / tau)            # vào thẳng (không có tiếng tách) rồi tắt dần
    return env * sum(a * np.exp(-t / (tau * d)) * np.sin(2 * np.pi * f * m * t) for m, a, d in partials)


def render(notes, length, peak_db, partials):
    out = np.zeros(int(SR * length))
    for start, f, tau, attack in notes:
        s = int(SR * start)
        out[s:] += note(f, len(out) - s, tau, attack, partials)    # nốt trước còn ngân khi nốt sau vào
    fade = int(SR * 0.04)
    out[-fade:] *= 0.5 * (1 + np.cos(np.linspace(0, np.pi, fade)))  # 40 ms cuối tắt mềm
    out *= 10 ** (peak_db / 20) / np.abs(out).max()
    return np.round(out * 32767).astype('<i2')


def save(path, pcm):
    with wave.open(path, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())


if __name__ == '__main__':
    for name, spec in SOUNDS.items():
        save(os.path.join(HERE, name), render(*spec))
