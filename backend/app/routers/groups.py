import secrets
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Query, status
from ..database import get_db, Session, atomic
from ..dependencies import get_membership, require_leader, require_member, write_log
from ..models import Group, GroupMember, JoinRequest, User
from ..schemas import GroupCreate, GroupMemberAdd, GroupOut
from ..security import get_current_user
router = APIRouter(prefix="/api/groups", tags=["Groups"])
def serialize_group(db: Session, group: Group, user_id: int) -> dict:
    membership = get_membership(db, group.id, user_id)
    count = len(db.find(GroupMember, group_id=group.id))
    return {
        "id": group.id,
        "name": group.name,
        "description": group.description,
        "join_code": group.join_code,
        "creator_id": group.creator_id,
        "created_at": group.created_at,
        "role": membership.role if membership else None,
        "member_count": count,
    }
@router.get("", response_model=list[GroupOut])
def my_groups(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    groups = sorted([db.get(Group, m.group_id) for m in db.find(GroupMember, user_id=current_user.id)], key=lambda g:g.name)
    return [serialize_group(db, group, current_user.id) for group in groups]
@router.post("", response_model=GroupOut, status_code=status.HTTP_201_CREATED)
@atomic
def create_group(payload: GroupCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    code = secrets.token_hex(4).upper()
    while db.first(Group, join_code=code):
        code = secrets.token_hex(4).upper()
    group = Group(name=payload.name.strip(), description=payload.description, join_code=code, creator_id=current_user.id)
    db.add(group)
    db.flush()
    db.add(GroupMember(group_id=group.id, user_id=current_user.id, role="leader"))
    write_log(db, current_user, "create", "group", group.id, f"Tạo nhóm {group.name}", group.id)
    db.commit()
    db.refresh(group)
    return serialize_group(db, group, current_user.id)
@router.get("/search", response_model=list[GroupOut])
def search_groups(q: str = Query(min_length=1), db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    term = f"%{q.strip()}%"
    groups = [g for g in db.find(Group) if q.strip().casefold() in g.name.casefold() or q.strip().casefold() in g.join_code.casefold()][:30]
    return [serialize_group(db, group, current_user.id) for group in groups]
@router.post("/{group_id}/join-requests", status_code=status.HTTP_201_CREATED)
@atomic
def request_join(group_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    group = db.get(Group, group_id)
    if not group:
        raise HTTPException(404, "Không tìm thấy nhóm")
    if get_membership(db, group_id, current_user.id):
        raise HTTPException(409, "Bạn đã là thành viên nhóm")
    existing = db.first(JoinRequest, group_id=group_id, user_id=current_user.id)
    if existing and existing.status == "pending":
        raise HTTPException(409, "Yêu cầu đang chờ duyệt")
    if existing:
        existing.status = "pending"
        existing.created_at = datetime.utcnow()
        existing.reviewed_at = None
    else:
        db.add(JoinRequest(group_id=group_id, user_id=current_user.id))
    write_log(db, current_user, "request_join", "group", group_id, f"Xin tham gia nhóm {group.name}", group_id)
    db.commit()
    return {"message": "Đã gửi yêu cầu tham gia"}
@router.get("/{group_id}/members")
def list_members(group_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    require_member(db, group_id, current_user.id)
    members = sorted(db.find(GroupMember, group_id=group_id), key=lambda m:(m.role,m.joined_at))
    return [{"id": m.id, "user_id": m.user_id, "full_name": m.user.full_name, "email": m.user.email, "role": m.role, "joined_at": m.joined_at} for m in members]
@router.post("/{group_id}/members", status_code=status.HTTP_201_CREATED)
@atomic
def add_member(group_id: int, payload: GroupMemberAdd, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    require_leader(db, group_id, current_user.id)
    user = db.first(User, email=payload.email.lower().strip())
    if not user or not user.is_active:
        raise HTTPException(404, "Không tìm thấy người dùng với email này")
    if get_membership(db, group_id, user.id):
        raise HTTPException(409, "Người dùng đã là thành viên nhóm")
    db.add(GroupMember(group_id=group_id, user_id=user.id, role="member"))
    pending = db.first(JoinRequest, group_id=group_id, user_id=user.id, status="pending")
    if pending:
        pending.status = "approved"
        pending.reviewed_at = datetime.utcnow()
    write_log(db, current_user, "add_member", "member", user.id, f"Thêm {user.full_name} vào nhóm", group_id)
    db.commit()
    return {"message": "Đã thêm thành viên", "user_id": user.id, "full_name": user.full_name, "email": user.email, "role": "member"}
@router.get("/{group_id}/join-requests")
def list_requests(group_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    require_leader(db, group_id, current_user.id)
    requests = sorted(db.find(JoinRequest, group_id=group_id, status="pending"), key=lambda r:r.created_at)
    return [{"id": r.id, "user_id": r.user_id, "full_name": r.user.full_name, "email": r.user.email, "status": r.status, "created_at": r.created_at} for r in requests]
@router.patch("/{group_id}/join-requests/{request_id}")
@atomic
def review_request(group_id: int, request_id: int, action: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    require_leader(db, group_id, current_user.id)
    request = db.get(JoinRequest, request_id)
    if not request or request.group_id != group_id or request.status != "pending":
        raise HTTPException(404, "Không tìm thấy yêu cầu đang chờ")
    if action not in {"approve", "reject"}:
        raise HTTPException(400, "action phải là approve hoặc reject")
    request.status = "approved" if action == "approve" else "rejected"
    request.reviewed_at = datetime.utcnow()
    if action == "approve" and not get_membership(db, group_id, request.user_id):
        db.add(GroupMember(group_id=group_id, user_id=request.user_id, role="member"))
    write_log(db, current_user, action, "join_request", request.id, f"{action} yêu cầu của {request.user.full_name}", group_id)
    db.commit()
    return {"message": "Đã xử lý yêu cầu"}
@router.patch("/{group_id}/members/{user_id}/role")
@atomic
def update_role(group_id: int, user_id: int, role: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    require_leader(db, group_id, current_user.id)
    if role not in {"leader", "member"}:
        raise HTTPException(400, "Vai trò không hợp lệ")
    member = get_membership(db, group_id, user_id)
    if not member:
        raise HTTPException(404, "Không tìm thấy thành viên")
    if user_id == current_user.id and role != "leader":
        leaders = len(db.find(GroupMember, group_id=group_id, role="leader"))
        if leaders <= 1:
            raise HTTPException(400, "Nhóm phải còn ít nhất một trưởng nhóm")
    member.role = role
    write_log(db, current_user, "change_role", "member", user_id, f"Đổi vai trò {member.user.full_name} thành {role}", group_id)
    db.commit()
    return {"message": "Đã cập nhật vai trò"}
@router.delete("/{group_id}/members/{user_id}", status_code=204)
@atomic
def remove_member(group_id: int, user_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    require_leader(db, group_id, current_user.id)
    member = get_membership(db, group_id, user_id)
    if not member:
        raise HTTPException(404, "Không tìm thấy thành viên")
    if member.role == "leader":
        leaders = len(db.find(GroupMember, group_id=group_id, role="leader"))
        if leaders <= 1:
            raise HTTPException(400, "Không thể xóa trưởng nhóm duy nhất")
    name = member.user.full_name
    db.delete(member)
    write_log(db, current_user, "remove", "member", user_id, f"Xóa {name} khỏi nhóm", group_id)
    db.commit()
