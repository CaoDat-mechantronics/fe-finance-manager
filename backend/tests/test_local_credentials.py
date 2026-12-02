import json
from types import SimpleNamespace
import pytest
from app.database import load_service_account

# Synthetic credentials only; no real keys or network access.
ACCOUNT = {"type":"service_account", "project_id":"demo-test", "client_email":"fake@example.com", "private_key":"NOT-A-REAL-KEY"}

def cfg(path, raw='', project='demo-test'):
    return SimpleNamespace(firebase_service_account_file=str(path), firebase_service_account_json=raw, firebase_project_id=project)

def test_read_local_json(tmp_path):
    path=tmp_path/'secret.json'
    path.write_text(json.dumps(ACCOUNT), encoding='utf-8')
    assert load_service_account(cfg(path)) == ACCOUNT

def test_inline_takes_priority(tmp_path):
    assert load_service_account(cfg(tmp_path/'missing.json',json.dumps(ACCOUNT))) == ACCOUNT

def test_project_mismatch(tmp_path):
    with pytest.raises(RuntimeError, match='project ID mismatch'):
        load_service_account(cfg(tmp_path/'missing.json',json.dumps(ACCOUNT), 'other-project'))

def test_missing_file(tmp_path):
    with pytest.raises(RuntimeError, match='Cannot read'):
        load_service_account(cfg(tmp_path/'missing.json'))

def test_bad_inline_does_not_fallback(tmp_path):
    path=tmp_path/'secret.json'
    path.write_text(json.dumps(ACCOUNT),encoding='utf-8')
    with pytest.raises(RuntimeError, match='Invalid Firebase'):
        load_service_account(cfg(path,'bad-json'))
