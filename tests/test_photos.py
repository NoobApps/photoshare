import io
from app.models.models import RoleEnum


def _upload_sample(client, headers, description="Sunset photo", tags="nature, sky"):
    files = {"file": ("test.jpg", io.BytesIO(b"fake-image-content"), "image/jpeg")}
    data = {"description": description, "tags": tags}
    return client.post("/api/photos/", headers=headers, files=files, data=data)


def test_upload_photo_and_tag_limit(client, create_user, auth_headers):
    user = create_user("shooter", "shooter@example.com")
    headers = auth_headers(user)

    ok = _upload_sample(client, headers, description="Carpathians", tags="mountains, Travel, mountains")
    assert ok.status_code == 201
    photo = ok.json()
    assert photo["owner_username"] == "shooter"
    assert sorted(t["name"] for t in photo["tags"]) == ["mountains", "travel"]

    too_many_tags = _upload_sample(client, headers, tags="t1, t2, t3, t4, t5, t6")
    assert too_many_tags.status_code == 400
    assert "Maximum 5 tags" in too_many_tags.json()["detail"]


def test_get_update_and_delete_photo_permissions(client, create_user, auth_headers):
    owner = create_user("owner", "owner@example.com")
    other = create_user("other", "other@example.com")
    admin = create_user("superadmin", "superadmin@example.com", role=RoleEnum.admin)

    created = _upload_sample(client, auth_headers(owner), description="Initial").json()
    photo_id = created["id"]
    slug = created["unique_slug"]

    # Public fetch by slug
    by_slug = client.get(f"/api/photos/{slug}")
    assert by_slug.status_code == 200
    assert by_slug.json()["id"] == photo_id

    # Other user cannot update or delete
    assert client.put(
        f"/api/photos/{photo_id}", headers=auth_headers(other), json={"description": "Hacked"}
    ).status_code == 403
    assert client.delete(f"/api/photos/{photo_id}", headers=auth_headers(other)).status_code == 403

    # Owner updates description
    upd = client.put(
        f"/api/photos/{photo_id}", headers=auth_headers(owner), json={"description": "Updated"}
    )
    assert upd.status_code == 200
    assert upd.json()["description"] == "Updated"

    # Admin can delete any photo
    del_res = client.delete(f"/api/photos/{photo_id}", headers=auth_headers(admin))
    assert del_res.status_code == 204
    assert client.get(f"/api/photos/{slug}").status_code == 404


def test_search_and_sort_photos_by_rating(client, create_user, auth_headers):
    author1 = create_user("author1", "a1@example.com")
    author2 = create_user("author2", "a2@example.com")
    rater = create_user("rater", "rater@example.com")
    mod = create_user("mod", "mod@example.com", role=RoleEnum.moderator)

    p1 = _upload_sample(client, auth_headers(author1), description="Low rated forest", tags="forest").json()
    p2 = _upload_sample(client, auth_headers(author2), description="High rated ocean", tags="ocean").json()
    p3 = _upload_sample(client, auth_headers(author1), description="Unrated desert", tags="desert").json()

    client.post(f"/api/ratings/photo/{p1['id']}", headers=auth_headers(rater), json={"score": 2})
    client.post(f"/api/ratings/photo/{p2['id']}", headers=auth_headers(rater), json={"score": 5})

    # Sort by rating descending
    sorted_desc = client.get("/api/photos/search?sort_by=rating&order=desc", headers=auth_headers(rater))
    assert sorted_desc.status_code == 200
    ids = [item["id"] for item in sorted_desc.json()]
    assert ids == [p2["id"], p1["id"], p3["id"]]

    # Filter by keyword & tag
    filtered = client.get("/api/photos/search?keyword=ocean&tag=ocean", headers=auth_headers(rater))
    assert len(filtered.json()) == 1
    assert filtered.json()[0]["id"] == p2["id"]

    # Username filter: forbidden for regular user, allowed for moderator
    assert client.get("/api/photos/search?username=author1", headers=auth_headers(rater)).status_code == 403
    mod_res = client.get("/api/photos/search?username=author1", headers=auth_headers(mod))
    assert mod_res.status_code == 200
    assert len(mod_res.json()) == 2


def test_transform_and_qr_endpoints(client, create_user, auth_headers):
    owner = create_user("creator", "creator@example.com")
    photo = _upload_sample(client, auth_headers(owner)).json()

    tr_res = client.post(
        f"/api/photos/{photo['id']}/transform",
        headers=auth_headers(owner),
        json={"preset": "grayscale"},
    )
    assert tr_res.status_code == 201
    tr_data = tr_res.json()
    slug = tr_data["slug"]
    assert "grayscale" in tr_data["transformed_url"]

    # QR PNG stream
    qr_res = client.get(f"/api/photos/transformed/{slug}/qr")
    assert qr_res.status_code == 200
    assert qr_res.headers["content-type"] == "image/png"

    # Redirect to transformed URL
    view_res = client.get(f"/api/photos/transformed/{slug}/view", follow_redirects=False)
    assert view_res.status_code in (302, 307)
    assert view_res.headers["location"] == tr_data["transformed_url"]