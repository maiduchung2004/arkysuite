# Arkysuite for Android: Secret Shop (behaviour spec)

This file describes what the Android app does and the rules a change must keep. **The code is the reference:** if
this file and the code disagree, the code wins, and the change that touches the behaviour fixes this file in the same
change (AGENTS.md section 4). Workspace rules (account safety, test isolation, git) are in `AGENTS.md`; they are not
repeated here.

Words used below:

- **Base frame:** the 966 x 543 BGR image every PC rule is written for (`ShopLayout.PC_W` x `PC_H`).
- **Content rect:** the part of the captured screen that shows the 16:9 game picture.
- **Device px:** real display pixels, the coordinates `dispatchGesture` uses.
- **PC bot:** `secret-shop/e7bot.py` (the `adb` branch), `secret-shop/ocr.py`, `shared/steam_window.py`,
  `shared/adb_game.py`. Kotlin comments cite their line numbers.

## 0. Ground rules

- **Route 1 only:** MediaProjection screen capture, AccessibilityService `dispatchGesture` taps, and a floating
  overlay panel. No root, no ADB on the phone, no OpenCV, no native code.
- **Clean room:** we write the code ourselves from the Android/Kotlin docs and this repo's Python. Other projects may
  be read for ideas, never copied (AGENTS.md section 4).
- **Network:** `INTERNET` is used only for the update check (section 8.6). No telemetry, no crash upload, no
  analytics. Diagnostics leave the phone only through the Android share sheet the user opens.
- **Account safety in short:** taps at normal speed; refresh/Skystone limits on by default; one-shot confirms; the
  0.80 popup item check; balance proof after every buy and refresh; taps only while the game is in front; the bot
  waits while the user touches the screen; it stops on any unknown screen or error. Section 5 has the details.
- The app name is never hidden, and the user must accept the risk notice before the first run.

## 1. Modules and files

```text
android/
  settings.gradle.kts, build.gradle.kts, gradle/libs.versions.toml, gradlew(.bat)
  core/   Kotlin/JVM (jvmToolchain 17). No Android imports, no runtime dependency except kotlin-stdlib.
          Tests: JUnit 4 (junit 4.13.2 + kotlin-test-junit). ShopReadTimingTest runs only with -Pbench.
    src/main/kotlin/io/github/maiduchung2004/arkysuite/core/
      image/     Img (BGR or gray bytes), FImg (float), Resize (cv2 INTER_AREA), Gray (BGR2GRAY), E7Im (asset reader)
      geometry/  FrameMode, IntRect, Geometry (base <-> device px), GeometryDetector, FrameNormalizer
      vision/    ShopLayout (every base-frame constant and threshold), Ncc (TM_CCOEFF_NORMED), ShopAssets,
                 ShopVision (interface) + RealShopVision, ColorChecks, Types (Rect, Match, Anchor, ListPos, ItemHit,
                 TapBox, FloatMap), MiniJson
      ocr/       Components, Segmenter, Samples (kNN digits + glyph templates), GlyphReader, NumberReader
      bot/       Model (Item, Limits, Settings, Stats, RunEstimate, StopReason, BotError, TapResult, GamePackages),
                 Io (FrameSource, Tapper, ForegroundGate, TouchWatch, Clock, Sleeper, BotLog, DiagSink, BotIO),
                 TapPlan (tap timing and position), ShopBot
      text/      LogEvent, Level
    src/main/resources/secretshop/   converted assets (committed)
    src/test/resources/parity/       synthetic.json (committed)
    src/test/resources/fixtures/     LOCAL ONLY, git-ignored (game frames show other players' names)
  app/    com.android.application; namespace/applicationId io.github.maiduchung2004.arkysuite;
          minSdk 26, targetSdk 36, compileSdk 36. Dependencies: :core, androidx core-ktx, activity-ktx, appcompat
          (per-app language below API 33), material. No Compose, Room, WorkManager, Firebase or network library.
          Release: minify + shrinkResources.
    src/main/kotlin/io/github/maiduchung2004/arkysuite/
      ArkyApp, MainActivity (+ Perms), OnboardingActivity, OverlayService (+ AssetsCache), PanelView,
      CaptureFrameSource, TapService, Gestures (A11yForegroundGate, GestureWindows, AccessibilityTapper,
      PanelTouchWatch), RunFiles (+ AndroidDiagSink, AndroidBotLog, LiveLog), Prefs, Strings, Fmt, Ui (+ Screens),
      UpdateChecker, SoundAlert
    src/debug/   DebugShopActivity: a scripted fake shop for the AVD smoke test (debug builds only)
  tools/export_fixtures.py   converts the PC assets and writes the parity data and local fixtures
```

## 2. Capture and geometry

### 2.1 Capture (`CaptureFrameSource`)

- Display size, density and rotation are read from the `Display` itself (`getRealSize`, `getRealMetrics`).
- Capture size: `s = min(1.0, 1080 / min(w, h))`, `capW = even(round(w*s))`, `capH = even(round(h*s))`. Example:
  3200 x 1440 becomes 2400 x 1080, so a 16:9 content rect is 1920 x 1080.
- One `ImageReader` (RGBA_8888) and **one VirtualDisplay per projection** (API 34 throws on a second one). A rotation
  or size change calls `VirtualDisplay.resize` onto a new reader surface.
- The newest `Image` stays open until a newer one arrives. With no new image the last frame is reused (the screen
  did not change). A frame with no R, G or B value >= `BLACK_MAX` (10) in the rect it needs counts as no frame.
- Only the content rect is converted to BGR and normalized to the base frame with `Resize.areaU8` (INTER_AREA). The
  reused BGR buffer is never handed out; every grab returns a new `Img`.

### 2.2 Detection (`GeometryDetector`)

1. **Bars:** a column is black when its max over all channels, sampled on every 4th row, is <= 12. Leading and
   trailing black columns are the side bars; rows likewise (every 4th column) for top and bottom.
2. Inner rect `I`, aspect `a = I.w / I.h`, `R = 966 / 543`:
   - `|a - R| <= 0.01`: FULL_16_9 (no bars), PILLARBOX (side bars) or LETTERBOX (top/bottom bars); content = `I`.
   - Bars found and `I` within 3% of 16:9: snap to the 16:9 size centred in `I`.
   - `a > R + 0.01` (with or without bars, e.g. a one-sided camera-cutout bar): **WIDE**, see 2.3.
   - No bars and `a < R - 0.01` (tablets): centre 16:9 crop of the full width (LETTERBOX).
   - Anything else: null (`UNSUPPORTED_SCREEN` if it lasts).
3. A content rect smaller than the base frame fails with `TOO_SMALL`.

### 2.3 WIDE screens (20:9 phones), as the code is now

- The content is the **centre 16:9 crop** of the wide area, and the base frame stays 966 wide. Every PC constant
  applies unchanged.
- The bot runs and buys on WIDE screens directly. There is **no LOOK mode and no "verify geometry before buying"
  gate**. What guards a WIDE screen is the same as everywhere: `isShop` before every gesture, the 0.80 popup item
  check, the balance proof after every buy and refresh, and the geometry lock (2.4).
- `ShopLayout` still supports per-entry anchors (`Anchor` LEFT/CENTER/RIGHT, `forWidth(baseW')`) and the detector
  can produce a full-width `baseW' = round(w * 543 / h)` layout when given non-CENTER anchors. Production code never
  passes anchors, so this path is unused today; `TapJitterTest` and `GeometryTest` still cover it.

### 2.4 Geometry lock (`OverlayService.runSession`)

1. Hide the panel (400 ms), then grab until a geometry is found (up to 5 s, else `lastProblem` or `NO_CAPTURE`).
2. Lock it for the session. Under a lock, the next grab fails with `SCREEN_CHANGED` when:
   - the display size, rotation or capture size changed (also a landscape flip that keeps the size);
   - a column just inside a bar seen at lock time is no longer black (a one-sided bar moved);
   - the panel now covers a region the bot reads or taps (`panelCoversShop`).
3. The lock is released when the session ends.

## 3. Vision and OCR (ports of the PC code)

- All base-frame regions, tap points, button boxes and thresholds live in `ShopLayout` (single source; the Kotlin
  comments name the Python line). Thresholds: item 0.70, screen mark 0.75 (bright > 0.7 = shop, <= 0.7 = covered),
  **popup item 0.80**, connection retry 0.80, gold icon 0.85, stone icon 0.75, `STILL_DIFF` 3.0,
  `NEW_LIST_ICON_DIFF` 15, `SETTLE_CALM` 1.0.
- `ShopVision` is the bot's only view of a frame. Bot tests use a symbolic fake; keep it an interface.
- **Parity contract:** vision must give the same decisions as the PC code on the same frame. The parity data is the
  truth: if a case fails, fix the code, never the data or the tolerance.
  - `Gray.bgr2gray` is OpenCV **5** exact: `(B*3735 + G*19235 + R*9798 + 16384) shr 15` (checked on all 16.7 M
    colours against cv2 5.0.0, the version the fixtures come from).
  - `Resize.areaU8` / `areaF32` reproduce `cv2.resize(..., INTER_AREA)` (u8 within +-1, float within 1e-5).
  - `Ncc` reproduces `TM_CCOEFF_NORMED`, summed over channels, with OpenCV's guard
    (`num/t` if `|num| < t`, `sign(num)` if `|num| < 1.125 t`, else 0).
- **NCC speed-up** (`Ncc.exact = false`, the default; `matchMap` is always exact). For uint8 searches big enough
  (`pyramidWorthIt`), both images are 2x2-averaged and searched exactly at half size:
  - `findAll`: every coarse position with score >= `thr - 0.20` is re-scored exactly at full size over
    `2c-2 .. 2c+3` on both axes; every other position is -1, then the PC suppression loop runs.
  - `best`: up to 16 coarse 3x3 local maxima (highest first) are re-scored on their 2x2 block, then hill-climbed
    over the 8 neighbours (at most 6 steps); candidates more than 0.30 below the best exact score are skipped.
  - Reported scores are always exact values. Tests run the fixtures with `exact = true` and `false`; decisions and
    positions must be equal.
  - Big exact searches may be split across threads (`Ncc.parallel`).
- **Number reading** (`NumberReader.read`): accept only a sure kNN read (`^\d{1,3}(,\d{3})*$`, margin 0.02), and
  only when the glyph reader agrees, or the glyph read is null and the value equals the `accept` value the caller
  expected. Values are `Long`.

## 4. The bot loop (`ShopBot.run`)

`ShopBot` is the PC `ShopBot` (adb branch) with the Android rules of section 5. It runs on one thread
(`arkysuite-bot`); `run()` blocks and returns a `StopReason` (message arguments in `stopArgs`).

1. Pre-checks: targets not empty (`NO_TARGETS`); a refresh limit is set or the user confirmed "no limit"
   (`msg_no_limit` dialog), else `UNEXPECTED`.
2. First grab; no geometry means `TAP_FAILED`. `ensureShop` (10 s) or `NOT_SHOP` with a diagnostic frame.
3. Read gold and Skystone steadily (3 equal reads while the shop shows). Either unreadable: log `hint_unreadable`
   and stop with `UNREADABLE_BALANCE` before any tap.
4. A Stop pressed during steps 1-3 ends the run here with nothing done. Otherwise the rounds start
   (`log_started`).
5. **Round:** scroll to the top and scan-and-buy, then scroll to the bottom and scan-and-buy. If a stop was
   requested, stop now (no refresh). If a scan hit a stop reason (gold short), stop with it. Otherwise read
   Skystone, check the limits (`MAX_REFRESHES`, `SKYSTONE_SHORT`, `ALL_BOUGHT`) and refresh. A new round starts
   after each refresh.
6. On an error stop the recent frames are written to disk (section 9), except for `GAME_NOT_ON_TOP` (those frames
   may show another app).

Details that differ from, or are easy to miss in, the PC code:

- **Scrolling** (`scrollList`, 7 attempts): attempt 0 swipes 5 notches (60 base px each) from `LIST_POINT` in
  `SWIPE_MS` (300 ms); attempts 1-3 swipe the same in `SWIPE_RETRY_MS` (600 ms); attempts 4-6 drag 150 <-> 480 in
  600 ms. The list position is checked after every swipe. A swipe that is not sent is retried once after a fresh
  `isShop` check. If buying moved the list, it swipes back and scans again. Failing all 7: `SCROLL_TOP` /
  `SCROLL_BOTTOM`.
- **Scan** (`scanAndBuy`): at most 6 buys per scan, in target order Covenant, Mystic, Friendship. A Buy button that
  looks sold is re-checked for 0.5 s (`SOLD_RECHECK`) before it is skipped. Gold is read (baseline) before each
  buy; a gold value below the expected one stops with `RESOURCE_LOW`. After a buy the bot waits up to 2 s
  (`POST_BUY_SETTLE`) for the other rows to look as before.
- **Connection errors** while waiting: tap `CONNECTION_TAP` at most every 3 s, only while the error shows, for up
  to 60 s. A confirm button is never re-tapped.
- **User touches:** a touch in the last 1 s means "busy"; the bot waits in 50 ms steps, and more than 10 s of
  touching stops with `TOUCH_BUSY`. A touch also forgets which end of the list is showing.
- No pause/resume, no LOOK mode.

## 5. Purchase safety

### 5.1 Before every gesture (`ready` + `click`)

1. Wait while the user touches the screen (4).
2. Grab a **fresh frame**.
3. **Game-on-top gate:** `gate.gameOnTop()` must be true, else `GAME_NOT_ON_TOP`.
4. **Screen check:** the caller's check on that frame (`isShop`, "this buy popup", "the refresh popup"...) must
   pass, else `SCREEN_CHANGED` with a diagnostic frame.
5. The tap point is mapped with `Geometry.toDevice`. A point outside the content rect or inside the panel rect
   fails with `TAP_FAILED`.
6. The gate is checked again right before `Tapper.tap`. The Tapper itself also returns NOT_SENT when the gate is
   closed or the service is gone.

### 5.2 One-shot and retryable taps

| tap | kind | rule |
|---|---|---|
| Row Buy button | retryable | `clickUntil`: 2 attempts, re-check before the 2nd; it only opens a popup |
| **Buy Confirm** | **one-shot** | exactly 1 tap; popup still open after 12 s (`SERVER_TIMEOUT`) = `BUY_POPUP_STUCK` |
| Buy Cancel | retryable | `closePopup`, 3 attempts of 2.5 s |
| Refresh button | retryable | `clickUntil`, 2 attempts |
| **Refresh Confirm** | **one-shot** | exactly 1 tap; still open after 12 s = `REFRESH_POPUP_STUCK` |
| Refresh Cancel | retryable | 3 attempts |
| Connection tap | retryable | at most every 3 s, only while `isConnectionError` |
| List swipe | retryable | position checked after every swipe |

- A retryable tap that returns NOT_SENT is re-checked and sent once more; a second NOT_SENT is `TAP_FAILED`.
- A one-shot confirm: NOT_SENT = `TAP_FAILED` (nothing spent). CANCELLED (it may have reached the game) = counted,
  marked unverified, stop with `UNCERTAIN_BUY` / `UNCERTAIN_REFRESH`.
- Before a confirm or cancel tap the area around the button must be still (`waitSettled`).

### 5.3 Popup item check (0.80)

After the buy popup opens, the item picture in it must match the target at **>= 0.80** (`POPUP_ITEM_THRESHOLD`,
best of the 96/100/104 % templates). A fading-in popup is re-checked for up to 1 s. Below 0.80: Cancel, then
`WRONG_ITEM` (closed) or `WRONG_ITEM_OPEN` (Cancel did not close it). The Confirm tap's own screen check requires the
same popup with the same >= 0.80 match on the fresh frame.

### 5.4 Balance proof

- No buy or refresh happens before gold and Skystone were read steadily (`UNREADABLE_BALANCE`, no tap).
- A **buy** is proved only when gold settles at exactly `before - price` (3 equal reads); a **refresh** only when
  Skystone settles at exactly `before - 3`. A value still between `expected` and `before` is "pending" and keeps
  waiting.
- Not proved: `mismatch` (a steady other value for 1.5 s) = `BUY_UNVERIFIED` / `REFRESH_UNVERIFIED`; nothing read
  for 2 s = `UNCERTAIN_BUY` / `UNCERTAIN_REFRESH`; timeout after a connection error = `CONNECTION` (wrapping the
  inner reason). Every one of these stops the run with a diagnostic frame.
- **Counting:** once a confirm tap was delivered, the action is always counted in `Stats` (bought, gold spent,
  refreshes, Skystone spent), proved or not, also when a stop or a capture loss ends the wait. Unproved actions also
  add `unverified += 1`. A popup still open after `SERVER_TIMEOUT` is marked unverified but not counted.

### 5.5 Gate and touch watch (app side)

- `A11yForegroundGate`: open only while `TapService` is connected and the last foreground package matches
  `game_packages` (exact names or `*` globs, case-sensitive; default `*epic7*`, `com.smilegate.epicseven*`). The
  notification shade, another app, the launcher, or one of our own activities or dialogs closes it.
- `PanelTouchWatch`: every `ACTION_OUTSIDE` the panel window gets is a user touch, except during our own gestures
  (`GestureWindows`: from dispatch to the callback + 80 ms). `active()` = the panel is attached.

## 6. Stop semantics

- **First Stop = graceful** (panel Stop, compact Stop, Stop bubble, notification Stop). The bot finishes the
  round in progress: it scans both ends of the list and buys every allowed target, then stops instead of
  refreshing. A buy popup is still confirmed. If the refresh popup is open and Confirm was not tapped, it presses Cancel (`log_refresh_cancelled`, no Skystone spent). Before the rounds start (capture,
  geometry, balances) the run ends at once with nothing bought. The bot logs `log_stop_after_round` once. The
  panel shows `status_stopping_round` and every Stop button and the notification action read "Stop now"
  (`btn_stop_now`).
- **Second Stop = stop now** (`ShopBot.stopNow`). An open buy or refresh popup that was not confirmed is cancelled;
  scrolling and waiting end at once. A confirm already tapped is counted (`log_stop_unconfirmed`).
- **Immediate stop without asking:** the service destroyed, the accessibility service lost, the projection stopped
  (`CAPTURE_STOPPED`), the screen off (`SCREEN_OFF`). These also work while the session is still starting (the
  service state goes to STOPPING before the bot exists, and the bot is never started then).
- Both user stops end with `StopReason.USER`, unless an error happened first. Any error stops at once.
- `click()` and `ready()` do not check for Stop: a Cancel must still be tappable after a Stop.
- Shutdown: join the bot thread for up to 15 s, release VirtualDisplay, ImageReader and projection, remove the
  panel, `stopForeground(REMOVE)`, `stopSelf()`.

## 7. Timing and tap constants

Pinned by `TapJitterTest.timingConstantsArePinned`; changing one needs the owner's decision.

| constant | value | where |
|---|---|---|
| Random tap delay | **off by default**: 0 ms before a tap, hold 45 ms (`FIXED_HOLD_MS`) | `TapPlan` |
| Random tap delay ON | delay uniform 50-150 ms, hold uniform 50-100 ms | `TapPlan` |
| Random tap offset | **off by default**: exact button centre (y >= 55) | `TapPlan` |
| Random tap offset ON | uniform inside 80% of the button box; connection tap +-40 x, +-10 y; swipe start +-25 | `TapPlan` |
| `SWIPE_MS` | 300 ms (first swipe) | `TapPlan` |
| `SWIPE_RETRY_MS` | 600 ms (later swipes and drags) | `TapPlan` |
| `waitStable` poll | 50 ms (`STABLE_POLL_MS`), 2 calm frames, 4 s | `ShopBot` |
| `waitSettled` poll | 40 ms (`SETTLE_POLL_MS`), 2 calm frames, 1.5 s | `ShopBot` |
| other polls | 25 ms (`POLL_MS`) | `ShopBot` |
| `SERVER_TIMEOUT` | 12 s | `ShopBot` |
| grab retry | every 300 ms, `NO_CAPTURE` after 15 s | `ShopBot` |
| tap callback timeout | duration + 1500 ms = CANCELLED | `AccessibilityTapper` |

The 50 ms and 40 ms polls are longer than one frame at 30 fps, so `CaptureFrameSource` does not return the same
buffered frame twice and make a moving list look still (which made the bot drag twice).

## 8. App side

### 8.1 Manifest and services

- Permissions: `SYSTEM_ALERT_WINDOW`, `FOREGROUND_SERVICE`, `FOREGROUND_SERVICE_MEDIA_PROJECTION`,
  `POST_NOTIFICATIONS`, `INTERNET` (update check only). `ACCESS_NETWORK_STATE` is removed.
- `allowBackup=false`, data extraction rules exclude everything, `usesCleartextTraffic=false`.
- `FileProvider` `${applicationId}.files` shares `files/diag/` only (the diagnostics zip).
- `TapService` (`res/xml/tap_service.xml`): `typeWindowStateChanged` only, `canPerformGestures=true`,
  `canRetrieveWindowContent=false`, no package filter (the gate must see every app). It sends gestures and records
  the foreground package; it never reads window content. Window events from our own package: the panel (a View)
  is ignored, our activities and dialogs close the gate. Non-fullscreen events from other packages only update the
  foreground package when their class name looks like a blocking window (Activity, Dialog, Alert, Notification,
  Shade, StatusBar, Keyguard, Recents, Launcher, InCall, Permission), ignoring small vendor/system overlays
  (Game Turbo handles, gesture bars, recording pills, toasts).
- `AccessibilityTapper`: one `StrokeDescription` per gesture (a point for a tap, a line for a swipe), blocking the
  bot thread until `onCompleted` (COMPLETED), `onCancelled` or timeout (CANCELLED); `false` from
  `dispatchGesture` = NOT_SENT.

### 8.2 Start order

1. `MainActivity` checks risk accepted, overlay permission and the accessibility service (`Perms.ready`); anything
   missing opens `OnboardingActivity`.
2. Capture consent is asked **every session** (API 34+: `createConfigForDefaultDisplay()`, whole screen). The
   result Intent is never stored.
3. `OverlayService` (foreground, type mediaProjection): `startForeground` first (channel "run", importance LOW,
   ongoing, with a Stop action), then `getMediaProjection`, then `registerCallback` **before**
   `createVirtualDisplay`, then display/config listeners, the capture, the panel, the screen-off receiver and the
   accessibility-lost listener. A second consent while running is ignored.
4. Start on the panel checks risk, targets and the no-limit confirmation, then runs the session (2.4, 4).

### 8.3 Floating panel (`PanelView`)

- `TYPE_APPLICATION_OVERLAY`, `FLAG_NOT_FOCUSABLE | FLAG_NOT_TOUCH_MODAL | FLAG_WATCH_OUTSIDE_TOUCH |
  FLAG_KEEP_SCREEN_ON`, always titled with the app name. No `FLAG_SECURE`.
- Idle (FULL form): status, plan (target icons, refresh cap in Skystone, "= ∞ Skystone" without a cap), Start, Settings (opens `MainActivity`
  with `ACTION_SETTINGS` on the Shop tab; Save returns to the game) and Close. While `MainActivity` is visible the
  idle panel hides.
- Running: counters (refreshes `n/total`, `n/∞` without a refresh limit, Skystone spent, Covenant, Mystic, Friendship when targeted, gold, Skystone)
  and Stop.
- Placement during a run, so no panel pixel sits on what vision reads or taps:
  1. A side bar at least as wide as the full panel: dock the FULL panel in it.
  2. Otherwise the COMPACT row (scaled to fit) inside `PANEL_SAFE_ZONE` (base (8, 58, 300, 148), on the shopkeeper
     art), or a Stop BUBBLE if even that does not fit.
  3. Drags are clamped back into the allowed area; a panel that covers a shop region stops the run (2.4).
- The panel position is saved (`panel_x`, `panel_y`) only while idle.

### 8.4 Onboarding (`OnboardingActivity`)

Steps, skipping those already done: risk notice (tick to accept, stores `risk_accepted_version = 1`); display over
other apps; accessibility (with the Android 13+ "Allow restricted settings" help for a sideloaded APK and a button to
App info); notifications (API 33+, optional); capture consent explanation (pick "Entire screen"); done.

### 8.5 Main screen (`MainActivity`)

- Top bar: sound toggle, light/dark toggle, report (share diagnostics or open GitHub issues), menu (check for
  updates, notify about updates, download page, language System/English/Tiếng Việt). An update banner when a newer
  APK release was found.
- Tabs: **Shop** (permissions card, Start overlay, settings, advanced, diagnostics, about), **Log** (the current
  or last run log, live, copy and share), **History** (last 20 runs from `history.csv`, clear).
- Settings on the Shop tab: item switches (all three on by default), max buys per item (blank = no limit; a
  switched-off item keeps its stored limit and its field is not read; that field is disabled and greyed out, like the PC), max refreshes (default 50, "= N Skystone"
  hint), Skystone budget, random tap delay, random tap offset (both off by default), game packages, "show current
  foreground app". Invalid numbers show `msg_bad_limits`; no refresh limit at all needs the `msg_no_limit`
  confirmation (stored as `no_limit_confirmed`).

### 8.6 Update check (`UpdateChecker`)

- At most once a day when "notify about updates" is on (`check_updates`, `last_update_check`), or on demand.
- Reads `https://api.github.com/repos/maiduchung2004/arkysuite/releases?per_page=10` and takes the newest release
  that attaches an `.apk` (tag `android-vX.Y.Z` or `vX.Y.Z`). Not `/releases/latest`: a PC-only release would hide
  the APK.
- A newer one is stored (`update_tag`, `update_url`) so the banner survives recreation; a later check that finds
  nothing newer clears it. No APK on the page = "unknown" (`update_unknown`), not "up to date". Errors offer the
  releases page.

### 8.7 Strings

- `values/strings.xml` (English) and `values-vi/strings.xml` (Vietnamese) always change together.
- Log and stop texts are looked up **by key name** at run time (`Strings.byKey`: `LogEvent.key`,
  `StopReason.key`), with positional `%1$s` arguments that are already formatted (`Fmt.number`: "35,382"). The
  shrinker keeps them through `res/raw/keep.xml` (prefixes `log_`, `err_`, `stop_`, `buy_`, `hint_`, `wait_`): a
  new key read by name must use one of these prefixes.
- Item names stay English in both languages, as in the game. User-facing texts must stay true to the code (random
  taps are optional and off by default; the network is used only for the update check).

### 8.8 Preferences (SharedPreferences "settings", `Prefs`)

| key | meaning |
|---|---|
| `target_covenant`, `target_mystic`, `target_friendship` | items to buy (default all true) |
| `max_covenant`, `max_mystic`, `max_friendship` | per-item cap, 0 = no limit |
| `max_refreshes` (default 50), `skystone_budget` (0 = none) | refresh cap = min of the non-zero `max_refreshes`, `budget / 3` |
| `no_limit_confirmed` | the user accepted running with no refresh limit |
| `random_delay`, `random_offset` | default false |
| `language` (system/en/vi), `theme` (system/light/dark), `sound_enabled`, `check_updates` | UI |
| `last_update_check`, `update_tag`, `update_url` | update check |
| `game_packages` | newline-separated patterns |
| `risk_accepted_version` | current = 1 |
| `panel_x`, `panel_y` | panel position (device px) |
| `last_run`, `notif_asked` | main screen state |
| `debug_test_packages` | debug builds only (AVD smoke test) |

## 9. Files and diagnostics (app-private `filesDir`)

- **Diagnostics are kept only near an error.** During a run nothing is written: `AndroidDiagSink` keeps JPEG 85
  bytes in an in-memory ring (30 recent frames, one every >= 500 ms, plus 30 tagged frames from `save()`, 16 MB in
  all). `save()` returns the path the frame will have. On an error stop (`dumpRecent("error")`, not for
  `GAME_NOT_ON_TOP`) the ring is written to `diag/run_<yyyyMMdd_HHmmss>/NNNN_HHmmss_<tag>.jpg`, so a path shown in
  an error message exists. A normal run leaves no frames.
- `logs/run_<id>.log`: formatted lines in the current language, plus `(trace)` lines.
- `logs/history.csv`: UTF-8, header
  `started,minutes,refreshes,skystone_spent,gold_spent,covenant,mystic,friendship,stop_reason,unverified`;
  `stop_reason` is the `StopReason.key`; newest 500 rows.
- The last 5 diag run folders (and 10 logs) are kept. "Share" zips the last run's frames and log plus
  `history.csv` into `diag/share/` and sends it with `ACTION_SEND`. "Delete diagnostics" also removes a `look/`
  folder left by an older version.
- Nothing is backed up and nothing is uploaded.

## 10. Testing

### 10.1 How to run

- `python scripts\run_suites.py --suites android` (from the workspace) runs `gradlew :core:test :app:lintDebug`
  with the Android toolchain. `gradlew :core:test -Pbench` also runs the `ShopReadTimingTest` benchmark.
- Toolchain, ADB port, AVD name and port: **AGENTS.md section 4** (`arky_test`, `-port 5600`,
  `adb -s emulator-5600`, adb server on port 5038). Never use bare `adb`, never touch BlueStacks or other
  emulators except as AGENTS.md allows, never the owner's phone or the live game.

### 10.2 `:core` tests (JVM, no device)

- `AssetsTest`: every asset loads and matches `manifest.json`.
- `SyntheticParityTest` (`parity/synthetic.json`, committed): resize, gray and NCC against cv2.
- `FixtureParityTest`, `GeometryTest` (fixture parts), `VisionFixtures`: need the local `fixtures/` (JUnit
  `Assume` skips them otherwise). All vision results on 143 real frames equal the PC values, with
  `Ncc.exact = true` and `false`.
- `GeometryTest`: modes and rects (also synthetic bars), `toDevice`/`toBase` round trips, capture scale.
- `LayoutSafetyTest`: `PANEL_SAFE_ZONE` misses every region, tap box, swipe band and connection row; every tap box
  stays inside the frame with y >= 55.
- `TapJitterTest`: pinned timing constants and defaults; with random ON, 10,000 seeded taps stay inside 80% of
  their box, delays/holds in range, swipe x within +-25.
- `OcrUnitTest`, `ModelTest` (refresh cap, `RunEstimate`, game package globs, stats).
- `ShopBotTest` with `FakeGame` (a scripted shop that implements `FrameSource`, `ShopVision` and `Tapper`, with a
  fake clock and seeded random). It covers the happy path (with random ON and with the user defaults), swipe
  retries, every balance-proof outcome, popups that stay open after Confirm (exactly 1 confirm tap), the popup
  item re-check and wrong item, connection errors, the gate closing, NOT_SENT and CANCELLED taps, graceful and
  immediate stops at every stage, startup stops, unreadable or low balances, sold-looking rows, user touches,
  limits, and taps inside the panel.

### 10.3 AVD smoke test (debug build, SDK AVD only)

- Use only the AVD and ports in AGENTS.md section 4.
- The debug build adds `DebugShopActivity` (`src/debug/`): it shows images pushed to its own app folder
  (`files/smoke/`, from the local fixtures, never committed), switches them on scripted taps (`smoke/script.txt`)
  and logs every touch in base coordinates. While it is in front, the debug gate reports the pseudo package
  `io.github.maiduchung2004.arkysuite.debug`. Extra test packages can be allowed with the `test_package` intent
  extra of `MainActivity` (debug only).
- Check: the geometry, gold/Skystone reads, taps inside the expected boxes, one tap per confirm, the balance-proof
  stop on a wrong gold value, `GAME_NOT_ON_TOP` when switching to the launcher, graceful Stop and Stop now.
- Do not run `uiautomator dump` while `OverlayService` is up: it interrupts `TapService` and the panel closes.

### 10.4 Real phone

Only the owner runs the app on a real phone with a real account.
