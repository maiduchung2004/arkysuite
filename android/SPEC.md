# Arkysuite for Android: Secret Shop and Artena's Idle Forge (behaviour spec)

This file describes what the Android app does and the rules a change must keep. **The code is the reference:** if
this file and the code disagree, the code wins, and the change that touches the behaviour fixes this file in the same
change (AGENTS.md section 4). Workspace rules (account safety, test isolation, git) are in `AGENTS.md`; they are not
repeated here.

Words used below:

- **Base frame:** the 966 x 543 BGR image every PC rule is written for (`ShopLayout.PC_W` x `PC_H`).
- **Content rect:** the part of the captured screen that shows the 16:9 game picture.
- **Device px:** real display pixels, the coordinates `dispatchGesture` uses.
- **PC bot:** `secret-shop/e7bot.py` (the `adb` branch), `secret-shop/ocr.py`, `shared/steam_window.py`,
  `shared/adb_game.py`; for Idle Forge `idle-forge/forge.py` and `idle-forge/i18n.py`. Kotlin comments cite their line
  numbers.
- **Tool:** the app runs one tool at a time, chosen on the main screen (pref `tool`): **Secret Shop** (sections 2-10)
  or **Artena's Idle Forge** (section 11, which lists only what differs; "Idle Forge" for short in this file and in
  the code, prefs and file names). The default is Secret Shop.

## 0. Ground rules

- **Route 1 only:** MediaProjection screen capture, AccessibilityService `dispatchGesture` taps, and a floating
  overlay panel. No root, no ADB on the phone, no OpenCV, no native code.
- **Clean room:** we write the code ourselves from the Android/Kotlin docs and this repo's Python. Other projects may
  be read for ideas, never copied (AGENTS.md section 4).
- **Network:** `INTERNET` is used only for the update check (section 8.6). No telemetry, no crash upload, no
  analytics. Diagnostics leave the phone only through the Android share sheet the user opens.
- **Account safety in short:** taps at normal speed; refresh/Skystone limits on by default; one-shot confirms; the
  0.80 popup item check; balance proof after every buy and refresh; taps only while the game is in front; the bot
  waits while the user touches the screen; it stops on any unknown screen or error. Section 5 has the details
  (Idle Forge: section 11.4).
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
      forge/     Idle Forge: ForgeLayout (every forge.py constant + the layout offsets, ForgeScreen), ForgeAssets,
                 ForgeVision (interface) + RealForgeVision, StorageCount (the storage line "N/cap"), ForgeModel
                 (ForgeSettings, ForgeStats), IdleForgeBot
      text/      LogEvent, Level
    src/main/resources/secretshop/   converted assets (committed)
    src/main/resources/idleforge/    converted Idle Forge templates, digit samples + manifest.json (committed)
    src/test/resources/parity/       synthetic.json, forge_synthetic.json (committed)
    src/test/resources/fixtures/     LOCAL ONLY, git-ignored (game frames show other players' names)
  app/    com.android.application; namespace/applicationId io.github.maiduchung2004.arkysuite;
          minSdk 26, targetSdk 36, compileSdk 36. Dependencies: :core, androidx core-ktx, activity-ktx, appcompat
          (per-app language below API 33), material. No Compose, Room, WorkManager, Firebase or network library.
          Release: minify + shrinkResources.
    src/main/kotlin/io/github/maiduchung2004/arkysuite/
      ArkyApp, MainActivity (+ Perms), OnboardingActivity (+ GuideIllustration), OverlayService (+ AssetsCache,
      ForgeAssetsCache), PanelView, CaptureFrameSource, TapService, Gestures (A11yForegroundGate, GestureWindows, AccessibilityTapper,
      PanelTouchWatch), RunFiles (+ AndroidDiagSink, AndroidBotLog, LiveLog), Prefs, Strings, Fmt, Ui (+ Screens),
      UpdateChecker, SoundAlert, Tool (Secret Shop / Idle Forge)
    src/debug/   DebugShopActivity: a scripted fake game screen for the AVD smoke test (debug builds only)
  tools/export_fixtures.py   converts the PC assets and writes the parity data and local fixtures
  tools/export_forge.py      the same for Idle Forge (assets, forge_synthetic.json, local forge_expected.json and
                             forge_digits_expected.json)
```

## 2. Capture and geometry

### 2.1 Capture (`CaptureFrameSource`)

- Display size, density and rotation are read from the `Display` itself (`getRealSize`, `getRealMetrics`). Only the
  long and short sides are trusted for the capture; the reported orientation can be stale (a phone with a
  display-size override reported portrait while the game was landscape).
- **The capture is always landscape** (Epic Seven only runs in landscape): `gameW = max(w, h)`, `gameH = min(w, h)`,
  `s = min(1.0, 1080 / gameH)`, `capW = even(round(gameW*s))`, `capH = even(round(gameH*s))`. Example: 3200 x 1440
  (either rotation) becomes 2400 x 1080, so a 16:9 content rect is 1920 x 1080. The rotation at the time the panel
  opened or the consent was given does not matter.
- One `ImageReader` (RGBA_8888) and **one VirtualDisplay per projection** (API 34 throws on a second one). Only a
  change of the long side, the short side or the density calls `VirtualDisplay.resize` onto a new reader surface; a
  rotation alone never rebuilds it. The capture scale is `capW / gameW`.
- **Portrait display:** the mirrored picture is a portrait screen pillarboxed in the landscape frame. A frame counts
  as portrait when the display reports portrait **and** the middle column of each side bar such a screen leaves is
  black over all rows while the band between them has a picture. A display too close to square to leave bars uses
  the report alone. A portrait frame is never the game:
  - with no lock, the grab returns no frame (`lastProblem = GAME_NOT_ON_TOP`), never `TOO_SMALL`, and never asks for
    a resize;
  - Secret Shop under a lock stops with `SCREEN_CHANGED`;
  - Idle Forge under a lock waits, see 11.4.
- At session start the run log gets the trace line `(trace) capture WxH display WxH rot R` (capture size, and the
  display size and rotation as reported then), written before the geometry search.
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
3. A content rect smaller than the base frame fails with `TOO_SMALL` only when it lasts more than 3 s (a gap of over
   1 s between such frames starts the count again); a single small frame (a dark fade or transition) is just no frame.

### 2.3 WIDE screens (20:9 phones), as the code is now

- The content is the **centre 16:9 crop** of the wide area, and the base frame stays 966 wide. Every PC constant
  applies unchanged.
- The bot runs and buys on WIDE screens directly. There is **no LOOK mode and no "verify geometry before buying"
  gate**. What guards a WIDE screen is the same as everywhere: `isShop` before every gesture, the 0.80 popup item
  check, the balance proof after every buy and refresh, and the geometry lock (2.4).
- `ShopLayout` still supports per-entry anchors (`Anchor` LEFT/CENTER/RIGHT, `forWidth(baseW')`) and the detector
  can produce a full-width `baseW' = round(w * 543 / h)` layout when given non-CENTER anchors. Secret Shop never
  passes anchors (`CaptureFrameSource.wideAnchors` is empty), so this path is unused by the shop; `TapJitterTest` and
  `GeometryTest` still cover it.
- **Idle Forge** passes `ForgeLayout.WIDE_ANCHORS` (`CaptureFrameSource.wideAnchors`, set for its session only): a
  wide screen is used at full width (2400 x 1080 gives `baseW' = 1207`), see 11.2.

### 2.4 Geometry lock (`OverlayService.runSession`)

1. Hide the panel (400 ms), then grab until a geometry is found (up to 5 s, else `lastProblem` or `NO_CAPTURE`). If the
   display stays portrait, the search ends with `GAME_NOT_ON_TOP` after 5 s.
2. Lock it for the session. Under a lock, the next grab fails with `SCREEN_CHANGED` when:
   - the display's long or short side or its density changed, the frame shows a portrait screen (2.1), or a
     landscape flip (landscape <-> reverse landscape, same size) was reported;
   - a column just inside a bar seen at lock time is no longer black (a one-sided bar moved);
   - the panel now covers a region the bot reads or taps (`panelCoversShop`; Idle Forge: `panelCoversForge`, the
     panel is inside the game picture but not inside the forge safe zone, 11.3).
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

Sections 4 to 7 are the Secret Shop bot. Idle Forge: section 11.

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
6. On an error stop the recent frames are written to disk (section 9), except for `GAME_NOT_ON_TOP` and
   `GAME_NO_SIGNAL` (those frames may show another app).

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
3. **Game-on-top gate:** `gate.gameOnTop()` must be true, else `GAME_NOT_ON_TOP` (log `log_gate_blocked` with
   `gate.topPackage()`), or `GAME_NO_SIGNAL` (`err_game_no_signal`: switch away from the game, open it again and
   press Start) when the gate reports `ForegroundGate.NO_SIGNAL` (5.5). Before giving up, while the gate is shut by a
   late window event (5.5, `staleToken()` not null): 3 looks (`GAME_SEEN_FRAMES`) 600 ms apart (`GAME_SEEN_EVERY`)
   with `FrameSource.peek` must all pass `isShop` under the same token, then `confirmGame` reopens the gate and the
   step goes on. A newer tracked window event, the game's own event (the gate opens: go on), a portrait or refused frame or
   any frame that is not the shop ends the looks at once; the log then also traces the last window events.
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
  `topPackage()` (for the log) has three states: the package and window class in front; `ForegroundGate.NO_SIGNAL`
  (`@hint_no_signal_from_game`, "no signal from the game yet, switch away from the game and open it again") while
  the service is connected but has had no window-state event yet (e.g. right after the app was reinstalled: the gate
  stays shut until the game window opens again); `none (service=false)` while the service is off. The marker is a
  string resource name that `Strings.byKey` resolves, so `:core` holds no Android text. "Show current foreground
  app" shows `top_app_none` in both no-package states. No window content is read for this (8.1).
- Back to the game after the panel opens: `TapService` stores the last game package it saw in front
  (`last_game_package`). After the capture consent (and when "Open overlay" is tapped while the panel is already
  open) `MainActivity` starts that package's launch intent, which resumes the running game and makes it send a
  window-state event, so the gate opens at once. `moveTaskToBack` alone (the fallback when no game package is known
  or it has no launch intent) shows the game without any event, and the gate kept our own screen or the system
  consent dialog as the top window ("Game không ở trên cùng (com.android.systemui ... AlertDialogWithDelegate)",
  live 12/12). The manifest's `<queries>` entry (MAIN/LAUNCHER intent) is only for this lookup.
- Late window events: MIUI sends a window-state event for its home screen as the home screen stops behind the game,
  about 0.7 s after the game's own event, and our `MainActivity` does the same after it launched the game; the game
  then sends no event, so the gate stayed shut with the game in front (live 12/12: Idle Forge waited until Stop). No
  field of the event tells such a late event apart (without window content its source and window id are empty), and
  timing cannot either (a real return to the home screen came 0.8 s after the game's event). So `staleToken()` is
  non-null only while the gate is shut by a home-screen app (MAIN/HOME, found through the manifest's second
  `<queries>` entry) or by one of our own full-screen screens: both cover the whole screen, so the game cannot be in
  the frame while one of them really is in front. Only then may the bot reopen the gate from the frames
  (`confirmGame(token)`; Secret Shop 5.1 step 3, Idle Forge section 11): the gate then counts the game as in front until the next window
  event (no stored game package is needed), and nothing changes if a newer event came meanwhile (every tracked window event
  moves the token; ignored overlays, the panel and the ignored dialogs do not). `topPackage()` adds "the game seen in the frames" while that holds. Any other app,
  dialog or the shade keeps the gate shut until its own events say otherwise. `recentEvents()` keeps the last 8
  window events (time, package, class, full-screen, tracked or ignored) for the run log.
- `PanelTouchWatch`: every `ACTION_OUTSIDE` the panel window gets is a user touch, except during our own gestures
  (`GestureWindows`: from dispatch to the callback + 80 ms). `active()` = the panel is attached.

## 6. Stop semantics

- **First Stop = graceful** (panel Stop, compact Stop, Stop bubble, notification Stop). The bot finishes the
  round in progress: it scans both ends of the list and buys every allowed target, then stops instead of
  refreshing. A buy popup is still confirmed. If the refresh popup is open and Confirm was not tapped, it presses Cancel (`log_refresh_cancelled`, no Skystone spent). Before the rounds start (capture,
  geometry, balances) the run ends at once with nothing bought. The bot logs `log_stop_after_round` once. The
  panel shows `status_stopping_round`, its status dot turns amber (#F5A623) until the session ends, and every Stop
  button and the notification action read "Stop now" (`btn_stop_now`).
- **Double-tap guard:** a second Stop less than 700 ms after the first (`STOP_DOUBLE_TAP_MS`, in
  `OverlayService.requestStop`) is ignored as an accidental double tap. This covers every Stop: panel, compact row,
  bubble and the notification action.
- **Second Stop = stop now** (`ShopBot.stopNow`), 700 ms or more after the first. The panel and the notification
  show `status_stopping`. An open buy or refresh popup that was not confirmed is cancelled; scrolling and waiting end
  at once. A confirm already tapped is counted (`log_stop_unconfirmed`).
- **Immediate stop without asking:** the service destroyed, the accessibility service lost, the projection stopped
  (`CAPTURE_STOPPED`), the screen off (`SCREEN_OFF`). These also work while the session is still starting (the
  service state goes to STOPPING before the bot exists, and the bot is never started then).
- Both user stops end with `StopReason.USER`, unless an error happened first. Any error stops at once.
- No end sound and no result notification (8.3) after the user's Stop: not for `StopReason.USER`, and not for any
  non-error end after a Stop. An error after a Stop still plays the error sound and posts the error notification.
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
  (Game Turbo handles, gesture bars, recording pills, toasts). The volume panel (class name with `VolumePanel` or
  `VolumeDialog`, e.g. MIUI's `VolumePanelDialog`) is ignored too, even though it is a Dialog and MIUI reports it as
  full-screen: it closes by itself and no event follows, so the gate would stay shut until the game is reopened.
  SystemUI's screen-capture consent dialog (`AlertDialogWithDelegate`, shown only when "Open overlay" is tapped) is
  ignored the same way: MIUI reports it again after it closed and the game came back (live 12/12). Late events from
  the home screen and our own screens are tracked, but both tools may reopen the gate from the frames (5.5).
- `<queries>`: MAIN/LAUNCHER (the game's launch intent) and MAIN/HOME (the home-screen app, 5.5); no package list.
- `AccessibilityTapper`: one `StrokeDescription` per gesture (a point for a tap, a line for a vertical swipe),
  blocking the bot thread until `onCompleted` (COMPLETED), `onCancelled` or timeout (CANCELLED); `false` from
  `dispatchGesture` = NOT_SENT. `swipe` (Idle Forge's sideways card scroll) is two gestures: the move as a stroke
  that will continue, then a still stroke at the end point for the last 150 ms that lifts the finger (forge.py
  `drag_h` holds before release so the list does not fling). Only a move that was not sent is NOT_SENT; once the move
  went out the release is always sent (a release that could not be dispatched is tried once more, then logged), and
  any later failure is CANCELLED. If the release never went out the finger may stay down until the next gesture,
  which the system is expected to start by cancelling the open stroke (ACTION_CANCEL, not a tap; to be checked on a
  device). No tap is sent to lift it (the end point lies on an Upgrade card). One `GestureWindows` window covers both.

### 8.2 Start order

1. `MainActivity` checks risk accepted, overlay permission and the accessibility service (`Perms.ready`); anything
   missing opens `OnboardingActivity`.
2. Capture consent is asked **every session** (API 34+: `createConfigForDefaultDisplay()`, whole screen). The
   result Intent is never stored.
3. `OverlayService` (foreground, type mediaProjection): `startForeground` first (channel "run", importance LOW,
   ongoing, with a Stop action; the result channels `run_done` and `run_error` are created at the same time, 8.3),
   then `getMediaProjection`, then `registerCallback` **before**
   `createVirtualDisplay`, then display/config listeners, the capture, the panel, the screen-off receiver and the
   accessibility-lost listener. A second consent while running is ignored.
4. Start on the panel checks risk, targets and the no-limit confirmation (Idle Forge: the risk notice only), then
   runs the session of the selected tool (2.4, 4; Idle Forge 11). The tool is read once per Start. A missing risk
   notice or no target shows that message plus `buy_locked_hint` on the panel. Secret Shop with no refresh and no
   Skystone limit and `no_limit_confirmed` not set: the first Start shows `msg_no_limit_panel` on the panel; a second
   Start within 10 s (`NO_LIMIT_CONFIRM_MS`) sets `no_limit_confirmed` and starts; a second Start sooner than
   700 ms (`STOP_DOUBLE_TAP_MS`) is an accidental double tap and is ignored; after 10 s Start asks again.

### 8.3 Floating panel (`PanelView`)

- `TYPE_APPLICATION_OVERLAY`, `FLAG_NOT_FOCUSABLE | FLAG_NOT_TOUCH_MODAL | FLAG_WATCH_OUTSIDE_TOUCH |
  FLAG_KEEP_SCREEN_ON`, always titled with the app name ("Arkysuite · Secret Shop" / "Arkysuite · Artena's Idle
  Forge"). The title is one line that shrinks from 13 to 10 sp to fit, then ends with "…".
  No `FLAG_SECURE`.
- Idle (FULL form): status, plan (target icons, refresh cap in Skystone, "= ∞ Skystone" without a cap; Idle Forge:
  "Tasks: ..." with the tasks that are on), Start, Settings (opens `MainActivity` with `ACTION_SETTINGS` on the
  first tab, scrolled to the top; settings save themselves (8.5) and Back returns to the game) and Close. While
  `MainActivity` is visible the idle panel hides.
- Running: counters (refreshes `n/total`, `n/∞` without a refresh limit, Skystone spent, Covenant, Mystic, Friendship when targeted, gold, Skystone)
  and Stop.
- Status dot: grey idle, green running, amber (#F5A623, fixed) after the first Stop until the session ends, red
  error.
- Buttons: Start uses a fixed #2359B3 background in both themes (white text 6.66:1; the shared `arky_primary` is
  unchanged). In the FULL form, Settings, Start and Stop have a 48 dp tall touch target around the same 36 dp
  coloured shape. The X has a touch area of about 44 x 44 dp in the panel's top-right corner (`TouchDelegate`). The
  compact Stop's touch area is the whole row height plus the strip to its right (the safe zone caps the row height
  below 48 dp). The bubble is 48 dp (smaller only when the Idle Forge safe zone is
  smaller). Every panel button shows a ripple and gives a short key haptic (`HapticFeedbackConstants.VIRTUAL_KEY`, no
  `VIBRATE` permission).
- Ongoing notification text: `notif_running` while idle or running; after the first Stop `status_stopping_round`
  (Secret Shop) or `status_stopping_step` (Idle Forge); after stop now `status_stopping`; `notif_running` again when
  the session ends. Each change re-posts it with `setOnlyAlertOnce`.
- **Run end (sound and result notification):** when a session ends by itself (finished or error, not after the
  user's Stop, 6):
  - One result notification (id 2, auto-cancel, tapping opens `MainActivity` with `SINGLE_TOP`). Finished: channel
    `run_done` (`notif_channel_done`, importance DEFAULT), title `notif_done_title`. Error: channel `run_error`
    (`notif_channel_error`, importance HIGH, may show heads-up), title `notif_error_title`. The body is the final
    stop text the panel shows. Both channels have no sound and no vibration. On Android 13+ without
    `POST_NOTIFICATIONS` nothing is posted.
  - When the sound switch is on (`sound_enabled`), `SoundAlert` plays `res/raw/done.wav` or `res/raw/error.wav`
    (the same files as the PC tools, `e7-tools/assets/`) through `MediaPlayer` with `USAGE_NOTIFICATION_EVENT` /
    `CONTENT_TYPE_SONIFICATION`, and releases the player when it ends. The system `ToneGenerator` ACK/NACK tone is
    only a fallback when a file cannot be loaded or played. This is the only sound.
- Placement during a run, so no panel pixel sits on what vision reads or taps:
  1. A side bar at least as wide as the full panel: dock the FULL panel in it.
  2. Otherwise the COMPACT row (scaled to fit) inside `PANEL_SAFE_ZONE` (base (8, 58, 300, 148), on the shopkeeper
     art), or a Stop BUBBLE if even that does not fit.
  3. Drags are clamped back into the allowed area; a panel that covers a shop region stops the run (2.4).
     The panel is dragged from anywhere on it (FULL, COMPACT and the bubble): a touch that moves past the system
     touch slop is taken from the button under it (no tap) and moves the panel; a touch that stays still is a tap.
  Idle Forge uses its own safe zone and check (11.3).
- The panel position is saved (`panel_x`, `panel_y`) only while idle.

### 8.4 Onboarding (`OnboardingActivity`)

Steps, skipping those already done: risk notice (tick to accept, stores `risk_accepted_version = 1`); display over
other apps; accessibility; notifications (API 33+, optional); capture consent explanation (pick "Entire screen"); done.

Accessibility step: a title, two lines on why (it taps the game, it reads nothing on screen), then step cards. Each
card has a status circle (done = ✓ green, current = number on the accent colour, later = number grey), a bold title,
short text with the exact system labels in bold, drawn phone screens (`GuideIllustration`: brand-neutral, labels
from the string resources, shrunk then cut with "…" so they never overflow; laid out from the width the card really
gets: two side by side only when each can be at least 180 dp, else stacked up to 260 dp wide, both caps scaled by
the font size setting) and one full-width button. No phone brand is named anywhere.
- Android 13+ (a sideloaded app gets "Restricted setting"), three cards:
  1. Try to turn on Arkysuite: Open Accessibility (`ACTION_ACCESSIBILITY_SETTINGS` with the best-effort
     `:settings:fragment_args_key` = TapService component to highlight its row). Any Open Accessibility button of
     the guide sets `a11y_guide_tried`.
  2. Unblock it: Open App info (`ACTION_APPLICATION_DETAILS_SETTINGS`, ⋮ > "Allow restricted settings"; some phones
     show a countdown first); sets `a11y_guide_unblocked` only once `a11y_guide_tried` is set.
  3. Turn Arkysuite on again: Open Accessibility.
  Then the line "No three dots or no such item? Do step 1 first." Marks: the first step not done is current; step 1
  is done after `a11y_guide_tried`, step 2 after `a11y_guide_unblocked`; all are done once the service is on
  (checked again in `onResume`).
- Android 12 and older: one card (open Accessibility, turn Arkysuite on), done once the service is on.
- Any settings intent that is missing falls back to `ACTION_SETTINGS`.

### 8.5 Main screen (`MainActivity`)

- Top bar: sound toggle (turning it on plays the done sound once as a preview, 8.3), light/dark toggle, report
  (share diagnostics or open GitHub issues), menu (check for updates, notify about updates, download page, language
  System/English/Tiếng Việt). An update banner when a newer APK release was found. The floating panel follows a
  language change: when the main screen closes while no run is going, or when a run ends,
  `OverlayService.applyLanguageIfChanged` rebuilds the panel and the notification in the new language and keeps the
  last result shown.
- Touch targets: the top bar icon buttons and the "i" info buttons are 48 x 48 dp (icons stay 22 dp and 18 dp); the
  top bar stays 56 dp tall. The bottom tabs (with a ripple), the tool title, the collapsed "all permissions ready"
  bar, the permissions and Advanced header rows, the History cards and the update banner's Download button are at
  least 48 dp tall.
- The tool name at the left of the top bar is the **tool picker** (Secret Shop / Artena's Idle Forge, pref `tool`).
  It is one line that takes the room left of the icons and shrinks from 16 to 12 sp, then ends with "…". It is
  refused (`msg_tool_busy`) while a session runs.
- Tabs: **Shop** / **Forge** (named after the tool: permissions card, Start overlay, the tool's settings, advanced,
  diagnostics, about), **Log** (the selected tool's current or last run log, live, copy and share), **History**
  (the selected tool's last 20 runs from `history.csv`; Clear deletes that tool's rows only). The last run shown
  under Start is the selected tool's.
- **Log tab per tool.** The Log tab never shows the other tool's run. The selected tool's latest run
  (`RunFiles.latestRunId` -> `RunLogs.latestFor`) is the newest of that tool's history rows (`started`) and its last
  started session (pref `last_run_id_<tool>`, written at Start, so a run with no history row, stopped before the
  bot ran or ended by the app being killed, still counts). Its lines come from `LiveLog` while `LiveLog` holds that
  run (the session running now or the last one of this app process; `LiveLog.snapshot(runId)` gives nothing for
  another run), else from its log file. After a run of one tool, switching to the other shows that tool's own latest
  run; switching back shows the first run again (live if it is still the one in `LiveLog`). The Log tab's share
  button shares that same run (`nothing_to_share` when the tool has no run; if that run's log was pruned or
  deleted the tab shows `log_empty` and the zip holds only `history.csv`). Clear history does not delete logs:
  the tool's last started run stays on the Log tab. Logs from before `last_run_id_<tool>` existed that have no
  history row belong to no tool; they are still shared by the Settings / Report share (9).
- **Open a run's log from History.** Each History card is tappable (ripple; TalkBack reads "double tap to View
  log"). Its `started` column is the run id, so the card opens `logs/run_<started>.log` on the Log tab. A card whose
  log still exists shows "View log" (`hist_view_log`, primary colour, bottom right); a card whose log was pruned
  shows the toast `log_run_deleted` (with `LOG_KEEP_RUNS`) and stays on History. Opening the tool's latest run
  (`RunFiles.latestRunId`, the same tool) is the same as the plain Log tab. For an older run the Log tab starts with
  `log_viewing_run` ("Run of dd/MM HH:mm", the card's time) and a `btn_latest_run` button back to the latest run,
  and opens scrolled to the top (the live / latest log follows its newest line); it shows the last 200 non-trace
  lines, Copy log copies the lines shown and the share button (`btn_share_run`) zips that run's frames, whole log
  and `history.csv`. The pick stays across tab switches and leaving the app (not across a recreated screen), and is
  dropped (back to the tool's latest run, live while its session runs) by `btn_latest_run`, a tool change, Clear history, a
  new session start (`LiveLog.runCount`) or the log being deleted. Live lines do not redraw a picked run.
- Settings on the Shop tab: item switches (all three on by default), max buys per item (blank = no limit; a
  switched-off item keeps its stored limit and its field is not read; that field is disabled and greyed out, like the PC), max refreshes (default 50, "= N Skystone"
  hint), Skystone budget, random tap delay, random tap offset (both off by default), game packages, "show current
  foreground app".
- **Autosave** (Shop and Forge tabs; there is no Save button). Switches save at once. A text field is checked and
  saved when it loses focus or on IME Done; all valid fields are also saved on Start overlay, before a tab, tool or
  section change, and in `onPause`. Each save reads the stored settings again and changes only that value, so
  theme, sound and language are never overwritten. The note `hint_autosave` sits at the bottom of the settings card.
  A disabled field is not read and keeps its stored value.
- Number fields (item Max, Max refreshes, Skystone budget, Sell at, Look again every, Stop after) are right-aligned,
  hint included, so a column of numbers lines up (as on PC).
- An invalid number is not saved; the other settings still save. On focus loss, IME Done and Start the field shows
  a short inline error for that field (item Max, Max refreshes, Skystone budget: `err_count`; Look again every:
  `err_check_every`; Stop after: `err_minutes`; Sell at: `err_sell_at`) and a red (`err_red`) underline,
  both cleared when the user types. On a tab, tool or section change or when the screen is left, no error shows and
  the field shows the stored value again on the next render.
- **Start overlay:** first checks and saves every field. If one is invalid it focuses and scrolls to the first
  invalid field (screen order), opens the keyboard, shows the toast `err_field_focus` and does not start. Then, for
  Secret Shop with no refresh and no Skystone limit, the `msg_no_limit` question (`title_no_limit`, Continue /
  Cancel) unless `no_limit_confirmed` is set; Continue sets it and starts. Then the usual flow (8.2: onboarding if
  something is missing, back to the game if the overlay already runs, else the capture request). A saved change of
  Max refreshes or Skystone budget clears `no_limit_confirmed`.
- Advanced, Diagnostics: "Delete diagnostics" asks first (`msg_delete_diag`, `btn_delete` in red, `btn_cancel`),
  like Clear history, and deletes only on Delete.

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
- An argument (or each item of a ", " list) written `@name` is replaced by the string resource `name` before
  formatting, when it exists (IdleForgeBot names screens, targets, no-tap areas and tasks this way:
  `@log_forge_scr_*`, `@log_forge_what_*`, `@log_forge_zone_*`, `@log_forge_job_*`). Secret Shop arguments never
  start with `@`.
- Item, event and in-game button names (FEVER, Challenge, Mission, Request, Sell All, Tap to close.) stay English in both
  languages, as in the game. Idle Forge texts use the PC wording (`idle-forge/i18n.py`, "click" becomes "tap"). User-facing texts must stay true to the code (random
  taps are optional and off by default; the network is used only for the update check).

### 8.8 Preferences (SharedPreferences "settings", `Prefs`)

| key | meaning |
|---|---|
| `target_covenant`, `target_mystic`, `target_friendship` | items to buy (default all true) |
| `max_covenant`, `max_mystic`, `max_friendship` | per-item cap, 0 = no limit |
| `max_refreshes` (default 50), `skystone_budget` (0 = none) | refresh cap = min of the non-zero `max_refreshes`, `budget / 3` |
| `no_limit_confirmed` | the user accepted running with no refresh limit (asked on Start overlay, or by a second panel Start within 10 s (8.2); cleared when Max refreshes or Skystone budget changes) |
| `random_delay`, `random_offset` | default false |
| `tool` | `secret_shop` (default) or `idle_forge` |
| `forge_sell`, `forge_upgrade`, `forge_challenge`, `forge_fever`, `forge_missions`, `forge_requests` | Idle Forge tasks (default all true) |
| `forge_check_every` | seconds, default 5, at least 3 (PC `MIN_CHECK_EVERY`) |
| `forge_max_minutes` | 0 = no limit (default) |
| `forge_sell_at` | int, sell when the storage line reads at least this many items; 0 = only when "Full" shows (default) |
| `forge_random_delay`, `forge_random_offset` | Idle Forge's own random tap switches, default false |
| `forge_server` | Idle Forge game server (`ForgeServers`): Asia, Korea, Japan, Europe, Global (default), Foundry; an unknown value reads as Global |
| `forge_request_day` | `"<server>\|<in-game date>"` written by the bot after a Request claim (11.1); kept apart from the other Idle Forge settings, so a settings save never writes an old mark back |
| `language` (system/en/vi), `theme` (system/light/dark), `sound_enabled`, `check_updates` | UI |
| `last_update_check`, `update_tag`, `update_url` | update check |
| `game_packages` | newline-separated patterns |
| `last_game_package` | the last game package seen in front (5.5), to reopen the game after the panel opens |
| `risk_accepted_version` | current = 1 |
| `panel_x`, `panel_y` | panel position (device px) |
| `last_run`, `last_run_idle_forge`, `notif_asked` | main screen state (last-run text per tool) |
| `last_run_id_secret_shop`, `last_run_id_idle_forge` | run id of each tool's last started session (Log tab, 8.5) |
| `a11y_guide_tried`, `a11y_guide_unblocked` | Accessibility guide step marks (8.4) |
| `debug_test_packages` | debug builds only (AVD smoke test) |

## 9. Files and diagnostics (app-private `filesDir`)

- **Diagnostics are kept only near an error.** During a run nothing is written: `AndroidDiagSink` keeps JPEG 85
  bytes in an in-memory ring (30 recent frames, one every >= 500 ms, plus 30 tagged frames from `save()`, 16 MB in
  all). `save()` returns the path the frame will have. On an error stop (`dumpRecent("error")`, not for
  `GAME_NOT_ON_TOP` / `GAME_NO_SIGNAL`) the ring is written to `diag/run_<yyyyMMdd_HHmmss>/NNNN_HHmmss_<tag>.jpg`, so a path shown in
  an error message exists. A normal run leaves no frames.
- `logs/run_<id>.log`: formatted lines in the current language, plus `(trace)` lines.
- `logs/history.csv`: UTF-8, one file for both tools, header
  `started,minutes,refreshes,skystone_spent,gold_spent,covenant,mystic,friendship,stop_reason,unverified,tool,sold,upgrades,fevers,challenges,challenge_fails,missions,requests`;
  `stop_reason` is the `StopReason.key`; `tool` is `secret_shop` or `idle_forge` (a row without it is Secret Shop);
  each row fills only its tool's counters; newest 500 rows in all. A file with an older header (the 10-column one, or
  the one without `requests`) is read as it is and gets the new header at the next append (its rows are kept; a
  missing column reads as empty: 0 in the last-run text, "-" in History).
- The last 5 diag run folders (`DIAG_KEEP_RUNS`) and the last 20 run logs (`LOG_KEEP_RUNS`, both tools together, so
  History can open a recent run's log) are kept (`RunLogs.toDelete`). "Share" zips one run's frames and log plus
  `history.csv`: on the Log tab the run shown (the pick or the selected tool's latest run); in Settings
  (`btn_share_diag`) and Report a problem the newest run of either tool (`RunFiles.lastRunId`, newest diag folder or
  log), for a bug report whatever tool or run without a history row it was. The zip goes into `diag/share/` and is sent with `ACTION_SEND`. "Delete diagnostics" also removes a `look/`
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
- Idle Forge (`core/forge` tests): `IdleForgeBotTest` with `FakeForge` (forge.py's loop scenarios, on the PC and the
  wide layout, plus the Android cases: the game not in front, Stop, NOT_SENT / CANCELLED, the panel rect, the layout
  lock and the popups closed before it, selling at N items); `ForgeLayoutSafetyTest` (no tap box with its spread
  touches a no-tap area, and the forge safe zone misses every region read, compared or tapped, on the PC and phone
  offsets; before the lock the "Tap to close." box is safe for every plausible lock on widths up to 21:9, checked by
  brute force, and is refused on wider frames where it is not); `ForgeParityTest` and
  `ForgeDigitsParityTest` (local `idle-forge/calib` frames against forge.py, skipped when missing);
  `StorageCountTest` (the storage line reader against cv2 / forge.py on the committed `forge_synthetic.json`).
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

## 11. Idle Forge

The tool **Artena's Idle Forge** (Idle Forge for short) plays the event of the same name like the PC tool
(`idle-forge/forge.py`): it sells the storage when it is full (or holds a chosen number of items), buys upgrades,
starts FEVER, plays the Challenge when it is ready, claims Mission rewards and claims the finished Requests (Daily
Delivery). `IdleForgeBot` is a port of forge.py `ForgeBot` with the same
constants, thresholds, timings, task order, no-tap areas and stops; this section lists what is specific to Android.

### 11.1 Settings (main screen, first tab "Forge")

- Server (EN "Server", VI "Máy chủ"), the first row: a dropdown (outlined button "Global ▾", at least 48 dp high, a
  menu of the names) with Asia, Korea, Japan, Europe, Global, Foundry in that order (names not translated); default
  Global; an unknown saved value reads as Global. Hint under it: EN "Used to know when Requests start again each
  day.", VI "Dùng để biết lúc Request bắt đầu lại mỗi ngày.". The daily reset of each server (`ForgeServers`, the same
  table and arithmetic as `shared/checklist.py` SERVERS / period()): Asia, Korea, Japan 18:00 UTC (the day before
  the in-game date), Europe 03:00 UTC, Global and Foundry 10:00 UTC (17:00 in Vietnam).
- Tasks (short labels, all on by default): Sell items (sell everything when the storage is full, or holds "Sell at"
  items), Buy upgrades (until none are left), Challenge (when all 4 conditions are met; a loss presses Back, never
  Retry), FEVER (at 100% while Artena has at least 1/4 stamina), Claim Missions, Requests (claim the finished
  Requests of the Daily Delivery tab; EN "Requests", VI "Request").
- Sell at (items), under Sell items (greyed out while Sell items is off): blank or 0 = sell only when the red "Full"
  badge shows (the old behaviour); N >= 1 = also sell when the storage line "N/cap" reads at least N items
  (`StorageCount`, a port of forge.py `read_storage_count` with the same thresholds; about a quarter of the main
  frames cannot be read because flying "+N" numbers cover the line, and those never count). A value above the
  capacity never triggers; "Full" still does. Whole numbers only.
- Look again every (seconds): default 5, at least 3. Stop after (minutes): blank = no limit; the time spent waiting
  for the game (11.4) is not counted.
- Random tap delay / offset: off by default. With delay on, each wait before a tap is at least a uniform 50-150 ms
  and the hold is 50-100 ms; off = 0 ms delay, 45 ms hold. With offset on, each tap lands uniformly within the
  forge.py `SPREAD` of its button; the final point is checked against the no-tap areas first.
- Settings save themselves (8.5). An invalid number gets the inline error of that field (`err_check_every` (seconds,
  at least 3), `err_minutes`, `err_sell_at`; red underline) and only
  that field is not saved; the other settings still save.

Selling (`IdleForgeBot.sell`): due when Sell items is on and "Full" shows or the line reads >= Sell at. The storage
box is tapped only on a fresh frame of the main screen on which selling is still due. For a sale at N items, a main
frame whose line cannot be read or now reads fewer items is not tapped: new frames are looked at for up to 2 s
(`SELL_RECHECK`), then the job is dropped without a tap (it comes back at the next look; forge.py drops it at the
first such frame). A sale for "Full" keeps the old rule: "Full" gone before the tap stops with
`err_forge_screen_changed` unless the line on that frame reads at least Sell at (no look-again, also when the line
is covered). The log says `log_forge_storage_full` ("Full" on the tapped frame) or
`log_forge_storage_at` (items, limit). Sell All is pressed once; afterwards "Full" must be gone
(`err_forge_sell_failed`), and for a sale at N items the line must read fewer items than on the tapped frame or be
unreadable (`err_forge_sell_not_less` with the items left; a new item that lands before that frame with a very small
Sell at could trigger it).

A known "Tap to close." popup that shows by itself (Forge Level Up when the forge levels up, real run 12/12) is not
an error when it comes instead of the screen a tap should open: after the Upgrade tap (instead of the panel; the one
extra Upgrade tap only when the forge main screen still shows), the storage tap (instead of the storage, or covering
it before Sell All is pressed), the Promotion Rewards tap, or Sell All (instead of the forge). The step writes a trace
line (`levelup popup appeared instead of the Upgrade panel: closing it first`) and returns to the main loop, which closes the
popup and picks the next job again; no extra tap is sent and Sell All is never pressed again. After Sell All the
"Full" / item count check of that sale is skipped and the sale is not counted (the next look sells again if still
due). The forge main screen, an unknown popup or any other screen still stops with `err_forge_unexpected` as before.

Requests (`IdleForgeBot.claimRequests`, the lowest-priority job: after sell, FEVER, Missions, Challenge and upgrades):
selling items completes the deliveries; a finished card shows "N/N" and an orange dot at the top-left of its reward
icon, and the Request button of the forge main screen then shows an orange dot (`REQUEST_DOT_BOX`, base (16, 392,
42, 416) + COL, at least 15 dot-orange pixels: R > 190, 60 < G < 130, B < 90, R - G > 80, and fewer than 5 white
pixels with min(B, G, R) > 200, so an orange "N" badge with its white letter does not count). The job runs only after
the layout lock (the button is a COL point), with Requests on, not done for the day and not cooling down.

Done for the day: Requests can be claimed once a day, so after a successful claim (step 4) the bot stores
`forge_request_day` = `"<server>|<in-game date>"` (the date of the server's daily period at that moment, UTC). While the
stored value equals the current server and in-game date, the job does not run, even with the dot showing; the bot logs
once per run (INFO) `log_forge_request_done_today` with the next reset in local time (HH:MM): EN "Requests are done
for today: looking again after the reset at {time}.", VI "Đã nhận Request hôm nay: xem lại sau giờ reset lúc
{time}.". A new in-game day or another server starts the job again; a restart the same day does not. "Nothing to
claim", "did not change" and another screen after the tap keep the 5 min cooldown and store no day.


1. Tap the Request button (`REQUEST_BTN` (54, 420) + COL, inside the `request` no-tap area, which only this tap may
   hit) on a fresh main frame that still shows the dot (no dot any more: no tap). The Request popup must open
   (`request_tab` = "Daily Delivery"); a known popup instead goes back to the main loop, anything else stops with
   `err_forge_unexpected`.
2. Wait until the card list stands still (forge.py `settle('request', REQUEST_BAND, key=request_claimable_dots)`:
   the band and the dot positions stay the same for 600 ms (`PANEL_HOLD`), at most 5 s), so dots that still slide
   in are not read. The Request popup must still show (a known popup over it goes back to the main loop; the main
   screen or anything else stops with `err_forge_unexpected`). Then find the card dots: blobs of at least 20
   dot-orange pixels in the band x 100..868 + C, y 327..348
   (the list may be scrolled sideways). Dots are read only while Daily Delivery is the selected tab: the
   background right of the Special Delivery label (`REQUEST_SPECIAL_PATCH`, beige when not selected) must be at least
   6 warmer (mean R-B, `REQUEST_TAB_WARM_GAP`) than the one right of the Daily Delivery label (`REQUEST_DAILY_PATCH`,
   white when selected); otherwise the popup counts as having no dot. No dot: `log_forge_request_none`, close the popup, look again after 5 min
   (`REQUEST_COOLDOWN`). The dot on the main button can stay after a claim (phone); the day mark keeps the popup
   closed until the next reset.
3. Tap the card of the leftmost dot exactly once, on its item picture (dot x + 22, y 228; x at most 845 + C; random
   offset at most (20, 10): y 15 would reach the "<" / ">" no-tap areas at y 240), only while the popup shows and
   the leftmost dot is within 6 px of where it was. One tap claims every finished card. The Special Delivery tab, the tab
   bar, the refresh timer and the reward icons are never tapped.
4. Within 5 s (`REQUEST_TIMEOUT`) the popup must show no dot for 0.5 s in a row (`REQUEST_CONFIRM`; a dot coming back starts the count again): `log_forge_request` with the count (the Request counter
   counts claim taps) and the day mark is stored (done for the day). Dots left: never tapped again, `log_forge_request_unchanged` (a warning, not a stop), look
   again after 5 min. Then "Tap to close." closes the popup. Another screen meanwhile is not counted, also looks
   again only after 5 min (the card is never tapped a second time) and goes to the main loop's rules (known popup
   closed, unknown popup / screen stops).

### 11.2 Geometry and layout lock

- The session sets `CaptureFrameSource.wideAnchors = ForgeLayout.WIDE_ANCHORS`: on a screen wider than 16:9 the whole
  width is the content and `baseW' = round(w * 543 / h)` (2400 x 1080 gives 1207); 16:9 screens and bars work as in
  section 2. The anchors are cleared when the session ends.
- The phone UI is the PC UI spread out: each element moves right by the offset of its group (top-left TL, left
  column COL, centre C = (baseW - 966) / 2, right R). At the start `IdleForgeBot` locks them by template on the forge
  main screen (title, Upgrade button, the word "Mission", checked with Crafting Info at 235 + C +-4 px, every score
  >= 0.75). On a wide screen the run may start on any event screen. Until the main screen locks, the bot reads
  frames on `ForgeLayout.provisional`. That layout knows only C, and its title and Retry search regions, and its TL /
  COL / R no-tap areas, are widened over every offset the lock accepts. Event screens are handled as in the run
  (below). Any other screen logs `wait_forge_main` once and stops with `err_forge_not_forge` after 10 s: a covered or
  unknown screen, a main screen that does not lock, or a tap that is not proven safe. A first Stop meanwhile ends the
  run as `stop_user`. `UNSUPPORTED_SCREEN`: a
  crafting label off by more than 4 px, a lock template more than 6 px off its row (title y 12, Upgrade button
  y 342, "Mission" y 57), or an offset outside tl in [-16, C + 16], col and r in [-16, 2C + 16] (the no-tap areas
  move with the offsets, so a wrong match could not be caught later). On 16:9 every offset is 0 (forge.py's values).
- While it waits, the bot handles these screens like in the run:
  - A known "Tap to close." popup (Storage, Level Up, Crafting Info, Request, Promotion Rewards) gets one tap on
    "Tap to close." after the screen check, then `log_forge_popup_closed`, or `err_forge_popup_stuck` if it stays.
  - The Upgrade panel gets one tap on the empty area above it (`UPGRADE_CLOSE`), then the main screen or a known
    popup must follow (`err_forge_unexpected`). Nothing is bought before the lock; the run opens the panel again.
  - A Challenge result popup gets Back (lost) or Confirm (won), only when it sits at its place
    (`resultPopupAligned`, else `UNSUPPORTED_SCREEN`). It is counted as in the run (`log_forge_challenge_won` /
    `_lost`, retry after 60 s).
  - All these taps are centre-group points, the same as after the lock. Each is sent only when its box with the full
    random offset is outside every no-tap area of every plausible lock and inside the frame
    (`ForgeLayout.tapBoxSafe`). "Tap to close.", Back and Confirm pass up to 21:9; on wider frames the screen is left
    as it is. `UPGRADE_CLOSE` passes on every width.
  - The 10 s wait starts again after each close (at most 5, `LOCK_CLOSES`). After Back / Confirm it lasts at least
    30 s (the animation back to the forge).
  - A Challenge in progress gets no tap: the bot waits for its result popup. After 40 s (time away from the game not
    counted) it stops with `err_forge_challenge_stuck`; the 10 s wait counts from the end of the Challenge.
  - A connection error stops at once.
  - `ForgeLayoutSafetyTest` proves these taps and the widened regions safe for every plausible lock. The battle and
    result popups before the lock have not been tried on a device yet.

  On 16:9 the lock is immediate and the main loop handles the start screen (forge.py): a popup is closed, the open
  Upgrade panel is used to buy and then closed, a result popup gets Back / Confirm, and a running Challenge is waited
  for.
- The Upgrade panel is narrower than a wide frame (phone: x 70..1180 at C = 120, kept as C - 50 .. C + 1060). Only
  price arrows whose tap box lies inside that span are tapped, and on the Upgrade screen a tap outside it is a no-tap
  area (`outside_panel`). On 16:9 the panel spans the whole width.

### 11.3 Panel

- Title "Arkysuite · Artena's Idle Forge" (shrinks to fit, 8.3); counters: Sold, Upgrades, FEVER, Mission,
  Challenge won, Request; Stop. Before a run starts, the plan line lists the tasks that are on ("Tasks: sell,
  upgrade, Challenge, FEVER, missions, requests").
- Placement: a side bar as wide as the panel docks the FULL panel (8.3). Otherwise the compact form (three short lines
  and Stop, scaled to fit) goes inside `ForgeLayout.panelSafeZone(baseW)` = base (8, 80, 180 + (baseW - 966) / 2,
  152): the left art between the event timer and the Upgrade button, above the connection rows and the Upgrade
  panel, left of every popup. The zone is rounded inwards to device px. If the compact form does not fit, a Stop
  bubble no larger than the zone (at most 48 dp). The compact lines are sized for 4-digit counters and then pinned to
  that width (longer text is cut with "…"), so the panel never grows out of the zone during a run.
- `ForgeLayoutSafetyTest` proves that no region read, compared over time or tapped, on any forge screen, meets the
  safe zone. During the run a panel inside the game picture but outside the zone (half a base px of rounding
  allowed) sets `panelBlocked`: the next grab stops with `SCREEN_CHANGED`.

### 11.4 Safety rules that differ from Secret Shop

- Before every tap: a fresh frame, the screen check of that tap, the jittered point checked against the no-tap areas
  of that screen (`err_forge_forbidden_tap`), then `Geometry.toDevice`; a point outside the content or inside the
  panel is `TAP_FAILED`. The bot waits while the user touches the screen (10 s = `TOUCH_BUSY`), like Secret Shop.
- **The game not in front** (another app, the launcher, the notification shade, one of our screens): the bot does
  not stop. It logs `wait_forge_game` with `gate.topPackage()` (the panel shows that line as its message, so after a
  reinstall it reads "no signal from the game yet, switch away from the game and open it again"), taps nothing, never classifies a frame taken meanwhile for the run (only the gate check below reads one), and goes on when the
  game is back (`log_forge_game_back`). While the gate is shut by a late window event (5.5, `staleToken()` not
  null), every 600 ms (`GAME_SEEN_EVERY`, the first look 600 ms after the wait began) the bot reads one frame
  (`FrameSource.peek`: no frame, nothing counted towards the 3 s relock timeout, while the display is portrait; a
  frame the source refuses is no frame either, a look never ends the run) with
  `ForgeVision.gameVisible` (a screen told by two marks or more: main screen, Upgrade panel, a known popup or
  Challenge screen; not the title alone, not the connection band); 3 such frames in a row (`GAME_SEEN_FRAMES`)
  under the same token reopen the gate (`confirmGame`), a newer tracked window event or any other frame starts the count
  again. It traces the last window events when the wait starts and when the frames reopen the gate. The waiting time is not counted in "Stop after", the unknown-screen timer or
  the Challenge timers. A Stop while waiting ends the run at once. A portrait launcher or app rotates the display.
  The capture stays landscape and shows it pillarboxed; those frames are not the game and the grab returns no frame.
  When the game is back in landscape (a frame that is no longer a pillarboxed portrait screen), the locked geometry
  is used again (`CaptureFrameSource.relockOnChange`, Idle Forge only; the side-bar check still applies) and the run
  goes on. A pillarboxed frame that arrives after the display already reports landscape is a stale frame: no frame,
  not counted. A portrait display for more than 3 s in a row, or another display size for more than 3 s, stops with
  `SCREEN_CHANGED`. Not yet tried on a device.
- A tap or swipe that comes back NOT_SENT is sent again only after a new frame passed the same screen check; NOT_SENT
  twice is `TAP_FAILED`. A CANCELLED tap is never sent again.
- One-shot taps (Sell All, FEVER at most twice, Challenge, Confirm, Back, a price arrow, the Mission card) are never
  repeated when nothing changed: the run stops with the matching `err_forge_*` reason and a diagnostic frame. The
  Request card tap is not repeated either, but it does not stop the run (11.1).
- Upgrade cards that move before the price tap (the row re-sorts after a purchase, e.g. a card glows and jumps to
  the front, real run 12/12): when the frame taken just before the tap is still the Upgrade panel but the card at
  the arrow has changed, nothing is tapped and the run does not stop. The bot writes the trace line `upgrade cards
  moved before the tap: looking again`, waits for the panel to be still again, reads the arrows again and picks
  again (forge.py `click(skip=...)`; each try uses one of the 100 `MAX_UPGRADE_TAPS` rounds). After
  `UPGRADE_MOVED_RETRIES` = 3 such tries in a row without a purchase, the next one stops with
  `err_forge_screen_changed` as before; a frame that is not the Upgrade panel stops at once, as before.
  FEVER is pressed only on a frame where Artena is rested (stamina ring >= 150) and each tap gets a 2 s check
  (`FEVER_CONFIRM`) before any other FEVER tap. A tap ignored while she is rested is tapped exactly once more (100%
  still shown and still rested); ignored again stops with `err_forge_fever_no_effect`. A tap the game ignored because
  her ring drained as it landed (she is tired on any frame of the 2 s check, on the frame right after it, or before
  the second tap; real run 12/12) is not an error: the bot logs a trace, taps nothing now and presses FEVER again once she has rested. Three
  such misses in a row (`FEVER_TIRED_MISSES`; the count restarts once FEVER is on) stop with
  `err_forge_fever_ignored_tired` (its own message with the count, not the "tapped twice" one).
- During a Challenge nothing is tapped; a lost Challenge presses Back (never Retry) and is tried again after 60 s,
  once all upgrades are bought. Back and Confirm are fixed points: they are tapped only when the result popup's title
  and "Tap to close." are within 6 px of their PC x + C (`resultPopupAligned`); a popup elsewhere stops the run with
  `UNSUPPORTED_SCREEN` before any tap.
- An unknown popup (3 s), an unknown screen (6 s), a Challenge screen longer than 40 s or a connection error stops the
  run at once. Error stops write the recent frames (section 9).

### 11.5 Stop

- First Stop (panel, compact, bubble, notification): the bot finishes the current step (a purchase, closing the panel
  or popup it opened), then ends with `stop_user`. It logs `log_forge_stop_requested`; the panel shows
  `status_stopping_step` with the amber dot and the Stop buttons read "Stop now".
- Second Stop (700 ms or more after the first; a quicker one is ignored, 6): stops at the next wait or frame. Service, capture, accessibility or screen loss: at once (6).
- "Stop after N minutes" ends with `stop_forge_time_up` (not an error).

### 11.6 Run end

- Summary line `log_forge_summary` (sold, upgrades, FEVER, Challenge won / lost, Mission, Request, running time without the
  waits for the game), a `history.csv` row with `tool = idle_forge` (section 9), and the last-run text under Start.
  Each tool keeps its own last-run text (pref `last_run` for Secret Shop, `last_run_idle_forge` for Idle Forge);
  clearing one tool's history clears only its text. History pills of Forge errors whose text names a button, screen,
  no-tap area or item count use a short text without it (`hist_forge_*`); "Stop after" shows the row's running time.
