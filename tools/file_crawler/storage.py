"""Small durable state store for file discovery runs."""
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


class Store:
    def __init__(self, path):
        self.path = str(Path(path))
        self._db = sqlite3.connect(self.path, timeout=10, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.executescript("""
            CREATE TABLE IF NOT EXISTS results (
              id INTEGER PRIMARY KEY, search_term TEXT NOT NULL, hosting_site_url TEXT NOT NULL,
              date_uploaded TEXT, file_url TEXT NOT NULL, date_source TEXT, found_at TEXT NOT NULL,
              UNIQUE(search_term, file_url)
            );
            CREATE TABLE IF NOT EXISTS config (key TEXT PRIMARY KEY, value TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS frontier (
              url TEXT PRIMARY KEY, search_term TEXT NOT NULL DEFAULT '', depth INTEGER NOT NULL DEFAULT 0,
              state TEXT NOT NULL DEFAULT 'queued', attempts INTEGER NOT NULL DEFAULT 0, queued_at TEXT NOT NULL
            );
        """)
        # A process interruption must not strand its in-flight URLs permanently.
        self._db.execute("UPDATE frontier SET state='queued' WHERE state='running'")
        self._db.commit()

    def close(self):
        self._db.close()

    def results(self, limit=200):
        rows = self._db.execute("SELECT id, search_term, hosting_site_url, date_uploaded, file_url, date_source, found_at FROM results ORDER BY id DESC LIMIT ?", (max(1, int(limit)),)).fetchall()
        return [dict(row) for row in rows]

    def add_result(self, result):
        fields = ("search_term", "hosting_site_url", "date_uploaded", "file_url", "date_source", "found_at")
        row = {key: result.get(key, "") for key in fields}
        row["found_at"] = row["found_at"] or datetime.now(timezone.utc).isoformat()
        cur = self._db.execute("INSERT OR IGNORE INTO results(search_term,hosting_site_url,date_uploaded,file_url,date_source,found_at) VALUES(:search_term,:hosting_site_url,:date_uploaded,:file_url,:date_source,:found_at)", row)
        self._db.commit()
        return cur.rowcount == 1

    def purge_results(self):
        with self._db:
            count=self._db.execute('SELECT COUNT(*) FROM results').fetchone()[0]
            self._db.execute('DELETE FROM results')
        return count

    def set_config(self, config):
        self._db.execute("INSERT INTO config(key,value) VALUES('crawler',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (json.dumps(config),))
        self._db.commit()

    def get_config(self):
        row = self._db.execute("SELECT value FROM config WHERE key='crawler'").fetchone()
        return json.loads(row[0]) if row else {}

    def enqueue(self, url, search_term="", depth=0):
        # Completed pages are revisited on a later cycle, while queued/running work
        # retains its original queue position so the frontier stays fair.
        cur = self._db.execute("INSERT INTO frontier(url,search_term,depth,state,queued_at) VALUES(?,?,?,'queued',?) ON CONFLICT(url) DO UPDATE SET state='queued', queued_at=excluded.queued_at WHERE frontier.state='done'", (url, search_term, depth, datetime.now(timezone.utc).isoformat()))
        self._db.commit()
        return bool(cur.rowcount)

    def next_links(self, limit):
        rows = self._db.execute("SELECT url,search_term,depth FROM frontier WHERE state='queued' ORDER BY queued_at LIMIT ?", (limit,)).fetchall()
        if rows:
            self._db.executemany("UPDATE frontier SET state='running', attempts=attempts+1 WHERE url=?", [(r["url"],) for r in rows])
            self._db.commit()
        return [dict(r) for r in rows]

    def finish_link(self, url, retry=False):
        self._db.execute("UPDATE frontier SET state=? WHERE url=?", ("queued" if retry else "done", url))
        self._db.commit()
