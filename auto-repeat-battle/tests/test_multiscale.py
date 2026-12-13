"""Cùng một màn hình chụp gốc ở 4 cỡ cửa sổ (calib/native_20261212: 960x540, 1280x720, 1440x810, 1920x1080, Steam 12/12),
thu về khung chuẩn như bot chụp, phải cho cùng quyết định: màn hình, màn Ready (ready_state, công tắc AUTO), popup mua
Energy (bố cục, ô Leif đang chọn), điểm nút Skip / "Tap to close." (lệch nhau tối đa 2px). Thêm các kiểm tra an toàn
điểm bấm trên cả 4 cỡ: ô bấm ngẫu nhiên của mọi nút nằm trên nút, nút sấm sét không chạm nút "Quick Battling", Cancel
của popup Friend không chạm Send, ô Leif không chạm ô Skystone; đổi chỗ hai ô lựa chọn thì không coi là đang chọn Leif.
Không có ảnh gốc (calib/ không công khai) thì bỏ qua.

python tests/test_multiscale.py
"""
import os
import sys

import _common  # noqa: F401  (trước rbsc: dữ liệu tạm, không tìm cửa sổ game, chặn adb thật)
import rbsc
from _common import report
from build_assets import NATIVE, NATIVE_SIZES

CALIB = os.path.join(rbsc.ROOT, 'calib', NATIVE)
# ảnh gốc -> màn hình phải nhận ra
SCREENS = {
    'stage_info_story': 'stage', 'select_supporter': 'supporter', 'ready': 'ready', 'quick_battling_off': 'ready',
    'quick_battling': 'quick', 'purchase_energy': 'energy_popup', 'story_dialog': 'skip', 'skip_popup': 'story_skip',
    'clear': 'clear', 'result': 'result', 'try_again': 'try_again', 'friend_request': 'friend',
}
# ảnh gốc -> (điểm bấm, độ lệch ngẫu nhiên, màu nút: green / brown / blue)
BUTTONS = {
    'stage_info_story': [(rbsc.STAGE_READY, rbsc.TAP_OFFSET, 'green')],
    'select_supporter': [(rbsc.SELECT_TEAM, rbsc.TAP_OFFSET, 'green')],
    'ready': [(rbsc.START_BTN, rbsc.TAP_OFFSET, 'green')],
    'quick_battling_off': [(rbsc.START_BTN, rbsc.TAP_OFFSET, 'green')],
    'purchase_energy': [(rbsc.PE_CANCEL, rbsc.TAP_OFFSET, 'brown'), (rbsc.PE_BUY, rbsc.TAP_OFFSET, 'green')],
    'skip_popup': [(rbsc.SKIP_CONFIRM, rbsc.TAP_OFFSET, 'blue')],
    'result': [(rbsc.RESULT_CONFIRM, rbsc.TAP_OFFSET, 'green')],
    'try_again': [(rbsc.TRY_AGAIN, rbsc.TAP_OFFSET, 'brown'), (rbsc.LEAVE_BTN, rbsc.TAP_OFFSET, 'brown')],
    'friend_request': [(rbsc.FRIEND_CANCEL, rbsc.TAP_OFFSET, 'brown')],
}


def corners(point, spread):
    (x, y), (sx, sy) = point, spread
    return [(x + dx, y + dy) for dx in (-sx, sx) for dy in (-sy, sy)]  # random.uniform có thể ra đúng ±spread


def on_button(img, point, spread, colour):
    """Mọi góc ô bấm ngẫu nhiên quanh `point` có màu của nút."""
    for x, y in corners(point, spread):
        b, g, r = (int(v) for v in img[y, x])
        if not {'green': g - max(r, b) > 8, 'brown': r - b > 8, 'blue': b - r > 20}[colour]:
            return False
    return True


def inside(box, point, spread):
    x0, y0, x1, y1 = box
    return all(x0 <= x < x1 and y0 <= y < y1 for x, y in corners(point, spread))


def decisions(v, img):
    d = {'screen': v.screen(img), 'ready_state': v.ready_state(img), 'auto_check': v.auto_check(img),
         'energy_popup': v.is_energy_popup(img), 'skip_point': v.skip_point(img),
         'tap_close_point': v.tap_close_point(img)}
    if d['energy_popup']:
        e = v.energy_popup(img)
        d['energy'] = (e.layout_ok, e.leif_selected, e.leif_border >= rbsc.BORDER_ON, e.stone_border >= rbsc.BORDER_ON)
    return d


def same(ds):
    """Mọi cỡ cho cùng quyết định; điểm nút Skip / "Tap to close." lệch nhau tối đa 2px."""
    first = ds[0]
    for d in ds[1:]:
        for k, val in first.items():
            if k.endswith('_point'):
                if (val is None) != (d[k] is None) or (val and max(abs(a - b) for a, b in zip(val, d[k])) > 2):
                    return False
            elif d[k] != val:
                return False
    return True


def safety(v, name, img):
    """Các kiểm tra an toàn điểm bấm trên một ảnh; trả về danh sách lỗi."""
    bad = [f'{p} {c}' for p, s, c in BUTTONS.get(name, []) if not on_button(img, p, s, c)]
    if name == 'quick_battling':
        # nút sấm sét: ô bấm nằm trong nút (mẫu quick_toggle_on khớp), bên phải hẳn nút "Quick Battling"
        _, _, (tx, ty, tw, th) = v._locate(img, 'quick_toggle_on', rbsc.QUICK_REGION)
        _, _, (qx, _, qw, _) = v._locate(img, 'quick_btn', rbsc.QUICK_REGION)
        if not inside((tx, ty, tx + tw, ty + th), rbsc.QUICK_TOGGLE, rbsc.QUICK_SPREAD):
            bad.append('QUICK_TOGGLE outside the toggle')
        if rbsc.QUICK_TOGGLE[0] - rbsc.QUICK_SPREAD[0] <= qx + qw:
            bad.append('QUICK_TOGGLE reaches Quick Battling')
    if name == 'friend_request':
        # Cancel / Send: ô bấm của Cancel nằm trong nửa trái cặp nút (mẫu friend_buttons), không sang Send
        _, _, (fx, _, fw, _) = v._locate(img, 'friend_buttons', rbsc.FRIEND_BUTTONS_REGION)
        if rbsc.FRIEND_CANCEL[0] + rbsc.TAP_OFFSET[0] >= fx + fw // 2:
            bad.append('FRIEND_CANCEL reaches Send')
    if name == 'purchase_energy':
        x0, y0, x1, y1 = rbsc.PE_LEIF_BOX
        if not inside(rbsc.PE_LEIF_BOX, rbsc.PE_LEIF_OPTION, rbsc.TAP_OFFSET) or \
                rbsc.PE_LEIF_OPTION[0] + rbsc.TAP_OFFSET[0] >= x0 + rbsc.PE_STONE_DX:
            bad.append('PE_LEIF_OPTION outside the Leif box')
        if rbsc.PE_BUY[0] + rbsc.TAP_OFFSET[0] >= x0 + rbsc.PE_STONE_DX and rbsc.PE_BUY[1] - rbsc.TAP_OFFSET[1] < y1:
            bad.append('PE_BUY reaches the Skystone box')
        # đổi chỗ hai ô lựa chọn (giả lập Skystone đang được chọn) -> không được coi là đang chọn Leif
        swapped, m, dx = img.copy(), 8, rbsc.PE_STONE_DX
        swapped[y0 - m:y1 + m, x0 - m:x1 + m] = img[y0 - m:y1 + m, x0 - m + dx:x1 + m + dx]
        swapped[y0 - m:y1 + m, x0 - m + dx:x1 + m + dx] = img[y0 - m:y1 + m, x0 - m:x1 + m]
        if v.energy_popup(swapped).leif_selected:
            bad.append('swapped options: leif_selected')
    return bad


def main():
    results = []
    paths = {(s, z): os.path.join(CALIB, f'{s}_{z}.png') for s in SCREENS for z in NATIVE_SIZES}
    if not all(os.path.isfile(p) for p in paths.values()):
        print(f'  (bỏ qua: không có đủ ảnh gốc calib/{NATIVE})')
        return True
    v = rbsc.Vision()
    checked = 0
    for name, want in SCREENS.items():
        frames = [rbsc.load_frame(paths[name, z]) for z in NATIVE_SIZES]
        checked += len(frames)
        sizes = all(img.shape[:2] == (rbsc.BASE_H, rbsc.BASE_W) for img in frames)
        ds = [decisions(v, img) for img in frames]
        d = ds[0]
        ok = sizes and d['screen'] == want and same(ds)
        if want == 'ready':
            ok = ok and d['ready_state'] == 'ready' and d['auto_check'] == 'on'
        if want == 'energy_popup':
            ok = ok and d['ready_state'] == 'covered' and d['energy'] == (True, True, True, False)
        if want == 'skip':
            ok = ok and d['skip_point'] is not None
        results.append((f'{name}: {len(frames)} cỡ cửa sổ -> cùng quyết định, màn {want}', ok,
                        '' if ok else '; '.join(str(x) for x in ds)))
        bad = {z: safety(v, name, img) for z, img in zip(NATIVE_SIZES, frames)}
        bad = {z: b for z, b in bad.items() if b}
        results.append((f'{name}: điểm bấm an toàn ở {len(frames)} cỡ', not bad, str(bad) if bad else ''))
    results.append(('đã kiểm tra ảnh gốc', checked == len(SCREENS) * len(NATIVE_SIZES) > 0, f'{checked} ảnh'))
    return report(results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
