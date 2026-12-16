"""Durable, opt-in Google Sheets delivery for file crawler results.

Google's Values API is used directly so this module has no dependency on the
Google API discovery client.  ``google-auth`` is deliberately imported only
when a configured sink is actually used.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import sqlite3
import time
from pathlib import Path
from typing import Any
from urllib.parse import quote
import re


HEADERS = ["search term", "hosting site URL", "date uploaded", "link to file for download"]
SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]
_BASE = "https://sheets.googleapis.com/v4/spreadsheets"


def _dpapi_json(path: Path) -> dict:
    """Read the explicitly selected local OAuth token without exposing it."""
    try:
        import win32crypt
        raw = win32crypt.CryptUnprotectData(path.read_bytes(), None, None, None, 0)[1]
        payload = json.loads(raw.decode("utf-8"))
    except Exception as exc:
        raise RuntimeError("Could not decrypt the Google OAuth token. Reconnect Google Sheets for this Windows user.") from exc
    if not isinstance(payload, dict):
        raise RuntimeError("The decrypted Google OAuth token is invalid. Reconnect Google Sheets.")
    return payload


class SheetsSink:
    """Append crawler rows with a SQLite outbox and conservative retry rules."""

    def __init__(self, settings: dict, journal_path: Path):
        self.settings = dict(settings or {})
        self.journal_path = Path(journal_path)
        self.journal_path.parent.mkdir(parents=True, exist_ok=True)
        self.status: dict[str, Any] = {"enabled": False, "state": "not configured",
                                        "message": "Add a Google Sheet URL and connect Google Sheets.",
                                        "queued": 0, "sent": 0, "error": None, "next_retry": 0.0}
        self._db = sqlite3.connect(self.journal_path)
        self._db.execute("""CREATE TABLE IF NOT EXISTS sheets_outbox (
            target TEXT NOT NULL, row_key TEXT NOT NULL, payload TEXT NOT NULL,
            created REAL NOT NULL, PRIMARY KEY (target, row_key))""")
        self._db.execute('CREATE TABLE IF NOT EXISTS sheets_skipped (target TEXT NOT NULL,row_key TEXT NOT NULL,PRIMARY KEY(target,row_key))')
        self._db.commit()

    @staticmethod
    def _spreadsheet_id(value: Any) -> str:
        text = str(value or "").strip()
        match = re.search(r"/spreadsheets/d/([A-Za-z0-9_-]+)", text)
        result = match.group(1) if match else text
        if not re.fullmatch(r"[A-Za-z0-9_-]{10,}", result):
            raise ValueError("spreadsheet_url must be a full Google Sheets URL or spreadsheet ID")
        return result

    @staticmethod
    def _key(result: dict) -> str:
        term = str(result.get("search_term", "")).strip()
        url = str(result.get("file_url", "")).strip()
        return hashlib.sha256((term + "\0" + url).encode("utf-8")).hexdigest()

    @staticmethod
    def _row(result: dict) -> list[str]:
        return [str(result.get(name, "") or "") for name in
                ("search_term", "hosting_site_url", "date_uploaded", "file_url")]

    def _queue(self, target: str, results: list[dict]) -> None:
        for result in results:
            if not isinstance(result, dict):
                continue
            payload = json.dumps({"key": self._key(result), "row": self._row(result)},
                                 ensure_ascii=False, separators=(",", ":"))
            key=self._key(result)
            self._db.execute("INSERT OR IGNORE INTO sheets_outbox(target,row_key,payload,created) SELECT ?,?,?,? WHERE NOT EXISTS (SELECT 1 FROM sheets_skipped WHERE target=? AND row_key=?)",
                             (target,key,payload,time.time(),target,key))
        self._db.commit()

    def purge(self, results: list[dict]) -> dict:
        """Discard pending delivery for this destination without deleting results."""
        sid=self._spreadsheet_id(self.settings.get('spreadsheet_url'))
        target=sid+'\0'+str(self.settings.get('worksheet') or 'Crawler results')
        count=self._count(target)
        # Include local rows not yet queued, so the next background sync cannot
        # refill the discarded backlog. Persist this decision across restarts.
        with self._db:
            self._db.execute('INSERT OR IGNORE INTO sheets_skipped SELECT target,row_key FROM sheets_outbox WHERE target=?',(target,))
            self._db.executemany('INSERT OR IGNORE INTO sheets_skipped(target,row_key) VALUES(?,?)',[(target,self._key(row)) for row in results])
            self._db.execute('DELETE FROM sheets_outbox WHERE target=?',(target,))
        self.status.update(enabled=True,state='purged',message=f'Pending sync purged ({count} queued rows). New results will sync normally.',queued=0,sent=0,error=None,next_retry=0.0,quota_failures=0)
        return dict(self.status)|{'purged':count}

    def _pending(self, target: str, limit: int | None = None) -> list[tuple[str, list[str]]]:
        query = "SELECT row_key,payload FROM sheets_outbox WHERE target=? ORDER BY created"
        if limit:
            query += " LIMIT " + str(int(limit))
        return [(key, json.loads(payload)["row"])
                for key, payload in self._db.execute(query, (target,)).fetchall()]

    def _remove(self, target: str, keys: list[str]) -> None:
        self._db.executemany("DELETE FROM sheets_outbox WHERE target=? AND row_key=?",
                             [(target, key) for key in keys])
        self._db.commit()

    def _count(self, target: str) -> int:
        return int(self._db.execute("SELECT COUNT(*) FROM sheets_outbox WHERE target=?", (target,)).fetchone()[0])

    def _build_session(self):
        path = self.settings.get("credentials_path")
        if not path:
            raise RuntimeError("Connect Google Sheets before syncing. A credentials_path is required; vaultcredential is not used automatically.")
        try:
            import google.auth
            from google.auth.transport.requests import AuthorizedSession
        except ImportError as exc:
            raise RuntimeError("Google Sheets delivery requires optional dependency google-auth") from exc
        try:
            credential_path = Path(path)
            if credential_path.suffix.lower() == ".dpapi":
                payload=_dpapi_json(credential_path)
                # These locally protected files are OAuth user credentials.
                # Use Google's type-specific loader rather than the generic ADC
                # loader, which is deprecated because it guesses credential type.
                if payload.get('type') not in (None, 'authorized_user') or not all(
                    payload.get(k) for k in ('client_id','client_secret','refresh_token')
                ):
                    raise RuntimeError("The saved Google OAuth token is not a complete authorized-user credential. Reconnect Google Sheets.")
                from google.oauth2.credentials import Credentials
                credentials = Credentials.from_authorized_user_info(payload, scopes=SCOPES)
            else:
                credentials, _ = google.auth.load_credentials_from_file(str(credential_path), scopes=SCOPES)
            return AuthorizedSession(credentials)
        except Exception as exc:
            if isinstance(exc, RuntimeError):
                raise
            raise RuntimeError("Could not load Google Sheets credentials from credentials_path") from exc

    async def _request(self, session, method: str, url: str, **kwargs):
        return await asyncio.to_thread(session.request, method, url, timeout=30, **kwargs)

    @staticmethod
    def _response(response) -> tuple[int, dict]:
        status = int(getattr(response, "status_code", 0))
        try:
            data = response.json()
        except Exception:
            data = {}
        return status, data if isinstance(data, dict) else {}

    @staticmethod
    def _request_error(operation: str, code: int, data: dict) -> RuntimeError:
        message = str(data.get("error", {}).get("message", ""))
        lowered = message.lower()
        if code == 403 and ("disabled" in lowered or "not been used" in lowered or "accessnotconfigured" in lowered):
            return RuntimeError("Google Sheets API is disabled for the credential project. Enable the Google Sheets API, then retry.")
        if code == 400:
            return RuntimeError(f"Google Sheets {operation} was rejected (400). Check the Sheet URL, worksheet name, and Google account access.")
        return RuntimeError(f"Google Sheets {operation} failed ({code}). Check the Sheet URL and Google account access, then retry.")

    async def _initialize(self, session, sid: str, tab: str) -> None:
        meta_url = f"{_BASE}/{quote(sid, safe='')}?fields=sheets.properties"
        response = await self._request(session, "GET", meta_url)
        code, data = self._response(response)
        if code < 200 or code >= 300:
            raise self._request_error("metadata request", code, data)
        names = {item.get("properties", {}).get("title") for item in data.get("sheets", [])}
        if tab not in names:
            response = await self._request(session, "POST", f"{_BASE}/{quote(sid, safe='')}:batchUpdate",
                                           json={"requests": [{"addSheet": {"properties": {"title": tab}}}]})
            code, _ = self._response(response)
            if code < 200 or code >= 300:
                raise self._request_error("worksheet creation", code, {})
        encoded_range = quote(f"'{tab}'!A1:D1", safe="")
        response = await self._request(session, "GET", f"{_BASE}/{quote(sid, safe='')}/values/{encoded_range}")
        code, data = self._response(response)
        if code < 200 or code >= 300:
            raise self._request_error("header read", code, data)
        values = data.get("values", [])
        existing = values[0] if values else []
        if existing and existing != HEADERS:
            raise RuntimeError("Google Sheets worksheet has a nonmatching header; refusing to overwrite it")
        if not existing:
            response = await self._request(session, "PUT", f"{_BASE}/{quote(sid, safe='')}/values/{encoded_range}",
                                           params={"valueInputOption": "RAW"},
                                           json={"majorDimension": "ROWS", "values": [HEADERS]})
            code, _ = self._response(response)
            if code < 200 or code >= 300:
                raise self._request_error("header write", code, {})

    async def _reconcile(self, session, sid: str, tab: str, target: str) -> int:
        encoded_range = quote(f"'{tab}'!A:D", safe="")
        response = await self._request(session, "GET", f"{_BASE}/{quote(sid, safe='')}/values/{encoded_range}")
        code, data = self._response(response)
        if code < 200 or code >= 300:
            raise self._request_error("reconciliation read", code, data)
        remote = {(str(row[0]), str(row[3])) for row in data.get("values", [])[1:] if len(row) >= 4}
        delivered = [key for key, row in self._pending(target) if (row[0], row[3]) in remote]
        if delivered:
            self._remove(target, delivered)
        return len(delivered)

    async def flush(self, results: list[dict]) -> dict:
        """Queue *results*, then append at most 25 acknowledged rows to Sheets."""
        try:
            sid = self._spreadsheet_id(self.settings.get("spreadsheet_url"))
            tab = str(self.settings.get("worksheet") or "Crawler results")
        except Exception as exc:
            self.status.update(enabled=False, state="not configured", message=str(exc), error=str(exc), queued=0)
            return dict(self.status)
        target = sid + "\0" + tab
        self._queue(target, results)
        self.status.update(enabled=True, state="syncing", message="Synchronizing saved crawler results.", error=None, sent=0, queued=self._count(target))
        now = time.time()
        if now < float(self.status.get("next_retry", 0)):
            self.status["error"] = "Google Sheets retry is deferred after quota response"
            self.status.update(state="waiting", message="Google Sheets quota retry is deferred; saved results remain queued.")
            return dict(self.status)
        try:
            session = self._build_session()
            await self._initialize(session, sid, tab)
            reconciled = await self._reconcile(session, sid, tab, target)
            pending = self._pending(target, 25)
            if pending:
                encoded_range = quote(f"'{tab}'!A:D", safe="")
                response = await self._request(session, "POST",
                    f"{_BASE}/{quote(sid, safe='')}/values/{encoded_range}:append",
                    params={"valueInputOption": "RAW", "insertDataOption": "INSERT_ROWS"},
                    json={"majorDimension": "ROWS", "values": [row for _, row in pending]})
                code, data = self._response(response)
                if code < 200 or code >= 300:
                    if code == 429:
                        self.status["next_retry"] = time.time() + min(300, 5 * 2 ** min(6, int(self.status.get("quota_failures", 0))))
                        self.status["quota_failures"] = int(self.status.get("quota_failures", 0)) + 1
                    raise self._request_error("append", code, data)
                self._remove(target, [key for key, _ in pending])
                self.status["sent"] = len(pending) + reconciled
            else:
                self.status["sent"] = reconciled
            self.status.update(queued=self._count(target), state="synced", message="Google Sheets acknowledged the current batch.", error=None, next_retry=0.0, quota_failures=0)
        except Exception as exc:
            self.status.update(state="error", message=str(exc), error=str(exc), queued=self._count(target))
        return dict(self.status)
