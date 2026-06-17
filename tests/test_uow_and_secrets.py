"""UnitOfWork + Secrets 单元测试 (R26)。"""
from __future__ import annotations

import asyncio
import tempfile
from pathlib import Path

import pytest

from app.core.secrets import (
    SENSITIVE_FIELDS,
    mask,
    masked_settings_dict,
    validate_secrets,
)
from app.infrastructure.repositories.unit_of_work import UnitOfWork, get_uow, uow_scope


# ─── UoW Tests ───
@pytest.mark.asyncio
async def test_uow_basic_flow(isolated_settings):
    """UoW 基本流程: 进入 → 操作 → 退出自动 commit。"""
    uow = UnitOfWork()
    async with uow:
        projects, total = await uow.audit.list_projects(uow.session, limit=5)
        assert isinstance(projects, list)
        assert isinstance(total, int)
    assert uow._committed is True
    assert uow._rolled_back is False


@pytest.mark.asyncio
async def test_uow_rollback_on_exception(isolated_settings):
    """UoW 异常路径: 自动 rollback。"""
    uow = UnitOfWork()
    with pytest.raises(ValueError):
        async with uow:
            raise ValueError("test error")
    assert uow._rolled_back is True
    assert uow._committed is False


@pytest.mark.asyncio
async def test_uow_session_property_outside_context(isolated_settings):
    """UoW 未进入上下文时访问 session → 抛 RuntimeError。"""
    uow = UnitOfWork()
    with pytest.raises(RuntimeError) as exc:
        _ = uow.session
    assert "未进入上下文" in str(exc.value)


@pytest.mark.asyncio
async def test_uow_repos_share_session(isolated_settings):
    """三个 Repository 共享同一 session。"""
    async with UnitOfWork() as uow:
        s1 = uow.session
        # 三个 repo 都用同一 session
        await uow.audit.list_projects(s1, limit=1)
        await uow.evidence.list_by_project(s1, "00000000-0000-0000-0000-000000000000")
        await uow.knowledge.list_by_category(s1, category=None)
        s2 = uow.session
        assert s1 is s2


@pytest.mark.asyncio
async def test_uow_scope_helper(isolated_settings):
    """uow_scope 助手函数。"""
    async with uow_scope() as uow:
        assert uow.session is not None
        assert uow.audit is not None


# ─── Secrets Tests ───
def test_mask_long_value():
    assert mask("abcdefghijklmnop") == "abcd...mnop"


def test_mask_short_value():
    assert mask("abc") == "***"


def test_mask_empty():
    assert mask("") == ""


def test_validate_secrets_passes_in_dev(isolated_settings):
    """开发环境: 无 api_key 仍可通过。"""
    errors = validate_secrets()
    # dev 环境不强求 deepseek_api_key
    assert all("生产环境" not in e for e in errors)


def test_masked_settings_dict_returns_masked():
    """返回脱敏字典。"""
    masked = masked_settings_dict()
    assert "secret_key" in masked
    assert "deepseek_api_key" in masked
    # secret_key 应被脱敏
    if masked["secret_key"] and not masked["secret_key"].startswith("("):
        assert "..." in masked["secret_key"]


def test_sensitive_fields_includes_expected():
    """SENSITIVE_FIELDS 包含关键字段。"""
    assert "secret_key" in SENSITIVE_FIELDS
    assert "deepseek_api_key" in SENSITIVE_FIELDS
