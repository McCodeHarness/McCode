"""bot_roster.py — named bot definitions stored in a caller-supplied SQLite connection.

Standard library only. No global paths: every function takes the caller's
sqlite3.Connection as its first argument. No credentials are ever stored;
the schema has no credential columns and validation rejects credential-like
fields.
"""

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone

SCHEMA = """
CREATE TABLE IF NOT EXISTS bot_roster (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    name_key TEXT NOT NULL UNIQUE,
    role TEXT NOT NULL DEFAULT '',
    instructions TEXT NOT NULL DEFAULT '',
    model_profile_id TEXT NOT NULL,
    allowed_builtin_tools TEXT NOT NULL DEFAULT '[]',
    allowed_mcp_servers TEXT NOT NULL DEFAULT '[]',
    is_manager INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS bot_roster_name_key ON bot_roster(name_key);
CREATE INDEX IF NOT EXISTS bot_roster_is_manager ON bot_roster(is_manager);
"""

# Keys we refuse to accept anywhere in bot definitions. There is deliberately
# no column for these; this denylist is defence-in-depth for update() input.
CREDENTIAL_KEYS = {
    "api_key", "apikey", "secret", "password", "passwd", "token",
    "access_token", "refresh_token", "credentials", "private_key",
}

_EDITABLE_FIELDS = {
    "name", "role", "instructions", "model_profile_id",
    "allowed_builtin_tools", "allowed_mcp_servers", "is_manager",
}


class RosterError(Exception):
    """Base error for bot roster operations."""


class ValidationError(RosterError, ValueError):
    """Input failed validation."""


class NotFoundError(RosterError):
    """No bot with the given ID."""


class DuplicateNameError(RosterError):
    """A bot with the same name (ignoring case) already exists."""


class ManagerError(RosterError):
    """Operation violates the single-manager invariant."""


def init_schema(conn):
    """Create the roster table if missing. Repeatable; never drops anything,
    so unrelated tables in the same database are preserved."""
    conn.executescript(SCHEMA)
    conn.commit()
    return conn


def _now():
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def _transaction(conn):
    """SQLite transaction helper that does not close caller-owned connections."""
    try:
        yield conn
    except Exception:
        conn.rollback()
        raise
    else:
        conn.commit()


def _check_no_credentials(data):
    for key in data:
        if key.lower().strip() in CREDENTIAL_KEYS:
            raise ValidationError(f"credential-like field {key!r} is never stored")


def _validate_name(name):
    if not isinstance(name, str) or not name.strip():
        raise ValidationError("name must be a non-empty string")
    if len(name) > 200:
        raise ValidationError("name must be at most 200 characters")
    return name.strip()


def _validate_str(value, field, allow_empty=True):
    if not isinstance(value, str):
        raise ValidationError(f"{field} must be a string")
    if not allow_empty and not value.strip():
        raise ValidationError(f"{field} must be a non-empty string")
    return value


def _validate_str_list(value, field):
    if not isinstance(value, (list, tuple)):
        raise ValidationError(f"{field} must be a list of strings")
    out = []
    for item in value:
        if not isinstance(item, str) or not item.strip():
            raise ValidationError(f"{field} entries must be non-empty strings")
        item = item.strip()
        if item not in out:
            out.append(item)
    return out


def _row_to_dict(row):
    return {
        "id": row["id"],
        "name": row["name"],
        "role": row["role"],
        "instructions": row["instructions"],
        "model_profile_id": row["model_profile_id"],
        "allowed_builtin_tools": json.loads(row["allowed_builtin_tools"]),
        "allowed_mcp_servers": json.loads(row["allowed_mcp_servers"]),
        "is_manager": bool(row["is_manager"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _get_row(conn, bot_id):
    row = conn.execute(
        "SELECT * FROM bot_roster WHERE id = ?", (bot_id,)
    ).fetchone()
    if row is None:
        raise NotFoundError(f"no bot with id {bot_id!r}")
    return row


def create_bot(conn, name, model_profile_id, role="", instructions="",
               allowed_builtin_tools=None, allowed_mcp_servers=None,
               is_manager=False):
    """Create a bot and return its full record. The generated ID is stable
    and never changes. Names must be unique ignoring case."""
    name = _validate_name(name)
    model_profile_id = _validate_str(model_profile_id, "model_profile_id", allow_empty=False)
    role = _validate_str(role, "role")
    instructions = _validate_str(instructions, "instructions")
    tools = _validate_str_list(allowed_builtin_tools or [], "allowed_builtin_tools")
    servers = _validate_str_list(allowed_mcp_servers or [], "allowed_mcp_servers")
    bot_id = uuid.uuid4().hex
    now = _now()
    try:
        with _transaction(conn):  # single transaction: insert + manager exclusivity
            if is_manager:
                conn.execute("UPDATE bot_roster SET is_manager = 0 WHERE is_manager != 0")
            conn.execute(
                """INSERT INTO bot_roster
                   (id, name, name_key, role, instructions, model_profile_id,
                    allowed_builtin_tools, allowed_mcp_servers, is_manager,
                    created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (bot_id, name, name.casefold(), role, instructions,
                 model_profile_id, json.dumps(tools), json.dumps(servers),
                 1 if is_manager else 0, now, now),
            )
    except sqlite3.IntegrityError as exc:
        if "name_key" in str(exc) or "UNIQUE" in str(exc):
            raise DuplicateNameError(f"a bot named {name!r} already exists") from exc
        raise
    return get_bot(conn, bot_id)


def get_bot(conn, bot_id):
    """Fetch one bot by ID. Raises NotFoundError if absent."""
    return _row_to_dict(_get_row(conn, bot_id))


def find_by_name(conn, name):
    """Fetch one bot by name, case-insensitively. Returns None if absent."""
    row = conn.execute(
        "SELECT * FROM bot_roster WHERE name_key = ?", (name.strip().casefold(),)
    ).fetchone()
    return _row_to_dict(row) if row else None


def list_bots(conn):
    """Return all bots ordered by name (case-insensitive)."""
    rows = conn.execute(
        "SELECT * FROM bot_roster ORDER BY name_key"
    ).fetchall()
    return [_row_to_dict(r) for r in rows]


def get_manager(conn):
    """Return the designated manager bot, or None if no manager is set."""
    row = conn.execute(
        "SELECT * FROM bot_roster WHERE is_manager != 0"
    ).fetchone()
    return _row_to_dict(row) if row else None


def update_bot(conn, bot_id, **fields):
    """Transactionally update editable fields of a bot. Unknown or
    credential-like keys are rejected. Setting is_manager=True atomically
    clears the flag on every other bot."""
    if not fields:
        raise ValidationError("no fields to update")
    unknown = set(fields) - _EDITABLE_FIELDS
    if unknown:
        raise ValidationError(f"unknown or read-only fields: {sorted(unknown)}")
    _check_no_credentials(fields)
    _get_row(conn, bot_id)  # raises NotFoundError early

    validated = {}
    if "name" in fields:
        validated["name"] = _validate_name(fields["name"])
    if "role" in fields:
        validated["role"] = _validate_str(fields["role"], "role")
    if "instructions" in fields:
        validated["instructions"] = _validate_str(fields["instructions"], "instructions")
    if "model_profile_id" in fields:
        validated["model_profile_id"] = _validate_str(
            fields["model_profile_id"], "model_profile_id", allow_empty=False)
    if "allowed_builtin_tools" in fields:
        validated["allowed_builtin_tools"] = json.dumps(
            _validate_str_list(fields["allowed_builtin_tools"], "allowed_builtin_tools"))
    if "allowed_mcp_servers" in fields:
        validated["allowed_mcp_servers"] = json.dumps(
            _validate_str_list(fields["allowed_mcp_servers"], "allowed_mcp_servers"))
    if "is_manager" in fields:
        validated["is_manager"] = 1 if fields["is_manager"] else 0
    if "name" in validated:
        validated["name_key"] = validated["name"].casefold()
    validated["updated_at"] = _now()

    assignments = ", ".join(f"{k} = ?" for k in validated)
    values = list(validated.values()) + [bot_id]
    try:
        with _transaction(conn):  # atomic: manager demotion + update commit or roll back together
            if validated.get("is_manager"):
                conn.execute(
                    "UPDATE bot_roster SET is_manager = 0 WHERE is_manager != 0 AND id != ?",
                    (bot_id,))
            conn.execute(f"UPDATE bot_roster SET {assignments} WHERE id = ?", values)
    except sqlite3.IntegrityError as exc:
        if "name_key" in str(exc) or "UNIQUE" in str(exc):
            raise DuplicateNameError(
                f"a bot named {fields.get('name')!r} already exists") from exc
        raise
    return get_bot(conn, bot_id)


def set_manager(conn, bot_id):
    """Designate a bot as the manager, atomically clearing any previous one."""
    _get_row(conn, bot_id)
    with _transaction(conn):
        conn.execute("UPDATE bot_roster SET is_manager = 0 WHERE is_manager != 0")
        conn.execute(
            "UPDATE bot_roster SET is_manager = 1, updated_at = ? WHERE id = ?",
            (_now(), bot_id))
    return get_bot(conn, bot_id)


def clear_manager(conn):
    """Remove the manager designation without deleting any bot."""
    with _transaction(conn):
        conn.execute("UPDATE bot_roster SET is_manager = 0 WHERE is_manager != 0")


def delete_bot(conn, bot_id):
    """Delete a bot. Raises ManagerError if it is the designated manager —
    replace the manager with set_manager() or clear it with clear_manager()
    first. Raises NotFoundError if absent."""
    row = _get_row(conn, bot_id)
    if row["is_manager"]:
        raise ManagerError(
            "cannot delete the designated manager; replace it with "
            "set_manager() or clear it with clear_manager() first")
    with _transaction(conn):
        conn.execute("DELETE FROM bot_roster WHERE id = ?", (bot_id,))
