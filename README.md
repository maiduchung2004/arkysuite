# Arkysuite: Epic Seven tools for PC, Android & iPhone

**English** | [Tiếng Việt](docs/README.vi.md)

<img src="docs/logo.png" width="96" align="right" alt="Arkysuite logo">

Seven free, open-source *Epic Seven* (Epic 7, E7) tools for Windows in one window: **Secret Shop auto refresh**,
**auto repeat battle**, an **RTA (World Arena) draft helper**, a **gear score checker**, **Artena's Idle Forge**
for the event of the same name, **Auto Arena**, and **Auto Labyrinth**. The **Android app** offers every tool except Gear Check and Auto Arena; the **iPhone app** offers Secret Shop, Auto Repeat Battle, Artena's Idle Forge and Auto Labyrinth. The tools are available in English and **Vietnamese**.

**Website:** <https://maiduchung2004.github.io/arkysuite/>

> **Use at your own risk.** Secret Shop, Auto Repeat Battle, Artena's Idle Forge, Auto Labyrinth and Auto Arena click in the game for you. That may break the game's Terms of Service
> and get your account banned. Draft Helper only reads the screen, but nobody has confirmed that it is allowed either. Arkysuite is an
> unofficial fan project, not affiliated with Smilegate or Super Creative. See the [disclaimer](#disclaimer).

| Tool | What it does | Clicks for you? |
|---|---|---|
| [Secret Shop](secret-shop/README.md) | Refreshes the Secret Shop and buys Covenant Bookmarks, Mystic Medals and Friendship Points within your limits. Estimates how many refreshes a summon goal takes | Yes |
| [Auto Repeat Battle](auto-repeat-battle/README.md) | Replays one stage or advances through Story stages automatically, with optional Leif and time limits | Yes |
| [Draft Helper](draft-helper/README.md) | Reads a World Arena draft, suggests pre-bans, picks and the final ban, and tells who moves first | No |
| [Gear Check](gear-check/README.md) | Shows an item's Equipment Score, roll quality, role fit, Speed check, Mod Gem preview, score after reforge and the chance that enhancing it further reaches your target score. Can also read items from Steam / STOVE and BlueStacks 5 (Inventory, Bulk Enhancement and Enhance Equipment) | No |
| [Artena's Idle Forge](idle-forge/README.md) | Plays the event of the same name while the game stays open: sells everything when the storage is full (or holds the number of items you set), buys upgrades, presses FEVER at 100%, presses Challenge when all 4 conditions are met and all upgrades are bought, and claims Mission and Request rewards. Needs the Auto Forging upgrade | Yes |
| [Auto Arena](auto-arena/README.md) | Runs NPC and Players modes (3 opponent slots, skips lost opponents, opponent hero filter, optional Gold / cooldown refresh) with optional Quick Battle on Steam / STOVE and BlueStacks 5 | Yes |
| [Auto Labyrinth](auto-labyrinth/README.md) (work in progress) | Plays Tirel Castle in Chaos, Area 1 on a fixed route: starts on the Area 1 screen (with **Select Team**) or the team screen (with **Start**), turns Auto on, takes each junction, talks to Aither, fights the battles and leaves through the Clear Portal. After a lost battle it presses Retry only when it shows Free, then leaves | Yes |

## Supported platforms

| Tool | PC: Steam / STOVE | PC: Android emulator | Android phone (app) | iPhone (app) |
|---|:---:|:---:|:---:|:---:|
| Secret Shop | ✓ | ✓ | ✓ | ✓ |
| Auto Repeat Battle | ✓ | ✓ | ✓ | ✓ |
| Draft Helper | ✓ | ✓ | ✓ | — |
| Gear Check | ✓¹ | ✓¹ | — | — |
| Artena's Idle Forge | ✓ | ✓ | ✓ | ✓ |
| Auto Arena | ✓ | ✓ | — | — |
| Auto Labyrinth (work in progress) | ✓ | ✓ | ✓ | ✓ |

- **Steam / STOVE:** the game in English and in windowed mode.
- **Emulator:** tested with BlueStacks 5. Setup: see [Emulators](secret-shop/README.md#emulators).
- **iPhone:** iOS 18 or later, the game in English, and a Windows PC to install the app.
- ¹ Manual entry works with every version. Gear Check can also read items from Inventory, Bulk Enhancement (4×4) and Enhance Equipment on Steam / STOVE and BlueStacks 5 in English (levels 85, 88 and 90; 85 and 88 for Bulk Enhancement and Enhance Equipment; all 24 official sets).
- **Auto Labyrinth** is a work in progress: this first version only plays Tirel Castle in Chaos, Area 1, on Steam / STOVE, BlueStacks 5, Android phones or iPhone. On Android phones and iPhone it is new and has not been tried in a real run yet, so watch the first run.

## Supported game languages

| Language of *Epic Seven* | Tools that read the game | Gear Check |
|---|:---:|:---:|
| English | ✓ | ✓ |
| Korean, Japanese, Traditional Chinese, Simplified Chinese, Thai, German, French, Spanish, Portuguese | — | ✓ |

If you play in another language, change the game to English before using screen reading. Manual entry in Gear Check works
in any language. Arkysuite itself is in English and Vietnamese.

## Install

**Windows** (Windows 10 version 2004 or later, or Windows 11):

1. Download `Arkysuite-Setup.exe` from [GitHub Releases](https://github.com/maiduchung2004/arkysuite/releases/latest).
2. Run it. It installs Arkysuite for your Windows account only (no administrator rights needed) and adds it to the Start menu.
3. Open Arkysuite and choose a tool on the left.

The program is not code-signed: if Windows shows *"Windows protected your PC"*, click **More info → Run anyway**. Some antivirus
programs flag tools that click in other windows; you can [build it yourself](#run-from-source) instead. To check the download, compare
`(Get-FileHash Arkysuite-Setup.exe).Hash` with the SHA-256 shown next to the file on the Releases page.
**Update:** click the version number under Arky → **Check for updates**; the installer keeps your settings.
**Uninstall:** *Settings → Apps → Installed apps → Arkysuite → Uninstall* (your settings stay in the [data folder](#your-data-and-the-network)).

**Android** (Android 8.0 or newer): download `Arkysuite.apk` from [GitHub Releases](https://github.com/maiduchung2004/arkysuite/releases/latest). In the app, allow **Accessibility** and
**Display over other apps**, tap **Open floating panel** and allow screen sharing, then open the Secret Shop, the event screen or the stage in the game
and tap **Start** on the floating panel. Draft Helper needs no Accessibility and has no Start button: it starts to watch when the panel opens.

**iPhone** (iOS 18 or later): install `Arkysuite.ipa` from a Windows PC with a free Apple ID. You need the PC again every
7 days and each time the iPhone restarts. Follow the [iPhone install guide](IPHONE.md).

### App blocked to protect your device

Google Play Protect blocks every app that uses an **Accessibility** service when you install it from outside the Play Store, so the
message has no *Install anyway* button. Download `Arkysuite.apk` only from the GitHub Releases page, then either:

- **On the phone:** **Play Store** → your profile picture → **Play Protect** → **Settings** (gear), turn off **Scan apps with Play
  Protect** (not possible during a phone call), install `Arkysuite.apk`, then turn it back on straight away.
- **From a PC:** turn on USB debugging on the phone, connect it and run `adb install -r Arkysuite.apk`.

If **Accessibility service not connected** appears, open **Settings → Accessibility → Arkysuite**. Turn it on, or switch it off and back on if it is already on. Return to Arkysuite and check the status. Reopen the floating panel if needed and tap **Start** yourself. If this keeps happening, check battery restrictions for Arkysuite.

On Android 13 or newer, if the Accessibility switch for Arkysuite is grey: **App info** → three dots (top right) → **Allow restricted
settings** (the app also shows these steps). If someone asks you to turn off Play Protect while you are on a call with them, it is a
scam: hang up.

## Good to know

- Arkysuite starts in the language of Windows (English or Vietnamese). To change it, click the version number under Arky, then
  *Language*; all tools follow.
- Tools that click ask you to accept a warning (*I understand*) the first time, and only one of them can run at a time.
- Draft Helper downloads about 42 MB of pictures on its first start. It read every pick and ban correctly in 28 recorded matches
  and has been used in only a few live matches, so check the board.
- If the game runs as administrator, Secret Shop reopens itself as administrator.
- The version number under Arky also opens **Checklist** (a Windows reminder in the last two hours before each reset) and **Close to
  notification area** (Windows then tells you when a tool finishes or stops on an error).

## Your data and the network

No account, no ads. Usage statistics and program errors are never sent before you agree. After the first run that does not end with
an error, Arkysuite asks **once** whether to send them: both boxes are ticked, you can untick either one, and nothing is sent unless
you press **Agree**. You can change both switches in the menu at any time.

If you agree to *Share usage statistics* (under the version number under Arky on PC, or in the top-right menu on Android and iPhone), Arkysuite sends only a random
pseudonymous installation ID (UUID v4), Vietnam date (UTC+7), tool name, platform and app version over HTTPS to the developer's
Cloudflare Workers/D1 service at `arkysuite-activity.maiduchung2004.workers.dev` (kept up to 180 days; IP may be processed by network infrastructure during connection and is not
stored in usage data). Turning it off stops sending immediately and deletes the local ID; data already received expires on schedule.

Sending errors automatically is a separate switch in the same menu. If you agree to *Send errors
automatically*, a program error in a tool sends only the error type, its place in the code (file, function, line), tool name, platform
and app version to the same address: never the error message, an installation ID, your account, screenshots or logs. Each error is sent
at most once a day and deleted after 90 days. Turning it off also deletes errors that are still waiting to be sent.

Arkysuite does not read the game's memory, files or network traffic. Your settings, logs and recorded drafts stay in
`%LOCALAPPDATA%\Arkysuite` on PC and inside the app on a phone.

The PC tools and the Android app ask `api.github.com` whether a new version is out (at most once a day; turn it off under the version
number under Arky, or in the app menu, with **Show news**) and when you choose *Check for updates*. With the same
switch on, they also read short notices from the developer (for example, a tool that is broken after a game update) from
`arkysuite-feedback.maiduchung2004.workers.dev` when you open the app and every 6 hours. This request carries no installation ID and
nothing about you. The iPhone app reads the same notices, but asks GitHub for a new version only when you tap *Check for updates*. Apart from that, the optional usage statistics and automatic errors above, and the reports you send yourself, only Draft Helper goes online:

| When | What it contacts |
|---|---|
| First start, *Update data*, and a check for new heroes (about once a day and when a pre-ban is not read, also with automatic update off) | `static-pubcomm.onstove.com` (official hero and item lists, item pictures), `raw.githubusercontent.com` / `api.github.com` (hero pictures from [CeciliaBot/E7Assets-Temp](https://github.com/CeciliaBot/E7Assets-Temp)) |
| *Update data*, automatic update (on by default) | `e7api.onstove.com` (official match history) |
| *My record* | `static-pubcomm.onstove.com` (player names, if you enter one), `e7api.onstove.com` (your match history) |
| Android app: *Hero pictures* (only after you agree) and *Update* under *Match data* | `raw.githubusercontent.com` (hero pictures from the same source, match data from this repository) |

*Report a problem* and *Send feedback* send what you write (and the report file, if ticked) to
`arkysuite-feedback.maiduchung2004.workers.dev` only when you press **Send**; reports are kept 90 days (see [SUPPORT.md](SUPPORT.md)).
Once sent, it cannot be taken back. Draft Helper never sends pictures by itself. Draft pictures you choose to send have both players' names
covered, but the match can still be found by its heroes; useful pictures may be kept as private samples.
*Check a report* opens a page at the same address in your browser.
*Support Arkysuite* opens the donation dialog with a dynamic VietQR code (`/v1/donate/intent`) only when you press **Generate QR**, and *Contributor leaderboard* opens `arkysuite-feedback.maiduchung2004.workers.dev/leaderboard`.

## Run from source

Needs Python 3.12 on Windows.

1. Run `run.bat` once in `secret-shop`, `auto-repeat-battle`, `draft-helper`, `gear-check`, `idle-forge`, `auto-labyrinth` and `auto-arena` (each sets up its own Python environment).
2. In Draft Helper, open *Data* and press **Update data** (about 40 minutes): match data is not in the repository.
3. Run `run.bat` in the main folder.

`build_exe.bat` builds `dist\Arkysuite-Setup.exe` (needs [Inno Setup 6](https://jrsoftware.org/isdl.php)); `python tests\run_tests.py`
tests the shared window without the game. `hub.py` is the shared window, each tool has its own folder, `shared/` holds the code they
share, `android/` the Android app and `docs/` the website. Code comments are in English. The game screenshots used by the
recognition tests (`calib/`) are not published because they show other players' names, so those tests cannot run from a fresh copy.

## Problems and ideas

Click the **bug icon** in the top right corner of a tool (in the phone apps, the bug button in the top bar), write what happened
and press **Send**: it goes straight to the developer. What a report contains and the public GitHub route: [SUPPORT.md](SUPPORT.md). Security problems: [SECURITY.md](SECURITY.md).

## Disclaimer

- Unofficial fan project, **not affiliated with, endorsed or supported by** Smilegate, Super Creative, STOVE or Steam. *Epic Seven* and
  all related names and images (including Arky) belong to their owners; the logo is an own drawing.
- Automation tools may violate the game's Terms of Service, and the publisher may **suspend or permanently ban** accounts that use them;
  no setting prevents that. **You alone decide whether to use these tools and accept that risk**, and you are responsible for following
  the game's terms and the laws of your country.
- The software is provided **"as is", without warranty of any kind**. The authors are not liable for any loss, including account bans
  and lost in-game resources. The game can change at any time: watch the first runs, set limits and stop if anything looks wrong.

## License

GPLv3, see [LICENSE](LICENSE). It covers the code, not the game's names and images. The bundled MaaTouch (taps in emulators) is under
the Apache License 2.0: see [shared/maatouch](shared/maatouch/README.md).
