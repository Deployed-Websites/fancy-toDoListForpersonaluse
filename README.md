# Personal task dashboard

Local task dashboard with charts, projects, urgency, notes, undo/restore and PDF/Word/LLM export.
Data is stored in plain JSON files next to the code, no database or hosted server needed.

## Run
```
pip install -r requirements.txt
python tray.py        # tray icon: Open / Close dashboard, Start / Stop server
```
or double-click `Start-Dashboard.bat`. Dashboard: http://127.0.0.1:8765

`autostart.vbs` can be copied into the Windows Startup folder to launch at login (server starts after a 90 s delay).

## Two places, kept separate
| where | data | writes to |
|---|---|---|
| **Local** (tray app, `python tray.py`) | `tasks.local.json`, `history.json`, `notes.json`, `backups/` | only files on your machine (all git-ignored). Never touches the repo. |
| **Deployed** (GitHub Pages) | `tasks.json` in this repo | commits to `tasks.json` through the GitHub API once you add a token |

`tasks.local.json` is created from `tasks.json` the first time the local server starts.

### Deployed site: saving edits to the repo
GitHub Pages is static, so it cannot write files by itself. Open the **Activity** tab on the live site,
paste a fine-grained personal access token (this repository only, permission **Contents: Read and write**).
Then:
- tasks, notes and activity history are saved to `tasks.json`, `shared-notes.json` and `shared-history.json`
  about 30 s after your last change (one commit per file, not per edit) and right away when the tab is hidden or closed;
- saving merges with the repo copy first, so edits from two devices both survive and the newest change to a task wins;
- on load the site pulls the repo copy, unless that browser still has unsaved edits.

The token stays in that browser only. Without a token, edits stay in that browser (export/import buttons are on the same tab).

### Local tray app
Uses `tasks.local.json`, `history.json`, `notes.json`, `backups/` (all git-ignored) and never writes to the repo.
On start (and from the **Pull latest from GitHub** menu item) it runs `git pull --ff-only`, so the folder catches up with
edits saved from the deployed site without ever merging or overwriting your work. The result is in `pull.log`.

## Archive
The original Django + React version (hosted on Render) is preserved unchanged on the branch
`archive/old-framework`.
