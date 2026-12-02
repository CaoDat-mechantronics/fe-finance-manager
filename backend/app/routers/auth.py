from fastapi import APIRouter, Depends, HTTPException, status
from ..database import get_db, Session, atomic
from ..models import Category, User
from ..schemas import Token, UserCreate, UserLogin, UserOut
from ..security import create_access_token, get_current_user, hash_password, verify_password
router = APIRouter(prefix="/api/auth", tags=["Authentication"])
DEFAULT_CATEGORIES = [
    ("Lương", "income", "#16a34a", "💼"),
    ("Thưởng", "income", "#059669", "🎁"),
    ("Thu nhập khác", "income", "#0d9488", "＋"),
    ("Ăn uống", "expense", "#ef4444", "🍜"),
    ("Đi lại", "expense", "#f97316", "🚌"),
    ("Nhà ở", "expense", "#8b5cf6", "🏠"),
    ("Mua sắm", "expense", "#ec4899", "🛍"),
    ("Y tế", "expense", "#06b6d4", "✚"),
    ("Giáo dục", "expense", "#3b82f6", "📚"),
    ("Khác", "expense", "#64748b", "•••"),
]
@router.post("/register", response_model=Token, status_code=status.HTTP_201_CREATED)
@atomic
def register(payload: UserCreate, db: Session = Depends(get_db)):
    email = payload.email.lower().strip()
    if db.first(User, email=email):
        raise HTTPException(status_code=409, detail="Email đã được sử dụng")
    user = User(email=email, full_name=payload.full_name.strip(), password_hash=hash_password(payload.password))
    db.add(user)
    db.flush()
    for name, kind, color, icon in DEFAULT_CATEGORIES:
        db.add(Category(name=name, kind=kind, color=color, icon=icon, owner_id=user.id))
    db.commit()
    db.refresh(user)
    return Token(access_token=create_access_token(user.id), user=UserOut.model_validate(user))
@router.post("/login", response_model=Token)
def login(payload: UserLogin, db: Session = Depends(get_db)):
    user = db.first(User, email=payload.email.lower().strip())
    if not user or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Email hoặc mật khẩu không đúng")
    return Token(access_token=create_access_token(user.id), user=UserOut.model_validate(user))
@router.get("/me", response_model=UserOut)
def me(current_user: User = Depends(get_current_user)):
    return current_user
