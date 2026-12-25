---
name: sync
description: Sync the goals from Obsidian to the dashboard, or publish changes to the page. Use when the user asks to sync, or has changed their goals, index.html, a theme, a locale or config.json.
---

1. Run `python3 konquer.py`. Show the user the lines about new and reworded goals. If a rewording looks like a different goal altogether, ask before publishing.
2. The dashboard's slug is in `config.json` under `artifact`.
3. If the goals have changed: upload `build/goals.json` with `upload_asset`, then run `python3 konquer.py published <url>` with the address it returned.
4. Write the documents with `db_write_files` (`op: set`). A document's path is the file's place under `build/` without `.json`, for example `datasets/goals`. Read each document's version first and send it as `ifVersion`. If only the goals have changed, `datasets/goals` is enough.
5. Before writing `files/index.html`, compare the published page with the previous build. If the user has edited it on the page itself, bring those edits into `index.html` first.

Never touch `data/users/`: it holds the user's quarters, stars and ticks.
Never commit `config.json`, `local/` or `build/`.
Write code, comments and documentation in English. Interface texts go in `locales/`, never in the code.
