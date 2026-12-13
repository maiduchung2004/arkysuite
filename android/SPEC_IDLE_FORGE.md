# Arkysuite for Android: Artena's Idle Forge (behaviour spec)

Tool-specific behaviour for **Artena's Idle Forge** (`tool = idle_forge`; "Idle Forge" for short). Shared platform
rules — ground rules, module tree, capture/geometry basics, foreground gate (`A11yForegroundGate`, `staleToken`,
`PanelTouchWatch`), stop semantics, app UI, preferences, diagnostics and testing — live in [`SPEC.md`](SPEC.md).
**The code is the reference:** update this file in the same change when Idle Forge behaviour changes.

`IdleForgeBot` ports PC `idle-forge/forge.py` `ForgeBot` with the same constants, thresholds, timings, no-tap areas,
stops, and job priority order: **sell → FEVER → Mission → Upgrade → Challenge → Request**. This file specifies
Android-specific behaviour and pinned contracts.

---

## 1. Settings (main screen, first tab "Forge")

- **Server** (EN `"Server"`, VI `"Máy chủ"`, first row): outlined dropdown (`>= 48 dp`, `"Global ▾"`, no hint) with
  `Asia`, `Korea`, `Japan`, `Europe`, `Global` (default), `Foundry` in that order (untranslated; unknown saved value
  reads as `Global`). Daily reset (`ForgeServers`, matching `shared/checklist.py` `SERVERS` / `period()`):
  Asia/Korea/Japan `18:00 UTC` (day before in-game date), Europe `03:00 UTC`, Global/Foundry `10:00 UTC` (`17:00` VN).
- **Tasks** (all on by default; 2-column checkboxes filled row-by-row, cells `>= 48 dp` tall, long labels wrap and
  never clip):
  - **Sell items** (when "Full" shows, or storage line reads `>= Sell at`),
  - **Buy upgrades** (until none affordable),
  - **Challenge** (when all 4 conditions hold and no upgrade is left while Buy upgrades is on; loss presses Back, never
    Retry),
  - **FEVER** (at 100% while Artena has `>= 1/4` stamina),
  - **Claim Missions**,
  - **Requests** (Daily Delivery; EN `"Requests"`, VI `"Request"`).
- **Sell at (items)** (full width under task grid with note; greyed out while Sell items is off; whole numbers only):
  blank or `0` = sell only on the red `"Full"` badge; `N >= 1` = also sell when storage `"N/cap"` reads `>= N`
  (`StorageCount`, port of `forge.py` `read_storage_count`; ~1/4 of main frames are obscured by flying `"+N"` text and
  never count). Values above capacity never trigger (`"Full"` still does).
- **Limits** (with `"i"` button opening `msg_forge_limits_help`, titled `"Limits"`, field names bold):
  - **Check every (seconds)** (EN `"Check every (seconds)"`, VI `"Kiểm tra mỗi (giây)"`): default `5`, min `3`
    (`MIN_CHECK_EVERY`).
  - **Stop after (minutes):** blank = no limit; game-away wait time (§4.1) is excluded.
- **Random tap delay / offset** (`forge_random_delay`, `forge_random_offset`, off by default): off = `0 ms` delay,
  `45 ms` hold; delay on = wait `>= uniform(50, 150) ms` and hold `uniform(50, 100) ms`; offset on = uniform within
  `forge.py` `SPREAD`, final point checked against no-tap areas before dispatch.
- **Autosave & validation (`SPEC.md` §6.5):** invalid fields get inline errors (`err_check_every`, `err_minutes`,
  `err_sell_at`) with red underline and are not saved while other settings still save.
- **Start on panel:** checks risk notice only (no target / no-limit gate).

---

## 2. Geometry, layout lock & Upgrade panel bounds

- **Full-width wide capture:** session sets `CaptureFrameSource.wideAnchors = ForgeLayout.WIDE_ANCHORS` (cleared on
  session end). Screens wider than 16:9 use full width with `baseW' = round(w * 540 / h)` (e.g. `2400 x 1080` →
  `1200`); 16:9 and barred screens work as in `SPEC.md` §2.
- **Layout lock (`ForgeLayout`):** phone UI spreads the PC UI into four offset groups — top-left `TL`, left column
  `COL`, centre `C = (baseW - 960) / 2`, right `R` (all `0` on 16:9, locking immediately). At startup on wide screens,
  `IdleForgeBot` locks offsets on the forge main screen via templates (title, Upgrade button, `"Mission"` taking the
  better of `mission_word` and `mission_word_wide`, verified with Crafting Info at `233 + C ± 4 px`, every score
  `>= 0.75`).
  - **`UNSUPPORTED_SCREEN`:** Crafting label `> 4 px` off, any lock template `> 6 px` off its row (title y `12`,
    Upgrade y `340`, `"Mission"` y `57`), or offset outside `tl in [-16, C + 16]`, `col` and `r` in
    `[-16, 2C + 16]`.
- **Before the lock on wide screens (`ForgeLayout.provisional`):** knows only `C`; title/Retry search regions and
  `TL`/`COL`/`R` no-tap areas are widened across every plausible lock.
  - Known `"Tap to close."` popups (Storage, Level Up, Crafting Info, Request, Promotion Rewards): 1 tap on
    `"Tap to close."` → `log_forge_popup_closed` (else `err_forge_popup_stuck`).
  - Upgrade panel: 1 tap on `UPGRADE_CLOSE` (empty area above panel) → main screen or known popup must follow
    (`err_forge_unexpected`). Nothing is bought before the lock.
  - Challenge result popup: Back (lost) or Confirm (won) only if `resultPopupAligned` (else `UNSUPPORTED_SCREEN`),
    counted (`log_forge_challenge_won` / `log_forge_challenge_lost`, retry after `60 s`).
  - Challenge in progress: no tap; wait up to `40 s` (excl. game-away) else `err_forge_challenge_stuck`.
  - Connection error: stops immediately.
  - **Safety gate (`ForgeLayout.tapBoxSafe`):** every pre-lock tap (centre-group) is sent only when its box with full
    random offset misses every no-tap area of every plausible lock and stays inside the frame. `"Tap to close."`, Back
    and Confirm pass up to `21:9` (refused on wider frames); `UPGRADE_CLOSE` passes on every width (proved by
    `ForgeLayoutSafetyTest`).
  - **Startup timers:** non-event/covered/unmatched screens log `wait_forge_main` once and stop with
    `err_forge_not_forge` after `10 s` (restarted after each close, max `5` `LOCK_CLOSES`; at least `30 s` after
    Back/Confirm for the return animation; counts from end of a running Challenge). A first Stop ends as `stop_user`.
- **Upgrade panel span:** `x COL + 18 .. R + 941` after lock (`UPGRADE_PANEL_PC`), `C + 18 .. C + 941` before lock
  (inside the locked span whenever `COL <= C <= R`, not guaranteed for wider `plausibleLock` offsets; full width on
  16:9). Only price arrows whose tap box lies inside this span are tapped; taps outside it are a no-tap area
  (`outside_panel`).

---

## 3. Floating panel & safe zone

- **Title & content:** `"Arkysuite · Artena's Idle Forge"` (shrinks to fit, `SPEC.md` §6.3). Idle plan:
  `"Tasks: sell, upgrade, Challenge, FEVER, missions, requests"` (enabled tasks only). Running counters: Sold,
  Upgrades, FEVER, Mission, Challenge (`forge_tile_challenges` `"Challenge N"` in both languages, short enough for
  compact lines), Request; Stop.
- **Placement:** side bar wide enough → FULL panel; otherwise compact form inside `ForgeLayout.panelSafeZone(baseW)`
  = base `(8, 80, 179 + (baseW - 960) / 2, 151)` (left art between timer and Upgrade button, above connection rows and
  Upgrade panel, left of every popup), rounded inwards to device px:
  1. Three short lines with Stop on their right (`11 sp` down to `8 sp`),
  2. If too wide (e.g. 16:9 at ~2x density), stack lines above a full-width Stop,
  3. If neither fits (e.g. 4:3), a Stop bubble `<= zone` and `<= 48 dp` (red disc inside thin panel-coloured ring,
     centred scaled label).
  Compact lines are sized for 4-digit counters and pinned to that width (overflow cut with `"…"`), so the panel never
  grows out of the zone during a run.
- **Zone guard:** `ForgeLayoutSafetyTest` proves no read, compared, or tapped region meets the safe zone. During a
  run, a panel inside the game picture outside the safe zone (`0.5` base px rounding tolerance, `panelCoversForge`)
  sets `panelBlocked` → next grab stops with `SCREEN_CHANGED`.

---

## 4. Safety rules, game-away wait & repeated taps

### 4.1 Pre-tap checks & game-not-in-front wait

- **Before every tap:** fresh frame → screen check → jittered point checked against screen no-tap areas
  (`err_forge_forbidden_tap`) → `Geometry.toDevice` (outside content or inside panel = `TAP_FAILED`). User touch wait
  matches Secret Shop (`10 s` = `TOUCH_BUSY`). `NOT_SENT` retries once after a fresh check (second `NOT_SENT` =
  `TAP_FAILED`). `CANCELLED` is never retried.
- **Game not in front (waits instead of stopping):** logs `wait_forge_game` with `gate.topPackage()` (shown on panel;
  after reinstall reads `"no signal from the game yet, switch away from the game and open it again"`), taps nothing,
  never classifies frames for the run, and resumes on `log_forge_game_back`. Wait time is excluded from `"Stop after"`,
  unknown-screen timer, and Challenge timers. A Stop while waiting ends immediately.
  - **Late window event recovery (`SPEC.md` §3.1):** while `staleToken()` is non-null, peeks one frame every `600 ms`
    (`GAME_SEEN_EVERY`, first peek `600 ms` after wait starts) via `FrameSource.peek` (portrait/refused frames return
    no frame and do not advance the `3 s` relock timeout) using `ForgeVision.gameVisible` (a screen confirmed by `>= 2`
    marks: main screen, Upgrade panel, known popup, or Challenge screen — not title alone, not connection band, not
    `challenge_intro`). Three consecutive matches (`GAME_SEEN_FRAMES`) under the same token reopen via `confirmGame`; a
    newer tracked event or other frame resets the count. Traces recent window events at wait start and reopen.
  - **Portrait & relock (`CaptureFrameSource.relockOnChange`, Idle Forge only):** while away in a portrait app,
    pillarboxed frames return no frame. Returning to landscape reuses the locked geometry (side-bar check still
    applies) only when capture size AND capture scale match (`Geometry.sameCapture`; a same-aspect resolution switch
    like `3200x1440 <-> 2400x1080` changes scale and counts as another display size). Portrait display or changed
    size/scale lasting `> 3 s` stops with `SCREEN_CHANGED`. Stale pillarboxed frames after display already reports
    landscape are ignored.
- **Look again before `"screen changed"` (`LOOK_AGAIN` `2 s`, excl. game-away):** a fresh frame failing its check
  right before a first tap looks for up to `2 s`: passes again → tap; still on a main-loop screen (`REDO_SCREENS`:
  forge, known popup, result popup, Upgrade panel, Challenge, connection error) → no tap, no error, redo later (trace
  `not clicking <what>: <screen> on screen, doing it later`); unknown/covered after `2 s` →
  `err_forge_screen_changed`. For Challenge taps (label/button), seeing `challenge_intro`, battle, or result popup
  means the Challenge started → continue without tapping.
- **Unexpected known `"Tap to close."` popup (e.g. Forge Level Up):** appearing instead of the target screen after an
  Upgrade tap (extra Upgrade tap only if forge main still shows), Storage tap (or covering storage before Sell All),
  Promotion Rewards tap, or Sell All is **not** an error: trace
  `levelup popup appeared instead of the Upgrade panel: closing it first` and return to main loop to close and repick
  (no extra tap, no Sell All re-tap; after Sell All skips `"Full"`/count check and does not count the sale). Forge
  main, unknown popup, or other screens still fail with `err_forge_unexpected`.
- **Hard error stops (dump recent frames, `SPEC.md` §7):** unknown popup (`3 s`; Request under reward banner may wait
  `20 s`, §5.5), unknown screen (`6 s`), Challenge longer than `40 s`, or connection error.

### 4.2 Repeated taps (`IdleForgeBot.tapUntil`, `MAX_TAP_TRIES = 5`)

Every action tap repeats up to **5 times** (first tap included) only when a fresh frame proves the prior tap was
ignored (same screen, trigger/button still ready/lit, target state unchanged). Each retry runs all pre-tap checks
(no-tap areas, alignment, gate) and logs `(trace) <what> tap ignored, tapping again (try k/5)`. Any screen/state
change stops retrying and returns to normal handling; a first Stop while waiting suppresses further retries. The 5th
tap waits at least `ACTION_TIMEOUT` (`6 s`) before failing with a diagnostic frame. **Retry** (lost Challenge) is never
tapped.

| Step | Proof previous tap was ignored | Wait between tries | Error after 5th ignored tap |
| :--- | :--- | :--- | :--- |
| Storage open | Forge main still up & sell still due | `1.5 s` (`STORAGE_OPEN_WAIT`) | `err_forge_no_effect` (storage, 5) |
| Sell All | Storage still up, Sell All lit, `STORAGE_COUNT_STRIP` (`STRIP_CHANGED`) & `STORAGE_SETTLE` (`PANEL_STILL`) unchanged | `3 s` (`SELL_ALL_WAIT`) | `err_forge_no_effect` (Sell All, 5) |
| Upgrade open / Request open / Challenge label | Forge main still up & trigger still present | `1.5 s` | `err_forge_no_effect` |
| Upgrade price arrow | Upgrade panel still up & same card unchanged | `5 s` | `err_forge_upgrade_no_change` (5) |
| FEVER | `100%` still shown & Artena still rested (see §5.3 for tired drain) | `2 s` (`FEVER_CONFIRM`) | `err_forge_fever_no_effect` (5) |
| Mission card | Mission card still unchanged & glowing | `2 s` (`MISSION_WAIT`) | `err_forge_no_effect` |
| Request card | Request popup + tab up & leftmost dot within `6 px` | `5 s` | `err_forge_no_effect` (Request card, 5) |
| Back / Confirm (Challenge result) | Result popup still aligned & visible | `1.5 s` (`RESULT_RETAP_WAIT`) | `err_forge_no_effect` |
| Tap to close / Upgrade close / Challenge button | Same popup / screen still up | `1 s` (`RETAP_WAIT`) | `err_forge_popup_stuck` / `err_forge_no_effect` |

---

## 5. Task-specific rules

### 5.1 Selling (`IdleForgeBot.sell`)

- Due when Sell items is on and `"Full"` shows or `StorageCount >= Sell at`. Storage box is tapped only on a fresh
  main frame where selling is still due.
- For `Sell at = N`: unreadable or `< N` frames re-check up to `2 s` (`SELL_RECHECK`), then drop quietly (retry next
  cycle). For `"Full"` gone (and not `>= Sell at`): uses `LOOK_AGAIN` (`2 s`) → drop quietly.
- Logs `log_forge_storage_full` or `log_forge_storage_at` (items, limit) once per sale.
- After an ignored Storage tap: if Stop was pressed → end job (trace
  `storage did not open and Stop was pressed: not tapping again`); if no longer due → end quietly (trace
  `storage no longer due after the ignored tap: not selling now`); if a non-storage/non-forge screen appears after the
  5th tap, waits the rest of `ACTION_TIMEOUT` then `err_forge_unexpected`.
- After Sell All is accepted, waits up to `8 s` (`SELL_TIMEOUT`) from last press for forge return (still storage →
  close with `"Tap to close."`). Afterwards verifies `"Full"` is gone (`err_forge_sell_failed`) and for `Sell at`
  verifies count is `<` tapped-frame count or unreadable (`err_forge_sell_not_less` with remaining items).

### 5.2 Buy upgrades

- Sideways card scrolling uses two-stroke `AccessibilityTapper.swipe` (move + `150 ms` hold at end point so the list
  does not fling, `SPEC.md` §6.1).
- **Card re-sorting before price tap:** if the pre-tap frame is still the Upgrade panel but the card at the arrow
  changed, do not tap and do not stop: trace `upgrade cards moved before the tap: looking again`, wait until still,
  re-read arrows and re-pick (each try uses one of `MAX_UPGRADE_TAPS` = 100 rounds). After `UPGRADE_MOVED_RETRIES` = 3
  consecutive tries without a purchase, the next triggers `LOOK_AGAIN` (`2 s`) → still moved gives
  `err_forge_screen_changed`. A skipped price re-tap because the card changed late (or another screen came) counts as a
  purchase.

### 5.3 FEVER

- Pressed only when Artena is rested (`stamina ring >= 150`); each tap waits `2 s` (`FEVER_CONFIRM`) before any next
  FEVER tap. Ignored while rested → retried up to 5 (`err_forge_fever_no_effect`); another screen returns to main loop;
  FEVER already on right before a re-tap counts as on.
- **Tired drain (not an error):** if her ring drained as the tap landed (tired on any frame of the `2 s` check, right
  after it, or before the next tap), log a trace and wait until rested. `3` consecutive tired misses
  (`FEVER_TIRED_MISSES`, resets when FEVER activates) stop with `err_forge_fever_ignored_tired` (with count).

### 5.4 Challenge

- **Only after all upgrades:** while Buy upgrades is on and due (orange arrow on Upgrade button, Upgrade not cooling),
  Upgrade goes first; Challenge runs only when no upgrade is left (no arrow, or Upgrade cooldown says none affordable),
  both on first try and after a loss. With Buy upgrades off, Challenge runs as soon as its 4 conditions hold.
- **Challenge intro (`challenge_intro`):** dimmed-forge pink anvil/hammer screen before/between the 3-2-1 countdown
  (template `challenge_intro`, NCC `>= 0.75` and brightness `> 0.7`, checked right after popups). Treated like the
  battle (no tap, `40 s` timer runs); excluded from `gameVisible` (single mark only).
- **Nothing else during Challenge start:** after the Challenge press, no job runs and nothing is tapped (even on
  transition main/popup/Upgrade frames) until `challenge_intro`, battle, or a result popup appears, or `30 s`
  (`CHALLENGE_WAIT`) elapse.
- **Battle & result popup:** nothing tapped during battle. Lost → **Back** (never Retry; retried after `60 s`, still
  after upgrades); won → **Confirm**. Both require `resultPopupAligned` (title and `"Tap to close."` within `6 px` of
  PC `x + C`, else `UNSUPPORTED_SCREEN` before any tap/re-tap). First Back/Confirm waits until `RESULT_BUTTONS` stands
  still for `0.5 s` (`POPUP_SETTLE`, no fixed pause first).

### 5.5 Requests (`IdleForgeBot.claimRequests`)

Lowest-priority job; runs after layout lock with Requests on, not done for today, and not cooling. Button dot detection
checks `REQUEST_DOT_BOX` (`>= 15` dot-orange pixels and `< 5` white pixels so an orange `"N"` badge never counts).

- **Reward banner handling (`waitRequestTab`):** an item reward banner after a claim covers `request_tab` for `> 3 s`,
  so the Request popup is recognised by bright `"Tap to close."` plus `request_tab` **or** bright `request_footer`
  (score `>= 0.75` and brightness `> 0.7` in `REQUEST_FOOTER_REGION`; dark/dimmed footer is ignored). `requestTab`
  (bright tab) is checked apart: taps and dot/stamp decisions happen **only** while `requestTab` is visible. While only the footer shows, `waitRequestTab`
  waits tapping nothing up to `20 s` (`REQUEST_BANNER_WAIT`, excl. game-away; else `err_forge_unknown_popup`, diag tag
  `request_banner`): before reading dots/stamps (`settleRequest`), during claim wait (banner time added to
  `REQUEST_TIMEOUT` and `0.5 s` no-dot count restarts after it), before second stamp read, and before `"Tap to close."`.
  Main loop sends a footer-only Request popup to the close step. A banner appearing right before the card tap gets
  `LOOK_AGAIN` (`2 s`) → treated like moved dots (cooldown + close after banner).
- **5-step claim flow:**
  1. Tap `REQUEST_BTN` (inside `request` no-tap area, allowed only for this tap) on a fresh main frame showing the dot
     (dot gone → no tap). Must open Request popup (`request_tab` or `request_footer`); known popup returns to main loop;
     else `err_forge_unexpected`.
  2. `settleRequest` (`REQUEST_BAND`, tab visible, dots still for `600 ms` `PANEL_HOLD`, max `5 s`). Verify Daily
     Delivery is selected (`REQUEST_SPECIAL_PATCH` at least `6` `REQUEST_TAB_WARM_GAP` warmer in mean `R-B` than
     `REQUEST_DAILY_PATCH`, else treat as no dot). Find dot blobs (`>= 20` dot-orange px). If no dot: check step 5 —
     sure all-Complete stores the day (no `log_forge_request_none`); otherwise logs `log_forge_request_none`, applies
     cooldown, and closes popup.
  3. Tap the leftmost dot's card item picture (`dot x + 22`, `y 227`, `x <= 839 + C`, random offset `<= (20, 10)` so it
     never reaches `<` / `>` no-tap areas at `y 238`), only while tab shows and leftmost dot is within `6 px`. One tap
     claims every finished card. Never tap Special Delivery tab, tab bar, refresh timer, or reward icons.
  4. Within `5 s` (`REQUEST_TIMEOUT`), popup must show no dot for `0.5 s` continuously (`REQUEST_CONFIRM`, dot
     reappearing restarts count): log `log_forge_request` (counter counts claim taps) → run step 5 → close with
     `"Tap to close."`. Leftover dots retry per §4.2; skipped re-tap (dots moved/gone) still counts if no dot for
     `0.5 s`, else cooldown. Screen changing meanwhile is not counted, applies `5 min` cooldown, and returns to main
     loop.
  5. **Done for the day (`requestAllComplete`):** settle `REQUEST_CARDS_REGION` (`600 ms`, max `5 s`), wait `500 ms`
     (`REQUEST_CONFIRM`) and verify on a fresh frame: both frames on Daily Delivery, no dot, diff `<= PANEL_STILL`, and
     `request_complete` (`>= REQUEST_COMPLETE_THRESHOLD` `0.5`, brightness `> 0.7`) on **all four** visible cards 1–4
     (`REQUEST_COMPLETE_REGIONS`, `±6 px` unscrolled; card 5 is clipped on `2400`/`2520`). Only then store
     `forge_request_day` = `"<server>|<in-game date>"` (UTC period at step-1 Request tap; if reset passed mid-read, do
     not store) and log `log_forge_request_done_today` once per run with next reset in local `HH:MM`.
- **Cooldown & day-done policy:**
  - While `forge_request_day` matches current server + in-game date, the job does not run even if the dot shows
    (persists across restarts; resets on new in-game day or server change).
  - Otherwise `REQUEST_COOLDOWN` = `5 min`. Consecutive `"nothing to claim"` openings double the wait:
    `5 → 10 → 20 → 30 min` max (`REQUEST_COOLDOWN_MAX`). Any claim, or seeing the main screen without the button dot,
    resets the wait to `5 min` (dot-off also trims an active doubled wait down to `5 min` since last opening).

---

## 6. Stop & run end

- **First Stop** (panel, compact, bubble, notification): finishes the current step (a purchase, closing the panel or
  popup it opened), then ends with `stop_user`. Logs `log_forge_stop_requested`; panel and notification show
  `status_stopping_step` with amber dot `#F5A623` and Stop buttons read `"Stop now"`.
- **Second Stop** (`>= 700 ms`; `< 700 ms` ignored, `SPEC.md` §4): stops at the next wait or frame. Service, capture,
  accessibility, or screen loss stops immediately.
- **`"Stop after N minutes"`:** ends with `stop_forge_time_up` (not an error).
- **Run end:** logs `log_forge_summary` (sold, upgrades, FEVER, Challenge won/lost, Mission, Request, running time
  excluding game-away waits), appends `history.csv` row (`tool = idle_forge`, `SPEC.md` §7), and updates
  `last_run_idle_forge` (clearing one tool's history clears only its last-run text). History pills for Forge errors
  whose full message names a button, screen, no-tap area, or item count use short text (`hist_forge_*`); `"Stop after"`
  shows the row's running time.

---

## 7. Known limits (Idle Forge)

- `Sell All` re-tap: a press accepted by the game that changes nothing on screen for `> 3 s` would trigger a second
  press (real sales close in `< 0.6 s` on PC; not timed on a phone).
- Very small `Sell at` value: a newly forged item landing before the storage tap frame could trigger
  `err_forge_sell_not_less`.
- `requestAllComplete` assumes the game opens Daily Delivery at the start of the list (the tool never scrolls it; a
  list left scrolled by exactly one card width could hide an unfinished card).
- `challenge_intro` has only been measured on 4:3 and 16:10 BlueStacks frames (no frame wider than 16:9 yet).
- Challenge battle and result popups before the wide layout lock have not been tried on a device yet.
- Same-aspect resolution switch (`3200x1440 <-> 2400x1080`, `Geometry.sameCapture`) has not been tried on a device yet.
- `AccessibilityTapper.swipe` failed release (`ACTION_CANCEL` on next gesture) has not been verified on a device yet.
