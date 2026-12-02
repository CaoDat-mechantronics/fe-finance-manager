from datetime import date, timedelta
from fastapi.testclient import TestClient
from app.main import app
TODAY = date.today()
YESTERDAY = (TODAY - timedelta(days=1)).isoformat()
def register(client: TestClient, email: str, name: str) -> dict:
    response = client.post("/api/auth/register", json={"email": email, "full_name": name, "password": "Secure@123"})
    assert response.status_code == 201, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}
def category(client, headers, kind):
    return next(c["id"] for c in client.get("/api/finance/categories", headers=headers).json() if c["kind"] == kind)
def add_tx(client, headers, kind, amount, group_id=None, day=None):
    response = client.post("/api/finance/transactions", headers=headers, json={
        "title": kind, "kind": kind, "amount": amount, "transaction_date": day or TODAY.isoformat(),
        "category_id": category(client, headers, kind), "group_id": group_id,
    })
    assert response.status_code == 201, response.text
def test_version():
    with TestClient(app) as client:
        assert client.get("/").json()["version"] == "1.0.6"
def test_personal_cash_follows_snapshot_expense_and_saving_settlement():
    with TestClient(app) as client:
        me = register(client, "v105_personal@example.com", "Cá Nhân")
        saved = client.post("/api/cash/snapshots", headers=me, json={"snapshot_date": YESTERDAY, "entries": [{"amount": 10_000_000}]})
        assert saved.status_code == 201, saved.text
        add_tx(client, me, "expense", 500_000)
        add_tx(client, me, "income", 2_000_000)
        add_tx(client, me, "expense", 999_999, day=YESTERDAY)  # trước/bằng ngày thống kê: không tính lại
        old_saving = client.post("/api/finance/savings", headers=me, json={"name": "Sổ cũ", "initial_amount": 3_000_000, "deposit_date": YESTERDAY}).json()
        new_saving = client.post("/api/finance/savings", headers=me, json={"name": "Sổ mới", "initial_amount": 1_000_000, "deposit_date": TODAY.isoformat()}).json()
        assert new_saving["manager_id"] is not None
        overview = client.get("/api/cash/overview", headers=me).json()
        row = overview["members"][0]
        assert row["snapshot_amount"] == 10_000_000
        assert row["current"] == 10_000_000 - 500_000 + 2_000_000 - 1_000_000
        closed = client.patch(f"/api/finance/savings/{old_saving['id']}/close", headers=me)
        assert closed.status_code == 200 and closed.json()["closed_date"] == TODAY.isoformat()
        assert client.patch(f"/api/finance/savings/{old_saving['id']}/close", headers=me).status_code == 400
        row = client.get("/api/cash/overview", headers=me).json()["members"][0]
        assert row["current"] == 10_000_000 - 500_000 + 2_000_000 - 1_000_000 + 3_000_000
        assert row["saving_active"] == 1_000_000
        history = client.get("/api/cash/snapshots", headers=me).json()
        assert len(history) == 1 and history[0]["amount"] == 10_000_000
def test_group_cash_savings_and_loans_per_member():
    with TestClient(app) as client:
        leader = register(client, "v105_leader@example.com", "Trưởng Nhóm")
        member = register(client, "v105_member@example.com", "Thành Viên")
        gid = client.post("/api/groups", headers=leader, json={"name": "Nhóm v1.0.5"}).json()["id"]
        member_id = client.post(f"/api/groups/{gid}/members", headers=leader, json={"email": "v105_member@example.com"}).json()["user_id"]
        leader_id = client.get("/api/auth/me", headers=leader).json()["id"]
        # Trưởng nhóm khai báo cho cả hai người
        response = client.post("/api/cash/snapshots", headers=leader, json={"snapshot_date": YESTERDAY, "group_id": gid, "entries": [
            {"user_id": leader_id, "amount": 5_000_000}, {"user_id": member_id, "amount": 2_000_000}]})
        assert response.status_code == 201, response.text
        # Thành viên thường không khai báo hộ người khác được, nhưng khai báo cho mình được
        assert client.post("/api/cash/snapshots", headers=member, json={"snapshot_date": YESTERDAY, "group_id": gid, "entries": [{"user_id": leader_id, "amount": 1}]}).status_code == 403
        add_tx(client, member, "expense", 300_000, group_id=gid)
        add_tx(client, member, "expense", 50_000)  # chi cá nhân: không ảnh hưởng tiền nhóm
        # Trưởng nhóm tạo sổ tiết kiệm nhóm giao cho thành viên quản lý
        saving = client.post("/api/finance/savings", headers=leader, json={"name": "Quỹ nhóm", "initial_amount": 1_000_000, "deposit_date": YESTERDAY, "group_id": gid, "manager_id": member_id})
        assert saving.status_code == 201, saving.text
        assert saving.json()["manager_id"] == member_id and saving.json()["manager_name"] == "Thành Viên"
        client.post("/api/finance/loans", headers=member, json={"kind": "debt", "counterparty": "Ngân hàng", "amount": 700_000, "start_date": TODAY.isoformat(), "group_id": gid})
        client.post("/api/finance/loans", headers=leader, json={"kind": "lent", "counterparty": "Bạn", "amount": 400_000, "start_date": TODAY.isoformat(), "group_id": gid})
        overview = client.get(f"/api/cash/overview?group_id={gid}", headers=member).json()
        rows = {row["user_id"]: row for row in overview["members"]}
        assert rows[leader_id]["current"] == 5_000_000
        assert rows[member_id]["current"] == 2_000_000 - 300_000
        assert rows[member_id]["saving_active"] == 1_000_000 and rows[member_id]["debt_active"] == 700_000
        assert rows[leader_id]["lent_active"] == 400_000
        assert overview["totals"]["current"] == 6_700_000
        # Thành viên tất toán sổ mình quản lý -> tiền của thành viên tăng
        assert client.patch(f"/api/finance/savings/{saving.json()['id']}/close", headers=member).status_code == 200
        rows = {r["user_id"]: r for r in client.get(f"/api/cash/overview?group_id={gid}", headers=leader).json()["members"]}
        assert rows[member_id]["current"] == 2_000_000 - 300_000 + 1_000_000
        # Tab tiết kiệm cá nhân của thành viên hiện sổ họ quản lý; của trưởng nhóm thì không
        assert any(s["name"] == "Quỹ nhóm" for s in client.get("/api/finance/savings", headers=member).json())
        assert not any(s["name"] == "Quỹ nhóm" for s in client.get("/api/finance/savings", headers=leader).json())
        # Tab vay nợ cá nhân hiển thị toàn bộ khoản của chính mình, kể cả khoản thuộc nhóm
        assert [l["counterparty"] for l in client.get("/api/finance/loans", headers=member).json()] == ["Ngân hàng"]
        # Người ngoài nhóm không xem được
        outsider = register(client, "v105_out@example.com", "Ngoài")
        assert client.get(f"/api/cash/overview?group_id={gid}", headers=outsider).status_code == 403
