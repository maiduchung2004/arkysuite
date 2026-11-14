"""Máy không có gói OCR tiếng Anh / không có gói OCR nào (giả lập)."""
import os
import sys

import winrt.windows.media.ocr as winrt_ocr

from _common import CALIB, e7bot, report
import ocr

TRUTH = (138191818, 20541)       # số vàng / Skystone trong calib/shop_covenant.png


def main():
    img = e7bot.imread(os.path.join(CALIB, 'shop_covenant.png'))
    vision = e7bot.Vision()
    real = winrt_ocr.OcrEngine

    class NoEnglish:
        try_create_from_language = staticmethod(lambda lang: None)
        try_create_from_user_profile_languages = staticmethod(real.try_create_from_user_profile_languages)

    class NoOcr:
        try_create_from_language = staticmethod(lambda lang: None)
        try_create_from_user_profile_languages = staticmethod(lambda: None)

    results = []
    try:
        for name, engine, want_available, want_reads in (('bình thường', real, True, TRUTH),
                                                         ('không có gói en-US', NoEnglish, True, TRUTH),
                                                         ('không có gói OCR nào', NoOcr, False, (None, None))):
            winrt_ocr.OcrEngine = engine
            vision.numbers.win = ocr.WinOcr()
            reads = vision.read_resources(img)
            results.append((name, vision.numbers.win.available == want_available and reads == want_reads,
                            f'available={vision.numbers.win.available} đọc={reads}'))
    finally:
        winrt_ocr.OcrEngine = real
    return report(results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
