# Arkysuite for Android: Secret Shop (behaviour spec)

Tool-specific behaviour for **Secret Shop** (`tool = secret_shop`, default). Shared platform rules — ground rules,
module tree, capture/geometry basics, geometry lock, foreground gate (`A11yForegroundGate`, `staleToken`,
`PanelTouchWatch`), stop semantics, app UI, preferences, diagnostics and testing — live in [`SPEC.md`](SPEC.md).
**The code is the reference:** update this file in the same change when Secret Shop behaviour changes.

---

## 1. WIDE and LETTERBOX balance-reading rules (`RealShopVision.forGeometry`)

- **WIDE screens (20:9+ phones):** the content is the **centre 16:9 crop** of the wide area and the base frame stays
  960 wide, so every PC constant applies unchanged. The bot runs and buys directly: there is **no LOOK mode and no
  "verify geometry before buying" gate**; safety comes from `isShop` before every gesture, the 0.80 popup item check,
  the balance proof, and the geometry lock (`SPEC.md` §2.3).
- Because Epic Seven pins the top-right HUD (Gold, Skystone, bell) to the screen's right edge, wider frames (> ~2.1:1)
  shift Gold and Skystone right over a background streak inside the PC `STONE_BOX_W`, and scale-2 downsampling blurs
  odd-column digit strokes. `RealShopVision.forGeometry` (used by `OverlayService`) sets `RealShopVision.wide = true`
  on WIDE geometries while `resourceBoxes` keeps the PC boxes (all other geometries read exactly as on PC/Steam 16:9):
  1. **Box cut just after the number** (`Segmenter.cutAfterNumber`, Gold and Skystone): the box ends `END_PAD` (3)
     columns past the last ink column (`min channel > CUT_THRESHOLD` 120) before the first blank run of `END_GAP` (17,
     more than twice `MAX_GAP`) columns. Using ink columns below the kNN threshold (170) keeps thin, merged, or faded
     digits inside the box so the glyph reader still vetoes instead of truncating a number. If no blank run reaches
     `END_GAP`, the PC box is kept (may return null, never a wrong number).
  2. **Second HUD column phase** (`WideFrame.hudAlt`, WIDE at capture scale 2 only): `FrameNormalizer` samples rows
     `0..50` one capture column further right. Skystone is read in whichever phase matches the stone icon better (box
     and cut come from that phase). Gold is read on the base frame first and retried in `hudAlt` (with its own box and
     cut) when the base frame gives null (`RealShopVision.readGold`). Every retry keeps the full `NumberReader.read`
     contract (never relaxes acceptance; both may return null, never a wrong number).
- **LETTERBOX second HUD row phase** (tablets; non-WIDE, `RealShopVision.wide = false`): for any non-WIDE geometry
  with capture scale > 1 and a capture row under the content, `FrameNormalizer` builds `WideFrame.hudAlt` from rows
  `0..50` of the content resized one capture row lower at the same scale (`Resize.areaU8(..., rows = HUD_ROWS)`),
  recovering digits blurred by fractional scaling. Both Gold (`RealShopVision.readGold`) and Skystone
  (`RealShopVision.readStone`) retry in `hudAlt` when the base frame returns null, under the full `NumberReader.read`
  rule. `FULL_16_9`, `PILLARBOX` (no row under content) and scale 1 get no `hudAlt`.
- **Wide anchors:** `ShopLayout` supports per-entry anchors (`Anchor` LEFT/CENTER/RIGHT, `forWidth(baseW')`) and
  `GeometryDetector` can build a full-width `baseW' = round(w * PC_H / h)` layout when given non-CENTER anchors.
  Secret Shop leaves `CaptureFrameSource.wideAnchors` empty (covered by `TapJitterTest` and `GeometryTest`); Idle
  Forge uses this path (`SPEC_IDLE_FORGE.md` §2).

---

## 2. Vision and OCR (PC parity)

- All base-frame regions, tap points, button boxes and thresholds live in `ShopLayout` (single source; Kotlin comments
  cite Python lines). Key thresholds: item `0.70`, screen mark `0.75` (`bright > 0.7` = shop, `<= 0.7` = covered),
  **popup item `0.80`**, connection retry `0.80`, gold icon `0.85`, stone icon `0.75`, `STILL_DIFF` `3.0`,
  `NEW_LIST_ICON_DIFF` `15`, `SETTLE_CALM` `1.0`.
- `ShopVision` is the bot's only view of a frame; keep it an interface (bot tests use a symbolic fake).
- **Parity contract:** vision decisions must match the PC code on the same frame. The parity data is the truth: if a
  case fails, fix the code, never the data or tolerance.
  - `Gray.bgr2gray` is OpenCV **5** exact: `(B*3735 + G*19235 + R*9798 + 16384) shr 15` (verified across all 16.7 M
    colours against cv2 5.0.0).
  - `Resize.areaU8` / `areaF32` reproduce `cv2.resize(..., INTER_AREA)` (u8 within ±1, float within `1e-5`).
  - `Ncc` reproduces `TM_CCOEFF_NORMED`, summed over channels, with OpenCV's guard (`num/t` if `|num| < t`,
    `sign(num)` if `|num| < 1.125 t`, else `0`).
- **NCC speed-up** (`Ncc.exact = false` default; `matchMap` always exact; big exact searches may split across threads
  via `Ncc.parallel`): when `pyramidWorthIt`, both images are 2x2-averaged and searched exactly at half size:
  - `findAll`: coarse positions with score `>= thr - 0.20` are re-scored exactly on `2c-2 .. 2c+3` on both axes; every
    other position is `-1`, then the PC suppression loop runs.
  - `best`: up to 16 coarse 3x3 local maxima (highest first) are re-scored on their 2x2 block, then hill-climbed over
    8 neighbours (at most 6 steps); candidates more than `0.30` below the best exact score are skipped.
  - Reported scores are exact. `FixtureParityTest` verifies `exact = true` and `false` give equal decisions and
    positions; only allowed deviation is a pyramid `best` match with exact score `< 0.60` (`NOISE_FLOOR`, well below
    every decision threshold).
- **Number reading** (`NumberReader.read`, `Long`, parity with `ocr.py`):
  - A kNN read (`^\d{1,3}(,\d{3})*$`) is **sure** when every digit's margin is `>= 0.02`.
  - Accepted when the glyph reader returns the same number AND (the kNN read is sure, OR every kNN digit has margin
    `>= AGREE_MARGIN` `0.01`, except any digit where the glyph reader beats every other digit by `>= GLYPH_SURE`
    `0.06` = 1.5 x `GLYPH_MARGIN`, which needs no kNN margin — `NumberReader.agrees`, k-th with k-th, equal digit
    count required).
  - With a null glyph read, accept only a sure kNN read equal to the caller's expected `accept` value.
  - `readResources` / `readResource` apply the WIDE and LETTERBOX `hudAlt` retries (§1).

---

## 3. The bot loop (`ShopBot.run`)

`ShopBot` ports PC `ShopBot` (adb branch) with the Android safety rules below. It runs on one thread (`arkysuite-bot`);
`run()` blocks and returns a `StopReason` (message arguments in `stopArgs`). No pause/resume, no LOOK mode.

1. **Pre-checks:** targets not empty (`NO_TARGETS`); a refresh limit is set or the user confirmed "no limit"
   (`msg_no_limit` dialog), else `UNEXPECTED`.
2. **First grab:** no geometry = `TAP_FAILED`. `ensureShop` (10 s) or `NOT_SHOP` with a diagnostic frame.
3. **Initial balance:** read Gold and Skystone steadily (3 equal reads while shop shows). Either unreadable: log
   `hint_unreadable` and stop with `UNREADABLE_BALANCE` before any tap.
4. **Startup Stop:** a Stop pressed during steps 1–3 ends here with nothing done; otherwise rounds start
   (`log_started`).
5. **Round:** scroll top -> scan-and-buy -> scroll bottom -> scan-and-buy. If stop requested, stop now (no refresh).
   If a scan hit a stop reason (e.g. gold short), stop with it. Otherwise read Skystone, check limits
   (`MAX_REFRESHES`, `SKYSTONE_SHORT`, `ALL_BOUGHT`), refresh, and start the next round.
6. **Error diagnostics:** error stops dump recent frames to disk (`SPEC.md` §7), except `GAME_NOT_ON_TOP` and
   `GAME_NO_SIGNAL` (those frames may show another app).

Details differing from or easy to miss in PC code:

- **Scrolling** (`scrollList`, 7 attempts): attempt 0 swipes 5 notches (60 base px each) from `LIST_POINT` in
  `SWIPE_MS` (300 ms); attempts 1–3 swipe the same in `SWIPE_RETRY_MS` (600 ms); attempts 4–6 drag y `149 <-> 477`
  (`DRAG_Y`) in 600 ms. List position is checked after every swipe; a `NOT_SENT` swipe retries once after a fresh
  `isShop` check. If buying shifted the list, swipe back and scan again. Failing all 7 = `SCROLL_TOP` /
  `SCROLL_BOTTOM`.
- **Scan** (`scanAndBuy`): at most 6 buys per scan in target order Covenant, Mystic, Friendship. A sold-looking Buy
  button is re-checked for `0.5 s` (`SOLD_RECHECK`) before skipping. Gold is read (baseline) before each buy; below
  expected = `RESOURCE_LOW`. After a buy waits up to `2 s` (`POST_BUY_SETTLE`) for the other rows to look as before.
- **Connection errors** while waiting: tap `CONNECTION_TAP` at most every `3 s` while `isConnectionError`, up to
  `60 s`. A confirm button is never re-tapped.
- **User touches:** a touch in the last `1 s` means busy; wait in `50 ms` steps; `> 10 s` = `TOUCH_BUSY`. A touch also
  forgets which end of the list is showing.

---

## 4. Purchase safety

### 4.1 Before every gesture (`ready` + `click`)

1. Wait while the user touches the screen (§3).
2. Grab a **fresh frame**.
3. **Game-on-top gate:** `gate.gameOnTop()` must be true, else `GAME_NOT_ON_TOP` (log `log_gate_blocked` with
   `gate.topPackage()`), or `GAME_NO_SIGNAL` (`err_game_no_signal`) when the gate reports `ForegroundGate.NO_SIGNAL`
   (`SPEC.md` §3.1). While shut by a late window event (`staleToken()` non-null): 3 `FrameSource.peek` checks
   (`GAME_SEEN_FRAMES`) `600 ms` apart (`GAME_SEEN_EVERY`) must all pass `isShop` under the same token to reopen via
   `confirmGame`. A newer tracked window event, the game's own event, a portrait/refused frame or any non-shop frame
   ends the checks at once (and traces the recent window events).
4. **Screen check:** caller's check on that frame (`isShop`, buy popup, refresh popup...) must pass, else
   `SCREEN_CHANGED` with a diagnostic frame.
5. Map tap point with `Geometry.toDevice`: outside content rect or inside panel rect = `TAP_FAILED`.
6. Check gate again right before `Tapper.tap` (`AccessibilityTapper` also returns `NOT_SENT` if gate closed or
   service gone).

### 4.2 One-shot and retryable taps

| tap | kind | rule |
|---|---|---|
| Row Buy button | retryable | `clickUntil`: 2 attempts, re-check before 2nd; only opens a popup |
| **Buy Confirm** | **one-shot** | exactly 1 tap; popup still open after `12 s` (`SERVER_TIMEOUT`) = `BUY_POPUP_STUCK` |
| Buy Cancel | retryable | `closePopup`, 3 attempts of `2.5 s` |
| Refresh button | retryable | `clickUntil`, 2 attempts |
| **Refresh Confirm** | **one-shot** | exactly 1 tap; still open after `12 s` = `REFRESH_POPUP_STUCK` |
| Refresh Cancel | retryable | 3 attempts |
| Connection tap | retryable | at most every `3 s`, only while `isConnectionError` |
| List swipe | retryable | position checked after every swipe |

- Retryable `NOT_SENT`: re-check and send once more; second `NOT_SENT` = `TAP_FAILED`.
- One-shot confirm: `NOT_SENT` = `TAP_FAILED` (nothing spent). `CANCELLED` (may have reached the game) = counted,
  marked unverified, stop with `UNCERTAIN_BUY` / `UNCERTAIN_REFRESH`.
- Before any confirm or cancel tap the area around the button must be still (`waitSettled`).

### 4.3 Popup item check (`0.80`)

After the buy popup opens, its item picture must match the target at **`>= 0.80`** (`POPUP_ITEM_THRESHOLD`, best of
96/100/104 % templates). A fading-in popup is re-checked up to `1 s`. Below `0.80`: Cancel -> `WRONG_ITEM` (closed) or
`WRONG_ITEM_OPEN` (Cancel did not close it). Confirm's own screen check requires the same popup with `>= 0.80` on the
fresh frame.

### 4.4 Balance proof

- No buy or refresh happens before Gold and Skystone were read steadily (`UNREADABLE_BALANCE`, no tap).
- **Buy** is proved only when Gold settles at `before - price` (3 equal reads); **refresh** only when Skystone settles
  at `before - 3`. Values strictly between `expected` and `before` are pending and keep waiting.
- Not proved: `mismatch` (steady other value for `1.5 s`) = `BUY_UNVERIFIED` / `REFRESH_UNVERIFIED`; unreadable for
  `2 s` = `UNCERTAIN_BUY` / `UNCERTAIN_REFRESH`; timeout after a connection error = `CONNECTION` (wrapping inner
  reason). All stop with a diagnostic frame.
- **Counting:** once a confirm tap was delivered, the action is always counted in `Stats` (bought, gold spent,
  refreshes, Skystone spent), proved or not, even when a stop or capture loss ends the wait. Unproved actions also
  increment `unverified`. A popup stuck past `SERVER_TIMEOUT` is marked unverified and not counted.

---

## 5. Timing and tap constants

Pinned by `TapJitterTest.timingConstantsArePinned`; changing any value needs the owner's decision.

| constant | value | where |
|---|---|---|
| Random tap delay | **off by default**: `0 ms` before tap, hold `45 ms` (`FIXED_HOLD_MS`) | `TapPlan` |
| Random tap delay ON | delay uniform `50-150 ms`, hold uniform `50-100 ms` | `TapPlan` |
| Random tap offset | **off by default**: exact button centre (`y >= 55`) | `TapPlan` |
| Random tap offset ON | uniform inside `80%` of button box; connection tap `+-40 x, +-10 y`; swipe start `+-25` | `TapPlan` |
| `SWIPE_MS` | `300 ms` (first swipe) | `TapPlan` |
| `SWIPE_RETRY_MS` | `600 ms` (later swipes and drags) | `TapPlan` |
| `waitStable` poll | `50 ms` (`STABLE_POLL_MS`), 2 calm frames, `4 s` | `ShopBot` |
| `waitSettled` poll | `40 ms` (`SETTLE_POLL_MS`), 2 calm frames, `1.5 s` | `ShopBot` |
| other polls | `25 ms` (`POLL_MS`) | `ShopBot` |
| `SERVER_TIMEOUT` | `12 s` | `ShopBot` |
| grab retry | every `300 ms`, `NO_CAPTURE` after `15 s` | `ShopBot` |
| tap callback timeout | `duration + 1500 ms` = `CANCELLED` | `AccessibilityTapper` |

The `50 ms` and `40 ms` polls exceed one frame at 30 fps so `CaptureFrameSource` does not return the same buffered
frame twice and make a moving list look still (preventing double drags).

---

## 6. Secret Shop UI, panel & stop specifics

Shared UI/stop/prefs mechanics are in `SPEC.md` (§4, §6); items specific to Secret Shop:

- **Stop semantics (`SPEC.md` §4):**
  - First Stop (graceful): finishes the round in progress (scans both ends, buys allowed targets, confirms open buy
    popup), cancels an unconfirmed refresh popup (`log_refresh_cancelled`, no Skystone spent), then stops instead of
    refreshing (`log_stop_after_round`, panel/notif `status_stopping_round`, amber dot `#F5A623`, Stop label
    `btn_stop_now`).
  - Second Stop (`>= 700 ms`, `ShopBot.stopNow`): cancels any unconfirmed buy/refresh popup and stops at once; an
    already-tapped confirm is counted (`log_stop_unconfirmed`).
- **Floating panel (`SPEC.md` §6.3):**
  - Title `"Arkysuite · Secret Shop"`. Idle plan shows target icons and refresh cap in Skystone (`"= ∞ Skystone"`
    without a cap). Running counters: refreshes (`n/total` or `n/∞`), Skystone spent, Covenant, Mystic, Friendship
    (when targeted), Gold, Skystone.
  - Safe zone when no side bar fits: compact row inside `PANEL_SAFE_ZONE` = base `(8, 58, 298, 147)` (shopkeeper art),
    else Stop bubble. Panel covering a shop region (`panelCoversShop`) stops with `SCREEN_CHANGED`.
- **Shop tab settings & no-limit guard (`SPEC.md` §6.2, §6.5, §6.8):**
  - Item switches (Covenant, Mystic, Friendship — all on by default) + per-item max (`err_count`, blank = no limit;
    disabled/greyed when item is off, stored value preserved), Max refreshes (default 50, `"= N Skystone"` hint),
    Skystone budget, random tap delay/offset (off by default), game packages, `"show current foreground app"`.
  - Starting with no refresh limit and no Skystone budget when `no_limit_confirmed` is unset: on Start overlay shows
    `title_no_limit` / `msg_no_limit` (Continue sets `no_limit_confirmed` and starts); on panel Start shows
    `msg_no_limit_panel` and a second Start within `10 s` (`NO_LIMIT_CONFIRM_MS`, ignoring `< 700 ms`
    `STOP_DOUBLE_TAP_MS`) sets `no_limit_confirmed` and starts. Saving a change to Max refreshes or Skystone budget
    clears `no_limit_confirmed`. Missing risk notice or no targets shows message + `buy_locked_hint`.
- **Strings:** Secret Shop log arguments never start with `@` (`SPEC.md` §6.7).

---

## 7. Known limits (Secret Shop)

- WIDE second HUD column phase covers capture scale 2 only; a tall phone captured at another scale (e.g. 720 px high)
  gets no second phase and is untested.
- No WIDE calib frame has a 5-digit Skystone yet; if the blank run ever drops below `END_GAP`, the PC box is kept and
  the read may return null (never a wrong number).
