"""
Audit System Test Framework
Provides unit tests, integration tests and performance test infrastructure.
"""

import asyncio
import os
import sys
from pathlib import Path
from typing import AsyncGenerator, Generator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

project_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(project_root))

# Set test environment
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///:memory:"
os.environ["SECRET_KEY"] = "test-secret-key-for-testing"


@pytest.fixture(scope="session")
def event_loop():
    """Create event loop"""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


# Test database setup
TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"
test_engine = create_async_engine(
    TEST_DATABASE_URL,
    echo=False,
    future=True,
)
TestSessionLocal = async_sessionmaker(
    test_engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)


@pytest.fixture(scope="function")
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    """Create test database session"""
    from app.database.config import Base

    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with TestSessionLocal() as session:
        yield session

    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest.fixture(scope="function")
async def app(db_session: AsyncSession):
    """Create test application"""
    from app.database import get_db
    from app.main import app as fastapi_app

    # Override database dependency
    async def _override_get_db():
        yield db_session

    fastapi_app.dependency_overrides[get_db] = _override_get_db
    yield fastapi_app
    fastapi_app.dependency_overrides.clear()


@pytest.fixture(scope="function")
async def client(app) -> AsyncGenerator[AsyncClient, None]:
    """Create test client"""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


@pytest.fixture(scope="function")
async def test_user(db_session: AsyncSession) -> "User":
    """Create test user"""
    from app.auth.jwt import UserRole, get_password_hash
    from app.database.models import User

    user = User(
        username="testuser",
        email="test@example.com",
        hashed_password=get_password_hash("testpassword123"),
        full_name="Test User",
        role=UserRole.VIEWER,
        is_active=True,
        is_superuser=False,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


@pytest.fixture(scope="function")
async def admin_user(db_session: AsyncSession) -> "User":
    """Create admin user"""
    from app.auth.jwt import UserRole, get_password_hash
    from app.database.models import User

    user = User(
        username="admin",
        email="admin@example.com",
        hashed_password=get_password_hash("adminpassword123"),
        full_name="Admin User",
        role=UserRole.ADMIN,
        is_active=True,
        is_superuser=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


@pytest.fixture(scope="function")
async def auth_token(client: AsyncClient, test_user) -> str:
    """Get authentication token"""
    response = await client.post(
        "/api/v1/auth/login", data={"username": "testuser", "password": "testpassword123"}
    )
    assert response.status_code == 200
    return response.json()["access_token"]


@pytest.fixture(scope="function")
def auth_headers(auth_token: str) -> dict:
    """Get authorization headers"""
    return {"Authorization": f"Bearer {auth_token}"}


@pytest.fixture
def sample_document():
    """Sample document data"""
    return {
        "title": "Test Audit Document",
        "content": "This is a test audit document with financial violations.",
        "category": "Financial Audit",
        "issues": [
            {
                "title": "Fake Expenditure",
                "description": "Found 1 million yuan in fake expenditure",
                "severity": "Critical",
                "amount": 1000000,
            }
        ],
    }


@pytest.fixture
def sample_audit_data():
    """Sample audit data"""
    return {
        "project_name": "Test Project",
        "audit_target": "Test Company",
        "audit_period": "2024",
        "documents": [{"file_path": "test.xlsx", "content": "Test data"}],
    }


@pytest.fixture
def mock_llm_response():
    """Mock LLM response"""
    return {"choices": [{"message": {"content": "This is a mock AI response"}}]}
