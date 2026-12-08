# Changelog

## [2.4.0](https://github.com/maiduchung2004/arkysuite/releases/tag/v2.4.0) - 2026-12-08

### Changed

- **Secret Shop is much faster in Android emulators:** about 5 to 6 seconds per refresh in LDPlayer 9, MuMu Player and MEmu
  (LDPlayer 9 took about 19 seconds before). The log names the capture and tap methods it uses.
- **Secret Shop keeps its data in `%LOCALAPPDATA%\Arkysuite\secret-shop`,** next to the other tools. The first start of
  this version moves your settings and history from `%LOCALAPPDATA%\E7SecretShop` and says so in the log.
- **Stop during a refresh no longer spends Skystone.** If you press **Stop** while the tool waits to confirm a refresh, it
  presses *Cancel* in the game.
- **The corner buttons show whether they are on.** A toggle that is on is filled; one that is off has a slashed grey icon.
  Tooltips say what a click does, for example *Stop keeping the game window on top*.
- **Numbers look the same in both languages,** for example 35,382 and 4.2%.

### Added

- **Gear Check, a new tool.** Enter an item's level, rarity, enhancement, main stat and substats to see the Equipment
  Score the game shows for it, its score after reforge, and the chance that enhancing it further reaches your target score.
- **Speed tab in Draft Helper.** Enter your speed and up to five enemy speeds to see your chance of moving first and the
  speed that always moves first, or pick two heroes to see which one usually starts with more combat readiness in real
  World Arena matches.
- **Summon Planner in Secret Shop.** It estimates how many refreshes, how much Skystone and how much gold a summon goal
  takes. It only calculates and never clicks.
- **Delete runs from Secret Shop's History,** one by one or all at once, with **Undo** (or Ctrl+Z).
- **Report a problem and Send feedback buttons** in every tool, and in the menu under Arky. *Report a problem* first shows
  the technical details it adds, with personal data removed; both open a form in your browser, and nothing is sent until
  you send it. When a tool stops because of an error, the Arkysuite window shows **Report this problem** next to **Start**.
  In Secret Shop's *History* tab, *Create bug report* became **Report a problem**.

### Fixed

- **Secret Shop reads the shop in MEmu,** where gold and Skystone showed *?*, and lists a MuMu Player 6 device once.

## [2.3.0](https://github.com/maiduchung2004/arkysuite/releases/tag/v2.3.0) - 2026-12-07

### Changed

- **The language is set in one place.** Inside Arkysuite, the tools no longer have their own *Language* row: click the
  version number under Arky, then *Language*, and all tools follow.
- **Secret Shop no longer freezes while it looks for an emulator.** The *Game* box says *Looking for an emulator…* at
  once; *Test scan* and *Start* wait until the search ends.
- **Shorter status lines in Secret Shop's *Game* box,** for example *Game not found* instead of *"Epic Seven" window NOT
  found*.
- **Faster and smoother.** The tools open faster, the Arkysuite window no longer shrinks and grows back when a tool
  opens, Auto Repeat Battle's **Stop** reacts sooner, and Draft Helper's window no longer waits while it reads the game
  screen.

### Added

- **Check for updates.** Click the version number under Arky, then *Check for updates* to find out at once whether a
  new version is out. It works even when *Tell me when a new version is out* is off.
- **GitHub and Support buttons.** Two new buttons at the top right of every tool: GitHub opens Arkysuite's page on
  GitHub, and Support lists the ways to support Arkysuite, which are coming soon.

## [2.2.0](https://github.com/maiduchung2004/arkysuite/releases/tag/v2.2.0) - 2026-12-06

### Added

- **Secret Shop runs in Android emulators.** It now works with the Android version of the game in BlueStacks 5,
  MuMu Player 12, LDPlayer 9, NoxPlayer or MEmu, through ADB (Android Debug Bridge). Choose **Steam** or **Emulator** at the
  top of the *Game* box. The tool finds a running emulator by itself, shows its name and screen size, and lets you pick one
  when several are open. The emulator window can be covered or minimized while the tool runs. *Advanced* shows only
  the options of the chosen game: *Size* and *Restore the game when minimized* for Steam, *ADB address* for an emulator
  (leave it empty to let the tool find the emulator).
- **Turn on ADB for me (BlueStacks).** When ADB is off in BlueStacks, the *Game* box says so and offers a button that turns
  it on: close BlueStacks when asked, open it again, then press **Find again**. A link explains how to turn ADB on by hand in
  each emulator.
- **Checks before an emulator run.** Before **Test scan** or **Start**, the tool checks that the emulator accepts taps, that
  Epic Seven is open in it, and that the screen is 16:9 landscape (1280 × 720 or 1920 × 1080). The log says which game the
  run uses, for example *Running on: BlueStacks (emulator-5554, 1920 × 1080)*.

## [2.1.2](https://github.com/maiduchung2004/arkysuite/releases/tag/v2.1.2) - 2026-12-06

### Changed

- **Secret Shop tells you when it restores a minimized game.** With *Restore the game when minimized* on (the default),
  the log now gets a line each time the tool restores the game window, with a reminder not to minimize the game while
  the tool runs. Before, it restored the window without a word.
- **Clearer message when the Secret Shop screen is not found.** It now says what to do: open the Secret Shop in the
  game, close all popups, then press **Start** again.

## [2.1.1](https://github.com/maiduchung2004/arkysuite/releases/tag/v2.1.1) - 2026-12-06

### Changed

- **Secret Shop's stop hotkey is now Ctrl+Alt+End by default.** The old default, Ctrl+Alt+S, is often taken by other
  programs, and then the hotkey did nothing. If you had kept the old default, it changes to the new one; a key you chose
  yourself stays.
- **The Stop button only shows a hotkey that works.** When another program holds the key, the button just says *Stop*
  and the log says why (Secret Shop and Auto Repeat Battle).

### Fixed

- **Auto Repeat Battle opens when its stop key (F8) is taken by another program.** Before, it did not open; now it says
  in the log that F8 cannot be used.

## [2.1.0](https://github.com/maiduchung2004/arkysuite/releases/tag/v2.1.0) - 2026-12-06

### Changed

- **Installer instead of a zip:** download `Arkysuite-Setup.exe` and run it. It installs Arkysuite for your Windows
  account only (no administrator rights), adds it to the Start menu (and the desktop if you like) and can be removed in
  *Settings → Apps*. A new version installs over the old one and keeps your settings.
- **One language for all of Arkysuite, English or Vietnamese:** Draft Helper and the shared window are now also
  available in Vietnamese. Arkysuite starts in the language of Windows; change it in a tool's *Advanced* section or by clicking the
  version number under Arky, and every tool follows.
- **Simpler window, one fixed size for every tool** (Arkysuite is 1280 × 720, 16:9, so switching tools never resizes
  it). Sound, pin, small bar and theme are four icons at the top right. *Items to buy* has the maximum number of buys
  next to each item (empty = no limit) and no gold prices. Settings you rarely change (game size, restore when
  minimized, tap delay and offset, diagnostic images, stop hotkey, language) are under *Advanced*. Two large buttons at
  the bottom: *Test scan* / *Start*, and *Pause* / *Stop* while running. The small bar has play / pause icons and a
  clearer icon for opening the window again.
- **Secret Shop's *Max Skystone* became *Refresh limit*,** which shows the Skystone it costs. An old Skystone limit is
  turned into refreshes (100 → 33).
- **New colours** in the dark and light themes, shared by all tools of Arkysuite: night purple with gold for *Start*, the
  progress bar and the open tab. *Pause* is now a plain button. Arky sits below the list of tools.

### Added

- **New versions:** Arky (bottom left) tells you when a new Arkysuite version is out. Arkysuite asks GitHub at most once
  a day; click the version number under Arky to turn this off.

## [2.0.0](https://github.com/maiduchung2004/arkysuite/releases/tag/v2.0.0) - 2026-12-04

_E7 Secret Shop becomes Arkysuite: three tools in one window, started from `Arkysuite.exe` in `Arkysuite.zip`. Settings
from E7 Secret Shop 1.0.0 are kept._

### Changed

- **Refreshed Secret Shop window.** Each group of settings sits in a rounded card, with toggle switches, rounded check
  boxes, buttons and fields; the run status is a coloured pill and an ⓘ icon explains *Limits* and *Options*. Labels are
  shorter in both languages, so the window is narrower. Limit fields accept only digits and thousands separators (gold
  also K / M / B) and an invalid field is outlined in red. The compact tracker has a minimize button and a taskbar entry,
  reopens where you left it and shows the elapsed time.
- **Random taps spread over the whole button.** With *Random tap offset* on, each click lands at a random point in the
  middle 80% of the button. *Random tap delay* waits 0.1–0.2 s before each click and holds it 0.1–0.2 s.
- **Closing Secret Shop during a run waits up to 87 s** for the current purchase or refresh to finish, so the run still
  reaches the history.

### Added

- **Two new tools.** *Auto Repeat Battle* plays one stage again and again. *Draft Helper* reads a World Arena draft
  from the screen and suggests pre-bans, picks and the final ban; it never clicks.
- **Pause / Resume in Secret Shop** (also ⏸ on the compact tracker). The tool pauses at the next safe point, never in
  the middle of a purchase; Resume checks the shop screen and reads gold and Skystone again.
- **Lost connections no longer stop the run.** The tool waits for the server (up to 60 s), taps *Tap to retry* until the
  game reconnects, then carries on. Nothing is paid twice.
- **Diagnostics and bug reports.** The 15 seconds before an error are always saved as screenshots; *Save diagnostic
  images* also keeps frames around each purchase and refresh. **Create bug report** (History tab) zips settings,
  history, recent logs and images.
- **More history:** lifetime totals, the average Skystone per Covenant / Mystic / Friendship purchase and the full start
  date and time in the History tab, and a summary line in the log at the end of each run.
- **Safety checks:** the PC does not sleep during a run; only one copy of the tool can run; it refuses to start when more
  than one Epic Seven window is open; while it waits for the game, the status says *Waiting: the game is minimized /
  off-screen / too small*.
- **Game window sizes 960 × 540 and 1024 × 576.** The tool now enlarges the game window only when it is narrower than
  960 px.

### Removed

- **Windows OCR.** Gold and Skystone are now cross-checked by a second number reader of the tool's own, which is faster,
  never hangs and needs no OCR language pack.
- **Four limits:** *Max run time*, *Max gold*, *Skystone reserve* and *Gold reserve*. The five remaining fields are in
  one column.

### Fixed

- **Stopping is safer.** Stop no longer spends 3 Skystone on one more refresh: the tool checks again just before Refresh
  and Confirm, and presses Cancel on the popup if Stop was pressed. A purchase or refresh already confirmed when you
  stop is now counted.
- **Fewer false stops:** *Gold / Skystone is lower than expected* after a number that could not be read, *Could not
  verify the refresh* when two lists had many similar rows, and *The purchase popup is not Mystic Medals* while the popup
  was still fading in.
- **No more 2 s pauses after a purchase** when two items were bought in one scan or a light ray crossed the shop
  background.
- **Data is saved safely.** Runs no longer go missing when Excel had saved `history.csv` in ANSI or held it open (the run
  waits in `history_pending.csv`). `settings.json` survives a crash while saving, and a hand-edited value of the wrong
  type no longer stops the tool from opening.
- **Find is disabled during a run,** because finding the window again could switch the tool to another Epic Seven
  window.

## [1.0.0](https://github.com/maiduchung2004/arkysuite/releases/tag/v1.0.0) - 2026-11-14

_First public release, as E7 Secret Shop._

### Added

- **Refreshes the Secret Shop and buys Covenant Bookmarks, Mystic Medals and Friendship Points** within your limits:
  Skystone and gold to spend or keep, purchases per item, refreshes and run time.
- **Runs in the background.** Your mouse and keyboard stay free and the game window may be covered; the tool pauses
  while you move the mouse over the game.
- **Checks every step:** the item in the purchase popup, the exact gold and Skystone taken and that the list really
  refreshed. Confirm on a refresh is pressed only once, and anything unexpected stops the run with a screenshot.
- **Sets the game window to 16:9** at the chosen size, or the largest that fits on a small screen.
- **Live progress** with stat cards, a time estimate, a log and the run history; an optional compact tracker that stays
  on top, a sound when a run ends, a custom stop hotkey, optional random tap delay and offset, light and dark themes,
  English and Vietnamese.
- **Settings and history in `%LOCALAPPDATA%\E7SecretShop`,** so a new version never loses them.
