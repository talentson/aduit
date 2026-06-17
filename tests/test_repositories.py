"""Round 12 测试 - Repository 抽象基类(轻量级,使用 in-memory store)。"""
from __future__ import annotations

import sys
import uuid
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.infrastructure.repositories.base import (
    BaseRepository,
    DuplicateError,
    NotFoundError,
    RepoError,
)


# ─── 内存 store + model(模拟 ORM) ───
class _InMemoryModel:
    """测试用 in-memory 模型。"""

    def __init__(self, **kwargs: Any) -> None:
        if "id" not in kwargs:
            kwargs["id"] = str(uuid.uuid4())
        for k, v in kwargs.items():
            setattr(self, k, v)
        self.created_at = "2026-01-01T00:00:00"


# 用全局 dict 当 store
_STORE: dict[tuple[str, str], _InMemoryModel] = {}


def _reset_store() -> None:
    _STORE.clear()


class InMemRepo(BaseRepository[_InMemoryModel]):
    entity_name = "InMem"
    id_field = "id"

    def _model(self) -> type[_InMemoryModel]:
        return _InMemoryModel

    # 重写以使用内存 store
    async def get(self, session, entity_id: Any) -> _InMemoryModel:  # type: ignore[override]
        normalized = self._normalize_id(entity_id)
        key = (self.entity_name, normalized)
        if key not in _STORE:
            raise NotFoundError(self.entity_name, normalized)
        return _STORE[key]

    async def create(self, session, **fields: Any) -> _InMemoryModel:  # type: ignore[override]
        entity = _InMemoryModel(**fields)
        _STORE[(self.entity_name, entity.id)] = entity
        return entity

    async def update(self, session, entity_id: Any, **fields: Any) -> _InMemoryModel:  # type: ignore[override]
        entity = await self.get(session, entity_id)
        for k, v in fields.items():
            if v is not None and hasattr(entity, k):
                setattr(entity, k, v)
        return entity

    async def delete(self, session, entity_id: Any) -> bool:  # type: ignore[override]
        key = (self.entity_name, self._normalize_id(entity_id))
        if key in _STORE:
            del _STORE[key]
            return True
        return False

    async def exists(self, session, entity_id: Any) -> bool:  # type: ignore[override]
        return (self.entity_name, self._normalize_id(entity_id)) in _STORE

    async def count(self, session) -> int:  # type: ignore[override]
        return sum(1 for k in _STORE if k[0] == self.entity_name)


@pytest.fixture(autouse=True)
def clear_store():
    _reset_store()
    yield
    _reset_store()


@pytest.mark.asyncio
async def test_create_with_auto_id():
    repo = InMemRepo()
    entity = await repo.create(None, name="test1")
    assert entity.id is not None
    assert entity.name == "test1"
    assert hasattr(entity, "created_at")


@pytest.mark.asyncio
async def test_get_existing():
    repo = InMemRepo()
    e = await repo.create(None, name="hello")
    fetched = await repo.get(None, e.id)
    assert fetched.id == e.id


@pytest.mark.asyncio
async def test_get_not_found_raises():
    repo = InMemRepo()
    with pytest.raises(NotFoundError):
        await repo.get(None, "missing-id")


@pytest.mark.asyncio
async def test_find_returns_none():
    repo = InMemRepo()
    assert await repo.find(None, "absent") is None


@pytest.mark.asyncio
async def test_exists():
    repo = InMemRepo()
    e = await repo.create(None, name="x")
    assert await repo.exists(None, e.id) is True
    assert await repo.exists(None, "missing") is False


@pytest.mark.asyncio
async def test_count():
    repo = InMemRepo()
    assert await repo.count(None) == 0
    await repo.create(None, name="a")
    await repo.create(None, name="b")
    await repo.create(None, name="c")
    assert await repo.count(None) == 3


@pytest.mark.asyncio
async def test_delete():
    repo = InMemRepo()
    e = await repo.create(None, name="to-delete")
    assert await repo.delete(None, e.id) is True
    # 已删除,再删应返回 False
    assert await repo.delete(None, e.id) is False


@pytest.mark.asyncio
async def test_update():
    repo = InMemRepo()
    e = await repo.create(None, name="orig")
    updated = await repo.update(None, e.id, name="new")
    assert updated.name == "new"
    # 验证持久化
    again = await repo.get(None, e.id)
    assert again.name == "new"


def test_normalize_id_uuid():
    repo = InMemRepo()
    u = uuid.uuid4()
    assert repo._normalize_id(u) == str(u)
    assert repo._normalize_id("123") == "123"
    assert repo._normalize_id(None) is None


def test_exception_hierarchy():
    assert issubclass(NotFoundError, RepoError)
    assert issubclass(DuplicateError, RepoError)


def test_error_messages():
    err = NotFoundError("Project", "abc-123")
    assert "Project" in str(err)
    assert "abc-123" in str(err)
    dup = DuplicateError("User", "username=admin")
    assert "User" in str(dup)
    assert "username=admin" in str(dup)
