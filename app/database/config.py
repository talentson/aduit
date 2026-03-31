"""
Database Configuration Module
PostgreSQL async database connection and session management
"""

from typing import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker


from app.core.settings import settings


class Base(DeclarativeBase):
    """Base class for all database models"""

    pass


def _convert_to_async_url(url: str) -> str:
    if url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+asyncpg://")
    if url.startswith("sqlite://") and not url.startswith("sqlite+"):
        url = url.replace("sqlite://", "sqlite+aiosqlite://")
    return url


def get_database_url() -> str:
    url = settings.DATABASE_URL
    if url:
        if url.startswith("postgresql://"):
            url = url.replace("postgresql://", "postgresql+asyncpg://")
        return url
    return "sqlite:///./audit_system.db"


def get_async_database_url() -> str:
    url = settings.DATABASE_URL
    if url:
        return _convert_to_async_url(url)
    return "sqlite+aiosqlite:///./audit_system.db"


def create_db_engine():
    database_url = get_database_url()

    if database_url.startswith("sqlite"):
        return create_engine(
            database_url,
            echo="echo=true" in database_url.lower(),
            connect_args={"check_same_thread": False},
            pool_pre_ping=True,
        )

    return create_engine(
        database_url,
        echo=settings.SQL_ECHO,
        pool_size=settings.DATABASE_POOL_SIZE,
        max_overflow=settings.DATABASE_MAX_OVERFLOW,
        pool_pre_ping=settings.DATABASE_POOL_PRE_PING,
        pool_recycle=settings.DATABASE_POOL_RECYCLE,
        pool_timeout=settings.DATABASE_POOL_TIMEOUT,
        pool_use_lifo=True,
        connect_args={
            "connect_timeout": settings.DATABASE_POOL_TIMEOUT,
            "application_name": "audit-system",
        },
    )


def create_async_db_engine():
    database_url = get_async_database_url()

    if database_url.startswith("sqlite"):
        return create_async_engine(
            database_url,
            echo="echo=true" in database_url.lower(),
            connect_args={"check_same_thread": False},
            pool_pre_ping=True,
        )

    return create_async_engine(
        database_url,
        echo=settings.SQL_ECHO,
        pool_size=settings.DATABASE_POOL_SIZE,
        max_overflow=settings.DATABASE_MAX_OVERFLOW,
        pool_pre_ping=settings.DATABASE_POOL_PRE_PING,
        pool_recycle=settings.DATABASE_POOL_RECYCLE,
        pool_timeout=settings.DATABASE_POOL_TIMEOUT,
        pool_use_lifo=True,
        connect_args={
            "connect_timeout": settings.DATABASE_POOL_TIMEOUT,
            "application_name": "audit-system",
        },
    )


# Engine configuration
engine = create_db_engine()
async_engine = create_async_db_engine()

# Session factory (sync)
SessionLocal = sessionmaker(
    engine,
    class_=Session,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)

# Async session factory
AsyncSessionLocal = async_sessionmaker(
    async_engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)


def get_db() -> Generator[Session, None, None]:
    """Dependency for getting database session.
    
    Note: Does not auto-commit to give API endpoints explicit control 
    over transaction boundaries. Endpoints should call db.commit() 
    explicitly when they want to persist changes.
    """
    with SessionLocal() as session:
        try:
            yield session
        except Exception:
            session.rollback()
            raise


get_async_session = get_db


def init_db():
    """Initialize database tables"""
    Base.metadata.create_all(bind=engine)


def drop_db():
    """Drop all database tables"""
    Base.metadata.drop_all(bind=engine)
