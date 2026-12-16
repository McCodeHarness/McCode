import hashlib
import json
from pathlib import Path

from fastapi.testclient import TestClient

from mccode import store
from mccode import runpod_control as rc
from mccode.server import app

ENV_NAME = 'MCCODE_CONFIG_VISIBILITY_TEST_KEY'
SAVED_KEY = 'synthetic-saved-provider-key'
ENV_KEY = 'synthetic-env-provider-key'
EDITED_KEY = 'synthetic-edited-provider-key'


def install_config(tmp_path, monkeypatch):
    data = tmp_path / 'data'
    workspace = tmp_path / 'workspace'
    data.mkdir()
    workspace.mkdir()
    monkeypatch.setattr(store, 'DATA', data)
    monkeypatch.setenv(ENV_NAME, ENV_KEY)
    store.save_config({
        'workspace': str(workspace),
        'max_tokens': 1024,
        'context_chars': 1000,
        'mcp_servers': {},
        'runpod': dict(rc.DEFAULTS),
        'providers': [
            {'id': 'saved', 'name': 'Saved synthetic', 'base_url': 'https://saved.example.test/v1', 'api_key': SAVED_KEY},
            {'id': 'environment', 'name': 'Environment synthetic', 'base_url': 'https://environment.example.test/v1', 'api_key_env': ENV_NAME},
        ],
        'profiles': [
            {'id': 'main', 'provider': 'saved', 'model': 'synthetic-model', 'max_tokens': 64},
        ],
        'default_profile': 'main',
    })
    return data


def provider(public, provider_id):
    return next(p for p in public['providers'] if p['id'] == provider_id)


def save_public(client, public):
    return client.post('/api/config', json=public, headers={'X-McCode': '1'})


def test_local_config_displays_saved_and_env_backed_keys(tmp_path, monkeypatch):
    install_config(tmp_path, monkeypatch)
    expected_revision = hashlib.sha256(json.dumps(store.config(), sort_keys=True).encode()).hexdigest()
    client = TestClient(app)

    public = client.get('/api/config').json()

    saved = provider(public, 'saved')
    environment = provider(public, 'environment')
    assert saved['api_key'] == SAVED_KEY
    assert saved['has_key'] is True
    assert environment['api_key'] == ENV_KEY
    assert environment['has_key'] is True
    assert environment['api_key_env'] == ENV_NAME
    assert public['_revision'] == expected_revision


def test_key_edits_save_and_blank_values_preserve_existing_keys(tmp_path, monkeypatch):
    data = install_config(tmp_path, monkeypatch)
    client = TestClient(app)

    public = client.get('/api/config').json()
    assert provider(public, 'saved')['api_key'] == SAVED_KEY
    provider(public, 'saved')['api_key'] = EDITED_KEY
    response = save_public(client, public)
    assert response.status_code == 200
    assert provider(store.config(), 'saved')['api_key'] == EDITED_KEY
    assert provider(store.config(), 'environment')['api_key'] == ENV_KEY

    persisted = json.loads((data / 'config.json').read_text('utf-8'))
    assert provider(persisted, 'saved')['api_key'] == EDITED_KEY
    assert 'api_key' not in provider(persisted, 'environment')
    assert all('has_key' not in p for p in persisted['providers'])

    public = client.get('/api/config').json()
    provider(public, 'saved')['api_key'] = ''
    provider(public, 'environment')['api_key'] = ''
    response = save_public(client, public)
    assert response.status_code == 200
    assert provider(store.config(), 'saved')['api_key'] == EDITED_KEY
    assert provider(store.config(), 'environment')['api_key'] == ENV_KEY

    persisted = json.loads((data / 'config.json').read_text('utf-8'))
    assert provider(persisted, 'saved')['api_key'] == EDITED_KEY
    assert 'api_key' not in provider(persisted, 'environment')


def test_config_revision_still_detects_concurrent_changes(tmp_path, monkeypatch):
    install_config(tmp_path, monkeypatch)
    client = TestClient(app)

    stale = client.get('/api/config').json()
    assert save_public(client, stale).status_code == 200

    external = store.config()
    external['max_tokens'] += 1
    store.save_config(external)

    response = save_public(client, stale)
    assert response.status_code == 409
    assert 'Settings changed in another session' in response.json()['detail']


def test_provider_key_label_describes_visible_local_value_and_blank_behavior():
    script = (Path(__file__).parents[1] / 'web' / 'app.js').read_text('utf-8')
    assert 'API key (visible on this device; blank keeps current)' in script
    assert 'API key (saved; leave blank to keep)' not in script
