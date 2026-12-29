# Problems and ideas

**English** | [Tiếng Việt](docs/SUPPORT.vi.md)

How to report a problem or send an idea for [Arkysuite](README.md). For security problems, see [SECURITY.md](SECURITY.md).

## Send from the app

Click the **bug icon** in the top right corner of a tool (on PC it opens a menu with **Report a problem…** and **Send
feedback…**; in the phone apps, the bug button in the top bar, then **Report a problem** or **Send feedback**). When a PC tool
stops because of an error, the Arkysuite window also shows **Report this problem** next to **Start**.

- **Report a problem**: write a short summary (required) and, if you like, what happened. **Attach the report file** is ticked:
  it adds logs, settings and device info, with your Windows user name, computer name and folders replaced by `<…>`
  (**Show** lets you read the technical details first). **Add game screenshots** is ticked
  too: these are pictures of the game around the stop, and they can show player names. Untick it to leave them out. The file for
  GitHub never has pictures.
- **Send feedback**: one box for your idea.
- **Email for a reply** is optional.
- **Leaderboard nickname** is optional (up to 40 characters). If your report or idea is credited, this nickname appears on the [contributor leaderboard](https://arkysuite-feedback.maiduchung2004.workers.dev/leaderboard).

Press **Send**: the report goes straight to the developer over HTTPS (`arkysuite-feedback.maiduchung2004.workers.dev`), is not
public, and is deleted after 90 days. You get a reference such as `K7P2-9QXD`. Nothing is sent before you press **Send**.
Once sent, it cannot be taken back. If sending fails, what you wrote stays in the window: press **Send again** or use the GitHub link.
If the report file cannot be created, nothing is sent: press **Send again**, or untick the file to send only the text.

### Draft Helper pictures

Draft Helper adds pictures of recorded drafts only if you tick *Add recorded draft pictures (both players' names hidden)*, or if you open
them with **View pictures** when it asks after a match. One report has at most 6. The report also has the draft these pictures belong to
(heroes, bans and who picks first), and what the tool was unsure about or you corrected or chose in them.

- **What is covered:** the whole picture except the heroes, the pre-bans, the turn text, the clock and the rank. The names, clans and
  portraits of both players are covered. A picture where this cannot be done is left out. A game message on top of the heroes is not
  covered, so look at each picture. **Send** works only after you have seen all of them, and you can remove any.
- **Not anonymous:** even with the names covered, the match can still be found in the official match history by its heroes.
- **How long it is kept:** the copy on the server is deleted after 90 days. The developer may keep useful pictures, with the names
  covered, as private samples.
- **GitHub:** the file for a public report never has Draft Helper pictures.

Keep the reference. **Check status** (after sending) or **Check a report…** (in the bug button's menu on PC, the top-right menu on
Android and iPhone) opens a page that shows whether the report was received, is being worked on, needs more information or was handled, and any
public reply. Anyone with the reference can see this page, but it never shows what you wrote or your email.

## On GitHub (public)

**Report publicly on GitHub** in the same window opens a GitHub issue with the technical details filled in (needs a free GitHub
account). On PC, the report file is saved and its folder opened so you can attach it; on Android, it is saved to **Downloads**. On
iPhone, only the form opens. You can also start from the
[report page](https://maiduchung2004.github.io/arkysuite/report/).
