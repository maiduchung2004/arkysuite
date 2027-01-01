import os
import sys

import cv2
import numpy as np

import _common  # noqa: F401
import arb
from _common import report
from build_assets import ALL_NATIVE_SIZES as NATIVE_SIZES, NATIVE, native_frame

CALIB = os.path.join(arb.ROOT, 'calib', NATIVE)
SCREENS = {
    'stage_ready': 'stage',
    'supporter': 'supporter',
    'ready': 'ready',
    'quick_battling': 'quick',
    'purchase_energy': 'energy_popup',
    'story_dialog_skip': 'skip',
    'skip_popup_story': 'story_skip',
    'clear': 'clear',
    'result': 'result',
    'try_again': 'try_again',
    'friend_request': 'friend',
    'wanted_poster': 'wanted_poster',
    'stage_view_story': 'stage',
    'stage_roman_1': 'stage',
    'stage_roman_2': 'stage',
    'stage_bright_last': 'stage',
    'friendly_3way': 'friendly_dir',
    'friendly_4way': 'friendly_dir',
    'friendly_dead_end': 'friendly_dir',
    'new_ally_talk': None,
    'new_ally': 'new_ally',
    'friendly_portal': 'clear_portal',
    'friendly_portal_popup': 'clear_portal_popup',
    'ready_hunt': 'ready',
    'ready_altar': 'ready',
    'inv_full_hero': 'inventory_full',
    'inv_full_artifact': 'inventory_full',
    'connection_unlocked': 'ok_popup',
    'tap_close': 'tap_close',
    'ready_story_team': 'story_team',
    'ready_start_quest_green': 'ready',
    'skip_tutorial_ready_supporter_auto': 'skip_tutorial',
    'skip_tutorial_battle_auto_speed': 'skip_tutorial',
    'skip_tutorial_labyrinth_large_map': 'skip_tutorial',
    'skip_tutorial_labyrinth_clear_portal': 'skip_tutorial',
    'quick_menu': 'quick_menu',
    'rank_up': 'rank_up',
    'battle_auto_off': None,
    'battle_auto_on': None,
    'battle_auto_locked': None,
}
BUTTONS = {
    'stage_ready': [(arb.STAGE_READY, arb.TAP_OFFSET, 'green', 'R')],
    'stage_view_story': [(arb.STAGE_READY, arb.TAP_OFFSET, 'green', 'R')],
    'stage_roman_1': [(arb.STAGE_READY, arb.TAP_OFFSET, 'green', 'R')],
    'stage_roman_2': [(arb.STAGE_READY, arb.TAP_OFFSET, 'green', 'R')],
    'supporter': [(arb.SELECT_TEAM, arb.TAP_OFFSET, 'green', 'R')],
    'ready': [(arb.START_BTN, arb.TAP_OFFSET, 'green', 'R')],
    'purchase_energy': [(arb.PE_CANCEL, arb.TAP_OFFSET, 'brown', 'C'), (arb.PE_BUY, arb.TAP_OFFSET, 'green', 'C')],
    'skip_popup_story': [(arb.SKIP_CONFIRM, arb.TAP_OFFSET, 'blue', 'C')],
    'friendly_portal_popup': [(arb.STOP_EXPLORING_BTN, arb.TAP_OFFSET, 'blue', 'C')],
    'result': [(arb.RESULT_CONFIRM, arb.TAP_OFFSET, 'green', 'R')],
    'try_again': [(arb.TRY_AGAIN, arb.TAP_OFFSET, 'brown', 'R'), (arb.LEAVE_BTN, arb.TAP_OFFSET, 'brown', 'L')],
    'friend_request': [(arb.FRIEND_CANCEL, arb.TAP_OFFSET, 'brown', 'C')],
    'wanted_poster': [(arb.WANTED_CONFIRM, arb.TAP_OFFSET, 'brown', 'C')],
    'connection_unlocked': [(arb.OK_POPUP_BTN, arb.TAP_OFFSET, 'brown', 'C')],
    'new_ally': [(arb.NEW_ALLY_CONFIRM, arb.TAP_OFFSET, 'brown', 'R')],
}


def corners(point, spread):
    (x, y), (sx, sy) = point, spread
    return [(x + dx, y + dy) for dx in (-sx, sx) for dy in (-sy, sy)]


def on_button(img, point, spread, colour):
    for x, y in corners(point, spread):
        b, g, r = (int(v) for v in img[y, x])
        if not {'green': g - max(r, b) > 8, 'brown': r - b > 8, 'blue': b - r > 20}[colour]:
            return False
    return True


def inside(box, point, spread):
    x0, y0, x1, y1 = box
    return all(x0 <= x < x1 and y0 <= y < y1 for x, y in corners(point, spread))


def decisions(v, img):
    dx_l, dx_c, dx_r = arb.layout(img)
    screen = v.screen(img)
    fd = v.friendly_dir(img) if screen == 'friendly_dir' else None
    sp = v.skip_point(img)
    stp = v.skip_tutorial_point(img)
    qmp = v.quick_menu_close_point(img)
    tc = v.tap_close_point(img)
    d = {'screen': screen, 'ready_state': None if screen == 'skip_tutorial' else v.ready_state(img),  # Start pulses; the screen above decides
         'energy_popup': v.energy_popup_state(img) == 'energy_popup',
         'skip_point': (sp[0] - dx_r, sp[1]) if sp else None,
         'skip_tutorial_point': (stp[0] - dx_r, stp[1]) if stp else None,
         'quick_menu_close_point': (qmp[0] - dx_r, qmp[1]) if qmp else None,
         'tap_close_point': (tc[0] - dx_c, tc[1]) if tc else None,
         'friendly_dir': fd[0] if fd else None}
    if d['energy_popup']:
        e = v.energy_popup(img)
        d['energy'] = (e.layout_ok, e.leif_selected, e.leif_border >= arb.BORDER_ON, e.stone_border >= arb.BORDER_ON)
    return d


def same(ds):
    first = ds[0]
    for d in ds[1:]:
        for k, val in first.items():
            if k.endswith('_point'):
                if (val is None) != (d[k] is None) or (val and max(abs(a - b) for a, b in zip(val, d[k])) > 2):
                    return False
            elif d[k] != val:
                return False
    return True


def on_bright_scenery(img):
    x0, y0, x1, y1 = arb.shift_reg(arb.BATTLE_AUTO_REGION, arb.layout(img)[2], img.shape[1])
    lit = img.copy()
    corner = lit[y0:y1, x0:x1]
    np.maximum(corner, 120 * np.triu(np.ones(corner.shape[:2], np.uint8))[..., None], out=corner)
    return lit


def dimmed(img):
    return [(img * dim).astype(np.uint8) for dim in (0.6, 0.8)]


def safety(v, name, img):
    dx_l, dx_c, dx_r = arb.layout(img)
    dx_map = {'L': dx_l, 'C': dx_c, 'R': dx_r}
    bw = img.shape[1]
    bad = [f'{p} {c}' for p, s, c, anc in BUTTONS.get(name, []) if not on_button(img, arb.shift_pt(p, dx_map[anc]), s, c)]
    if name == 'quick_battling':
        q_reg = arb.shift_reg(arb.QUICK_REGION, dx_r, bw)
        _, _, (tx, ty, tw, th) = v._locate(img, 'quick_toggle_on', q_reg)
        _, _, (qx, _, qw, _) = v._locate(img, 'quick_btn', q_reg)
        qt_pt = arb.shift_pt(arb.QUICK_TOGGLE, dx_r)
        if not inside((tx, ty, tx + tw, ty + th), qt_pt, arb.QUICK_SPREAD):
            bad.append('QUICK_TOGGLE outside the toggle')
        if qt_pt[0] - arb.QUICK_SPREAD[0] <= qx + qw:
            bad.append('QUICK_TOGGLE reaches Quick Battling')
    if name == 'friend_request':
        _, _, (fx, _, fw, _) = v._locate(img, 'friend_buttons', arb.shift_reg(arb.FRIEND_BUTTONS_REGION, dx_c, bw))
        if arb.shift_pt(arb.FRIEND_CANCEL, dx_c)[0] + arb.TAP_OFFSET[0] >= fx + fw // 2:
            bad.append('FRIEND_CANCEL reaches Send')
    if name == 'purchase_energy':
        x0, y0, x1, y1 = arb.PE_LEIF_BOX
        leif_box = (x0 + dx_c, y0, x1 + dx_c, y1)
        leif_opt = arb.shift_pt(arb.PE_LEIF_OPTION, dx_c)
        pe_buy = arb.shift_pt(arb.PE_BUY, dx_c)
        if not inside(leif_box, leif_opt, arb.TAP_OFFSET) or \
                leif_opt[0] + arb.TAP_OFFSET[0] >= leif_box[0] + arb.PE_STONE_DX:
            bad.append('PE_LEIF_OPTION outside the Leif box')
        if pe_buy[0] + arb.TAP_OFFSET[0] >= leif_box[0] + arb.PE_STONE_DX and pe_buy[1] - arb.TAP_OFFSET[1] < y1:
            bad.append('PE_BUY reaches the Skystone box')
        swapped, m, dx = img.copy(), 8, arb.PE_STONE_DX
        lx0, ly0, lx1, ly1 = leif_box
        swapped[ly0 - m:ly1 + m, lx0 - m:lx1 + m] = img[ly0 - m:ly1 + m, lx0 - m + dx:lx1 + m + dx]
        swapped[ly0 - m:ly1 + m, lx0 - m + dx:lx1 + m + dx] = img[ly0 - m:ly1 + m, lx0 - m:lx1 + m]
        if v.energy_popup(swapped).leif_selected:
            bad.append('swapped options: leif_selected')
        for dim in (0.3, 0.6):
            under_spinner = (img * dim).astype(np.uint8)
            if v.screen(under_spinner) != 'covered' or v.is_screen(under_spinner, 'energy_popup'):
                bad.append(f'dimmed to {dim}: still an open popup')
        noisy = cv2.imdecode(cv2.imencode('.jpg', img, [cv2.IMWRITE_JPEG_QUALITY, 40])[1], 1)
        if not v.same_number(v.owned_leif(img), v.owned_leif(noisy)):
            bad.append('Owned: a JPEG of the same picture counts as another number')
        x, y = arb.PE_LEIF_OWNED[0] + dx_c, arb.PE_LEIF_OWNED[1]
        other_digit = img.copy()
        other_digit[y:y + 16, x + 75:x + 83] = img[y:y + 16, x + 75 + dx:x + 83 + dx]
        if v.same_number(v.owned_leif(img), v.owned_leif(other_digit)):
            bad.append('Owned: another digit is not seen')
    return bad


def main():
    results = []
    phone_folder = CALIB
    phone_cases = {'supporter': 'supporter',
                   'ready_story_team': 'story_team',
                   'ready_hunt': 'ready'}
    for name, expected in phone_cases.items():
        path = os.path.join(phone_folder, f'{name}_2400x1080.png')
        if os.path.isfile(path):
            frame = arb.load_frame(path)
            vision = arb.Vision()
            screen = vision.screen(frame)
            ok = screen == expected and vision.is_screen(frame, expected)
            if expected == 'story_team':
                ok = ok and vision.story_team_has_empty(frame)
            if name == 'ready_hunt':
                ok = ok and vision.ready_state(frame) == 'ready'
            results.append((f'{name}_2400x1080 (điện thoại) -> màn {expected}', ok, str(screen)))
    no_pet = os.path.join(arb.ROOT, 'calib', 'regressions', 'ready_no_pet_960x540.png')
    if os.path.isfile(no_pet):
        frame, vision = arb.load_frame(no_pet), arb.Vision()
        got = vision.screen(frame), vision.ready_state(frame)
        results.append(('ready_no_pet -> màn ready, ready_state ready',
                        got == ('ready', 'ready') and vision.is_screen(frame, 'ready'), str(got)))
    else:
        print('  (bỏ qua: không có ảnh ready_no_pet)')
    locked = os.path.join(arb.ROOT, 'calib', 'regressions', 'stage_scales_locked_1280x720.png')
    if os.path.isfile(locked):
        frame, vision = arb.load_frame(locked), arb.Vision()
        results.append(('stage_scales_locked -> màn stage',
                        vision.screen(frame) == 'stage' and vision.is_screen(frame, 'stage'), str(vision.screen(frame))))
        bad = safety(vision, 'stage_ready', frame)
        results.append(('stage_scales_locked: điểm bấm an toàn', not bad, str(bad) if bad else ''))
    else:
        print('  (bỏ qua: không có ảnh stage_scales_locked)')
    paths = {(s, z): native_frame(f'{s}_{z}.png') for s in SCREENS for z in NATIVE_SIZES}
    if not all(os.path.isfile(p) for p in paths.values()):
        print(f'  (bỏ qua: không có đủ ảnh gốc calib/{NATIVE})')
        return report(results) if results else True
    v = arb.Vision()
    checked = 0
    for name, want in SCREENS.items():
        frames = [arb.load_frame(paths[name, z]) for z in NATIVE_SIZES]
        checked += len(frames)
        sizes = all(img.shape[0] == arb.BASE_H and img.shape[1] >= arb.BASE_W for img in frames)
        ds = [decisions(v, img) for img in frames]
        d = ds[0]
        ok = sizes and d['screen'] == want and same(ds)
        if want == 'ready':
            ok = ok and d['ready_state'] == 'ready'
        if want == 'energy_popup':
            ok = ok and d['ready_state'] != 'ready' and d['energy'] == (True, True, True, False)
        if want == 'skip':
            ok = ok and d['skip_point'] is not None
        if want == 'skip_tutorial':
            ok = ok and d['skip_tutorial_point'] is not None
        if want == 'quick_menu':
            ok = ok and d['quick_menu_close_point'] is not None
        if name in ('friendly_3way', 'friendly_4way'):
            ok = ok and d['friendly_dir'] == 'N'
        if name == 'battle_auto_off':
            lit = [on_bright_scenery(im) for im in frames]
            ok = ok and all(v.battle_auto_off_point(im) is not None for im in frames + lit)
            ok = ok and all(v.battle_auto_off_point(dim) is None for im in frames + lit for dim in dimmed(im))
        if name in ('battle_auto_on', 'battle_auto_locked'):
            ok = ok and all(v.battle_auto_off_point(im) is None for im in frames)
        results.append((f'{name}: {len(frames)} cỡ cửa sổ -> cùng quyết định, màn {want}', ok,
                        '' if ok else '; '.join(str(x) for x in ds)))
        bad = {z: safety(v, name, img) for z, img in zip(NATIVE_SIZES, frames)}
        bad = {z: b for z, b in bad.items() if b}
        results.append((f'{name}: điểm bấm an toàn ở {len(frames)} cỡ', not bad, str(bad) if bad else ''))
    results.append(('đã kiểm tra ảnh gốc', checked == len(SCREENS) * len(NATIVE_SIZES) > 0, f'{checked} ảnh'))
    sunny = {z: native_frame(f'battle_auto_off_try_again_{z}.png') for z in NATIVE_SIZES}
    sunny = {z: arb.load_frame(path) for z, path in sunny.items() if os.path.isfile(path)}
    if sunny:
        missed = [z for z, im in sunny.items() if v.screen(im) != 'try_again' or v.battle_auto_off_point(im) is None
                  or any(v.battle_auto_off_point(dim) is not None for dim in dimmed(im))]
        results.append((f'battle_auto_off_try_again: {len(sunny)} cỡ cửa sổ -> thấy AUTO tắt trên cảnh sáng thật', not missed,
                        ', '.join(missed)))
    else:
        print('  (bỏ qua: không có ảnh battle_auto_off_try_again)')
    rank_ups = {z: native_frame(f'rank_up_{z}.png') for z in NATIVE_SIZES}
    rank_ups = {z: arb.load_frame(path) for z, path in rank_ups.items() if os.path.isfile(path)}
    if rank_ups:
        bad_ru = []
        for z, im in rank_ups.items():
            if v.screen(im) != 'rank_up' or not v.is_screen(im, 'rank_up'):
                bad_ru.append(f'{z}: {v.screen(im)}')
            pt = arb.shift_pt(arb.RANK_UP_TAP, arb.layout(im)[1])
            sx, sy = arb.RANK_UP_SPREAD
            if not (0 <= pt[0] - sx and pt[0] + sx < im.shape[1] and 0 <= pt[1] - sy and pt[1] + sy < im.shape[0]):
                bad_ru.append(f'{z}: tap {pt} out of bounds')
        results.append((f'rank_up: {len(rank_ups)} cỡ cửa sổ -> màn rank_up, điểm bấm trong khung', not bad_ru,
                        ', '.join(bad_ru)))
    else:
        print('  (bỏ qua: không có ảnh rank_up)')
    roman_pairs = [(z, native_frame(f'stage_roman_1_{z}.png'),
                    native_frame(f'stage_roman_2_{z}.png')) for z in NATIVE_SIZES]
    roman_pairs = [(z, arb.load_frame(p1), arb.load_frame(p2)) for z, p1, p2 in roman_pairs
                   if os.path.isfile(p1) and os.path.isfile(p2)]
    if roman_pairs:
        bad_rm = []
        for z, im1, im2 in roman_pairs:
            diff = arb.stage_diff(arb.stage_title_gray(im2), arb.stage_title_gray(im1))
            if not arb.stage_changed(arb.stage_title_gray(im2), arb.stage_title_gray(im1)):
                bad_rm.append(f'{z}: diff={diff:.2f}')
        results.append((f'stage_roman_1 vs 2: {len(roman_pairs)} cỡ -> nhận ra đổi bàn',
                        not bad_rm, ', '.join(bad_rm)))
    else:
        print('  (bỏ qua: không có ảnh stage_roman_1/2)')
    b8_path, b9_path = native_frame('stage_bright_8_1920x1080.png'), native_frame('stage_bright_9_1920x1080.png')
    if os.path.isfile(b8_path) and os.path.isfile(b9_path):
        im8, im9 = arb.load_frame(b8_path), arb.load_frame(b9_path)
        t8, t9 = arb.stage_title_gray(im8), arb.stage_title_gray(im9)
        j8 = arb.stage_title_gray(cv2.imdecode(cv2.imencode('.jpg', im8, [cv2.IMWRITE_JPEG_QUALITY, 85])[1], 1))
        j9 = arb.stage_title_gray(cv2.imdecode(cv2.imencode('.jpg', im9, [cv2.IMWRITE_JPEG_QUALITY, 85])[1], 1))
        ok_b = (v.screen(im8) == v.screen(im9) == 'stage'
                and arb.stage_changed(t9, t8)
                and not arb.stage_changed(j8, t8)
                and not arb.stage_changed(j9, t9))
        results.append(('stage_bright_8 vs 9 (1920x1080): nhận ra đổi bàn, JPEG-85 giữ nguyên', ok_b,
                        f'diff={arb.stage_diff(t9, t8):.2f} px={arb.stage_changed_px(t9, t8)} '
                        f'j8_px={arb.stage_changed_px(j8, t8)} j9_px={arb.stage_changed_px(j9, t9)}'))
    else:
        print('  (bỏ qua: không có ảnh stage_bright_8/9)')
    stage_dir = CALIB
    stage_files = sorted(f for f in os.listdir(stage_dir) if f.startswith('stage_') and f.endswith('.png')) \
        if os.path.isdir(stage_dir) else []
    if stage_files:
        uncleared_pref = ('stage_ready_2_', 'stage_ready_3_', 'stage_roman_2_', 'stage_view_story_2_', 'stage_bright_9_',
                          'stage_bright_last_')
        bad_cb = []
        for name in stage_files:
            im = arb.load_frame(os.path.join(stage_dir, name))
            want_cleared = not name.startswith(uncleared_pref)
            want_below = not ((name.startswith('stage_ready_') and not name.startswith(('stage_ready_2_', 'stage_ready_3_')))
                              or name.startswith('stage_bright_last_'))
            got_cleared = v.stage_cleared(im)
            got_below = arb.has_stage_below(im)
            if got_cleared != want_cleared or got_below != want_below:
                bad_cb.append(f'{name}: cleared={got_cleared}({v.stage_cleared_score(im):.2f})/{want_cleared} '
                              f'below={got_below}({arb.stage_below_score(im):.1f})/{want_below}')
        results.append((f'stage_cleared & stage_below: {len(stage_files)} ảnh stage đúng trạng thái', not bad_cb,
                        ', '.join(bad_cb[:5])))
    else:
        print('  (bỏ qua: không có ảnh stage_*)')
    ew = arb.EmuWindow.__new__(arb.EmuWindow)
    dev_cases = [
        ((1920, 1080), (480, 270), (960, 540)),
        ((1440, 1080), (480, 270), (720, 540)),
        ((1440, 1080), (0, 0), (0, 135)),
        ((1728, 1080), (960, 540), (1728, 1026)),
        ((2160, 1080), (540, 270), (1080, 540)),
        ((2400, 1080), (1200, 540), (2400, 1080)),
        ((2520, 1080), (630, 270), (1260, 540)),
    ]
    dev_bad = []
    for sz, pt, want in dev_cases:
        ew.size = sz
        got = ew._to_device(*pt)
        if got != want:
            dev_bad.append(f'{sz} {pt}->{got}!={want}')
    results.append(('EmuWindow._to_device (16:9, máy tính bảng, điện thoại rộng)', not dev_bad, ', '.join(dev_bad)))
    return report(results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
