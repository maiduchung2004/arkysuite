# Install Arkysuite on an iPhone

**English** | [Tiếng Việt](docs/IPHONE.vi.md)

The iPhone app has [Secret Shop](secret-shop/README.md), [Auto Repeat Battle](auto-repeat-battle/README.md),
[Artena's Idle Forge](idle-forge/README.md) and [Auto Labyrinth](auto-labyrinth/README.md) (work in progress). It is installed from a
Windows PC.

## 1. Risks

- **Your game account may be suspended or banned for good.** Automating Epic Seven may break the game's Terms of Service. Nothing can
  make it safe; you use it at your own risk.
- Arkysuite is made by a player. It is not made or approved by Smilegate.
- You must turn on **Developer Mode**, which makes the iPhone less secure. Turn it off when you stop using Arkysuite (section 7).
- You must type your Apple ID into Sideloadly, a third-party program. If you do not like that, use a second Apple ID.

If you do not accept these risks, do not install it.

## 2. What you need

- An iPhone with iOS 18 or later. iPads are not supported.
- A Windows 10 or 11 PC with internet, and a USB cable that carries data.
- A free Apple ID.
- Epic Seven in English, already signed in.

The app runs on the iPhone without the PC. But you need the PC again **every 7 days** and **each time the iPhone restarts**
(section 5).

## 3. Install

Follow the steps in this order.

### Step 1. Prepare the PC (only once)

1. Download `Arkysuite.ipa` from the [Releases page](https://github.com/maiduchung2004/arkysuite/releases/latest), under **Assets**.
   Do not unzip it.
2. Install [iTunes](https://www.apple.com/itunes/download/win64), then iCloud with the link on the
   [Sideloadly page](https://sideloadly.io/). Use these web downloads, not the Microsoft Store versions.
3. Install [Sideloadly](https://sideloadly.io/).
4. Install [Python](https://www.python.org/downloads/windows/). Then open **PowerShell** from the Start menu, paste this line and
   press Enter:

```powershell
py -m pip install -U pymobiledevice3
```

### Step 2. Install the app

1. Unlock the iPhone, connect the cable to the PC and tap **Trust** on the iPhone.
2. Open Sideloadly, choose your iPhone and drag `Arkysuite.ipa` into it.
3. Enter your Apple ID and click **Start**. Enter the password and the verification code if asked.
4. Wait until Sideloadly says it is done. Do not open the app yet.

Do not tick **Remove App Extensions** in Sideloadly: the tool cannot run with it.

### Step 3. Allow the app to run

1. On the iPhone, open **Settings > General > VPN & Device Management**, tap your Apple ID and choose **Trust**.
2. Open **Settings > Privacy & Security > Developer Mode**, turn it on and let the iPhone restart.
3. Unlock the iPhone, confirm and enter your passcode.

### Step 4. Load the developer package

This is a package from Apple that the tool needs to read the screen and tap. Unlock the iPhone, connect the cable, then run this in
PowerShell:

```powershell
py -m pymobiledevice3 mounter auto-mount
```

If it shows no error, it is done. You can disconnect the cable.

## 4. First run

1. Open Epic Seven and go to the **Secret Shop**.
2. Open **Arkysuite**, choose the items to buy and set **Max refreshes** to `1`. An empty field means no limit.
3. Tap **Start**. The app switches to the game by itself. If the iPhone asks for your passcode, enter it.

If the tool refreshes once, then goes back to Arkysuite and shows the result, everything is set up.

To use another tool, tap **☰** at the top left, choose the tool, open its screen in the game, then tap **Start**.

**To stop:** swipe to the Home Screen, or hold both volume buttons at the same time.

**For long runs:** set **Settings > Display & Brightness > Auto-Lock** to **Never**, because the run stops when the iPhone locks. Turn
off **Low Power Mode**: only Secret Shop starts with it on. Auto Labyrinth stops after 30 minutes.

## 5. When you need the PC again

| When | What to do |
|---|---|
| Every 7 days | Repeat **step 2** with the same Apple ID |
| The iPhone was restarted | Repeat **step 4** |
| A new version is out | Download the new file and repeat **step 2** |

Close Arkysuite completely before you install it again. Do not delete the old app: that also deletes your settings and history.

## 6. Common problems

| Problem | What to do |
|---|---|
| Sideloadly does not see the iPhone | Unlock the iPhone, tap **Trust**, try another cable or USB port, restart the PC |
| An error that mentions Anisette | Choose **Local Anisette** in Sideloadly's **Advanced Options** |
| The install stops at 83% | Close Arkysuite completely on the iPhone, then install again |
| Too many apps | A free Apple ID allows only 3 apps installed this way: delete one |
| No App IDs left | Wait a few days: Apple allows only 10 new ones in 7 days |
| The developer is not trusted | Repeat point 1 of step 3; the iPhone must be online |
| There is no **Developer Mode** | Connect the cable, run `py -m pymobiledevice3 amfi reveal-developer-mode`, then open Settings again |
| The app does not open after a few days | The 7 days are over: repeat **step 2** |
| **Could not load XCTest (DDI not mounted?)** | The iPhone was restarted: repeat **step 4**, then swipe Arkysuite away and open it again |
| You tap **Start** and nothing happens in the game | Set the game to English and open the screen the tool needs first, for example the **Secret Shop** |
| The game closes during a run | Open the game again, go back to the screen the tool needs, then tap **Start** in Arkysuite |

Something else? See [Problems and ideas](SUPPORT.md).

## 7. Uninstall

1. Delete Arkysuite like any other app.
2. Turn off **Developer Mode**, then restart the iPhone.
