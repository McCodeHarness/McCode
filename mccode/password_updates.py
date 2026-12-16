"""Small, local-only password update helpers for the desktop prompt."""
from . import vault


_CANDIDATE_FIELDS = ("id", "label", "account", "username", "url")


def _site(url):
    return vault.origin(str(url))


def _password_items(items, site):
    return [
        item for item in items
        if item.get("kind") == "password" and _site(item.get("url", "")) == site
    ]


def _username(items, username):
    """Resolve the prompt's username without changing the stored value."""
    requested = str(username or "").strip()
    if requested:
        return requested

    nonempty = {str(item.get("username", "")).strip() for item in items}
    nonempty.discard("")
    if len(nonempty) == 1:
        return next(iter(nonempty))
    if not nonempty:
        return ""
    raise ValueError("More than one saved username matches this website")


def _matches(items, username):
    selected_username = _username(items, username)
    return [
        item for item in items
        if str(item.get("username", "")).strip() == selected_username
    ]


def candidates(url, username, password):
    """Return safe metadata for login records eligible for a password prompt."""
    submitted = str(password or "")
    if not submitted:
        raise ValueError("Password is empty")
    site = _site(url)
    with vault.LOCK:
        matched = _matches(_password_items(vault.read(), site), username)
        if any(item.get("password") == submitted for item in matched):
            return []
        return [{field: item.get(field, "") for field in _CANDIDATE_FIELDS} for item in matched]


def update(id, url, username, password, expected_password=None):
    """Change only a selected existing password record and return safe metadata."""
    submitted = str(password or "")
    if not submitted:
        raise ValueError("Password is empty")
    site = _site(url)
    with vault.LOCK:
        items = vault.read()
        matched = _matches(_password_items(items, site), username)
        selected = next((item for item in matched if item.get("id") == id), None)
        if selected is None:
            raise ValueError("Saved login does not exactly match this website and username")
        if expected_password is not None and selected.get("password") != expected_password:
            raise ValueError("Saved password changed before this update")
        selected["password"] = submitted
        vault.write(items)
        return vault.public(selected)
