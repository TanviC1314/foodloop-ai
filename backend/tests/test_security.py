"""Password guessing is limited, and changing a password ends other sessions."""

import jwt
import pytest

from app.core import throttle
from app.core.config import get_settings
from app.core.errors import TooManyAttemptsError
from app.services import auth_service

EMAIL = "owner@example.com"
PASSWORD = "test-password-1"
NEW_PASSWORD = "another-password-2"


def login(client, password=PASSWORD, email=EMAIL):
    return client.post("/api/v1/auth/login", json={"email": email, "password": password})


def change(client, headers, current=PASSWORD, new=NEW_PASSWORD):
    return client.post(
        "/api/v1/auth/password",
        headers=headers,
        json={"current_password": current, "new_password": new},
    )


def bearer(response):
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_repeated_wrong_passwords_are_stopped_even_for_the_right_one(client, register):
    register()
    for _ in range(throttle.PER_ACCOUNT):
        assert login(client, "wrong-password").status_code == 401

    blocked = login(client)

    assert blocked.status_code == 429
    assert "Try again in" in blocked.json()["detail"]
    assert 0 < int(blocked.headers["Retry-After"]) <= throttle.WINDOW_SECONDS


def test_a_right_password_clears_the_earlier_mistakes(client, register):
    register()
    for _ in range(3):
        for _ in range(throttle.PER_ACCOUNT - 1):
            login(client, "wrong-password")
        assert login(client).status_code == 200


def test_unknown_and_known_emails_are_limited_alike(client, register):
    register()

    def answers(email):
        return [login(client, "wrong-password", email).status_code for _ in range(6)]

    assert answers(EMAIL) == answers("nobody@example.com") == [401] * 5 + [429]


class Clock:
    now = 0.0

    def __call__(self):
        return self.now


def test_the_limit_is_per_address_and_wears_off():
    clock = Clock()
    limiter = throttle.AttemptLimiter(clock)
    for _ in range(throttle.PER_ACCOUNT):
        limiter.start(EMAIL, "10.0.0.1")

    with pytest.raises(TooManyAttemptsError):
        limiter.start(EMAIL, "10.0.0.1")
    limiter.start(EMAIL, "10.0.0.2")  # the owner, elsewhere, is not locked out

    clock.now = throttle.WINDOW_SECONDS
    limiter.start(EMAIL, "10.0.0.1")


def test_one_address_cannot_work_through_many_accounts():
    limiter = throttle.AttemptLimiter(Clock())
    for number in range(throttle.PER_CLIENT):
        limiter.start(f"user{number}@example.com", "10.0.0.1")

    with pytest.raises(TooManyAttemptsError):
        limiter.start("fresh@example.com", "10.0.0.1")


def test_changing_the_password_ends_other_sessions(client, register):
    here = register()
    elsewhere = bearer(login(client))

    response = change(client, here)

    assert response.status_code == 200
    for old in (here, elsewhere):
        assert client.get("/api/v1/auth/me", headers=old).status_code == 401
    assert client.get("/api/v1/auth/me", headers=bearer(response)).status_code == 200
    assert login(client).status_code == 401
    assert login(client, NEW_PASSWORD).status_code == 200


@pytest.mark.parametrize(
    ("current", "new", "problem"),
    [
        ("wrong-password", NEW_PASSWORD, "not correct"),
        (PASSWORD, PASSWORD, "same as the current"),
        (PASSWORD, "short", None),
        (PASSWORD, "é" * 40, None),  # 80 bytes, more than bcrypt reads
    ],
)
def test_a_refused_change_keeps_the_session(client, register, current, new, problem):
    headers = register()

    response = change(client, headers, current, new)

    assert response.status_code == 422
    if problem:
        assert problem in response.json()["detail"]
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 200
    assert login(client).status_code == 200


def test_the_current_password_cannot_be_guessed_with_a_stolen_token(client, register):
    headers = register()
    for _ in range(throttle.PER_ACCOUNT):
        change(client, headers, "wrong-password")

    assert change(client, headers).status_code == 429


def test_a_password_changed_meanwhile_is_not_overwritten(client, register, monkeypatch):
    headers = register()
    real = auth_service.verify_password

    def changed_under_us(password, password_hash):
        correct = real(password, password_hash)
        monkeypatch.setattr(auth_service, "verify_password", real)
        assert change(client, headers, new="the-first-change").status_code == 200
        return correct

    monkeypatch.setattr(auth_service, "verify_password", changed_under_us)

    second = change(client, headers, new="the-second-change")

    assert second.status_code == 409
    assert login(client, "the-first-change").status_code == 200


def test_a_token_from_before_versions_still_works(client, register):
    headers = register()
    token = headers["Authorization"].split()[1]
    key = get_settings().jwt_secret
    payload = jwt.decode(token, key, algorithms=["HS256"])
    del payload["ver"]
    old = {"Authorization": f"Bearer {jwt.encode(payload, key, algorithm='HS256')}"}

    assert client.get("/api/v1/auth/me", headers=old).status_code == 200


def test_answers_are_not_to_be_cached(client, register):
    response = client.get("/api/v1/auth/me", headers=register())

    assert response.headers["Cache-Control"] == "no-store"
