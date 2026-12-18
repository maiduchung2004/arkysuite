"""Nhận diện của Idle Forge (forge.Vision), không đụng tới game.

Phần 1 luôn chạy (kể cả máy không có calib/): ảnh mẫu đã commit, khung hình tổng hợp dựng từ ảnh mẫu, vùng cấm bấm,
bảng chữ i18n của engine. Phần 2 chạy trên ảnh thật trong calib/ (calib/regressions: bản ghi rec_a + ảnh người dùng
nhóm 'user'; Challenge nhóm 'challenge_1280' và Mission trên bản ghi rec_b, chụp 1280x720 rồi thu về khung chuẩn; ảnh
gốc nhiều cỡ trong calib/epic_seven_1.0.1053); ảnh nào không có thì bỏ qua phần đó (báo SKIP, vẫn tính là đạt). Ảnh đã
lưu ở khung chuẩn cũ (rec_a, nhóm 'user', request *_base: *_966x543) được thu về khung chuẩn trước khi đọc (thu nhỏ lần
hai).

python tests/test_vision.py
"""
from __future__ import annotations

import os
import re
import string
import sys
import tokenize

import _common as c  # noqa: E402  (trước forge)
import forge  # noqa: E402
import i18n  # noqa: E402

import cv2  # noqa: E402
import numpy as np  # noqa: E402

v = forge.Vision()
results = []


def check(name, ok, detail=''):
    results.append((name, bool(ok), detail))


# ================================================================== Phần 1: không cần calib/
# --- ảnh mẫu
for name in forge.Vision.NAMES:
    img = c.tmpl(name)
    check(f'asset {name}', img is not None and img.ndim == 3 and min(img.shape[:2]) >= 10,
          'missing' if img is None else f'{img.shape[1]}x{img.shape[0]}')
import build_assets  # noqa: E402
# storage_digits.png: lưới mẫu chữ số (load_digit_samples), không phải ảnh mẫu khớp mẫu của Vision.NAMES
unused = sorted(set(os.path.splitext(f)[0] for f in os.listdir(forge.ASSETS) if f.endswith('.png'))
                - set(forge.Vision.NAMES) - set(build_assets.ANDROID_ONLY) - {'storage_digits'})
check('no unused asset', not unused, ', '.join(unused))
check('build_assets makes every template',
      set(build_assets.CROPS) == set(forge.Vision.NAMES) | set(build_assets.ANDROID_ONLY),
      str(sorted(set(build_assets.CROPS) ^ (set(forge.Vision.NAMES) | set(build_assets.ANDROID_ONLY)))))

# --- mẫu chữ số của dòng "N/cap" trên ô kho
digits = forge.load_digit_samples()
check('asset storage_digits: every character has a sample', set(digits) == set(forge.DIGIT_CHARS)
      and all(len(s) >= 1 for s in digits.values()), str({k: len(s) for k, s in digits.items()}))
build_src = open(build_assets.__file__, encoding='utf-8').read()
check('build_assets makes storage_digits.png', "'storage_digits.png'" in build_src and 'digit_sheet()' in build_src)

# --- khung hình tổng hợp
black = np.zeros((forge.BASE_H, forge.BASE_W, 3), np.uint8)
noise = np.random.default_rng(7).integers(0, 255, black.shape, dtype=np.uint8)
check('black frame: no screen', v.screen(black) is None, str(v.screen(black)))
check('noise frame: no screen', v.screen(noise) is None, str(v.screen(noise)))
check('noise: no arrows, not full, no fever', not v.price_arrows(noise) and not v.storage_full(noise)
      and not v.fever_ready(noise))
check('noise / black: upgrades_left unsure (None), no Retry confirm dialog',
      v.upgrades_left(noise) is None and v.upgrades_left(black) is None
      and v.retry_confirm(noise) is None and v.retry_confirm(black) is None)

m = c.main_frame()
check('synthetic main', v.screen(m) == 'main', str(v.screen(m)))
check('synthetic main: nothing to do', not v.storage_full(m) and not v.fever_ready(m) and v.challenge_dots(m) == 3)
check('synthetic main: badge', v.upgrade_badge(m) and not v.upgrade_badge(c.main_frame(badge=False)))
f = c.main_frame(full=True, fever='100')
check('synthetic full + fever 100', v.storage_full(f) and v.fever_ready(f))
check('synthetic Artena rested / tired', not v.artena_tired(f) and v.artena_tired(c.main_frame(fever='100', tired=True)))
a = c.main_frame(fever='active')
check('synthetic fever active: not ready', v.fever_active(a) and not v.fever_ready(a))
check('synthetic 4/4 dots', v.challenge_dots(c.main_frame(dots=4)) == 4)
check('synthetic 0/4 dots', v.challenge_dots(c.main_frame(dots=0)) == 0)
for text in ('0/380', '7/380', '99/380', '100/380', '380/380', '36/515', '551/560', '8/695'):
    n, cap = (int(x) for x in text.split('/'))
    got = v.storage_count(c.main_frame(count=text))
    check(f'synthetic storage count {text}', got == (n, cap), str(got))
check('synthetic storage count covered / not drawn: None',
      v.storage_count(c.main_frame(count=None)) is None and v.storage_count(m) is None
      and v.storage_count(noise) is None and v.storage_count(black) is None)
check('synthetic storage count: still main, not full', v.screen(c.main_frame(count='100/380')) == 'main'
      and not v.storage_full(c.main_frame(count='100/380')))
check('synthetic dimmed main: covered', v.screen(c.dim(m)) == 'covered', str(v.screen(c.dim(m))))
for kind in ('storage', 'levelup', 'crafting', 'request', 'challenge'):
    img = c.popup_frame(kind)
    check(f'synthetic popup {kind}', v.screen(img) == kind and v.tap_close_point(img) is not None, str(v.screen(img)))
check('synthetic storage: Sell All ready', v.sell_all_ready(c.popup_frame('storage')))
check('synthetic unknown popup (Tap to close): covered', v.screen(c.popup_frame('unknown')) == 'covered')
# popup đã biết mà bị một hộp thoại lạ phủ tối lên trên: không còn là popup đã biết (không chạm Tap to close)
for kind in ('storage', 'levelup', 'crafting', 'request', 'challenge'):
    img = c.dim(c.popup_frame(kind), 0.35)
    img[199:348, 298:656] = (200, 200, 200)
    check(f'synthetic {kind} under an unknown dialog: covered', v.screen(img) == 'covered'
          and v.tap_close_point(img) is None and not v.sell_all_ready(img), str(v.screen(img)))
check('synthetic unknown popup: covered', v.screen(c.popup_frame('unknown', tap_close=False)) == 'covered')
check('synthetic dimmed full badge under popup: not main', v.screen(c.popup_frame('unknown', c.main_frame(full=True)))
      != 'main')
check('synthetic Challenge lit', v.challenge_button(c.popup_frame('challenge', lit=True)) == 'lit')
check('synthetic Challenge greyed', v.challenge_button(c.popup_frame('challenge', lit=False)) == 'off')
check('synthetic Challenge in between: unsure', v.challenge_button(c.popup_frame('challenge', lit='mid')) is None)
u = c.upgrade_frame([(1, True), (2, False), (3, True), (4, True), (5, False), (6, True)])
check('synthetic upgrade panel', v.screen(u) == 'upgrade', str(v.screen(u)))
arrows = v.price_arrows(u)
check('synthetic upgrade arrows', [x for x, _ in arrows] == [150, 488, 657], str(arrows))
check('synthetic upgrade: no arrow when none buyable', not v.price_arrows(c.upgrade_frame([(1, False), (2, False)])))
check('synthetic upgrade with arrows: upgrades left', v.upgrades_left(u) is True)
# Challenge: màn đang đánh (không có nhãn Crafting Info, nút Retry góc dưới trái), popup kết quả
run_img = c.main_frame(run=True, full=True, fever='100', glow=True)
check('synthetic Challenge run screen', v.screen(run_img) == 'challenge_run', str(v.screen(run_img)))
both = c.main_frame()
c.paste(both, 'retry_button', 61, 459)
check('synthetic main (Crafting Info label) with a Retry-like icon: still main', v.screen(both) == 'main',
      str(v.screen(both)))
no_retry = c.main_frame(run=True)
no_retry[442:forge.BASE_H, 39:145] = c.background()[442:forge.BASE_H, 39:145]
check('synthetic forge without Crafting Info and without Retry: unknown (no tap)', v.screen(no_retry) is None,
      str(v.screen(no_retry)))
for kind in forge.RESULTS:
    img = c.popup_frame(kind)
    check(f'synthetic popup {kind}', v.screen(img) == kind, str(v.screen(img)))
    dimmed = c.dim(img, 0.35)
    dimmed[199:348, 298:656] = (200, 200, 200)
    check(f'synthetic {kind} under an unknown dialog: covered', v.screen(dimmed) == 'covered', str(v.screen(dimmed)))
# Mission: viền kem sáng -> nhận được; thẻ đổi (nhiệm vụ mới) -> mission_changed; viền nhấp nháy không tính là đổi
g0, g1, plain = c.main_frame(glow=True), c.main_frame(mission=1, glow=True), c.main_frame()
check('synthetic Mission glowing: claimable', v.mission_claimable(g0) and v.mission_glow(g0) >= forge.MISSION_GLOW,
      f'{v.mission_glow(g0):.2f}')
check('synthetic Mission not glowing: not claimable', not v.mission_claimable(plain) and not v.mission_claimable(m)
      and not v.mission_claimable(f), f'{v.mission_glow(plain):.2f}')
check('synthetic Mission card changed after a claim', forge.mission_changed(g0, g1))
check('synthetic Mission glow on / off alone: card not changed', not forge.mission_changed(g0, plain))
# thể lực: vòng còn ~5% (giữa mức mệt cũ 40 và STAMINA_MIN 150) -> coi là mệt (không bấm FEVER)
low = c.main_frame(fever='100', stamina=c.STAMINA_LOW)
check('synthetic stamina low (40 < n < STAMINA_MIN): tired', 40 < v.stamina(low) < forge.STAMINA_MIN
      and v.artena_tired(low), str(v.stamina(low)))
check('synthetic stamina 30%: not tired', not v.artena_tired(c.main_frame(stamina=0.3)),
      str(v.stamina(c.main_frame(stamina=0.3))))
check('synthetic connection error', v.screen(c.connection_frame()) == 'connection', str(v.screen(c.connection_frame())))

# --- vùng cấm bấm: mọi điểm bấm của tool nằm ngoài vùng cấm; điểm trong vùng cấm bị nhận ra
taps = {'STORAGE_TAP': (forge.STORAGE_TAP, 'main', forge.SPREAD['storage']),
        'FEVER_TAP': (forge.FEVER_TAP, 'main', forge.SPREAD['fever']),
        'UPGRADE_BTN': (forge.UPGRADE_BTN, 'main', forge.SPREAD['upgrade_btn']),
        'CHALLENGE_LABEL': (forge.CHALLENGE_LABEL, 'main', forge.SPREAD['challenge_label']),
        'SELL_ALL': (forge.SELL_ALL, 'storage', forge.SPREAD['sell_all']),
        'BACK_BTN': (forge.BACK_BTN, 'challenge_failed', forge.SPREAD['back_btn']),
        'CONFIRM_BTN': (forge.CONFIRM_BTN, 'challenge_success', forge.SPREAD['confirm_btn']),
        'CHALLENGE_BTN': (forge.CHALLENGE_BTN, 'challenge', forge.SPREAD['challenge_btn']),
        'RETRY_CONFIRM_BTN': (forge.RETRY_CONFIRM_BTN, 'covered', forge.SPREAD['retry_confirm']),
        'UPGRADE_CLOSE': (forge.UPGRADE_CLOSE, 'upgrade', forge.SPREAD['close_upgrade']),
        'scroll from': ((forge.SCROLL_FROM, forge.SCROLL_Y), 'upgrade', (0, 0)),
        'scroll to': ((forge.SCROLL_TO, forge.SCROLL_Y), 'upgrade', (0, 0))}
for name, ((x, y), scr, (sx, sy)) in taps.items():
    corners = [(x + dx, y + dy) for dx in (-sx, 0, sx) for dy in (-sy, 0, sy)]
    # điểm bấm trên bảng Upgrade / popup cũng không được rơi vào vùng cấm của màn Rèn (phòng khi bảng vừa đóng)
    bad = [p for p in corners if forge.forbidden_zone(p, scr) or (scr != 'upgrade' and forge.forbidden_zone(p))
           or (name.startswith(('UPGRADE_CLOSE', 'scroll')) and forge.forbidden_zone(p))]
    check(f'tap {name} outside no-click areas (with offset)', not bad, str(bad))
# nút giá của thẻ ngoài cùng trái / phải (mũi tên ở 150 và 825 như bản ghi 11/12)
for ax in (150, 825):
    px, py = ax + forge.PRICE_TAP_DX, forge.PRICE_TAP_Y
    sx, sy = forge.SPREAD['price']
    bad = [p for p in ((px - sx, py - sy), (px + sx, py + sy)) if forge.forbidden_zone(p, 'upgrade')]
    check(f'price tap at arrow {ax} allowed on the Upgrade panel', not bad, str(bad))
check('every no-click area has a name', set(forge.ZONE_KEYS) == set(forge.FORBIDDEN_ZONES),
      str(set(forge.ZONE_KEYS) ^ set(forge.FORBIDDEN_ZONES)))
for zone, (x0, y0, x1, y1) in forge.FORBIDDEN_ZONES.items():
    centre = ((x0 + x1) // 2, (y0 + y1) // 2)
    check(f'no-click area {zone} detected', forge.forbidden_zone(centre, 'main') == zone)
check('Exchange forbidden', forge.forbidden_zone((87, 492), 'main') == 'exchange')
check('back arrow forbidden on the panel too', forge.forbidden_zone((20, 25), 'upgrade') == 'back')
check('help forbidden on the panel too', forge.forbidden_zone((233, 25), 'upgrade') == 'help')
check('mission card forbidden on the panel too', forge.forbidden_zone((845, 99), 'upgrade') == 'mission')
# thẻ Mission: mọi góc của cú bấm nhận thưởng (kể cả lệch) chỉ nằm trong vùng 'mission', được bấm khi allow=('mission',)
mx, my = forge.MISSION_TAP
sx, sy = forge.SPREAD['mission']
corners = [(mx + dx, my + dy) for dx in (-sx, 0, sx) for dy in (-sy, 0, sy)]
check('MISSION_TAP only inside the mission area', all(forge.forbidden_zone(p, 'main') == 'mission' for p in corners),
      str([forge.forbidden_zone(p, 'main') for p in corners]))
check('MISSION_TAP allowed with allow=("mission",)', not any(forge.forbidden_zone(p, 'main', ('mission',))
                                                              for p in corners))
check('allow=("mission",) does not open other areas', forge.forbidden_zone((87, 492), 'main', ('mission',)) == 'exchange')
# nút Retry: popup thua (bên phải Back) và nút tròn màn đang đánh (nằm trong vùng Exchange)
check('Retry of the failed popup forbidden', forge.forbidden_zone((529, 390), 'challenge_failed') == 'retry_popup')
# RETRY_BTN (popup thua, chỉ khi đã mua hết nâng cấp): mọi góc của cú bấm (kể cả lệch) chỉ nằm trong vùng 'retry_popup',
# được bấm khi allow=('retry_popup',); allow đó không mở vùng nào khác (nút Retry màn đang đánh vẫn cấm); ô bấm cách mép
# phải vòng tròn Back (x 464) ít nhất 52 px
rx, ry = forge.RETRY_BTN
sx, sy = forge.SPREAD['retry_btn']
corners = [(rx + dx, ry + dy) for dx in (-sx, 0, sx) for dy in (-sy, 0, sy)]
check('RETRY_BTN only inside the retry_popup area',
      all(forge.forbidden_zone(p, 'challenge_failed') == 'retry_popup' for p in corners),
      str([forge.forbidden_zone(p, 'challenge_failed') for p in corners]))
check('RETRY_BTN allowed with allow=("retry_popup",)',
      not any(forge.forbidden_zone(p, 'challenge_failed', ('retry_popup',)) for p in corners))
check('allow=("retry_popup",) does not open other areas (battle-screen Retry, Exchange, back arrow)',
      forge.forbidden_zone((91, 491), 'challenge_run', ('retry_popup',)) == 'exchange'
      and forge.forbidden_zone((20, 25), 'challenge_failed', ('retry_popup',)) == 'back')
check('RETRY_BTN tap box 52 px right of the Back circle (x 464)', rx - sx - 464 >= 52, str(rx - sx - 464))
check('Retry of the Challenge run screen forbidden', forge.forbidden_zone((91, 491), 'challenge_run') is not None,
      str(forge.forbidden_zone((91, 491), 'challenge_run')))

# --- Request: chấm cam trên nút Request (màn Rèn) và chấm trên các thẻ đã xong (popup, tab Daily Delivery)
plain = c.main_frame()
check('synthetic Request dot on the main screen: found', v.request_dot(c.main_frame(request=True)))
check('synthetic main screen without the dot (orange Upgrade arrow on): no Request dot',
      not v.request_dot(plain) and v.upgrade_badge(plain))
check('synthetic orange "N" badge (white letter) on Request: not a Request dot', not v.request_dot(c.n_badge(plain.copy())))
check('synthetic Request popup: dots of the finished cards, left to right',
      v.request_claimable_dots(c.popup_frame('request', request_dots=(477, 160, 318))) == [160, 318, 477],
      str(v.request_claimable_dots(c.popup_frame('request', request_dots=(477, 160, 318)))))
check('synthetic Request popup without dots / other popups: none',
      not v.request_claimable_dots(c.popup_frame('request')) and not v.request_claimable_dots(c.popup_frame('storage'))
      and not v.request_claimable_dots(plain))
special = c.popup_frame('request', request_dots=(160, 318))
special[72:104, 485:672] = (247, 247, 247)          # tab Special Delivery đang chọn: nền trắng
special[72:104, 291:475] = c.REQUEST_TAB_OFF        # tab Daily Delivery không được chọn: nền be
check('synthetic Request popup on the Special Delivery tab: no dots read (never claims there)',
      v.request_daily_tab(c.popup_frame('request')) and not v.request_daily_tab(special)
      and v.request_claimable_dots(special) == [], str(v.request_claimable_dots(special)))
# dấu "Complete" của thẻ trái nhất và thẻ 2-4 (mọi thẻ trong ngày đã nhận): chỉ đúng chỗ các thẻ khi danh sách chưa kéo
# ngang
cx, allx = c.REQUEST_COMPLETE_X, c.REQUEST_COMPLETE_ALL
check('synthetic Request popup: cards 1-4 "Complete" -> all done; no stamp -> not done',
      v.request_leftmost_complete(c.popup_frame('request', complete_at=allx))
      and not v.request_leftmost_complete(c.popup_frame('request')))
check('synthetic Request popup: "Complete" only on card 1 (claimed card stamped in place, card 2 not done) / cards 1-3 '
      '/ cards 2-4 -> not done',
      not v.request_leftmost_complete(c.popup_frame('request', complete_at=cx))
      and not v.request_leftmost_complete(c.popup_frame('request', complete_at=allx[:3]))
      and not v.request_leftmost_complete(c.popup_frame('request', complete_at=allx[1:])))
check('synthetic Request popup: "Complete" only on card 2 / list scrolled 30 px / Special Delivery tab / darkened -> '
      'not done (never locks the day when unsure)',
      not v.request_leftmost_complete(c.popup_frame('request', complete_at=cx + c.REQUEST_CARD_PITCH))
      and not v.request_leftmost_complete(c.popup_frame('request', complete_at=tuple(x + 30 for x in allx)))
      and not v.request_leftmost_complete(c.popup_frame('request', complete_at=tuple(x - 30 for x in allx)))
      and not v.request_leftmost_complete(c.dim(c.popup_frame('request', complete_at=allx), 0.35)))
special = c.popup_frame('request', complete_at=allx)
special[72:104, 485:672] = (247, 247, 247)
special[72:104, 291:475] = c.REQUEST_TAB_OFF
check('synthetic Request popup on the Special Delivery tab with a "Complete" stamp: not done',
      not v.request_leftmost_complete(special))
# banner phần thưởng đè lên hai tab sau khi nhận (chạy thật 13/12): vẫn là popup Request nhờ dòng chân popup, nhưng tab
# không thấy (bot không bấm) và không đọc chấm / "Complete" (nền hai tab bị che)
banner = c.popup_frame('request', request_dots=(160, 318), complete_at=allx, banner=True)
got = (v.screen(banner), v.request_tab(banner), v.request_claimable_dots(banner), v.request_leftmost_complete(banner))
check('synthetic Request popup under the reward banner: request (footer), tab hidden, no dots / "Complete" read',
      got == ('request', False, [], False), str(got))
check('synthetic Request popup with its tab: request_tab True', v.request_tab(c.popup_frame('request')))
nofoot = c.popup_frame('request', banner=True)
nofoot[420:455, 290:540] = (238, 242, 245)         # che cả dòng chân popup: không còn dấu hiệu nào của popup Request
check('synthetic Request popup with the tab and the footer both hidden: covered (unknown popup)',
      v.screen(nofoot) == 'covered', str(v.screen(nofoot)))
dimmed = c.dim(c.popup_frame('request', banner=True), 0.35)
check('synthetic Request popup under the banner, darkened by another dialog: not request',
      v.screen(dimmed) != 'request', str(v.screen(dimmed)))
check('synthetic other popups: never the Request tab', not any(v.request_tab(c.popup_frame(k))
                                                               for k in ('storage', 'levelup', 'crafting', 'challenge')))
# nút Request: mọi góc của cú bấm mở popup (kể cả lệch) chỉ nằm trong vùng 'request', được bấm khi allow=('request',)
rx, ry = forge.REQUEST_TAP
sx, sy = forge.SPREAD['request_btn']
corners = [(rx + dx, ry + dy) for dx in (-sx, 0, sx) for dy in (-sy, 0, sy)]
check('REQUEST_TAP only inside the request area', all(forge.forbidden_zone(p, 'main') == 'request' for p in corners),
      str([forge.forbidden_zone(p, 'main') for p in corners]))
check('REQUEST_TAP allowed with allow=("request",)', not any(forge.forbidden_zone(p, 'main', ('request',))
                                                              for p in corners))
check('allow=("request",) does not open other areas', forge.forbidden_zone((87, 492), 'main', ('request',)) == 'exchange'
      and forge.forbidden_zone((20, 25), 'main', ('request',)) == 'back')
# thẻ Request: chấm ở bất kỳ chỗ nào trên dải -> mọi góc của cú bấm (kể cả lệch) ngoài mọi vùng cấm của popup
sx, sy = forge.SPREAD['request_card']
bad = []
for dx in range(forge.REQUEST_BAND[0], forge.REQUEST_BAND[2] + 1):
    x = min(dx + forge.REQUEST_CARD_DX, forge.REQUEST_CARD_MAX_X)
    for p in ((x - sx, forge.REQUEST_CARD_Y - sy), (x + sx, forge.REQUEST_CARD_Y + sy),
              (x - sx, forge.REQUEST_CARD_Y + sy), (x + sx, forge.REQUEST_CARD_Y - sy)):
        if forge.forbidden_zone(p, 'request'):
            bad.append((dx, p, forge.forbidden_zone(p, 'request')))
check('Request card tap (any dot position, any offset) outside every no-click area', not bad, str(bad[:3]))

# --- chữ i18n của engine: mọi khoá dùng trong forge.py có đủ en + vi cùng tham số
src = open(forge.__file__, encoding='utf-8').read()
used = set(re.findall(r"""\bt\(\s*'([a-z0-9_]+)'""", src))
used |= set(re.findall(r"""self\.fail\(\s*'([a-z0-9_]+)'""", src))
used |= set(forge.SCREEN_KEYS.values()) | {'scr_unknown', 'err_need_admin', forge.GameWindow.NO_RECT_ERROR}
used |= set(forge.ZONE_KEYS.values()) | {key for _, key in forge.JOB_KEYS}
missing = sorted(k for k in used if k not in i18n.STRINGS)
check('every engine text key exists', not missing, ', '.join(missing))
bad = []
for key, texts in i18n.STRINGS.items():
    if set(texts) != {'en', 'vi'}:
        bad.append(f'{key}: languages {sorted(texts)}')
        continue
    params = [sorted(p[1] for p in string.Formatter().parse(texts[lang]) if p[1]) for lang in ('en', 'vi')]
    if params[0] != params[1]:
        bad.append(f'{key}: {params}')
check('every text has en + vi with the same {params}', not bad, '; '.join(bad))
VI = set('àáạảãâầấậẩẫăằắặẳẵèéẹẻẽêềếệểễìíịỉĩòóọỏõôồốộổỗơờớợởỡùúụủũưừứựửữỳýỵỷỹđ')
with open(forge.__file__, encoding='utf-8') as fh:
    hardcoded = [tok.string for tok in tokenize.generate_tokens(fh.readline)
                 if tok.type == tokenize.STRING and not tok.string.startswith(('"""', "'''"))
                 and VI & set(tok.string.lower())]
check('no hard-coded Vietnamese strings in forge.py', not hardcoded, str(hardcoded[:3]))
check('no cv2.imread / cv2.imwrite in forge.py / build_assets.py',
      not re.search(r'cv2\.im(read|write)\(', src + open(build_assets.__file__, encoding='utf-8').read()))

# ================================================================== Phần 2: ảnh thật trong calib/
if not c.HAVE_CALIB:
    print('SKIP calib/ not found: real-frame checks skipped')
else:
    F = c.calib_frame
    expect = {1: 'upgrade', 6: 'upgrade', 7: 'main', 10: 'main', 12: 'challenge', 13: 'main', 149: 'upgrade',
              150: 'upgrade', 151: 'upgrade', 157: 'crafting', 158: 'crafting', 159: 'crafting', 167: 'main',
              168: 'main', 170: 'main', 173: 'main', 199: 'main',
              'u01': 'main', 'u02': 'storage', 'u03': 'upgrade', 'u04': 'main', 'u05': 'upgrade', 'u06': 'challenge',
              'u07': 'main', 'u08': 'request', 'u09': 'levelup', 'u10': 'request', 'u11': 'upgrade', 'u12': 'storage',
              'u13': 'main'}
    for n, want in expect.items():
        got = v.screen(F(n))
        check(f'calib {n}: {want}', got == want, str(got))
    # khung đang mở popup (popup trắng chưa có chữ): popup lạ thoáng qua, không phải màn Rèn
    for n in (11, 166):
        check(f'calib {n} (popup opening): covered', v.screen(F(n)) == 'covered', str(v.screen(F(n))))
    # popup thật bị một hộp thoại lạ phủ tối lên trên: popup lạ, không phải popup đã biết
    for n in ('u12', 'u09', 'u10', 12, 157):
        img = c.dim(F(n), 0.35)
        img[199:348, 298:656] = (200, 200, 200)
        check(f'calib {n} under an unknown dialog: covered', v.screen(img) == 'covered', str(v.screen(img)))
    # mọi khung màn Rèn Lv. 36 của bản ghi (lưu ở khung chuẩn cũ: thu về khung chuẩn): 3/4 chấm, có mũi tên Upgrade, kho
    # chưa đầy
    rec = c.rec('a')
    REC = {p: build_assets.keep_aspect(p) for p in rec}
    mains = wrong = 0
    for path in rec:
        img = REC[path]
        if v.screen(img) != 'main':
            continue
        mains += 1
        if not (v.challenge_dots(img) == 3 and v.upgrade_badge(img) and not v.storage_full(img)):
            wrong += 1
    check('calib rec_a main frames: 3/4 dots, Upgrade arrow, not full', mains >= 180 and not wrong,
          f'{mains} main frames, {wrong} wrong')
    unknown = [os.path.basename(p).split('_')[2] for p in rec if v.screen(REC[p]) is None]
    check('calib rec_a: every frame recognised', len(rec) > 0 and not unknown, ', '.join(unknown))
    # kho đầy
    check('calib u01 / u13: storage full', v.storage_full(F('u01')) and v.storage_full(F('u13')))
    check('calib 167 (just sold, 0/380): not full', not v.storage_full(F(167)))
    check('calib u12 / u02: Sell All ready', v.sell_all_ready(F('u12')) and v.sell_all_ready(F('u02')))
    check('calib 166 (Storage opening, blank): Sell All not ready', not v.sell_all_ready(F(166)))
    # FEVER
    ready = [n for n in (167, 168, 169, 170, 171, 172, 173, 174, 175, 176, 177, 'u01', 'u07', 'u13', 'u04')
             if v.fever_ready(F(n))]
    check('calib FEVER 100% ready only on 168-170, u01', ready == [168, 169, 170, 'u01'], str(ready))
    active = [n for n in (170, 171, 172, 173, 174, 175, 176, 177, 'u07') if v.fever_active(F(n))]
    check('calib FEVER active on 171-176, u07', active == [171, 172, 173, 174, 175, 176, 'u07'], str(active))
    check('calib u13 FEVER locked: not ready', not v.fever_ready(F('u13')))
    # nút Upgrade: mũi tên cam (cả lúc nhấp nháy), không nhầm huy hiệu "N" (u01) hay lúc không có (u07, u13)
    check('calib Upgrade arrow on 13, 178 (pulsing), u04', all(v.upgrade_badge(F(n)) for n in (13, 178, 'u04')))
    check('calib no Upgrade arrow on u01 ("N" badge), u07, u13',
          not any(v.upgrade_badge(F(n)) for n in ('u01', 'u07', 'u13')))
    # chấm Challenge
    check('calib Lv. 2 (u04, u13): 0/4 dots', v.challenge_dots(F('u04')) == 0 and v.challenge_dots(F('u13')) == 0)
    four = F(13).copy()
    x, y = forge.CHALLENGE_DOTS[0]
    x4, y4 = forge.CHALLENGE_DOTS[3]
    four[y4 - 7:y4 + 8, x4 - 7:x4 + 8] = F(13)[y - 7:y + 8, x - 7:x + 8]    # chép chấm xanh đầu sang chấm thứ 4
    check('calib 4/4 dots (4th dot painted green)', v.challenge_dots(four) == 4)
    # nút Challenge trong popup: xám (3/4) -> 'off'; nút Sell All cùng kiểu dán vào chỗ nút -> 'lit'; lưng chừng -> None
    off = F(12)
    check('calib Challenge button greyed (3/4): off', v.challenge_button(off) == 'off', str(v.button_style(off)))
    check('calib u06 Challenge button greyed: off', v.challenge_button(F('u06')) == 'off')
    lit = off.copy()
    lit[451:497, 376:584] = F('u12')[444:490, 376:584]
    check('calib Challenge button with the lit style (Sell All look): lit', v.challenge_button(lit) == 'lit',
          str(v.button_style(lit)))
    mid = cv2.addWeighted(off, 0.5, lit, 0.5, 0)
    check('calib Challenge button half-way: unsure (no tap)', v.challenge_button(mid) is None, str(v.button_style(mid)))
    # Artena mệt (vòng thể lực cạn): game bỏ qua FEVER (chạy thật 11/12)
    for n, want in (('u16', True), ('u17', False), ('u18', True)):
        check(f'calib {n}: Artena tired = {want}', v.artena_tired(F(n)) == want)
    # bảng Upgrade: mũi tên cam ở các thẻ mua được; thẻ khoá / Upgrade Complete không có
    for n, want in ((1, [150, 319, 488, 656, 825]), ('u11', [150, 319, 488, 656, 825]),
                    ('u05', [157, 326, 495, 663]), ('u03', []), (151, []), (150, []),
                    # chạy thật 11/12: mũi tên nhấp nháy, khung lúc mờ nhất vẫn phải thấy đủ
                    ('u14', [157, 326, 494, 663, 832]), ('u15', [327, 496, 665, 834])):
        got = [x for x, _ in v.price_arrows(F(n))]
        check(f'calib {n}: price arrows {want}', got == want, str(got))
    # sau khi mua thẻ trái cùng (u11 -> 0001: thẻ Leap Strike chuyển xuống cuối): vùng thẻ đổi rõ
    diff = np.abs(forge.small_gray(F('u11'), forge.card_region(150))
                  - forge.small_gray(F(1), forge.card_region(150))).mean()
    same = np.abs(forge.small_gray(F(1), forge.card_region(150))
                  - forge.small_gray(F(2), forge.card_region(150))).mean()
    check('calib bought card region changes, idle panel does not', diff > forge.CARD_CHANGED > same,
          f'changed {diff:.1f}, idle {same:.1f}, threshold {forge.CARD_CHANGED}')
    check('calib card_changed: re-sorted card (u11 -> 0001)', forge.card_changed(F('u11'), F(1), 150))
    idle = [(a, b, ax) for a, b in ((1, 2), (2, 3), (4, 5), (5, 6), (1, 149))
            for ax in (150, 319, 488, 656, 825) if forge.card_changed(F(a), F(b), ax)]
    check('calib card_changed: idle panel never counts as bought', not idle, str(idle))
    # mua xong mà thẻ vẫn ở chỗ cũ (không bị xếp lại): chỉ chữ đổi. Dán chữ thật của thẻ bên cạnh vào từng dải
    u11 = F('u11')
    for name, (y0, y1, x0, x1) in (('price 1.16M -> 1.17M', (455, 487, 41, 138)), ('stat', (418, 448, 41, 170)),
                                   ('"+N" badge', (306, 330, 108, 142))):
        moved = u11.copy()
        moved[y0:y1, x0:x1] = u11[y0:y1, x0 + 169:x1 + 169]
        whole = np.abs(forge.small_gray(u11, forge.card_region(150))
                       - forge.small_gray(moved, forge.card_region(150))).mean()
        check(f'calib card bought in place ({name}): changed', forge.card_changed(u11, moved, 150)
              and not forge.card_changed(u11, moved, 319), f'whole card only {whole:.1f}')
    # Mission: u04 thẻ sáng viền (1/1, nhận được); u13, u16 chưa xong
    for n, want in (('u04', True), ('u13', False), ('u16', False)):
        check(f'calib {n}: Mission claimable = {want}', v.mission_claimable(F(n)) == want, f'{v.mission_glow(F(n)):.2f}')
    # cỡ cửa sổ khác: chụp 1920x1080 / 1024x576 / 1280x720 rồi quy về khung chuẩn (ảnh gốc nhiều cỡ thật:
    # tests/test_multiscale.py)
    for w, h in ((1920, 1080), (1024, 576), (1280, 720)):
        ok = True
        for n in (13, 'u01', 'u11', 'u12', 12, 170):
            big = cv2.resize(F(n), (w, h), interpolation=cv2.INTER_LINEAR)
            back = cv2.resize(big, (forge.BASE_W, forge.BASE_H),
                              interpolation=cv2.INTER_AREA if w > forge.BASE_W else cv2.INTER_LINEAR)
            ok &= v.screen(back) == v.screen(F(n)) and v.storage_full(back) == v.storage_full(F(n)) \
                and v.fever_ready(back) == v.fever_ready(F(n)) \
                and [x for x, _ in v.price_arrows(back)] == [x for x, _ in v.price_arrows(F(n))]
        check(f'calib frames captured at {w}x{h}: same result', ok)



def calib_1280(name):
    """Ảnh calib/regressions/<name>_1280x720.png thu về khung chuẩn, hoặc None nếu không có."""
    path = os.path.join(c.CALIB, c.REG, name + '_1280x720.png')
    if not os.path.exists(path) or os.environ.get('IF_TEST_NO_CALIB'):
        return None
    img = forge.imread(path)
    return cv2.resize(img, (forge.BASE_W, forge.BASE_H), interpolation=cv2.INTER_AREA)


# Challenge (bản ghi 1280 ngày 12/12): màn đang đánh, popup kết quả, popup Promotion Rewards, màn Rèn 4/4, đếm ngược
CH = {'challenge_battle': ('challenge_run', None), 'challenge_battle_2': ('challenge_run', None),
      'challenge_battle_3': ('challenge_run', None), 'challenge_battle_after_success': ('challenge_run', None),
      'challenge_battle_after_failed': ('challenge_run', None), 'challenge_failed': ('challenge_failed', None),
      'challenge_success': ('challenge_success', None), 'challenge_popup_ready': ('challenge', 'lit'),
      'challenge_popup_after_success': ('challenge', 'off'), 'main_challenge_open': ('main', 4),
      'main_challenge_open_2': ('main', 4), 'challenge_countdown_3': (None, None), 'challenge_start': (None, None)}
if calib_1280('challenge_battle_2') is None:
    print('SKIP calib/regressions/challenge_* (1280x720) not found: Challenge real-frame checks skipped')
else:
    for name, (want, extra) in CH.items():
        img = calib_1280(name)
        if img is None:
            check(f'calib {name}_1280x720 present', False, 'missing')
            continue
        got = v.screen(img)
        got_extra = v.challenge_button(img) if want == 'challenge' else v.challenge_dots(img) if want == 'main' else None
        check(f'calib {name}_1280x720: {want}' + (f' ({extra})' if extra is not None else ''),
              got == want and got_extra == extra, f'{got} {got_extra}')
if calib_1280('rec_b_1630') is None:
    print('SKIP calib/regressions/rec_b_* not found: Mission real-frame checks (1280) skipped')
else:
    for name, want in (('rec_b_1630', True), ('rec_b_1643', False)):
        img = calib_1280(name)
        check(f'calib {name}: Mission claimable = {want}', img is not None and v.mission_claimable(img) == want,
              f'{v.mission_glow(img):.2f}' if img is not None else 'missing')

# Số đồ trong kho trên ảnh thật: giữ tỉ lệ khi thu về cao BASE_H như build_assets.keep_aspect (điện thoại: nhóm giữa
# dời (rộng - BASE_W) // 2). (1) Các ảnh nguồn của mẫu chữ số đọc đúng nhãn. (2) Mỗi bản ghi / nhóm ảnh (bản ghi lấy
# mỗi STEP khung theo số trong tên): mọi lần đọc được có sức chứa đã biết, số đồ <= sức chứa, và giữa hai lần đọc liên
# tiếp số đồ không giảm trừ khi vừa bán (còn <= 30% sức chứa); đọc không chắc thì trả None (được phép). Nhóm không có
# dòng số đọc được (COUNT_NO_READ) chỉ cần không đọc sai.
COUNT_SETS = (('rec_a', lambda: c.rec('a')), ('rec_b', lambda: c.rec('b', 64)), ('rec_c', lambda: c.rec('c', 10)),
              ('phone', lambda: c.reg_set('phone')), ('user', lambda: c.reg_set('user')),
              ('user_1280', lambda: c.reg_set('user_1280')), ('challenge_1280', lambda: c.reg_set('challenge_1280')))
COUNT_NO_READ = ('user', 'user_1280', 'challenge_1280')
KNOWN_CAPS = {1, 380, 515, 560, 605, 695}


def count_frame(rel):
    try:
        img = build_assets.keep_aspect(rel)
    except FileNotFoundError:
        return None, 0
    return img, (img.shape[1] - forge.BASE_W) // 2


if not os.path.isdir(c.CALIB) or os.environ.get('IF_TEST_NO_CALIB'):
    print('SKIP calib/ not found: storage count real-frame checks skipped')
else:
    # ảnh nguồn của mẫu + ảnh không dùng làm mẫu, nhãn đọc bằng mắt (u17 của nhóm 'user': Lv. khác, sức chứa 515)
    for rel, text in {**build_assets.DIGIT_SOURCES, c.reg(c.SETS['user'][16]): '36/515'}.items():
        img, x_off = count_frame(rel)
        if img is None:
            print(f'SKIP calib/{rel} not found')
            continue
        n, cap = (int(x) for x in text.split('/'))
        got = forge.read_storage_count(img, v.digits, x_off)
        check(f'calib {rel}: storage count {text}', got == (n, cap), str(got))
    for folder, pick in COUNT_SETS:
        files = [p for p in pick() if os.path.exists(os.path.join(c.CALIB, p))]
        if not files:
            print(f'SKIP calib/{c.REG} {folder} not found: storage count checks skipped')
            continue
        reads, bad, prev = 0, [], None
        for path in files:
            img, x_off = count_frame(path)
            got = forge.read_storage_count(img, v.digits, x_off)
            if got is None:
                continue
            reads += 1
            n, cap = got
            if cap not in KNOWN_CAPS or n > cap or (prev and prev[1] == cap and n < prev[0] and n > 0.3 * cap):
                bad.append(f'{os.path.basename(path)} {prev}->{got}')
            prev = got
        check(f'calib {folder}: storage counts consistent ({reads}/{len(files)} read)',
              not bad and (reads > 0 or folder in COUNT_NO_READ), '; '.join(bad[:5]))

# Request trên ảnh thật PC (calib/regressions, chỉ có trên máy đã chụp; calib/ không công khai): bản *_966x543 đã lưu ở
# khung chuẩn cũ (từ ảnh gốc 1122x631 cùng tên) thu về khung chuẩn
REQ_SAMPLES = {'request_daily_done_glow_966x543.png': (5, 160), 'request_daily_scrolled_966x543.png': (4, 129),
               'request_daily_scrolled_2_966x543.png': (4, 129)}
if (not all(os.path.exists(os.path.join(c.CALIB, c.REG, n)) for n in REQ_SAMPLES)
        or os.environ.get('IF_TEST_NO_CALIB')):
    print('SKIP calib/regressions/request_daily_*_966x543.png not found: Request real-frame checks skipped')
else:
    for name, (count, left) in REQ_SAMPLES.items():
        img = build_assets.keep_aspect(c.reg(name))
        dots = v.request_claimable_dots(img)
        check(f'calib {name}: {count} finished cards, leftmost dot at x~{left}',
              len(dots) == count and abs(dots[0] - left) <= 3 and v.screen(img) == 'request'
              and not v.request_leftmost_complete(img), str(dots))
if not c.HAVE_CALIB:
    print('SKIP calib/ not found: Request claimed / main-screen checks skipped')
else:
    check('calib u10 (all Complete): no finished card', v.request_claimable_dots(c.calib_frame('u10')) == [],
          str(v.request_claimable_dots(c.calib_frame('u10'))))
    check('calib u08 / u10 (all Complete): leftmost card "Complete" -> done for today',
          v.request_leftmost_complete(c.calib_frame('u08')) and v.request_leftmost_complete(c.calib_frame('u10')))
    # u01: huy hiệu "N" cam trên Upgrade / Request / Exchange: không phải chấm có thưởng; các màn Rèn khác: không chấm
    shots = ('u01', 'u04', 'u07', 'u13', 7, 10, 13, 167, 168, 170, 173, 199)
    dotted = [n for n in shots if v.request_dot(F(n))]
    check('calib main screens (u01 "N" badges included): no Request dot', not dotted, str(dotted))

# Chấm cam trên nút Request ở ảnh thật của điện thoại (calib/regressions *_2400x1080): thu về cao BASE_H giữ tỉ lệ
# (build_assets.keep_aspect), cắt cột PHONE_LEFT..PHONE_LEFT+BASE_W để cột trái khớp màn PC (đo 13/12: nút Upgrade của
# điện thoại nằm ở x 71 khi PC ở 18); tô kín ô chấm bằng màu xung quanh -> không còn chấm; huy hiệu "N" (u01): không
PHONE_LEFT = 53
PHONE_DOTS = ('main_request_dot_2400x1080.png', 'main_request_dot_2_2400x1080.png')
U01 = os.path.join(c.CALIB, c.REG, c.SETS['user'][0])
if (not all(os.path.exists(os.path.join(c.CALIB, c.REG, n)) for n in PHONE_DOTS) or not os.path.exists(U01)
        or os.environ.get('IF_TEST_NO_CALIB')):
    print('SKIP calib/regressions phone Request frames or u01 not found: phone Request dot checks skipped')
else:
    x0, y0, x1, y1 = forge.REQUEST_DOT_BOX
    for name in PHONE_DOTS:
        img = build_assets.keep_aspect(c.reg(name))[:, PHONE_LEFT:PHONE_LEFT + forge.BASE_W]
        check(f'calib {name}: Request dot found on the main screen', v.request_dot(img), str(img.shape))
        ring = np.concatenate([img[y0 - 3:y0, x0 - 3:x1 + 3].reshape(-1, 3), img[y1:y1 + 3, x0 - 3:x1 + 3].reshape(-1, 3),
                               img[y0:y1, x0 - 3:x0].reshape(-1, 3), img[y0:y1, x1:x1 + 3].reshape(-1, 3)])
        painted = img.copy()
        painted[y0:y1, x0:x1] = np.median(ring, axis=0).astype(np.uint8)
        check(f'calib {name}: dot box painted with the surrounding colour -> no Request dot',
              not v.request_dot(painted))
    check('calib u01 (orange "N" badge with a white letter): no Request dot', not v.request_dot(c.calib_frame('u01')))
    # popup Request sau khi nhận (thẻ 1 còn 0/5, thẻ 2-4 "Complete"): popup nằm giữa màn hình -> cột giữa rộng BASE_W
    img = build_assets.keep_aspect(c.reg('request_daily_claimed_2400x1080.png'))
    img = np.ascontiguousarray(img[:, (img.shape[1] - forge.BASE_W) // 2:][:, :forge.BASE_W])
    check('calib request_daily_claimed_2400x1080 (card 1 not done, cards 2-4 "Complete"): not done for today',
          v.screen(img) == 'request' and not v.request_leftmost_complete(img))
    # dòng số đồ 4 chữ số ở cả hai bên (kho Lv. cao): chữ "1" đầu tiên bắt đầu ở 637-638, sát mép trái của vùng đọc
    for name, want in (('main_storage_4digit_2400x1080.png', (1080, 1370)),
                       ('main_storage_4digit_2_2400x1080.png', (1051, 1280))):
        path = os.path.join(c.CALIB, c.REG, name)
        if not os.path.exists(path):
            print(f'SKIP calib/regressions/{name} not found')
            continue
        img = build_assets.keep_aspect(c.reg(name))
        got = forge.read_storage_count(img, v.digits, (img.shape[1] - forge.BASE_W) // 2)
        check(f'calib {name}: storage count {want[0]}/{want[1]}', got == want, str(got))

# --- màn mở đầu Challenge (cái đe hồng + búa, chạy thật 13/12: bot báo "màn hình đã đổi" trong lúc màn này hiện): ảnh
# BlueStacks 4:3 / 16:10 (bỏ dải đen như build_assets) và các khung của bản ghi rec_b có cái đe -> 'challenge_intro';
# các khung đếm ngược / màn đánh / màn Rèn của cùng bản ghi không phải màn mở đầu
intro = c.dim(c.main_frame(), 0.4)
c.paste(intro, 'challenge_intro', 450, 272)
check('synthetic Challenge intro (anvil over the dimmed forge) -> challenge_intro', v.screen(intro) == 'challenge_intro',
      str(v.screen(intro)))
check('synthetic main / dimmed main / Challenge run: not the intro', not any(
    v.challenge_intro(img) for img in (c.main_frame(), c.dim(c.main_frame()), c.main_frame(run=True), noise, black)))
INTRO = {f'{c.NATIVE}/challenge_intro_1440x1080.png': True, f'{c.NATIVE}/challenge_intro_1728x1080.png': True,
         **{c.reg(f'rec_b_{n:04d}_1280x720.png'): True for n in (1286, 1289, 1563, 1565)},
         **{c.reg(f'rec_b_{n:04d}_1280x720.png'): False for n in (1284, 1285, 1287, 1290, 1561)},
         **{c.reg(f'{n}_1280x720.png'): False for n in ('challenge_battle_2', 'challenge_countdown_3',
                                                         'main_challenge_open', 'challenge_popup_ready')}}
for rel, want in INTRO.items():
    if not os.path.exists(os.path.join(c.CALIB, rel)):
        print(f'SKIP calib/{rel} not found: Challenge intro check skipped')
        continue
    img = build_assets.keep_aspect(rel)
    got = v.screen(img)
    check(f'calib {rel}: {"Challenge intro" if want else "not the Challenge intro"}',
          (got == 'challenge_intro') == want, str(got))

# --- BlueStacks 13/12 (calib/epic_seven_1.0.1053, tài khoản đã đạt cấp tối đa, chạy thật 13/12, calib/NOTES.md).
# Bản PC chạy giả lập chỉ nhận màn hình 16:9 (emu_source.ready_emulator) và co giãn ảnh về khung chuẩn
# (AdbGame.capture), nên chỉ kiểm cỡ 16:9; cỡ tablet 1512/1620/1726/1800x1080 và 2160/2400x1080 là việc của bản
# Android. Số đồ trên đầu popup kho (1970/1970 ở popup kho đầy Lv. 70, 17/12) bản PC không đọc (chỉ so dải
# STORAGE_COUNT_STRIP), nên ở popup kho chỉ kiểm không đọc nhầm; số đồ đọc trên ô kho của màn Rèn (đọc bằng mắt 13/12).
BS13 = os.path.join(c.CALIB, c.NATIVE)
BS13_SIZES = ('960x540', '1280x720', '1440x810', '1920x1080')
# 1920x1080 (màn Rèn) lúc đang FEVER (còn 67%): số đồ 2 chữ số / 1415, chấm Challenge, thẻ Mission sáng viền (1/1)
BS13_MAIN = {'main_fever_active_4': ((34, 1415), 'active', True)}
# màn Rèn có huy hiệu "N" ở Upgrade / Request / Exchange: số đồ theo cỡ (lò vẫn rèn giữa các lần chụp)
BS13_N_COUNTS = {'960x540': 878, '1280x720': 877, '1440x810': 877, '1920x1080': 875}
# ngay sau Sell All (popup kho tự đóng): màn Rèn, kho 0/1415, vòng đồng xu bay về ô vàng (_2). Đồng xu che dòng "N/cap"
# (không đọc được: None, không đọc nhầm) và che vòng FEVER (không thấy 100%: không bấm). Mission 1/1 sáng viền và mũi
# tên Upgrade là thật. Đồng xu không được thành "Full", Fever hay chấm Request. main_storage_empty: đã yên, 0/1415
BS13_SOLD = {'main_after_sell_coins_2': (None, False), 'main_storage_empty': ((0, 1415), True)}
# bảng Upgrade sau một lần mua (1920x1080): thẻ trái nhất (vừa mua, +1 và chạm trần -> "Unlocks at Lv. 63") không còn
# mũi tên; dòng "Strike Output" bay lên (toast) không phải popup. ~1 s sau thẻ khoá rời đầu danh sách, các thẻ dồn trái
BS13_BOUGHT = {'upgrade_bought_flash': (326, 495, 664, 832), 'upgrade_bought_toast': (326, 495, 664, 832),
               'upgrade_bought_locked': (326, 495, 664, 832), 'upgrade_bought_resorted': (157, 326, 495, 664, 832)}


def bs13_frame(name, size):
    """Ảnh calib/epic_seven_1.0.1053/<name>_<size>.png co giãn về khung chuẩn như AdbGame.capture, hoặc None."""
    path = os.path.join(BS13, f'{name}_{size}.png')
    if not os.path.exists(path):
        return None
    img = forge.imread(path)
    return cv2.resize(img, (forge.BASE_W, forge.BASE_H),
                      interpolation=cv2.INTER_AREA if img.shape[1] > forge.BASE_W else cv2.INTER_LINEAR)


def main_taps(img):
    """Các cờ dẫn tới một cú bấm trên màn Rèn (phải False trừ khi ghi khác)."""
    return {'fever_ready': v.fever_ready(img), 'mission_claimable': v.mission_claimable(img),
            'request_dot': v.request_dot(img), 'storage_full': v.storage_full(img), 'upgrade_badge': v.upgrade_badge(img)}


if os.environ.get('IF_TEST_NO_CALIB') or bs13_frame('main_n_badges_fever_ready', '1920x1080') is None:
    print(f'SKIP calib/{c.NATIVE} BlueStacks 13/12 frames not found: those checks skipped')
else:
    print('SKIP BlueStacks 13/12 tablet 1512/1620/1726/1800x1080 and 2160/2400x1080 frames: not 16:9, the PC emulator '
          'path refuses them (ready_emulator); Android test only')
    # huy hiệu "N" đỏ (chưa mở từ lần reset ngày) không phải mũi tên cam của Upgrade, cũng không phải chấm Request có thưởng
    for size in BS13_SIZES:
        img = bs13_frame('main_n_badges_fever_ready', size)
        if img is None:
            print(f'SKIP calib/{c.NATIVE}/main_n_badges_fever_ready_{size}.png not found')
            continue
        taps = main_taps(img)
        got = (v.screen(img), v.storage_count(img), v.challenge_dots(img), v.fever_active(img), taps)
        check(f'calib BS 13/12 "N" badges {size}: main, 4/4, FEVER ready, no Upgrade arrow / Request dot / Mission',
              got == ('main', (BS13_N_COUNTS[size], 1415), 4, False,
                      {'fever_ready': True, 'mission_claimable': False, 'request_dot': False, 'storage_full': False,
                       'upgrade_badge': False}), str(got))
    # cùng hai bộ dò trên ảnh có mũi tên Upgrade (Steam 13/12) / chấm Request thật (BlueStacks 13/12): vẫn thấy (đối chứng)
    for name, flag in (('main_upgrade_arrow', 'upgrade_badge'), ('main_request_dot', 'request_dot')):
        path = os.path.join(BS13, f'{name}_1920x1080.png')
        if os.path.exists(path):
            img = build_assets.to_base(forge.imread(path))
            check(f'calib {c.NATIVE}/{name}_1920x1080 (control): {flag}', main_taps(img)[flag])
        else:
            print(f'SKIP calib/{c.NATIVE}/{name}_1920x1080.png not found: control check skipped')
    # nút bấm của màn Rèn không bao giờ rơi vào Exchange / kỹ năng bên phải (vùng cấm bấm), kể cả lúc kỹ năng tự bắn
    zones = (forge.forbidden_zone((89, 488), 'main'), [forge.forbidden_zone((890, y), 'main') for y in (254, 307, 360)])
    check('BS 13/12 main: Exchange and the three skills are no-click areas', zones == ('exchange', ['skills'] * 3),
          str(zones))
    for name, (count, fever, mission) in BS13_MAIN.items():
        img = bs13_frame(name, '1920x1080')
        if img is None:
            print(f'SKIP calib/{c.NATIVE}/{name}_1920x1080.png not found')
            continue
        taps = main_taps(img)
        got = (v.screen(img), v.storage_count(img), v.challenge_dots(img),
               'active' if v.fever_active(img) else 'ready' if taps['fever_ready'] else 'off', taps['mission_claimable'],
               taps['fever_ready'] and v.fever_active(img), taps['request_dot'], taps['storage_full'],
               taps['upgrade_badge'])
        check(f'calib BS 13/12 {name}: main {count[0]}/{count[1]}, 4/4, FEVER {fever}, Mission claimable = {mission}',
              got == ('main', count, 4, fever, mission, False, False, False, False), str(got))
    for name, (count, fever) in BS13_SOLD.items():
        img = bs13_frame(name, '1920x1080')
        if img is None:
            print(f'SKIP calib/{c.NATIVE}/{name}_1920x1080.png not found')
            continue
        taps = main_taps(img)
        got = (v.screen(img), v.storage_count(img), v.challenge_dots(img), v.fever_active(img), taps)
        check(f'calib BS 13/12 {name}: main, storage {count}, coins give no Full / Fever / Request dot',
              got == ('main', count, 4, False, {'fever_ready': fever, 'mission_claimable': True, 'request_dot': False,
                                                'storage_full': False, 'upgrade_badge': True}), str(got))
    for name, want in BS13_BOUGHT.items():
        img = bs13_frame(name, '1920x1080')
        if img is None:
            print(f'SKIP calib/{c.NATIVE}/{name}_1920x1080.png not found')
            continue
        xs = [x for x, _ in v.price_arrows(img)]
        got = (v.screen(img), v.popup(img), xs)
        check(f'calib BS 13/12 {name}: Upgrade panel, no popup, price arrows at {want}',
              got[:2] == ('upgrade', None) and len(xs) == len(want)
              and all(abs(x - w) <= 4 for x, w in zip(xs, want)), str(got))
    # ngay sau cú bấm nút Challenge: popup đã đóng, màn Rèn hiện ~1 khung với FEVER đủ 100%. Bản thân khung này là màn
    # Rèn có FEVER bấm được: chỉ luật "vừa bấm Challenge" của vòng chính (_challenge_pending, test_loop 10h) giữ bot
    # không bấm FEVER. Số đồ 61/1415 là lần đọc chữ số sát ngưỡng nhất của bộ ảnh ('6' hơn '5' 0,0997, DIGIT_MARGIN 0,08)
    img = bs13_frame('challenge_pressed_main', '1920x1080')
    if img is None:
        print(f'SKIP calib/{c.NATIVE}/challenge_pressed_main_1920x1080.png not found')
    else:
        got = (v.screen(img), v.storage_count(img), v.challenge_dots(img), main_taps(img)['fever_ready'],
               v.artena_tired(img))
        check('calib BS 13/12 challenge_pressed_main: main, 61/1415, 4/4, FEVER ready (only the Challenge-press rule holds it)',
              got == ('main', (61, 1415), 4, True, False), str(got))
    # Challenge đang chạy: chữ "START" sau đếm ngược (màn lạ như đếm ngược 3-2-1: None, chờ trong CHALLENGE_WAIT), màn
    # đánh lúc kỹ năng loé sáng cả màn: 'challenge_run', không bao giờ là popup kết quả (không bấm Back / Retry / Confirm)
    for name, want in (('challenge_start', (None,)), ('challenge_battle_skill_flash', ('challenge_run',))):
        img = bs13_frame(name, '1920x1080')
        if img is None:
            print(f'SKIP calib/{c.NATIVE}/{name}_1920x1080.png not found')
            continue
        got = (v.screen(img), v.popup(img))
        check(f'calib BS 13/12 {name}: running Challenge ({want[0]}), no popup', got[0] in want and got[1] is None,
              str(got))
    for size in BS13_SIZES:
        # popup kho đầy lưới 12 món (Lv. 70, 17/12): nút Sell All sáng; dòng số đồ của ô kho (bị popup che) không đọc nhầm
        img = bs13_frame('storage_full_many_items', size)
        if img is not None:
            got = (v.screen(img), v.sell_all_ready(img), v.storage_count(img), v.storage_full(img))
            check(f'calib BS 17/12 storage_full_many_items {size}: storage popup, Sell All ready, no count misread',
                  got == ('storage', True, None, False), str(got))
    # bộ đủ 15 cỡ chụp 17/12 (calib/NOTES.md), cỡ 16:9 như bản PC: popup Promotion Challenge đủ 4/4 (nút Challenge
    # sáng); bảng Upgrade: đầu trái 5 thẻ có mũi tên cam (upgrade_affordable_1920x1080 bắt lúc mũi tên mờ nhất, chỉ khớp
    # 0.70-0.75, ARROW_THRESHOLD 0.65; tâm lệch các cỡ tới 3 px, bot nhận mũi tên trong 6 px); đầu phải còn hai thẻ mua
    # được (thẻ trái bị mép bảng cắt nửa) cạnh thẻ khoá "Unlocks at Lv." và Auto Forging "Upgrade Complete"; đầu phải hết
    # thẻ mua được; mọi thẻ khoá (cấp thấp): không mũi tên nào
    BS17 = {'challenge_popup_ready': ('lit', None), 'upgrade_affordable': (None, (157, 326, 495, 664, 832)),
            'upgrade_affordable_2': (None, (157, 326, 495, 664, 832)),
            'upgrade_affordable_locked_complete': (None, (53, 222)), 'upgrade_locked_complete': (None, ()),
            'upgrade_all_locked': (None, ())}
    for name, (button, arrows) in BS17.items():
        for size in BS13_SIZES:
            img = bs13_frame(name, size)
            if img is None:
                print(f'SKIP calib/{c.NATIVE}/{name}_{size}.png not found')
                continue
            if button:
                got = (v.screen(img), v.challenge_button(img))
                check(f'calib BS 17/12 {name} {size}: Challenge button {button}', got == ('challenge', button), str(got))
                continue
            got = [x for x, _ in v.price_arrows(img)] if v.screen(img) == 'upgrade' else v.screen(img)
            check(f'calib BS 17/12 {name} {size}: {len(arrows)} price arrows {arrows}',
                  isinstance(got, list) and len(got) == len(arrows)
                  and all(abs(x - want) <= 4 for x, want in zip(got, arrows)), str(got))

# Banner phần thưởng che tab của popup Request (chạy thật BlueStacks 13/12, 1920x1080, ba ảnh request_live_*; dải
# pointer_location ~25 px ở đầu ảnh chỉ có trên máy đã bật chế độ hiện vị trí chạm). Dòng chân popup (request_footer) phải
# khớp sáng trên mọi ảnh popup Request ở mọi cỡ (cả thẻ khoá / đã nhận / hết thẻ), kể cả 4:3 / 16:10 (bỏ dải đen) và
# 20:9 / 21:9 (lấy khung chuẩn ở giữa như bản Android), và không khớp sáng trên mọi ảnh khác của calib/epic_seven_1.0.1053
# (BlueStacks và Steam 13/12). Hộp thoại đổi ngày (Date Changed, ảnh chung toàn game trong calib/game_common) không bao giờ
# là popup Request
LIVE = {'request_live_before_claim': True, 'request_live_claim_banner': False, 'request_live_after_stop': True}
if os.environ.get('IF_TEST_NO_CALIB') or not all(os.path.exists(os.path.join(BS13, f'{n}_1920x1080.png')) for n in LIVE):
    print(f'SKIP calib/{c.NATIVE}/request_live_*.png not found: reward banner real-frame checks skipped')
else:
    for name, tab in LIVE.items():
        img = bs13_frame(name, '1920x1080')
        got = (v.screen(img), v.request_tab(img), v._bright_match(img, 'request_footer', forge.REQUEST_FOOTER_REGION))
        check(f'calib BS 13/12 {name}: Request popup, tab {"visible" if tab else "hidden by the reward banner"}, '
              'footer seen', got == ('request', tab, True), str(got))
    img = bs13_frame('request_live_claim_banner', '1920x1080')
    check('calib BS 13/12 request_live_claim_banner: no dot / "Complete" read under the banner (tabs covered)',
          v.request_claimable_dots(img) == [] and not v.request_leftmost_complete(img))
    img = bs13_frame('request_live_before_claim', '1920x1080')
    check('calib BS 13/12 request_live_before_claim: 5 finished cards (dots), not done',
          len(v.request_claimable_dots(img)) == 5 and not v.request_leftmost_complete(img),
          str(v.request_claimable_dots(img)))


def base_center(rel):
    """Ảnh calib thu về khung chuẩn như build_assets (dải đen 4:3 / 16:10 bỏ đi); rộng hơn 16:9: khung BASE_W ở giữa."""
    img = build_assets.keep_aspect(rel)
    x = (img.shape[1] - forge.BASE_W) // 2
    return img[:, x:x + forge.BASE_W]


def footer_score(img):
    score, bright, _ = v._locate(img, 'request_footer', forge.REQUEST_FOOTER_REGION)
    return score, bright


if os.environ.get('IF_TEST_NO_CALIB') or not os.path.isdir(BS13):
    print(f'SKIP calib/{c.NATIVE} not found: Request footer positives / negatives skipped')
else:
    pos, neg = [], []
    for f in sorted(os.listdir(BS13)):
        if f.endswith('.png'):
            rel = os.path.join(c.NATIVE, f)
            (pos if f.startswith(('request_daily', 'request_live')) else neg).append(
                (f,) + footer_score(base_center(rel)))
    bad_pos = [(f, round(s, 3), round(b, 2)) for f, s, b in pos
               if not (s >= forge.SCREEN_THRESHOLD and b > forge.COVERED_BRIGHT)]
    bad_neg = [(f, round(s, 3), round(b, 2)) for f, s, b in neg
               if s >= forge.SCREEN_THRESHOLD and b > forge.COVERED_BRIGHT]
    check(f'calib Request footer: matches bright on all {len(pos)} Request popup frames (every size and state), '
          f'min {min(s for _, s, _ in pos):.3f}', pos and not bad_pos, str(bad_pos))
    check(f'calib Request footer: no bright match on the {len(neg)} other frames of {c.NATIVE} '
          f'(max bright {max((s for _, s, b in neg if b > forge.COVERED_BRIGHT), default=0):.3f})', not bad_neg,
          str(bad_neg))
    common = os.path.join(os.path.dirname(c.TOOL), 'calib', 'game_common', c.NATIVE)
    dates = [f for f in (sorted(os.listdir(common)) if os.path.isdir(common) else [])
             if f.startswith('popup_date_changed_') and f.endswith('.png')]
    if not dates:
        print(f'SKIP calib/game_common/{c.NATIVE}/popup_date_changed_*.png not found')
    for f in dates:
        img = base_center(os.path.join(common, f))
        check(f'calib game_common {f[:-4]} (date-change dialog over a dimmed screen): not request',
              v.screen(img) != 'request', str(v.screen(img)))

# --- Bảng Upgrade sau khi thua Challenge (Vision.upgrades_left: còn thẻ có giá / đã mua hết / không chắc) và hộp thoại
# hỏi lại sau Retry (Vision.retry_confirm), ảnh gốc 15 cỡ trong calib/epic_seven_1.0.1053 (BlueStacks 17/12) thu về khung
# chuẩn như build_assets.to_base. Khung rộng hơn 16:9 (2160-2520): hàng nút giá đọc cả bề rộng, chỗ khớp lấy trên cả bề
# rộng (UPGRADE_PANEL_X) và lòng bảng tạm là cột giữa (c + 18, c + 941) như bản Android lúc bố cục chưa khoá; đọc xong trả
# lại hằng số của khung chuẩn (forge đọc các hằng số này lúc gọi).
# Mũi tên giá (ARROW_GREEN, đo 17/12): chữ giá đỏ của thẻ chưa đủ tiền (upgrade_unaffordable*, Lv. 71) khớp mẫu mũi tên
# 0.69-0.72 với 6-9% điểm cam, nhưng trung bình kênh xanh lá của các điểm cam chỉ 84.4-86.6 (83 chỗ); mũi tên thật (mọi
# ảnh upgrade_* của calib kể cả lúc mờ nhất, bảng Upgrade của regressions, bản ghi rec_a / rec_b / rec_c của điện thoại:
# 490 mũi tên) 150.3-182.7. Ngưỡng 120 cách chữ đỏ 33 và mũi tên mờ nhất 30.
UPGRADE_LEFT = {'upgrade_affordable': True, 'upgrade_affordable_2': True, 'upgrade_affordable_locked_complete': True,
                'upgrade_unaffordable': True, 'upgrade_unaffordable_locked': True, 'upgrade_bought_locked': True,
                'upgrade_bought_toast': True, 'upgrade_bought_resorted': True, 'upgrade_all_locked': False,
                'upgrade_locked_complete': False, 'upgrade_idle_00': False, 'upgrade_idle_01': False}
UPGRADE_NEVER_FALSE = ('upgrade_bought_flash',)        # thẻ vừa mua loé trắng: không bao giờ "đã mua hết"
UPGRADE_LEFT_REG = {'upgrade_locked': False, 'upgrade_affordable': True, 'upgrade_affordable_2': True,
                    'upgrade_affordable_dim': True, 'upgrade_affordable_dim_2': True}     # calib/regressions, mọi cỡ
PANEL_GLOBALS = ('PRICE_ROW_REGION', 'UPGRADE_PANEL_X', 'UPGRADE_PANEL_INNER_X')


def panel_reads(img):
    """(upgrades_left, hoành độ các mũi tên giá) của ảnh đã thu về cao BASE_H; khung rộng: hằng số dời như trên."""
    saved = {k: getattr(forge, k) for k in PANEL_GLOBALS}
    w = img.shape[1]
    try:
        if w > forge.BASE_W:
            cx = (w - forge.BASE_W) // 2
            (_, y0, _, y1), (i0, i1) = forge.PRICE_ROW_REGION, forge.UPGRADE_PANEL_INNER_X
            forge.PRICE_ROW_REGION, forge.UPGRADE_PANEL_X = (0, y0, w, y1), (0, w)
            forge.UPGRADE_PANEL_INNER_X = (cx + i0, cx + i1)
        return v.upgrades_left(img), [x for x, _ in v.price_arrows(img)]
    finally:
        for k, val in saved.items():
            setattr(forge, k, val)


def kind_files(folder, kind):
    """{cỡ: đường dẫn tương đối} của <kind>_<cỡ>.png trong calib/<folder>."""
    root = os.path.join(c.CALIB, folder)
    return {f[len(kind) + 1:-4]: f'{folder}/{f}' for f in sorted(os.listdir(root))
            if f.endswith('.png') and f.rsplit('_', 1)[0] == kind}


if os.environ.get('IF_TEST_NO_CALIB') or not os.path.isdir(BS13):
    print(f'SKIP calib/{c.NATIVE} not found: upgrades_left / retry_confirm real-frame checks skipped')
else:
    for folder, table in ((c.NATIVE, {**UPGRADE_LEFT, **dict.fromkeys(UPGRADE_NEVER_FALSE)}),
                          (c.REG, UPGRADE_LEFT_REG)):
        for kind, want in table.items():
            got = {size: panel_reads(build_assets.keep_aspect(rel))[0] for size, rel in kind_files(folder, kind).items()}
            if not got:
                print(f'SKIP calib/{folder}/{kind}_*.png not found')
                continue
            ok = all(g is not False for g in got.values()) if want is None else all(g is want for g in got.values())
            check(f'calib {folder}/{kind} ({len(got)} sizes): upgrades_left '
                  f'{"never False" if want is None else want}', ok, str(got))
    # chữ giá đỏ không phải mũi tên cam: thẻ chưa đủ tiền không bao giờ bị bấm mua
    for kind in ('upgrade_unaffordable', 'upgrade_unaffordable_locked'):
        got = {size: panel_reads(build_assets.keep_aspect(rel))[1] for size, rel in kind_files(c.NATIVE, kind).items()}
        if not got:
            print(f'SKIP calib/{c.NATIVE}/{kind}_*.png not found')
            continue
        check(f'calib {kind} ({len(got)} sizes, every price red): no price arrow', all(not a for a in got.values()),
              str({s: a for s, a in got.items() if a}))
    # hộp thoại hỏi lại: chỉ trên hai ảnh có hộp thoại (cột giữa của khung, như vùng tìm nhóm giữa); không có trên popup
    # thua, màn Rèn hay hộp thoại lỗi kết nối (cùng dải xanh)
    common = os.path.join(os.path.dirname(c.TOOL), 'calib', 'game_common', c.NATIVE)
    negatives = [os.path.join(folder, f) for folder in (c.NATIVE, c.REG)
                 for f in sorted(os.listdir(os.path.join(c.CALIB, folder)))
                 if f.endswith('.png') and f.startswith(('challenge_failed_', 'main_'))]
    negatives += [os.path.join(common, f) for f in (sorted(os.listdir(common)) if os.path.isdir(common) else [])
                  if f.endswith('.png') and f.startswith('connection_')]
    seen = [(os.path.basename(rel), v.retry_confirm(base_center(rel))) for rel in negatives]
    check(f'calib Retry confirm dialog: none on the {len(seen)} failed-popup / main / connection-error frames',
          len(seen) > 0 and not any(g for _, g in seen), str([s for s in seen if s[1]]))
    for size, want in (('2340x1080', 'lit'), ('2400x1080', 'fading')):
        rel = f'{c.NATIVE}/challenge_retry_confirm_{size}.png'
        if not os.path.exists(os.path.join(c.CALIB, rel)):
            print(f'SKIP calib/{rel} not found')
            continue
        img = base_center(rel)
        score, bright, _ = v._locate(img, 'retry_ask', forge.RETRY_ASK_REGION)
        check(f'calib challenge_retry_confirm_{size} (centre crop): Retry confirm dialog {want}',
              v.retry_confirm(img) == want, f'{v.retry_confirm(img)} score {score:.3f} bright {bright:.2f}')

n_up = c.main_frame(badge=False)
n_up[316:332, 18:34] = (30, 120, 240)
n_up[319:329, 22:30] = (245, 245, 245)
check('synthetic Upgrade N badge: upgrade_new True, upgrade_badge False',
      v.upgrade_new(n_up) and not v.upgrade_badge(n_up))

n_req = c.main_frame(badge=False)
n_req[394:410, 20:36] = (30, 120, 240)
n_req[397:407, 24:32] = (245, 245, 245)
check('synthetic Request N badge: request_new True, request_dot False',
      v.request_new(n_req) and not v.request_dot(n_req))

if __name__ == '__main__':
    sys.exit(0 if c.report(results) else 1)
