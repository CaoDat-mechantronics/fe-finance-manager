from fastapi import HTTPException, status
from .database import Session
from .models import AuditLog, GroupMember, User
def get_membership(db: Session, group_id: int, user_id: int) -> GroupMember | None:
    return db.first(GroupMember, group_id=group_id, user_id=user_id)
def require_member(db: Session, group_id: int, user_id: int) -> GroupMember:
    member = get_membership(db, group_id, user_id)
    if not member:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Bạn không phải thành viên nhóm")
    return member
def require_leader(db: Session, group_id: int, user_id: int) -> GroupMember:
    member = require_member(db, group_id, user_id)
    if member.role != "leader":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Chỉ trưởng nhóm được thực hiện thao tác này")
    return member
def write_log(db: Session, actor: User, action: str, entity_type: str, entity_id: int | None, detail: str, group_id: int | None = None):
    db.add(AuditLog(actor_id=actor.id, group_id=group_id, action=action, entity_type=entity_type, entity_id=entity_id, detail=detail))
