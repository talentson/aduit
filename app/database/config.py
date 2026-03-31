"""
Database Configuration Module
PostgreSQL async database connection and session management
"""

import os
from typing import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker


class Base(DeclarativeBase):
    """Base class for all database models"""

    pass


# Database URL configuration
def get_database_url() -> str:
    """Get database URL from environment or use default"""
    database_url = os.getenv("DATABASE_URL")

    if database_url:
        # Convert postgresql:// to postgresql+asyncpg://
        if database_url.startswith("postgresql://"):
            database_url = database_url.replace(
                "postgresql://", "postgresql+asyncpg://"
            )
        return database_url

    # Default local SQLite configuration (lightweight local deployment)
    return "sqlite:///./audit_system.db"


def get_async_database_url() -> str:
    """Get async database URL from environment or use default"""
    database_url = os.getenv("DATABASE_URL")

    if database_url:
        # Convert postgresql:// to postgresql+asyncpg://
        if database_url.startswith("postgresql://"):
            database_url = database_url.replace(
                "postgresql://", "postgresql+asyncpg://"
            )
        # Already async URL
        if database_url.startswith("postgresql+asyncpg://"):
            return database_url
        # Convert sqlite:// to sqlite+aiosqlite:// for async support
        if database_url.startswith("sqlite://"):
            database_url = database_url.replace("sqlite://", "sqlite+aiosqlite://")
            return database_url
        return database_url

    # Default local SQLite configuration with aiosqlite driver
    return "sqlite+aiosqlite:///./audit_system.db"


def create_db_engine():
    """Create engine based on database type"""
    database_url = get_database_url()

    # SQLite configuration (no pool settings)
    if database_url.startswith("sqlite"):
        return create_engine(
            database_url,
            echo="echo=true" in database_url.lower(),
            connect_args={"check_same_thread": False},
            pool_pre_ping=True,
        )

    # PostgreSQL configuration
    return create_engine(
        database_url,
        echo=os.getenv("SQL_ECHO", "false").lower() == "true",
        pool_size=20,
        max_overflow=10,
        pool_pre_ping=True,
        pool_recycle=3600,
        pool_use_lifo=True,
        connect_args={
            "connect_timeout": 30,
            "application_name": "audit-system",
        },
    )


def create_async_db_engine():
    """Create async engine based on database type"""
    database_url = get_async_database_url()

    # SQLite configuration (no pool settings)
    if database_url.startswith("sqlite"):
        return create_async_engine(
            database_url,
            echo="echo=true" in database_url.lower(),
            connect_args={"check_same_thread": False},
            pool_pre_ping=True,
        )

    # PostgreSQL configuration
    return create_async_engine(
        database_url,
        echo=os.getenv("SQL_ECHO", "false").lower() == "true",
        pool_size=20,
        max_overflow=10,
        pool_pre_ping=True,
        pool_recycle=3600,
        pool_use_lifo=True,
        connect_args={
            "connect_timeout": 30,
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
