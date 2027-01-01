# Auto Arena

Auto Arena supports **NPC** (NPC Challenge) and **Players** (Opponents) modes on the Steam / STOVE client and BlueStacks 5. It was tested with BlueStacks 5, not yet in a real run on Steam / STOVE. Choose a mode in Auto Arena, open the matching tab in Epic Seven, set the limits, then press **Start**. On BlueStacks any landscape resolution from 960 × 540 works; 1920 × 1080 or 1280 × 720 is still a good choice.

- **NPC:** runs the NPC Challenge tab (always fights slot 3) and enables Auto on battle entry.
- **Players:** picks randomly from your selected eligible opponent slots (numbered 1 to 3, top to bottom), skips lost opponents, resets after a win, supports an optional opponent hero filter (Pick or Avoid up to 4 heroes with match count and Keep win streak), and uses free Refresh or optional Gold / cooldown refresh.

Leave a battle or time limit blank for no limit. **Stop after losing (battles)** counts consecutive losses in Players mode only. Leave it blank to disable it.

Enable **Quick Battle** to use available Quick Match chances first. When they run out, the tool switches to normal battles until it reaches **Battles** or another stop condition. **Buy flags** is off by default. Each pack of 5 flags costs 100 Friendship Points while the game offers it (once a day), then 30 Skystone. **Max flags** counts both and defaults to 5. The highest Skystone cost beside the field updates as you type. Leaving the field or pressing **Start** rounds the limit down to a multiple of 5 (12 becomes 10, at most 60 Skystone). Set it to 0 to prevent purchases. **Enabling purchases with a blank limit can spend all your Skystone.**

Press **Esc** or **Stop** to stop a run. The Log and History tabs show the outcome. In *History*, select one run to press **Report**, or delete runs with **Delete** (Delete key or right-click), **Delete all** (asks first) and **Undo** (Ctrl+Z). Run logs and screenshots are kept on disk; deleting is off while the tool runs. **Open data folder** opens the tool's folder.

For source development, run `run.bat` from this folder. Run `python tests/run_tests.py` in the tool's Python environment. Keep calibration screenshots local.

[Tiếng Việt](docs/README.vi.md)
