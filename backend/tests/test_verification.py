"""Who may receive donations: registration, an administrator's decision and its effects.

The clock is frozen at noon UTC.
"""

import subprocess
import sys
from datetime import UTC, datetime, time, timedelta

import pytest

from app import cli
from app.core import clock
from tests.conftest import Headers, approve_charity, make_admin

TODAY = clock.today()
NOON = datetime.combine(TODAY, time(12), tzinfo=UTC)
PROFILE = {
    "name": "City Food Bank",
    "registration_number": "1234567",
    "address": "2 Station Road",
    "city": "Pune",
    "accepted_categories": ["bakery"],
    "collect_from": "09:00",
    "collect_until": "23:00",
    "max_collections_per_day": 3,
}


@pytest.fixture(autouse=True)
def frozen_clock(monkeypatch):
    monkeypatch.setattr(clock, "now", lambda: NOON)


@pytest.fixture
def owner(owner_with_business):
    return owner_with_business()


@pytest.fixture
def make_charity(client, register):
    """A registered charity that has not been verified."""

    def _make(name="City Food Bank", **changes) -> Headers:
        headers = register(f"{name.lower().replace(' ', '')}@example.org", role="charity")
        response = client.post(
            "/api/v1/charities", headers=headers, json={**PROFILE, "name": name, **changes}
        )
        assert response.status_code == 201, response.text
        return headers

    return _make


@pytest.fixture
def charity(make_charity) -> Headers:
    return make_charity()


@pytest.fixture
def listing(client, owner) -> int:
    product = client.post(
        "/api/v1/products",
        headers=owner,
        json={"name": "Loaf", "category": "bakery", "unit": "unit", "unit_price": "3"},
    ).json()
    batch = client.post(
        "/api/v1/inventory",
        headers=owner,
        json={
            "product_id": product["id"],
            "quantity": "20",
            "expiry_date": str(TODAY + timedelta(days=2)),
        },
    ).json()
    response = client.post(
        "/api/v1/donations",
        headers=owner,
        json={
            "batch_id": batch["id"],
            "quantity": "5",
            "pickup_from": NOON.isoformat(),
            "pickup_until": (NOON + timedelta(hours=8)).isoformat(),
            "food_safety_confirmed": True,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def mine(client, headers) -> dict:
    return client.get("/api/v1/charities/me", headers=headers).json()


def cases(client, admin, status=None) -> list[dict]:
    query = f"?status={status}" if status else ""
    response = client.get(f"/api/v1/admin/charities{query}", headers=admin)
    assert response.status_code == 200, response.text
    return response.json()


def verify(client, admin, charity):
    return client.post(
        f"/api/v1/admin/charities/{mine(client, charity)['id']}/verify", headers=admin
    )


def reject(client, admin, charity, reason="Not on the register"):
    return client.post(
        f"/api/v1/admin/charities/{mine(client, charity)['id']}/reject",
        headers=admin,
        json={"reason": reason},
    )


def messages(client, headers) -> list[dict]:
    return client.get("/api/v1/notifications", headers=headers).json()["notifications"]


def test_a_new_charity_waits_for_verification(client, charity):
    profile = mine(client, charity)

    assert (profile["verification_status"], profile["verification_note"]) == ("pending", None)
    assert profile["registration_number"] == "1234567"


@pytest.mark.parametrize("number", [None, "", "  ", "ab", "x" * 41])
def test_a_registration_number_is_required(client, register, number):
    headers = register("help@example.org", role="charity")
    body = {key: value for key, value in PROFILE.items() if key != "registration_number"}
    if number is not None:
        body["registration_number"] = number

    assert client.post("/api/v1/charities", headers=headers, json=body).status_code == 422


def test_until_verified_a_charity_is_offered_and_told_nothing(
    client, owner, charity, listing, admin
):
    available = client.get("/api/v1/donations/available", headers=charity)
    assert available.status_code == 403
    assert "not been verified" in available.json()["detail"]
    accepted = client.post(f"/api/v1/donations/{listing}/accept", headers=charity)
    assert accepted.status_code == 403
    assert messages(client, charity) == []
    matches = client.get(f"/api/v1/donations/{listing}/matches", headers=owner).json()
    assert matches["matches"] == []
    # An unverified charity is not counted among those left out for a reason of fit.
    assert matches["not_matched"] == {}


def test_verifying_opens_donations_and_tells_the_charity(client, owner, charity, listing, admin):
    done = verify(client, admin, charity)

    assert done.status_code == 200, done.text
    assert done.json()["status"] == "verified"
    [message] = messages(client, charity)
    assert message["type"] == "charity_verified"
    assert message["listing_id"] is None
    assert message["still_available"] is None
    [offer] = client.get("/api/v1/donations/available", headers=charity).json()["listings"]
    assert offer["id"] == listing
    assert client.post(f"/api/v1/donations/{listing}/accept", headers=charity).status_code == 201


def test_a_newly_verified_charity_is_offered_later_listings(client, charity, admin, owner):
    verify(client, admin, charity)
    listing_id = TestListing.make(client, owner)

    assert [m["listing_id"] for m in messages(client, charity) if m["type"] == "new_match"] == [
        listing_id
    ]


class TestListing:
    @staticmethod
    def make(client, owner) -> int:
        product = client.post(
            "/api/v1/products",
            headers=owner,
            json={"name": "Bun", "category": "bakery", "unit": "unit", "unit_price": "1"},
        ).json()
        batch = client.post(
            "/api/v1/inventory",
            headers=owner,
            json={
                "product_id": product["id"],
                "quantity": "9",
                "expiry_date": str(TODAY + timedelta(days=2)),
            },
        ).json()
        return client.post(
            "/api/v1/donations",
            headers=owner,
            json={
                "batch_id": batch["id"],
                "quantity": "2",
                "pickup_from": NOON.isoformat(),
                "pickup_until": (NOON + timedelta(hours=8)).isoformat(),
                "food_safety_confirmed": True,
            },
        ).json()["id"]


def test_rejecting_needs_a_reason_and_the_charity_is_told_it(client, charity, admin):
    charity_id = mine(client, charity)["id"]
    url = f"/api/v1/admin/charities/{charity_id}/reject"
    assert client.post(url, headers=admin, json={}).status_code == 422
    assert client.post(url, headers=admin, json={"reason": "  "}).status_code == 422

    rejected = reject(client, admin, charity, "Not on the register")

    assert rejected.status_code == 200, rejected.text
    profile = mine(client, charity)
    assert (profile["verification_status"], profile["verification_note"]) == (
        "rejected",
        "Not on the register",
    )
    [message] = messages(client, charity)
    assert message["type"] == "charity_rejected"
    assert "Not on the register." in message["body"]
    assert client.get("/api/v1/donations/available", headers=charity).status_code == 403


def test_a_decision_cannot_be_repeated(client, charity, admin):
    assert verify(client, admin, charity).status_code == 200
    assert verify(client, admin, charity).status_code == 409
    assert reject(client, admin, charity).status_code == 200
    assert reject(client, admin, charity).status_code == 409
    assert verify(client, admin, charity).status_code == 200  # a mistake can be undone


def test_a_charity_with_no_registration_number_cannot_be_verified(client, charity, admin, engine):
    with engine.begin() as connection:
        connection.exec_driver_sql("UPDATE charities SET registration_number = NULL")

    refused = verify(client, admin, charity)

    assert refused.status_code == 422
    assert "no registration number" in refused.json()["detail"]


def test_withdrawing_verification_keeps_donations_already_held(client, owner, listing, admin):
    held = make_charity_verified(client, "Held")
    assert client.post(f"/api/v1/donations/{listing}/accept", headers=held).status_code == 201

    [case] = [c for c in cases(client, admin) if c["name"] == "Held"]
    assert case["holding"] == 1
    assert reject(client, admin, held, "Registration lapsed").status_code == 200

    # It cannot take anything new, but it can still honour or give up what it holds.
    assert client.get("/api/v1/donations/available", headers=held).status_code == 403
    booking = {"scheduled_at": NOON.isoformat(), "collector_name": "Sam"}
    assert (
        client.post(f"/api/v1/claims/{listing}/schedule", headers=held, json=booking).status_code
        == 200
    )
    assert (
        client.post(f"/api/v1/claims/{listing}/withdraw", headers=held, json={}).status_code == 200
    )
    # ...and once it gives the food up, it is not offered to the charity again.
    assert messages(client, held)[0]["type"] == "charity_rejected"
    available = client.get("/api/v1/donations/available", headers=held)
    assert available.status_code == 403


def make_charity_verified(client, name) -> Headers:
    headers = _register(client, name)
    approve_charity(client, headers)
    return headers


def _register(client, name) -> Headers:
    email = f"{name.lower()}@example.org"
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "test-password-1", "full_name": name, "role": "charity"},
    )
    headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
    created = client.post("/api/v1/charities", headers=headers, json={**PROFILE, "name": name})
    assert created.status_code == 201, created.text
    return headers


def test_changing_the_name_or_number_means_being_checked_again(client, charity, admin):
    verify(client, admin, charity)
    profile = {
        k: v for k, v in mine(client, charity).items() if k in PROFILE or k == "max_travel_km"
    }

    harmless = {
        **profile,
        "city": "Leeds",
        "max_collections_per_day": 9,
        "name": "  city FOOD bank ",
    }
    assert client.put("/api/v1/charities/me", headers=charity, json=harmless).status_code == 200
    assert mine(client, charity)["verification_status"] == "verified"

    renamed = {**profile, "name": "Red Cross"}
    assert client.put("/api/v1/charities/me", headers=charity, json=renamed).status_code == 200
    assert mine(client, charity)["verification_status"] == "pending"
    assert client.get("/api/v1/donations/available", headers=charity).status_code == 403

    reject(client, admin, charity, "Name does not match the register")
    corrected = {**profile, "registration_number": "7654321"}
    assert client.put("/api/v1/charities/me", headers=charity, json=corrected).status_code == 200
    resubmitted = mine(client, charity)
    assert (resubmitted["verification_status"], resubmitted["verification_note"]) == (
        "pending",
        None,
    )

    actions = [
        entry["action"] for entry in client.get("/api/v1/admin/audit-log", headers=admin).json()
    ]
    assert actions == [
        "charity_resubmitted",
        "charity_rejected",
        "charity_resubmitted",
        "charity_verified",
    ]


def test_editing_a_pending_profile_is_not_logged_as_a_resubmission(client, charity, admin):
    profile = {
        k: v for k, v in mine(client, charity).items() if k in PROFILE or k == "max_travel_km"
    }
    client.put("/api/v1/charities/me", headers=charity, json={**profile, "name": "Another"})

    assert client.get("/api/v1/admin/audit-log", headers=admin).json() == []


def test_the_list_filters_by_status_and_shows_what_an_administrator_needs(
    client, make_charity, admin
):
    first, second = make_charity("First"), make_charity("Second", registration_number=" 1234567")
    third = make_charity("Third", registration_number="999")
    verify(client, admin, third)
    reject(client, admin, second)

    assert [c["name"] for c in cases(client, admin)] == ["First", "Second", "Third"]
    assert [c["name"] for c in cases(client, admin, "pending")] == ["First"]
    assert [c["name"] for c in cases(client, admin, "verified")] == ["Third"]
    assert [c["name"] for c in cases(client, admin, "rejected")] == ["Second"]
    assert client.get("/api/v1/admin/charities?status=maybe", headers=admin).status_code == 422

    [one] = cases(client, admin, "pending")
    assert one["contact_email"] == "first@example.org"
    assert one["contact_name"] == "Test User"
    assert (one["same_number"], one["holding"], one["note"]) == (1, 0, None)
    assert cases(client, admin, "verified")[0]["same_number"] == 0
    assert mine(client, first)["verification_status"] == "pending"


def test_every_decision_is_recorded_with_who_made_it(client, charity, admin):
    other = make_admin(client, "second@example.com")
    verify(client, admin, charity)
    reject(client, other, charity, "Registration lapsed")

    [latest, earliest] = client.get("/api/v1/admin/audit-log", headers=admin).json()
    assert (earliest["actor_name"], earliest["action"]) == ("Test Admin", "charity_verified")
    assert latest["detail"] == (
        "Rejected City Food Bank, registration number 1234567. Reason: Registration lapsed"
    )
    assert (latest["target_type"], latest["target_id"]) == ("charity", mine(client, charity)["id"])


def test_only_administrators_decide(client, owner, charity, admin):
    url = f"/api/v1/admin/charities/{mine(client, charity)['id']}"
    for headers in (owner, charity):
        assert client.get("/api/v1/admin/charities", headers=headers).status_code == 403
        assert client.post(f"{url}/verify", headers=headers).status_code == 403
        assert (
            client.post(f"{url}/reject", headers=headers, json={"reason": "x"}).status_code == 403
        )
        assert client.get("/api/v1/admin/audit-log", headers=headers).status_code == 403
    assert client.get("/api/v1/admin/charities").status_code == 401
    assert client.post("/api/v1/admin/charities/999/verify", headers=admin).status_code == 404


def test_nobody_can_register_as_an_administrator_through_the_api(client):
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": "sneaky@example.com",
            "password": "test-password-1",
            "full_name": "Sneaky",
            "role": "admin",
        },
    )
    assert response.status_code == 422


def test_an_administrator_has_no_charity_or_shop_screens(client, admin):
    assert client.get("/api/v1/charities/me", headers=admin).status_code == 403
    assert client.get("/api/v1/businesses/me", headers=admin).status_code == 403
    assert client.get("/api/v1/donations/available", headers=admin).status_code == 403


def test_the_command_creates_an_administrator_who_can_sign_in(client, monkeypatch, engine):
    from sqlalchemy.orm import sessionmaker

    monkeypatch.setattr(cli, "get_session_factory", lambda: sessionmaker(bind=engine))
    message = cli.create_admin("Boss@Example.com", "The Boss", "a-long-password")

    assert message == "Administrator boss@example.com created."
    login = client.post(
        "/api/v1/auth/login", json={"email": "boss@example.com", "password": "a-long-password"}
    )
    assert login.json()["user"]["role"] == "admin"
    with pytest.raises(SystemExit, match="already exists"):
        cli.create_admin("boss@example.com", "Again", "a-long-password")


@pytest.mark.parametrize(
    ("email", "name", "password", "problem"),
    [
        ("not-an-email", "Boss", "a-long-password", "email"),
        ("boss@example.com", "Boss", "short", "password"),
        ("boss@example.com", "", "a-long-password", "full_name"),
    ],
)
def test_the_command_refuses_what_registration_would_refuse(
    monkeypatch, engine, email, name, password, problem
):
    from sqlalchemy.orm import sessionmaker

    monkeypatch.setattr(cli, "get_session_factory", lambda: sessionmaker(bind=engine))
    with pytest.raises(SystemExit, match=problem):
        cli.create_admin(email, name, password)


def test_the_command_reads_a_piped_password_and_never_prints_it(tmp_path):
    result = subprocess.run(
        [sys.executable, "-m", "app.cli", "create-admin", "bad", "Boss"],
        input="a-long-password\n",
        capture_output=True,
        text=True,
        timeout=60,
    )

    assert result.returncode != 0
    assert "a-long-password" not in result.stdout + result.stderr
