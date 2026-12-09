"""Integration tests for the Event Ratings API."""
import uuid
from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_current_user
from app.api.v1.endpoints import invoices, ratings
from app.models.invoice import Invoice


@pytest.fixture
def client_as(make_app):
    def _make(user):
        app = make_app(ratings.router, invoices.router)
        app.dependency_overrides[get_current_user] = lambda: user
        return TestClient(app)

    return _make


@pytest.fixture
def anon_client(make_app):
    return TestClient(make_app(ratings.router))


def reserve_for(db, concert, user, seats=1):
    db.add(Invoice(concert_id=concert.id, user_id=user.id, seats=seats, created_at=date(2026, 1, 1)))
    concert.reserved_count += seats
    db.flush()


@pytest.mark.parametrize("score", [0, 0.5, 1, 1.5, 2, 2.5, 3, 3.5, 4, 4.5, 5])
def test_rate_accepts_all_half_step_values(client_as, db, make_user, make_concert, score):
    user = make_user()
    concert = make_concert()
    reserve_for(db, concert, user)

    res = client_as(user).put(f"/api/v1/concerts/{concert.id}/rating", json={"rating": score})

    assert res.status_code == 200
    body = res.json()
    assert body["average_rating"] == score
    assert body["rating_count"] == 1
    assert body["user_rating"] == score


@pytest.mark.parametrize("bad_score", [-0.5, 5.5, 2.3, 3.25, 10])
def test_rate_rejects_invalid_values(client_as, db, make_user, make_concert, bad_score):
    user = make_user()
    concert = make_concert()
    reserve_for(db, concert, user)

    res = client_as(user).put(f"/api/v1/concerts/{concert.id}/rating", json={"rating": bad_score})

    assert res.status_code == 422


def test_rate_requires_reservation(client_as, make_user, make_concert):
    user = make_user()
    concert = make_concert()

    res = client_as(user).put(f"/api/v1/concerts/{concert.id}/rating", json={"rating": 4.5})

    assert res.status_code == 403


def test_rate_requires_authentication(anon_client, make_concert):
    concert = make_concert()

    res = anon_client.put(f"/api/v1/concerts/{concert.id}/rating", json={"rating": 4.0})

    assert res.status_code == 401


def test_rate_computes_average_across_multiple_users_and_updates(client_as, db, make_user, make_concert):
    alice = make_user(username="alice_r")
    bob = make_user(username="bob_r")
    concert = make_concert()
    reserve_for(db, concert, alice)
    reserve_for(db, concert, bob)

    res1 = client_as(alice).put(f"/api/v1/concerts/{concert.id}/rating", json={"rating": 4.5})
    assert res1.status_code == 200
    assert res1.json()["average_rating"] == 4.5
    assert res1.json()["rating_count"] == 1

    res2 = client_as(bob).put(f"/api/v1/concerts/{concert.id}/rating", json={"rating": 2.5})
    assert res2.status_code == 200
    assert res2.json()["average_rating"] == 3.5
    assert res2.json()["rating_count"] == 2

    # Alice updates her rating from 4.5 to 5.0 -> average of (5.0, 2.5) = 3.75
    res3 = client_as(alice).put(f"/api/v1/concerts/{concert.id}/rating", json={"rating": 5.0})
    assert res3.status_code == 200
    assert res3.json()["average_rating"] == 3.75
    assert res3.json()["rating_count"] == 2

    # My Reservations includes the average, count, and Alice's own rating
    my_res = client_as(alice).get("/api/v1/users/me/reservations")
    assert my_res.status_code == 200
    item = my_res.json()[0]
    assert item["average_rating"] == 3.75
    assert item["rating_count"] == 2
    assert item["user_rating"] == 5.0


def test_get_rating_unknown_concert_is_404(anon_client):
    assert anon_client.get(f"/api/v1/concerts/{uuid.uuid4()}/rating").status_code == 404
