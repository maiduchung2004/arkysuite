"""Windows sound guidance (learn.microsoft.com/windows/win32/uxguide/vis-sound): under 1 s, 600 Hz - 2 kHz,
soft attack and release, peak about -12 dBFS. Each sound must differ by ear (direction, rhythm, register).
Run: python assets/scripts/make_sounds.py"""
import os
import wave

import numpy as np

HERE = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SR = 44100
MALLET = ((1, 1.0, 1.0), (2, 0.18, 0.5), (4, 0.06, 0.25))
WARM = ((1, 1.0, 1.0), (2, 0.30, 0.6), (3, 0.10, 0.4))
SOUNDS = {
    'assets/done.wav': (((0.000, 1046.50, 0.10, 0.005), (0.085, 1318.51, 0.10, 0.005), (0.170, 1567.98, 0.20, 0.005)), 0.60, -12, MALLET),
    'assets/error.wav': (((0.000, 880.00, 0.14, 0.012), (0.180, 739.99, 0.26, 0.012)), 0.75, -11, WARM),
    'draft-helper/assets/turn.wav': (((0.000, 783.99, 0.09, 0.005), (0.120, 1174.66, 0.20, 0.005)), 0.55, -12, MALLET),
    'assets/attention.wav': (((0.000, 1318.51, 0.22, 0.006),), 0.50, -14, MALLET),
    'draft-helper/assets/ban.wav': (((0.000, 1174.66, 0.06, 0.004), (0.110, 1174.66, 0.12, 0.004)), 0.45, -12, MALLET),
    'draft-helper/assets/low_time.wav': (((0.000, 987.77, 0.10, 0.010), (0.170, 739.99, 0.10, 0.010), (0.340, 987.77, 0.18, 0.010)), 0.80, -14, WARM),
}


def note(f, n, tau, attack, partials):
    t = np.arange(n) / SR
    env = np.minimum(t / attack, 1.0) * np.exp(-t / tau)
    return env * sum(a * np.exp(-t / (tau * d)) * np.sin(2 * np.pi * f * m * t) for m, a, d in partials)


def render(notes, length, peak_db, partials):
    out = np.zeros(int(SR * length))
    for start, f, tau, attack in notes:
        s = int(SR * start)
        out[s:] += note(f, len(out) - s, tau, attack, partials)
    fade = int(SR * 0.04)
    out[-fade:] *= 0.5 * (1 + np.cos(np.linspace(0, np.pi, fade)))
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
