import json
import win32crypt
import pytest
from tools.file_crawler.sheets import SheetsSink

def test_saved_oauth_without_adc_type_loads(tmp_path):
    payload={'client_id':'fixture.apps.googleusercontent.com','client_secret':'fixture-secret','refresh_token':'fixture-refresh','token_uri':'https://oauth2.googleapis.com/token','scopes':['https://www.googleapis.com/auth/spreadsheets']}
    path=tmp_path/'token.dpapi'
    path.write_bytes(win32crypt.CryptProtectData(json.dumps(payload).encode(),'fixture',None,None,None,0))
    sink=SheetsSink({'credentials_path':str(path)},tmp_path/'outbox.sqlite')
    session=sink._build_session()
    assert session.credentials.client_id==payload['client_id']
    assert session.credentials.refresh_token==payload['refresh_token']
    session.close()

def test_saved_dpapi_rejects_non_user_credentials(tmp_path):
    payload={'type':'service_account','client_email':'fixture@example.test','private_key':'not-a-key'}
    path=tmp_path/'token.dpapi'
    path.write_bytes(win32crypt.CryptProtectData(json.dumps(payload).encode(),'fixture',None,None,None,0))
    sink=SheetsSink({'credentials_path':str(path)},tmp_path/'outbox.sqlite')
    with pytest.raises(RuntimeError,match='authorized-user credential'):
        sink._build_session()
