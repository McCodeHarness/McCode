import json
import pytest
from mccode import vault,store

def test_google_import_encrypts_and_deduplicates(tmp_path,monkeypatch):
    monkeypatch.setattr(store,'DATA',tmp_path)
    csv=b'name,url,username,password,note\nExample,https://example.com/login,user@example.com,fixture-secret,hello\n'
    assert vault.import_passwords(csv,'Account 1')['imported']==1
    assert vault.import_passwords(csv,'Account 1')['updated']==1
    assert vault.import_passwords(csv,'Account 2')['imported']==1
    assert len(vault.list_items())==2
    assert b'fixture-secret' not in vault.path().read_bytes()
    assert 'fixture-secret' not in json.dumps(vault.list_items())
    assert vault.read()[0]['password']=='fixture-secret'

def test_cards_and_addresses_are_masked(tmp_path,monkeypatch):
    monkeypatch.setattr(store,'DATA',tmp_path)
    card=vault.put({'kind':'card','label':'Test card','number':'4111 1111 1111 1111','exp_month':'12','exp_year':'2030','name':'Test User'})
    assert card['last4']=='1111' and 'number' not in card
    address=vault.put({'kind':'address','label':'Test address','line1':'123 Fixture Road'})
    assert 'line1' not in address
    assert b'4111111111111111' not in vault.path().read_bytes()
    vault.remove(card['id']);assert len(vault.list_items())==1

def test_origin_matching_is_exact(tmp_path,monkeypatch):
    monkeypatch.setattr(store,'DATA',tmp_path)
    vault.put({'kind':'password','url':'https://example.com/login','username':'test','password':'fixture-secret'})
    assert len(vault.list_items('password','https://example.com/other'))==1
    assert vault.list_items('password','https://evil.example.com')==[]
    assert vault.list_items('password','http://example.com')==[]
    with pytest.raises(ValueError):vault.origin('javascript:alert(1)')
