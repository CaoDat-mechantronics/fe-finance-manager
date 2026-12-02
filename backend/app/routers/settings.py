from fastapi import APIRouter, Depends, HTTPException
from ..database import get_db, Session, atomic
from ..models import User
from ..schemas import PasswordChange, PreferencesUpdate, UserOut
from ..security import get_current_user, hash_password, verify_password
router = APIRouter(prefix="/api/settings", tags=["Settings"])
@router.patch("/preferences", response_model=UserOut)
@atomic
def update_preferences(payload: PreferencesUpdate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    if payload.currency is not None:
        if payload.currency not in {"VND", "USD", "EUR"}:
            raise HTTPException(400, "Đơn vị tiền tệ không được hỗ trợ")
        current_user.currency = payload.currency
    if payload.theme is not None:
        if payload.theme not in {"light", "dark", "system"}:
            raise HTTPException(400, "Giao diện không hợp lệ")
        current_user.theme = payload.theme
    db.commit()
    db.refresh(current_user)
    return current_user
@router.post("/change-password")
@atomic
def change_password(payload: PasswordChange, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    if not verify_password(payload.current_password, current_user.password_hash):
        raise HTTPException(400, "Mật khẩu hiện tại không đúng")
    current_user.password_hash = hash_password(payload.new_password)
    current_user.auth_epoch += 1
    db.commit()
    return {"message": "Đổi mật khẩu thành công"}
