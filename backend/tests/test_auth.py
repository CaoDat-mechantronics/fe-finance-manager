from fastapi.testclient import TestClient
from app.main import app
def test_register_login_and_me():
    with TestClient(app) as client:
        email = "test_user@example.com"
        registered = client.post("/api/auth/register", json={"email": email, "full_name": "Test User", "password": "Test@12345"})
        assert registered.status_code == 201
        response = client.post("/api/auth/login", json={"email": email, "password": "Test@12345"})
        assert response.status_code == 200
        token = response.json()["access_token"]
        me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert me.status_code == 200
        assert me.json()["email"] == email
