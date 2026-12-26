"""Cut 1:1 from native 960x540 captures where one exists; rerun after changing calib images. Each template
(except stage_icons) keeps its old size and is cut where the old one matched best, so points derived from it
(skip_point, tap_close_point) keep their meaning. stage_icons is the list icon alone: the scales icon beside it has a
padlock on accounts that have not unlocked it."""
from __future__ import annotations

import os

from arb import ASSETS, ROOT, imwrite, load_frame

CALIB = os.path.join(ROOT, 'calib')
NATIVE = 'epic_seven_1.0.1053'
ALL_NATIVE_SIZES = (
    '960x540', '1280x720', '1440x810', '1600x900', '1920x1080',
    '1440x1080', '1512x1080', '1620x1080', '1726x1080', '1728x1080', '1800x1080',
    '2160x1080', '2340x1080', '2400x1080', '2520x1080',
)
N = f'{NATIVE}/'
GAME_COMMON_CALIB = os.path.join(os.path.dirname(ROOT), 'calib', 'game_common', NATIVE)
COMMON_STATES = ('battle_auto_on', 'battle_auto_off', 'battle_auto_off_try_again', 'battle_auto_locked', 'story_dialog_skip',
                 'skip_popup_story', 'skip_tutorial_ready_supporter_auto', 'skip_tutorial_battle_auto_speed',
                 'skip_tutorial_labyrinth_large_map', 'skip_tutorial_labyrinth_clear_portal')
G = GAME_COMMON_CALIB + os.sep


def native_frame(name):
    state = name.rsplit('_', 1)[0]
    return os.path.join(GAME_COMMON_CALIB if state in COMMON_STATES else os.path.join(CALIB, NATIVE), name)


CROPS = {
    'ready_title': (N + 'ready_story_background_battling_cleared_960x540.png', (10, 10, 110, 45)),
    'start_btn': (N + 'ready_story_background_battling_cleared_960x540.png', (812, 477, 887, 510)),
    'start_quest_btn': (N + 'ready_start_quest_story_boss_uncleared_960x540.png', (817, 478, 913, 511)),
    'pe_subtitle': (N + 'purchase_energy_960x540.png', (292, 173, 672, 195)),
    'pe_leif': (N + 'purchase_energy_960x540.png', (295, 240, 354, 296)),
    'pe_stone': (N + 'purchase_energy_960x540.png', (509, 240, 568, 296)),
    'pe_buttons': (N + 'purchase_energy_960x540.png', (327, 393, 637, 435)),
    'clear_text': (N + 'clear_story_missions_done_960x540.png', (392, 320, 575, 348)),
    'clear_text_top': (N + 'clear_hunt_1920x1080.png', (397, 195, 569, 233)),
    'result_confirm': (N + 'result_story_960x540.png', (817, 475, 935, 515)),
    'result_details': (N + 'result_story_960x540.png', (700, 475, 805, 515)),
    'try_again': (N + 'try_again_960x540.png', (857, 483, 920, 508)),
    'leave_lobby': (N + 'try_again_960x540.png', (19, 473, 254, 519)),
    'supporter_title': (N + 'select_supporter_story_background_battling_cleared_960x540.png', (165, 61, 345, 91)),
    'select_team': (N + 'select_supporter_story_background_battling_cleared_960x540.png', (757, 484, 860, 512)),
    'stage_ready': (N + 'stage_info_story_background_battling_cleared_960x540.png', (800, 482, 945, 512)),
    'stage_icons': (N + 'stage_info_story_background_battling_cleared_960x540.png', (683, 481, 721, 515)),
    'supporter_ready_heart': (N + 'select_supporter_story_background_battling_cleared_960x540.png', (609, 162, 640, 187)),
    'quick_btn': (N + 'quick_battling_960x540.png', (813, 474, 880, 516)),
    'quick_toggle_on': (N + 'quick_battling_960x540.png', (904, 471, 950, 519)),
    'friend_title': (N + 'friend_request_960x540.png', (437, 114, 522, 146)),
    'friend_text': (N + 'friend_request_960x540.png', (332, 177, 627, 213)),
    'friend_buttons': (N + 'friend_request_960x540.png', (322, 373, 637, 420)),
    'tap_close': (N + 'tap_to_close_960x540.png', (436, 382, 524, 403)),
    'rank_up': (N + 'rank_up_960x540.png', (449, 158, 512, 173)),
    'skip_btn': (G + 'story_dialog_skip_960x540.png', (887, 16, 946, 42)),
    'skip_tutorial': (G + 'skip_tutorial_labyrinth_clear_portal_960x540.png', (822, 12, 920, 38)),
    'skip_text': (G + 'skip_popup_story_960x540.png', (342, 229, 617, 257)),
    'skip_buttons': (G + 'skip_popup_story_960x540.png', (319, 320, 642, 370)),
    'quick_menu_close': (N + 'stage_quick_menu_open_960x540.png', (918, 12, 943, 37)),
    'quick_menu_mark': (N + 'stage_quick_menu_open_960x540.png', (832, 428, 928, 457)),
    'stage_view_story': (N + 'stage_info_story_scroll_cleared_960x540.png', (800, 482, 945, 512)),
    'clear_portal': (N + 'friendly_stage_clear_portal_960x540.png', (443, 168, 512, 235)),
    'clear_portal_title': (N + 'friendly_stage_stop_exploring_popup_960x540.png', (415, 148, 545, 178)),
    'clear_portal_buttons': (N + 'friendly_stage_stop_exploring_popup_960x540.png', (319, 346, 642, 395)),
    'dir_n': (N + 'friendly_stage_junction_4way_960x540.png', (76, 170, 114, 208)),
    'dir_w': (N + 'friendly_stage_junction_4way_960x540.png', (76, 364, 114, 402)),
    'dir_e': (N + 'friendly_stage_junction_4way_960x540.png', (845, 170, 883, 208)),
    'dir_s': (N + 'friendly_stage_junction_4way_960x540.png', (845, 364, 883, 402)),
    'inv_title': (N + 'ready_insufficient_hero_inventory_960x540.png', (365, 152, 597, 185)),
    'inv_buttons': (N + 'ready_insufficient_hero_inventory_960x540.png', (244, 348, 718, 398)),
    'conn_unlock_title': (N + 'connection_unlocked_960x540.png', (365, 131, 596, 162)),
    'conn_unlock_ok': (N + 'connection_unlocked_960x540.png', (404, 362, 556, 414)),
    'story_team_badge': (N + 'ready_story_team_960x540.png', (120, 62, 232, 86)),
    'battle_auto_off': (G + 'battle_auto_off_960x540.png', (829, 14, 861, 42)),
}


def normalized(name):
    img = load_frame(os.path.join(CALIB, name))
    if img is None:
        raise FileNotFoundError(name)
    return img


def main():
    os.makedirs(ASSETS, exist_ok=True)
    cache = {}
    for key, (src, (x0, y0, x1, y1)) in CROPS.items():
        img = cache.setdefault(src, normalized(src))
        imwrite(os.path.join(ASSETS, f'{key}.png'), img[y0:y1, x0:x1])
        print(f'{key}: {src} {x1 - x0}x{y1 - y0}')


if __name__ == '__main__':
    main()
