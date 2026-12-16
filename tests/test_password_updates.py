import json
import pytest

from mccode import password_updates, store, vault


@pytest.fixture
def isolated_vault(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DATA", tmp_path)


def saved(**extra):
    item = {
        "kind": "password", "label": "Example", "account": "Personal",
        "url": "https://example.com/login", "username": " Person ",
        "password": "old-secret", "notes": "keep this", **extra,
    }
    return vault.put(item)


def test_candidates_are_safe_encrypted_metadata_and_suppress_same_password(isolated_vault):
    item = saved()
    result = password_updates.candidates("https://example.com/other", " Person ", "new-secret")
    assert result == [{"id": item["id"], "label": "Example", "account": "Personal", "username": " Person ", "url": "https://example.com/login"}]
    rendered = json.dumps(result)
    assert "old-secret" not in rendered and "new-secret" not in rendered
    assert b"old-secret" not in vault.path().read_bytes()
    assert password_updates.candidates("https://example.com", "Person", "old-secret") == []


def test_candidates_require_exact_origin_and_username_and_reject_ambiguous_blank(isolated_vault):
    saved(username="Alice")
    saved(username="Bob", url="https://example.com/other")
    assert password_updates.candidates("https://evil.example.com", "Alice", "new") == []
    assert password_updates.candidates("http://example.com", "Alice", "new") == []
    assert password_updates.candidates("https://example.com", "alice", "new") == []
    with pytest.raises(ValueError, match="More than one"):
        password_updates.candidates("https://example.com", "", "new")


def test_blank_username_resolves_one_account_or_blank_records(isolated_vault):
    one = saved(username=" sole ")
    assert password_updates.candidates("https://example.com", "", "new") == [{"id": one["id"], "label": "Example", "account": "Personal", "username": " sole ", "url": "https://example.com/login"}]
    vault.remove(one["id"])
    blank = saved(username="")
    assert password_updates.candidates("https://example.com", "", "new") == [{"id": blank["id"], "label": "Example", "account": "Personal", "username": "", "url": "https://example.com/login"}]


def test_update_only_changes_password_preserves_record_and_guards_staleness(isolated_vault):
    item = saved(id="stable-id", custom="not normally present")
    before = vault.read()[0].copy()
    returned = password_updates.update(item["id"], "https://example.com/path", "Person", "new-secret", expected_password="old-secret")
    after = vault.read()[0]
    assert after == {**before, "password": "new-secret"}
    assert returned == vault.public(after)
    with pytest.raises(ValueError, match="changed before"):
        password_updates.update(item["id"], "https://example.com", "Person", "another", expected_password="old-secret")


def test_update_rejects_mismatched_record_and_empty_password(isolated_vault):
    item = saved()
    with pytest.raises(ValueError, match="exactly match"):
        password_updates.update(item["id"], "https://evil.example.com", "Person", "new")
    with pytest.raises(ValueError, match="Password is empty"):
        password_updates.update(item["id"], "https://example.com", "Person", "")
