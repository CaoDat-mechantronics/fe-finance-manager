from datetime import datetime, timedelta, timezone
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
import jwt
from jwt import InvalidTokenError as JWTError
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError, InvalidHashError
from .database import Session
from .config import get_settings
from .database import get_db
from .models import User
settings = get_settings()
pwd_context = PasswordHasher()
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")
def hash_password(password: str) -> str:
    return pwd_context.hash(password)
def verify_password(plain_password: str, password_hash: str) -> bool:
    try:
        if password_hash.startswith(('$2a$', '$2b$', '$2y$')):
            import bcrypt
            return bcrypt.checkpw(plain_password.encode()[:72], password_hash.encode())
        return pwd_context.verify(password_hash, plain_password)
    except (VerificationError, InvalidHashError, ValueError):
        return False
def create_access_token(user_id: int, session_id: str) -> str:
    expires = datetime.now(timezone.utc) + timedelta(minutes=max(1, min(15, settings.access_token_expire_minutes)))
    return jwt.encode({"sub": str(user_id), "sid": session_id, "exp": expires, "typ": "access"}, settings.secret_key, algorithm=settings.algorithm)
def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> User:
    credentials_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Phiên đăng nhập không hợp lệ hoặc đã hết hạn",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[settings.algorithm])
        user_id = int(payload.get("sub"))
        sid = payload.get("sid")
        if payload.get("typ") != "access" or not isinstance(sid,str): raise ValueError()
    except (JWTError, TypeError, ValueError):
        raise credentials_error
    user = db.get(User, user_id)
    from .sessions import LoginSession, active
    if not active(db.get(LoginSession,sid),user):
        raise credentials_error
    user._session_id = sid
    return user
