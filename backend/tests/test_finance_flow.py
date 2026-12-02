from datetime import date
from fastapi.testclient import TestClient
from app.main import app
def test_transaction_and_report_flow():
    with TestClient(app) as client:
        created = client.post("/api/auth/register", json={
            "email": "finance@example.com", "full_name": "Finance User", "password": "Finance@123"
        })
        token = created.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        categories = client.get("/api/finance/categories", headers=headers).json()
        expense_category = next(item for item in categories if item["kind"] == "expense")
        today = date.today().isoformat()
        transaction = client.post("/api/finance/transactions", headers=headers, json={
            "title": "Bữa trưa", "kind": "expense", "amount": 50000,
            "transaction_date": today, "category_id": expense_category["id"], "note": "Test"
        })
        assert transaction.status_code == 201
        report = client.get(f"/api/reports/summary?date_from={today}&date_to={today}", headers=headers)
        assert report.status_code == 200
        assert report.json()["total_expense"] == 50000
        deleted = client.delete(f"/api/finance/transactions/{transaction.json()['id']}", headers=headers)
        assert deleted.status_code == 204
