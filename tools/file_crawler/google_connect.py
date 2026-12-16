"""Explicit Google OAuth consent and spreadsheet creation for the chosen account."""
import asyncio,json,secrets,time
from pathlib import Path
import httpx

SCOPES=['https://www.googleapis.com/auth/spreadsheets','openid','https://www.googleapis.com/auth/userinfo.email']
HEADERS=['search term','hosting site URL','date uploaded','link to file for download']
CRM_CLIENT=Path('data/google-client.json')

class GoogleConnect:
    def __init__(self,manager):
        self.manager=manager;self.pending={};self.pending_path=manager.data/'google-consent.dpapi'
        if self.pending_path.exists():
            try:
                import win32crypt
                from google_auth_oauthlib.flow import Flow
                saved=json.loads(win32crypt.CryptUnprotectData(self.pending_path.read_bytes(),None,None,None,0)[1])
                if saved['expires_unix']>time.time():
                    flow=Flow.from_client_config({'installed':saved['client']},scopes=SCOPES,state=saved['state'],
                        redirect_uri=saved['redirect'],code_verifier=saved['code_verifier'])
                    self.pending[saved['state']]={'flow':flow,'expires':time.monotonic()+saved['expires_unix']-time.time(),'account':saved['account']}
            except Exception:pass
    def begin(self,origin):
        from google_auth_oauthlib.flow import Flow
        client=Path(self.manager.config.get('oauth_client_path') or CRM_CLIENT)
        if not client.is_file():raise ValueError('Choose a Google desktop OAuth client JSON file first.')
        settings=json.loads(client.read_text('utf-8-sig'))
        if 'installed' not in settings:raise ValueError('This connection needs a desktop (installed-app) Google OAuth client.')
        expected=self.manager.config.get('google_account','user@example.invalid').strip()
        if not expected:raise ValueError('Enter the Google account that should own the new sheet.')
        redirect=origin+'/oauth/callback'
        flow=Flow.from_client_config(settings,scopes=SCOPES,redirect_uri=redirect)
        url,state=flow.authorization_url(access_type='offline',prompt='consent',login_hint=expected)
        self.pending={state:{'flow':flow,'expires':time.monotonic()+600,'account':expected}}
        import win32crypt
        saved={'state':state,'client':flow.client_config,'redirect':redirect,'code_verifier':flow.code_verifier,'account':expected,'expires_unix':time.time()+600}
        self.pending_path.write_bytes(win32crypt.CryptProtectData(json.dumps(saved).encode(),'File Scout pending OAuth',None,None,None,0))
        return {'authorization_url':url,'account':expected}
    async def finish(self,code,state):
        item=self.pending.pop(state,None)
        if not item or item['expires']<time.monotonic():raise ValueError('The Google authorization request expired. Start the connection again.')
        self.pending_path.unlink(missing_ok=True)
        flow=item['flow']
        await asyncio.to_thread(flow.fetch_token,code=code)
        credentials=flow.credentials
        async with httpx.AsyncClient(timeout=25) as client:
            headers={'Authorization':'Bearer '+credentials.token}
            who=await client.get('https://www.googleapis.com/oauth2/v2/userinfo',headers=headers)
            if who.status_code!=200:raise ValueError('Google did not verify the signed-in account.')
            if who.json().get('email','').lower()!=item['account'].lower():raise ValueError('A different Google account was selected. Reconnect using '+item['account']+'.')
            # Verify the identity before creating anything in the selected account.
            created=await client.post('https://sheets.googleapis.com/v4/spreadsheets',headers=headers,json={
                'properties':{'title':'File Scout — discovered files'},
                'sheets':[{'properties':{'title':'Crawler results','gridProperties':{'rowCount':1000,'columnCount':4,'frozenRowCount':1}}}]})
            if created.status_code not in (200,201):
                raise ValueError('Google could not create the spreadsheet (HTTP '+str(created.status_code)+'). Check that the Sheets API is enabled for the OAuth client.')
            spreadsheet=created.json();id=spreadsheet['spreadsheetId']
            written=await client.put('https://sheets.googleapis.com/v4/spreadsheets/'+id+'/values/%27Crawler%20results%27!A1:D1',headers=headers,params={'valueInputOption':'RAW'},json={'values':[HEADERS]})
            if written.status_code!=200:raise ValueError('The spreadsheet was created, but its header could not be written. Reconnect or enter its URL manually.')
        import win32crypt
        path=self.manager.data/'google-token.dpapi'
        token_payload=json.loads(credentials.to_json())|{'type':'authorized_user'}
        path.write_bytes(win32crypt.CryptProtectData(json.dumps(token_payload).encode(),'File Scout Google OAuth',None,None,None,0))
        self.manager.save(self.manager.config|{'spreadsheet_url':spreadsheet.get('spreadsheetUrl','https://docs.google.com/spreadsheets/d/'+id+'/edit'),
                                               'worksheet':'Crawler results','credentials_path':str(path),'google_account':item['account']})
        self.manager.event('Google connection verified and a new results sheet created for '+item['account']+'.')
        return self.manager.config['spreadsheet_url']
