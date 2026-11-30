import io
from app.models.models import RoleEnum


def test_ratings_lifecycle_and_moderation(client, create_user, auth_headers):
    owner = create_user("pic_owner", "pic@example.com")
    rater = create_user("pic_rater", "rater@example.com")
    mod = create_user("pic_mod", "mod@example.com", role=RoleEnum.moderator)

    photo = client.post(
        "/api/photos/",
        headers=auth_headers(owner),
        files={"file": ("p.jpg", io.BytesIO(b"123"), "image/jpeg")},
    ).json()
    photo_id = photo["id"]

    # Owner cannot rate own photo
    self_rate = client.post(
        f"/api/ratings/photo/{photo_id}",
        headers=auth_headers(owner),
        json={"score": 5},
    )
    assert self_rate.status_code == 400

    # Rater rates photo
    rated = client.post(
        f"/api/ratings/photo/{photo_id}",
        headers=auth_headers(rater),
        json={"score": 4},
    )
    assert rated.status_code == 201
    rating_id = rated.json()["id"]

    # Duplicate rating is rejected
    dup = client.post(
        f"/api/ratings/photo/{photo_id}",
        headers=auth_headers(rater),
        json={"score": 5},
    )
    assert dup.status_code == 409

    # Regular user cannot list all ratings, moderator can
    assert client.get(f"/api/ratings/photo/{photo_id}", headers=auth_headers(rater)).status_code == 403
    mod_list = client.get(f"/api/ratings/photo/{photo_id}", headers=auth_headers(mod))
    assert mod_list.status_code == 200
    assert len(mod_list.json()) == 1

    # Moderator deletes rating
    assert client.delete(f"/api/ratings/{rating_id}", headers=auth_headers(mod)).status_code == 204