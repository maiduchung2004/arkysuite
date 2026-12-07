# Arkysuite: Epic Seven tools for PC

**English** | [Tiếng Việt](docs/README.vi.md)

<img src="docs/logo.png" width="96" align="right" alt="Arkysuite logo">

Three free, open-source *Epic Seven* (Epic 7, E7) tools for Windows in one window: **Secret Shop auto refresh**,
**auto repeat battle** and an **RTA (World Arena) draft helper**. The tools are available in English and **Vietnamese**.

**Website:** <https://maiduchung2004.github.io/arkysuite/>

> **Use at your own risk.** Secret Shop and Auto Repeat Battle click in the game for you. That may break the game's Terms of Service
> and get your account banned. Draft Helper only reads the screen, but nobody has confirmed that it is allowed either. Arkysuite is an
> unofficial fan project, not affiliated with Smilegate or Super Creative. See the [disclaimer](#disclaimer).

| Tool | What it does | Clicks for you? |
|---|---|---|
| [Secret Shop](secret-shop/README.md) | Refreshes the Secret Shop and buys Covenant Bookmarks, Mystic Medals and Friendship Points within your limits | Yes |
| [Auto Repeat Battle](auto-repeat-battle/README.md) | Replays one stage, for example for Specialty Change quests | Yes |
| [Draft Helper](draft-helper/README.md) | Reads a World Arena draft and suggests pre-bans, picks and the final ban | No |

![Secret Shop](secret-shop/docs/screenshot-en.png)
![Draft Helper](draft-helper/docs/screenshot-draft.png)

## Install

You need Windows 10 (version 2004 or later) or Windows 11, and the *Epic Seven* PC client in **English** and in **windowed** mode
(tested with Steam). Secret Shop also runs on the Android version of the game in an emulator (BlueStacks, MuMu, LDPlayer,
NoxPlayer, MEmu): see [Emulators](secret-shop/README.md#emulators).

1. Download `Arkysuite-Setup.exe` from **Releases**.
2. Run it. It installs Arkysuite for your Windows account only (no administrator rights needed) and adds it to the Start menu.
3. Open Arkysuite and choose a tool on the left.

The program is not code-signed: if Windows shows *"Windows protected your PC"*, click **More info → Run anyway**. Some antivirus programs
flag tools that click in other windows; you can [build it yourself](#run-from-source) instead. To check the download, compare
`(Get-FileHash Arkysuite-Setup.exe).Hash` with `Arkysuite-Setup.exe.sha256`.

**Update:** when a new version is out, Arky (bottom left) tells you; to check yourself, click the version number under Arky, then
*Check for updates*. Run the new `Arkysuite-Setup.exe`: it replaces the old version and keeps your settings.
**Uninstall:** *Settings → Apps → Installed apps → Arkysuite → Uninstall*. Your settings stay in the data folders below; delete them
too if you want.

## Good to know

- Arkysuite is in English and Vietnamese and starts in the language of Windows. Change it by clicking the version number under Arky,
  then *Language*; all tools follow.
- Secret Shop and Auto Repeat Battle open only after you accept a warning (*I understand*) the first time.
- Only one tool that clicks can run at a time.
- Draft Helper's first start downloads about 42 MB of pictures (a minute or two; if you close it, the next start continues).
- If the game runs as administrator, Secret Shop reopens itself as administrator in its own window.
- Draft Helper read every pick and ban correctly in 28 recorded matches, but has not been tried in a live match yet.

## Your data and the network

No account, no telemetry, no ads. Arkysuite does not read the game's memory, files or network traffic.
Your data is in `%LOCALAPPDATA%\Arkysuite` (settings, logs, recorded drafts) and `%LOCALAPPDATA%\E7SecretShop` (Secret Shop).

Arkysuite asks `api.github.com` at most once a day whether a new version is out (click the version number under Arky to turn this
off), and when you click *Check for updates*. Apart from that, only Draft Helper goes online:

| When | What it contacts |
|---|---|
| First start, *Update data* | `static-pubcomm.onstove.com` (official hero and item lists, item pictures), `raw.githubusercontent.com` / `api.github.com` (hero pictures from [CeciliaBot/E7Assets-Temp](https://github.com/CeciliaBot/E7Assets-Temp)) |
| *Update data*, automatic update | `e7api.onstove.com` (official match history, one request at a time) |
| *My record* | `static-pubcomm.onstove.com` (player names, if you enter one), `e7api.onstove.com` (your match history) |

The automatic update is **off by default**; each release already ships with recent match data.

## Run from source

Needs Python 3.12 on Windows.

1. Run `run.bat` once in `secret-shop`, `auto-repeat-battle` and `draft-helper` (each sets up its own Python environment).
2. In Draft Helper, open *Data* and press **Update data** (about 40 minutes): match data is not in the repository.
3. Run `run.bat` in the main folder.

`build_exe.bat` builds `dist\Arkysuite-Setup.exe` and its SHA-256 (needs [Inno Setup 6](https://jrsoftware.org/isdl.php)); before a release, raise `VERSION` in `shared/hub_link.py` and tag the
release `v` + that number. `python tests\run_tests.py` tests the shared window (after steps 1 and 2;
it never touches the game).

| Path | Content |
|---|---|
| `hub.py` | The shared window (standard library only) |
| `shared/` | Code shared by the tools: link to the window, look, stop hotkey, GitHub and Support buttons |
| `secret-shop/`, `auto-repeat-battle/`, `draft-helper/` | The tools, each in its own process |
| `docs/` | Website, logo and pictures |
| `Arkysuite.spec`, `build_exe.bat` | `.exe` build |
| `tests/` | Tests of the shared window |

Code comments are in Vietnamese. The game screenshots behind the recognition tests (`calib/`) are not published because they show other
players' names, so most Secret Shop tests and the Auto Repeat Battle self-test cannot run from a fresh copy.

## Problems and ideas

Open an issue with the tool, version, game window size and what you expected. For Secret Shop, attach the file from
**Create bug report** (*History* tab). Screenshots may show your player name. Security problems: [SECURITY.md](SECURITY.md).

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

MIT, see [LICENSE](LICENSE). It covers the code, not the game's names and images.
