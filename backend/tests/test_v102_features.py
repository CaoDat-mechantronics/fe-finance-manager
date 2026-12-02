from datetime import date
from fastapi.testclient import TestClient
from app.main import app
def register(client: TestClient, email: str = "v102@example.com") -> dict:
    response = client.post(
        "/api/auth/register",
        json={"email": email, "full_name": "V1.0.2 User", "password": "Secure@123"},
    )
    assert response.status_code == 201
    return {"Authorization": f"Bearer {response.json()['access_token']}"}
def test_calendar_exact_daily_net_category_delete_and_group_create():
    with TestClient(app) as client:
        headers = register(client)
        categories = client.get("/api/finance/categories", headers=headers).json()
        income = next(row for row in categories if row["kind"] == "income")
        expense = next(row for row in categories if row["kind"] == "expense")
        transaction_date = date.today().replace(day=1).isoformat()
        for title, kind, amount, category_id in (
            ("Thu nhập", "income", 2_000_000, income["id"]),
            ("Chi tiêu", "expense", 10_500, expense["id"]),
        ):
            response = client.post(
                "/api/finance/transactions",
                headers=headers,
                json={
                    "title": title,
                    "kind": kind,
                    "amount": amount,
                    "transaction_date": transaction_date,
                    "category_id": category_id,
                },
            )
            assert response.status_code == 201
        month = transaction_date[:7]
        calendar = client.get(f"/api/reports/calendar?month={month}", headers=headers)
        assert calendar.status_code == 200
        assert calendar.json()["days"][transaction_date] == {
            "income": 2_000_000.0,
            "expense": 10_500.0,
            "balance": 1_989_500.0,
        }
        in_use = client.delete(f"/api/finance/categories/{expense['id']}", headers=headers)
        assert in_use.status_code == 409
        created_category = client.post(
            "/api/finance/categories",
            headers=headers,
            json={"name": "Có thể xóa", "kind": "expense", "color": "#123456", "icon": "×"},
        )
        assert created_category.status_code == 201
        category_id = created_category.json()["id"]
        assert client.delete(f"/api/finance/categories/{category_id}", headers=headers).status_code == 204
        assert category_id not in {row["id"] for row in client.get("/api/finance/categories", headers=headers).json()}
        group = client.post(
            "/api/groups",
            headers=headers,
            json={"name": "Gia đình v1.0.2", "description": "Kiểm thử tạo nhóm"},
        )
        assert group.status_code == 201
        assert group.json()["role"] == "leader"
        assert group.json()["member_count"] == 1
def test_cors_accepts_configured_frontend_origin():
    with TestClient(app) as client:
        response = client.options(
            "/api/auth/login",
            headers={
                "Origin": "http://127.0.0.1:45678",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type,authorization",
            },
        )
        assert response.status_code == 200
        assert response.headers["access-control-allow-origin"] == "http://127.0.0.1:45678"
