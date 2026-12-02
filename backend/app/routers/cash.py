"""v1.0.5 — Nguồn tiền hiện tại và Thống kê nguồn tiền.

Tiền đang cầm của một người = số tiền khai báo ở lần thống kê gần nhất
    + khoản thu sau ngày thống kê − khoản chi sau ngày thống kê
    − tiền gửi vào tiết kiệm (mở mới / gửi thêm) sau ngày thống kê
    + tiền rút / tất toán tiết kiệm mà người đó quản lý sau ngày thống kê.
"Sau ngày thống kê" = từ ngày kế tiếp đến hôm nay (số khai báo được hiểu là số tiền cuối ngày thống kê).
Phạm vi cá nhân: giao dịch do người đó tạo + mọi khoản tiết kiệm họ quản lý.
Phạm vi nhóm: giao dịch thuộc nhóm do thành viên đó tạo + khoản tiết kiệm của nhóm do họ quản lý.
"""
from datetime import date
from fastapi import APIRouter, Depends, HTTPException, status
from ..database import get_db, Session, atomic
from ..dependencies import get_membership, require_member, write_log
from ..models import CashSnapshot, GroupMember, Loan, Saving, SavingMovement, Transaction, User
from ..schemas import CashSnapshotCreate
from ..security import get_current_user
router = APIRouter(prefix="/api/cash", tags=["Cash"])
from .finance import managed_savings

def member_position(db: Session, user: User, group_id: int | None) -> dict:
    today = date.today()
    snapshots = db.find(CashSnapshot, user_id=user.id, group_id=group_id)
    snapshot = max((r for r in snapshots if r.snapshot_date <= today), key=lambda r:(r.snapshot_date,r.id), default=None)
    since = snapshot.snapshot_date if snapshot else None
    def after(day): return day is not None and day <= today and (since is None or day > since)
    scope = {'group_id':group_id} if group_id is not None else {}
    txs = db.find(Transaction, owner_id=user.id, **scope)
    income = sum(r.amount for r in txs if r.kind=='income' and after(r.transaction_date))
    expense = sum(r.amount for r in txs if r.kind=='expense' and after(r.transaction_date))
    savings = managed_savings(db,user.id,group_id)
    moves = [m for r in savings for m in db.find(SavingMovement,saving_id=r.id) if after(m.movement_date)]
    opened = sum(r.initial_amount for r in savings if after(r.deposit_date))
    moved_in = sum(m.amount for m in moves if m.kind=='deposit')
    moved_out = sum(m.amount for m in moves if m.kind=='withdraw')
    closed = sum(r.current_amount for r in savings if after(r.closed_date))
    active = [r for r in savings if r.status=='active']
    saving_active = sum(r.current_amount for r in active)
    saving_count = len(active)
    loans = db.find(Loan, owner_id=user.id, status='active', **scope)
    lent = sum(r.amount for r in loans if r.kind=='lent')
    debt = sum(r.amount for r in loans if r.kind=='debt')
    base = float(snapshot.amount) if snapshot else 0.0
    saving_out = opened + moved_in
    saving_in = moved_out + closed
    return {
        "user_id": user.id,
        "full_name": user.full_name,
        "snapshot_id": snapshot.id if snapshot else None,
        "snapshot_date": since,
        "snapshot_amount": base,
        "income": income,
        "expense": expense,
        "saving_out": saving_out,
        "saving_in": saving_in,
        "current": base + income - expense - saving_out + saving_in,
        "saving_active": saving_active,
        "saving_count": saving_count,
        "lent_active": lent,
        "debt_active": debt,
    }
@router.get("/overview")
def overview(group_id: int | None = None, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    if group_id is not None:
        require_member(db, group_id, current_user.id)
        users = [m.user for m in sorted(db.find(GroupMember,group_id=group_id),key=lambda m:(m.role,m.joined_at))]
    else:
        users = [current_user]
    members = [member_position(db, user, group_id) for user in users]
    totals = {key: sum(row[key] for row in members) for key in ("current", "income", "expense", "saving_active", "lent_active", "debt_active")}
    return {"scope": "group" if group_id is not None else "personal", "group_id": group_id, "today": date.today(), "members": members, "totals": totals}
@router.get("/snapshots")
def list_snapshots(group_id: int | None = None, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    if group_id is not None:
        require_member(db,group_id,current_user.id)
        rows = db.find(CashSnapshot,group_id=group_id)
    else:
        rows = db.find(CashSnapshot,user_id=current_user.id,group_id=None)
    rows = sorted(rows,key=lambda r:(r.snapshot_date,r.id),reverse=True)[:200]
    return [{"id": r.id, "user_id": r.user_id, "full_name": r.user.full_name, "group_id": r.group_id, "snapshot_date": r.snapshot_date, "amount": r.amount, "note": r.note, "created_at": r.created_at} for r in rows]
@router.post("/snapshots", status_code=status.HTTP_201_CREATED)
@atomic
def save_snapshots(payload: CashSnapshotCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    is_leader = False
    if payload.group_id is not None:
        is_leader = require_member(db, payload.group_id, current_user.id).role == "leader"
    saved = []
    for entry in payload.entries:
        user_id = entry.user_id or current_user.id
        if payload.group_id is None:
            if user_id != current_user.id:
                raise HTTPException(403, "Thống kê cá nhân chỉ khai báo được số tiền của chính bạn")
        else:
            if not get_membership(db, payload.group_id, user_id):
                raise HTTPException(400, "Người được khai báo không phải thành viên nhóm")
            if user_id != current_user.id and not is_leader:
                raise HTTPException(403, "Chỉ trưởng nhóm được khai báo số tiền cho thành viên khác")
        row = db.first(CashSnapshot,user_id=user_id,group_id=payload.group_id,snapshot_date=payload.snapshot_date)
        if row:
            row.amount = entry.amount
            row.note = payload.note
            row.created_by = current_user.id
        else:
            row = CashSnapshot(user_id=user_id, group_id=payload.group_id, snapshot_date=payload.snapshot_date, amount=entry.amount, note=payload.note, created_by=current_user.id)
            db.add(row)
        db.flush()
        saved.append(row.id)
        name = db.get(User, user_id).full_name
        write_log(db, current_user, "cash_snapshot", "cash_snapshot", row.id, f"Thống kê ngày {payload.snapshot_date:%d/%m/%Y}: {name} đang có {entry.amount:,.0f}", payload.group_id)
    db.commit()
    return {"message": "Đã lưu thống kê", "ids": saved}
@router.delete("/snapshots/{snapshot_id}", status_code=204)
@atomic
def delete_snapshot(snapshot_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    row = db.get(CashSnapshot, snapshot_id)
    if not row:
        raise HTTPException(404, "Không tìm thấy bản thống kê")
    if row.group_id is None:
        if row.user_id != current_user.id:
            raise HTTPException(403, "Không có quyền xóa bản thống kê này")
    else:
        member = require_member(db, row.group_id, current_user.id)
        if row.user_id != current_user.id and member.role != "leader":
            raise HTTPException(403, "Chỉ trưởng nhóm được xóa thống kê của thành viên khác")
    write_log(db, current_user, "delete", "cash_snapshot", row.id, f"Xóa thống kê ngày {row.snapshot_date:%d/%m/%Y} của {row.user.full_name}", row.group_id)
    db.delete(row)
    db.commit()
