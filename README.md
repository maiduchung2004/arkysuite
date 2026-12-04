# Arkysuite: Epic Seven tools for PC

**English** | [Tiếng Việt](docs/README.vi.md)

<img src="docs/logo.png" width="96" align="right" alt="Arkysuite logo">

Arkysuite puts three free, open-source *Epic Seven* (Epic 7, E7) tools for Windows in one window: **Secret Shop auto refresh**,
**auto repeat battle** and an **RTA (World Arena) draft helper**.

**Website:** <https://maiduchung2004.github.io/arkysuite/>

> **Use at your own risk.** Secret Shop and Auto Repeat Battle click inside the game for you. That may break the game's Terms of
> Service, and your account may be suspended or permanently banned. Draft Helper only looks at the screen, but nobody has confirmed
> that it is allowed either. Arkysuite is an unofficial fan project and is not affiliated with Smilegate or Super Creative.
> Read the [disclaimer](#disclaimer) first.

| Tool | What it does | Clicks for you? |
|---|---|---|
| [Secret Shop](secret-shop/README.md) | Refreshes the Secret Shop and buys Covenant Bookmarks, Mystic Medals and Friendship Points within the limits you set | Yes |
| [Auto Repeat Battle](auto-repeat-battle/README.md) | Plays one stage again and again, for example for Specialty Change quests | Yes |
| [Draft Helper](draft-helper/README.md) | Reads a World Arena draft from the game window and suggests pre-bans, picks and the final ban | No |

![Secret Shop](docs/screenshot-shop.png)
![Auto Repeat Battle](docs/screenshot-repeat.png)
![Draft Helper](docs/screenshot-draft.png)

## Install

Needs Windows 10 (version 2004 or later) or Windows 11, and the *Epic Seven* PC client with the game language set to **English**,
in **windowed** mode. The tools were made and tested with the Steam client.

1. Download `Arkysuite.zip` from the **Releases** page of this repository.
2. Extract it to a normal folder, for example `Documents\Arkysuite`.
3. Run `Arkysuite.exe` and choose a tool on the left.

The program is not code-signed, so Windows may show *"Windows protected your PC"* (**More info → Run anyway**), and some antivirus
programs flag tools that send clicks to other windows. If you do not want to trust the download, read the source and
[build it yourself](#run-from-source). To check that the download is complete, compare its SHA-256 with `Arkysuite.zip.sha256`:

```powershell
(Get-FileHash Arkysuite.zip).Hash
```

**Update:** extract the new version over or next to the old one. Your settings are kept.
**Uninstall:** delete the program folder and the data folders listed below.

## Good to know

- The first time you open Secret Shop or Auto Repeat Battle, Arkysuite shows a warning. The tool opens only after you press
  *I understand*.
- Only one tool that clicks can run at a time.
- The first start of Draft Helper downloads about 42 MB of hero and item pictures and takes a minute or two. You can close the window
  meanwhile; the next start continues.
- If the game runs as administrator, Secret Shop has to reopen itself as administrator and then uses its own window.
- Draft Helper has read every pick and ban correctly in 28 recorded matches, but it has not been tried in a live World Arena match yet.

## Your data and the network

Arkysuite has no account, no telemetry and no ads. It does not read the game's memory, files or network traffic.

| What | Where |
|---|---|
| Settings, logs, recorded drafts | `%LOCALAPPDATA%\Arkysuite` |
| Secret Shop settings, history and logs | `%LOCALAPPDATA%\E7SecretShop` |

Only Draft Helper uses the internet:

| When | What it contacts |
|---|---|
| First start, and *Update data* | `static-pubcomm.onstove.com` (official hero and item lists, item pictures) and `raw.githubusercontent.com` / `api.github.com` (hero pictures from the community project [CeciliaBot/E7Assets-Temp](https://github.com/CeciliaBot/E7Assets-Temp)) |
| *Update data*, or the automatic update if you turn it on | `e7api.onstove.com` (official match history; one request at a time, with pauses) |
| *My record* | `static-pubcomm.onstove.com` (official list of player names, if you enter a name) and `e7api.onstove.com` (your match history, by account number) |

The automatic update is **off by default**. Each release ships with newer match data, so most people never need it.

## Run from source

Needs Python 3.12 on Windows.

1. Run `run.bat` once in `secret-shop`, `auto-repeat-battle` and `draft-helper`: each creates its own Python environment.
2. Draft Helper also needs match data, which is not in the repository: open its *Data* tab and press **Update data** (about 40 minutes).
3. Run `run.bat` in the main folder.

`build_exe.bat` builds `dist\Arkysuite.zip` and its SHA-256.

| Path | Content |
|---|---|
| `hub.py` | The shared window: list of tools, size, theme, warning, closing. Standard library only |
| `shared/` | Code used by every tool: link to the shared window, look, stop hotkey |
| `secret-shop/`, `auto-repeat-battle/`, `draft-helper/` | The tools. Each one runs as its own process, so an error in one does not stop the others |
| `docs/` | The website (GitHub Pages), the logo and the pictures of this page |
| `Arkysuite.spec`, `build_exe.bat` | Build of the `.exe` |
| `tests/` | Tests of the shared window (`python tests\run_tests.py`); they use temporary data and never touch the game |

Do steps 1 and 2 before you run any tests: the tests of the shared window start all three tools, and the tests of Draft Helper need
its hero pictures and match data.

Comments in the code are in Vietnamese. The game screenshots behind the recognition tests (`calib/`) are not published because they show
other players' names, so most tests of Secret Shop and the self-test of Auto Repeat Battle cannot run from a fresh copy.

## Problems and ideas

Open an issue and say which tool, which version, your game window size, and what you expected. For Secret Shop, attach the file made by
**Create bug report** (*History* tab). Screenshots can show your player name: check them before you post. For security problems see
[SECURITY.md](SECURITY.md).

## Disclaimer

- This is an unofficial, fan-made project. It is **not affiliated with, endorsed by or supported by** Smilegate, Super Creative, STOVE or
  Steam. *Epic Seven*, its characters (including Arky) and all related names and images belong to their owners. The logo is an own drawing.
- Automation tools may violate the game's Terms of Service. The publisher may **suspend or permanently ban** accounts that use them. No
  setting in these tools prevents that. **You alone decide whether to use them and accept that risk.**
- The software is provided **"as is", without warranty of any kind**. The authors are not liable for any loss or damage, including account
  suspension or ban and loss of Skystone, gold, items or other in-game resources.
- The game can change at any time and make a tool misbehave. Watch the first runs, set limits, and stop if anything looks wrong.

## License

MIT, see [LICENSE](LICENSE). The licence covers the code of this project, not the game's names and images.
