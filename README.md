# Arkysuite: Epic Seven tools for PC

**English** | [Tiếng Việt](docs/README.vi.md)

<img src="docs/logo.png" width="96" align="right" alt="Arkysuite logo">

Five free, open-source *Epic Seven* (Epic 7, E7) tools for Windows in one window: **Secret Shop auto refresh**,
**auto repeat battle**, an **RTA (World Arena) draft helper**, a **gear score checker** and **Artena's Idle Forge**,
which plays the event of the same name — plus an **Android app** for Secret Shop and Artena's Idle Forge. All tools are available in English and **Vietnamese**.

**Website:** <https://maiduchung2004.github.io/arkysuite/>

> **Use at your own risk.** Secret Shop, Auto Repeat Battle and Artena's Idle Forge click in the game for you. That may break the game's Terms of Service
> and get your account banned. Draft Helper only reads the screen, but nobody has confirmed that it is allowed either. Arkysuite is an
> unofficial fan project, not affiliated with Smilegate or Super Creative. See the [disclaimer](#disclaimer).

| Tool | What it does | Clicks for you? |
|---|---|---|
| [Secret Shop](secret-shop/README.md) | Refreshes the Secret Shop and buys Covenant Bookmarks, Mystic Medals and Friendship Points within your limits. Estimates how many refreshes a summon goal takes | Yes |
| [Auto Repeat Battle](auto-repeat-battle/README.md) | Replays one stage or advances through Story stages automatically, with optional Leif and time limits | Yes |
| [Draft Helper](draft-helper/README.md) | Reads a World Arena draft, suggests pre-bans, picks and the final ban, and tells who moves first | No |
| [Gear Check](gear-check/README.md) | Shows an item's Equipment Score, its score after reforge and the chance that enhancing it further reaches your target score | No |
| [Artena's Idle Forge](idle-forge/README.md) | Plays the event of the same name while the game stays open: sells everything when the storage is full (or holds the number of items you set), buys upgrades, presses FEVER at 100%, presses Challenge when all 4 conditions are met and all upgrades are bought, and claims Mission and Request rewards. Needs the Auto Forging upgrade. Steam or Android emulator, or on the phone with the Android app | Yes |

![Secret Shop](secret-shop/docs/screenshot-en.png)
![Draft Helper](draft-helper/docs/screenshot-draft.png)

## Install

You need Windows 10 (version 2004 or later) or Windows 11, and the *Epic Seven* PC client in **English** and in **windowed** mode
(tested with Steam). Secret Shop, Auto Repeat Battle and Artena's Idle Forge also run on the Android version of the game in an emulator (BlueStacks, MuMu, LDPlayer,
NoxPlayer, MEmu): see [Emulators](secret-shop/README.md#emulators).

1. Download `Arkysuite-Setup.exe` from [GitHub Releases](https://github.com/maiduchung2004/arkysuite/releases/latest).
2. Run it. It installs Arkysuite for your Windows account only (no administrator rights needed) and adds it to the Start menu.
3. Open Arkysuite and choose a tool on the left.

**Android (Secret Shop, Artena's Idle Forge):** Download `Arkysuite.apk` from [GitHub Releases](https://github.com/maiduchung2004/arkysuite/releases/latest) (requires Android 8.0 or newer). Open the app and tap **☰** at the top left (or the tool name) to open the tool list and choose the tool. Allow **Accessibility** and **Display over other apps**, tap **Start overlay** and allow screen sharing, then open the Secret Shop or the event screen in the game and tap **Start** on the floating panel.

> Google Play Protect says *"App blocked to protect your device"*? See [App blocked to protect your device](#app-blocked-to-protect-your-device).

The program is not code-signed: if Windows shows *"Windows protected your PC"*, click **More info → Run anyway**. Some antivirus programs
flag tools that click in other windows; you can [build it yourself](#run-from-source) instead. To check the download, compare
`(Get-FileHash Arkysuite-Setup.exe).Hash` with the SHA-256 shown next to the file on the Releases page (upper or lower case does not matter).

To check for updates, click the version number under Arky and choose **Check for updates**. Running the installer replaces the
installed version and keeps your settings.

**Uninstall:** *Settings → Apps → Installed apps → Arkysuite → Uninstall*. Your settings stay in the data folders below; delete them
too if you want.

### App blocked to protect your device

This message comes from Google Play Protect, not from a problem in the app. Play Protect blocks every app that uses an
**Accessibility** service when you install it from a browser, a chat app or a file manager. Arkysuite needs Accessibility to tap
for you, so the message has no *Install anyway* button. Download `Arkysuite.apk` only from the GitHub Releases page, then use one
of these ways:

- **On the phone:** open **Play Store** → your profile picture → **Play Protect** → **Settings** (gear) and turn off **Scan apps
  with Play Protect** (this does not work during a phone call). Install `Arkysuite.apk`, then turn **Scan apps with Play Protect**
  back on straight away.
- **From a PC:** turn on USB debugging on the phone, connect it and run `adb install -r Arkysuite.apk`.

On Android 13 or newer, if the Accessibility switch for Arkysuite is grey, open **App info** → three dots (top right) →
**Allow restricted settings**. The app also shows these steps.

If someone asks you to turn off Play Protect while you are on a call with them, it is a scam: hang up.

## Good to know

- Arkysuite is in English and Vietnamese and starts in the language of Windows. Change it by clicking the version number under Arky,
  then *Language*; all tools follow.
- Secret Shop, Auto Repeat Battle and Artena's Idle Forge open only after you accept a warning (*I understand*) the first time.
- Only one tool that clicks can run at a time.
- Draft Helper's first start downloads about 42 MB of pictures (a minute or two; if you close it, the next start continues).
- If the game runs as administrator, Secret Shop reopens itself as administrator in its own window.
- Draft Helper read every pick and ban correctly in 28 recorded matches, but has not been tried in a live match yet.
- Click the version number under Arky to open **Checklist** (select your server and enable reminders for one Windows notification per reset period during the final two hours) or enable **Close to notification area**. Reminders run while Arkysuite is open, including when it is hidden in the notification area. While it is there, Windows tells you when a tool finishes a run or stops on an error; click the notification to open that tool.

## Your data and the network

No account, no telemetry, no ads. Arkysuite does not read the game's memory, files or network traffic.
Your data is in `%LOCALAPPDATA%\Arkysuite`, including settings, logs and recorded drafts. Secret Shop uses its `secret-shop` subfolder.
On first start, Secret Shop can migrate data from `%LOCALAPPDATA%\E7SecretShop`, the location it used through `1.3.0`.

Arkysuite asks `api.github.com` at most once a day whether a new version is out (click the version number under Arky to turn this
off), and when you click *Check for updates*. Apart from that, only Draft Helper goes online; *Report a problem* and *Send feedback*
only open your browser:

| When | What it contacts |
|---|---|
| First start, *Update data* | `static-pubcomm.onstove.com` (official hero and item lists, item pictures), `raw.githubusercontent.com` / `api.github.com` (hero pictures from [CeciliaBot/E7Assets-Temp](https://github.com/CeciliaBot/E7Assets-Temp)) |
| *Update data*, automatic update | `e7api.onstove.com` (official match history, one request at a time) |
| *My record* | `static-pubcomm.onstove.com` (player names, if you enter one), `e7api.onstove.com` (your match history) |
| *Report a problem*, *Send feedback* | Nothing by itself: it opens your browser on `github.com` or on the report page (`maiduchung2004.github.io`), which sends a private report on to the form on `tally.so`. Nothing is posted until you press the send button there; the technical details shown in the window travel in the link your browser opens |

The automatic update is **on by default** in Draft Helper; each release also ships with recent match data.

The Android app goes online only to ask `api.github.com` whether a new version is out (turn off **Notify me of updates** in
its menu to stop the automatic check), and when you tap *Check for updates*. Its bug button sends nothing by itself: **Send
email** opens your email app, and **Open GitHub issue** opens your browser (see [Problems and ideas](#problems-and-ideas)).
Nothing is sent until you send the email or submit the issue yourself.

## Run from source

Needs Python 3.12 on Windows.

1. Run `run.bat` once in `secret-shop`, `auto-repeat-battle`, `draft-helper`, `gear-check` and `idle-forge` (each sets up its own Python environment).
2. In Draft Helper, open *Data* and press **Update data** (about 40 minutes): match data is not in the repository.
3. Run `run.bat` in the main folder.

`build_exe.bat` builds `dist\Arkysuite-Setup.exe` and its SHA-256. It requires [Inno Setup 6](https://jrsoftware.org/isdl.php) and reads
`VERSION` from [`shared/hub_link.py`](shared/hub_link.py). Use the same number with a `v` prefix for the release tag. After steps 1
and 2, `python tests\run_tests.py` tests the shared window without opening the game.

| Path | Content |
|---|---|
| `hub.py` | The shared window (standard library only) |
| `shared/` | Code shared by the tools: link to the window, look, number format, stop hotkey, emulator connection (ADB, screen capture, MaaTouch), GitHub and Support buttons, the Report a problem / Send feedback window |
| `secret-shop/`, `auto-repeat-battle/`, `draft-helper/`, `gear-check/`, `idle-forge/` | The PC tools, each in its own process |
| `android/` | Android app for Secret Shop and Artena's Idle Forge (`:core` Kotlin/JVM + `:app`) |
| `docs/` | Website, logo and pictures |
| `Arkysuite.spec`, `build_exe.bat` | `.exe` build |
| `tests/` | Tests of the shared window |

Code comments are in Vietnamese. The game screenshots behind the recognition tests (`calib/`) are not published because they show other
players' names, so most Secret Shop tests and the Auto Repeat Battle self-test cannot run from a fresh copy.

## Problems and ideas

Every tool has a **bug icon** button in the top right corner; it opens a menu with **Report a problem…** and **Send feedback…**. When a tool stops because of an error, the Arkysuite
window also shows **Report this problem** next to **Start**. Both first open a small window, and from there your browser. In the
*Report a problem* window, **Show** opens the technical details Arkysuite adds to a report: version, Windows and what the tool was doing, with
your Windows user name, computer name and folders replaced by `<…>`. It can also make a file with logs and settings to attach; game
screenshots go in only if you tick them, because they can show player names. Then you choose a route, and your browser opens it:

- **Continue on GitHub**: a public issue with the details filled in. Needs a free GitHub account.
- **Send privately**: a form that only the developer reads. No account needed. Your browser opens it with the
  details filled in.

Arkysuite sends nothing itself. Nothing is posted until you press the send button there; the technical details shown in the window
travel in the link your browser opens (untick *Include technical details* to leave them out). Arkysuite also copies them, with the
last log lines, to your clipboard, so you can paste them with Ctrl+V if the form is empty. Without a GitHub account or with an older
version, start from the [report page](https://maiduchung2004.github.io/arkysuite/report/). Write the tool, version, game
window size and what you expected. If your copy of Secret Shop has **Create bug report** in the *History* tab, use it to make the
file to attach. For security problems, see [SECURITY.md](SECURITY.md).

In the **Android app**, the bug button in the top bar offers two routes:

- **Send email**: your email app opens a message to `arkysuite@gmail.com` with the app version, tool, phone model and
  Android version filled in, and the diagnostics file of the newest run attached (the log and a few game screenshots, which
  can show player names). Only the developer sees it.
- **Open GitHub issue**: the app first saves the diagnostics file on your phone (in *Downloads*), then your browser opens
  a public issue form with the tool, version and device filled in. Attach the file there.

## Disclaimer

- Unofficial fan project, **not affiliated with, endorsed or supported by** Smilegate, Super Creative, STOVE or Steam. *Epic Seven*, its
  characters (including Arky) and all related names and images belong to their owners. The logo is an own drawing.
- Automation tools may violate the game's Terms of Service; the publisher may **suspend or permanently ban** accounts that use them. No
  setting prevents that. **You alone decide whether to use these tools and accept that risk.**
- The software is provided **"as is", without warranty of any kind**. The authors are not liable for any loss, including account bans and
  lost Skystone, gold, items or other in-game resources.
- The game can change at any time and make a tool misbehave. Watch the first runs, set limits, and stop if anything looks wrong.
- You are responsible for following the game's terms and the laws of your country.

## License

GPLv3, see [LICENSE](LICENSE). It covers the code, not the game's names and images. The bundled MaaTouch (taps in emulators) is under
the Apache License 2.0: see [shared/maatouch](shared/maatouch/README.md).
