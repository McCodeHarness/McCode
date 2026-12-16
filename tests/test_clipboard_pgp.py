"""Tests use disposable keys only. No normal user keyring is touched."""
from types import SimpleNamespace

import pytest

from mccode import clipboard_pgp as pgp


@pytest.fixture
def gpg_home(monkeypatch, tmp_path):
    try:
        pgp._gpg_executable()
    except RuntimeError:
        pytest.skip('GnuPG unavailable')
    monkeypatch.setattr(pgp, '_keyring_home', lambda: tmp_path)
    gpg = pgp._gpg

    def loopback(args, payload=b'', home=None):
        return gpg(['--pinentry-mode', 'loopback', '--passphrase', 'test-only', *args], payload, home)

    monkeypatch.setattr(pgp, '_gpg', loopback)
    try:
        yield tmp_path
    finally:
        pgp._stop_temporary_agent(tmp_path)


def test_key_import_and_notepad_round_trip(gpg_home, monkeypatch):
    uid = 'Disposable Test <test@example.invalid>'
    assert not pgp._gpg(['--quick-generate-key', uid, 'ed25519', 'sign', '1d']).returncode
    key = pgp.key_choices()['sign'][0][1]
    assert not pgp._gpg(['--quick-add-key', key, 'cv25519', 'encr', '1d']).returncode
    public = pgp._gpg(['--armor', '--export', key]).stdout
    private = pgp._gpg(['--armor', '--export-secret-keys', key]).stdout
    other = gpg_home / 'other'
    other.mkdir(mode=0o700)
    monkeypatch.setattr(pgp, '_keyring_home', lambda: other)
    try:
        assert pgp.import_key(public) == ('pub', key)
        assert not pgp.key_choices()['own']
        assert pgp.import_key(b'\xef\xbb\xbf' + private) == ('sec', key)
        assert pgp.key_choices()['own'][0][1] == key
        text = 'Hello · 🌱'
        encrypted = pgp.compose(text, [key, key], key)
        message, notice = pgp.decrypt_verify(encrypted, key)
        assert message == text
        assert key in notice
        signed = pgp.compose(text, signer=key)
        assert pgp.decrypt_verify(signed)[0].strip() == text
        with pytest.raises(RuntimeError):
            pgp.decrypt_verify(signed.replace('Hello', 'Changed'))
    finally:
        pgp._stop_temporary_agent(other)


def test_symmetric_notepad(gpg_home):
    assert pgp.decrypt_verify(pgp.compose('example', password=True))[0] == 'example'


def test_decryption_key_stub(monkeypatch):
    key = 'A' * 40
    def record(tag, capabilities, material):
        return ':'.join([tag] + [''] * 10 + [capabilities, '', '', material])
    listing = '\n'.join([record('sec', 'scESC', '+'), 'fpr:::::::::' + key, record('ssb', 'e', '#')])
    result = SimpleNamespace(stdout=listing.encode(), returncode=0)
    monkeypatch.setattr(pgp, '_gpg', lambda args: result)
    assert pgp.private_keys() == []
    result.stdout = listing.replace('#', '+').encode()
    assert pgp.private_keys() == [key]
