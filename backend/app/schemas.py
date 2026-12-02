from datetime import date, datetime
from pydantic import BaseModel, ConfigDict, EmailStr, Field
class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)
class UserCreate(BaseModel):
    remember: bool = False
    device_label: str = Field(default="", max_length=150)
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=8, max_length=128)
class UserLogin(BaseModel):
    remember: bool = False
    device_label: str = Field(default="", max_length=150)
    email: EmailStr
    password: str
class UserOut(ORMModel):
    id: int
    email: EmailStr
    full_name: str
    currency: str
    theme: str
class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut
    refresh_token: str
    session_id: str
    remember: bool
    expires_at: int
    idle_seconds: int
class GroupCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str | None = None
class GroupOut(ORMModel):
    id: int
    name: str
    description: str | None
    join_code: str
    creator_id: int
    created_at: datetime
    role: str | None = None
    member_count: int | None = None
class GroupMemberAdd(BaseModel):
    email: EmailStr
class CategoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    kind: str
    color: str = "#64748b"
    icon: str = "•"
    group_id: int | None = None
class CategoryOut(ORMModel):
    id: int
    name: str
    kind: str
    color: str
    icon: str
    group_id: int | None
class TransactionCreate(BaseModel):
    title: str = Field(min_length=1, max_length=150)
    kind: str
    amount: float = Field(gt=0)
    transaction_date: date
    category_id: int
    note: str | None = None
    group_id: int | None = None
class TransactionUpdate(BaseModel):
    title: str | None = None
    kind: str | None = None
    amount: float | None = Field(default=None, gt=0)
    transaction_date: date | None = None
    category_id: int | None = None
    note: str | None = None
class TransactionOut(ORMModel):
    id: int
    title: str
    kind: str
    amount: float
    transaction_date: date
    note: str | None
    owner_id: int
    group_id: int | None
    created_at: datetime
    owner: UserOut
    category: CategoryOut
class SavingCreate(BaseModel):
    name: str
    initial_amount: float = Field(ge=0)
    deposit_date: date
    maturity_date: date | None = None
    expected_interest_rate: float = Field(default=0, ge=0)
    manager_name: str | None = None
    manager_id: int | None = None
    group_id: int | None = None
class SavingOut(ORMModel):
    id: int
    name: str
    initial_amount: float
    current_amount: float
    deposit_date: date
    maturity_date: date | None
    expected_interest_rate: float
    status: str
    manager_name: str | None
    owner_id: int
    group_id: int | None
    manager_id: int | None = None
    closed_date: date | None = None
class MovementCreate(BaseModel):
    kind: str
    amount: float = Field(gt=0)
    movement_date: date
    note: str | None = None
class LoanCreate(BaseModel):
    kind: str
    counterparty: str
    amount: float = Field(gt=0)
    start_date: date
    due_date: date | None = None
    interest_rate: float = Field(default=0, ge=0)
    note: str | None = None
    group_id: int | None = None
class LoanOut(ORMModel):
    id: int
    kind: str
    counterparty: str
    amount: float
    start_date: date
    due_date: date | None
    interest_rate: float
    status: str
    note: str | None
    owner_id: int
    group_id: int | None
class GoalCreate(BaseModel):
    name: str
    target_amount: float = Field(gt=0)
    saved_amount: float = Field(default=0, ge=0)
    target_date: date | None = None
    note: str | None = None
    group_id: int | None = None
class GoalUpdate(BaseModel):
    name: str | None = None
    target_amount: float | None = Field(default=None, gt=0)
    saved_amount: float | None = Field(default=None, ge=0)
    target_date: date | None = None
    note: str | None = None
class GoalOut(ORMModel):
    id: int
    name: str
    target_amount: float
    saved_amount: float
    target_date: date | None
    note: str | None
    owner_id: int
    group_id: int | None
class PasswordChange(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=128)
class PreferencesUpdate(BaseModel):
    currency: str | None = None
    theme: str | None = None
class CashEntry(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    user_id: int | None = None
    amount: float
class CashSnapshotCreate(BaseModel):
    snapshot_date: date
    group_id: int | None = None
    note: str | None = None
    entries: list[CashEntry] = Field(min_length=1)
