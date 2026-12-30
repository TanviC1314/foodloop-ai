"""Test setup.

Set TEST_DATABASE_URL to run against PostgreSQL (recommended, matches production).
Without it the suite uses in-memory SQLite. The target database is wiped by the tests.
"""

import os
from collections.abc import Callable, Iterator

os.environ.setdefault("JWT_SECRET", "test-only-secret-not-used-anywhere-else")
TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL", "sqlite://")
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["APP_TIMEZONE"] = "UTC"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, event, update  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.core.database import get_db  # noqa: E402
from app.core.throttle import limiter  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Base  # noqa: E402
from app.models.charity import Charity, VerificationStatus  # noqa: E402
from app.services import auth_service  # noqa: E402

Headers = dict[str, str]


@pytest.fixture(scope="session")
def engine():
    if TEST_DATABASE_URL.startswith("sqlite"):
        engine = create_engine(
            TEST_DATABASE_URL, connect_args={"check_same_thread": False}, poolclass=StaticPool
        )
        event.listen(engine, "connect", lambda c, _: c.execute("PRAGMA foreign_keys=ON"))
    else:
        engine = create_engine(TEST_DATABASE_URL)
    yield engine
    engine.dispose()


@pytest.fixture
def client(engine) -> Iterator[TestClient]:
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def override_db():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_db
    limiter.reset()
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def register(client: TestClient) -> Callable[..., Headers]:
    """Create an account and return its Authorization header."""

    def _register(email: str = "owner@example.com", role: str = "owner") -> Headers:
        response = client.post(
            "/api/v1/auth/register",
            json={
                "email": email,
                "password": "test-password-1",
                "full_name": "Test User",
                "role": role,
            },
        )
        assert response.status_code == 201, response.text
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    return _register


@pytest.fixture
def owner_with_business(client: TestClient, register) -> Callable[..., Headers]:
    def _create(email: str = "owner@example.com") -> Headers:
        headers = register(email)
        response = client.post(
            "/api/v1/businesses",
            headers=headers,
            json={
                "name": "Corner Bakery",
                "business_type": "bakery",
                "address": "1 High Street",
                "city": "Pune",
            },
        )
        assert response.status_code == 201, response.text
        return headers

    return _create


def _database(client: TestClient):
    """A session on the database the application under test is using."""
    generator = app.dependency_overrides[get_db]()
    return next(generator), generator


def approve_charity(client: TestClient, headers: Headers) -> None:
    """Mark a charity verified directly, so other tests need not go through an admin."""
    charity_id = client.get("/api/v1/charities/me", headers=headers).json()["id"]
    db, generator = _database(client)
    try:
        db.execute(
            update(Charity)
            .where(Charity.id == charity_id)
            .values(verification_status=VerificationStatus.VERIFIED)
        )
        db.commit()
    finally:
        generator.close()


def make_admin(client: TestClient, email: str = "admin@example.com") -> Headers:
    """Administrators cannot register through the API, so this uses the service directly."""
    db, generator = _database(client)
    try:
        auth_service.create_admin(db, email, "test-password-1", "Test Admin")
    finally:
        generator.close()
    response = client.post(
        "/api/v1/auth/login", json={"email": email, "password": "test-password-1"}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture
def admin(client: TestClient) -> Headers:
    return make_admin(client)
