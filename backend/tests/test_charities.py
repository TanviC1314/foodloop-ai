import pytest

PROFILE = {
    "name": "City Food Bank",
    "address": "2 Station Road",
    "city": "Leeds",
    "registration_number": "1234567",
    "accepted_categories": ["bakery", "dairy"],
    "has_refrigeration": True,
    "collect_from": "09:00",
    "collect_until": "17:30",
    "max_collections_per_day": 3,
}


@pytest.fixture
def charity(register):
    return register("help@example.org", role="charity")


def test_charity_registers_one_profile_and_updates_it(client, charity):
    assert client.get("/api/v1/charities/me", headers=charity).status_code == 404

    created = client.post("/api/v1/charities", headers=charity, json=PROFILE)
    assert created.status_code == 201, created.text
    assert created.json()["accepted_categories"] == ["bakery", "dairy"]
    assert client.post("/api/v1/charities", headers=charity, json=PROFILE).status_code == 409

    changed = {**PROFILE, "accepted_categories": ["produce", "bakery", "bakery"]}
    updated = client.put("/api/v1/charities/me", headers=charity, json=changed)

    assert updated.status_code == 200, updated.text
    assert client.get("/api/v1/charities/me", headers=charity).json()["accepted_categories"] == [
        "bakery",
        "produce",
    ]


@pytest.mark.parametrize(
    "overrides",
    [
        {"accepted_categories": []},
        {"accepted_categories": ["fireworks"]},
        {"collect_until": "09:00"},
        {"collect_from": "09:00+01:00"},
        {"max_collections_per_day": 0},
        {"latitude": 91},
    ],
)
def test_invalid_profiles_are_rejected(client, charity, overrides):
    response = client.post("/api/v1/charities", headers=charity, json={**PROFILE, **overrides})
    assert response.status_code == 422


def test_only_charity_accounts_have_charity_profiles(client, register):
    owner = register()
    assert client.post("/api/v1/charities", headers=owner, json=PROFILE).status_code == 403
    assert client.get("/api/v1/charities/me").status_code == 401
