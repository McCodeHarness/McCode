# McCode File Scout

A local dashboard for continuous public-web file discovery and incremental Google Sheets delivery.

## Launch

Start the service from the workspace:

```powershell
.\.venv\Scripts\python.exe -m tools.file_crawler.server
```

Dashboard: **http://127.0.0.1:5127/**. It binds only to this PC. The service keeps working after its browser tab is closed, while the PC and process remain running. Stop a scan with the dashboard's Stop button. Relaunching the service resumes a scan that was active when it shut down.

Dependencies are listed in `requirements.txt`. Install them into the McCode venv if needed:

```powershell
.\.venv\Scripts\python.exe -m pip install -r .\tools\file_crawler\requirements.txt
```

## Search settings

- **Search terms:** optional, one per line. Blank searches use only the selected file types.
- **File types:** comma- or space-separated extensions, for example `pdf, iso, zip, csv`.
- **Same start/stop date:** a rolling last 24 hours, recalculated as scanning continues. The selected calendar date is a mode switch in this case; it does not select that historical day.
- **Different start/stop dates:** both calendar days are included, using America/New_York boundaries.
- **Upload/creation policy:** accepts explicit date evidence associated with the individual file. Unknown dates are excluded. A page's global creation date is not treated as every linked file's upload date.
- **Broader date policy:** can also use labeled publication/modification evidence, including an HTTP Last-Modified header. These are not presented as verified upload timestamps.
- **Web search:** Bing's public RSS search works without a key. DuckDuckGo HTML is also available and falls back to Bing when challenged. Brave uses an optional user-supplied Search API key, stored with Windows DPAPI.
- **Starting URLs:** optional pages to explore in addition to search results.
- **Repeat interval:** at least 60 seconds; default 300. Each cycle has a page budget and concurrency limit. Stop remains available during scans.

The crawler follows public HTTP(S) links, performs bounded metadata reads, respects robots restrictions, and does not solve access challenges or log into websites. It does not download complete files for storage. Google Drive preview filenames can identify file types, but an unknown upload date remains unknown. A Drive download URL may still be subject to its current sharing permission.

No crawler or search index can guarantee an exhaustive search of the entire internet. Search results, indexing coverage, available metadata, and site access determine which files can be discovered and dated.

## Google Sheets

The exact columns are:

| search term | hosting site URL | date uploaded | link to file for download |
|---|---|---|---|

The dashboard's **Connect Google & create sheet** action uses your desktop OAuth client in `data/google-client.json`. Google opens its normal authorization screen. Sign in with the configured account (`user@example.invalid` by default); the callback verifies that exact email before creating the spreadsheet. The application does not use or save the Google account password.

After authorization it creates **File Scout — discovered files**, with a **Crawler results** worksheet and these four headings. The OAuth refresh credential is stored encrypted in `data/file-crawler/google-token.dpapi`. Pending OAuth state is also encrypted and can survive a service restart for up to ten minutes.

The existing CRM client must permit the requested Sheets scope, have the Google Sheets API enabled, and accept the loopback redirect used by the application. If Google rejects that client, configure a suitable desktop OAuth client in the advanced settings rather than changing unrelated CRM files.

An existing spreadsheet and explicit service-account/authorized-user JSON file can be configured instead. A service account must have edit access to that spreadsheet. Existing nonmatching headings are not overwritten. Creating a sheet does not automatically make its contents public; its owner controls sharing.

Matching files are written to SQLite first. The Sheets sink appends up to 25 rows at a time with RAW input and keeps a durable outbox. It compares search-term/file-link pairs against remote rows before retrying an uncertain append. Quota failures back off; local results remain available. Changing the destination gives the new sheet its own delivery journal. CSV export remains available without a Google connection.

## Local files

- `.\data\file-crawler\crawl.sqlite3`: results, saved settings, and crawl frontier.
- `.\data\file-crawler\sheets-outbox.sqlite3`: Sheets delivery journal.
- `.\data\file-scout.stdout.log` and `.stderr.log`: server output. OAuth callback URLs are not written to access logs.
- `.\data\file-scout-dashboard.png`: dashboard validation image.

This is a standalone service beside McCode. It does not alter the compiled McCode harness or its model/MCP configuration.

## Verification

Run the focused checks:

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/test_file_crawler_engine.py tests/test_file_crawler_regressions.py tests/test_file_crawler_sheets.py tests/test_file_crawler_server.py
```

Tests cover real local HTTP crawling, date matching, stop/restart behavior, bounded reads, per-file date metadata, private-host exclusion, persistent deduplication, RAW Sheets appends, and uncertain-append reconciliation. Google write behavior is mocked until a user authorizes the actual account; a mock passing is not proof of a live Sheet update.

References: [Google Sheets append API](https://developers.google.com/workspace/sheets/api/reference/rest/v4/spreadsheets.values/append), [Google OAuth for installed applications](https://developers.google.com/identity/protocols/oauth2/native-app), [Brave Search API](https://api-dashboard.search.brave.com/app/documentation/web-search).


## Independent crawler windows

McCode's Crawler toolbar button opens a new standalone window at `/new` on every click. The first bot loads the single saved-settings profile. Further bots start with blank forms and independent crawl tasks, results, OAuth callbacks, CSV exports, and pending Sheets delivery queues. Reloading a bot's `/bots/<id>/` URL keeps its identity.

Start applies settings to the current bot. Save settings replaces `data/file-crawler/saved-settings.json`, the only reusable settings profile; it does not reconfigure other running bots. Search API keys remain in the shared encrypted credential store. New bots do not inherit search filters or a Sheet destination. Operational defaults apply if the blank interval/concurrency controls are left empty.

Bots keep running until their Stop button is used, even if their window is closed. The application imposes no three-window limit. Additional bots' saved result databases remain accessible after a service restart; their unsaved forms reopen blank. Only the primary bot resumes automatically with its runtime state.

Agents can use crawler actions `create` and `list`, then pass `instance_id` to `start`, `stop`, `status`, `results`, or `configure`. The `save` action explicitly replaces the shared profile.
