# Personal task dashboard

Task dashboard with charts, projects, urgency, notes, undo/restore and PDF/Word/LLM export.
It runs in two separate places that never write to each other.

| | Local tray app | Deployed site (GitHub Pages) |
|---|---|---|
| Data lives in | JSON files next to the code (git-ignored) | a Supabase database, behind a login |
| Needs | Python | nothing, just a browser |
| Login | none (127.0.0.1 only) | email + password |
| Export | PDF, Word, Markdown, JSON | Markdown, JSON, Print / Save as PDF |

The repo is meant to hold code only. `tasks.json` and `shared-*.json` are leftovers from the earlier GitHub-sync design and are being removed, history included.

## Local tray app
```
pip install -r requirements.txt
python tray.py        # tray icon: Open / Close dashboard, Start / Stop server, Pull latest from GitHub
```
or double-click `Start-Dashboard.bat`. Dashboard: http://127.0.0.1:8765. It never opens by itself.
`autostart.vbs` can be copied into the Windows Startup folder to start it at login (after a 90 s delay).

Files it creates (all git-ignored): `tasks.local.json`, `history.json`, `notes.json`, `backups/`, `default.local.json`,
`config.local.json`. `config.local.json` holds your private project descriptions, plans and urgency rules
(`desc`, `plan`, `projectRules`, `urgRules`, `urgStage`); without it the dashboard still works, just without that text.
On start (and from the tray menu) it runs `git pull --ff-only`, so the code stays current without touching your data.

## Deployed site
Open the page and sign in. Your tasks, notes, activity history, default list and settings come from the database.

- **Speed and offline:** this browser keeps an **encrypted** copy (AES-GCM). The key is derived from your sign-in password
  (PBKDF2, 250,000 rounds) and is never stored, so while you are signed out nothing in browser storage is readable.
  The session token is held in memory only.
- **Locking:** the page locks itself after 15 minutes without activity and wipes memory and the screen. Sign in again to continue.
  **Activity -> Sync** has *Lock now* and *Sign out and erase this device*.
- **Staying current:** it syncs about 1.5 s after an edit, refreshes about every 10 s, and on tab focus or reconnect.
  Hiding or closing the tab sends the last edits straight away (best effort; anything unsent is kept for next time).
- **Offline:** edits are saved on the device and sent when the connection returns.
- **No silent overwrites:** each edit is checked against the version the database last reported. If that task changed somewhere
  else first, your edit is rolled back to the database's version and you are told. Writes go up in one request.
- **Security policy:** a strict Content-Security-Policy allows only the page's own script (pinned by hash) and requests to the
  database. After editing the script in `index.html`, run `python csp.py` to re-pin the hash.
- **Deleting:** soft delete. Deleted tasks sit in **Activity -> Recently deleted** for 7 days, can be restored, then are removed for good.
- **Default list:** **Activity -> Default list** saves the current tasks as your default and **Revert to default** restores it.
- **Undo and redo:** every action has Undo, the toast after an undo offers Redo, and bigger actions save a restore point first.
- **Phones and tablets:** the layout adapts below 900 px and 700 px.

### Database setup (one time)
1. Create a Supabase project (free tier). Under Authentication, create your user and turn **off** public sign-ups.
2. Run the SQL setup script once in the SQL editor. It creates the tables, row-level security (each row belongs to one user),
   grants, the `keepalive` table and a server-side timestamp trigger.
3. Put the Project URL and the *publishable/anon* key in `index.html` (`SB_URL`, `SB_KEY`). These are meant to be public;
   row-level security is what protects the data. Never put a `service_role` key or the database password anywhere in this repo.

### Keep-alive
`.github/workflows/supabase-keepalive.yml` reads one row of `keepalive` every 3 days so the free-tier project is not paused.
It needs the repository secrets `SUPABASE_URL` and `SUPABASE_ANON_KEY`. Run it by hand from the Actions tab to check it.
GitHub disables scheduled workflows in a public repo after 60 days with no repository activity; re-enable it if that happens.

## Archive
The original Django + React version (hosted on Render) is preserved on the branch `archive/old-framework`.
