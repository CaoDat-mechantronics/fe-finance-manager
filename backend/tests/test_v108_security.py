import base64
import io
import json
import time
import uuid
from types import SimpleNamespace
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.config import get_settings
from app.database import get_store
from app.sessions import LoginSession, Challenge, digest
from app.routers import security_update as su


def account(client, remember=True):
    email=uuid.uuid4().hex+'@example.com'
    r=client.post('/api/auth/register',json={'email':email,'password':'Password@123','full_name':'Security User','remember':remember,'device_label':'Test phone'})
    assert r.status_code==201,r.text
    return r.json()
def hdr(s): return {'Authorization':'Bearer '+s['access_token']}
def refresh(c,s): return c.post('/api/security/refresh',json={'refresh_token':s['refresh_token']})


def test_rotation_replay_and_absolute_lifetime():
    with TestClient(app) as c:
        s=account(c);assert s['remember'] and 30*86400-2<=s['expires_at']-time.time()<=30*86400
        doc=get_store().get(LoginSession.collection,s['session_id']);assert doc['digest']==digest(s['refresh_token']);assert s['refresh_token'] not in str(doc)
        r=refresh(c,s);assert r.status_code==200,r.text;n=r.json();assert n['refresh_token']!=s['refresh_token'] and n['expires_at']==s['expires_at']
        assert refresh(c,s).status_code==401
        assert refresh(c,n).status_code==401
        assert c.get('/api/auth/me',headers=hdr(n)).status_code==401

def test_device_revoke_and_isolation():
    with TestClient(app) as c:
        s=account(c,False);assert not s['remember'] and s['expires_at']-time.time()<12*3600
        other=account(c)
        assert c.delete('/api/security/sessions/'+other['session_id'],headers=hdr(s)).status_code==404
        n=c.post('/api/auth/login',json={'email':s['user']['email'],'password':'Password@123','device_label':'Other'}).json()
        rows=c.get('/api/security/sessions',headers=hdr(s)).json();assert len(rows)==2 and sum(x['current'] for x in rows)==1
        assert c.delete('/api/security/sessions/'+n['session_id'],headers=hdr(s)).status_code==200
        assert refresh(c,n).status_code==401 and c.get('/api/auth/me',headers=hdr(n)).status_code==401
        assert c.get('/api/auth/me',headers=hdr(s)).status_code==200
        assert c.post('/api/security/logout',json={'refresh_token':s['refresh_token']}).status_code==200
        assert c.get('/api/auth/me',headers=hdr(s)).status_code==401

def test_idle_and_password_change_invalidate_old_sessions(monkeypatch):
    with TestClient(app) as c:
        s=account(c);cfg=get_settings()
        import app.sessions as ss
        t=ss.timestamp()
        monkeypatch.setattr(ss,'timestamp',lambda:t+cfg.session_idle_seconds+1)
        assert c.get('/api/auth/me',headers=hdr(s)).status_code==401
        assert refresh(c,s).status_code==401
        monkeypatch.setattr(ss,'timestamp',lambda:t)
        a=account(c);b=c.post('/api/auth/login',json={'email':a['user']['email'],'password':'Password@123'}).json()
        assert c.post('/api/settings/change-password',headers=hdr(a),json={'current_password':'Password@123','new_password':'NewPass@123'}).status_code==200
        assert refresh(c,a).status_code==401 and refresh(c,b).status_code==401
        assert c.post('/api/auth/login',json={'email':a['user']['email'],'password':'NewPass@123'}).status_code==200

def test_avatar_private_reencoded_and_clear():
    from PIL import Image
    with TestClient(app) as c:
        a,b=account(c),account(c)
        f=io.BytesIO();Image.new('RGB',(900,500),'red').save(f,format='PNG')
        image='data:image/png;base64,'+base64.b64encode(f.getvalue()).decode()
        r=c.put('/api/security/avatar',headers=hdr(a),json={'image':image});assert r.status_code==200,r.text
        out=r.json()['image'];assert out.startswith('data:image/jpeg;base64,')
        with Image.open(io.BytesIO(base64.b64decode(out.split(',')[1]))) as img: assert max(img.size)<=512
        assert c.get('/api/security/avatar',headers=hdr(b)).json()=={'image':''}
        assert c.put('/api/security/avatar',headers=hdr(a),json={'image':'data:image/svg+xml;base64,AAAA'}).status_code==400
        assert c.put('/api/security/avatar',headers=hdr(a),json={'image':''}).json()=={'image':''}
        assert c.get('/api/security/avatar',headers=hdr(a)).headers['cache-control']=='no-store'

def test_passkey_unconfigured_fails_closed():
    cfg=get_settings();old=cfg.webauthn_origin;cfg.webauthn_origin=''
    try:
        with TestClient(app) as c: assert c.post('/api/security/passkeys/login/options',json={}).status_code==503
    finally:cfg.webauthn_origin=old

# Test endpoint orchestration with a mocked crypto verifier; never used by production.
class FakeWebAuthn:
    def generate_registration_options(self,**kw):
        assert kw['authenticator_selection'].user_verification=='required'
        return {'challenge':su.b64(kw['challenge']),'user':{'id':su.b64(kw['user_id'])}}
    def generate_authentication_options(self,**kw):
        assert kw['user_verification']=='required';return {'challenge':su.b64(kw['challenge'])}
    def options_to_json(self,opt):return json.dumps(opt)
    def verify_registration_response(self,**kw):
        assert kw['require_user_verification'] and kw['expected_origin']=='http://localhost:5500' and kw['expected_rp_id']=='localhost'
        assert kw['expected_challenge']==su.unb64(kw['credential']['challenge'])
        return SimpleNamespace(credential_id=b'test-key',credential_public_key=b'test-public',sign_count=0)
    def verify_authentication_response(self,**kw):
        assert kw['require_user_verification'] and kw['credential_public_key']==b'test-public'
        assert kw['expected_challenge']==su.unb64(kw['credential']['challenge'])
        return SimpleNamespace(credential_id=b'test-key',new_sign_count=kw['credential_current_sign_count']+1)

@pytest.fixture
def fake_webauthn(monkeypatch):
    cfg=get_settings();monkeypatch.setattr(cfg,'webauthn_origin','http://localhost:5500');monkeypatch.setattr(cfg,'webauthn_rp_id','localhost');monkeypatch.setattr(cfg,'cors_origins','http://localhost:5500')
    structures=SimpleNamespace(AttestationConveyancePreference=SimpleNamespace(NONE='none'),AuthenticatorAttachment=SimpleNamespace(PLATFORM='platform'),ResidentKeyRequirement=SimpleNamespace(REQUIRED='required'),UserVerificationRequirement=SimpleNamespace(REQUIRED='required'),AuthenticatorSelectionCriteria=SimpleNamespace,PublicKeyCredentialDescriptor=SimpleNamespace)
    monkeypatch.setattr(su,'library',lambda:(FakeWebAuthn(),structures))

def test_passkey_flow_bound_challenge_and_replay(fake_webauthn):
    with TestClient(app) as c:
        a,b=account(c),account(c)
        assert c.post('/api/security/passkeys/register/options',headers=hdr(a),json={'password':'wrong'}).status_code==403
        opt=c.post('/api/security/passkeys/register/options',headers=hdr(a),json={'password':'Password@123'}).json()
        data={'challenge_id':opt['challenge_id'],'credential':{'challenge':opt['publicKey']['challenge']},'label':'Test'}
        assert c.post('/api/security/passkeys/register/verify',headers=hdr(b),json=data).status_code==400
        assert c.post('/api/security/passkeys/register/verify',headers=hdr(a),json=data).status_code==200
        assert c.post('/api/security/passkeys/register/verify',headers=hdr(a),json=data).status_code==400
        def login_data(handle):
            o=c.post('/api/security/passkeys/login/options',json={}).json()
            return {'challenge_id':o['challenge_id'],'credential':{'rawId':su.b64(b'test-key'),'response':{'userHandle':su.b64(str(handle).encode())},'challenge':o['publicKey']['challenge']},'remember':True}
        bad=login_data(b['user']['id']);assert c.post('/api/security/passkeys/login/verify',json=bad).status_code==401
        assert c.post('/api/security/passkeys/login/verify',json=bad).status_code==400
        good=login_data(a['user']['id']);r=c.post('/api/security/passkeys/login/verify',json=good);assert r.status_code==200,r.text
        assert r.json()['user']['id']==a['user']['id']
        assert c.post('/api/security/passkeys/login/verify',json=good).status_code==400
        key=c.get('/api/security/passkeys',headers=hdr(a)).json()[0]['id']
        assert c.post('/api/security/passkeys/'+key+'/remove',headers=hdr(b),json={'password':'Password@123'}).status_code==404
        assert c.post('/api/security/passkeys/'+key+'/remove',headers=hdr(a),json={'password':'Password@123'}).status_code==200
        assert c.get('/api/auth/me',headers=hdr(r.json())).status_code==401

def test_expired_challenge(fake_webauthn,monkeypatch):
    with TestClient(app) as c:
        o=c.post('/api/security/passkeys/login/options',json={}).json()
        t=su.timestamp();monkeypatch.setattr(su,'timestamp',lambda:t+121)
        assert c.post('/api/security/passkeys/login/verify',json={'challenge_id':o['challenge_id'],'credential':{}}).status_code==400
