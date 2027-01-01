"""Build closed-set masks from private, manually labelled captures."""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'shared'))
import numpy_threads

numpy_threads.limit(1)
import cv2
import numpy as np

import bulk
import inventory as inv
import score

ROOT = Path(__file__).resolve().parent
CALIB_BS = ROOT / 'calib/epic_seven_1.0.1057'
MODIFY_SOURCES = ('modify_weapon', 'modify_weapon_90', 'modify_ring_mod')


def load(path):
    return cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_COLOR)


def samples():
    labels = json.loads((ROOT / 'tests/fixtures/inventory.json').read_text('utf-8'))
    for path in sorted((ROOT / 'calib').glob('*/inventory_*.png')):
        key = path.stem.removeprefix('inventory_').rsplit('_', 1)[0]
        yield path, inv.Reading(*labels[key])


def _make_adder(data, seen):
    def add(group, key, raw):
        if raw is None or raw.size == 0:
            return
        signature = group, str(key), raw.shape, raw.tobytes()
        if signature in seen:
            return
        seen.add(signature)
        data[f'{group}:{key}:{len(data)}'] = raw.copy()
    return add


def _add_set_icons(add, target_h):
    sets_dir = ROOT / 'assets' / 'sets'
    if not sets_dir.is_dir():
        return
    for name in score.SETS:
        path = sets_dir / f'{name}.png'
        if not path.is_file():
            continue
        im = cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_UNCHANGED)
        if im is None or im.ndim != 3 or im.shape[2] != 4:
            continue
        ys, xs = np.where(im[:, :, 3] > 20)
        if not len(xs):
            continue
        cropped = im[int(ys.min()):int(ys.max()) + 1, int(xs.min()):int(xs.max()) + 1]
        h, w = cropped.shape[:2]
        nw = max(4, round(w * target_h / h))
        resized = cv2.resize(cropped, (nw, target_h), interpolation=cv2.INTER_AREA)
        add('set_icon_bgr', name, resized[:, :, :3])
        add('set_icon_mask', name, np.where(resized[:, :, 3] > 180, 255, 0).astype(np.uint8))


def build():
    anchor = CALIB_BS / 'inventory_armor_1280x720.png'
    label = inv.gold(inv.canon(load(anchor)))[356:371, 664:769]
    data = {'label': label}
    seen = set()
    add = _make_adder(data, seen)

    for path, item in samples():
        if path.name.startswith('inventory_ring_4_'):
            continue  # Held out for validation.
        fields = inv.regions(load(path), label)
        if fields is None:
            raise ValueError(path)
        if item.mod is not None:
            add('mod', 'icon', fields['names'][item.mod + 1][2:21, 125:144])
        for name in ('level', 'locked'):
            add(name, getattr(item, name), fields[name])
        words = inv.split_title_words(fields['title'])
        if len(words) < 2:
            raise ValueError(path)
        add('rarity', item.rarity, words[-2][4])
        add('slot', item.slot, words[-1][4])
        add('set', item.gear_set, fields['set'])
        texts = []
        for i, (stat, value) in enumerate([(item.main, item.shown), *item.subs]):
            if item.mod == i - 1:
                fields['names'][i][:, 124:] = 0
            add('sub' if i else 'main', stat.removesuffix('_pct'), fields['names'][i])
            texts.append(str(value) + ('%' if stat in score.PERCENT else ''))
        texts += [''] * (5 - len(texts)) + [str(item.points)]
        numbers = list(fields['numbers'])
        if item.enhance:
            numbers.append(fields['enhance'])
            texts.append(f'+{item.enhance}')
        for text, raw in zip(texts, numbers):
            boxes = inv.spans(raw)
            if len(boxes) != len(text):
                continue
            for key, (x, end) in zip(text, boxes):
                crop = raw[:, x:end]
                _, y, _, h = cv2.boundingRect((crop > 125).astype(np.uint8))
                add('badge' if text.startswith('+') else 'glyph', key, crop[y:y+h])
    native_badge_digits = {name.split(':')[1] for name in data if name.startswith('badge:')}
    for digit in '0123456789':
        if digit in native_badge_digits:
            continue
        glyphs = [raw for name, raw in data.items() if name.startswith(f'glyph:{digit}:')]
        for raw in glyphs[:6]:
            add('badge', digit, inv.scale_glyph_for_badge(raw))
    _add_set_icons(add, 32)
    np.savez_compressed(inv.MODEL, **data)


def _add_chars(add, group, text, mask, thr=80):
    boxes = bulk.char_spans(mask, thr=thr)
    if len(boxes) != len(text):
        return False
    for ch, (a, b) in zip(text, boxes):
        crop = bulk.crop_ink(mask[:, a:b], thr=thr)
        if crop is not None:
            add(group, ch, crop)
    return True


def _backfill_digits(add, data, target_group, source_groups, chars, target_h, thr=80):
    present = {name.split(':')[1] for name in data if name.startswith(f'{target_group}:')}
    for ch in chars:
        if ch in present:
            continue
        for sg in source_groups:
            cands = [raw for name, raw in data.items() if name.startswith(f'{sg}:{ch}:')]
            if cands:
                for raw in cands[:4]:
                    scaled = bulk.scale_glyph(raw, target_h, thr=thr)
                    if scaled is not None:
                        add(target_group, ch, scaled)
                break


def build_bulk():
    path_b1 = CALIB_BS / 'bulk_1920x1080.png'
    path_b2 = CALIB_BS / 'bulk_2_1920x1080.png'
    if not (path_b1.is_file() and path_b2.is_file()):
        return
    labels = json.loads((ROOT / 'tests/fixtures/bulk.json').read_text('utf-8'))
    b1 = load(path_b1)
    b1_gray = cv2.cvtColor(b1, cv2.COLOR_BGR2GRAY)
    data = {
        'anchor_arrange': b1_gray[115:165, 1210:1470].copy(),
        'anchor_plus3': b1_gray[985:1045, 55:320].copy(),
    }
    seen = set()
    add = _make_adder(data, seen)

    for key in ('bulk', 'bulk_2'):
        img = load(CALIB_BS / f'{key}_1920x1080.png')
        for idx, raw_cell in enumerate(labels[key]):
            if raw_cell is None:
                continue
            r, col = divmod(idx, bulk.GRID_COLS)
            x0, y0 = bulk.CARD_XS[col], bulk.CARD_YS[r]
            card = img[y0:y0 + bulk.CARD_H, x0:x0 + bulk.CARD_W]
            cell = bulk.BulkCell(*raw_cell)

            # Score digits.
            _add_chars(add, 'score_glyph', str(cell.points), bulk.gold_mask(card[136:172, 24:120]), thr=80)

            # Level digits (borderless y=27..46; keep tens digit on unlocked cards).
            ones_crop = bulk.crop_ink(bulk.gold_mask(card[27:46, 36:49]), thr=80)
            if ones_crop is not None:
                add('level_glyph', str(cell.level)[-1], ones_crop)
            tens_mask = bulk.gold_mask(card[27:46, 22:35])
            if len(bulk.char_spans(tens_mask, thr=80)) == 1 and str(cell.level).isdigit() and len(str(cell.level)) == 2:
                tens_crop = bulk.crop_ink(tens_mask, thr=80)
                if tens_crop is not None:
                    add('level_glyph', str(cell.level)[0], tens_crop)

            # Enhancement badge (+3, +12, +15).
            if cell.enhance > 0:
                b_ink = bulk.white_ink(card[6:38, 86:136], thr=185)
                _add_chars(add, 'badge_glyph', f'+{cell.enhance}', b_ink, thr=110)

            # Main icon & value.
            main_base = cell.main.removesuffix('_pct')
            add('main_icon', main_base, cv2.cvtColor(card[10:44, 134:172], cv2.COLOR_BGR2GRAY))
            m_text = (f'{cell.shown:,}' if cell.shown >= 1000 else str(cell.shown)) + ('%' if cell.main in score.PERCENT else '')
            _add_chars(add, 'main_glyph', m_text, bulk.bright_neutral_mask(card[6:48, 174:288], min_val=145, max_sat=45), thr=90)

            # Substat rows.
            for r_idx, ((stat, val), roll_n, gain) in enumerate(zip(cell.subs, cell.rolls, cell.gains)):
                sy0, sy1 = bulk.SUB_YS[r_idx]
                s_base = stat.removesuffix('_pct')
                add('sub_icon', s_base, cv2.cvtColor(card[sy0 + 4:sy1 - 4, 140:168], cv2.COLOR_BGR2GRAY))
                row_bgr = card[sy0:sy1, 172:352]
                v_mask = bulk.neutral_mask(row_bgr[:, :60], min_val=92, max_sat=45)
                s_text = str(val) + ('%' if stat in score.PERCENT else '')
                _add_chars(add, 'sub_glyph', s_text, v_mask, thr=75)
                if gain > 0 or roll_n > 1:
                    extra_bgr = row_bgr[:, 60:]
                    extra_mask = np.maximum(bulk.orange_mask(extra_bgr), bulk.neutral_mask(extra_bgr, min_val=95, max_sat=45))
                    if r_idx == 0:
                        extra_mask[:6, 58:] = 0
                    o_txt = f'(+{gain}' + ('%)' if stat in score.PERCENT else ')') + f'({roll_n - 1})'
                    _add_chars(add, 'orange_glyph', o_txt, extra_mask, thr=80)

    # Backfill missing digits/symbols across groups using scaled glyphs.
    _backfill_digits(add, data, 'level_glyph', ('score_glyph', 'sub_glyph', 'main_glyph'), '0123456789', 16)
    _backfill_digits(add, data, 'badge_glyph', ('sub_glyph', 'score_glyph', 'main_glyph'), '0123456789', 14, thr=110)
    _backfill_digits(add, data, 'orange_glyph', ('sub_glyph', 'main_glyph', 'score_glyph'), '0123456789%', 16)
    _backfill_digits(add, data, 'score_glyph', ('sub_glyph', 'main_glyph'), '0123456789', 18)
    _backfill_digits(add, data, 'main_glyph', ('sub_glyph', 'score_glyph'), '0123456789%', 22, thr=90)
    _backfill_digits(add, data, 'sub_glyph', ('main_glyph', 'score_glyph'), '0123456789%', 16)
    _add_set_icons(add, 48)
    np.savez_compressed(bulk.BULK_MODEL, **data)


def build_enhance():
    path_e1 = CALIB_BS / 'enhance_1920x1080.png'
    path_e2 = CALIB_BS / 'enhance_2_1920x1080.png'
    modify = {key: CALIB_BS / f'{key}_1920x1080.png' for key in MODIFY_SOURCES}
    if not (path_e1.is_file() and path_e2.is_file() and all(path.is_file() for path in modify.values())):
        return
    labels = json.loads((ROOT / 'tests/fixtures/bulk.json').read_text('utf-8'))
    e1 = load(path_e1)
    e1_gray = cv2.cvtColor(e1, cv2.COLOR_BGR2GRAY)
    data = {
        'anchor_score': e1_gray[600:650, 48:310].copy(),
        'anchor_enhance': e1_gray[950:1035, 1005:1245].copy(),
        'anchor_modify': cv2.cvtColor(load(modify[MODIFY_SOURCES[0]]), cv2.COLOR_BGR2GRAY)[965:1020, 985:1105].copy(),
    }
    seen = set()
    add = _make_adder(data, seen)

    for key in ('enhance', 'enhance_2'):
        img = load(CALIB_BS / f'{key}_1920x1080.png')
        item = bulk.EnhanceReading(*labels[key])

        # Title rarity & slot words.
        title_bgr = img[160:202, 205:535]
        tc = title_bgr.max(axis=2)
        t_mask = np.where((tc > 125) & (title_bgr.min(axis=2) < 165), tc, 0).astype(np.uint8)
        words = inv.split_title_words(t_mask)
        if len(words) >= 2:
            add('rarity', item.rarity, words[-2][4])
            add('slot', item.slot, words[-1][4])

        # Level ones-digit (clear of lock icon and gold border).
        lv_crop = bulk.crop_ink(bulk.gold_mask(img[148:170, 85:101]), thr=80)
        if lv_crop is not None:
            add('level_glyph', str(item.level)[-1], lv_crop)

        # Badge (+4).
        if item.enhance > 0:
            _add_chars(add, 'badge_glyph', f'+{item.enhance}', bulk.white_ink(img[124:176, 150:216], thr=170), thr=110)

        # Main stat name & value.
        m_name = bulk.bright_neutral_mask(img[326:370, 95:355], min_val=135, max_sat=45)
        m_crop = bulk.crop_ink(m_name, thr=80)
        if m_crop is not None:
            add('main', item.main.removesuffix('_pct'), m_crop)
        m_text = str(item.shown) + ('%' if item.main in score.PERCENT else '')
        _add_chars(add, 'main_glyph', m_text, bulk.bright_neutral_mask(img[326:370, 360:550], min_val=145, max_sat=45), thr=90)

        # Substat rows.
        for r_idx, ((stat, val), roll_n, gain) in enumerate(zip(item.subs, item.rolls, item.gains)):
            sy0, sy1 = bulk.ENHANCE_PANEL.subs[r_idx]
            name_bgr = img[sy0:sy1, 52:370]
            val_bgr = img[sy0:sy1, 370:555]
            n_crop = bulk.crop_ink(bulk.neutral_mask(name_bgr, min_val=95, max_sat=45), thr=80)
            if n_crop is not None:
                add('sub', stat.removesuffix('_pct'), n_crop)
            s_text = str(val) + ('%' if stat in score.PERCENT else '')
            _add_chars(add, 'sub_glyph', s_text, bulk.neutral_mask(val_bgr, min_val=105, max_sat=45), thr=105)
            if roll_n > 1:
                _add_chars(add, 'orange_glyph', f'({roll_n - 1})', bulk.orange_mask(name_bgr), thr=80)
            if gain > 0:
                g_txt = f'(+{gain}' + ('%)' if stat in score.PERCENT else ')')
                _add_chars(add, 'orange_glyph', g_txt, bulk.orange_mask(val_bgr), thr=80)

        # Equipment score gold digits only.
        sp = img[602:642, 390:555]
        sb, sg, sr = sp[:, :, 0].astype(np.int16), sp[:, :, 1].astype(np.int16), sp[:, :, 2].astype(np.int16)
        s_gold = np.where((sr > 170) & (sg > 165) & (sb < 120), sr, 0).astype(np.uint8)
        _add_chars(add, 'score_glyph', str(item.points), s_gold, thr=80)

        # Set name.
        set_crop = bulk.crop_ink(bulk.bright_neutral_mask(img[660:698, 100:380], min_val=135, max_sat=45), thr=80)
        if set_crop is not None and item.gear_set:
            add('set', item.gear_set, set_crop)

    for key, path in modify.items():
        img = load(path)
        item = bulk.EnhanceReading(*labels[key])
        for i, ((y0, y1), roll_n) in enumerate(zip(bulk.MODIFY_PANEL.subs, item.rolls)):
            count, mark, ink = bulk.roll_count_ink(img[y0:y1, 52:400])
            if (mark is None) != (i != item.mod) or (count is None) != (roll_n == 1 or i == item.mod):
                raise ValueError(path)
            if mark is not None:
                data['mod_mark'] = bulk.crop_ink(ink[:, slice(*mark)], thr=130)
            if count is not None:
                add('roll_glyph', str(roll_n - 1), bulk.crop_ink(ink[:, slice(*count[1])], thr=130))

    # Import cropped & scaled word templates and digit backfills from inventory.npz.
    if inv.MODEL.is_file():
        with np.load(inv.MODEL) as idata:
            for grp, sc in (('rarity', 1.45), ('slot', 1.45), ('main', 1.55), ('sub', 1.52), ('set', 1.40)):
                for name in idata.files:
                    if not name.startswith(grp + ':'):
                        continue
                    key_name = name.split(':', 1)[1].split(':')[0]
                    cropped = bulk.crop_ink(idata[name], thr=60)
                    if cropped is None:
                        continue
                    h, w = cropped.shape[:2]
                    resized = cv2.resize(cropped, (max(2, round(w * sc)), max(2, round(h * sc))),
                                         interpolation=cv2.INTER_CUBIC)
                    add(grp, key_name, resized)
            for name in idata.files:
                if name.startswith('badge:'):
                    ch = name.split(':')[1]
                    scaled = bulk.scale_glyph(idata[name], 20, thr=110)
                    if scaled is not None:
                        add('badge_glyph', ch, scaled)
            for name in idata.files:
                if name.startswith('glyph:'):
                    ch = name.split(':')[1]
                    for target_g, th in (('main_glyph', 24), ('sub_glyph', 20), ('score_glyph', 20),
                                         ('level_glyph', 18), ('orange_glyph', 20), ('badge_glyph', 18)):
                        if target_g == 'level_glyph' and not ch.isdigit():
                            continue
                        scaled = bulk.scale_glyph(idata[name], th, thr=110 if target_g == 'badge_glyph' else 80)
                        if scaled is not None:
                            present = {k.split(':')[1] for k in data if k.startswith(f'{target_g}:')}
                            if ch not in present:
                                add(target_g, ch, scaled)
    _backfill_digits(add, data, 'level_glyph', ('score_glyph', 'sub_glyph', 'main_glyph'), '0123456789', 18)
    _backfill_digits(add, data, 'badge_glyph', ('sub_glyph', 'main_glyph', 'score_glyph'), '0123456789', 18, thr=110)
    _backfill_digits(add, data, 'orange_glyph', ('sub_glyph', 'main_glyph', 'score_glyph'), '0123456789%', 20)
    _backfill_digits(add, data, 'roll_glyph', ('sub_glyph', 'main_glyph', 'score_glyph'), '12345', 24, thr=130)
    _add_set_icons(add, 45)
    np.savez_compressed(bulk.ENHANCE_MODEL, **data)


if __name__ == '__main__':
    build()
    build_bulk()
    build_enhance()
