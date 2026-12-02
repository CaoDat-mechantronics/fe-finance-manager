from fastapi.testclient import TestClient
from app.main import app
def register(client: TestClient) -> dict:
    response = client.post(
        "/api/auth/register",
        json={"email": "v103@example.com", "full_name": "V1.0.3 User", "password": "Secure@123"},
    )
    assert response.status_code == 201
    return {"Authorization": f"Bearer {response.json()['access_token']}"}
def test_saving_goal_and_calendar_regressions():
    with TestClient(app) as client:
        headers = register(client)
        saving = client.post(
            "/api/finance/savings",
            headers=headers,
            json={
                "name": "Quỹ kiểm thử",
                "initial_amount": 100_000,
                "deposit_date": "2026-12-01",
                "maturity_date": "2027-01-01",
                "expected_interest_rate": 4.5,
                "manager_name": "Người quản lý",
            },
        )
        assert saving.status_code == 201, saving.text
        assert saving.json()["current_amount"] == 100_000
        assert saving.json()["manager_name"] == "Người quản lý"
        default_manager = client.post(
            "/api/finance/savings",
            headers=headers,
            json={"name": "Quỹ mặc định", "initial_amount": 10_500, "deposit_date": "2026-12-01"},
        )
        assert default_manager.status_code == 201, default_manager.text
        assert default_manager.json()["manager_name"] == "V1.0.3 User"
        goal = client.post(
            "/api/goals",
            headers=headers,
            json={"name": "Mục tiêu kiểm thử", "target_amount": 100_000, "saved_amount": 10_500},
        )
        assert goal.status_code == 201, goal.text
        assert goal.json()["target_amount"] == 100_000
        assert goal.json()["saved_amount"] == 10_500
        calendar = client.get("/api/reports/calendar?month=2026-12", headers=headers)
        assert calendar.status_code == 200, calendar.text
        assert calendar.json() == {"month": "2026-12", "days": {}}
