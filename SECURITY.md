# Security

Arkysuite runs on your PC or phone only. It has no accounts and never asks for a password. Usage statistics and program errors are never sent before you agree: after your first run the app asks once, with both boxes ticked, and you can untick them. If you agree to usage statistics, only a random installation ID, date, tool name, platform and version are sent over HTTPS (no game data, screenshots, logs or account details). If you agree to sending errors automatically, only the error type, its place in the code, tool name, platform and version are sent, and deleted after 90 days. In-app bug reports and feedback are sent only when you press Send, over HTTPS to `arkysuite-feedback.maiduchung2004.workers.dev`, kept for 90 days, and read only by the developer. Once sent, a report cannot be taken back. Anyone who has a report's reference can see its status and the developer's public reply, never what you wrote.

While update messages are on, the app also reads the developer's notices from the same address. That request carries no ID and no data about you.

Draft Helper keeps pictures of recorded drafts on your PC. They are sent only if you add them to a report, look at them and press Send, and both players' names are covered first. A report with pictures is not anonymous: the match can still be found by its heroes. The developer may keep useful pictures, with the names covered, as private samples after the 90 days.

**Download it only from the Releases page of this repository** and compare `(Get-FileHash Arkysuite-Setup.exe).Hash` (or the hash of `Arkysuite.apk`) with the SHA-256 shown next to the file on that page. Copies from other
places may have been changed.

**To report a problem** (a vulnerability, a suspicious copy, or anything in this repository that should not be here), use
*Security → Report a vulnerability* if it is available, or open an issue that says only that you found a problem and how to reach you.
Please do not post details that could be misused before there is a fix.

Only the newest release is supported.
