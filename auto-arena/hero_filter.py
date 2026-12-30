"""Read-only Arena defense hero filter module (specs/pc/AUTO_ARENA.md §7).

Never taps the game. Reads only the 4 defense portrait slots on each Battle opponent row
(never the left player avatar) and matches against the selected heroes' round icons and skins.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import sys

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent
_SHARED = str(ROOT.parent / 'shared')
if _SHARED not in sys.path:
    sys.path.append(_SHARED)

from base_frame import BASE_H, BASE_W  # noqa: E402
from base_layout import layout, to_base  # noqa: E402
import hero_art  # noqa: E402
from vision import SLOT_STRIDE, SLOT_TOP  # noqa: E402

PORTRAIT_D = 54
PORTRAIT_X0 = 459.5
PORTRAIT_STRIDE = 62.0
PORTRAIT_Y_OFFSET = 42.0
MAX_HEROES = 4
SEARCH_REACH = 2

# Measured across 15 sizes: empty std <= 10.2, occupied std >= 29.6.
EMPTY_STD = 12.0
OCCUPIED_STD = 18.0
# Measured across all calib opponent boards: true hero NCC >= 0.910, empty/non-match <= 0.635.
MATCH_HIGH = 0.85
MATCH_LOW = 0.72


class MissingHeroIconError(RuntimeError):
    """Raised when one or more selected filter heroes have no cached round icon."""

    def __init__(self, missing_codes):
        self.missing_codes = tuple(missing_codes)
        super().__init__(f"missing hero icon(s): {', '.join(self.missing_codes)}")


@dataclass(frozen=True)
class RowEvaluation:
    slot: int
    matched: tuple[str, ...]
    count: int
    unconfirmed: bool
    eligible: bool
    scores: tuple[float, ...] = ()

    def log_line(self):
        codes = ','.join(self.matched) if self.matched else '-'
        status = 'unconfirmed' if self.unconfirmed else ('eligible' if self.eligible else 'skip')
        return f'filter slot={self.slot + 1} matched=[{codes}] count={self.count} decision={status}'


@dataclass(frozen=True)
class BoardFilterResult:
    rows: tuple[RowEvaluation, ...]
    eligible_slots: frozenset[int]
    has_unconfirmed: bool

    def log_lines(self):
        return [row.log_line() for row in self.rows]


def _portrait_mask(size=PORTRAIT_D):
    """Inner circle excluding top-left class/shield badge, top-right level badge, and bottom stars."""
    yy, xx = np.mgrid[:size, :size]
    center = (size - 1) / 2.0
    r2 = (xx - center) ** 2 + (yy - center) ** 2
    mask = (
        (r2 <= (size * 0.42) ** 2)
        & ~((xx < size * 0.34) & (yy < size * 0.42))
        & ~((xx > size * 0.66) & (yy < size * 0.42))
        & (yy < size * 0.76)
    )
    return mask


_MASK = _portrait_mask(PORTRAIT_D)
_M3 = np.repeat(_MASK[..., None], 3, axis=2).astype(np.float32)
_N_PX = float(_M3.sum())


def _prepare_template(bgra):
    if bgra.ndim == 2:
        bgr = cv2.cvtColor(bgra, cv2.COLOR_GRAY2BGR)
    elif bgra.shape[2] == 4:
        bgr = bgra[..., :3]
    else:
        bgr = bgra
    resized = cv2.resize(bgr.astype(np.float32), (PORTRAIT_D, PORTRAIT_D), interpolation=cv2.INTER_AREA)
    centered = (resized - (resized * _M3).sum() / _N_PX) * _M3
    norm = float(np.sqrt((centered * centered).sum()))
    return centered.reshape(-1) / max(norm, 1e-6)


def validate_icons(codes, data_dir=None):
    """Returns tuple of selected hero codes missing a local base round icon."""
    missing = []
    for code in codes:
        path = hero_art.round_icon_path(code, data_dir)
        if not path or not Path(path).is_file():
            missing.append(code)
    return tuple(missing)


class HeroFilter:
    """Matches Arena defense portraits only against the selected hero codes (and their skins)."""

    def __init__(self, selected_codes, mode='pick', min_match=1, data_dir=None):
        if mode not in ('pick', 'avoid'):
            raise ValueError('invalid filter mode')
        codes = tuple(selected_codes)
        if len(codes) > MAX_HEROES or len(set(codes)) != len(codes):
            raise ValueError('invalid filter heroes')
        missing = validate_icons(codes, data_dir)
        if missing:
            raise MissingHeroIconError(missing)
        self.selected_codes = codes
        self.mode = mode
        self.min_match = min_match
        self.data_dir = data_dir
        self._codes = []
        vecs = []
        for code in codes:
            variants = hero_art.load_hero_round_variants(code, data_dir)
            if not variants:
                raise MissingHeroIconError((code,))
            for _, bgra in variants:
                self._codes.append(code)
                vecs.append(_prepare_template(bgra))
        self._mat = np.stack(vecs) if vecs else None

    @classmethod
    def from_templates(cls, templates_by_code, mode='pick', min_match=1):
        """Build an offline HeroFilter directly from {code: [BGRA, ...]} for unit tests."""
        obj = cls.__new__(cls)
        obj.selected_codes = tuple(templates_by_code.keys())
        obj.mode = mode
        obj.min_match = min_match
        obj.data_dir = None
        obj._codes = []
        vecs = []
        for code, imgs in templates_by_code.items():
            for bgra in imgs:
                obj._codes.append(code)
                vecs.append(_prepare_template(bgra))
        obj._mat = np.stack(vecs) if vecs else None
        return obj

    def _match_portrait(self, frame, cx, cy):
        """Returns (code_or_None, best_score, is_unconfirmed)."""
        center_patch = cv2.getRectSubPix(frame, (PORTRAIT_D, PORTRAIT_D), (cx, cy)).astype(np.float32)
        std = float(center_patch[_MASK].std())
        if std <= EMPTY_STD:
            return None, 0.0, False
        if self._mat is None:
            return None, 0.0, False
        best_score = -1.0
        best_code = None
        for dx in range(-SEARCH_REACH, SEARCH_REACH + 1):
            for dy in range(-SEARCH_REACH, SEARCH_REACH + 1):
                patch = cv2.getRectSubPix(frame, (PORTRAIT_D, PORTRAIT_D), (cx + dx, cy + dy)).astype(np.float32)
                p = (patch - (patch * _M3).sum() / _N_PX) * _M3
                pn = float(np.sqrt((p * p).sum()))
                if pn <= 1e-6:
                    continue
                scores = self._mat @ (p.reshape(-1) / pn)
                idx = int(scores.argmax())
                if float(scores[idx]) > best_score:
                    best_score = float(scores[idx])
                    best_code = self._codes[idx]
        if std < OCCUPIED_STD:
            return None, best_score, True
        if best_score >= MATCH_HIGH:
            return best_code, best_score, False
        if best_score <= MATCH_LOW:
            return None, best_score, False
        return None, best_score, True

    def evaluate_board(self, raw, allowed_slots=(0, 1, 2), lost_slots=()):
        """Evaluate all 3 rows on an Opponents frame. Never taps."""
        if raw is None or raw.shape[0] < BASE_H or raw.shape[1] < BASE_W:
            return BoardFilterResult((), frozenset(), True)
        frame = to_base(raw)
        _, dx_c, _ = layout(frame)
        allowed_set = set(allowed_slots)
        blocked_set = set(lost_slots)
        rows = []
        eligible = set()
        any_unconfirmed = False
        for slot in range(3):
            cy = SLOT_TOP + PORTRAIT_Y_OFFSET + SLOT_STRIDE * slot
            matched = []
            scores = []
            row_unconfirmed = False
            for k in range(MAX_HEROES):
                cx = PORTRAIT_X0 + PORTRAIT_STRIDE * k + dx_c
                code, score, unconfirmed = self._match_portrait(frame, cx, cy)
                scores.append(round(score, 3))
                if unconfirmed:
                    row_unconfirmed = True
                elif code is not None and code not in matched:
                    matched.append(code)
            count = len(matched)
            if slot not in allowed_set or slot in blocked_set:
                row_eligible = False
            elif self.mode == 'pick':
                row_eligible = count >= self.min_match
            else:
                row_eligible = (not row_unconfirmed) and count < self.min_match
            if row_unconfirmed:
                any_unconfirmed = True
            if row_eligible:
                eligible.add(slot)
            rows.append(RowEvaluation(slot, tuple(matched), count, row_unconfirmed, row_eligible, tuple(scores)))
        return BoardFilterResult(tuple(rows), frozenset(eligible), any_unconfirmed)


def identify_board(raw, data_dir=None, min_score=MATCH_HIGH):
    """Identify all occupied defense hero codes on a board using all cached round icons."""
    if raw is None or raw.shape[0] < BASE_H or raw.shape[1] < BASE_W:
        return ()
    folder = Path(hero_art.round_dir(data_dir))
    if not folder.is_dir():
        return ()
    codes = []
    vecs = []
    for path in sorted(folder.glob('*.png')):
        img = hero_art.read_bgra(str(path))
        if img is None:
            continue
        codes.append(path.stem)
        vecs.append(_prepare_template(img))
    if not vecs:
        return ()
    mat = np.stack(vecs)
    frame = to_base(raw)
    _, dx_c, _ = layout(frame)
    board = []
    for slot in range(3):
        cy = SLOT_TOP + PORTRAIT_Y_OFFSET + SLOT_STRIDE * slot
        row_codes = []
        for k in range(MAX_HEROES):
            cx = PORTRAIT_X0 + PORTRAIT_STRIDE * k + dx_c
            center = cv2.getRectSubPix(frame, (PORTRAIT_D, PORTRAIT_D), (cx, cy)).astype(np.float32)
            if float(center[_MASK].std()) <= EMPTY_STD:
                continue
            best_score = -1.0
            best_code = None
            for dx in range(-SEARCH_REACH, SEARCH_REACH + 1):
                for dy in range(-SEARCH_REACH, SEARCH_REACH + 1):
                    patch = cv2.getRectSubPix(frame, (PORTRAIT_D, PORTRAIT_D), (cx + dx, cy + dy)).astype(np.float32)
                    p = (patch - (patch * _M3).sum() / _N_PX) * _M3
                    pn = float(np.sqrt((p * p).sum()))
                    if pn <= 1e-6:
                        continue
                    scores = mat @ (p.reshape(-1) / pn)
                    idx = int(scores.argmax())
                    if float(scores[idx]) > best_score:
                        best_score = float(scores[idx])
                        best_code = codes[idx]
            if best_score >= min_score and best_code is not None:
                row_codes.append(best_code)
        board.append(tuple(row_codes))
    return tuple(board)
