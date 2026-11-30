from app.models.models import RoleEnum


def test_register_first_user_becomes_admin_and_second_user(client):
    res1 = client.post(
        "/api/auth/register",
        json={
            "username": "first_admin",
            "email": "admin@example.com",
            "full_name": "First Admin",
            "password": "password123",
        },
    )
    assert res1.status_code == 201
    data1 = res1.json()
    assert data1["username"] == "first_admin"
    assert data1["role"] == "admin"
    assert data1["photos_count"] == 0

    res2 = client.post(
        "/api/auth/register",
        json={
            "username": "regular_user",
            "email": "user@example.com",
            "password": "password123",
        },
    )
    assert res2.status_code == 201
    assert res2.json()["role"] == "user"


def test_register_duplicate_username_or_email(client, create_user):
    create_user("existing", "existing@example.com")

    dup_user = client.post(
        "/api/auth/register",
        json={"username": "existing", "email": "other@example.com", "password": "password123"},
    )
    assert dup_user.status_code == 409

    dup_email = client.post(
        "/api/auth/register",
        json={"username": "another", "email": "existing@example.com", "password": "password123"},
    )
    assert dup_email.status_code == 409


def test_login_success_and_invalid_credentials(client, create_user):
    create_user("alice", "alice@example.com", password="mypassword")

    ok = client.post("/api/auth/login", data={"username": "alice", "password": "mypassword"})
    assert ok.status_code == 200
    assert "access_token" in ok.json()
    assert ok.json()["token_type"] == "bearer"

    bad = client.post("/api/auth/login", data={"username": "alice", "password": "wrong"})
    assert bad.status_code == 401


def test_banned_user_cannot_login_or_access_api(client, create_user, auth_headers):
    banned = create_user("banned_guy", "banned@example.com", password="password123", is_active=False)

    login_res = client.post("/api/auth/login", data={"username": "banned_guy", "password": "password123"})
    assert login_res.status_code == 403
    assert "banned" in login_res.json()["detail"].lower()

    me_res = client.get("/api/users/me", headers=auth_headers(banned))
    assert me_res.status_code == 403


def test_logout_revokes_token(client, create_user):
    create_user("bob", "bob@example.com", password="password123", role=RoleEnum.user)
    login_res = client.post("/api/auth/login", data={"username": "bob", "password": "password123"})
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    assert client.get("/api/users/me", headers=headers).status_code == 200

    logout_res = client.post("/api/auth/logout", headers=headers)
    assert logout_res.status_code == 200

    after_logout = client.get("/api/users/me", headers=headers)
    assert after_logout.status_code == 401
    assert "revoked" in after_logout.json()["detail"].lower()