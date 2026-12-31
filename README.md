# Arkysuite - Epic Seven tools for PC, Android & iPhone

**English** | [Tiếng Việt](docs/README.vi.md)

<img src="docs/logo.png" width="96" align="right" alt="Arkysuite logo">

Free, open-source *Epic Seven* tools in one app (English & Vietnamese).  
**Website:** <https://maiduchung2004.github.io/arkysuite/> · **Downloads:** [GitHub Releases](https://github.com/maiduchung2004/arkysuite/releases/latest)

> **Use at your own risk.** Automation tools click in the game for you, which may violate the game's Terms of Service and lead to an account ban. Arkysuite is an unofficial fan project, not affiliated with Smilegate or Super Creative. See the [disclaimer](#disclaimer).

## Tools

| Tool | What it does | PC | Android | iPhone |
|---|---|:---:|:---:|:---:|
| [Secret Shop](secret-shop/README.md) | Auto-refreshes the Secret Shop, buys Bookmarks / Mystic Medals / Friendship Points within your limits, and estimates summon refreshes. | ✓ | ✓ | ✓ |
| [Auto Repeat Battle](auto-repeat-battle/README.md) | Replays one stage or advances through Story automatically, with Leif and time limits. | ✓ | ✓ | ✓ |
| [Draft Helper](draft-helper/README.md) | Reads World Arena (RTA) drafts and suggests pre-bans, picks, and final bans *(read-only, never clicks)*. | ✓ | ✓ | — |
| [Gear Check](gear-check/README.md) | Scores equipment, checks Speed rolls, previews Mod Gems / Reforge, and reads items from the game *(read-only)*. | ✓ | — | — |
| [Artena's Idle Forge](idle-forge/README.md) | Automates selling, upgrades, FEVER, Challenge, and Mission / Request rewards *(needs Auto Forging)*. | ✓ | ✓ | ✓ |
| [Auto Arena](auto-arena/README.md) | Automates NPC and Players modes with opponent hero filters, Quick Battle, and optional refreshes *(tested with BlueStacks 5, not yet in a real run on Steam / STOVE)*. | ✓ | — | — |
| [Auto Labyrinth](auto-labyrinth/README.md) *(WIP)* | Plays Tirel Castle in Chaos, Area 1 on a fixed route *(not yet tried in a real run on Android and iPhone: watch the first run)*. | ✓ | ✓ | ✓ |

- **Game language:** English is required for screen reading (manual entry in Gear Check works in any language).
- **PC:** Windows 10/11 with Steam / STOVE (windowed) or BlueStacks 5 ([emulator setup](secret-shop/README.md#emulators)).
- **Mobile:** Android 8.0+ or iOS 18+ (iPhone requires a Windows PC to install).

## Install

- **Windows:** Download and run `Arkysuite-Setup.exe` from [GitHub Releases](https://github.com/maiduchung2004/arkysuite/releases/latest) (no admin needed). If Windows shows *"Windows protected your PC"*, click **More info → Run anyway** (the app is unsigned; verify the SHA-256 on the Releases page or see [SECURITY.md](SECURITY.md)). To update, click the version number under Arky → **Check for updates**.
- **Android:** Download and install `Arkysuite.apk` from [GitHub Releases](https://github.com/maiduchung2004/arkysuite/releases/latest). Grant **Accessibility** and **Display over other apps**, tap **Open floating panel**, allow screen capture, then open the game and tap **Start** *(Draft Helper starts automatically without Accessibility)*.
- **iPhone:** Install `Arkysuite.ipa` from a Windows PC using a free Apple ID. You need the PC again every 7 days (install again) and after each iPhone restart (repeat step 4). Follow the [iPhone install guide](IPHONE.md).

### App blocked to protect your device

Google Play Protect blocks sideloaded apps that use Accessibility (no *Install anyway* button). Download `Arkysuite.apk` only from GitHub Releases, then choose one method:

- **On the phone:** **Play Store** → profile icon → **Play Protect** → **Settings** (gear) → turn off **Scan apps with Play Protect**, install `Arkysuite.apk`, then turn it right back on *(never disable Play Protect while on a phone call)*.
- **From a PC:** Enable USB debugging and run `adb install -r Arkysuite.apk`.
- **Android 13+ greyed-out Accessibility switch:** **App info** → `⋮` (top right) → **Allow restricted settings**. If **Accessibility service not connected** appears, toggle **Settings → Accessibility → Arkysuite** off and back on, and check battery restrictions.

## Privacy & network

- **Local by default:** No account, no ads. Arkysuite never reads game memory, files, or network traffic. Settings and logs stay on your device (`%LOCALAPPDATA%\Arkysuite` on PC).
- **Optional telemetry (opt-in):** Usage statistics and automatic crash reports stay off until you explicitly agree once, can be toggled off anytime, and never include your account, screenshots, or logs.
- **Updates & notices:** Checks for new releases and short developer notices (toggle off with **Show news**).
- **Draft Helper:** Fetches hero/item icons and official match data from STOVE and GitHub when used.
- **Reports & donations:** Bug reports, feedback, and VietQR donation codes are sent only when you press **Send** or **Generate QR** (see [SUPPORT.md](SUPPORT.md)).

## Run from source

Requires Python 3.12 on Windows:

1. Run `run.bat` once inside each tool folder (`secret-shop`, `auto-repeat-battle`, `draft-helper`, `gear-check`, `idle-forge`, `auto-labyrinth`, `auto-arena`).
2. Run `run.bat` in the root folder.

Build the installer with `build_exe.bat` (requires [Inno Setup 6](https://jrsoftware.org/isdl.php)). Run tests with `python tests\run_tests.py`.

## Feedback & support

Click the **bug icon** in the top-right corner of any tool to send a report or idea directly to the developer. Details and public GitHub issues: [SUPPORT.md](SUPPORT.md). Security issues: [SECURITY.md](SECURITY.md).

## Disclaimer

- Unofficial fan project, **not affiliated with, endorsed, or supported by** Smilegate, Super Creative, STOVE, or Steam. *Epic Seven* and all related assets belong to their respective owners.
- Automation tools may break the game's Terms of Service and result in a **temporary or permanent ban**. You use these tools at your own risk and responsibility.
- Provided **"as is"**, without warranty of any kind. The authors are not liable for any loss, including account bans or lost in-game resources.

## License

GPLv3 - see [LICENSE](LICENSE) (applies to source code only, not game assets). Bundled MaaTouch is under Apache License 2.0 - see [shared/maatouch](shared/maatouch/README.md).
