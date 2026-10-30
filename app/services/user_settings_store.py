"""用户级设置的存储层（重构批 2 第一刀：把查询从路由层挪出来）。

为什么切在这里：`app/api/settings.py` 里两个私有 helper 直接 `session.execute(select(SystemSetting)...)`。
那不是"裸 SQL"（`CLAUDE.md:187` 禁的是裸 SQL，这里用的是合法 ORM），
问题是**路由层自己摸数据**：键的拼法、upsert 语义、表形状都散在 API 文件里，
而 API 文件是全仓最难测的一层（这两个端点在批 2 之前是零覆盖，见 `tests/test_user_settings_api.py`）。

这一层只回答两个问题："这个 key 现在存的是什么字符串"、"把这个字符串存上去"。
**默认值、JSON 解析、坏值的兜底**仍然留在 API 层 —— 那是"给用户看什么"的策略，
不是"怎么存"的策略；混在一起的话，以后换存储或加缓存会把兜底逻辑一起卷走。
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.models import SystemSetting

_KEY_TEMPLATE = "user_settings:{user_id}:{category}"


def setting_key(user_id: str, category: str) -> str:
    """用户级设置的存储键布局。放这儿是为了只有一个地方知道它长什么样。"""
    return _KEY_TEMPLATE.format(user_id=user_id, category=category)


async def read_value(session: AsyncSession, key: str) -> str | None:
    """读一个 key 的原始字符串；不存在返回 None（不抛、不返回默认值 —— 那不是这层的事）。"""
    result = await session.execute(select(SystemSetting).where(SystemSetting.key == key))
    setting = result.scalar_one_or_none()
    return setting.value if setting is not None else None


async def upsert_value(session: AsyncSession, key: str, value: str, description: str) -> None:
    """写入一个 key（有则改、无则建）。**不 commit** —— 提交时机由请求事务决定。

    不 commit 这条是刻意的：API 层用的是 `get_db_transaction`，请求结束统一提交/回滚；
    在这里自己 commit 会把"半个请求"的状态提前落盘，破坏回滚语义。
    """
    result = await session.execute(select(SystemSetting).where(SystemSetting.key == key))
    setting = result.scalar_one_or_none()
    if setting is not None:
        setting.value = value
    else:
        session.add(SystemSetting(key=key, value=value, description=description))
    await session.flush()


__all__ = ["read_value", "setting_key", "upsert_value"]
