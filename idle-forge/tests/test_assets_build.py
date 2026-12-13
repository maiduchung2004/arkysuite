"""Ảnh mẫu đã commit (assets/*.png) phải đúng là thứ build_assets.py tạo ra từ calib/: chạy build_assets.main() ghi vào
một thư mục tạm (build_assets.ASSETS đổi tạm, không ghi đè assets/ thật) rồi so từng PNG tạo ra với file cùng tên trong
assets/ (giống từng byte, hoặc giống từng điểm ảnh). Lệch nghĩa là ai đó sửa build_assets.py / thay ảnh calib mà quên chạy
lại, hoặc sửa tay một mẫu. Không có ảnh nguồn (calib/ không công khai) thì bỏ qua."""
import os
import sys
import tempfile

import cv2
import numpy as np

import _common as c  # noqa: E402  (trước forge)
import build_assets  # noqa: E402


def sources():
    """Mọi ảnh calib build_assets đọc (CROPS và DIGIT_SOURCES)."""
    return sorted({src for src, _ in build_assets.CROPS.values()} | set(build_assets.DIGIT_SOURCES))


def same_png(a, b):
    """Hai file PNG giống từng byte, hoặc giải mã ra giống từng điểm ảnh (cỡ, số kênh, giá trị)."""
    with open(a, 'rb') as f, open(b, 'rb') as g:
        if f.read() == g.read():
            return True
    x = cv2.imdecode(np.fromfile(a, dtype=np.uint8), cv2.IMREAD_UNCHANGED)
    y = cv2.imdecode(np.fromfile(b, dtype=np.uint8), cv2.IMREAD_UNCHANGED)
    return x is not None and y is not None and x.shape == y.shape and np.array_equal(x, y)


def main():
    missing = [s for s in sources() if not os.path.isfile(os.path.join(build_assets.CALIB, s))]
    if os.environ.get('IF_TEST_NO_CALIB') or missing:
        print(f'SKIP calib sources missing ({len(missing)}, e.g. {missing[:2]}): assets check skipped')
        return True
    committed = build_assets.ASSETS
    with tempfile.TemporaryDirectory(prefix='if_assets_') as out:
        build_assets.ASSETS = out
        try:
            build_assets.main()
        finally:
            build_assets.ASSETS = committed
        made = sorted(f for f in os.listdir(out) if f.lower().endswith('.png'))
        differ = [f for f in made if not os.path.isfile(os.path.join(committed, f))
                  or not same_png(os.path.join(out, f), os.path.join(committed, f))]
    return c.report([(f'build_assets.py makes {len(made)} PNG, all equal to assets/', bool(made) and not differ,
                      f'differ or missing in assets/: {differ}' if differ else '')])


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
