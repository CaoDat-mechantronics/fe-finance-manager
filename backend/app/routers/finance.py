from datetime import date
from fastapi import APIRouter, Depends, HTTPException, Query, status
from ..database import get_db, Session, atomic
from ..dependencies import get_membership, require_leader, require_member, write_log
from ..models import Category, GroupMember, Loan, Saving, SavingMovement, Transaction, User
from ..schemas import (
    CategoryCreate, CategoryOut, LoanCreate, LoanOut, MovementCreate,
    SavingCreate, SavingOut, TransactionCreate, TransactionOut, TransactionUpdate,
)
from ..security import get_current_user
router = APIRouter(prefix="/api/finance", tags=["Finance"])
def validate_kind(value: str, allowed: set[str], label: str = "Loại"):
    if value not in allowed:
        raise HTTPException(400, f"{label} phải là một trong: {', '.join(sorted(allowed))}")
def scoped(db, model, current_user, group_id, personal_only=False):
    if group_id is not None:
        require_member(db, group_id, current_user.id)
        return db.find(model, group_id=group_id)
    return db.find(model, owner_id=current_user.id, **({'group_id': None} if personal_only else {}))

def managed_savings(db, user_id, group_id=None):
    if group_id is not None:
        rows = db.find(Saving, group_id=group_id)
        return [r for r in rows if saving_manager_id(r) == user_id]
    rows = db.find(Saving, manager_id=user_id)
    rows += db.find(Saving, owner_id=user_id, manager_id=None)
    return rows

def saving_manager_id(saving: Saving) -> int:
    return saving.manager_id or saving.owner_id
def may_modify_saving(db: Session, saving: Saving, user_id: int):
    # v1.0.5: người quản lý khoản tiết kiệm cũng được gửi thêm / rút / tất toán
    if saving_manager_id(saving) == user_id:
        if saving.group_id is not None:
            require_member(db, saving.group_id, user_id)
        return
    may_modify_group_item(db, saving.group_id, saving.owner_id, user_id)
def may_modify_group_item(db: Session, group_id: int | None, owner_id: int, user_id: int):
    if group_id is None:
        if owner_id != user_id:
            raise HTTPException(403, "Bạn không có quyền thay đổi dữ liệu này")
        return
    member = require_member(db, group_id, user_id)
    if owner_id != user_id and member.role != "leader":
        raise HTTPException(403, "Chỉ người tạo hoặc trưởng nhóm được thay đổi dữ liệu này")
@router.get("/categories", response_model=list[CategoryOut])
def list_categories(group_id: int | None = None, kind: str | None = None, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    rows = db.find(Category, owner_id=current_user.id, group_id=None)
    if group_id is not None:
        require_member(db, group_id, current_user.id)
        rows += db.find(Category, group_id=group_id)
    return sorted([r for r in rows if not kind or r.kind == kind], key=lambda r:(r.kind,r.name))
@router.post("/categories", response_model=CategoryOut, status_code=status.HTTP_201_CREATED)
@atomic
def create_category(payload: CategoryCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    validate_kind(payload.kind, {"income", "expense"})
    if payload.group_id is not None:
        require_member(db, payload.group_id, current_user.id)
    category = Category(**payload.model_dump(), owner_id=current_user.id)
    db.add(category)
    db.flush()
    write_log(db, current_user, "create", "category", category.id, f"Tạo danh mục {category.name}", category.group_id)
    db.commit()
    db.refresh(category)
    return category
@router.delete("/categories/{category_id}", status_code=204)
@atomic
def delete_category(category_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    category = db.get(Category, category_id)
    if not category:
        raise HTTPException(404, "Không tìm thấy danh mục")
    if category.group_id is None:
        if category.owner_id != current_user.id:
            raise HTTPException(403, "Bạn không có quyền xóa danh mục này")
    elif category.owner_id != current_user.id:
        require_leader(db, category.group_id, current_user.id)
    else:
        require_member(db, category.group_id, current_user.id)
    used_by = db.first(Transaction, category_id=category.id)
    if used_by is not None:
        raise HTTPException(409, "Danh mục đang được dùng bởi giao dịch. Hãy đổi hoặc xóa các giao dịch đó trước.")
    write_log(db, current_user, "delete", "category", category.id, f"Xóa danh mục {category.name}", category.group_id)
    db.delete(category)
    db.commit()
@router.get("/transactions", response_model=list[TransactionOut])
def list_transactions(
    date_from: date | None = None,
    date_to: date | None = None,
    group_id: int | None = None,
    kind: str | None = None,
    db: Session = Depends(get_db), current_user: User = Depends(get_current_user),
):
    rows = scoped(db, Transaction, current_user, group_id)
    if kind: validate_kind(kind, {"income", "expense"})
    return sorted([r for r in rows if (not date_from or r.transaction_date >= date_from) and (not date_to or r.transaction_date <= date_to) and (not kind or r.kind == kind)], key=lambda r:(r.transaction_date,r.created_at), reverse=True)
@router.post("/transactions", response_model=TransactionOut, status_code=status.HTTP_201_CREATED)
@atomic
def create_transaction(payload: TransactionCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    validate_kind(payload.kind, {"income", "expense"})
    if payload.group_id is not None:
        require_member(db, payload.group_id, current_user.id)
    category = db.get(Category, payload.category_id)
    if not category or category.kind != payload.kind:
        raise HTTPException(400, "Danh mục không tồn tại hoặc không đúng loại")
    if not ((category.group_id is None and category.owner_id == current_user.id) or (category.group_id is not None and category.group_id == payload.group_id)):
        raise HTTPException(403, "Bạn không có quyền dùng danh mục này")
    transaction = Transaction(**payload.model_dump(), owner_id=current_user.id)
    db.add(transaction)
    db.flush()
    write_log(db, current_user, "create", "transaction", transaction.id, f"Thêm {payload.kind}: {payload.title} - {payload.amount:,.0f}", payload.group_id)
    db.commit()
    return transaction
@router.patch("/transactions/{transaction_id}", response_model=TransactionOut)
@atomic
def update_transaction(transaction_id: int, payload: TransactionUpdate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    transaction = db.get(Transaction, transaction_id)
    if not transaction:
        raise HTTPException(404, "Không tìm thấy khoản thu/chi")
    may_modify_group_item(db, transaction.group_id, transaction.owner_id, current_user.id)
    values = payload.model_dump(exclude_unset=True)
    next_kind = values.get("kind", transaction.kind)
    validate_kind(next_kind, {"income", "expense"})
    if "category_id" in values or "kind" in values:
        category = db.get(Category, values.get("category_id", transaction.category_id))
        if not category or category.kind != next_kind:
            raise HTTPException(400, "Danh mục không tồn tại hoặc không đúng loại")
        if not ((category.group_id is None and category.owner_id in {current_user.id, transaction.owner_id}) or (category.group_id is not None and category.group_id == transaction.group_id)):
            raise HTTPException(403, "Bạn không có quyền dùng danh mục này")
    if any(values.get(k, True) is None for k in ("title", "kind", "amount", "transaction_date", "category_id")):
        raise HTTPException(400, "Trường bắt buộc không được bỏ trống")
    for field, value in values.items():
        setattr(transaction, field, value)
    write_log(db, current_user, "update", "transaction", transaction.id, f"Cập nhật {transaction.title}", transaction.group_id)
    db.commit()
    return transaction
@router.delete("/transactions/{transaction_id}", status_code=204)
@atomic
def delete_transaction(transaction_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    transaction = db.get(Transaction, transaction_id)
    if not transaction:
        raise HTTPException(404, "Không tìm thấy khoản thu/chi")
    may_modify_group_item(db, transaction.group_id, transaction.owner_id, current_user.id)
    write_log(db, current_user, "delete", "transaction", transaction.id, f"Xóa {transaction.title} - {transaction.amount:,.0f}", transaction.group_id)
    db.delete(transaction)
    db.commit()
@router.get("/savings", response_model=list[SavingOut])
def list_savings(group_id: int | None = None, status_filter: str | None = Query(default=None, alias="status"), db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    if group_id is not None:
        rows = scoped(db, Saving, current_user, group_id)
    else:
        rows = managed_savings(db, current_user.id)
    return sorted([r for r in rows if not status_filter or r.status == status_filter], key=lambda r:(r.status,r.maturity_date or date.min,-r.created_at.timestamp()))
@router.post("/savings", response_model=SavingOut, status_code=status.HTTP_201_CREATED)
@atomic
def create_saving(payload: SavingCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    if payload.group_id is not None:
        require_member(db, payload.group_id, current_user.id)
    data = payload.model_dump()
    manager = current_user
    if payload.group_id is not None and payload.manager_id and payload.manager_id != current_user.id:
        if not get_membership(db, payload.group_id, payload.manager_id):
            raise HTTPException(400, "Người quản lý phải là thành viên của nhóm")
        manager = db.get(User, payload.manager_id)
    data["manager_id"] = manager.id
    data["manager_name"] = data.get("manager_name") or manager.full_name
    saving = Saving(**data, current_amount=payload.initial_amount, owner_id=current_user.id)
    db.add(saving)
    db.flush()
    write_log(db, current_user, "create", "saving", saving.id, f"Tạo khoản tiết kiệm {saving.name} - {saving.initial_amount:,.0f}", saving.group_id)
    db.commit()
    db.refresh(saving)
    return saving
@router.post("/savings/{saving_id}/movements", response_model=SavingOut)
@atomic
def add_saving_movement(saving_id: int, payload: MovementCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    validate_kind(payload.kind, {"deposit", "withdraw"})
    saving = db.get(Saving, saving_id)
    if not saving:
        raise HTTPException(404, "Không tìm thấy khoản tiết kiệm")
    may_modify_saving(db, saving, current_user.id)
    if saving.status != "active":
        raise HTTPException(400, "Khoản tiết kiệm đã đóng")
    if payload.kind == "withdraw" and payload.amount > saving.current_amount:
        raise HTTPException(400, "Số tiền rút vượt quá số dư")
    saving.current_amount += payload.amount if payload.kind == "deposit" else -payload.amount
    db.add(SavingMovement(saving_id=saving.id, actor_id=current_user.id, **payload.model_dump()))
    write_log(db, current_user, payload.kind, "saving", saving.id, f"{payload.kind} {payload.amount:,.0f} vào {saving.name}", saving.group_id)
    db.commit()
    db.refresh(saving)
    return saving
@router.get("/savings/{saving_id}/movements")
def list_saving_movements(saving_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    saving = db.get(Saving, saving_id)
    if not saving:
        raise HTTPException(404, "Không tìm thấy khoản tiết kiệm")
    may_modify_saving(db, saving, current_user.id)
    rows = sorted(db.find(SavingMovement, saving_id=saving_id), key=lambda r:r.movement_date, reverse=True)
    return [{"id": row.id, "kind": row.kind, "amount": row.amount, "movement_date": row.movement_date, "note": row.note, "actor_id": row.actor_id} for row in rows]
@router.patch("/savings/{saving_id}/close", response_model=SavingOut)
@atomic
def close_saving(saving_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    saving = db.get(Saving, saving_id)
    if not saving:
        raise HTTPException(404, "Không tìm thấy khoản tiết kiệm")
    may_modify_saving(db, saving, current_user.id)
    if saving.status != "active":
        raise HTTPException(400, "Khoản tiết kiệm đã đóng")
    saving.status = "matured" if saving.maturity_date and saving.maturity_date <= date.today() else "withdrawn"
    saving.closed_date = date.today()
    write_log(db, current_user, "close", "saving", saving.id, f"Đóng khoản tiết kiệm {saving.name}", saving.group_id)
    db.commit()
    db.refresh(saving)
    return saving
@router.get("/loans", response_model=list[LoanOut])
def list_loans(group_id: int | None = None, kind: str | None = None, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    rows = scoped(db, Loan, current_user, group_id)
    if kind: validate_kind(kind, {"lent", "debt"})
    return sorted([r for r in rows if not kind or r.kind == kind], key=lambda r:(r.status,r.due_date or date.min,-r.created_at.timestamp()))
@router.post("/loans", response_model=LoanOut, status_code=status.HTTP_201_CREATED)
@atomic
def create_loan(payload: LoanCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    validate_kind(payload.kind, {"lent", "debt"})
    if payload.group_id is not None:
        require_member(db, payload.group_id, current_user.id)
    loan = Loan(**payload.model_dump(), owner_id=current_user.id)
    db.add(loan)
    db.flush()
    write_log(db, current_user, "create", "loan", loan.id, f"Tạo khoản {loan.kind}: {loan.counterparty} - {loan.amount:,.0f}", loan.group_id)
    db.commit()
    db.refresh(loan)
    return loan
@router.patch("/loans/{loan_id}/settle", response_model=LoanOut)
@atomic
def settle_loan(loan_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    loan = db.get(Loan, loan_id)
    if not loan:
        raise HTTPException(404, "Không tìm thấy khoản vay/nợ")
    may_modify_group_item(db, loan.group_id, loan.owner_id, current_user.id)
    loan.status = "settled"
    write_log(db, current_user, "settle", "loan", loan.id, f"Đánh dấu đã tất toán: {loan.counterparty}", loan.group_id)
    db.commit()
    db.refresh(loan)
    return loan
@router.delete("/loans/{loan_id}", status_code=204)
@atomic
def delete_loan(loan_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    loan = db.get(Loan, loan_id)
    if not loan:
        raise HTTPException(404, "Không tìm thấy khoản vay/nợ")
    may_modify_group_item(db, loan.group_id, loan.owner_id, current_user.id)
    write_log(db, current_user, "delete", "loan", loan.id, f"Xóa khoản vay/nợ {loan.counterparty}", loan.group_id)
    db.delete(loan)
    db.commit()
