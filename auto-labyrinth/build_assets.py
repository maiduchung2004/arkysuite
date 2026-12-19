"""Cut the template images (assets/<name>.png) of Auto Labyrinth from the native calibration captures.

Every template is cut 1:1 from a native 960x540 capture (the base frame, shared/base_frame.py), never resampled:
calib/epic_seven_1.0.1053 (Auto Labyrinth, BlueStacks + Steam, 19/12/2026) and the shared game frames in
e7-tools/calib/game_common (battle, story scene, Skip popup; one set for every tool). Boxes are (x0, y0, x1, y1) on the
960x540 frame; the comment names the anchor group the tool searches the mark in (L / C / R, laby.ANCHORS). Marks are
static text or icons: no numbers, player names, animated glow or map background.

assets/digits.png (Morale digit sheet) is not cut here.

Run again after adding or replacing calibration captures:  python build_assets.py
"""
from __future__ import annotations

import os

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(ROOT, 'assets')
CALIB = os.path.join(ROOT, 'calib')
NATIVE = 'epic_seven_1.0.1053'        # native captures, 19/12/2026
BASE = '960x540'                      # templates are cut from this size only (no resampling)
# Same values as auto-repeat-battle/build_assets.py (not imported: it pulls in arb.py, win32 and that tool's i18n)
ALL_NATIVE_SIZES = (
    '960x540', '1280x720', '1440x810', '1600x900', '1920x1080',
    '1440x1080', '1512x1080', '1620x1080', '1726x1080', '1728x1080', '1800x1080',
    '2160x1080', '2340x1080', '2400x1080', '2520x1080',
)
# Shared game screens (battle, story scene, Skip popup) live in the common calib that every tool reads
GAME_COMMON_CALIB = os.path.join(os.path.dirname(ROOT), 'calib', 'game_common', NATIVE)
COMMON_STATES = ('battle_auto_on', 'battle_auto_off', 'battle_auto_locked', 'story_dialog_skip', 'skip_popup_story')
N = NATIVE + '/'
G = GAME_COMMON_CALIB + os.sep        # absolute: os.path.join(CALIB, G + name) keeps it


def native_frame(name):
    """Path of a native capture `<state>_<size>.png`: the common calib for COMMON_STATES, else calib/NATIVE."""
    state = name.rsplit('_', 1)[0]
    return os.path.join(GAME_COMMON_CALIB if state in COMMON_STATES else os.path.join(CALIB, NATIVE), name)


# template name: (source capture, (x0, y0, x1, y1) on the 960x540 frame)
CROPS = {
    # Area select: "Select Team" on the green button (R)
    'area_select_team': (N + 'area_select_tirel_960x540.png', (770, 485, 868, 506)),
    # Team setup: "Start" on the green button (R) and the "Labyrinth - Team 1" tag top left (L)
    'team_start': (N + 'team_setup_tirel_960x540.png', (800, 485, 840, 505)),
    'team_title': (N + 'team_setup_tirel_960x540.png', (0, 55, 104, 97)),
    # Auto Assign popup over team setup: title (C). Never confirmed.
    'auto_assign_title': (N + 'popup_auto_assign_960x540.png', (415, 150, 545, 180)),
    # "Skip Tutorial" button top right (R)
    'skip_tutorial': (N + 'tutorial_clear_portal_tirel_960x540.png', (822, 12, 920, 38)),
    # Direction buttons at a junction: 44x44 around each button centre (laby.COMPASS)
    'cmp_n': (N + 'junction_nesw_npc_tirel_960x540.png', (75, 168, 119, 212)),
    'cmp_e': (N + 'junction_nesw_npc_tirel_960x540.png', (843, 168, 887, 212)),
    'cmp_w': (N + 'junction_nesw_npc_tirel_960x540.png', (75, 358, 119, 402)),
    'cmp_s': (N + 'junction_nesw_npc_tirel_960x540.png', (843, 358, 887, 402)),
    # In the maze: potion button bottom left without its count badge (L); top-right button bar (R, white strokes)
    'hud_potion': (N + 'junction_nesw_npc_tirel_960x540.png', (30, 486, 76, 530)),
    'topbar': (G + 'battle_auto_off_960x540.png', (738, 8, 815, 42)),
    # "..." bubble over an NPC that can still talk (C)
    'npc_bubble': (N + 'deadend_s_npc_aither_tirel_960x540.png', (420, 203, 450, 227)),
    # "Clear Portal" label over the portal (C)
    'lbl_portal': (N + 'tutorial_clear_portal_tirel_960x540.png', (445, 168, 512, 228)),
    # Two-button popups: titles and the Cancel button (C)
    'pop_camping': (N + 'popup_camping_tirel_960x540.png', (427, 149, 532, 179)),
    'pop_portal': (N + 'popup_clear_portal_tirel_960x540.png', (412, 149, 547, 179)),
    'pop_waypoint': (N + 'popup_waypoint_portal_tirel_960x540.png', (422, 149, 537, 179)),
    'pop_cancel': (N + 'popup_camping_tirel_960x540.png', (327, 351, 472, 393)),
    # "Confirm" on the right button of the Waypoint popup (C; the Clear Portal popup says "Stop Exploring" there)
    'pop_confirm': (N + 'popup_waypoint_portal_tirel_960x540.png', (530, 358, 594, 382)),
    # Large map: Close button (R); white waypoint pin (C, any place on the map)
    'map_close': (N + 'map_tirel_area1_start_960x540.png', (703, 475, 937, 517)),
    'map_pin': (N + 'map_junction_nw_tirel_960x540.png', (262, 283, 294, 322)),
    # Large map: "Training Ground" and the right end of the brown banner under the waypoint that leads to Area 2
    # (C, any place; the left end "Area 2 -" leaves the screen when the map is scrolled). The pin (map_pin match centre
    # (130, 111) on map_tirel_area1_waypoints) is (-70, -34) from the template centre: white once reached, grey before.
    'map_area2_label': (N + 'map_tirel_area1_waypoints_960x540.png', (150, 134, 250, 156)),
    # Camp: "Back" without the arrow (C; team setup shows the same arrow with "Ready"), "Conversations Left" without
    # the count (C), "..." bubble (C), "Choose Topic" (R)
    'camp_back': (N + 'camp_heroes_conv2_tirel_960x540.png', (48, 12, 95, 38)),
    'camp_left': (N + 'camp_heroes_conv2_tirel_960x540.png', (405, 485, 536, 507)),
    'camp_bubble': (N + 'camp_heroes_conv2_tirel_960x540.png', (280, 275, 322, 303)),
    'camp_topic_title': (N + 'camp_choose_topic_tirel_960x540.png', (636, 110, 786, 136)),
    # "v" mark at the end of a dialogue line (C)
    'dialog_mark': (G + 'story_dialog_skip_960x540.png', (466, 510, 494, 530)),
    # "Tap to close" (C)
    'tap_close': (N + 'camp_result_morale_tirel_960x540.png', (436, 424, 522, 442)),
    # After leaving: CLEAR (C), Battle Results on the MVP screen (R)
    'clear_text': (N + 'clear_tirel_960x540.png', (400, 203, 565, 233)),
    'mvp_results': (N + 'mvp_result_tirel_960x540.png', (700, 475, 808, 515)),
    # Defeat: FAILED (C), Leave (L), "Retry" (R), "Free" on Retry (R, paid Retry shows the Skystone price there)
    'defeat_failed': (N + 'failed_retry_paid_960x540.png', (555, 105, 685, 128)),
    'leave_btn': (N + 'failed_retry_paid_960x540.png', (22, 475, 143, 515)),
    'retry_btn': (N + 'failed_retry_paid_960x540.png', (855, 483, 905, 508)),
    'retry_free': (N + 'failed_retry_free_960x540.png', (775, 485, 822, 507)),
    # Retry popup: title, Cancel, "Free" on Confirm (C)
    'retry_title': (N + 'popup_retry_free_960x540.png', (450, 113, 510, 142)),
    'retry_pop_cancel': (N + 'popup_retry_free_960x540.png', (322, 372, 432, 412)),
    'retry_pop_free': (N + 'popup_retry_free_960x540.png', (488, 384, 526, 404)),
    # Battle (shared frames): hourglass top left without the see-through button edge (L), Auto button while off (R)
    'battle_glass': (G + 'battle_auto_off_960x540.png', (14, 44, 36, 70)),
    'battle_auto_off': (G + 'battle_auto_off_960x540.png', (828, 8, 862, 42)),
    # Story scene (shared frames): "Skip >" (R), Skip popup text and Cancel / Confirm (C)
    'skip_btn': (G + 'story_dialog_skip_960x540.png', (890, 18, 945, 40)),
    'skip_text': (G + 'skip_popup_story_960x540.png', (345, 230, 615, 255)),
    'skip_buttons': (G + 'skip_popup_story_960x540.png', (325, 322, 635, 368)),
}


def read_png(path):
    """BGR image or None (numpy read: cv2.imread cannot open paths with Vietnamese letters)."""
    try:
        return cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)
    except (OSError, ValueError):
        return None


def source(src):
    """The native 960x540 capture `src` (relative to calib/, or absolute for the common calib)."""
    img = read_png(os.path.join(CALIB, src))
    if img is None:
        raise FileNotFoundError(src)
    if img.shape[:2] != (540, 960):
        raise ValueError(f'{src}: {img.shape[1]}x{img.shape[0]}, expected a native {BASE} capture')
    return img


def build(out_dir=ASSETS, log=print):
    """Write every template of CROPS into out_dir."""
    os.makedirs(out_dir, exist_ok=True)
    cache = {}
    for key, (src, (x0, y0, x1, y1)) in CROPS.items():
        img = cache.get(src)
        if img is None:
            img = cache[src] = source(src)
        ok, png = cv2.imencode('.png', img[y0:y1, x0:x1])
        if not ok:
            raise ValueError(key)
        png.tofile(os.path.join(out_dir, f'{key}.png'))
        log(f'{key}: {os.path.basename(src)} {x1 - x0}x{y1 - y0}')


if __name__ == '__main__':
    build()
