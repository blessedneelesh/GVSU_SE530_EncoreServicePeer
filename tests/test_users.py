"""Integration tests for the profile API: HTTP -> FastAPI -> SQLAlchemy -> real Postgres."""
import uuid
from datetime import date, datetime

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_current_user
from app.api.v1.endpoints import users
from app.core.security import hash_password, verify_password
from app.models.comment import Comment
from app.models.concert import Concert
from app.models.invoice import Invoice
from app.models.user import User

# Exactly the fields each response may contain, so an accidental leak (like
# password_hash, or email on a public profile) fails the test.
PRIVATE_KEYS = {"id", "name", "username", "email", "bio", "joined_date"}
PUBLIC_KEYS = {"id", "name", "username", "bio", "joined_date"}


@pytest.fixture
def me(make_user):
    return make_user(name="Mario", bio="Rock fan")


@pytest.fixture
def client(make_app, me):
    """Client authenticated as `me` (auth is overridden; test_auth.py covers real tokens)."""
    app = make_app(users.router)
    app.dependency_overrides[get_current_user] = lambda: me
    return TestClient(app)


@pytest.fixture
def anon_client(make_app):
    return TestClient(make_app(users.router))


# ------------------------------------------------------------------ /users/me

def test_read_me_includes_email_but_not_password_hash(client, me):
    res = client.get("/api/v1/users/me")
    assert res.status_code == 200
    assert set(res.json()) == PRIVATE_KEYS
    assert res.json()["email"] == me.email


def test_me_routes_require_login(anon_client):
    assert anon_client.get("/api/v1/users/me").status_code == 401
    assert anon_client.patch("/api/v1/users/me", json={"bio": "x"}).status_code == 401
    assert anon_client.put(
        "/api/v1/users/me/password",
        json={"current_password": "OldPass123!", "new_password": "NewPass456!"},
    ).status_code == 401
    assert anon_client.delete("/api/v1/users/me").status_code == 401


def test_update_changes_only_the_fields_sent(client, me, db):
    res = client.patch("/api/v1/users/me", json={"bio": "  Jazz now  "})

    assert res.status_code == 200
    assert res.json()["bio"] == "Jazz now"  # trimmed
    assert res.json()["name"] == "Mario"  # untouched
    db.refresh(me)
    assert me.bio == "Jazz now"


def test_update_null_means_no_change(client, me):
    res = client.patch("/api/v1/users/me", json={"name": None})
    assert res.status_code == 200
    assert res.json()["name"] == "Mario"


def test_update_empty_bio_clears_it(client):
    assert client.patch("/api/v1/users/me", json={"bio": ""}).json()["bio"] == ""


@pytest.mark.parametrize("body", [
    {"is_active": False},
    {"password_hash": "x"},
])
def test_update_rejects_fields_that_are_not_editable(client, body):
    assert client.patch("/api/v1/users/me", json=body).status_code == 422


def test_update_name_username_and_email(client, me, db):
    res = client.patch(
        "/api/v1/users/me",
        json={
            "name": "  Luigi  ",
            "username": "luigi_99",
            "email": "LUIGI@Example.com",
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["name"] == "Luigi"
    assert body["username"] == "luigi_99"
    assert body["email"] == "luigi@example.com"
    db.refresh(me)
    assert me.name == "Luigi"
    assert me.username == "luigi_99"
    assert me.email == "luigi@example.com"


def test_update_rejects_duplicate_username_and_email(client, make_user):
    other = make_user(username="taken_user", email="taken@example.com")

    res_username = client.patch("/api/v1/users/me", json={"username": other.username})
    assert res_username.status_code == 409

    res_email = client.patch("/api/v1/users/me", json={"email": other.email})
    assert res_email.status_code == 409


def test_change_password_updates_hash(client, me, db):
    me.password_hash = hash_password("OldPass123!")
    db.commit()

    res = client.put(
        "/api/v1/users/me/password",
        json={"current_password": "OldPass123!", "new_password": "NewPass456!"},
    )
    assert res.status_code == 200
    db.refresh(me)
    assert verify_password("NewPass456!", me.password_hash) is True


def test_change_password_rejects_weak_new_password(client, me, db):
    me.password_hash = hash_password("OldPass123!")
    db.commit()

    res = client.put(
        "/api/v1/users/me/password",
        json={"current_password": "OldPass123!", "new_password": "NewPass456"},
    )
    assert res.status_code == 422


def test_change_password_rejects_wrong_current_password(client, me, db):
    me.password_hash = hash_password("OldPass123!")
    db.commit()

    res = client.put(
        "/api/v1/users/me/password",
        json={"current_password": "WrongPass1!", "new_password": "NewPass456!"},
    )
    assert res.status_code == 400


def test_delete_me_removes_user_and_owned_concerts(client, me, db, make_concert):
    owned_concert = make_concert(owner_id=me.id)
    other_concert = make_concert(capacity=50, reserved_count=3)
    db.add(Invoice(concert_id=other_concert.id, user_id=me.id, seats=3, created_at=date(2026, 1, 1)))
    db.flush()

    user_id = me.id
    concert_id = owned_concert.id

    res = client.delete("/api/v1/users/me")
    assert res.status_code == 204
    assert db.get(User, user_id) is None
    assert db.get(Concert, concert_id) is None
    db.refresh(other_concert)
    assert other_concert.reserved_count == 0


def test_user_activity_returns_comment_history(anon_client, db, me, make_concert):
    concert = make_concert(title="Activity Show")
    db.add(Comment(
        concert_id=concert.id,
        user_id=me.id,
        text="Can't wait!",
        created_at=datetime(2026, 10, 1, 18, 0),
    ))
    db.flush()

    res = anon_client.get(f"/api/v1/users/{me.id}/activity")
    assert res.status_code == 200
    body = res.json()
    assert len(body) == 1
    assert body[0]["username"] == me.username
    assert body[0]["comment_text"] == "Can't wait!"
    assert body[0]["concert_id"] == concert.id
    assert body[0]["concert_title"] == "Activity Show"


@pytest.mark.parametrize("body", [{"name": ""}, {"name": "x" * 101}, {"bio": "x" * 501}])
def test_update_enforces_lengths(client, body):
    assert client.patch("/api/v1/users/me", json=body).status_code == 422


# /users/{user_id}

def test_public_profile_hides_email(anon_client, make_user):
    other = make_user()
    res = anon_client.get(f"/api/v1/users/{other.id}")
    assert res.status_code == 200
    assert set(res.json()) == PUBLIC_KEYS


def test_unknown_user_is_404(anon_client):
    assert anon_client.get(f"/api/v1/users/{uuid.uuid4()}").status_code == 404


def test_deactivated_user_is_404(anon_client, make_user):
    gone = make_user(is_active=False)
    assert anon_client.get(f"/api/v1/users/{gone.id}").status_code == 404


def test_malformed_id_is_422(anon_client):
    assert anon_client.get("/api/v1/users/not-a-uuid").status_code == 422