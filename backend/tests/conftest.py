"""
Shared test fixtures.

The suite runs against a real PostgreSQL database so that Alembic migrations,
Postgres enums and JSON columns are exercised exactly as in production.

* If ``TEST_DB_URL`` is set (CI), that database is used.
* Otherwise a throwaway ``postgres:16-alpine`` container is started with
  testcontainers (requires Docker).

The database URL must be in the environment *before* ``powerbeacon`` is
imported, because settings and the SQLAlchemy engine are created at import time.
"""

from __future__ import annotations

import datetime as dt
import os
from collections.abc import Callable, Generator, Iterator
from pathlib import Path

import pytest

_container = None

if not os.environ.get("TEST_DB_URL"):
    from testcontainers.postgres import PostgresContainer

    _container = PostgresContainer("postgres:16-alpine", driver="psycopg2")
    _container.start()
    os.environ["TEST_DB_URL"] = _container.get_connection_url()

os.environ["DB_URL"] = os.environ["TEST_DB_URL"]
os.environ["JWT_SECRET"] = "test-secret-key-with-enough-length-for-hs256"

# Imports below depend on the environment configured above.
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlmodel import Session

from alembic import command
from main import app
from powerbeacon.core.db import engine
from powerbeacon.core.security import create_access_token
from powerbeacon.core.seed import seed_database
from powerbeacon.crud import user_crud
from powerbeacon.models.agents import Agent, AgentStatus
from powerbeacon.models.clusters import Cluster
from powerbeacon.models.devices import Device, OSType
from powerbeacon.models.users import User, UserCreate, UserRole

BACKEND_DIR = Path(__file__).resolve().parents[1]
DEFAULT_PASSWORD = "correct-horse-battery"


def pytest_sessionfinish(session, exitstatus):
    if _container is not None:
        _container.stop()


@pytest.fixture(scope="session", autouse=True)
def _migrated_database() -> Iterator[None]:
    """Apply all Alembic migrations once, like the app does on startup."""
    alembic_cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    command.upgrade(alembic_cfg, "head")
    yield


@pytest.fixture(autouse=True)
def _clean_database(_migrated_database) -> Iterator[None]:
    """Empty every table (except alembic_version) before each test, then re-seed."""
    with engine.begin() as conn:
        tables = conn.execute(
            text(
                "SELECT tablename FROM pg_tables "
                "WHERE schemaname = 'public' AND tablename <> 'alembic_version'"
            )
        ).scalars()
        names = ", ".join(f'"{name}"' for name in tables)
        if names:
            conn.execute(text(f"TRUNCATE {names} RESTART IDENTITY CASCADE"))
    with Session(engine) as session:
        seed_database(session)
    yield


@pytest.fixture
def session() -> Iterator[Session]:
    with Session(engine) as s:
        yield s


@pytest.fixture
def client() -> Iterator[TestClient]:
    # Not used as a context manager on purpose: that would run the app lifespan,
    # which starts the background reachability poller. Migrations are applied
    # by the _migrated_database fixture instead.
    yield TestClient(app)


# --------------------------------------------------------------------------- #
# Factories
# --------------------------------------------------------------------------- #


def auth_headers(user: User) -> dict[str, str]:
    token = create_access_token(user.id, expires_delta=dt.timedelta(hours=1))
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def make_user(session: Session) -> Callable[..., User]:
    counter = {"n": 0}

    def _make_user(
        role: UserRole = UserRole.USER,
        *,
        username: str | None = None,
        password: str = DEFAULT_PASSWORD,
        is_active: bool = True,
        full_name: str | None = None,
        email: str | None = None,
    ) -> User:
        counter["n"] += 1
        name = username or f"{role.value}{counter['n']}"
        return user_crud.create_user(
            session=session,
            user_create=UserCreate(
                username=name,
                password=password,
                role=role,
                is_active=is_active,
                full_name=full_name or name.title(),
                email=email,
            ),
        )

    return _make_user


@pytest.fixture
def superuser(make_user) -> User:
    return make_user(UserRole.SUPERUSER, username="root")


@pytest.fixture
def make_agent(session: Session) -> Callable[..., Agent]:
    counter = {"n": 0}

    def _make_agent(
        *,
        hostname: str | None = None,
        status: AgentStatus = AgentStatus.ONLINE,
        cluster: Cluster | None = None,
        ip: str = "10.0.0.5",
        last_seen: dt.datetime | None = None,
    ) -> Agent:
        counter["n"] += 1
        agent = Agent(
            hostname=hostname or f"agent-{counter['n']}",
            ip=ip,
            port=18080,
            os="linux",
            version="1.0.0",
            token=f"token-{counter['n']}",
            status=status,
            cluster_id=cluster.id if cluster else None,
            last_seen=last_seen or dt.datetime.now(dt.UTC),
        )
        session.add(agent)
        session.commit()
        session.refresh(agent)
        return agent

    return _make_agent


@pytest.fixture
def make_cluster(session: Session) -> Callable[..., Cluster]:
    def _make_cluster(owner: User, *, name: str = "Lab") -> Cluster:
        cluster = Cluster(name=name, owner_id=owner.id)
        session.add(cluster)
        session.commit()
        session.refresh(cluster)
        return cluster

    return _make_cluster


@pytest.fixture
def make_device(session: Session) -> Callable[..., Device]:
    counter = {"n": 0}

    def _make_device(
        owner: User,
        *,
        name: str | None = None,
        cluster: Cluster | None = None,
        agents: list[Agent] | None = None,
        ip_address: str | None = "192.168.1.20",
        is_online: bool = False,
    ) -> Device:
        counter["n"] += 1
        device = Device(
            name=name or f"device-{counter['n']}",
            mac_address=f"AA:BB:CC:DD:EE:{counter['n']:02X}",
            ip_address=ip_address,
            os_type=OSType.LINUX,
            owner_id=owner.id,
            cluster_id=cluster.id if cluster else None,
            is_online=is_online,
        )
        session.add(device)
        device.agents = agents or []
        session.commit()
        session.refresh(device)
        return device

    return _make_device


@pytest.fixture
def as_user(client: TestClient) -> Callable[[User], TestClient]:
    """Return a client whose requests are authenticated as the given user."""

    def _as(user: User) -> TestClient:
        authed = TestClient(app)
        authed.headers.update(auth_headers(user))
        return authed

    return _as


@pytest.fixture(autouse=True)
def _no_real_network(monkeypatch) -> Generator[None, None, None]:
    """Never let tests hit GitHub from the /config/about endpoint."""
    from powerbeacon.services import app_metadata

    def _fail(url):  # pragma: no cover - only triggers if a test forgets to mock
        raise app_metadata.URLError("network disabled in tests")

    monkeypatch.setattr(app_metadata, "_fetch_json", _fail)
    app_metadata._cache.value = None
    app_metadata._cache.expires_at = None
    app_metadata._cache.contributors = None
    app_metadata._cache.contributors_expires_at = None
    yield
