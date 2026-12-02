"""Create demo users and sample finance data. Run from backend/: python seed.py"""
from datetime import date, timedelta
from app.database import get_store
from app.models import Category, FinancialGoal, Group, GroupMember, Loan, Saving, Transaction, User
from app.security import hash_password
from app.routers.auth import DEFAULT_CATEGORIES
def seed(db):
    if db.first(User,email="demo@example.com"):
        print("Dữ liệu mẫu đã tồn tại. Email: demo@example.com / Mật khẩu: Demo@123")
        return
    demo = User(email="demo@example.com", full_name="Nguyễn An", password_hash=hash_password("Demo@123"))
    member = User(email="member@example.com", full_name="Trần Bình", password_hash=hash_password("Demo@123"))
    db.add_all([demo, member]); db.flush()
    demo_categories = []
    for name, kind, color, icon in DEFAULT_CATEGORIES:
        category = Category(name=name, kind=kind, color=color, icon=icon, owner_id=demo.id)
        demo_categories.append(category); db.add(category)
    db.flush()
    group = Group(name="Gia đình An Bình", description="Ngân sách chung của gia đình", join_code="FAMILY01", creator_id=demo.id)
    db.add(group); db.flush()
    db.add_all([GroupMember(group_id=group.id, user_id=demo.id, role="leader"), GroupMember(group_id=group.id, user_id=member.id, role="member")])
    today = date.today()
    income_cat = next(c for c in demo_categories if c.kind == "income")
    food_cat = next(c for c in demo_categories if c.name == "Ăn uống")
    home_cat = next(c for c in demo_categories if c.name == "Nhà ở")
    db.add_all([
        Transaction(title="Lương tháng", kind="income", amount=25000000, transaction_date=today.replace(day=1), owner_id=demo.id, category_id=income_cat.id),
        Transaction(title="Đi chợ cuối tuần", kind="expense", amount=1250000, transaction_date=today, owner_id=demo.id, category_id=food_cat.id),
        Transaction(title="Tiền điện nước", kind="expense", amount=980000, transaction_date=today - timedelta(days=2), owner_id=demo.id, category_id=home_cat.id, group_id=group.id),
        Saving(name="Quỹ dự phòng", initial_amount=30000000, current_amount=30000000, deposit_date=today - timedelta(days=60), maturity_date=today + timedelta(days=305), expected_interest_rate=4.8, owner_id=demo.id, manager_name=demo.full_name),
        Loan(kind="lent", counterparty="Minh", amount=5000000, start_date=today - timedelta(days=30), due_date=today + timedelta(days=60), interest_rate=0, owner_id=demo.id),
        FinancialGoal(name="Du lịch Đà Nẵng", target_amount=20000000, saved_amount=7500000, target_date=today + timedelta(days=180), owner_id=demo.id),
    ])
    db.commit()
    print("Đã tạo dữ liệu mẫu.")
    print("Demo: demo@example.com / Demo@123")
    print("Thành viên: member@example.com / Demo@123")
    db.finish()

if __name__ == "__main__":
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("--demo-only", action="store_true", required=True, help="Only use a separate demo Firebase project")
    parser.parse_args()
    get_store().run(seed)
