import io
from app.models.models import RoleEnum


def test_comments_crud_and_role_permissions(client, create_user, auth_headers):
    owner = create_user("photo_owner", "po@example.com")
    commenter = create_user("commenter", "c@example.com")
    other = create_user("stranger", "s@example.com")
    mod = create_user("moderator", "m@example.com", role=RoleEnum.moderator)

    photo = client.post(
        "/api/photos/",
        headers=auth_headers(owner),
        files={"file": ("p.jpg", io.BytesIO(b"123"), "image/jpeg")},
    ).json()
    photo_id = photo["id"]

    # Create comment
    created = client.post(
        f"/api/comments/photo/{photo_id}",
        headers=auth_headers(commenter),
        json={"text": "Great shot!"},
    )
    assert created.status_code == 201
    comment_id = created.json()["id"]

    # List comments
    listed = client.get(f"/api/comments/photo/{photo_id}")
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    # Stranger cannot edit
    assert client.put(
        f"/api/comments/{comment_id}",
        headers=auth_headers(other),
        json={"text": "Edited by stranger"},
    ).status_code == 403

    # Author edits own comment
    edited = client.put(
        f"/api/comments/{comment_id}",
        headers=auth_headers(commenter),
        json={"text": "Updated comment"},
    )
    assert edited.status_code == 200
    assert edited.json()["text"] == "Updated comment"

    # Regular user cannot delete comment
    assert client.delete(f"/api/comments/{comment_id}", headers=auth_headers(commenter)).status_code == 403

    # Moderator deletes comment
    assert client.delete(f"/api/comments/{comment_id}", headers=auth_headers(mod)).status_code == 204
    assert client.get(f"/api/comments/photo/{photo_id}").json() == []