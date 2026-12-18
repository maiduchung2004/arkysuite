"""Cùng một màn hình chụp gốc ở 4 cỡ cửa sổ (bộ Steam 13/12 trong calib/epic_seven_1.0.1053: 960x540, 1280x720, 1440x810,
1920x1080, Lv. 59-60), thu về khung chuẩn như bot chụp, phải cho cùng quyết định: màn hình / popup, số đồ trong kho, số chấm Challenge,
mũi tên nút Upgrade, các mũi tên nút giá (tâm lệch nhau tối đa 2 px), chấm Request... Cỡ 1440x810 không nằm trong mẫu
chữ số (build_assets.DIGIT_SOURCES) nên số kho đọc ở cỡ đó là đọc trên ảnh chưa học.

Thêm hai ảnh BlueStacks (calib/epic_seven_1.0.1053, tài khoản Lv. 5): màn Rèn còn khoá Exchange / FEVER / kỹ năng (nút
Strike thay cho Auto Forging, kho 2/4): vẫn là màn Rèn, số kho đọc đúng hoặc không đọc (không bao giờ sai), không cú bấm nào
rơi vào nút đang khoá; popup Request có thẻ khoá "Unlocks at Lv." và thẻ chưa xong 0/12: không có thẻ nào để nhận.
Popup Request BlueStacks ở các cỡ 16:9: thẻ trái nhất "Complete" chỉ khi mọi thẻ đã nhận. Các nhóm BlueStacks khác
(Challenge, Level Up, kho đầy, màn Rèn có chấm Request / FEVER, ảnh chuyển cảnh: BS_GROUPS, BS_TRANSITIONS) và ảnh Steam
Mission xong thưởng vàng (MISSION_GOLD): đúng màn hình, đúng cờ bấm ở mọi cỡ. Ảnh BlueStacks chỉ kiểm ở cỡ 16:9, thu về
khung chuẩn như bản PC chụp qua ADB (co giãn); cỡ 4:3 / 16:10 / rộng hơn do bản Android kiểm (NativeBsFramesTest.kt).
Không có ảnh gốc (calib/ không công khai) thì bỏ qua.
"""
import os
import sys

import _common as c  # noqa: E402  (trước forge)
import build_assets  # noqa: E402
import forge  # noqa: E402

NATIVE_BS = build_assets.NATIVE        # ảnh gốc nhiều cỡ (BlueStacks và Steam 13/12)
# màn hình (nhóm ảnh Steam) -> quyết định phải có (mọi cỡ cửa sổ). Nhóm Steam trùng tên nhóm BlueStacks mang số _N
WANT = {
    'main': {'screen': 'main', 'storage_count': (1079, 1415), 'challenge_dots': 3, 'upgrade_badge': False},
    'main_upgrade_arrow': {'screen': 'main', 'storage_count': (1306, 1415), 'challenge_dots': 3, 'upgrade_badge': True},
    'upgrade': {'screen': 'upgrade', 'arrows': 5},
    'storage_2': {'screen': 'storage', 'sell_all_ready': True},
    'crafting_info_2': {'screen': 'crafting'},
    'challenge_popup_2': {'screen': 'challenge', 'challenge_button': 'off'},
    # mọi thẻ Daily Delivery đã nhận: thẻ trái nhất "Complete" -> xong cho hôm nay
    'request_daily': {'screen': 'request', 'request_daily_tab': True, 'request_dots': [], 'request_complete': True},
    'challenge_popup_ready_3': {'screen': 'challenge', 'challenge_button': 'lit'},
    'level_up_2': {'screen': 'levelup'},
    'storage_full_2': {'screen': 'storage', 'sell_all_ready': True},
    # kho đầy (số đỏ "1415/1415": không đọc, huy hiệu "Full" đủ để bán), 4/4, thẻ Mission sáng viền
    'main_challenge_open_mission_done_full': {'screen': 'main', 'storage_full': True, 'challenge_dots': 4,
                                              'mission_claimable': True, 'upgrade_badge': True},
}
# các cờ dẫn tới một cú bấm: phải False trừ khi WANT ghi khác
TAP_FLAGS = ('fever_ready', 'mission_claimable', 'request_dot', 'storage_full')
# tâm biểu tượng ổ khoá trên ảnh BlueStacks Lv. 5 (đo 13/12 trên ảnh đã thu về khung chuẩn) và bán kính nút tròn quanh nó
LOCKS = {'exchange': (89, 488), 'fever': (773, 482), 'skill 1': (890, 254), 'skill 2': (890, 307)}
LOCK_R = 30


# popup Request ở BlueStacks (11-15 cỡ mỗi nhóm) -> thẻ trái nhất có dấu "Complete" hay không. Bộ 17/12 (đủ 15 cỡ):
# thẻ chưa xong (scrolled: danh sách đã kéo sang trái một thẻ), có thẻ nhận được (claimable), đã nhận hết
REQUEST_KINDS = {'request_daily_all_complete': True, 'request_daily_all_complete_2': True,
                 'request_daily_claimable': False, 'request_daily_claimed': False, 'request_daily_locked': False,
                 'request_daily_scrolled': False}

# nhóm ảnh BlueStacks 13/12 (Lv. 12-19) và 17/12 (đủ 15 cỡ, calib/NOTES.md) -> quyết định phải có ở mọi cỡ 16:9 của
# nhóm. Chỉ kiểm cỡ 16:9 (bs_files): bản PC chạy giả lập qua ADB chỉ nhận màn hình 16:9 (ready_emulator) và thu ảnh về
# khung chuẩn bằng cách co giãn (AdbGame.capture); các cỡ 4:3 / 16:10 / 20:9 / 21:9 là việc của bản Android
# (NativeBsFramesTest.kt, có cắt dải đen / cột giữa riêng). Cờ bấm (TAP_FLAGS) phải False trừ khi ghi khác; 'arrows' là
# số mũi tên giá, 'tired' là Artena mệt / vòng thể lực cạn (FEVER đủ 100% mà mệt thì bot không bấm FEVER).
BS_GROUPS = {
    'challenge_failed': {'screen': 'challenge_failed'},
    'challenge_success': {'screen': 'challenge_success'},
    'challenge_popup_ready': {'screen': 'challenge', 'challenge_button': 'lit'},
    'level_up_new_crafting': {'screen': 'levelup'},
    'challenge_battle': {'screen': 'challenge_run'},
    # 17/12: popup Challenge 3/4 (nút tắt), Storage, Crafting Info
    'challenge_popup': {'screen': 'challenge', 'challenge_button': 'off'},
    'storage': {'screen': 'storage', 'sell_all_ready': True},
    'crafting_info': {'screen': 'crafting'},
    # bảng Upgrade 17/12: đầu trái 5 thẻ có mũi tên; đầu phải còn 2 thẻ mua được (thẻ trái bị cắt nửa) cạnh thẻ khoá và
    # Auto Forging "Upgrade Complete"; đầu phải không còn mũi tên; mọi thẻ "Unlocks at Lv." (cấp thấp)
    'upgrade_affordable': {'screen': 'upgrade', 'arrows': 5},
    'upgrade_affordable_2': {'screen': 'upgrade', 'arrows': 5},
    'upgrade_affordable_locked_complete': {'screen': 'upgrade', 'arrows': 2},
    'upgrade_locked_complete': {'screen': 'upgrade', 'arrows': 0},
    'upgrade_all_locked': {'screen': 'upgrade', 'arrows': 0},
    # Lv. 71 (17/12): mọi thẻ còn giá đều đỏ (chưa đủ tiền), sau đó thẻ khoá rồi Complete; _locked: giá đỏ cạnh thẻ khoá.
    # Chữ giá đỏ không phải mũi tên cam (forge.ARROW_GREEN): không thẻ nào bị bấm mua
    'upgrade_unaffordable': {'screen': 'upgrade', 'arrows': 0},
    'upgrade_unaffordable_locked': {'screen': 'upgrade', 'arrows': 0},
    # popup Request 17/12 (dấu "Complete" của thẻ trái nhất: REQUEST_KINDS)
    'request_daily_scrolled': {'screen': 'request', 'request_daily_tab': True, 'request_dots': []},
    'request_daily_claimable': {'screen': 'request', 'request_daily_tab': True,
                                'request_dots': [161, 319, 477, 635, 794]},
    'request_daily_all_complete': {'screen': 'request', 'request_daily_tab': True, 'request_dots': []},
    # màn Rèn 17/12. Không có việc gì (FEVER đang nạp, 1/4, không mũi tên / chấm / Mission)
    'main_fever_charging': {'screen': 'main', 'challenge_dots': 1, 'upgrade_badge': False},
    # FEVER 100% nhưng Artena mệt: thấy FEVER đủ mà không bấm (chỉ nhận Mission)
    'main_artena_tired': {'screen': 'main', 'fever_ready': True, 'tired': True, 'mission_claimable': True},
    'main_exchange_n_mission_done': {'screen': 'main', 'mission_claimable': True, 'upgrade_badge': False},
    'main_upgrade_arrow_exchange_n_mission_done': {'screen': 'main', 'challenge_dots': 3, 'upgrade_badge': True,
                                                   'mission_claimable': True},
    # Artena mệt theo từng ảnh: BS_TIRED
    'main_n_badges_request_dot_fever_ready_mission_done': {'screen': 'main', 'challenge_dots': 3, 'fever_ready': True,
                                                           'mission_claimable': True, 'request_dot': True,
                                                           'upgrade_badge': False},
    'main_upgrade_arrow_exchange_n_storage_full_fever_ready_mission_done': {'screen': 'main', 'storage_full': True,
                                                                            'upgrade_badge': True, 'fever_ready': True,
                                                                            'mission_claimable': True},
    # dòng "không còn chỗ" hiện trên màn Rèn lúc kho đầy: huy hiệu "Full" vẫn thấy (bán), dòng số đồ bị che. LỖ HỔNG ĐÃ
    # BIẾT: FEVER thật ra đủ 100% ở mọi cỡ, nhưng tia lửa của hiệu ứng "sẵn sàng" vắt qua chữ "100%" (fever_100 0.75-0.84,
    # ngưỡng 0.88) nên fever_ready False; bot bán trước rồi bấm FEVER ở khung sau. Đọc được thì sửa thành fever_ready True
    'main_storage_full_toast_no_space': {'screen': 'main', 'storage_full': True, 'upgrade_badge': True,
                                         'mission_claimable': True, 'challenge_dots': 3},
    # kho 10-11/14 (lò vẫn rèn giữa các lần chụp: không so số kho), 4/4 chấm Challenge, chấm đỏ Request
    'main_challenge_open_request_dot': {'screen': 'main', 'challenge_dots': 4, 'upgrade_badge': True,
                                        'request_dot': True},
    'main_request_dot': {'screen': 'main', 'request_dot': True},
    # đang FEVER, 13/12 (chỉ có 1920x1080 là 16:9; các cỡ khác của nhóm đều rộng hơn 16:9, chỉ bản Android kiểm)
    'main_fever_active_7': {'screen': 'main', 'fever_active': True, 'mission_claimable': True, 'request_dot': True},
    # đang FEVER, 17/12 đủ 15 cỡ (1920x1080 chụp ở lượt sau: 3/4 và mũi tên Upgrade, nên không kiểm chấm / mũi tên)
    'main_fever_active': {'screen': 'main', 'fever_active': True, 'mission_claimable': True},
    # tài khoản Lv. 70 (17/12, đủ 15 cỡ): kho đầy 1970/1970 (4 chữ số), 4/4, Mission xong (thưởng vàng), huy hiệu "N"
    # trên Upgrade (không phải mũi tên cam), không chấm Request, FEVER chưa 100%; popup kho đầy lưới 12 món, Sell All sáng
    'main_n_badges_challenge_open_storage_full_many_items_mission_gold': {
        'screen': 'main', 'storage_count': (1970, 1970), 'storage_full': True, 'challenge_dots': 4,
        'mission_claimable': True, 'upgrade_new': True, 'upgrade_badge': False},
    'storage_full_many_items': {'screen': 'storage', 'sell_all_ready': True, 'tap_close': (479, 520)},
}
# Artena mệt (vòng thể lực cạn hoặc dưới ~1/4: FEVER đủ 100% cũng không bấm), theo từng ảnh 16:9 (đọc 17/12, so với ảnh;
# main_artena_tired: 'tired' ở mọi cỡ trong BS_GROUPS):
# main_n_badges_request_dot_fever_ready_mission_done: chân dung mờ (cạn thể lực) ở 1440x810, 1512x1080, 1800x1080 và hơi
# mờ ở 2520x1080, sáng ở các cỡ khác (trong số cỡ 16:9 chỉ có 1440x810; các cỡ khác: NativeBsFramesTest.kt); kho đầy che
# bong bóng thể lực nên main_upgrade_arrow_exchange_n_storage_full_fever_ready_mission_done đọc là mệt ở mọi cỡ (bot bán
# trước, không bấm FEVER); main_fever_charging: vòng thể lực lên xuống giữa các cỡ (1280x720 chân dung mờ; 960x540 vòng
# trông cạn nhưng viền nhạt vẫn tính là xanh nên không mệt: đọc đáng ngờ, vô hại khi FEVER chưa đủ)
BS_TIRED = {
    'main_n_badges_request_dot_fever_ready_mission_done': {'960x540': False, '1280x720': False, '1440x810': True,
                                                           '1600x900': False, '1920x1080': False},
    'main_upgrade_arrow_exchange_n_storage_full_fever_ready_mission_done':
        dict.fromkeys(('960x540', '1280x720', '1440x810', '1600x900', '1920x1080'), True),
    'main_fever_charging': {'960x540': False, '1280x720': True, '1440x810': False, '1600x900': False,
                            '1920x1080': False},
}
# vòng FEVER 100% của màn Rèn vẫn thấy qua lớp tối của popup Challenge / Storage (17/12): bot chỉ bấm FEVER trên màn
# Rèn (next_job), nên trên các popup này fever_ready không phải cờ bấm, không kiểm
BS_POPUP_FEVER = ('challenge_popup', 'storage')
# ảnh chụp giữa lúc chuyển cảnh (đoạn mở đầu và đếm 3-2-1 của Challenge): không có màn hình cố định, chỉ kiểm không có
# cờ bấm nào bật. challenge_retry_confirm (hộp thoại "Promotion Challenge again?" Cancel / Confirm): screen() vẫn đọc
# 'covered'; chỉ vòng chính bấm Confirm, trong khoảng chờ ngay sau cú bấm Retry của chính tool (Vision.retry_confirm,
# kiểm ở tests/test_vision.py; chưa có ảnh 16:9 nên ở đây thường SKIP)
BS_TRANSITIONS = ('challenge_intro', 'challenge_countdown_1', 'challenge_retry_confirm')
# hai khung bảng Upgrade đứng yên cách nhau 1 s (17/12, 1920x1080 và 2400x1080): không thẻ nào bị coi là vừa đổi
# (forge.card_changed) ở bất kỳ hoành độ nào của hàng thẻ
UPGRADE_IDLE = ('upgrade_idle_00', 'upgrade_idle_01')
# Steam 13/12: màn Rèn có Mission xong, thưởng vàng (kho 901 / 902 của 1415: lò rèn thêm một món giữa hai lần chụp)
MISSION_GOLD = 'main_mission_done_gold'


def bs_files(kind):
    """{cỡ: đường dẫn tương đối} của các ảnh 16:9 của nhóm `kind` trong calib/epic_seven_1.0.1053 (tên
    <kind>_<rộng>x<cao>.png): chỉ các cỡ bản PC nhận khi chạy giả lập (ready_emulator)."""
    folder = os.path.join(c.CALIB, NATIVE_BS)
    out = {}
    for f in sorted(os.listdir(folder)):
        size = f[len(kind) + 1:-4]
        if f.startswith(kind + '_') and f.endswith('.png') and size.count('x') == 1 and size.replace('x', '').isdigit():
            w, h = (int(n) for n in size.split('x'))
            if w * 9 == h * 16:
                out[size] = os.path.join(NATIVE_BS, f)
    return out


def pc_frame(rel):
    """Ảnh calib 16:9 thu về khung chuẩn như bản PC chụp qua ADB (AdbGame.capture: co giãn về BASE_W x BASE_H)."""
    return build_assets.to_base(forge.imread(os.path.join(c.CALIB, rel)))


def check_bs_groups(v):
    """Các nhóm ảnh BlueStacks mới (BS_GROUPS, BS_TRANSITIONS): đúng màn hình và quyết định ở mọi cỡ 16:9. Thiếu nhóm
    (bản calib cũ hơn) thì bỏ qua nhóm đó."""
    results = []
    for kind, want in BS_GROUPS.items():
        got = {}
        for size, rel in bs_files(kind).items():
            img = pc_frame(rel)
            got[size] = {**decisions(v, img), 'tired': v.artena_tired(img), 'upgrade_new': v.upgrade_new(img)}
        if not got:
            print(f'SKIP calib/{NATIVE_BS}/{kind}_*.png: no 16:9 frame (other sizes: Android test only)')
            continue
        taps = [k for k in TAP_FLAGS if not (k == 'fever_ready' and kind in BS_POPUP_FEVER)]
        ok = all(all(len(d[k]) == n if k == 'arrows' else d[k] == n for k, n in want.items())
                 and all(d[k] == want.get(k, False) for k in taps) for d in got.values())
        tired = {s: (t, got[s]['tired']) for s, t in BS_TIRED.get(kind, {}).items() if s in got}
        if tired:
            ok &= all(t == r for t, r in tired.values())
            want = {**want, 'tired': {s: t for s, (t, _) in tired.items()}}
        results.append((f'BlueStacks {kind}: {len(got)} sizes (16:9) -> {want}', ok,
                        '' if ok else ' | '.join(f'{s}: {d}' for s, d in got.items())))
    # bảng Upgrade đứng yên: hai khung cách 1 s, cùng cỡ (cỡ 16:9; 2400x1080: NativeBsFramesTest.kt)
    pairs = {}
    for size in bs_files(UPGRADE_IDLE[0]):
        a, b = (pc_frame(f'{NATIVE_BS}/{k}_{size}.png') for k in UPGRADE_IDLE)
        pairs[size] = (v.screen(a), v.screen(b),
                       [ax for ax in range(60, forge.BASE_W - 40, 24) if forge.card_changed(a, b, ax)])
    if not pairs:
        print(f'SKIP calib/{NATIVE_BS}/{UPGRADE_IDLE[0]}_*.png not found')
    else:
        results.append((f'BlueStacks still Upgrade panel 1 s apart ({", ".join(pairs)}): no card counts as changed',
                        all(p == ('upgrade', 'upgrade', []) for p in pairs.values()), str(pairs)))
    for kind in BS_TRANSITIONS:
        got = {size: decisions(v, pc_frame(rel)) for size, rel in bs_files(kind).items()}
        if not got:
            print(f'SKIP calib/{NATIVE_BS}/{kind}_*.png: no 16:9 frame (other sizes: Android test only)')
            continue
        ok = all(not any(d[k] for k in TAP_FLAGS) and d['challenge_button'] is None
                 and d['screen'] in (None, 'covered') for d in got.values())
        results.append((f'BlueStacks {kind} (animation / unknown popup): {len(got)} sizes (16:9), no screen, nothing to '
                        'tap', ok, '' if ok else ' | '.join(f'{s}: {d}' for s, d in got.items())))
    return results


def decisions(v, img):
    scr = v.screen(img)
    d = {'screen': scr, 'popup': v.popup(img), 'storage_count': v.storage_count(img),
         'storage_full': v.storage_full(img), 'challenge_dots': v.challenge_dots(img),
         'upgrade_badge': v.upgrade_badge(img), 'fever_ready': v.fever_ready(img), 'fever_active': v.fever_active(img),
         'mission_claimable': v.mission_claimable(img), 'request_dot': v.request_dot(img),
         'sell_all_ready': v.sell_all_ready(img), 'request_daily_tab': v.request_daily_tab(img),
         'request_complete': v.request_leftmost_complete(img),
         'tap_close': v.tap_close_point(img)}
    d['arrows'] = v.price_arrows(img) if scr == 'upgrade' else []
    d['request_dots'] = v.request_claimable_dots(img) if scr == 'request' else []
    d['challenge_button'] = v.challenge_button(img) if scr == 'challenge' else None
    return d


def close(a, b):
    """Hai điểm / hai danh sách điểm (hoặc hoành độ) lệch nhau tối đa 2 px."""
    if a is None or b is None:
        return a is b
    if isinstance(a, list):
        return len(a) == len(b) and all(close(x, y) for x, y in zip(a, b))
    if isinstance(a, int):
        return abs(a - b) <= 2
    return all(abs(x - y) <= 2 for x, y in zip(a, b))


def same(ds):
    """Mọi cỡ cho cùng quyết định; điểm (Tap to close, mũi tên, chấm Request) lệch nhau tối đa 2 px."""
    points = ('tap_close', 'arrows', 'request_dots')
    first = ds[0]
    return all(all(close(d[k], first[k]) if k in points else d[k] == first[k] for k in first) for d in ds[1:])


def corners(point, spread):
    (x, y), (sx, sy) = point, spread
    return [(x + dx, y + dy) for dx in (-sx, 0, sx) for dy in (-sy, 0, sy)]


def main():
    results = []
    native = os.path.join(c.CALIB, build_assets.NATIVE)
    paths = {(s, z): f'{build_assets.NATIVE}/{s}_{z}.png' for s in WANT for z in build_assets.NATIVE_SIZES}
    if os.environ.get('IF_TEST_NO_CALIB') or not all(os.path.isfile(os.path.join(c.CALIB, p)) for p in paths.values()):
        print(f'SKIP calib/{os.path.basename(native)} not found: multi-size checks skipped')
        return True
    v = forge.Vision()
    held_out = [p for p in paths.values() if p in build_assets.DIGIT_SOURCES and '1440x810' in p]
    results.append(('1440x810 frames are not digit samples (read as unseen frames)', not held_out, str(held_out)))
    for screen, want in WANT.items():
        frames = [build_assets.keep_aspect(paths[screen, z]) for z in build_assets.NATIVE_SIZES]
        sizes = all(img.shape[:2] == (forge.BASE_H, forge.BASE_W) for img in frames)
        ds = [decisions(v, img) for img in frames]
        d = ds[0]
        ok = all(len(d[k]) == n if k == 'arrows' else d[k] == n for k, n in want.items())
        ok &= all(d[k] == want.get(k, False) for k in TAP_FLAGS)
        results.append((f'{screen}: {len(frames)} window sizes -> same decisions, right screen', sizes and ok and same(ds),
                        '' if ok and same(ds) else ' | '.join(str(x) for x in ds)))

    # BlueStacks, tài khoản Lv. 5 (1280x720)
    early = os.path.join(NATIVE_BS, 'main_exchange_fever_locked_1280x720.png')
    request = os.path.join(NATIVE_BS, 'request_daily_locked_1280x720.png')
    if not all(os.path.isfile(os.path.join(c.CALIB, p)) for p in (early, request)):
        print(f'SKIP calib/{NATIVE_BS} not found: BlueStacks checks skipped')
        return c.report(results)
    img = build_assets.keep_aspect(early)
    d = decisions(v, img)
    results.append(('BlueStacks Lv. 5 main (Exchange / FEVER / skills locked): main screen, nothing to tap',
                    d['screen'] == 'main' and d['storage_count'] in ((2, 4), None) and d['challenge_dots'] == 0
                    and not (d['fever_ready'] or d['mission_claimable'] or d['request_dot'] or d['storage_full']),
                    str(d)))
    taps = {'storage': forge.STORAGE_TAP, 'upgrade_btn': forge.UPGRADE_BTN, 'challenge_label': forge.CHALLENGE_LABEL,
            'fever': forge.FEVER_TAP, 'mission': forge.MISSION_TAP, 'request_btn': forge.REQUEST_TAP}
    # nút bị khoá: chỉ FEVER nằm dưới một điểm bấm, và FEVER chỉ được bấm khi fever_ready (ở đây False). Các nút khoá khác
    # (Exchange, kỹ năng) nằm trong vùng cấm bấm
    hit = [(name, lock) for name, point in taps.items() if name != 'fever'
           for p in corners(point, forge.SPREAD[name]) for lock, (lx, ly) in LOCKS.items()
           if (p[0] - lx) ** 2 + (p[1] - ly) ** 2 <= LOCK_R ** 2]
    zones = {lock: forge.forbidden_zone(p, 'main') for lock, p in LOCKS.items()}
    results.append(('BlueStacks Lv. 5 main: no tap point on a locked button; locked Exchange / skills are no-click areas',
                    not hit and zones['exchange'] == 'exchange' and zones['skill 1'] == zones['skill 2'] == 'skills'
                    and not d['fever_ready'], f'{hit} {zones}'))
    img = build_assets.keep_aspect(request)
    d = decisions(v, img)
    results.append(('BlueStacks Request (locked "Unlocks at Lv." cards, unfinished 0/12): no card to claim',
                    d['screen'] == 'request' and d['request_daily_tab'] and d['request_dots'] == [], str(d)))

    # dấu "Complete" của thẻ trái nhất (popup Request) ở mọi cỡ 16:9 BlueStacks: đúng khi mọi thẻ đã nhận, sai khi thẻ
    # trái nhất còn chấm / chưa xong / khoá (thẻ vừa nhận đã dời về cuối danh sách). Các cỡ khác: NativeBsFramesTest.kt
    for kind, want in REQUEST_KINDS.items():
        got = {}
        for size, rel in bs_files(kind).items():
            img = pc_frame(rel)
            got[size] = (v.screen(img), v.request_leftmost_complete(img))
        if not got:
            print(f'SKIP calib/{NATIVE_BS}/{kind}_*.png: no 16:9 frame (other sizes: Android test only)')
            continue
        results.append((f'BlueStacks {kind}: {len(got)} sizes (16:9) -> Request popup, leftmost "Complete" = {want}',
                        all(g == ('request', want) for g in got.values()), str(got)))
    results += check_bs_groups(v)

    # Steam: Mission xong (thưởng vàng) ở 4 cỡ cửa sổ -> màn Rèn, bấm được thẻ Mission, không có cú bấm nào khác
    gold = {z: f'{build_assets.NATIVE}/{MISSION_GOLD}_{z}.png' for z in build_assets.NATIVE_SIZES}
    if all(os.path.isfile(os.path.join(c.CALIB, p)) for p in gold.values()):
        ds = {z: decisions(v, build_assets.keep_aspect(p)) for z, p in gold.items()}
        ok = all(d['screen'] == 'main' and d['mission_claimable'] and d['challenge_dots'] == 4
                 and d['storage_count'] in ((901, 1415), (902, 1415))
                 and not (d['fever_ready'] or d['request_dot'] or d['storage_full']) for d in ds.values())
        results.append((f'{MISSION_GOLD}: {len(ds)} window sizes -> main, Mission claimable, nothing else to tap', ok,
                        '' if ok else ' | '.join(f'{z}: {d}' for z, d in ds.items())))
    else:
        print(f'SKIP calib/{build_assets.NATIVE}/{MISSION_GOLD}_*.png not found')
    return c.report(results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
