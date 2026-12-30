# Tool icon sources

Pictures from *Epic Seven*, kept with their own colours and shadows as in the game lobby. `assets/scripts/make_icons.py` turns them into the
tool icons (`assets/{shop,repeat,draft,gear,forge,labyrinth,arena}_{n}.png`, 28 to 48 px). The light-theme icons (`*_light_{n}.png`) drop
the baked-in shadow around each picture and all get the same shadow, so the seven icons look equally dark on a light background.

| File | From the game | Tool |
| --- | --- | --- |
| `shop.svg` | The "??" Secret Shop button of the lobby, redrawn as SVG: outline traced from `icon_alarm_secretshop`, fill and shadow taken from `renew_icon_quick_secretshop` (both only 64 px) | Secret Shop |
| `repeat.png` | `main_hud_btn_battle` (lobby Battle button) | Auto Repeat Battle |
| `draft.png` | The original white card-and-checkmark icon for World Arena Draft: [`img/icon_menu_draft.png`](https://github.com/CeciliaBot/E7Assets-Temp/blob/main/assets/img/icon_menu_draft.png) (game filename, 100 × 100 px). Original alpha and geometry unchanged; neutral silver luminance matching `labyrinth.png`. | Draft Helper |
| `arena.png` | `main_hud_btn_arena` (lobby Arena button) | Auto Arena |
| `gear.png` | `icon_menu_equip2` | Gear Check |
| `forge.svg` | The hammer and anvil of the Strike button in the Artena's Idle Forge event, redrawn as SVG with the colours and shadow of `shop.svg` | Artena's Idle Forge |
| `labyrinth.png` | The original white maze-and-arrow icon beside Labyrinth on the Battle menu: [`img/icon_menu_layrinth.png`](https://github.com/CeciliaBot/E7Assets-Temp/blob/main/assets/img/icon_menu_layrinth.png) (game filename, 100 × 100 px). The original alpha and geometry are unchanged; only neutral silver luminance, before the shared size and sharpening pipeline. | Auto Labyrinth |

The Leif icon in Auto Repeat Battle (`auto-repeat-battle/assets/ui/leif_{n}.png`, `ic_item_leif_{n}.png` on Android) is the item picture
`token_light` of the game, from [CeciliaBot/E7Assets-Temp](https://github.com/CeciliaBot/E7Assets-Temp).

The other source images were taken from the community asset mirrors [CeciliaBot/E7Assets-Temp](https://github.com/CeciliaBot/E7Assets-Temp) and
[huyulong1993/E7Assets](https://github.com/huyulong1993/E7Assets).
The images © Smilegate; Arkysuite is an unofficial fan project, see the disclaimer in the main README.
