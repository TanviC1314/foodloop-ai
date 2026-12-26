"""Accounts, businesses, records and reports, as an administrator uses them.

The clock only moves when a test says so.
"""

from datetime import UTC, datetime, time, timedelta
from decimal import Decimal

import pytest

from app.core import clock
from tests.conftest import approve_charity, make_admin

NOON = datetime.combine(clock.today(), time(12), tzinfo=UTC)


@pytest.fixture(autouse=True)
def move(monkeypatch):
    now = [NOON]
    monkeypatch.setattr(clock, "now", lambda: now[0])

    def forward(**delta) -> None:
        now[0] += timedelta(**delta)

    return forward


@pytest.fixture
def owner(owner_with_business):
    return owner_with_business()


def post(client, headers, path, expect=None, **body):
    response = client.post(f"/api/v1/{path}", headers=headers, json=body)
    if expect is None:
        assert response.status_code < 300, response.text
    else:
        assert response.status_code == expect, response.text
    return response.json()


def get(client, headers, path, expect=200):
    response = client.get(f"/api/v1/{path}", headers=headers)
    assert response.status_code == expect, response.text
    return response.json()


def make_charity(client, register, email="help@example.org", name="Food Bank", approve=True):
    headers = register(email, role="charity")
    post(
        client,
        headers,
        "charities",
        name=name,
        address="2 Road",
        city="Pune",
        registration_number="1234567",
        accepted_categories=["bakery"],
        collect_from="00:00",
        collect_until="23:59",
        max_collections_per_day=20,
    )
    if approve:
        approve_charity(client, headers)
    return headers


@pytest.fixture
def charity(client, register):
    return make_charity(client, register)


def stock(client, owner, name="Bread") -> int:
    product = post(
        client, owner, "products", name=name, category="bakery", unit="unit", unit_price="2"
    )
    return post(
        client,
        owner,
        "inventory",
        product_id=product["id"],
        quantity="10",
        expiry_date=str(clock.today() + timedelta(days=30)),
    )["id"]


def listing(client, owner, batch_id, quantity="3", hours=6) -> int:
    now = clock.now()
    return post(
        client,
        owner,
        "donations",
        batch_id=batch_id,
        quantity=quantity,
        pickup_from=now.isoformat(),
        pickup_until=(now + timedelta(hours=hours)).isoformat(),
        food_safety_confirmed=True,
    )["id"]


def accept(client, charity, listing_id):
    post(client, charity, f"donations/{listing_id}/accept")


def schedule(client, charity, listing_id):
    when = {"scheduled_at": clock.now().isoformat(), "collector_name": "Sam"}
    post(client, charity, f"claims/{listing_id}/schedule", **when)


def report(client, charity, listing_id, expect=201, reason="food_safety"):
    return post(
        client,
        charity,
        f"donations/{listing_id}/report",
        expect=expect,
        reason=reason,
        details="Smelled wrong",
    )


def account(client, admin, email) -> dict:
    [found] = get(client, admin, f"admin/users?q={email}")["items"]
    return found


def suspend(client, admin, email, expect=200):
    user_id = account(client, admin, email)["id"]
    return post(
        client, admin, f"admin/users/{user_id}/suspend", expect=expect, reason="Repeated complaints"
    )


def restore(client, admin, email, expect=200):
    user_id = account(client, admin, email)["id"]
    return post(client, admin, f"admin/users/{user_id}/restore", expect=expect)


def stock_left(client, owner) -> Decimal:
    return sum(Decimal(batch["quantity"]) for batch in get(client, owner, "inventory"))


def actions(client, admin) -> list[str]:
    return [entry["action"] for entry in get(client, admin, "admin/audit-log")]


def kinds(client, headers) -> list[str]:
    return [item["type"] for item in get(client, headers, "notifications")["notifications"]]


# --- access ----------------------------------------------------------------


@pytest.mark.parametrize(
    "path",
    ["admin/summary", "admin/users", "admin/businesses", "admin/donations", "admin/reports"],
)
def test_only_an_administrator_can_look(client, owner, charity, admin, path):
    get(client, admin, path)
    get(client, owner, path, expect=403)
    get(client, charity, path, expect=403)
    assert client.get(f"/api/v1/{path}").status_code == 401


@pytest.mark.parametrize(
    "path",
    [
        "admin/users/1/suspend",
        "admin/users/1/restore",
        "admin/donations/1/remove",
        "admin/reports/1/uphold",
        "admin/reports/1/dismiss",
    ],
)
def test_only_an_administrator_can_act(client, owner, charity, path):
    post(client, owner, path, expect=403, reason="x")
    post(client, charity, path, expect=403, reason="x")


# --- accounts --------------------------------------------------------------


def test_accounts_are_listed_and_searchable(client, owner, charity, admin):
    page = get(client, admin, "admin/users")

    assert page["total"] == 3
    rows = {row["email"]: row for row in page["items"]}
    assert rows["owner@example.com"]["organisation"] == "Corner Bakery"
    assert rows["help@example.org"]["organisation"] == "Food Bank"
    assert rows["admin@example.com"]["is_self"] is True
    assert "password_hash" not in rows["owner@example.com"]
    assert get(client, admin, "admin/users?role=charity")["total"] == 1
    assert get(client, admin, "admin/users?q=corner")["total"] == 1
    # A wildcard is searched for as a character, not obeyed.
    assert get(client, admin, "admin/users?q=%25")["total"] == 0


def test_accounts_are_paged(client, owner, charity, admin):
    first = get(client, admin, "admin/users?limit=2")
    rest = get(client, admin, "admin/users?limit=2&offset=2")

    assert (first["total"], len(first["items"]), len(rest["items"])) == (3, 2, 1)
    assert get(client, admin, "admin/users?limit=1000", expect=422)


def test_a_suspended_account_is_shut_out_at_once_and_can_be_restored(client, owner, admin):
    suspend(client, admin, "owner@example.com")

    get(client, owner, "businesses/me", expect=401)  # the token it already held
    login = {"email": "owner@example.com", "password": "test-password-1"}
    assert client.post("/api/v1/auth/login", json=login).status_code == 401
    assert account(client, admin, "owner@example.com")["active"] is False
    suspend(client, admin, "owner@example.com", expect=409)

    restore(client, admin, "owner@example.com")

    assert client.post("/api/v1/auth/login", json=login).status_code == 200
    restore(client, admin, "owner@example.com", expect=409)
    assert actions(client, admin) == ["user_restored", "user_suspended"]


def test_an_administrator_cannot_suspend_themselves(client, admin):
    suspend(client, admin, "admin@example.com", expect=422)


def test_an_administrator_can_suspend_another(client, admin):
    other = make_admin(client, "second@example.com")

    suspend(client, admin, "second@example.com")

    get(client, other, "admin/users", expect=401)


def test_suspending_needs_a_reason_and_a_real_account(client, owner, admin):
    user_id = account(client, admin, "owner@example.com")["id"]

    post(client, admin, f"admin/users/{user_id}/suspend", expect=422, reason="   ")
    post(client, admin, "admin/users/9999/suspend", expect=404, reason="x")


def test_suspending_a_shop_takes_down_its_unfinished_listings(client, owner, charity, admin):
    batch_id = stock(client, owner)
    finished = listing(client, owner, batch_id, "1")
    accept(client, charity, finished)
    schedule(client, charity, finished)
    post(client, charity, f"claims/{finished}/confirm-collection")
    waiting = listing(client, owner, batch_id, "2")
    held = listing(client, owner, batch_id, "3")
    accept(client, charity, held)

    suspend(client, admin, "owner@example.com")

    records = {row["id"]: row for row in get(client, admin, "admin/donations")["items"]}
    assert records[waiting]["status"] == "cancelled"
    assert records[held]["status"] == "cancelled"
    assert records[finished]["status"] == "collected"  # history is not rewritten
    assert get(client, charity, "donations/available")["listings"] == []
    claims = {claim["id"]: claim for claim in get(client, charity, "claims")}
    assert claims[held]["request_status"] == "cancelled"
    assert claims[held]["closing_note"] == "The shop's account has been suspended"
    assert claims[held]["address"] is None
    assert "donation_cancelled" in kinds(client, charity)

    restore(client, admin, "owner@example.com")

    # Stock came back, and restoring does not put the listings back up.
    assert stock_left(client, owner) == 9
    assert get(client, charity, "donations/available")["listings"] == []


def test_suspending_a_charity_frees_what_it_held(client, owner, charity, register, admin):
    other = make_charity(client, register, "second@example.org", "Second Helpings")
    batch_id = stock(client, owner)
    held = listing(client, owner, batch_id, "3")
    accept(client, charity, held)
    schedule(client, charity, held)

    suspend(client, admin, "help@example.org")

    [offered] = get(client, other, "donations/available")["listings"]
    assert offered["id"] == held
    [record] = get(client, admin, "admin/donations")["items"]
    assert (record["status"], record["charity_name"]) == ("available", None)
    assert record["history"][-1]["note"] == "Account suspended by an administrator"
    assert "claim_withdrawn" in kinds(client, owner)
    assert "new_match" in kinds(client, other)
    accept(client, other, held)


def test_a_freed_donation_whose_window_has_ended_returns_to_stock(
    client, owner, charity, admin, move
):
    held = listing(client, owner, stock(client, owner), "3", hours=1)
    accept(client, charity, held)
    move(hours=2)

    suspend(client, admin, "help@example.org")

    [record] = get(client, admin, "admin/donations")["items"]
    assert record["status"] == "expired"
    assert stock_left(client, owner) == 10


def test_the_shop_is_not_told_which_administrator_acted(client, owner, admin):
    listing_id = listing(client, owner, stock(client, owner))

    post(client, admin, f"admin/donations/{listing_id}/remove", reason="Not food")

    history = get(client, owner, f"donations/{listing_id}")["history"]
    assert history[-1]["changed_by"] == "FoodLoop administrator"


# --- businesses and records ------------------------------------------------


def test_businesses_are_listed_with_their_counts(
    client, owner, owner_with_business, charity, admin
):
    batch_id = stock(client, owner)
    first = listing(client, owner, batch_id, "1")
    listing(client, owner, batch_id, "1")
    accept(client, charity, first)
    schedule(client, charity, first)
    post(client, charity, f"claims/{first}/confirm-collection")
    report(client, charity, first)
    owner_with_business("other@example.com")

    page = get(client, admin, "admin/businesses")

    assert page["total"] == 2
    rows = {row["owner_email"]: row for row in page["items"]}
    mine = rows["owner@example.com"]
    assert (mine["listings"], mine["open_listings"], mine["collected"]) == (2, 1, 1)
    assert (mine["open_reports"], mine["active"]) == (1, True)
    assert rows["other@example.com"]["listings"] == 0
    assert get(client, admin, "admin/businesses?q=other@")["total"] == 1


def test_donation_records_show_the_history_and_can_be_filtered(client, owner, charity, admin):
    batch_id = stock(client, owner)
    held = listing(client, owner, batch_id, "1")
    listing(client, owner, batch_id, "2")
    accept(client, charity, held)

    page = get(client, admin, "admin/donations?status=accepted")

    assert page["total"] == 1
    [record] = page["items"]
    assert record["charity_name"] == "Food Bank"
    assert record["business_name"] == "Corner Bakery"
    assert [h["to_status"] for h in record["history"]] == ["available", "accepted"]
    assert record["history"][-1]["changed_by"] == "Food Bank"
    business_id = record["business_id"]
    assert get(client, admin, f"admin/donations?business_id={business_id}")["total"] == 2
    assert get(client, admin, "admin/donations?business_id=999")["total"] == 0
    get(client, admin, "admin/donations?status=nonsense", expect=422)


def test_an_administrator_can_remove_an_unfinished_listing(client, owner, charity, admin):
    listing_id = listing(client, owner, stock(client, owner))
    accept(client, charity, listing_id)

    record = post(client, admin, f"admin/donations/{listing_id}/remove", reason="Not food")

    assert (record["status"], record["removable"]) == ("cancelled", False)
    assert stock_left(client, owner) == 10
    assert "listing_removed" in kinds(client, owner)
    assert "donation_cancelled" in kinds(client, charity)
    assert actions(client, admin) == ["listing_removed"]
    post(client, admin, f"admin/donations/{listing_id}/remove", expect=409, reason="Again")
    post(client, admin, "admin/donations/999/remove", expect=404, reason="x")


def test_the_summary_counts_what_is_waiting(client, owner, charity, register, admin):
    make_charity(client, register, "new@example.org", "Newcomers", approve=False)
    report(client, charity, listing(client, owner, stock(client, owner)))

    assert get(client, admin, "admin/summary") == {"pending_charities": 1, "open_reports": 1}


# --- reports ---------------------------------------------------------------


def test_a_charity_reports_a_listing_once(client, owner, charity, admin):
    listing_id = listing(client, owner, stock(client, owner))
    assert get(client, charity, "donations/available")["listings"][0]["reported"] is False

    receipt = report(client, charity, listing_id)

    assert receipt["status"] == "open"
    assert get(client, charity, "donations/available")["listings"][0]["reported"] is True
    report(client, charity, listing_id, expect=409)
    [queued] = get(client, admin, "admin/reports?status=open")
    assert queued["charity_name"] == "Food Bank"
    assert queued["details"] == "Smelled wrong"
    assert queued["removable"] is True


def test_a_charity_can_report_what_it_accepted_even_after_it_ends(client, owner, charity):
    listing_id = listing(client, owner, stock(client, owner))
    accept(client, charity, listing_id)
    schedule(client, charity, listing_id)
    post(client, charity, f"claims/{listing_id}/confirm-collection")

    report(client, charity, listing_id)

    [claim] = get(client, charity, "claims")
    assert claim["reported"] is True


def test_a_charity_cannot_report_what_it_could_not_see(client, owner, charity, register):
    unverified = make_charity(client, register, "new@example.org", "Newcomers", approve=False)
    second = make_charity(client, register, "second@example.org", "Second Helpings")
    listing_id = listing(client, owner, stock(client, owner))

    report(client, unverified, listing_id, expect=404)
    accept(client, charity, listing_id)
    report(client, second, listing_id, expect=404)  # someone else has it
    report(client, charity, 999, expect=404)
    post(client, owner, f"donations/{listing_id}/report", expect=403, reason="other", details="x")
    post(client, charity, f"donations/{listing_id}/report", expect=422, reason="other", details=" ")


def test_upholding_a_report_removes_the_listing_and_closes_the_others(
    client, owner, charity, register, admin
):
    second = make_charity(client, register, "second@example.org", "Second Helpings")
    listing_id = listing(client, owner, stock(client, owner))
    first = report(client, charity, listing_id)
    report(client, second, listing_id)

    decided = post(client, admin, f"admin/reports/{first['id']}/uphold", reason="Confirmed")

    assert (decided["status"], decided["listing_status"]) == ("upheld", "cancelled")
    assert get(client, admin, "admin/reports?status=open") == []
    assert len(get(client, admin, "admin/reports?status=upheld")) == 2
    assert "report_decided" in kinds(client, charity)
    assert "report_decided" in kinds(client, second)
    assert "listing_removed" in kinds(client, owner)
    # The shop learns the decision, not who complained.
    assert "Food Bank" not in str(get(client, owner, "notifications"))
    assert actions(client, admin) == ["report_upheld"]
    post(client, admin, f"admin/reports/{first['id']}/uphold", expect=409, reason="Again")


def test_upholding_after_collection_leaves_the_record_alone(client, owner, charity, admin):
    listing_id = listing(client, owner, stock(client, owner))
    accept(client, charity, listing_id)
    schedule(client, charity, listing_id)
    post(client, charity, f"claims/{listing_id}/confirm-collection")
    filed = report(client, charity, listing_id)

    decided = post(client, admin, f"admin/reports/{filed['id']}/uphold", reason="Noted")

    assert (decided["status"], decided["listing_status"]) == ("upheld", "collected")
    assert "listing_removed" not in kinds(client, owner)


def test_dismissing_a_report_leaves_the_listing_up(client, owner, charity, admin):
    listing_id = listing(client, owner, stock(client, owner))
    filed = report(client, charity, listing_id)

    decided = post(client, admin, f"admin/reports/{filed['id']}/dismiss", reason="No problem found")

    assert (decided["status"], decided["listing_status"]) == ("dismissed", "available")
    assert decided["resolution_note"] == "No problem found"
    assert actions(client, admin) == ["report_dismissed"]
    post(client, admin, f"admin/reports/{filed['id']}/dismiss", expect=409, reason="Again")
    post(client, admin, "admin/reports/999/dismiss", expect=404, reason="x")


def test_removing_a_listing_directly_upholds_its_open_reports(client, owner, charity, admin):
    listing_id = listing(client, owner, stock(client, owner))
    report(client, charity, listing_id)

    post(client, admin, f"admin/donations/{listing_id}/remove", reason="Unsafe")

    [closed] = get(client, admin, "admin/reports")
    assert (closed["status"], closed["resolution_note"]) == ("upheld", "Unsafe")
