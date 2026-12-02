from fastapi.testclient import TestClient
from app.main import app
def register(client: TestClient, email: str, name: str) -> dict:
    response = client.post("/api/auth/register", json={"email": email, "full_name": name, "password": "Secure@123"})
    assert response.status_code == 201, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}
def test_app_name_is_family_money():
    with TestClient(app) as client:
        body = client.get("/").json()
        assert body["name"] == "Family Money API"
def test_user_can_search_group_and_request_to_join():
    with TestClient(app) as client:
        leader = register(client, "v104_leader_a@example.com", "Leader A")
        user = register(client, "v104_user_a@example.com", "User A")
        group = client.post("/api/groups", headers=leader, json={"name": "Family Money Search"}).json()
        found = client.get("/api/groups/search?q=Money Search", headers=user)
        assert found.status_code == 200
        assert any(row["id"] == group["id"] and row["role"] is None for row in found.json())
        by_code = client.get(f"/api/groups/search?q={group['join_code']}", headers=user).json()
        assert [row["id"] for row in by_code] == [group["id"]]
        assert client.post(f"/api/groups/{group['id']}/join-requests", headers=user, json={}).status_code == 201
        requests = client.get(f"/api/groups/{group['id']}/join-requests", headers=leader).json()
        assert len(requests) == 1
        reviewed = client.patch(f"/api/groups/{group['id']}/join-requests/{requests[0]['id']}?action=approve", headers=leader)
        assert reviewed.status_code == 200
        assert any(row["id"] == group["id"] and row["role"] == "member" for row in client.get("/api/groups", headers=user).json())
def test_leader_adds_user_by_email():
    with TestClient(app) as client:
        leader = register(client, "v104_leader_b@example.com", "Leader B")
        user = register(client, "v104_user_b@example.com", "User B")
        outsider = register(client, "v104_outsider@example.com", "Outsider")
        group = client.post("/api/groups", headers=leader, json={"name": "Nhóm thêm trực tiếp"}).json()
        gid = group["id"]
        # Người dùng đã xin tham gia: trưởng nhóm thêm trực tiếp sẽ tự duyệt yêu cầu đang chờ
        assert client.post(f"/api/groups/{gid}/join-requests", headers=user, json={}).status_code == 201
        added = client.post(f"/api/groups/{gid}/members", headers=leader, json={"email": "V104_User_B@example.com "})
        assert added.status_code == 201, added.text
        assert added.json()["email"] == "v104_user_b@example.com"
        assert added.json()["role"] == "member"
        assert client.get(f"/api/groups/{gid}/join-requests", headers=leader).json() == []
        members = client.get(f"/api/groups/{gid}/members", headers=leader).json()
        assert {m["email"]: m["role"] for m in members} == {"v104_leader_b@example.com": "leader", "v104_user_b@example.com": "member"}
        assert any(row["id"] == gid for row in client.get("/api/groups", headers=user).json())
        duplicate = client.post(f"/api/groups/{gid}/members", headers=leader, json={"email": "v104_user_b@example.com"})
        assert duplicate.status_code == 409
        missing = client.post(f"/api/groups/{gid}/members", headers=leader, json={"email": "khong-ton-tai@example.com"})
        assert missing.status_code == 404
        # Thành viên thường và người ngoài nhóm không được thêm người
        assert client.post(f"/api/groups/{gid}/members", headers=user, json={"email": "v104_outsider@example.com"}).status_code == 403
        assert client.post(f"/api/groups/{gid}/members", headers=outsider, json={"email": "v104_outsider@example.com"}).status_code == 403
        logs = client.get(f"/api/reports/logs?group_id={gid}", headers=leader).json()
        assert any(log["action"] == "add_member" for log in logs)
