import hashlib

from mccode import build_identity


def test_source_identity_hash_is_cached_per_process(tmp_path, monkeypatch):
    calls=[]
    monkeypatch.setattr(build_identity,'source_fingerprint',lambda root=build_identity.ROOT:calls.append(root) or 'fingerprint')
    expected=hashlib.sha256(b'fingerprint').hexdigest().upper()
    assert build_identity.source_sha256(tmp_path)==expected
    assert build_identity.source_sha256(tmp_path)==expected
    assert calls==[tmp_path]
