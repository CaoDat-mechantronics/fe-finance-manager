from datetime import date
from fastapi import APIRouter, Depends, HTTPException, status
from ..database import get_db, Session, atomic
from ..dependencies import require_member, write_log
from ..models import FinancialGoal, User
from ..schemas import GoalCreate, GoalOut, GoalUpdate
from ..security import get_current_user
router = APIRouter(prefix="/api/goals", tags=["Goals"])
@router.get("", response_model=list[GoalOut])
def list_goals(group_id: int | None = None, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    if group_id is not None:
        require_member(db, group_id, current_user.id)
        rows = db.find(FinancialGoal, group_id=group_id)
    else:
        rows = db.find(FinancialGoal, owner_id=current_user.id, group_id=None)
    return sorted(rows, key=lambda r:(r.target_date or date.min, -r.created_at.timestamp()))
@router.post("", response_model=GoalOut, status_code=status.HTTP_201_CREATED)
@atomic
def create_goal(payload: GoalCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    if payload.group_id is not None:
        require_member(db, payload.group_id, current_user.id)
    goal = FinancialGoal(**payload.model_dump(), owner_id=current_user.id)
    db.add(goal)
    db.flush()
    write_log(db, current_user, "create", "goal", goal.id, f"Tạo mục tiêu {goal.name} - {goal.target_amount:,.0f}", goal.group_id)
    db.commit()
    db.refresh(goal)
    return goal
@router.patch("/{goal_id}", response_model=GoalOut)
@atomic
def update_goal(goal_id: int, payload: GoalUpdate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    goal = db.get(FinancialGoal, goal_id)
    if not goal:
        raise HTTPException(404, "Không tìm thấy mục tiêu")
    if goal.group_id is not None:
        member = require_member(db, goal.group_id, current_user.id)
        if goal.owner_id != current_user.id and member.role != "leader":
            raise HTTPException(403, "Không có quyền cập nhật mục tiêu này")
    elif goal.owner_id != current_user.id:
        raise HTTPException(403, "Không có quyền cập nhật mục tiêu này")
    values = payload.model_dump(exclude_unset=True)
    if any(values.get(k,True) is None for k in ("name","target_amount","saved_amount")):
        raise HTTPException(400,"Trường bắt buộc không được bỏ trống")
    for field, value in values.items():
        setattr(goal, field, value)
    write_log(db, current_user, "update", "goal", goal.id, f"Cập nhật mục tiêu {goal.name}", goal.group_id)
    db.commit()
    db.refresh(goal)
    return goal
@router.delete("/{goal_id}", status_code=204)
@atomic
def delete_goal(goal_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    goal = db.get(FinancialGoal, goal_id)
    if not goal:
        raise HTTPException(404, "Không tìm thấy mục tiêu")
    if goal.group_id is not None:
        member = require_member(db, goal.group_id, current_user.id)
        if goal.owner_id != current_user.id and member.role != "leader":
            raise HTTPException(403, "Không có quyền xóa mục tiêu này")
    elif goal.owner_id != current_user.id:
        raise HTTPException(403, "Không có quyền xóa mục tiêu này")
    write_log(db, current_user, "delete", "goal", goal.id, f"Xóa mục tiêu {goal.name}", goal.group_id)
    db.delete(goal)
    db.commit()
