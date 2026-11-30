from app.models.models import RoleEnum


def test_read_and_update_own_profile(client, create_user, auth_headers):
    user = create_user("taras", "taras@example.com", full_name="Taras")
    headers = auth_headers(user)

    me = client.get("/api/users/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["email"] == "taras@example.com"

    updated = client.put(
        "/api/users/me",
        headers=headers,
        json={"full_name": "Taras Shevchenko", "bio": "Photographer"},
    )
    assert updated.status_code == 200
    body = updated.json()
    assert body["full_name"] == "Taras Shevchenko"
    assert body["bio"] == "Photographer"


def test_public_profile_by_username(client, create_user):
    create_user("public_artist", "artist@example.com", full_name="Artist Name")

    res = client.get("/api/users/public_artist")
    assert res.status_code == 200
    data = res.json()
    assert data["username"] == "public_artist"
    assert data["full_name"] == "Artist Name"
    assert "email" not in data

    missing = client.get("/api/users/non_existent_user")
    assert missing.status_code == 404


def test_admin_can_ban_and_unban_users_but_not_self(client, create_user, auth_headers):
    admin = create_user("admin1", "admin1@example.com", role=RoleEnum.admin)
    target = create_user("victim", "victim@example.com", role=RoleEnum.user)
    regular = create_user("regular", "regular@example.com", role=RoleEnum.user)

    # Regular user forbidden
    forbidden = client.patch("/api/users/victim/ban?is_active=false", headers=auth_headers(regular))
    assert forbidden.status_code == 403

    # Admin cannot ban self
    self_ban = client.patch("/api/users/admin1/ban?is_active=false", headers=auth_headers(admin))
    assert self_ban.status_code == 400

    # Admin bans target
    ban_res = client.patch("/api/users/victim/ban?is_active=false", headers=auth_headers(admin))
    assert ban_res.status_code == 200
    assert ban_res.json()["is_active"] is False

    # Admin unbans target
    unban_res = client.patch("/api/users/victim/ban?is_active=true", headers=auth_headers(admin))
    assert unban_res.status_code == 200
    assert unban_res.json()["is_active"] is True