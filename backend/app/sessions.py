"""Revocable sessions; refresh tokens are opaque, rotated, and stored only as digests."""
import hashlib
import hmac
import secrets
import time
from datetime import datetime, timezone
from fastapi import HTTPException
from .models import Record, User
from .config import get_settings

class ExpiringRecord(Record):
    def document(self):
        doc=super().document()
        doc["ttl_at"]=datetime.fromtimestamp(self.expires,timezone.utc)
        return doc

class LoginSession(ExpiringRecord):
    collection = 'security_sessions'
    defaults = {'user_id': None, 'digest': '', 'previous_digest': '', 'created': 0, 'last_seen': 0, 'expires': 0,
                'revoked': False, 'remember': False, 'label': '', 'epoch': 0}

class Passkey(Record):
    collection = 'security_passkeys'
    defaults = {'user_id': None, 'credential_id': '', 'public_key': '', 'sign_count': 0,
                'label': '', 'created': 0, 'last_used': 0}

class Challenge(ExpiringRecord):
    collection = 'security_challenges'
    defaults = {'purpose': '', 'challenge': '', 'user_id': None, 'session_id': None,
                'epoch': 0, 'expires': 0}

class Avatar(Record):
    collection = 'security_avatars'
    defaults = {'user_id': None, 'image': ''}

def timestamp(): return int(time.time())
def digest(token): return hashlib.sha256(token.encode()).hexdigest()
def unauthorized(): return HTTPException(401, 'Phiên đăng nhập đã hết hạn hoặc bị thu hồi')
def active(session, user, at=None):
    at = timestamp() if at is None else at
    return bool(session and user and user.is_active and session.user_id == user.id and not session.revoked
                and session.epoch == user.auth_epoch and session.expires > at
                and at - session.last_seen < get_settings().session_idle_seconds)

def issue(db, user, remember=False, label=''):
    from .security import create_access_token
    from .schemas import UserOut
    t = timestamp()
    # A 256-bit random identifier is not a credential; the second part is a separate secret.
    sid = secrets.token_urlsafe(32)
    token = sid + '.' + secrets.token_urlsafe(48)
    s = LoginSession(id=sid, user_id=user.id, digest=digest(token), created=t, last_seen=t,
                     expires=t + (30*86400 if remember else 12*3600), remember=remember,
                     label=label[:150] or 'Trình duyệt / PWA', epoch=user.auth_epoch)
    db.add(s)
    return {'access_token': create_access_token(user.id, sid), 'refresh_token': token,
            'token_type':'bearer', 'session_id':sid, 'remember':remember,
            'expires_at':s.expires, 'idle_seconds':get_settings().session_idle_seconds,
            'user':UserOut.model_validate(user)}

def refresh_session(db, token):
    from .security import create_access_token
    from .schemas import UserOut
    s = db.get(LoginSession, token.split('.',1)[0])
    u = db.get(User,s.user_id) if s else None
    if not active(s,u): raise unauthorized()
    if not hmac.compare_digest(s.digest,digest(token)):
        if s.previous_digest and hmac.compare_digest(s.previous_digest,digest(token)):
            s.revoked=True; s.digest=""; s.previous_digest=""
            return None  # commit revocation before responding 401
        raise unauthorized()
    replacement = s.id + '.' + secrets.token_urlsafe(48)
    s.previous_digest = s.digest; s.digest = digest(replacement); s.last_seen = timestamp()
    return {'access_token':create_access_token(u.id,s.id), 'refresh_token':replacement,
            'token_type':'bearer','session_id':s.id,'remember':s.remember,
            'expires_at':s.expires,'idle_seconds':get_settings().session_idle_seconds,
            'user':UserOut.model_validate(u)}

def revoke_secret(db, token):
    s = db.get(LoginSession, token.split('.',1)[0])
    if s and hmac.compare_digest(s.digest,digest(token)):
        s.revoked = True; s.digest = ''; s.previous_digest = ''
