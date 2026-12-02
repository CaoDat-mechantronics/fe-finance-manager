from datetime import date
from collections import defaultdict
from fastapi import APIRouter, Depends, Query, HTTPException
from ..database import get_db, Session
from ..dependencies import require_member
from ..models import AuditLog, Category, Transaction, User
from ..security import get_current_user
from .finance import scoped
router = APIRouter(prefix='/api/reports',tags=['Reports'])

def scoped_transactions(db,user,date_from,date_to,group_id):
    return [r for r in scoped(db,Transaction,user,group_id) if date_from <= r.transaction_date <= date_to]

@router.get('/summary')
def summary(date_from:date,date_to:date,group_id:int|None=None,db:Session=Depends(get_db),current_user:User=Depends(get_current_user)):
    if date_from>date_to: date_from,date_to=date_to,date_from
    rows=scoped_transactions(db,current_user,date_from,date_to,group_id)
    totals=defaultdict(float); cats=defaultdict(float); days=defaultdict(float); members=defaultdict(float)
    for r in rows:
        totals[r.kind]+=r.amount; cats[r.category_id,r.kind]+=r.amount; days[r.transaction_date,r.kind]+=r.amount
        if group_id is not None: members[r.owner_id,r.kind]+=r.amount
    by_category=[]
    for (id,kind),amount in sorted(cats.items(),key=lambda x:x[1],reverse=True):
        c=db.get(Category,id)
        if c: by_category.append(dict(category_id=id,category_name=c.name,color=c.color,kind=kind,amount=amount))
    by_member=[]
    for (id,kind),amount in members.items():
        u=db.get(User,id)
        if u: by_member.append(dict(user_id=id,full_name=u.full_name,kind=kind,amount=amount))
    return dict(date_from=date_from,date_to=date_to,total_income=totals['income'],total_expense=totals['expense'],balance=totals['income']-totals['expense'],by_category=by_category,by_day=[dict(date=d,kind=k,amount=v) for (d,k),v in sorted(days.items())],by_member=sorted(by_member,key=lambda r:r['full_name']))

@router.get('/calendar')
def calendar(month:str=Query(pattern=r'^\d{4}-\d{2}$'),group_id:int|None=None,db:Session=Depends(get_db),current_user:User=Depends(get_current_user)):
    from calendar import monthrange
    try:
        year,m=map(int,month.split('-')); start=date(year,m,1); end=date(year,m,monthrange(year,m)[1])
    except ValueError: raise HTTPException(400,'Tháng không hợp lệ')
    days={}
    for r in scoped_transactions(db,current_user,start,end,group_id):
        row=days.setdefault(r.transaction_date.isoformat(),{'income':0.,'expense':0.}); row[r.kind]+=r.amount
    for row in days.values(): row['balance']=row['income']-row['expense']
    return {'month':month,'days':days}

@router.get('/logs')
def logs(group_id:int|None=None,limit:int=Query(default=100,ge=1,le=500),db:Session=Depends(get_db),current_user:User=Depends(get_current_user)):
    if group_id is not None:
        require_member(db,group_id,current_user.id); rows=db.find(AuditLog,group_id=group_id)
    else: rows=db.find(AuditLog,actor_id=current_user.id)
    return [dict(id=r.id,actor_name=r.actor.full_name,action=r.action,entity_type=r.entity_type,entity_id=r.entity_id,detail=r.detail,created_at=r.created_at,group_id=r.group_id) for r in sorted(rows,key=lambda r:r.created_at,reverse=True)[:limit]]
