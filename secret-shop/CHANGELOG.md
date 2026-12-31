# Changelog

## [1.11.1](https://github.com/maiduchung2004/arkysuite/releases/tag/v1.11.1) - 2026-12-31

### Changed

- **Auto Arena (PC): *Buy flags* pays with Friendship Points first.** The option *Buy flags with Skystone* is now *Buy flags*. It uses the daily Friendship Points offer (100 for 5 flags) while the game has it selected, then Skystone (30 for 5 flags), and *Max flags* counts both.
- **PC: the one-tool-at-a-time rule now also covers tools opened outside Arkysuite.** Starting a second tool there shows a message instead of sending taps beside the first one. A short gap when two tools were started almost together is closed too.
- **Auto Arena (PC): *Refresh with Gold* shows *from 5,000 Gold*,** because the price rises with each refresh in a row and returns to 5,000 after a battle.

### Fixed

- **Auto Arena (PC): flag purchases could spend the wrong currency.** The tool expected Skystone even when the game had Friendship Points selected, spent them and then stopped. It now checks the selected currency before it taps *Buy*, and does not buy when that is unclear.
- **Auto Arena (PC): purchase taps the game ignored.** *Buy* for flags and *Confirm* for a Gold refresh now wait until the popup has opened.
- **Auto Arena (PC): the opponent filter was skipped on new lists.** Pick and Avoid now also apply to the lists that appear after a battle or a refresh.
- **Auto Arena (PC): *Refresh with Gold* could compare the price with an old Gold balance or count a refresh wrongly.** It now reads the balance and price for each refresh and counts it only once the opponents have changed.
- **Auto Arena (PC): the window was smaller than the other tools when Windows display scaling is above 100%.** It now follows the scaling like the rest of Arkysuite.
- **Auto Arena (PC): needless free refreshes.** The yellow flash while a list changes is no longer read as lost opponents, and the status line now says when the tool waits for the free refresh.
- **Stop now also holds back a tap that was about to go out.** On PC, Auto Repeat Battle no longer buys Energy with Leif, and Secret Shop no longer confirms a refresh, once Stop has been pressed. In Artena's Idle Forge (PC and Android) the second Stop does the same.
- **Secret Shop (PC and Android): the popup is checked again right before *Confirm*.** While the purchase or refresh popup is covered, the tool waits instead of tapping. If the purchase popup shows another item, it cancels and stops.
- **Secret Shop (PC, emulators): a scroll the game ignored could end the run with an error.** The tool now looks at the list again and scrolls once more.

## [1.11.0](https://github.com/maiduchung2004/arkysuite/releases/tag/v1.11.0) - 2026-12-30

### Added

- **Auto Arena (PC):** runs NPC and Players modes on Steam / STOVE and BlueStacks 5, with 3 opponent slots, Quick Battle fallback to normal battles, optional flag purchases with Skystone, rank-up and promotion reward handling, opponent hero filter (Pick or Avoid up to 4 heroes with match count and Keep win streak), and optional Gold or cooldown refresh.
- **Gear Check (PC): Speed Chase mode and icon pickers.** Adds a Speed Chase switch (on by default) in Single and Bulk 4×4 modes with +3/+6 advice and low-roll warnings, a framed read-only main-stat box, official slot icons, a two-column set picker, and Bulk 4×4 summary and best-item highlights.
- **Dynamic VietQR Donate dialog and contributor leaderboard (PC, Android and iPhone).** Adds preset and custom VND amounts with live thousands formatting, animated QR emotes, a 5-minute countdown with automatic confirmation, saved nickname and email, and links to the public contributor leaderboard.
- **Report any past run from History or the report form (PC, Android and iPhone).** Lets you report any run directly from History or pick a run from a compact selector in *Report a problem*, with saved email and nickname.
- **PC: History actions and automatic log pruning across all automation tools.** Auto Repeat Battle, Artena's Idle Forge, Auto Labyrinth and Auto Arena now support Delete, Delete all (with confirmation) and Undo (Ctrl+Z), and automatically keep the newest logs and screenshots.
- **Auto Repeat Battle (PC, Android and iPhone): Stamina estimate beside Max Leifs.** Shows the matching Stamina total with an Energy icon (1 Leif = 80), and formats large estimates across tools in M/B with full values in tooltips.
- **Android and iPhone: Auto Arena and Gear Check listed as Work in progress in the tool menu.** Adds a new **Gear** group for Gear Check, places Auto Arena in **Battle**, and sorts the **Battle** group alphabetically.

### Changed

- **Draft Helper (PC): redesigned Draft, My record and Data tabs.** Replaces the first-pick menu with a segmented bar and ghost Clear button, adds a fixed bottom *Match summary / Quick tips* card, widens suggestion and *Before the battle* row spacing, refreshes *My record* and *Data*, and publishes daily match data automatically.
- **Secret Shop (PC): redesigned Summon Planner tab.** Adds item icons, a ghost Clear button, framed summary and resource panes with a Skystone progress bar, and aligns the cards flush with the Log and History tabs.
- **PC: faster tool switching, lower idle memory and smoother theme cross-fade.** Keeps at most two tools warm in memory, caches UI skin graphics on disk, uses a smooth fade overlay when switching themes, aligns controls at 26 px with unified dropdowns across PC/Android/iOS, adds progress bars to Auto Arena and Auto Labyrinth, and updates Steam labels to **Steam / STOVE**.
- **PC: unified Steam administrator prompt and safer defaults.** All five Steam automation tools prompt once to relaunch Arkysuite as administrator when Epic Seven runs elevated, and *Restore game when minimized or covered* now defaults to off.
- **Auto Repeat Battle (PC, Android and iPhone): tighter Story stage-change and chapter-end detection** to avoid premature stops between similar stage titles.
- **Android: flicker-free language switching, rapid theme-toggle guard, and compact Secret Shop panel layout** placing Stop on the bottom row so Skystone counts do not clip.
- **iPhone: louder completion and error alerts** with normalized audio and unified dropdown and corner styling matching Android.

### Removed

- **Draft Helper (PC): removed the standalone Speed tab.** Turn-order comparisons remain available in *Before the battle* on the Draft tab.

### Fixed

- **Secret Shop (PC, Android and iPhone): guard against stale frames and brief connection flashes** by rejecting buffered frames, waiting 1.25 s for list scroll bounce-back, and confirming connection warnings for 150 ms.
- **Gear Check (PC): improved Enhance Equipment reading on Steam / STOVE and BlueStacks 5** down to 960×540, using native BlueStacks capture (`capture_native()`), cleaner `+N` badge isolation, grey roll-count reading, and Rare/Epic title color priority.
- **PC: History table columns no longer drag past the right border, and right-click menus only open on a run row.**
- **PC (BlueStacks): tolerate brief black frames during scene transitions** before dropping PrintWindow capture.

## [1.10.3](https://github.com/maiduchung2004/arkysuite/releases/tag/v1.10.3) - 2026-12-27

### Changed

- **Gear Check (PC): redesigned layout with roll quality bars and beginner guidance.** Single-item mode places the Item and Target cards (with **Early 78**, **Mid 85** and **Late 92** presets and a **Speed** target) on the left, and three summary tiles, a **Quick verdict** card, per-substat Min–Max quality bars and a collapsed **More · Details & Mod Gem** section on the right; Bulk Enhancement uses a compact detail card.

### Added

- **Gear Check (PC): read items directly from Steam and BlueStacks 5.** Supports Inventory, Bulk Enhancement (4×4 grid with level filters and **Open in Single**) and Enhance Equipment across all 24 official sets and levels 1–90, with optional auto-read; it never clicks or resizes the game.
- **Gear Check (PC): role fit, Speed check, Last roll and Mod Gem preview.** Adds optional slot, set and modified-substat fields, roll efficiency %, role synergy (DPS, Bruiser, Support, Opener), Speed target simulation, Last roll feedback, short tips, and exact Fribbels Modification Gem previews and +15 suggestions.

### Fixed

- **PC (Steam): handle frozen game capture without blind repeated taps.** Secret Shop, Auto Repeat Battle, Artena's Idle Forge and Auto Labyrinth now reset capture when the picture stays identical after a tap, optionally bring a covered window forward when *Restore game when minimized or covered* is on, wait up to 30 seconds for a new frame, and stop with a clear message if the picture stays frozen.
- **Gear Check (PC): corrected flat Defense substat weight to 0.134.** Matches in-game Equipment Scores while keeping all 208 reference items exact.

## [1.10.2](https://github.com/maiduchung2004/arkysuite/releases/tag/v1.10.2) - 2026-12-27

### Changed

- **One corner and colour standard across PC, Android and iPhone.** Android and iPhone share the same corners and colours (including 8 dp buttons on Android floating panels), while PC uses smaller corners of its own and rounded-square **Start** / **Open floating panel** buttons.
- **Unified random tap delay and offset across PC, Android and iPhone.** Secret Shop uses 80–260 ms delay (50–110 ms hold) while Auto Repeat Battle, Artena's Idle Forge and Auto Labyrinth add 150–450 ms delay (60–130 ms hold), all using a centre-weighted distribution and applied to repeated taps, reconnection and scrolling; both options remain off by default.
- **Shorter repeat-tap wait (3 s instead of 5 s).** In Auto Repeat Battle, Artena's Idle Forge and Auto Labyrinth on PC, Android and iPhone, a button with no answer is tapped again after 3 seconds (still at most 3 taps). Lost-connection retries stay every 5 seconds.
- **Auto Repeat Battle (PC, Android and iPhone): faster Skip and automatic Story stage advance.** Skip and its confirmation now wait 300 ms (instead of 600 ms) after disappearing before counting as done, with 100 ms settle before tapping. In Story mode, the tool no longer taps the next-stage circle; it relies on the game moving to the next stage automatically and stops when the stage title stays the same.
- **Secret Shop (PC): faster emulator capture and fewer redundant checks.** Emulator windows crop cleanly to 16:9, Steam skips an unnecessary extra scroll after refreshing, and items already bought in the current refresh skip the extra sold re-check (matching Android and iPhone).
- **Android: icons on the tab bar, and short messages replace older ones.** Each tab shows an icon above its label (beside it in landscape) with the active tab filled, and quick taps no longer queue outdated messages.
- **PC: lower memory use, pressed button states and readable large numbers.** Tools reserve less memory, buttons change colour while pressed, counts use thousands separators, and long reasons wrap in History.

### Added

- **Draft Helper (PC and Android): filter heroes by element, class and base stars.** One filter button covers all three; on Android, heroes you do not own are shown in grey.
- **Auto Repeat Battle (PC, Android and iPhone): handle Rank Up, Skip Tutorial and the Quick Menu.** It dismisses Rank Up popups before CLEAR, presses **Skip Tutorial**, closes an open Quick Menu drawer, and matches *Tap to close* by text alone.

### Fixed

- **Secret Shop (PC and Android): wait for the Refresh popup to settle before pressing Confirm.** Prevents Confirm from being held back when the reference picture is taken while the popup is still opening.
- **Auto Repeat Battle (PC, Android and iPhone): recognise the green Start Quest button on non-boss Story stages.** Before, its lower brightness compared to the gold boss button could make the screen look covered by a popup.
- **PC: drop-down menus close reliably.** Clicking outside, hiding or moving the window, or switching to another app now closes open menus.

## [1.10.1](https://github.com/maiduchung2004/arkysuite/releases/tag/v1.10.1) - 2026-12-25

### Fixed

- **Auto Repeat Battle knows the stage info screen when the scales icon near Ready has a padlock.** Before, **Start** on that screen stopped with *No stage screen found*, and **Story** could not go on to the next stage.
- **PC: a run that started before you agreed to share usage statistics is not counted.** On Android this is already so in 1.10.0.

## [1.10.0](https://github.com/maiduchung2004/arkysuite/releases/tag/v1.10.0) - 2026-12-25

### Changed

- **Auto Repeat Battle: Auto always on now means only the AUTO button in battle.** The AUTO switch under the Supporter on the team screen stays as you set it. AUTO must already be on in battle, or turn on **Auto always on**.
- **Auto Repeat Battle and Auto Labyrinth look at the AUTO button less often.** With **Auto always on**, Auto Repeat Battle now looks every 10 seconds, and so does Auto Labyrinth. If AUTO goes off during a battle, it is usually on again within about 15 seconds.
- **Steam: no more Game size setting.** The row is gone from Secret Shop, Auto Repeat Battle, Artena's Idle Forge and Auto Labyrinth. Start still resizes a window that is not 16:9 or is too small, and now picks the size itself.
- **PC: Advanced is a card of its own.** The random tap delay and offset moved to **Options**, next to an info button that explains them.
- **A refreshed look on PC and Android.** The selected choice is outlined in the main colour, menus are grouped, windows have round corners on PC, and Arky has feet in the app icon. Help buttons sit beside the headings, and text fields are easier to see and to tap.
- **Draft Helper: suggestions are easier to read.** The best hero is in a large block with its strongest reason, and up to four more heroes follow. Numbers based on fewer than 30 matches are hidden.
- **Draft Helper: two more Warfare rules have clear names**, *Start with 10 Soul* and *Start with a barrier for 2 turns*.
- **"Notify me of updates" is now "Show news".** It is on from the start. It also shows short notices from the developer, for example when a game update breaks a tool, and checks when you open the app and every 6 hours.
- **Android: the run history marks each run as Finished, Stopped or Error.** The numbers of the last result are larger and brighter, and the app version is at the top of the tool list.
- **Fewer screen checks during battles on PC and Android.** On Android, the app also stops capturing the screen when no tool is running.
- **The tools that play for you wait and tap by one rule.** A button that gets no answer is pressed at most 3 times, 5 seconds apart (2.5 in Secret Shop), and only while the same screen is still open. If the game lags and takes two presses, Secret Shop can still spend twice.
- **Artena's Idle Forge goes on after a lost connection.** Before, it stopped after a few seconds. Now the tools that play for you all tap the game's message for up to 60 seconds, go on where they were, and stop if the game does not come back.
- **Secret Shop goes on when it cannot read Gold or Skystone.** It uses the number it worked out, writes it in the log and offers a problem report at the end.
- **Artena's Idle Forge loses less time.** It closes a popup by its *Tap to close* line, claims Requests and Missions sooner, and no longer drags the Upgrade list.
- **The tools that play for you no longer stop at once on a picture they do not know.** They wait 15 to 60 seconds without tapping, and stop if it stays.
- **The Log tab is shorter.** Repeated looks are hidden and similar lines are folded into one.

### Added

- **Arkysuite for iPhone.** It has Secret Shop, Auto Repeat Battle, Artena's Idle Forge and Auto Labyrinth (work in progress). It needs iOS 18 or later and a Windows PC to install it. You need the PC again every 7 days and each time the iPhone restarts.
- **Android: Draft Helper.** It reads a World Arena draft and suggests pre-bans, picks and the final ban on a floating panel. It never taps and needs no Accessibility; the hero pictures are downloaded only after you agree.
- **Android: Auto Labyrinth (work in progress).** It plays Tirel Castle in Chaos, Area 1, as on PC. It has not been tried in a real run on an Android phone yet, so watch the first run.
- **Draft Helper works with BlueStacks.** Choose **Steam** or **Emulator** at the top of the tool.
- **Draft Helper: more advice at each step.** It shows how big a threat each likely opponent pick is and your estimated win chance after each final ban. Before the battle it shows which opponent heroes usually move before yours.
- **Draft Helper reads more from the game.** It reads who picks first from the VS screen or the pre-ban window, and the opponent's rank when it is sure (only Silver and Master for now).
- **Draft Helper: turn clock.** The suggestions show the time left in the turn. A new sound plays when 10 seconds are left and your picks are not complete.
- **Draft Helper: Shrink when a draft starts.** An optional switch that shows only the suggestions during a draft, then goes back to the full window.
- **Draft Helper fills in My heroes.** After a draft it ticks the heroes you picked, unless the list is still empty. **Tick the heroes you used** in *My record* adds the rest.
- **Draft Helper: help improve the reading.** After a match it may ask to send pictures it was unsure about. Both players' names are covered, you see every picture first, and nothing is sent until you press **Send**.
- **Send reports and feedback from inside the app.** Write what happened and press **Send**; no GitHub account or email app is needed. In the tools that play for you, game screenshots are ticked and can show player names, so untick them if you do not want to send them.
- **Check a report…** Every report gets a reference. Use it to see whether the report is being worked on and to read the reply.
- **The app also asks to report a run that stopped with an error**, on PC and Android. **Don't ask again today** turns the question off for that tool.
- **The app asks once whether to send usage statistics and program errors.** The question comes after your first run, with both boxes ticked; untick what you do not want, and nothing is sent unless you press **Agree**. *Share usage statistics* sends only a random install ID, the date, the tool, the platform and the app version, and *Send errors automatically* only the error type, its place in the code, the tool, the platform and the app version.
- **PC: change the stop hotkey in more tools.** Auto Repeat Battle, Artena's Idle Forge and Auto Labyrinth now have a **Stop hotkey** button under *Advanced*, like Secret Shop.
- **Auto Labyrinth: Restore the game when minimized.** An optional switch under *Advanced*.
- **Android: Dim screen while running.** An optional switch under *Advanced* lowers the brightness during a run and restores it when the run ends.

### Removed

- **The email and web form routes for private reports.** Reports now go straight to the developer from the app, and the public GitHub route stays.

### Fixed

- **Android: a run no longer starts when Accessibility is not connected.** The app says so and shows how to reconnect it.
- **Auto Repeat Battle no longer stops on the team screen because the Supporter's AUTO switch is off.**
- **Auto Repeat Battle and Auto Labyrinth read the AUTO button on bright scenes**, and no longer switch AUTO off by mistake while its icon is turning.
- **Auto Labyrinth reads Morale in the Clear Portal room.**
- **Draft Helper finds new heroes also when automatic update is off.** Before, a new hero or a second pre-ban could stay unread.
- **Draft Helper: My record loads for servers with a very long player list.**
- **Secret Shop reads Gold and Skystone correctly at every supported size.** A comma is no longer read as a 1.
- **Auto Labyrinth does not repeat a tap that already worked** when the connection drops right after it.
- **Secret Shop on PC: a stop hotkey that another program uses is now reported in the log.** Before, the button could keep waiting for a key.

## [1.9.0](https://github.com/maiduchung2004/arkysuite/releases/tag/v1.9.0) - 2026-12-19

### Changed

- **A new look on PC and Android.** Dark mode is a calm purple-tinted grey, **Start** on the floating panel is mustard, and card titles use a purple heading font. Options that apply when you press Start are now checkboxes, input borders and the focus ring are clearer, and the spacing is tighter so every tool fits the shared window, also in emulator mode.
- **Auto Repeat Battle: Max Leif starts at 1.** Leave **Max Leif** blank for no limit.
- **Artena's Idle Forge claims Request rewards earlier, and Sell at starts at 30.** Requests now come before buying upgrades and the Challenge. When you upgrade, an empty **Sell at** becomes 30 once, and a number you set is kept.
- **Artena's Idle Forge on PC and Android presses Retry after a lost Challenge.** After a loss it presses Back and checks the Upgrade list, and presses **Retry** on the next loss only when every upgrade is bought. It stops after 10 losses in a row.
- **Secret Shop: Limits are easier to read.** From one million, **Max refreshes** (when you leave the field) and the Skystone estimate show as M or B (such as 1.5M), and the estimate has a Skystone icon. The full number is kept and shown in a tooltip.
- **Sound and pin buttons are shared between tools.** Turning the sound on or off in one tool changes it in every tool. The pin button changes together in Secret Shop, Auto Repeat Battle and Artena's Idle Forge (pins the game window), and in Draft Helper and Gear Check (keeps the tool on top).
- **Android: Advanced is simpler.** The heading says **Advanced**, and **Advanced** and **Permissions** use the same arrows to open and close. The Skystone budget field is gone (a limit you set before still works), and the button is called **Open floating panel**.
- **Android: tidier menus and dialogs.** The ⋮ menu uses the app colours and opens below the top bar, the dialogs share the same spacing, and the tool icons in the list have the same size.
- **Android: the end-of-run notification is silent** and no longer pops up over the game. The app writes more details into the diagnostics zip when a run stops with an error.
- **Faster waits in Auto Repeat Battle, Artena's Idle Forge and Secret Shop.** On emulators the pause between screen checks now counts the time a screenshot takes, and on Steam Secret Shop goes on sooner after a purchase.
- **Menus have a thin border** in the Arkysuite window and in Secret Shop. The History menu says only **Delete**.

### Added

- **Android: Auto Repeat Battle.** Choose it in the tool list to replay one stage or advance through Story stages, and optionally buy Energy with Leif up to **Max Leif**.
- **Auto Labyrinth (Work in progress).** PC only (Steam and BlueStacks 5), and for now only Tirel Castle in Chaos, Area 1: open the Area with **Select Team**, press Start, and it explores, fights, talks to Aither and takes the Clear Portal. After a lost battle it presses **Retry** only when it is free, then leaves.
- **Support Arkysuite by bank transfer.** The heart button on PC and the new **Support Arkysuite** item in the Android ⋮ menu show a bank transfer QR code (Vietnam).
- **Auto Repeat Battle: more screens and stages.** It can view a story, play Friendly Stages, run stages that allow no supporter, close *Connection Unlocked* and stop with a message when the inventory is full. On the Story Team screen it presses **Start Quest** when the team is full, and otherwise waits and alerts you.
- **Auto Repeat Battle: Auto always on.** A new checkbox on the *Modes* card turns AUTO on at the Ready screen and during battle, on PC and Android.
- **Secret Shop: Stop after (minutes).** Set a time limit next to **Max refreshes**; it is checked only before the first Confirm, so a purchase is never cut in half.
- **Secret Shop waits for a notification banner.** When a banner covers Gold and Skystone, the tool waits up to 12 s for it to go instead of stopping.
- **Artena's Idle Forge sees the orange N badge.** It opens **Upgrade** and **Request** when the badge shows, for example after the server reset.
- **PC: Copy and Clear buttons on the Log tab** of Secret Shop, Auto Repeat Battle and Artena's Idle Forge.
- **Android: Auto Do Not Disturb while running.** An optional switch under *Advanced* turns on Do Not Disturb at Start and puts your old mode back when the run ends.
- **Supported platforms and a support page.** The READMEs have a table of supported platforms, and the new SUPPORT page explains how to report a problem or send feedback.

### Fixed

- **Auto Repeat Battle: no false "Auto is off" stop** while the Ready screen is still fading in.
- **Secret Shop reads Gold and Skystone more reliably on dark backgrounds.**

### Removed

- **The info button next to Items to buy in Secret Shop.**
- **Android: the tool descriptions in About** (the tools are already in the tool list).

## [1.8.0](https://github.com/maiduchung2004/arkysuite/releases/tag/v1.8.0) - 2026-12-13

### Changed

- **"Look again every" is now "Check every".** The Artena's Idle Forge setting and its log lines say **Check every (seconds)** on PC and Android.
- **"Tell me when a new version is out" is now "Notify me of updates"** in the Arkysuite window menu and in the Android app.
- **Artena's Idle Forge settings are easier to scan.** On PC the task switches sit in 2 columns with **Sell at (items)** below them. On Android the tasks are checkboxes in 2 columns, the number fields are narrower and the server note is gone.
- **Android: Delete diagnostics moved to the History tab.** It now also deletes the copies saved in Downloads. **Share last run** stays on the *Log* tab, and the Share and Delete buttons are gone from *Advanced · About*.
- **Android dialogs use the app colours, and section headings are bigger.**
- **Artena's Idle Forge taps again when the game ignores a tap.** It taps again only while the screen is still the same as before the first tap, at most 5 times per step, then stops. **Retry** is never pressed.
- **Artena's Idle Forge buys every upgrade before it plays the Challenge.** It presses Challenge only when the **Upgrade** button has no orange arrow (or **Buy upgrades** is off), also on the first try.
- **Android: the Artena's Idle Forge floating panel keeps its counters on 16:9 screens.** During a run the lines now stack above a wide Stop button instead of turning into a round Stop button. On 4:3 screens the round Stop button stays, with a ring in the panel colours and a centred label.
- **Faster start and reading.** Draft Helper starts faster, Steam screen capture is faster, and Secret Shop reads numbers faster.

### Added

- **Artena's Idle Forge says that it needs Auto Forging.** The hint under Start explains that the tool does not tap Strike or the three skills on the right.
- **Android: help when Play Protect blocks the install.** The update dialog has an **Install help** button, and the README explains how to install the app anyway.
- **Artena's Idle Forge on PC runs on Android emulators.** Choose **Steam** or **Emulator** on the *Game* card, with **Find again**, **Choose emulator**, **Turn on ADB for me** and an ADB address under *Advanced*. It supports the same emulators as Auto Repeat Battle (BlueStacks, MuMu, LDPlayer, NoxPlayer, MEmu) and needs a 16:9 resolution.
- **Android: a tool list.** Tap ☰ left of the tool name, or the name itself, to see the tools grouped under *Shop* and *Event* with an icon and a one-line description. A dot marks the tool that is running, and you cannot switch tools during a run.
- **Android: Report a bug by email or GitHub.** **Send email** writes to arkysuite@gmail.com with the diagnostics zip attached. **Open GitHub issue** first saves the zip to Downloads, then opens a form filled in with the tool, version and device.
- **Help for Check every and Stop after in Artena's Idle Forge.** On Android an (i) button after *Limits* explains both settings; on PC they have tooltips.
- **Artena's Idle Forge handles Request and storage more carefully.** The day counts as done only when every Daily Delivery card shows the green *Complete* stamp. When the **Request** dot stays but nothing can be claimed, the tool waits 5, 10, 20, then 30 minutes.

### Fixed

- **Artena's Idle Forge reads Request dots only on the Daily Delivery tab.** It claims nothing when the popup shows Special Delivery.
- **Android reads wide 20:9 and 21:9 screens correctly.** Secret Shop now reads Gold and Skystone at sizes such as 2400×1080 (a 9-digit Gold read as empty before), and Artena's Idle Forge finds the Upgrade panel and the Mission card there.
- **Auto Repeat Battle: opening it a second time brings the running window to the front.** In 1.7.0 it did not find its own window.
- **Artena's Idle Forge counts a Request claim while the reward banner is showing.** The banner covered the Daily Delivery tab, so the tool stopped with "unknown popup" and counted nothing. Now it waits for the banner to go, without tapping, and counts the claim.
- **Artena's Idle Forge taps nothing right after it starts a Challenge.** It once pressed FEVER while the Challenge was starting.
- **Android: History shows a short reason for every Secret Shop stop.** Some reasons showed text with a missing word, such as "Could not verify the - purchase".
- **Android: the floating panel no longer shows the other tool's result.** After a Secret Shop run, switching to Artena's Idle Forge showed "Finished · Reached 5 refreshes." It now shows "Not started" until that tool runs.

## [1.7.0](https://github.com/maiduchung2004/arkysuite/releases/tag/v1.7.0) - 2026-12-12

### Added

- **Artena's Idle Forge claims Daily Delivery rewards.** On PC and Android, when the **Request** button shows its orange dot, the tool opens Daily Delivery, claims every finished delivery and closes it. After a claim, it does not open Request again until your server's next daily reset.
- **Artena's Idle Forge: choose your server.** A new **Server** setting at the top of the settings (Asia, Korea, Japan, Europe, Global or Foundry; Global at first) tells the tool when the game day resets.

### Fixed

- **Artena's Idle Forge now also sells at your item count when the storage holds 1,000 items or more.** The tool could not read a 4-digit count such as 1080/1370, so it sold only when the storage was full.
- **Android no longer waits forever or stops when you come back to the game.** On some phones (such as Xiaomi), after you came back from the home screen or the recent apps, or tapped **Start** right after allowing screen sharing, Artena's Idle Forge kept waiting for the game and Secret Shop stopped with "Epic Seven is no longer in front". The tools now check the screen and go on when it shows the game.

## [1.6.0](https://github.com/maiduchung2004/arkysuite/releases/tag/v1.6.0) - 2026-12-12

### Changed

- **Report a problem and Send feedback are now one button.** In every tool, the bug button at the top right opens a menu with **Report a problem…** and **Send feedback…**.
- **Secret Shop and Auto Repeat Battle alert you when they wait for the game.** If the game window is minimized during a run (in Secret Shop also when it is too small or off-screen), the taskbar button flashes and a short sound plays when sound alerts are on.
- **Android: settings save by themselves.** The Save button is gone, and a wrong number shows an error under its field. *Delete diagnostics* now asks before it deletes.
- **Android: a step-by-step Accessibility guide.** Cards with drawn screens show how to turn on Arkysuite, including *Allow restricted settings* on Android 13 and newer, and tick each step when it is done.
- **Android: PC sounds and a notification when a run ends.** The app plays the same finish and error sounds as the PC tools and shows *Run finished* or *Stopped: please check*; it stays quiet when you stop the run yourself.
- **Android: the floating panel is easier to use.** It follows a language change, its **Limits** button is now **Settings**, its buttons are easier to tap, and its dot turns amber while it finishes the current round. With no refresh or Skystone limit, Secret Shop asks you once to tap **Start** a second time.
- **Smoother switches and clearer controls on PC.** Switches slide more smoothly, and the buttons on the small bar have tooltips. Auto Repeat Battle shows its progress bar only when you set a battle or time limit.

### Added

- **Artena's Idle Forge, a new tool for PC and Android.** It plays the event for you: it sells items when the storage is full, buys upgrades, presses **FEVER** at 100%, plays the **Challenge** when all 4 conditions are met and claims Mission rewards. It starts from any screen of the event, closes popups such as *Forge Level Up*, and stops without clicking when it sees a screen it does not know.
- **Android: open any recent run's log from History.** Tap a run in the *History* tab to see its log in the *Log* tab, and tap **Latest run** to go back. The app keeps the logs of the last 20 runs.
- **Run notifications from the notification area.** When the Arkysuite window is closed to the notification area, Windows tells you when a tool finishes a run or stops on an error. Click the notification to open that tool.

### Fixed

- **Android no longer stops with "Epic Seven is no longer in front" when the game is in front.** This happened when a small system window showed over the game, such as a game toolbar, the volume panel or the screen-sharing prompt.
- **Android goes back to the game after the floating panel opens** and always reads the screen in landscape, also on phones that report the wrong screen rotation.

## [1.5.0](https://github.com/maiduchung2004/arkysuite/releases/tag/v1.5.0) - 2026-12-11

### Added

- **Arkysuite for Android (Secret Shop).** An Android app (Android 8.0+) with a floating panel that refreshes the Secret Shop and buys Covenant Bookmarks, Mystic Medals and Friendship Points directly on your phone or emulator, in English and Vietnamese.
- **Auto Repeat Battle: Story mode, Android emulators and unlimited runs.** Choose **Story** to advance to the next stage automatically (skipping story scenes and closing *Story Clear* popups), run on Android emulators (BlueStacks, MuMu, LDPlayer, NoxPlayer, MEmu), or leave the battle count blank to run without a limit.
- **Checklist and notification area in the Arkysuite window.** Click the version number under Arky to open the daily/weekly **Checklist** with optional Windows reset reminders, or enable **Close to notification area** so closing the window hides it in the notification area.
- **Draft Helper: hero filters, win chance, first-turn rate, rank and Warfare rule.** Filter heroes by element and class, see a live win-chance bar on the board and each opponent hero's first-turn rate, and set ranks and the Warfare rule to match your league.
- **Completion and alert sounds across the tools.** Tools play a sound when a run finishes or stops on an error (quiet when you stop it yourself), and Draft Helper plays distinct sounds for turns, bans and data updates.

### Changed

- **Game-art tool icons, Arky moods and a simpler Report window.** The left sidebar uses the game's lobby icons, Arky changes expression for updates and errors, and the *Report a problem* window hides technical details behind a **Show** link with **Send privately** as the main action.
- **Draft Helper keeps data and hero pictures fresh.** Automatic match-data updates are now on by default, and Draft Helper checks once a day for new hero art.
- **Auto Repeat Battle taps faster and adds a Restore switch.** A new Advanced switch lets Auto Repeat Battle restore a minimized game window without taking focus, and limits are grouped into a dedicated **Limits** card.
- **Secret Shop always keeps diagnostic screenshots for the last 5 runs.** The *Save diagnostic images* toggle is removed, emulator selection and scroll timing are improved, and *Test scan* still saves no images.

### Fixed

- **Draft Helper waits for turn transitions to settle** before reading the next pick, avoiding misreads during animations, and centers the pre-ban plus marker.

## [1.4.0](https://github.com/maiduchung2004/arkysuite/releases/tag/v1.4.0) - 2026-12-08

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

## [1.3.0](https://github.com/maiduchung2004/arkysuite/releases/tag/v1.3.0) - 2026-12-07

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

## [1.2.0](https://github.com/maiduchung2004/arkysuite/releases/tag/v1.2.0) - 2026-12-06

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

## [1.1.2](https://github.com/maiduchung2004/arkysuite/releases/tag/v1.1.2) - 2026-12-06

### Changed

- **Secret Shop tells you when it restores a minimized game.** With *Restore the game when minimized* on (the default),
  the log now gets a line each time the tool restores the game window, with a reminder not to minimize the game while
  the tool runs. Before, it restored the window without a word.
- **Clearer message when the Secret Shop screen is not found.** It now says what to do: open the Secret Shop in the
  game, close all popups, then press **Start** again.

## [1.1.1](https://github.com/maiduchung2004/arkysuite/releases/tag/v1.1.1) - 2026-12-06

### Changed

- **Secret Shop's stop hotkey is now Ctrl+Alt+End by default.** The old default, Ctrl+Alt+S, is often taken by other
  programs, and then the hotkey did nothing. If you had kept the old default, it changes to the new one; a key you chose
  yourself stays.
- **The Stop button only shows a hotkey that works.** When another program holds the key, the button just says *Stop*
  and the log says why (Secret Shop and Auto Repeat Battle).

### Fixed

- **Auto Repeat Battle opens when its stop key (F8) is taken by another program.** Before, it did not open; now it says
  in the log that F8 cannot be used.

## [1.1.0](https://github.com/maiduchung2004/arkysuite/releases/tag/v1.1.0) - 2026-12-06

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

## [1.0.1](https://github.com/maiduchung2004/arkysuite/releases/tag/v1.0.1) - 2026-12-04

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

## [1.0.0](https://github.com/maiduchung2004/arkysuite/tree/v1.0.0) - 2026-11-14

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
