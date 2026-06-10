"""Test configuration — fixtures and test database setup."""

import json
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4, UUID as PyUUID

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from src.database import Base, get_db
from src.models import *  # noqa: F401,F403 — register all models

# ── PG-to-SQLite type compilation rules ───────────────────────────
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID, ARRAY
from sqlalchemy.ext.compiler import compiles


@compiles(PG_UUID, "sqlite")
def _compile_uuid_sqlite(type_, compiler, **kw):
    return "CHAR(36)"


@compiles(JSONB, "sqlite")
def _compile_jsonb_sqlite(type_, compiler, **kw):
    return "TEXT"


@compiles(ARRAY, "sqlite")
def _compile_array_sqlite(type_, compiler, **kw):
    return "TEXT"


try:
    from pgvector.sqlalchemy import Vector

    @compiles(Vector, "sqlite")
    def _compile_vector_sqlite(type_, compiler, **kw):
        return "BLOB"
except ImportError:
    pass


# ── Patch ARRAY bind/result processors for SQLite ─────────────────
def _array_bind_processor(self, dialect):
    if dialect.name == "sqlite":
        def process(value):
            if value is not None:
                return json.dumps(value)
            return value
        return process
    return self._original_bind_processor(dialect)


def _array_result_processor(self, dialect, coltype):
    if dialect.name == "sqlite":
        def process(value):
            if value is not None and isinstance(value, str):
                return json.loads(value)
            return value
        return process
    return self._original_result_processor(dialect, coltype)


if not hasattr(ARRAY, '_patched_for_sqlite'):
    ARRAY._original_bind_processor = ARRAY.bind_processor
    ARRAY._original_result_processor = ARRAY.result_processor
    ARRAY.bind_processor = _array_bind_processor
    ARRAY.result_processor = _array_result_processor
    ARRAY._patched_for_sqlite = True


# ── Test DB engine (lazy, created on first use) ───────────────────
import tempfile, os as _os
_tmpfile = _os.path.join(tempfile.gettempdir(), f"skillai_test_{_os.getpid()}.db")
TEST_DB_URL = f"sqlite+aiosqlite:///{_tmpfile}"
_engine = None
_engine_params_patched = False


def _get_engine():
    """Lazy singleton: create test engine on first access."""
    global _engine, _engine_params_patched
    if _engine is not None:
        return _engine

    _engine = create_async_engine(TEST_DB_URL, echo=False)

    if not _engine_params_patched:
        @event.listens_for(_engine.sync_engine, "before_cursor_execute")
        def _fix_params(conn, cursor, statement, parameters, context, executemany):
            if parameters is None:
                return

            def _convert(v):
                if isinstance(v, str) and len(v) == 36 and v.count('-') == 4:
                    try:
                        return PyUUID(v)
                    except ValueError:
                        pass
                elif isinstance(v, list):
                    return json.dumps(v)
                return v

            if isinstance(parameters, dict):
                for k in list(parameters.keys()):
                    parameters[k] = _convert(parameters[k])

        _engine_params_patched = True

    return _engine


async def _dispose_engine():
    """Dispose the test engine to clean up aiosqlite background threads."""
    global _engine
    if _engine is not None:
        await _engine.dispose()
        _engine = None


@pytest_asyncio.fixture(scope="function")
async def db_session():
    """Create a fresh database session for each test."""
    engine = _get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with session_factory() as session:
        yield session
        await session.rollback()

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


# Clean up aiosqlite threads at process exit
import atexit

def _sync_cleanup():
    """Force cleanup: dispose sync engine and remove temp DB file."""
    global _engine
    if _engine is not None:
        try:
            _engine.sync_engine.dispose()
        except Exception:
            pass
        _engine = None
    try:
        _os.unlink(_tmpfile)
    except FileNotFoundError:
        pass

atexit.register(_sync_cleanup)


@pytest.fixture
def tenant_id():
    return uuid4()


@pytest.fixture
def user_id():
    return uuid4()


# ── API test fixtures ─────────────────────────────────────────────

def _create_test_app(session: AsyncSession):
    """Create a FastAPI app wired to the test database + mocked Redis."""
    from src.main import create_app

    app = create_app()

    async def _override_get_db():
        yield session

    app.dependency_overrides[get_db] = _override_get_db

    # Mock Redis
    mock_redis = AsyncMock()
    mock_redis.get = AsyncMock(return_value=None)
    mock_redis.set = AsyncMock(return_value=True)
    mock_redis.delete = AsyncMock(return_value=1)
    mock_redis.incr = AsyncMock(return_value=1)
    mock_redis.expire = AsyncMock(return_value=True)
    mock_redis.close = AsyncMock()
    app.state.redis = mock_redis

    # Mock token tracker
    mock_tracker = MagicMock()
    app.state.token_tracker = mock_tracker

    return app


@pytest_asyncio.fixture
async def client(db_session: AsyncSession):
    """Async HTTP client wired to a test app with a fresh DB."""
    app = _create_test_app(db_session)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac


@pytest_asyncio.fixture
async def auth_token(client: AsyncClient) -> str:
    """Register a user and return an access_token."""
    resp = await client.post("/api/v1/auth/register", json={
        "tenant_name": "TestCo",
        "email": "testuser@example.com",
        "password": "secret12345",
        "name": "Tester",
    })
    assert resp.status_code == 200
    return resp.json()["data"]["access_token"]


@pytest_asyncio.fixture
async def auth_headers(auth_token: str) -> dict:
    """Authorization headers with a valid Bearer token."""
    return {"Authorization": f"Bearer {auth_token}"}
