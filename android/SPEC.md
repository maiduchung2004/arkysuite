# Arkysuite for Android (platform behaviour spec)

This file defines the shared Android architecture, platform rules, UI, diagnostics, preferences and tests. Tool-specific
bot, vision and safety rules live in dedicated companion specs:

| File | Scope |
|---|---|
| **`SPEC.md`** *(this file)* | Ground rules, module tree, capture & geometry basics, foreground gate, stop semantics, app UI, preferences, diagnostics, testing |
| **[`SPEC_SECRET_SHOP.md`](SPEC_SECRET_SHOP.md)** | Secret Shop: WIDE/LETTERBOX HUD balance rules, Vision/OCR parity, `ShopBot` loop, purchase safety, timing constants, panel/stop specifics |
| **[`SPEC_IDLE_FORGE.md`](SPEC_IDLE_FORGE.md)** | Artena's Idle Forge: Forge settings, wide layout lock, panel safe zone, game-away wait, `tapUntil` table, Selling/Upgrade/FEVER/Challenge/Requests, stop & run end |

**The code is the reference:** if a spec file and the code disagree, the code wins, and the change touching behaviour
updates the matching spec in the same change (`AGENTS.md` section 4). Workspace rules (account safety, test isolation,
ADB/AVD toolchain, git) live in `AGENTS.md` and are not repeated here.

Words used across all Android specs:

- **Base frame:** the `960 x 540` (exact 16:9) BGR image every PC rule is written for (`ShopLayout.PC_W` x `PC_H`,
  matching `shared/base_frame.py`; the only place these two numbers are written in Android code).
- **Content rect:** the part of the captured screen showing the game picture.
- **Device px:** real display pixels, the coordinates `dispatchGesture` uses.
- **PC bot:** `secret-shop/e7bot.py` (`adb` branch), `secret-shop/ocr.py`, `shared/steam_window.py`,
  `shared/adb_game.py`; for Idle Forge `idle-forge/forge.py` and `idle-forge/i18n.py`. Kotlin comments cite their lines.
- **Tool:** the app runs one tool at a time (pref `tool`): **Secret Shop** (default, `SPEC_SECRET_SHOP.md`) or
  **Artena's Idle Forge** ("Idle Forge", `SPEC_IDLE_FORGE.md`).

---

## 0. Ground rules

- **Route 1 only:** MediaProjection screen capture, AccessibilityService `dispatchGesture` taps, and a floating
  overlay panel. No root, no ADB on the phone, no OpenCV, no native code.
- **Clean room:** written from Android/Kotlin docs and this repo's Python. Other projects may be read for ideas, never
  copied (`AGENTS.md` section 4).
- **Network:** `INTERNET` is used only for the update check (§6.6). No telemetry, no crash upload, no analytics.
  Diagnostics leave the phone only through what the user opens: the Android share sheet, an email app (Report a bug),
  or a copy saved in Downloads for a GitHub issue (§6.5).
- **Account safety in short:** normal-speed taps; refresh/Skystone limits on by default; one-shot confirms; 0.80 popup
  item check; balance proof after every buy and refresh; taps only while the game is in front; waits while the user
  touches the screen; stops on any unknown screen or error (`SPEC_SECRET_SHOP.md` §4, `SPEC_IDLE_FORGE.md` §4).
- The app name is never hidden, and the user must accept the risk notice before the first run.

---

## 1. Modules and files

```text
android/
  settings.gradle.kts, build.gradle.kts, gradle/libs.versions.toml, gradlew(.bat)
  SPEC.md, SPEC_SECRET_SHOP.md, SPEC_IDLE_FORGE.md
  core/   Kotlin/JVM (jvmToolchain 17). No Android imports, no runtime dependency except kotlin-stdlib.
          Tests: JUnit 4 (junit 4.13.2 + kotlin-test-junit). ShopReadTimingTest runs only with -Pbench.
    src/main/kotlin/io/github/maiduchung2004/arkysuite/core/
      image/     Img (BGR or gray bytes), FImg (float), Resize (cv2 INTER_AREA), Gray (BGR2GRAY), E7Im (asset reader)
      geometry/  FrameMode, IntRect, Geometry (base <-> device px), GeometryDetector, FrameNormalizer + WideFrame
      vision/    ShopLayout (every base-frame constant and threshold), Ncc (TM_CCOEFF_NORMED), ShopAssets,
                 ShopVision (interface) + RealShopVision, ColorChecks, Types (Rect, Match, Anchor, ListPos, ItemHit,
                 TapBox, FloatMap), MiniJson
      ocr/       Components, Segmenter, Samples (kNN digits + glyph templates), GlyphReader, NumberReader
      bot/       Model (Item, Limits, Settings, Stats, RunEstimate, StopReason, BotError, TapResult, GamePackages),
                 Io (FrameSource, Tapper, ForegroundGate, TouchWatch, Clock, Sleeper, BotLog, DiagSink, BotIO),
                 TapPlan (tap timing and position), ShopBot
      forge/     Idle Forge: ForgeLayout (every forge.py constant + layout offsets, ForgeScreen), ForgeAssets,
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
      ForgeAssetsCache), PanelView, CaptureFrameSource, TapService, Gestures (A11yForegroundGate, GestureWindows,
      AccessibilityTapper, PanelTouchWatch), RunFiles (+ AndroidDiagSink, AndroidBotLog, LiveLog), BugReport, Prefs,
      Strings, Fmt, Ui (+ Screens), UpdateChecker, SoundAlert, Tool (Secret Shop / Idle Forge)
    src/debug/   DebugShopActivity: scripted fake game screen for the AVD smoke test (debug builds only)
  tools/export_fixtures.py   converts PC assets and writes parity data and local fixtures
  tools/export_forge.py      same for Idle Forge (assets, forge_synthetic.json, local forge_expected.json and
                             forge_digits_expected.json)
```

---

## 2. Capture and geometry (shared)

### 2.1 Capture (`CaptureFrameSource`)

- Display size, density and rotation come from `Display` (`getRealSize`, `getRealMetrics`). Only long and short sides
  are trusted for capture; reported orientation can be stale (e.g. display-size override).
- **Always landscape** (Epic Seven runs only in landscape): `gameW = max(w, h)`, `gameH = min(w, h)`,
  `s = min(1.0, 1080 / gameH)`, `capW = even(round(gameW * s))`, `capH = even(round(gameH * s))`. Capture scale is
  `capW / gameW`. Rotation at panel open or consent time does not matter.
- One `ImageReader` (`RGBA_8888`) and **one VirtualDisplay per projection** (API 34 throws on a second). Only a change
  of long side, short side, or density calls `VirtualDisplay.resize` onto a new reader surface; rotation alone never
  rebuilds it.
- **Portrait display:** counts as portrait when the display reports portrait **and** the middle column of each
  pillarbox side bar is black over all rows while the band between them has a picture (near-square displays use the
  report alone). A portrait frame is never the game:
  - unlocked: grab returns no frame (`lastProblem = GAME_NOT_ON_TOP`), never `TOO_SMALL`, never asks for resize;
  - locked Secret Shop: stops with `SCREEN_CHANGED`;
  - locked Idle Forge: waits (`SPEC_IDLE_FORGE.md` §4.1).
- At session start, logs before geometry search:
  `(trace) capture WxH display WxH rot R mode PWxPH dpi D device <MANUFACTURER> <MODEL> Android <RELEASE> (SDK n)`
  (`?` when physical display mode cannot be read).
- Newest `Image` stays open until replaced (reused if no new frame arrived). A frame with no R/G/B `>= BLACK_MAX` (10)
  in the required rect counts as no frame.
- Only the content rect (plus one capture column right and one row below when present, for `WideFrame.hudAlt`) is
  converted to BGR and resized to the base frame with `Resize.areaU8`. The reused BGR buffer is never handed out; every
  grab returns a fresh `Img`.

### 2.2 Detection (`GeometryDetector`)

1. **Bars:** a column is black when its max over all channels (sampled every 4th row) is `<= 12`; leading/trailing
   black columns are side bars; rows likewise (every 4th column) for top/bottom.
2. Inner rect `I`, aspect `a = I.w / I.h`, `R = PC_W / PC_H` (16:9):
   - `|a - R| <= 0.01`: `FULL_16_9` (no bars), `PILLARBOX` (side bars), or `LETTERBOX` (top/bottom bars); content = `I`.
   - Bars found and `I` within `3%` of 16:9: snap to 16:9 centred in `I`.
   - `a > R + 0.01` (with or without bars, e.g. camera-cutout bar): **`WIDE`** (Secret Shop crops centre 16:9 +
     `SPEC_SECRET_SHOP.md` §1; Idle Forge uses full width via `WIDE_ANCHORS`, `SPEC_IDLE_FORGE.md` §2).
   - No bars and `a < R - 0.01` (tablets): centre 16:9 crop of full width (`LETTERBOX`).
   - Anything else: null (`UNSUPPORTED_SCREEN` if it lasts).
3. A content rect smaller than the base frame fails with `TOO_SMALL` only when lasting `> 3 s` (gap `> 1 s` resets the
   count); a single small frame (fade/transition) counts as no frame.

### 2.3 Geometry lock (`OverlayService.runSession`)

1. Hide the panel (`400 ms`), then grab up to `5 s` until geometry locks (else `lastProblem` or `NO_CAPTURE`; sustained
   portrait ends with `GAME_NOT_ON_TOP`).
2. Under the lock, the next grab fails with `SCREEN_CHANGED` when:
   - long/short side or density changed, frame shows portrait (§2.1), or a landscape flip (landscape <-> reverse
     landscape) was reported;
   - a column just inside a bar seen at lock time is no longer black (one-sided bar moved);
   - the panel now covers a region the bot reads or taps (`panelCoversShop` / `panelCoversForge`).
3. Lock releases when the session ends.

---

## 3. Foreground gate and touch watch (app side)

### 3.1 Foreground gate (`A11yForegroundGate`)

- Open only while `TapService` is connected and the last foreground package matches `game_packages` (exact names or `*`
  globs, case-sensitive; default `*epic7*`, `com.smilegate.epicseven*`). Notification shade, another app, launcher, or
  our own activities/dialogs close it.
- `topPackage()` (for logs) has three states:
  1. `<package> <windowClass>` in front;
  2. `ForegroundGate.NO_SIGNAL` (`@hint_no_signal_from_game`, `"no signal from the game yet, switch away from the game
     and open it again"`) when the service is connected but has received no window-state event yet (e.g. right after
     reinstall); resolved by `Strings.byKey` so `:core` holds no Android text;
  3. `none (service=false)` while the service is off.
  `"Show current foreground app"` shows `top_app_none` in both no-package states. No window content is read (§6.1).
- **Resuming the game after panel opens:** `TapService` remembers `last_game_package`. After capture consent (and on
  `"Open overlay"` when already open), `MainActivity` launches that package's launch intent so the game resumes and
  emits a fresh window-state event (fallback `moveTaskToBack` when unknown or no launch intent, which emits no event).
- **Late window events (`staleToken()` / `confirmGame(token)`):** some launchers (e.g. MIUI) and our own `MainActivity`
  emit a delayed window-state event after the game is already back in front. `staleToken()` is non-null **only** while
  the gate is shut by a home-screen app (`MAIN/HOME`) or one of our own full-screen screens (both cover the entire
  screen, so the game cannot appear in frames if they are truly in front). Only then may a bot reopen the gate from 3
  consecutive game frames (`SPEC_SECRET_SHOP.md` §4.1, `SPEC_IDLE_FORGE.md` §4.1). Any newer tracked window event
  advances the token (ignored overlays, our panel, and ignored dialogs do not). While frame-confirmed, `topPackage()`
  appends `"the game seen in the frames"`. `recentEvents()` retains the last 8 window events for run logs.

### 3.2 Touch watch (`PanelTouchWatch`)

- Every `ACTION_OUTSIDE` on the panel counts as a user touch, except during our own gestures (`GestureWindows`: from
  dispatch to callback `+ 80 ms`). `active()` is true while the panel is attached.

---

## 4. Stop semantics (shared)

- **First Stop = graceful** (panel Stop, compact Stop, Stop bubble, notification Stop): finishes current work then
  stops (`SPEC_SECRET_SHOP.md` §6: current round; `SPEC_IDLE_FORGE.md` §6: current step). Before rounds/work start,
  ends immediately with nothing done. Panel status dot turns amber (`#F5A623`) until session end; every Stop button
  and notification action changes to `"Stop now"` (`btn_stop_now`).
- **Double-tap guard:** a second Stop `< 700 ms` after the first (`STOP_DOUBLE_TAP_MS` in `OverlayService.requestStop`)
  is ignored across all Stop triggers (panel, compact, bubble, notification).
- **Second Stop = stop now** (`>= 700 ms` after first): panel and notification show `status_stopping`; stops at once.
- **Immediate stop without asking:** service destroyed, accessibility lost, projection stopped (`CAPTURE_STOPPED`), or
  screen off (`SCREEN_OFF`). Also applies during startup (service enters `STOPPING` before bot exists, so bot never
  starts).
- Both user stops end with `StopReason.USER` unless an error occurred first. Any error stops immediately.
- **No end alert after user Stop:** no end sound and no result notification (§6.3) for `StopReason.USER` or any
  non-error end after Stop. An error after Stop still plays the error sound and posts the error notification.
- `click()` and `ready()` do not check for Stop, so Cancel remains tappable after Stop.
- **Shutdown:** join bot thread up to `15 s`, release `VirtualDisplay`, `ImageReader` and projection, remove panel,
  `stopForeground(REMOVE)`, `stopSelf()`.

---

## 5. Tool specifications

- **Secret Shop:** see [`SPEC_SECRET_SHOP.md`](SPEC_SECRET_SHOP.md) (WIDE/LETTERBOX balance rules, Vision/OCR parity,
  `ShopBot` loop, one-shot/retryable purchase safety, 0.80 popup check, balance proof, pinned timing constants).
- **Artena's Idle Forge:** see [`SPEC_IDLE_FORGE.md`](SPEC_IDLE_FORGE.md) (Forge settings, full-width wide geometry &
  layout lock, compact panel safe zone, game-away wait & relock, `tapUntil` table, Selling/Upgrade/FEVER/Challenge/
  Requests, stop & run end).

---

## 6. App side

### 6.1 Manifest and services

- **Permissions:** `SYSTEM_ALERT_WINDOW`, `FOREGROUND_SERVICE`, `FOREGROUND_SERVICE_MEDIA_PROJECTION`,
  `POST_NOTIFICATIONS`, `INTERNET` (update check only). `ACCESS_NETWORK_STATE` is removed.
- **Hardening:** `allowBackup=false`, data extraction rules exclude everything, `usesCleartextTraffic=false`.
- **`FileProvider`:** `${applicationId}.files` shares `files/diag/` only (diagnostics zip).
- **`<queries>` (not a permission, no package list):** `MAIN/LAUNCHER` (resume game, §3.1), `MAIN/HOME` (detect home
  screen for `staleToken`, §3.1), and `SENDTO mailto:` (discover email apps for Report a bug, §6.5).
- **`TapService` (`res/xml/tap_service.xml`):** `typeWindowStateChanged` only, `canPerformGestures=true`,
  `canRetrieveWindowContent=false`, no package filter (gate must see all apps).
  - Events from our own package: the panel (`View`) is ignored; our activities and dialogs close the gate.
  - Non-fullscreen events from other packages update foreground only when class name looks blocking (`Activity`,
    `Dialog`, `Alert`, `Notification`, `Shade`, `StatusBar`, `Keyguard`, `Recents`, `Launcher`, `InCall`, `Permission`),
    ignoring vendor overlays (Game Turbo handles, gesture bars, recording pills, toasts).
  - Always ignored (even if full-screen): volume panels (`VolumePanel`/`VolumeDialog`, e.g. MIUI `VolumePanelDialog`,
    which close without emitting a return event) and SystemUI's capture consent dialog (`AlertDialogWithDelegate`, which
    MIUI may re-emit after closing). Late events from home screen / our own screens stay tracked and recover via
    `staleToken()` (§3.1).
- **`AccessibilityTapper`:** one `StrokeDescription` per tap or vertical swipe, blocking bot thread until `onCompleted`
  (`COMPLETED`), `onCancelled` or timeout (`CANCELLED`); `dispatchGesture == false` = `NOT_SENT`.
  - Sideways card `swipe` (Idle Forge) uses two gestures: a continuing move stroke, then a `150 ms` still hold at the
    end point that lifts the finger (matching `forge.py` `drag_h` so the list does not fling). Only an unsent move is
    `NOT_SENT`; once the move is sent the release is always dispatched (retried once on failure, then logged; any later
    failure is `CANCELLED`). No tap is sent to lift (end point lies on an Upgrade card). One `GestureWindows` window
    covers both.

### 6.2 Start order

1. `MainActivity` checks risk accepted, overlay permission and accessibility service (`Perms.ready`); anything missing
   opens `OnboardingActivity`.
2. Capture consent is requested **every session** (API 34+: `createConfigForDefaultDisplay()`, entire screen). The
   result `Intent` is never stored.
3. `OverlayService` (foreground, type `mediaProjection`): `startForeground` first (channel `"run"`, importance `LOW`,
   ongoing, with Stop action; creates `run_done` and `run_error` channels at the same time), then `getMediaProjection`,
   then `registerCallback` **before** `createVirtualDisplay`, then display/config listeners, capture, panel, screen-off
   receiver, and accessibility-lost listener. A second consent while running is ignored.
4. Panel Start checks tool preconditions (Secret Shop: risk, targets, no-limit confirmation; Idle Forge: risk only) and
   reads the selected tool once per Start before launching the session.

### 6.3 Floating panel (`PanelView`)

- Window: `TYPE_APPLICATION_OVERLAY`, `FLAG_NOT_FOCUSABLE | FLAG_NOT_TOUCH_MODAL | FLAG_WATCH_OUTSIDE_TOUCH |
  FLAG_KEEP_SCREEN_ON`, no `FLAG_SECURE`. Always titled with app + tool name (one line shrinking `13 -> 10 sp`, then
  `"…"`).
- **Idle (FULL form):** status, tool plan, Start, Settings (opens `MainActivity` with `ACTION_SETTINGS` on first tab
  scrolled to top; Back returns to game), and Close. Hidden while `MainActivity` is visible.
- **Status dot:** grey idle, green running, amber (`#F5A623`) after first Stop until session end, red error.
- **Buttons & touch targets:** Start uses fixed `#2359B3` in both themes (white text `6.66:1`; `arky_primary`
  unchanged). FULL Settings/Start/Stop have `48 dp` tall touch targets around `36 dp` shapes; X has ~`44 x 44 dp`
  (`TouchDelegate`); compact Stop covers row height + strip to its right; bubble is `48 dp` (smaller only when Idle
  Forge safe zone is smaller). Every button has a ripple and key haptic (`HapticFeedbackConstants.VIRTUAL_KEY`, no
  `VIBRATE` permission).
- **Ongoing notification text:** `notif_running` (idle/running) → `status_stopping_round` (Secret Shop) or
  `status_stopping_step` (Idle Forge) after first Stop → `status_stopping` after stop now → `notif_running` on end
  (re-posted with `setOnlyAlertOnce`).
- **Run end (sound & result notification):** triggered only when session ends by itself (not after user Stop, §4):
  - Result notification (`id = 2`, auto-cancel, tap opens `MainActivity` `SINGLE_TOP`): finished → channel `run_done`
    (`notif_channel_done`, `DEFAULT`, `notif_done_title`); error → channel `run_error` (`notif_channel_error`, `HIGH`,
    `notif_error_title`). Body is the panel's final stop text. Channels are silent/no-vibration. Skipped on API 33+
    without `POST_NOTIFICATIONS`.
  - When `sound_enabled` is on, `SoundAlert` plays `res/raw/done.wav` or `res/raw/error.wav` (same files as PC
    `e7-tools/assets/`) via `MediaPlayer` (`USAGE_NOTIFICATION_EVENT` / `CONTENT_TYPE_SONIFICATION`) and releases on
    completion; system `ToneGenerator` ACK/NACK is fallback only.
- **Placement & drag:** side bar wide enough → FULL panel; else compact/bubble inside the active tool's safe zone
  (`SPEC_SECRET_SHOP.md` §6, `SPEC_IDLE_FORGE.md` §3). Draggable from anywhere (movement past system touch slop steals
  touch from button and drags, clamped to allowed area). Position (`panel_x`, `panel_y`) saves only while idle.

### 6.4 Onboarding (`OnboardingActivity`)

- Steps (skipping completed ones): risk notice (tick to accept, `risk_accepted_version = 1`), display over other apps,
  accessibility, notifications (API 33+, optional), capture consent explanation (pick `"Entire screen"`), done.
- **Accessibility step:** title, 2 lines explaining why (taps game, reads nothing on screen), then brand-neutral step
  cards (`GuideIllustration`: shrunk then ellipsized labels; two side-by-side only when each gets `>= 180 dp`, else
  stacked up to `260 dp`, scaled by font size; no phone brand named anywhere; status circles ✓ green / accent number /
  grey number).
  - **Android 13+ (Restricted setting):** 3 cards:
    1. Try enabling Arkysuite → `ACTION_ACCESSIBILITY_SETTINGS` (best-effort `:settings:fragment_args_key` =
       `TapService`); any Open Accessibility click sets `a11y_guide_tried`.
    2. Unblock → `ACTION_APPLICATION_DETAILS_SETTINGS` (⋮ > `"Allow restricted settings"`); sets
       `a11y_guide_unblocked` only after `a11y_guide_tried`.
    3. Enable again → Open Accessibility.
    Followed by `"No three dots or no such item? Do step 1 first."` All cards mark done once service is enabled
    (re-checked in `onResume`).
  - **Android 12 and older:** 1 card (Open Accessibility, enable Arkysuite).
  - Missing settings intents fall back to `ACTION_SETTINGS`.

### 6.5 Main screen (`MainActivity`)

- **Top bar (`56 dp` tall):** drawer button (`ic_menu`, `cd_open_tool_list`), tool title (one line shrinking
  `16 -> 12 sp` + `"…"`, opens drawer, TalkBack `cd_open_tool_list`), sound toggle (enabling previews done sound once),
  light/dark toggle, Report a bug (`BugReport`), overflow menu (check updates, notify updates, download page, language
  System/English/Tiếng Việt), plus update banner when newer APK found.
  - Language/tool sync on close or run end: `OverlayService.applyLanguageIfChanged` rebuilds panel/notification keeping
    the last result of that run's tool; switching tool shows the new tool's idle state (`OverlayService.refreshIdlePanel`).
- **UI & touch standards:** icon buttons and `"i"` buttons are `48 x 48 dp` (`40 dp` press ripple circle); tabs, title,
  permission/Advanced headers, History cards, and update Download button are `>= 48 dp` tall. Dialogs (`AlertDialog`,
  `alertDialogTheme` = `ThemeOverlay.Arkysuite.Dialog`) use `bg_dialog` (`arky_card` + `arky_border`, `28 dp` corners,
  contrast `>= 4.5:1`). Section headings and History/About titles are `18 sp` bold primary (`14 sp` options). Number
  fields are right-aligned (including hints), sized to the widest expected value or hint plus one digit, aligned across
  each section/card.
- **Tool drawer (`DrawerLayout`, pref `tool`):** built from `Tool.entries` under `ToolGroup` `SHOP` (`"Shop"`/`"Cửa
  hàng"`: Secret Shop) and `EVENT` (`"Event"`/`"Sự kiện"`: Artena's Idle Forge). Each item (`>= 56 dp`) shows icon
  (`ic_tool_shop`/`ic_tool_forge`), name, and one description line (`desc_buys_covenant_mystic_friendship`,
  `desc_plays_idle_forge`). Selected tool has `arky_nav_active` pill; running tool shows `ok_green` dot
  (`cd_tool_running`). Switching tools while running is refused (`msg_tool_busy`).
- **Tabs:** **Shop / Forge** (permissions card, Start overlay, tool settings, Advanced, About), **Log** (selected tool's
  latest or picked run), **History** (selected tool's last 20 rows from `history.csv`; Clear history deletes only that
  tool's rows and disables when empty; Delete diagnostics sits beside it and works with no rows).
- **Log tab per tool:** never shows the other tool's run. Latest run (`RunFiles.latestRunId` -> `RunLogs.latestFor`) is
  the newest of that tool's history rows and `last_run_id_<tool>` (written at Start). Reads `LiveLog.snapshot(runId)`
  while live, else log file. Share zips that run (`nothing_to_share` if none; `log_empty` if pruned, zipping only
  `history.csv`). Clear history keeps logs. Legacy logs without `last_run_id_<tool>` or history row belong to no tool
  and are removed by Delete diagnostics.
- **Open a run's log from History:** tappable cards use their `started` column as run id to open `logs/run_<started>.log`
  on the Log tab (`hist_view_log` when present; `log_run_deleted` toast with `LOG_KEEP_RUNS` when pruned). Older runs show `log_viewing_run` +
  `btn_latest_run`, open scrolled to top with last 200 non-trace lines (Copy copies shown lines; `btn_share_run` zips
  frames, full log, `history.csv`). Pick survives tab switches / backgrounding (not recreation) and drops on
  `btn_latest_run`, tool switch, Clear history, new session (`LiveLog.runCount`), or log deletion; live lines never
  redraw a picked run.
- **Autosave & validation:** no Save button (`hint_autosave` at bottom of settings card). Switches/checkboxes save at
  once; text fields validate and save on focus loss, IME Done, Start overlay, tab/tool/section change, and `onPause`
  (re-reading prefs per save so theme/sound/language are never clobbered; disabled fields untouched). Invalid numbers
  are not saved and show inline error (`err_count`, `err_check_every`, `err_minutes`, `err_sell_at`) + `err_red`
  underline (cleared on edit or leaving tab/screen). Start overlay validates all fields first; on error focuses/scrolls
  to first invalid field, opens keyboard, toasts `err_field_focus`, and aborts start.
- **Delete diagnostics:** confirms first (`msg_delete_diag`, red `btn_delete`, `btn_cancel`), deletes app diag + legacy
  `look/`, and on API 29+ deletes app-created `arkysuite_diag_*` rows in Downloads via MediaStore (no permission).
- **Report a bug (`BugReport`):** dialog explains zip contents and offers two choices + Cancel (uses selected tool's
  `RunFiles.latestRunId`; `msg_zip_busy` if zipping; uploads nothing):
  - **Send email:** `ACTION_SEND` to `BugReport.EMAIL` (`arkysuite@gmail.com`), subject `report_subject` (version,
    tool), body with device/Android info + `report_what_happened` / `report_steps`, zip attached via `FileProvider`
    (`FLAG_GRANT_READ_URI_PERMISSION`). Targets `mailto:` packages explicitly (chooser if multiple; `mailto:` selector
    is refused on Android 14+). No email app → `msg_no_email_app` offering GitHub issue. Zip `> 18 MB` →
    `msg_zip_too_big` (send without zip or open GitHub issue).
  - **Open GitHub issue:** saves zip to `Download/` via MediaStore on API 29+ (no permission) else `CreateDocument`
    (pending zip kept in activity saved state across rotation/kill; empty file deleted if zip vanished), shows
    `title_file_saved` / `msg_attach_saved_file`, then opens `<repo>/issues/new?template=bug.yml` prefilled with
    `title` (`"[tool] "`), `tool`, `version` (`"Android X.Y.Z"`), and `env` (blank issues are off, so `body=` would be
    dropped). Cancelling `"save as"` still opens the issue.

### 6.6 Update check (`UpdateChecker`)

- Runs at most once a day when `check_updates` is on (`last_update_check`), or on demand.
- Queries `https://api.github.com/repos/maiduchung2004/arkysuite/releases?per_page=10` and picks the newest release
  attaching an `.apk` (tag `android-vX.Y.Z` or `vX.Y.Z`). Never `/releases/latest` (a PC-only release would hide the
  APK).
- Stores `update_tag` / `update_url` so the banner survives recreation; clears when no newer APK exists. No APK in
  results = `update_unknown` (not `"up to date"`). Errors offer the releases page.
- Banner's Download opens `MainActivity.offerUpdate`: title `update_available`, Play Protect note
  (`update_install_note`), buttons Download (`update_url` or releases page), Install help (`btn_install_help` →
  `install_help_url`: README `"App blocked to protect your device"` / Vietnamese anchor in `values-vi`), and Cancel.

### 6.7 Strings

- `values/strings.xml` (EN) and `values-vi/strings.xml` (VI) always change together.
- Log and stop texts resolve by key at runtime (`Strings.byKey`: `LogEvent.key`, `StopReason.key`) with pre-formatted
  positional `%1$s` args (`Fmt.number`). R8 preserves them via `res/raw/keep.xml` prefixes (`log_`, `err_`, `stop_`,
  `buy_`, `hint_`, `wait_`) — any new runtime-looked-up key must use one of these prefixes.
- Arguments starting with `@name` (including items in `", "` lists) resolve to string resource `name` when present
  (used by `IdleForgeBot`: `@log_forge_scr_*`, `@log_forge_what_*`, `@log_forge_zone_*`, `@log_forge_job_*`).
- In-game item, event, and button names (`FEVER`, `Challenge`, `Mission`, `Request`, `Sell All`, `Tap to close.`) stay
  English in both languages. Idle Forge uses PC wording (`idle-forge/i18n.py`, `"click"` → `"tap"`). User-facing text
  must stay true to the code.

### 6.8 Preferences (`SharedPreferences "settings"`, `Prefs`)

| key | meaning |
|---|---|
| `target_covenant`, `target_mystic`, `target_friendship` | Secret Shop items to buy (default all true) |
| `max_covenant`, `max_mystic`, `max_friendship` | per-item cap, `0` = no limit |
| `max_refreshes` (default `50`), `skystone_budget` (`0` = none) | refresh cap = min of non-zero `max_refreshes`, `budget / 3` |
| `no_limit_confirmed` | user accepted no refresh limit (`SPEC_SECRET_SHOP.md` §6; cleared when Max refreshes or Skystone budget changes) |
| `random_delay`, `random_offset` | Secret Shop random tap switches (default false) |
| `tool` | `secret_shop` (default) or `idle_forge` |
| `forge_sell`, `forge_upgrade`, `forge_challenge`, `forge_fever`, `forge_missions`, `forge_requests` | Idle Forge tasks (default all true) |
| `forge_check_every` | seconds, default `5`, min `3` (`MIN_CHECK_EVERY`) |
| `forge_max_minutes` | `0` = no limit (default) |
| `forge_sell_at` | sell at `>= N` items; `0` = `"Full"` only (default) |
| `forge_random_delay`, `forge_random_offset` | Idle Forge random tap switches (default false) |
| `forge_server` | `ForgeServers`: Asia, Korea, Japan, Europe, Global (default), Foundry; unknown reads as Global |
| `forge_request_day` | `"<server>\|<in-game date>"` written when all 4 daily Request cards show `"Complete"`; stored separately so settings saves never overwrite it |
| `language` (`system`/`en`/`vi`), `theme` (`system`/`light`/`dark`), `sound_enabled`, `check_updates` | UI |
| `last_update_check`, `update_tag`, `update_url` | update check |
| `game_packages` | newline-separated globs |
| `last_game_package` | last foreground game package (§3.1) |
| `risk_accepted_version` | current = `1` |
| `panel_x`, `panel_y` | panel position (device px) |
| `last_run`, `last_run_idle_forge`, `notif_asked` | main screen state (last-run text per tool) |
| `last_run_id_secret_shop`, `last_run_id_idle_forge` | last started run id per tool (§6.5) |
| `a11y_guide_tried`, `a11y_guide_unblocked` | Accessibility guide step marks (§6.4) |
| `debug_test_packages` | debug builds only (AVD smoke test) |

---

## 7. Files and diagnostics (app-private `filesDir`)

- **Diagnostics kept only near an error:** during a run nothing is written to disk. `AndroidDiagSink` holds a JPEG 85
  in-memory ring (`30` recent frames at `>= 500 ms` intervals + `30` tagged frames from `save()`, `16 MB` total).
  `save()` returns the future file path. On an error stop (`dumpRecent("error")`, skipped for `GAME_NOT_ON_TOP` /
  `GAME_NO_SIGNAL`), writes `diag/run_<yyyyMMdd_HHmmss>/NNNN_HHmmss_<tag>.jpg`. Normal runs leave no frames.
- `logs/run_<id>.log`: formatted lines in current language plus `(trace)` lines.
- `logs/history.csv`: UTF-8, shared by both tools, newest `500` rows, header:
  `started,minutes,refreshes,skystone_spent,gold_spent,covenant,mystic,friendship,stop_reason,unverified,tool,sold,upgrades,fevers,challenges,challenge_fails,missions,requests`
  (`stop_reason` = `StopReason.key`; empty `tool` = `secret_shop`; each row fills only its tool's counters). Older
  headers (10-column or without `requests`) read cleanly (missing columns = `0` in last-run text, `"-"` in History)
  and upgrade header on next append.
- Retention (`RunLogs.toDelete`): last `5` diag run folders (`DIAG_KEEP_RUNS`) and last `20` run logs (`LOG_KEEP_RUNS`,
  both tools combined). Share zips frames + full log + `history.csv` into `diag/share/` for `ACTION_SEND` or Downloads
  copy (§6.5). Delete diagnostics also removes legacy `look/`. Nothing is backed up or uploaded.

---

## 8. Testing

### 8.1 How to run

- `python scripts\run_suites.py --suites android` runs `gradlew :core:test :app:lintDebug` with the Android toolchain.
- `gradlew :core:test -Pbench` additionally runs `ShopReadTimingTest`.
- Toolchain, SDK ADB port (`5038`), AVD `arky_test` (`-port 5600`, `adb -s emulator-5600`), debug package
  `arkysuite.dev`, and `uiautomator dump` rule: see `AGENTS.md` section 4. Never use bare `adb`, never touch BlueStacks
  or other emulators except as `AGENTS.md` allows, never touch the owner's phone without permission.

### 8.2 `:core` tests (JVM, no device)

| Test class | Contract verified | Local fixtures? |
|---|---|---|
| `AssetsTest` | Every committed asset loads and matches `manifest.json` | No |
| `SyntheticParityTest` | `Resize`, `Gray`, `Ncc` parity against cv2 (`parity/synthetic.json`) | No |
| `StorageCountTest` | Idle Forge storage line reader vs cv2 / `forge.py` (`forge_synthetic.json`) | No |
| `FixtureParityTest`, `VisionFixtures` | 682 real frames match PC decisions with `Ncc.exact = true` and `false` (`NOISE_FLOOR` `0.60`); `wideRulesNeverWrong` (including `WIDE_KNOWN_READS` Skystone `18,946`) | Yes (skips if absent) |
| `NativeBsFramesTest` | Both tools across 11 BlueStacks resolutions (`4:3` to `21:9`) + shrunk tablet frames (`0.97`/`0.93`/`0.85`/`0.75`): geometry, `hudAlt`, exact Gold/Skystone, rows/popups, 80% tap boxes, forge lock & tap safety | Yes (skips if absent) |
| `GeometryTest` | Modes, synthetic bars, `toDevice`/`toBase` round trips, capture scale, LETTERBOX `hudAlt` row shift & non-WIDE Gold fallback | Partial |
| `LayoutSafetyTest` | Secret Shop `PANEL_SAFE_ZONE` misses all read/tap/swipe/connection regions; all tap boxes inside frame (`y >= 55`) | No |
| `ForgeLayoutSafetyTest` | Idle Forge no-tap safety & panel safe zone across PC and wide offsets; brute-force pre-lock `"Tap to close."` safety up to `21:9` (refused wider) | No |
| `TapJitterTest` | Pinned timing constants/defaults (`SPEC_SECRET_SHOP.md` §5); 10,000 seeded taps stay inside 80% box, delays/holds in range, swipe `x ± 25` | No |
| `OcrUnitTest`, `ModelTest` | OCR unit cases, refresh cap, `RunEstimate`, game package globs, stats | No |
| `ShopBotTest` (`FakeGame`) | Full Secret Shop loop, retries, all balance-proof outcomes, one-shot confirms, 0.80 popup check, connection errors, gate closing, `NOT_SENT`/`CANCELLED`, stops, touches, limits, panel hits | No |
| `IdleForgeBotTest` (`FakeForge`) | Full Idle Forge scenarios on PC and wide layouts, gate wait, stops, `NOT_SENT`/`CANCELLED`, panel rect, pre-lock popups, `Sell at = N` | No |
| `ForgeParityTest`, `ForgeDigitsParityTest` | Local `idle-forge/calib` frames parity against `forge.py` | Yes (skips if absent) |

### 8.3 AVD smoke test (debug build, SDK AVD only)

- Uses only `emulator-5600` (`AGENTS.md` section 4); debug build installs beside release as
  `io.github.maiduchung2004.arkysuite.dev` (`"Arkysuite dev"`, `src/debug/res`) — enable only one Accessibility service
  at a time.
- `DebugShopActivity` (`src/debug/`) displays fixture images pushed to `files/smoke/` (never committed), advances on
  scripted taps (`smoke/script.txt`), and logs touches in base coordinates; reports pseudo package
  `io.github.maiduchung2004.arkysuite.debug` (extra test packages allowed via `test_package` intent extra in debug).
- Verify: geometry, Gold/Skystone reads, taps inside boxes, one tap per confirm, balance-proof stop on wrong gold,
  `GAME_NOT_ON_TOP` on launcher switch, graceful Stop and Stop now. Never run `uiautomator dump` while `OverlayService`
  is up.

### 8.4 Real phone

- Per `AGENTS.md` section 2: always notify Đại ca and wait for explicit approval before installing APK, opening the
  app, or running any tool on a real phone.
