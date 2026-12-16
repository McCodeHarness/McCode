"""Synthetic fixtures only. Keep credential and browser storage isolated."""
import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from mccode import store, vault, vault_routes


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(store, 'DATA', tmp_path)
    app = FastAPI()
    app.include_router(vault_routes.router)
    with TestClient(app, headers={'X-McCode': '1'}) as session:
        yield session


def test_private_profiles_isolated_and_partial_update(client, tmp_path):
    personal = dict(proper_name='Fixture Person', home_address='123 Fixture Lane', phone='5550100',
                    ssn='000-00-1234', bank_name='Test institution', bank_account='00010101',
                    routing='000000002', debit_name='Fixture Name', debit_number='4111 1111 1111 1111',
                    debit_exp_month='01', debit_exp_year='2032')
    business = dict(title='Fixture Owner', business_name='Fixture business', business_phone='5550201',
                    business_address='456 Fixture Ave', business_website='https://example.org', ein='00-1234567',
                    bank_name='Business bank', bank_account='001234567', routing='000000001',
                    debit_number='4111111111111111', debit_name='Test Business', debit_exp_month='03', debit_exp_year='32')
    for kind, values in [('personal', personal), ('business', business)]:
        response = client.post('/api/vault/profiles/' + kind, json=values)
        assert response.status_code == 200
        assert set(response.json()) == set(values)
    metadata = client.post('/api/vault/profiles').json()
    assert set(metadata['personal']) == set(personal)
    assert set(metadata['business']) == set(business)
    assert vault.list_items() == []
    assert vault.read() == []
    for secret in ('Fixture Person','000001234','4111111111111111','00010101','Fixture business'):
        assert secret not in json.dumps(metadata)
        assert secret.encode() not in (tmp_path/'profiles.dpapi').read_bytes()
    assert client.post('/api/vault/profiles/personal',json={'bank_name':'Changed','ssn':''}).is_success
    assert vault.profile_field('personal','bank_account') == '00010101'
    assert vault.profile_field('personal','ssn') == ''
    assert vault.profile_field('business','bank_name') == 'Business bank'
    response = client.post('/api/vault/profiles/personal/bank_name')
    assert response.json() == {'value':'Changed'}
    assert response.headers['Cache-Control'] == 'no-store'


def test_reject_unknown_fields_invalid_changes_and_phone(client):
    path = '/api/vault/profiles/personal'
    assert client.post(path, json={'phone':'initial'}).is_success
    for changes in [{'phone':'overwrite','pin':'0000'}, {'ssn':'1234'}, {'routing':'012'},
                    {'cvv':'123'}, {'debit_exp_month':'14'}, {'debit_number':'12345'}]:
        assert client.post(path, json=changes).status_code == 400
    assert vault.profile_field('personal','phone') == 'initial'
    assert client.post(path + '/unknown').status_code == 400
    assert client.post(path + '/phone', headers={'X-McCode-Source':'phone'}).status_code == 403
    assert client.post(path + '/phone', headers={'X-McCode':'0'}).status_code == 403


def test_bookmarks_encrypted_folder_merge_and_unsafe_links(client, tmp_path):
    html = b"""<!DOCTYPE NETSCAPE-Bookmark-file-1>
    <DL><p>
    <DT><H3>Folder &amp; More</H3>
    <DL><p><DT><A HREF="https://example.org/page">Test &amp; Title</A>
    <DT><H3>Nested</H3><DL><DT><A HREF="https://example.org/page">Another</A></DL>
    <DT><A HREF="javascript:alert(1)">unsafe</A><A href="file:///c:/foo">local</A></DL>
    <DT><A HREF="https://example.net/">Root</A></DL>"""
    def upload(content, label='Sample profile'):
        return client.post('/api/vault/bookmarks/import', files={'file':('Bookmarks.html',content)},
                           data={'account':label})
    assert upload(html).json() == {'imported':3,'updated':0,'skipped':2}
    assert upload(html.replace(b'Title', b'Revised')).json() == {'imported':0,'updated':3,'skipped':2}
    assert upload(html,'Second profile').json()['imported'] == 3
    assert upload(b'empty').status_code == 400
    response = client.post('/api/vault/bookmarks')
    assert response.headers['Cache-Control'] == 'no-store'
    entries = response.json()['Sample profile']
    assert entries[0]['folders'] == ['Folder & More']
    assert entries[0]['title'] == 'Test & Revised'
    assert entries[1]['folders'] == ['Folder & More','Nested']
    assert entries[2]['folders'] == []
    assert b'example.org' not in (tmp_path/'bookmarks.dpapi').read_bytes()


def test_password_import_bom_missing_columns_and_duplicate_rows(client):
    export = ('\ufeffname,url,username,password,note\r\n'
              'Example,https://example.org/,test,first,"line one\r\nline two"\r\n'
              'Example,https://example.org/login,test,second,updated\r\n'
              'Missing,https://example.org/\r\n'
              'Bad,invalid,test,secret\r\n').encode()
    assert vault.import_passwords(export,'test') == {'imported':1,'updated':1,'skipped':2,'account':'test'}
    assert vault.read()[0]['password'] == 'second'
    assert vault.read()[0]['notes'] == 'updated'
