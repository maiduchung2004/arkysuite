"""Cùng một màn hình chụp gốc ở 5 cỡ 16:9 (calib/epic_seven_1.0.1053: 960x540, 1280x720, 1440x810, 1600x900, 1920x1080),
thu về khung chuẩn như bot chụp, phải cho cùng quyết định: màn hình shop / popup, danh sách ở đầu / cuối, số vàng /
Skystone, các dòng tìm thấy (y nút Buy lệch nhau tối đa 2px), và góc ô bấm ngẫu nhiên (80%) của mọi nút nằm trên nút.
Thêm ảnh BlueStacks (calib/epic_seven_1.0.1053, shop_*_stone5, 5 cỡ 16:9): vàng 9 chữ số, Skystone 5 chữ số;
ảnh tablet *_<W>x1080 (W 1512 / 1620 / 1726 / 1800, hình 16:9 giữa hai dải trên / dưới); và ảnh sau refresh
(shop_top_after_refresh_*: 1920x1080 thu về các cỡ 16:9, tablet có / không có bảng nổi bên trái).
Không có ảnh gốc (calib/ không công khai) thì bỏ qua."""
import os
import sys

import cv2
import numpy as np

from _common import CALIB, e7bot, load_frame, report
from build_assets import GAME_COMMON_CALIB, NATIVE, NATIVE_SIZES, NATIVE_TRUTH, simulate_window, to_base

SCREENS = ('shop_top_fp', 'shop_bottom', 'popup_buy_friendship', 'popup_refresh')
NATIVE_BS = 'epic_seven_1.0.1053'                  # ảnh chuẩn đa cỡ (11 cỡ; bản PC kiểm các cỡ 16:9)
BS_16_9 = ('960x540', '1280x720', '1440x810', '1600x900', '1920x1080')
STONE5 = (206554924, 19065)                          # vàng / Skystone trên ảnh shop_*_stone5_*
TABLET_W = (1512, 1620, 1726, 1800)                  # ảnh *_<W>x1080
TABLET_SIM_W = (1280, 1440, 1500, 1600)              # hình 16:9 của ảnh 1800 thu về các bề rộng này (tablet khác cỡ)
# nhóm ảnh tablet -> (vàng, Skystone), vật phẩm {key: [(y nút Buy, còn hàng)]} (đọc bằng mắt trên ảnh)
TABLET = {
    'shop_top_fp': ((210685606, 19342), {'friendship': [(231, True)]}),
    'shop_bottom': ((210685606, 19342), {}),
    'shop_top_mystic': ((210281606, 19264), {'mystic': [(231, True)]}),
    'shop_top_mystic_sold': ((210001606, 19264), {'mystic': [(231, False)]}),
    'shop_bottom_fp': ((210001606, 19255), {'friendship': [(395, True)]}),
    'shop_bottom_fp_sold': ((209983606, 19255), {'friendship': [(395, False)]}),
    'shop_bottom_covenant': ((210465606, 19285), {'covenant': [(395, True)]}),
    'shop_bottom_covenant_sold': ((210281606, 19285), {'covenant': [(395, False)]}),
    'shop_bottom_fp_covenant': ((209413606, 18964), {'covenant': [(286, True)], 'friendship': [(177, True)]}),
    'shop_bottom_fp_covenant_sold': ((209211606, 18964), {'covenant': [(286, False)], 'friendship': [(177, False)]}),
    # 13/12, chạy thật APK ở tablet 1512x1080: sau 3 lần refresh bot dừng vì không đọc được vàng 205,452,924 (chữ số "5"
    # thứ hai chỉ cách "6" 0.002-0.009 ở k-NN). panel_*: bảng nổi của tool nằm bên trái (đang chạy / đã dừng)
    'shop_top_after_refresh': ((205452924, 18984), {}),
    'shop_top_panel_running': ((205452924, 18993), {}),
    'shop_top_panel_stopped': ((205452924, 18984), {}),
}
TABLET_SIZES = {                                     # nhóm không có đủ TABLET_W: các bề rộng có ảnh (lớn nhất ở cuối)
    'shop_top_after_refresh': (1512, 1620, 1728, 1800),
    'shop_top_panel_running': (1512,),
    'shop_top_panel_stopped': (1512,),
}
# 13/12, APK chạy thật 5 refresh mỗi cỡ (một ảnh mỗi cỡ, chỉ kiểm vàng / Skystone): bảng nổi đang chạy, lời thoại
# của thương nhân che giữa màn hình. Ảnh rộng hơn 16:9 (2160-2520) chỉ bản Android đọc (NativeBsFramesTest)
LIVE_TABLET = {
    'shop_live_running_1440x1080': (205128924, 18912),
    'shop_live_running_b_1728x1080': (205200924, 18927),
    'shop_live_bubble_c_1620x1080': (205074924, 18897),
}
AFTER_REFRESH = (205452924, 18984)                   # vàng / Skystone trên ảnh shop_top_after_refresh_1920x1080
AFTER_REFRESH_W = (960, 1024, 1280, 1366, 1440, 1600)  # ảnh 1920x1080 thu về các cỡ cửa sổ 16:9 này


def corners(cx, cy, w, h):
    """4 góc ô bấm ngẫu nhiên TAP_BOX quanh tâm nút (cx, cy), cỡ w x h (điểm ảnh nằm trong ô)."""
    dx, dy = w * e7bot.TAP_BOX / 2, h * e7bot.TAP_BOX / 2
    return [(int(x), int(y)) for x in (cx - dx, cx + dx - 0.01) for y in (cy - dy, cy + dy - 0.01)]


def on_button(img, box, colour):
    """Mọi góc ô bấm của nút `box` (cx, cy, w, h) có màu của nút: green (Buy / Refresh), blue (Confirm), brown (Cancel)."""
    for x, y in corners(*box):
        b, g, r = (int(v) for v in img[y, x])
        if not {'green': g - max(r, b) > 8, 'blue': b - r > 20, 'brown': r - b > 8}[colour]:
            return False
    return True


def decisions(v, bot, img, screen):
    d = {'is_shop': v.is_shop(img), 'covered': v.is_shop_covered(img), 'buy_popup': v.is_buy_popup(img),
         'refresh_popup': v.is_refresh_popup(img), 'connection_error': v.is_connection_error(img)}
    if screen.startswith('shop_'):
        d['list'] = v.list_position(img)
        d['resources'] = v.read_resources(img)
        d['rows'] = sorted(bot.row_states(img).items())
        d['items'] = {k: [(by, bool(a)) for _, by, a in v.find_item(img, k)] for k in e7bot.ITEMS}
        cx, dy, w, h = e7bot.BUY_ROW_BOX
        d['buy_row_boxes'] = all(on_button(img, (cx, by + dy, w, h), 'green') for by, _ in d['rows'])
        d['refresh_box'] = on_button(img, e7bot.BUTTON_BOXES[e7bot.REFRESH_BTN], 'green')
    if screen == 'popup_buy_friendship':
        d['popup_friendship'] = v.popup_item_score(img, 'friendship') >= e7bot.POPUP_ITEM_THRESHOLD
        d['popup_others'] = [k for k in e7bot.ITEMS if k != 'friendship'
                             and v.popup_item_score(img, k) >= e7bot.POPUP_ITEM_THRESHOLD]
        d['buttons'] = (on_button(img, e7bot.BUTTON_BOXES[e7bot.BUY_CONFIRM], 'green')
                        and on_button(img, e7bot.BUTTON_BOXES[e7bot.BUY_CANCEL], 'brown'))
    if screen == 'popup_refresh':
        d['buttons'] = (on_button(img, e7bot.BUTTON_BOXES[e7bot.REFRESH_CONFIRM], 'blue')
                        and on_button(img, e7bot.BUTTON_BOXES[e7bot.REFRESH_CANCEL], 'brown'))
    return d


def same(ds):
    """Mọi cỡ cho cùng quyết định; y của các dòng (nút Buy) lệch nhau tối đa 2px."""
    first = ds[0]
    for d in ds[1:]:
        for k, val in first.items():
            if k in ('rows', 'items'):
                continue
            if d[k] != val:
                return False
        if [a for _, a in d.get('rows', [])] != [a for _, a in first.get('rows', [])]:
            return False
        if any(abs(a[0] - b[0]) > 2 for a, b in zip(d.get('rows', []), first.get('rows', []))):
            return False
        for k, hits in first.get('items', {}).items():
            other = d['items'][k]
            if len(other) != len(hits) or any(a[1] != b[1] or abs(a[0] - b[0]) > 2 for a, b in zip(other, hits)):
                return False
    return True


def main():
    results = []
    paths = {(s, z): os.path.join(CALIB, NATIVE, f'{s}_{z}.png') for s in SCREENS for z in NATIVE_SIZES}
    v = e7bot.Vision()
    bot = e7bot.ShopBot.__new__(e7bot.ShopBot)
    bot.vision = v
    steam = {}
    if not all(os.path.isfile(p) for p in paths.values()):
        print('  (bỏ qua: không có đủ ảnh gốc calib/epic_seven_1.0.1053)')
        return report(results + check_stone5(v, bot, steam) + check_tablet(v, bot) + check_live_tablet(v)
                      + check_date_changed(v) + check_after_refresh(v, bot))
    truth = next(iter(NATIVE_TRUTH.values()))
    for screen in SCREENS:
        frames = [load_frame(paths[screen, z]) for z in NATIVE_SIZES]
        ds = [decisions(v, bot, img, screen) for img in frames]
        sizes = all(img.shape[:2] == (e7bot.BASE_H, e7bot.BASE_W) for img in frames)
        d = ds[0]
        if screen.startswith('shop_'):
            fp = d['items']['friendship']
            want = (d['is_shop'] and not d['covered'] and not d['buy_popup'] and not d['refresh_popup']
                    and d['list'] == ('top' if screen.startswith('shop_top') else 'bottom') and d['resources'] == truth and len(d['rows']) == 4
                    and all(a for _, a in d['rows']) and d['buy_row_boxes'] and d['refresh_box']
                    and not d['items']['covenant'] and not d['items']['mystic']
                    and (fp == [(fp[0][0], True)] if screen.startswith('shop_top') else fp == []))
        elif screen == 'popup_buy_friendship':
            want = (d['covered'] and d['buy_popup'] and not d['refresh_popup'] and not d['connection_error']
                    and d['popup_friendship'] and not d['popup_others'] and d['buttons'])
        else:
            want = (d['covered'] and d['refresh_popup'] and not d['buy_popup'] and not d['connection_error']
                    and d['buttons'])
        results.append((f'{screen}: {len(frames)} cỡ cửa sổ -> cùng quyết định, đúng màn hình',
                        sizes and want and same(ds), '; '.join(str(x) for x in ds) if not (want and same(ds)) else ''))
        steam['shop_top' if screen == 'shop_top_fp' else screen] = d
    results += check_stone5(v, bot, steam)
    results += check_tablet(v, bot)
    results += check_live_tablet(v)
    results += check_date_changed(v)
    results += check_after_refresh(v, bot)
    return report(results)


def check_stone5(v, bot, steam):
    """Ảnh BlueStacks 13/12 của tài khoản thứ hai (vàng 9 chữ số, Skystone 5 chữ số: số dài nhất trên thanh tài nguyên):
    đọc đúng 206,554,924 vàng và 19,065 Skystone ở mọi cỡ 16:9, và các dòng / nút Buy / vật phẩm đọc như ảnh Steam cùng
    vị trí danh sách (`steam`: quyết định của ảnh Steam 960x540). Chỉ kiểm cỡ 16:9: bản PC chụp cửa sổ Steam 16:9 (ảnh
    4:3 / 16:10 có dải đen, ảnh rộng hơn 16:9 chỉ bản Android đọc, xem NativeBsFramesTest)."""
    results = []
    for screen in ('shop_top', 'shop_bottom'):
        kind = f'{screen}_stone5'
        paths = {z: os.path.join(CALIB, NATIVE_BS, f'{kind}_{z}.png') for z in BS_16_9}
        if not all(os.path.isfile(p) for p in paths.values()):
            print(f'  (bỏ qua: không có ảnh calib/{NATIVE_BS}/{kind}_*.png)')
            continue
        ds = [decisions(v, bot, load_frame(p), screen) for p in paths.values()]
        d = ds[0]
        want = (d['is_shop'] and not d['covered'] and d['list'] == screen[5:] and d['resources'] == STONE5
                and len(d['rows']) == 4 and all(a for _, a in d['rows']) and d['buy_row_boxes'] and d['refresh_box'])
        # vật phẩm của lượt hàng này: Friendship Points ở dòng 1 (đầu danh sách), không có gì ở cuối danh sách
        fp = [(122, True)] if screen == 'shop_top' else []
        want = want and d['items'] == {'covenant': [], 'mystic': [], 'friendship': fp}
        ref = steam.get(screen)
        if ref is not None:
            # cùng dòng (y nút Buy lệch tối đa 2px) như ảnh Steam (lượt hàng khác nên không so vật phẩm)
            keep = ('is_shop', 'covered', 'buy_popup', 'refresh_popup', 'list', 'rows', 'buy_row_boxes', 'refresh_box')
            want = want and same([{k: ref[k] for k in keep}, {k: d[k] for k in keep}])
        results.append((f'BlueStacks {kind}: {len(ds)} cỡ 16:9 -> vàng / Skystone {STONE5}, dòng như ảnh Steam',
                        want and same(ds), '; '.join(f'{z}: {x}' for z, x in zip(paths, ds)) if not (want and same(ds)) else ''))
    return results


def band_16_9(img):
    """Hình 16:9 ở giữa ảnh tablet (bỏ hai dải trên / dưới). Bot PC chụp qua ADB thu cả ảnh về khung chuẩn, không cắt dải
    này (bản PC chỉ hỗ trợ cửa sổ / màn hình 16:9); test cắt để kiểm bộ đọc ở cỡ chữ của hình 16:9 rộng W px."""
    h, w = img.shape[:2]
    ch = round(w * 9 / 16)
    y0 = (h - ch) // 2
    return img[y0:y0 + ch]


def check_tablet(v, bot):
    """Ảnh BlueStacks tablet 13/12 (hình 16:9 rộng 1512-1800px): đọc đúng vàng / Skystone, danh sách, vật phẩm còn / đã mua
    ở mọi cỡ. 13/12: ở cỡ 1512 chữ số "5" của vàng chỉ cách "6" 0.016-0.020 (< ocr.NumberReader.MIN_MARGIN) nên vàng không
    đọc được ở 5/7 nhóm; giờ bộ đọc 2 đọc ra đúng cùng số thì nhận (AGREE_MARGIN). Thêm: hình 16:9 của ảnh 1800 thu về
    TABLET_SIM_W (như tablet khác cỡ) cũng đọc cùng vàng / Skystone (nhóm chỉ có vài cỡ: ảnh lớn nhất của nhóm, chỉ
    các bề rộng nhỏ hơn ảnh đó).
    13/12 sau refresh (205,452,924): ở cỡ 1512 / 1800 chữ số "5" thứ hai của vàng chỉ cách "6" 0.002-0.009 ở k-NN (dưới
    AGREE_MARGIN) nên vàng không đọc được; giờ nhận khi bộ đọc 2 đọc cùng số và chữ số đó cách ít nhất GLYPH_SURE."""
    results = []
    for kind, (money, items) in TABLET.items():
        widths = TABLET_SIZES.get(kind, TABLET_W)
        paths = {w: os.path.join(CALIB, NATIVE_BS, f'{kind}_{w}x1080.png') for w in widths}
        if not all(os.path.isfile(p) for p in paths.values()):
            print(f'  (bỏ qua: không có ảnh calib/{NATIVE_BS}/{kind}_*.png)')
            continue
        raw = {w: cv2.imdecode(np.fromfile(p, dtype=np.uint8), cv2.IMREAD_COLOR) for w, p in paths.items()}
        screen = 'shop_top' if kind.startswith('shop_top') else 'shop_bottom'
        ds = [decisions(v, bot, to_base(band_16_9(img)), screen) for img in raw.values()]
        d = ds[0]
        free = [a for _, a in d['rows']]
        want = (d['is_shop'] and not d['covered'] and not d['buy_popup'] and not d['refresh_popup']
                and d['list'] == screen[5:] and d['resources'] == money and len(d['rows']) == 4
                and d['buy_row_boxes'] == all(free) and d['refresh_box']
                and d['items'] == {k: items.get(k, []) for k in e7bot.ITEMS})
        src = band_16_9(raw[widths[-1]])
        sims = [v.read_resources(simulate_window(src, w)) for w in TABLET_SIM_W if w < widths[-1]]
        ok = want and same(ds) and all(r == money for r in sims)
        results.append((f'BlueStacks {kind}: {len(ds)} cỡ tablet + {len(sims)} cỡ thu nhỏ -> vàng / Skystone {money}, '
                        f'vật phẩm đúng', ok,
                        '' if ok else '; '.join(f'{w}: {x}' for w, x in zip(paths, ds)) + f' | thu nhỏ {sims}'))
    return results


def check_live_tablet(v):
    """Ảnh APK chạy thật 13/12 ở 4:3 / 3:2 / 16:10 (LIVE_TABLET): hình 16:9 giữa hai dải đọc đúng vàng / Skystone."""
    results = []
    for name, money in LIVE_TABLET.items():
        path = os.path.join(CALIB, NATIVE_BS, f'{name}.png')
        if not os.path.isfile(path):
            print(f'  (bỏ qua: không có ảnh calib/{NATIVE_BS}/{name}.png)')
            continue
        img = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)
        got = v.read_resources(to_base(band_16_9(img)))
        results.append((f'BlueStacks {name}: vàng / Skystone {money}', got == money, '' if got == money else f'đọc {got}'))
    return results


def check_date_changed(v):
    """Popup "Date Changed" của game lúc sang ngày mới (13/12, che danh sách, cỡ 16:9): không phải danh sách, popup mua /
    refresh hay mất kết nối, nên bot không bấm gì lên nó (bấm nút mất kết nối sẽ đóng popup và về Lobby) và dừng khi hết
    giờ chờ."""
    results = []
    for size in ('1280x720', '1920x1080'):
        path = os.path.join(GAME_COMMON_CALIB, f'popup_date_changed_{size}.png')
        if not os.path.isfile(path):
            print(f'  (bỏ qua: không có ảnh {path})')
            continue
        img = load_frame(path)
        hits = [k for k, f in (('is_shop', v.is_shop), ('buy_popup', v.is_buy_popup), ('refresh_popup', v.is_refresh_popup),
                               ('connection_error', v.is_connection_error)) if f(img)]
        results.append((f'BlueStacks popup_date_changed_{size}: không nhận là màn hình nào bot bấm', not hits, ', '.join(hits)))
    return results


def check_after_refresh(v, bot):
    """Ảnh BlueStacks 1920x1080 sau 3 lần refresh (13/12): thu về khung chuẩn và các cỡ cửa sổ AFTER_REFRESH_W, đọc đúng
    vàng 205,452,924 / Skystone 18,984, đầu danh sách, 4 dòng còn hàng, không có vật phẩm cần mua ở mọi cỡ."""
    path = os.path.join(CALIB, NATIVE_BS, 'shop_top_after_refresh_1920x1080.png')
    if not os.path.isfile(path):
        print(f'  (bỏ qua: không có ảnh calib/{NATIVE_BS}/shop_top_after_refresh_1920x1080.png)')
        return []
    src = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)
    frames = {'1920': to_base(src), **{str(w): simulate_window(src, w) for w in AFTER_REFRESH_W}}
    ds = [decisions(v, bot, img, 'shop_top') for img in frames.values()]
    d = ds[0]
    want = (d['is_shop'] and not d['covered'] and not d['buy_popup'] and not d['refresh_popup'] and d['list'] == 'top'
            and d['resources'] == AFTER_REFRESH and len(d['rows']) == 4 and all(a for _, a in d['rows'])
            and d['buy_row_boxes'] and d['refresh_box'] and d['items'] == {k: [] for k in e7bot.ITEMS})
    ok = want and same(ds)
    return [(f'BlueStacks shop_top_after_refresh: {len(ds)} cỡ 16:9 -> vàng / Skystone {AFTER_REFRESH}, không vật phẩm',
             ok, '' if ok else '; '.join(f'{z}: {x}' for z, x in zip(frames, ds)))]


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
