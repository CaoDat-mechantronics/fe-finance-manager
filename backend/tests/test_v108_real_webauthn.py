"""Real ES256 signature ceremony using software authenticator; run after pip install."""
import pytest
webauthn=pytest.importorskip('webauthn',reason='Install requirements.txt to run actual signature test')
cbor2=pytest.importorskip('cbor2')
import hashlib,json,secrets
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives import hashes
from fastapi.testclient import TestClient
from app.main import app
from app.config import get_settings
from app.routers.security_update import b64
from test_v108_security import account,hdr

def test_actual_signed_webauthn_ceremony(monkeypatch):
    cfg=get_settings();origin='http://localhost:5500';rp='localhost'
    monkeypatch.setattr(cfg,'webauthn_origin',origin);monkeypatch.setattr(cfg,'webauthn_rp_id',rp);monkeypatch.setattr(cfg,'cors_origins',origin)
    private=ec.generate_private_key(ec.SECP256R1());pub=private.public_key().public_numbers();key=secrets.token_bytes(32)
    cose=cbor2.dumps({1:2,3:-7,-1:1,-2:pub.x.to_bytes(32,'big'),-3:pub.y.to_bytes(32,'big')})
    rp_hash=hashlib.sha256(rp.encode()).digest()
    def client_data(kind,challenge,site=origin):return json.dumps({'type':kind,'challenge':challenge,'origin':site,'crossOrigin':False},separators=(',',':')).encode()
    with TestClient(app) as c:
        s=account(c);o=c.post('/api/security/passkeys/register/options',headers=hdr(s),json={'password':'Password@123'}).json()
        cd=client_data('webauthn.create',o['publicKey']['challenge'])
        auth_data=rp_hash+b'\x45'+(0).to_bytes(4,'big')+bytes(16)+len(key).to_bytes(2,'big')+key+cose
        cred={'id':b64(key),'rawId':b64(key),'type':'public-key','response':{'clientDataJSON':b64(cd),'attestationObject':b64(cbor2.dumps({'fmt':'none','attStmt':{},'authData':auth_data}))},'clientExtensionResults':{}}
        r=c.post('/api/security/passkeys/register/verify',headers=hdr(s),json={'challenge_id':o['challenge_id'],'credential':cred});assert r.status_code==200,r.text
        def login(site=origin,flag=b'\x05',bad_sig=False):
            opt=c.post('/api/security/passkeys/login/options',json={}).json();cd=client_data('webauthn.get',opt['publicKey']['challenge'],site)
            ad=rp_hash+flag+(1).to_bytes(4,'big');signature=private.sign(ad+hashlib.sha256(cd).digest(),ec.ECDSA(hashes.SHA256()))
            if bad_sig:signature=bytes(len(signature))
            cred={'id':b64(key),'rawId':b64(key),'type':'public-key','response':{'clientDataJSON':b64(cd),'authenticatorData':b64(ad),'signature':b64(signature),'userHandle':b64(str(s['user']['id']).encode())},'clientExtensionResults':{}}
            return c.post('/api/security/passkeys/login/verify',json={'challenge_id':opt['challenge_id'],'credential':cred})
        assert login('https://evil.example').status_code==401
        assert login(flag=b'\x01').status_code==401
        assert login(bad_sig=True).status_code==401
        result=login();assert result.status_code==200,result.text;assert result.json()['user']['id']==s['user']['id']
