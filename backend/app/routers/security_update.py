"""WebAuthn ceremonies, revocable sessions and private avatars."""
import base64
import hashlib
import io
import json
import secrets
from urllib.parse import urlsplit
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from ..config import get_settings
from ..database import get_db, Session, atomic
from ..models import User
from ..security import get_current_user, verify_password
from ..sessions import (LoginSession, Passkey, Challenge, Avatar, timestamp, active,
                        issue, refresh_session, revoke_secret, unauthorized)
router = APIRouter(prefix='/api/security', tags=['Security'])

def b64(raw): return base64.urlsafe_b64encode(raw).decode().rstrip('=')
def unb64(raw): return base64.urlsafe_b64decode(raw+'='*(-len(raw)%4))
def user_handle(uid): return str(uid).encode('ascii')
def cred_key(raw): return hashlib.sha256(raw).hexdigest()

def rp():
    c = get_settings(); origin=c.webauthn_origin.rstrip('/'); rp_id=c.webauthn_rp_id
    u=urlsplit(origin)
    if not rp_id or origin not in c.cors_origin_list or u.hostname != rp_id or u.path or u.query or u.fragment or u.username or not (u.scheme=='https' or (u.scheme=='http' and rp_id=='localhost')):
        raise HTTPException(503,'Chưa cấu hình WEBAUTHN_ORIGIN và WEBAUTHN_RP_ID hợp lệ')
    return rp_id,origin

def library():
    try:
        import webauthn as w
        from webauthn.helpers import structs
        return w,structs
    except ImportError:
        raise HTTPException(503,'Máy chủ chưa cài thư viện WebAuthn') from None

class Refresh(BaseModel):
    refresh_token: str = Field(min_length=50,max_length=256,pattern=r'^[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$')
class Password(BaseModel):
    password: str = Field(min_length=1,max_length=128)
class Enroll(Password):
    label: str = Field(default='Passkey',max_length=100)
class Finish(BaseModel):
    challenge_id: str = Field(min_length=20,max_length=100,pattern=r'^[A-Za-z0-9_-]+$')
    credential: dict
    remember: bool = False
    label: str = Field(default='Passkey',max_length=100)
    device_label: str = Field(default='',max_length=150)
class AvatarInput(BaseModel):
    image: str = Field(max_length=700000)

def new_challenge(db,purpose, user=None):
    c=Challenge(id=secrets.token_urlsafe(32),purpose=purpose,challenge=b64(secrets.token_bytes(32)),
                user_id=user.id if user else None,session_id=user._session_id if user else None,
                epoch=user.auth_epoch if user else 0,expires=timestamp()+120)
    db.add(c);return c

def consume(db, cid, purpose, user=None):
    # A separate committed transaction consumes challenges even if verification fails later.
    def run(tx):
        c=tx.get(Challenge,cid)
        if not c or c.expires<=timestamp() or c.purpose!=purpose or (user and (c.user_id!=user.id or c.session_id!=user._session_id or c.epoch!=user.auth_epoch)):
            raise HTTPException(400,'Yêu cầu xác thực đã hết hạn hoặc không hợp lệ')
        tx.delete(c);tx.finish();return c
    return db.store.run(run)

def check_password(user,pwd):
    if not verify_password(pwd,user.password_hash): raise HTTPException(403,'Mật khẩu hiện tại không đúng')

def check_credential_size(credential):
    if len(json.dumps(credential))>30000: raise HTTPException(400,'Dữ liệu xác thực quá lớn')

@router.post('/refresh')
@atomic
def refresh(payload: Refresh, db: Session=Depends(get_db)):
    result=refresh_session(db,payload.refresh_token)
    return result if result is not None else JSONResponse(status_code=401,content={"detail":"Phát hiện refresh token đã sử dụng; phiên bị thu hồi"})

@router.post('/logout')
@atomic
def logout(payload: Refresh, db: Session=Depends(get_db)):
    revoke_secret(db,payload.refresh_token);return {'ok':True}

@router.post('/activity')
@atomic
def activity(db: Session=Depends(get_db),current_user: User=Depends(get_current_user)):
    s=db.get(LoginSession,current_user._session_id)
    if timestamp()-s.last_seen>=45: s.last_seen=timestamp()
    return {'ok':True}

@router.get('/sessions')
def sessions(db: Session=Depends(get_db),current_user: User=Depends(get_current_user)):
    rows=[s for s in db.find(LoginSession,user_id=current_user.id) if active(s,current_user)]
    return [{'id':s.id,'label':s.label,'created':s.created,'last_seen':s.last_seen,'expires':s.expires,'current':s.id==current_user._session_id} for s in sorted(rows,key=lambda s:s.last_seen,reverse=True)]

@router.delete('/sessions/{sid}')
@atomic
def revoke(sid: str,db: Session=Depends(get_db),current_user: User=Depends(get_current_user)):
    s=db.get(LoginSession,sid)
    if not s or s.user_id!=current_user.id: raise HTTPException(404,'Không tìm thấy thiết bị')
    s.revoked=True;s.digest='';s.previous_digest='';return {'ok':True}

@router.get('/passkeys')
def passkeys(db: Session=Depends(get_db),current_user: User=Depends(get_current_user)):
    return [{'id':p.id,'label':p.label,'created':p.created,'last_used':p.last_used} for p in db.find(Passkey,user_id=current_user.id)]

@router.post('/passkeys/register/options')
@atomic
def register_options(payload: Enroll, db: Session=Depends(get_db),current_user: User=Depends(get_current_user)):
    check_password(current_user,payload.password); rp_id,_=rp(); w,s=library()
    keys=db.find(Passkey,user_id=current_user.id)
    if len(keys)>=15: raise HTTPException(400,'Tối đa 15 passkey mỗi tài khoản')
    c=new_challenge(db,'register',current_user)
    opt=w.generate_registration_options(rp_id=rp_id,rp_name='Family Money',user_id=user_handle(current_user.id),
        user_name=current_user.email,user_display_name=current_user.full_name,challenge=unb64(c.challenge),timeout=90000,
        attestation=s.AttestationConveyancePreference.NONE,
        authenticator_selection=s.AuthenticatorSelectionCriteria(authenticator_attachment=s.AuthenticatorAttachment.PLATFORM,
            resident_key=s.ResidentKeyRequirement.REQUIRED,user_verification=s.UserVerificationRequirement.REQUIRED),
        exclude_credentials=[s.PublicKeyCredentialDescriptor(id=unb64(p.credential_id)) for p in keys])
    return {'challenge_id':c.id,'publicKey':json.loads(w.options_to_json(opt))}

@router.post('/passkeys/register/verify')
def register_verify(payload: Finish,db: Session=Depends(get_db),current_user: User=Depends(get_current_user)):
    check_credential_size(payload.credential);rp_id,origin=rp();w,_=library()
    c=consume(db,payload.challenge_id,'register',current_user)
    try:
        result=w.verify_registration_response(credential=payload.credential,expected_challenge=unb64(c.challenge),
            expected_origin=origin,expected_rp_id=rp_id,require_user_verification=True)
    except Exception: raise HTTPException(400,'Không thể xác minh passkey') from None
    def run(tx):
        u=tx.get(User,current_user.id)
        if not active(tx.get(LoginSession,current_user._session_id),u) or u.auth_epoch!=c.epoch: raise unauthorized()
        key=cred_key(result.credential_id)
        if tx.get(Passkey,key): raise HTTPException(409,'Passkey đã được đăng ký')
        if len(tx.find(Passkey,user_id=u.id))>=15: raise HTTPException(400,'Tối đa 15 passkey')
        tx.add(Passkey(id=key,user_id=u.id,credential_id=b64(result.credential_id),public_key=b64(result.credential_public_key),
                       sign_count=result.sign_count,label=payload.label or 'Passkey',created=timestamp()))
        tx.finish();return {'ok':True}
    return db.store.run(run)

@router.post('/passkeys/login/options')
@atomic
def login_options(db: Session=Depends(get_db)):
    rp_id,_=rp();w,s=library();c=new_challenge(db,'login')
    opt=w.generate_authentication_options(rp_id=rp_id,challenge=unb64(c.challenge),timeout=90000,user_verification=s.UserVerificationRequirement.REQUIRED)
    return {'challenge_id':c.id,'publicKey':json.loads(w.options_to_json(opt))}

@router.post('/passkeys/login/verify')
def login_verify(payload: Finish,db: Session=Depends(get_db)):
    check_credential_size(payload.credential);rp_id,origin=rp();w,_=library();c=consume(db,payload.challenge_id,'login')
    def run(tx):
        try:
            raw=unb64(payload.credential['rawId']);p=tx.get(Passkey,cred_key(raw))
            if not p: raise ValueError()
            u=tx.get(User,p.user_id)
            if not u or not u.is_active: raise ValueError()
            handle=payload.credential['response'].get('userHandle')
            if not handle or unb64(handle)!=user_handle(u.id): raise ValueError()
            result=w.verify_authentication_response(credential=payload.credential,expected_challenge=unb64(c.challenge),expected_origin=origin,
                expected_rp_id=rp_id,credential_public_key=unb64(p.public_key),credential_current_sign_count=p.sign_count,require_user_verification=True)
            if result.credential_id!=raw: raise ValueError()
        except Exception: raise HTTPException(401,'Không thể xác minh passkey') from None
        p.sign_count=result.new_sign_count;p.last_used=timestamp()
        response=issue(tx,u,payload.remember,payload.device_label);tx.finish();return response
    return db.store.run(run)

@router.post('/passkeys/{key}/remove')
@atomic
def remove(key: str,payload: Password,db: Session=Depends(get_db),current_user: User=Depends(get_current_user)):
    check_password(current_user,payload.password);p=db.get(Passkey,key)
    if not p or p.user_id!=current_user.id: raise HTTPException(404,'Không tìm thấy passkey')
    db.delete(p)
    # Revoke all existing sessions, including those authenticated with this passkey.
    current_user.auth_epoch+=1
    return {'ok':True}

@router.get('/avatar')
def avatar(db: Session=Depends(get_db),current_user: User=Depends(get_current_user)):
    a=db.get(Avatar,current_user.id);return {'image':a.image if a else ''}

@router.put('/avatar')
@atomic
def save_avatar(payload: AvatarInput,db: Session=Depends(get_db),current_user: User=Depends(get_current_user)):
    if not payload.image:
        a=db.get(Avatar,current_user.id)
        if a: db.delete(a)
        return {'image':''}
    try:
        from PIL import Image, ImageOps
        prefix,encoded=payload.image.split(',',1)
        if prefix not in ('data:image/jpeg;base64','data:image/png;base64','data:image/webp;base64'): raise ValueError()
        raw=base64.b64decode(encoded,validate=True)
        with Image.open(io.BytesIO(raw)) as img:
            if img.format not in ('JPEG','PNG','WEBP') or img.width*img.height>12000000: raise ValueError()
            img=ImageOps.exif_transpose(img).convert('RGB');img.thumbnail((512,512))
            out=io.BytesIO();img.save(out,format='JPEG',quality=82)
        image='data:image/jpeg;base64,'+base64.b64encode(out.getvalue()).decode()
    except Exception: raise HTTPException(400,'Ảnh không hợp lệ hoặc quá lớn') from None
    a=db.get(Avatar,current_user.id)
    if not a: a=Avatar(id=current_user.id,user_id=current_user.id);db.add(a)
    a.image=image;return {'image':image}
