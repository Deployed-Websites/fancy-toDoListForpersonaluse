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

## Storage (JSON)
| file | content |
|---|---|
| `tasks.json` | tasks (status, progress %, optional manual urgency) |
| `history.json` | change log used for charts and undo |
| `notes.json` | notes per project / stage / task |
| `backups/` | automatic snapshot before every change (restore from the Activity tab) |

These are git-ignored because they are personal. A missing `tasks.json` starts as an empty list.

## Archive
The original Django + React version (hosted on Render) is preserved unchanged on the branch
`archive/old-framework`.
