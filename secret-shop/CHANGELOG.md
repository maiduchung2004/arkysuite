# Changelog

## 2.2.0 — 2026-12-06

- **Secret Shop runs in Android emulators.** It now works with the Android version of the game in BlueStacks 5,
  MuMu Player 12, LDPlayer 9, NoxPlayer or MEmu, through ADB (Android Debug Bridge). Choose **Steam** or **Emulator** at the
  top of the *Game* box. The tool finds a running emulator by itself, shows its name and screen size, and lets you pick one
  when several are open. The emulator window can be covered or minimized while the tool runs.
- **Turn on ADB for me (BlueStacks).** When ADB is off in BlueStacks, the *Game* box says so and offers a button that turns
  it on: close BlueStacks when asked, open it again, then press **Find again**. A link explains how to turn ADB on by hand in
  each emulator.
- **Checks before an emulator run.** Before **Test scan** or **Start**, the tool checks that the emulator accepts taps, that
  Epic Seven is open in it, and that the screen is 16:9 landscape (1280 × 720 or 1920 × 1080). The log says which game the
  run uses, for example *Running on: BlueStacks (emulator-5554, 1920 × 1080)*.
- *Advanced* shows only the options of the chosen game: *Size* and *Restore the game when minimized* for Steam, *ADB
  address* for an emulator (leave it empty to let the tool find the emulator).

## 2.1.2 — 2026-12-06

- **Secret Shop tells you when it restores a minimized game.** With *Restore the game when minimized* on (the default),
  the log now gets a line each time the tool restores the game window, with a reminder not to minimize the game while
  the tool runs. Before, it restored the window without a word.
- **Clearer message when the Secret Shop screen is not found.** It now says what to do: open the Secret Shop in the
  game, close all popups, then press **Start** again.

## 2.1.1 — 2026-12-06

- **Secret Shop's stop hotkey is now Ctrl+Alt+End by default.** The old default, Ctrl+Alt+S, is the screenshot key of
  Zalo PC, so with Zalo open the hotkey did nothing. If you had kept the old default, it changes to the new one; a key you
  chose yourself stays.
- **The Stop button only shows a hotkey that works.** When another program holds the key, the button just says *Stop*
  and the log says why (Secret Shop and Auto Repeat Battle).
- **Fix: Auto Repeat Battle did not open when its stop key (F8) was taken by another program.** It now opens and says
  in the log that F8 cannot be used.

## 2.1.0 — 2026-12-06

- **Installer instead of a zip:** download `Arkysuite-Setup.exe` and run it. It installs Arkysuite for your Windows
  account only (no administrator rights), adds it to the Start menu (and the desktop if you like) and can be removed in
  *Settings → Apps*. A new version installs over the old one and keeps your settings.
- **One language for all of Arkysuite, English or Vietnamese:** Draft Helper and the shared window now also speak
  Vietnamese. Arkysuite starts in the language of Windows; change it in a tool's *Advanced* section or by clicking the
  version number under Arky, and every tool follows.
- **Simpler window, one fixed size for every tool** (Arkysuite is 1280 × 720, 16:9, so switching tools never resizes
  it). Sound, pin, small bar and theme are four icons at the top right. *Items to buy* has the maximum number of buys
  next to each item (empty = no limit) and no gold prices. *Max Skystone* became **Refresh limit**, which shows the
  Skystone it costs (an old Skystone limit is turned into refreshes: 100 -> 33). Settings you rarely change (game size,
  restore when minimized, tap delay and offset, diagnostic images, stop hotkey, language) are under *Advanced*. Two
  large buttons at the bottom: *Test scan* / *Start*, and *Pause* / *Stop* while running. The small bar has play /
  pause icons and a clearer icon for opening the window again.
- **New versions:** Arky (bottom left) tells you when a new Arkysuite version is out. Arkysuite asks GitHub at most once
  a day; click the version number under Arky to turn this off.
- **New colours** in the dark and light themes, shared by all tools of Arkysuite: night purple with gold for *Start*, the
  progress bar and the open tab. *Pause* is now a plain button. Arky sits below the list of tools.

## 2.0.0 — 2026-12-04

- **The Vietnamese window is ~80 px narrower** (it was ~100 px wider than the English one): slimmer padding in the row of
  four buttons and a shorter note next to *Resource limits*.
- **Fix: a lost connection right after pressing Refresh or Buy stopped the run** with "Clicked Refresh but the
  confirmation popup did not appear": the game showed its server spinner and then the connection-error band instead
  of the popup. The tool now waits (up to 60 s), taps *Tap to retry* when it appears, and once the shop is back
  presses Refresh / Buy again (nothing was confirmed yet, so nothing is spent twice).
- **Fix: a lost connection was not got past.** When the game loses its connection it first counts down 3-2-1 and
  retries by itself (taps are ignored), then shows *Tap to retry*. The tool tapped once during the count-down and did
  not recognise the *Tap to retry* band, so it never tapped again and stopped with "lost its connection". The band is
  now recognised in both forms and tapped again (every 3 s) until the game reconnects.
- **Shorter Resource limits card:** *Max run time*, *Max gold*, *Skystone reserve* and *Gold reserve* were removed; the
  five remaining fields are in one column, right-aligned. The **Test scan / Start / Pause / Stop** buttons share the
  full width of the left column (no empty space on the right). The window is ~110 px narrower.
- **Fix: the run time could briefly jump backwards (or, rarely, the window stop updating for a moment) when Resume was
  pressed.** The bot and the window read and changed the paused time at the same moment; they now take turns.
- **settings.json is saved safely.** It is written to a temporary file first and then swapped in, so a crash or a full
  disk while saving no longer leaves a half-written file (which reset every setting). A hand-edited value of the wrong
  type (e.g. a limit written as "100" in quotes, a window position with one number) is now ignored and that setting
  uses its default; before, the tool did not open.
- **Fix: runs missing from the history.** If history.csv had been saved again by Excel (ANSI instead of UTF-8), no
  run could be added to it any more; if it was open in Excel, that run was lost. An ANSI file is now converted to
  UTF-8 (whole file rewritten through a temporary file), and while the file is open in another program the run is
  kept in history_pending.csv (shown in the History tab) and copied into history.csv after the next run.
- The **Find** button is disabled while a run is in progress: finding the window again could switch the bot to
  another Epic Seven window or lose the window it is controlling.
- **Fix: Stop could still spend 3 Skystone on one more refresh.** Pressing Stop while the tool was re-reading Skystone
  or while the refresh popup was opening still went on to Confirm. The tool now checks again just before pressing
  Refresh and just before Confirm; if Stop was pressed it presses Cancel on the popup instead.
- **Fix: a purchase or refresh that was already confirmed was missing from the totals when the run was stopped while
  the tool waited for the server.** It is now counted (Skystone / gold spent, item bought, history) and the log says so.
- **Fix: false "Gold / Skystone is lower than expected" stop.** When the number could not be read before a purchase or
  refresh, the first steady number afterwards (which can still be the old number while the game counts down) was used
  as the expected amount, so the next correct reading looked like an unexpected deduction. Such a number is no longer
  used as the expected amount.
- Closing the tool during a run now waits up to 87 s (was 30 s) for the current purchase / refresh to finish, so a
  slow server or a connection error no longer cuts the run off before it is written to the history.
- **Random tap offset covers 80% of each button.** Each click now lands at a random point, evenly spread, in a box
  around the button's real centre that is 80% of its width and height (measured edges of the row Buy buttons, Refresh,
  the Refresh Confirm and the Buy / Cancel buttons of the purchase popup). Before, it moved at most ±25 / ±40 px
  sideways and ±10 px up or down around a fixed point that was not the centre of the Buy buttons. A click is never
  placed on the title bar above the list.
- The limit fields accept only what they can use: digits and thousands separators (gold fields also one K / M / B
  at the end). Letters and other characters can no longer be typed or pasted in.
- **Narrower main window.** Buttons are only as wide as their text (they had a fixed minimum width that stretched the
  left column), and shorter option labels: *Random tap delay / offset* (no "recommended"), *Sound when done*,
  *Compact tracker while running*, *Save diagnostic images*.
- The compact tracker now has a minimize button and a taskbar entry (it was a tool window with only a close button).
- **Fix: dark specks at the corners of every rounded button, field, card and switch.** The rounded images were drawn
  over transparent black and the half-transparent edge pixels kept that black (a blue button corner came out
  132,153,181 instead of ~134,180,239). The edges now blend cleanly into the background in both themes.
- The **?** and **i** buttons next to *Limits* and *Options* are now one small ⓘ icon: muted grey, accent colour and a
  hand cursor on hover, click to read the explanation (same as before).
- The version number is no longer shown in the window title or the header (still in `--selftest` and bug reports).
- **Fix: `run.bat` could not set up Python on a first run.** The "(first run only)" text inside the setup block closed
  the block early, so cmd stopped with a syntax error whenever `.venv` was missing.
- **Fix: false "The purchase popup is not Mystic Medals" while the popup was still fading in.** The tool checked the
  item on the first frame where the popup was recognised; that frame can still be half-transparent over the list
  (match 0.76, real popup 0.89). A popup that does not match is now checked again on newer frames for up to 1 s; a
  popup of another item is still cancelled as before.
- No more 2 s pause after buying two items in one scan: the icon of the first item is still fading to grey when the
  second purchase starts, so all rows bought in the same scan are now ignored when checking the list is back to normal.
- **No more 2 s pauses after buying when a light ray crosses the shop background.** After a purchase the tool compared
  the whole icon column with the frame before buying; the moving light rays of the shop background change the gaps
  between icons, so it thought the list was covered and waited the full 2 s (16 times in a 333-refresh run). It now
  compares each item icon only (light rays: difference <= 4, a covered or different icon: >= 37).
- The second number reader no longer reads the white "+" on the Skystone icon as a "1" ("19,844" was read as
  "119,844" in a 1024 px window; the two readers disagreed, so the number was just treated as unread). Real 1024 px
  screenshots were added to its digit images; on 2,168 saved readings, 2,127 are now read (was 2,120), none differently.
- **Refreshed interface**: each settings group sits in a rounded card (like the stat cards); the options are toggle
  switches and the items to buy are rounded check boxes; rounded buttons with hover / pressed states (Start blue,
  Pause amber, Stop red while running); rounded input and drop-down fields (focused field outlined in the accent colour,
  invalid field in red); slim scroll bars without arrows; underlined tabs; the run status is a coloured pill. Drawn at
  start-up for the current theme and screen scaling, no extra files or libraries. New screenshots in the README.
  Toggle switches slide when switched (about 70 ms). Opening the tool takes ~0.4 s and switching the theme ~0.1 s
  (each rounded image is pre-stretched so Tk draws it in one piece instead of tiling thousands of small pieces).
- The History table shows the full start date and time (`2026-11-17 02:28`).
- Shorter labels in both languages so the window is narrower (Vietnamese minimum width 1104 -> ~985 px): *Test scan*,
  *Restore the game when minimized*, *Max Skystone*, *Max gold*, *Max Covenant / Mystic / Friendship buys*,
  *Skystone / Gold reserve* (the ? button explains each limit).
- Random tap offset is wider: up to ±25 px horizontally / ±10 px vertically on the item Buy buttons and ±40 px
  horizontally on Refresh / Confirm / the purchase popup (was ±10 / ±5), measured to stay inside every button. Random
  tap delay is now 0.1–0.2 s before each click (was 0.1–0.3 s) and the click is held 0.1–0.2 s (was 0.09–0.16 s).
- The *Skystone spent* card shows only the amount spent (e.g. "414") when the window is too narrow for
  "414 / 1,000".
- **Windows OCR is no longer used.** Gold / Skystone are now cross-checked by a second reader of the tool's own that
  matches whole-digit images (no thresholding, so it is not fooled the way the per-digit reader is). Measured on 1,972
  readings from 901 to 1280 px windows: the new reader read all of them correctly; the two readers together read
  1,937 (Windows OCR pairing: about 1,780) and never a wrong number. Windows OCR returned nothing, read part of a
  number (56 wrong readings) and sometimes hung. No OCR language pack is needed any more; each reading takes ~1 ms
  instead of 20-50 ms.
- **Pause / Resume**: a Pause button (and ⏸ on the compact tracker) stops at the next safe point, never in the middle
  of a purchase; Resume checks the shop screen and re-reads gold / Skystone. Paused time does not count towards the
  run-time limit.
- Keeps the PC from sleeping / turning off the screen while a run is in progress.
- Refuses to start when more than one Epic Seven window is open (the status line turns red).
- History tab: lifetime totals (runs, refreshes, Skystone, gold, items) and the average Skystone per Covenant /
  Mystic / Friendship purchase.
- **Fix: "Could not verify the refresh" although the refresh worked.** The tool recognised the new list by the average
  change of the whole icon and price columns; two consecutive lists with many similar rows (heroes at 29,000…) changed
  by less than the threshold, so the tool waited 12 s and stopped. It now compares each row's item icon (different
  lists: at least 37, same list: at most 1). Checked on 175 real refreshes: all recognised.
- **Fix: false "Could not verify the refresh" at small window sizes.** Windows OCR sometimes returns nothing for a
  clearly visible number (Skystone "24,414" in a 960 px window), so the two readers never agreed. When Windows OCR
  returns nothing, the tool now retries with other image preparations; the first number it reads must still match
  the digit-template reader, so a misread is still vetoed. Reference frames: 83/86 read (was 82), 0 wrong.
- **Fix: false "Could not verify the purchase" although the purchase worked.** Windows OCR returned nothing for gold
  "170,080,100" for 10 s with every image preparation. When confirming a purchase or refresh, a number is now also
  accepted when Windows OCR returns nothing and the digit-template reader is certain and reads exactly the expected
  amount. It is never used to report a wrong deduction, and a different number from Windows OCR still vetoes it.
- **Fix: false "Could not verify the purchase" when Windows OCR reads only part of a number** ("141" of
  "141,930,375", "274" of "21,274"; 28 of 509 readings). Such a partial read now counts as "not read" and the next
  image preparation is tried; a longer or different number from Windows OCR still vetoes the reading.
- **The game losing its connection no longer stops the run.** When the game waits for the server (dimmed screen with
  a spinner) the tool keeps waiting (up to 60 s instead of 12 s). When the game shows "There was a connection error.
  Please try to connect again." the tool taps the message so the game reconnects, then confirms the result as usual. It
  never clicks Refresh / Buy again; if no result comes back it stops with a clear "lost its connection" message.
- Only one copy of the tool can run (two copies would both click the same game); opening it again brings the running
  one to the front.
- The status line and the compact tracker show *Waiting: the game is minimized / off-screen / too small* instead of
  *Running* while the tool waits for the game window.
- The log no longer jumps to the end while you are reading older lines.
- Invalid limit fields are outlined in red (the error message is still shown).
- The compact tracker reopens where you last moved it; it shows the elapsed time instead of the time left.
- On first start (no runs yet) the log shows the three steps to get started.
- Stat cards, item list and History headings aligned (numbers next to their icons, item names in one column,
  column titles aligned like their numbers).
- New game window sizes 960×540 and 1024×576 (measured live: numbers read on 40/40 frames, as at 1280×720); the
  tool now only enlarges the game window automatically when it is narrower than 960 px.
- A summary line at the end of each run (refreshes, Skystone, gold, items bought, time).
- **Diagnostics**: the 15 seconds before an error are always saved as screenshots (`logs/diag/`, one every 0.5 s); the
  optional *Save diagnostic images* also saves frames around every purchase and refresh, keeping the newest 300 per run
  (older ones are deleted, error frames never are; last 5 runs kept). **Create bug report** (History tab) runs the
  self-test and zips settings, history, recent logs, the error frames and the newest 60 diagnostic images (~5-8 MB).

## 1.0.0 — 2026-11-14

First public release.

### New interface
- Two columns: settings on the left (Game window / Items / Limits / Options), the current run on the right: status,
  5 stat cards (time, Skystone spent / limit, Covenant, Mystic, Friendship), a progress bar,
  "Refresh n / total · s each · ~… left", a **Log** tab (coloured: buy / warning / error / done) and a **History** tab
  (reads `logs/history.csv`, select a row to see why it stopped, **Open data folder** button).
- Resource icons on the stat cards, the item checkboxes, the "Now" line and the compact tracker.
- A ☾ / ☀ button switches the theme; light and dark share one look, with a highlighted **Start** button.
- **Compact tracker** while running (optional, on by default): always on top, with Stop and expand buttons.
- **Sound** when a run ends (optional; a different sound when it stops on an error).
- **Custom stop hotkey**: click the box and press the keys (needs Ctrl / Alt, or F1-F24 / Scroll Lock).
- **Random tap delay** (0.10-0.30 s wait before each click, 0.09-0.16 s hold) and **Random tap offset** (at most
  ±10 / ±5 px on the base frame, always inside the button): off by default, labelled "recommended"; the **i** button
  next to *Options* explains both (including that they do not protect the account).
- Estimated time left, from whichever limit will be reached first (refresh count or run time).
- Limits in 2 columns; Max refreshes ↔ Max Skystone to spend: filling one locks the other and shows the matching
  number; gold fields accept K / M / B and are shown in short form (2500000 → 2.5M); a **?** button explains every limit.

### More reliable runs
- **Fix: with Covenant Bookmarks and Friendship Points in the same list, only Covenant was bought.** The frame right
  after a purchase could catch the other item's Buy button while it was dimmed / covered, and the item was treated as
  sold. After each purchase the tool now waits for the other rows to look as they did before the purchase (up to 2 s),
  and a target item that looks sold (but was not just bought by the tool) is re-checked on newer frames for 0.5 s
  before it is skipped. Each wait is written to `logs/run_*.log` ("(trace)" lines). Measured live: the list takes about
  1 s to return to normal after a purchase.
- **Fix: false "Could not verify the refresh" when the server is slow.** The new list appears first, then Skystone
  changes and counts down (24,447 → 24,446 → 24,445 → 24,444), sometimes pausing on an intermediate number for a few
  frames. A number between the old and the expected value now counts as still updating: the tool keeps waiting
  (up to 12 s) and still stops at once if more than expected was deducted.
- **Your mouse over the game window**: while it moves, the tool pauses; it continues once the mouse is still for 1 s or
  leaves the game, and stops after 10 s of continuous movement. After such a pause the screen is checked again right
  before clicking (the purchase popup must still show the right item): if it changed, the tool stops instead of clicking.
- **Start / Test scan** resize the game window to 16:9 at the chosen size; on small screens (1366×768, …) the largest
  16:9 size that fits is used; if resizing fails but the image is still large enough, the run continues with a warning.
  With "Restore the game window when minimized" off, a minimized game is left minimized.
- **Administrator rights**: if the game runs as administrator and the tool does not, the tool offers to reopen itself
  as administrator; clicks blocked by Windows give a clear error.
- Pressing Stop while the tool waits for the game window (minimized / off-screen) is now a normal stop, not an error.
- Purchase popup is checked to be the target item before confirming; Confirm on the refresh popup is pressed only once
  (waits up to 12 s, then stops), so a slow server cannot cause a double refresh.
- Gold / Skystone are read by two independent readers (digit templates and Windows OCR) and only trusted when they
  agree; the shop's moving background (light rays, animated NPC) is ignored when detecting motion.

### Data
- `settings.json`, `logs/` and `selftest.txt` live in `%LOCALAPPDATA%\E7SecretShop`, so extracting a new version or
  rebuilding never loses settings or history. Data from earlier builds (next to the program) is copied once
  (never deleted or overwritten).
- Settings are saved when you press Start and when you close the tool.

### Other
- Packaged as `E7SecretShop.exe` (`build_exe.bat`, `E7SecretShop.spec`, `requirements-build.txt`); the download zip
  includes an English and a Vietnamese guide (`README.md`, `README.vi.md`) and the licence.
- `E7SecretShop.exe --selftest` writes `selftest.txt` (version, templates, OCR, administrator rights, game window) for
  bug reports.
- **Keep game on top**; unticking it or closing the tool restores the game window's previous state.
- Buys **Friendship Points** (18,000 gold) as well as Covenant Bookmarks and Mystic Medals, each with its own purchase
  limit; English / Vietnamese interface, chosen from the Windows language on first start.
- Windows without the English OCR pack uses the OCR pack of the Windows language; with none, the tool warns and explains
  how to install it.
- Version number in the title bar and in `logs/run_*.log`.
- Offline tests: `tests/run_tests.py` runs check_vision + 18 test groups (purchases and refreshes on real screenshots,
  several items on one screen, waiting for results, mouse pause, random taps, administrator rights, data folder,
  time estimate, hotkey, interface, OCR fallback, …).
- MIT licence (`LICENSE`, © 2026 maiduchung2004).
