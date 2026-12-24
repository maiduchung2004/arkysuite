"""Ảnh mẫu đã commit (assets/*.png, assets/ui/*.png) phải đúng là thứ build_assets.py tạo ra từ calib/: chạy
build_assets.main() ghi vào một thư mục tạm (build_assets.ASSETS đổi tạm, không ghi đè assets/ thật) rồi so từng PNG tạo
ra với file cùng tên trong assets/ (giống từng byte, hoặc giống từng điểm ảnh). Lệch nghĩa là ai đó sửa build_assets.py /
thay ảnh calib mà quên chạy lại, hoặc sửa tay một mẫu. digits.npz / glyphs.npz (mẫu chữ số của hai bộ đọc số) so từng
mảng theo tên (np.load), không so byte vì file zip có ngày giờ bên trong. Không có ảnh nguồn (calib/ không công khai) thì
bỏ qua."""
import os
import tempfile

import cv2
import numpy as np

from _common import report
import build_assets


def sources():
    """Mọi ảnh / thư mục calib build_assets.main() đọc."""
    b = build_assets
    files = {*b.CALIB_TRUTH, *b.NATIVE_TRUTH, *b.GLYPH_LIVE,
             os.path.join(b.GAME_COMMON_CALIB, 'connection_error_retry_960x540.png'),
             *(f'{b.NATIVE}/{n}_960x540.png' for n in ('shop_top_fp', 'shop_top_fp_covenant', 'shop_top_mystic', 'popup_buy_friendship', 'popup_refresh')),
             *(os.path.join('ui_icons', f) for f in (*b.UI_ICONS.values(), *b.ARB_UI_ICONS.values()))}
    return sorted(files)


def same_png(a, b):
    """Hai file PNG giống từng byte, hoặc giải mã ra giống từng điểm ảnh (cỡ, số kênh, giá trị)."""
    with open(a, 'rb') as f, open(b, 'rb') as g:
        if f.read() == g.read():
            return True
    x = cv2.imdecode(np.fromfile(a, dtype=np.uint8), cv2.IMREAD_UNCHANGED)
    y = cv2.imdecode(np.fromfile(b, dtype=np.uint8), cv2.IMREAD_UNCHANGED)
    return x is not None and y is not None and x.shape == y.shape and np.array_equal(x, y)


def same_npz(a, b):
    """Hai file .npz có cùng tên mảng, mỗi mảng cùng kiểu, cùng cỡ, cùng giá trị."""
    with np.load(a) as x, np.load(b) as y:
        return sorted(x.files) == sorted(y.files) and all(
            x[k].dtype == y[k].dtype and x[k].shape == y[k].shape and np.array_equal(x[k], y[k]) for k in x.files)


def other_icons():
    b = build_assets
    with tempfile.TemporaryDirectory(prefix='ss_icons_') as out:
        phone = os.path.join(out, 'phone')
        os.makedirs(phone)
        b.build_ui_icons(b.ARB_UI_ICONS, out)
        b.build_phone_icons(phone)
        sets = {'auto-repeat-battle/assets/ui': (os.path.join(out, 'ui'), os.path.join(b.ARB_ASSETS, 'ui'), ''),
                'android drawable-nodpi': (phone, b.PHONE_ICONS, 'ic_item_')}
        rows = []
        for title, (made, kept, prefix) in sets.items():
            want = {f for f in os.listdir(made)}
            have = {f for f in os.listdir(kept) if f.startswith(prefix)}
            differ = sorted(want ^ have) + sorted(f for f in want & have if not same_png(os.path.join(made, f), os.path.join(kept, f)))
            rows.append((f'{title}: {len(want)} icon đúng bằng build_assets.py ui', bool(want) and not differ, f'khác: {differ}'))
        return rows


def main():
    missing = [s for s in sources() if not os.path.exists(os.path.join(build_assets.CALIB, s))]
    if missing:
        print(f'  (bỏ qua: thiếu {len(missing)} ảnh calib, vd {missing[:2]})')
        return report([])
    committed = build_assets.ASSETS
    with tempfile.TemporaryDirectory(prefix='ss_assets_') as out:
        build_assets.ASSETS = out
        try:
            build_assets.main()
        except FileNotFoundError as e:
            print(f'  (bỏ qua: thiếu ảnh calib {e}; thêm nó vào sources())')
            return report([])
        finally:
            build_assets.ASSETS = committed
        made = sorted(os.path.relpath(os.path.join(d, f), out) for d, _, fs in os.walk(out) for f in fs
                      if f.lower().endswith('.png'))
        differ = [f for f in made if not os.path.isfile(os.path.join(committed, f))
                  or not same_png(os.path.join(out, f), os.path.join(committed, f))]
        npz = sorted(f for f in os.listdir(out) if f.lower().endswith('.npz'))
        npz_differ = [f for f in npz if not os.path.isfile(os.path.join(committed, f))
                      or not same_npz(os.path.join(out, f), os.path.join(committed, f))]
    return report([(f'build_assets.py tạo {len(made)} PNG, giống hệt assets/', bool(made) and not differ,
                    f'khác hoặc thiếu trong assets/: {differ}' if differ else ''),
                   (f'build_assets.py tạo {npz} (mẫu chữ số), mọi mảng giống assets/',
                    npz == ['digits.npz', 'glyphs.npz'] and not npz_differ,
                    f'khác hoặc thiếu trong assets/: {npz_differ}' if npz_differ else ''),
                   *other_icons()])


if __name__ == '__main__':
    import sys
    sys.exit(0 if main() else 1)
