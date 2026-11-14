# Changelog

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
