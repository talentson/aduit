"""系统级设置的存储层（重构批 2 第四刀：把查询从路由层挪出来）。

与 `user_settings_store` 同一刀法，同一个边界：**这里只管"怎么问库、怎么落库"**，
`app/api/system.py` 保留的才是策略面 —— 404 怎么报、`updated_by` 取调用者身份的哪个字段、
`public_config:` 覆盖项的 JSON 解析与坏值兜底、以及那段
`except Exception: pass` 的静默降级（今天还在，见
`tests/test_system_settings_api.py::test_config_read_failure_currently_shows_up_as_no_overrides`；
它是登记项，不是这一刀要顺手改的东西 —— 分层提交里混进行为变化，裁判就失效了）。

`save()`/`remove()` **不 commit**：请求走 `get_db_transaction`，提交时机属于事务边界，
存储层自己 commit 会把"半个请求"的状态提前落盘。
"""

from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.models import SystemSetting

PUBLIC_PREFIX = "public_config:"


async def list_page(
    session: AsyncSession, *, page: int, page_size: int
) -> tuple[list[SystemSetting], int]:
    """按 key 升序取当页行 + 全表总数（`total` 与 page_size 无关，这是分页契约的另一半）。"""
    total = (await session.execute(select(func.count(SystemSetting.id)))).scalar_one()
    result = await session.execute(
        select(SystemSetting)
        .order_by(SystemSetting.key.asc())
        .limit(page_size)
        .offset((page - 1) * page_size)
    )
    return list(result.scalars().all()), int(total)


async def get_by_key(session: AsyncSession, key: str) -> SystemSetting | None:
    """读一行；不存在返回 None。404 是 API 的决定，不是这层的。"""
    result = await session.execute(select(SystemSetting).where(SystemSetting.key == key))
    return result.scalar_one_or_none()


async def save(
    session: AsyncSession,
    *,
    key: str,
    value: str,
    description: str | None,
    updated_by: str | None,
) -> SystemSetting:
    """有则改、无则建，返回落库后那一行（未 commit）。

    两个"今天就是这样"的细节照搬，不在分层这一刀里改动：

    * `description` **无条件赋值** —— 只改值不带说明时，旧说明会被抹掉
      （`tests/test_system_settings_api.py::test_put_without_description_clears_the_previous_one` 钉着）；
    * `updated_by` **只在拿到值时才写** —— 传 None 就留着上一次的署名，
      于是"这次是谁改的"可能是上个人的名字。这两条是同一类毛病的两面，分开修才看得见谁改的。
    """
    setting = await get_by_key(session, key)
    if setting is not None:
        setting.value = value
        setting.description = description
        if updated_by:
            setting.updated_by = updated_by
    else:
        setting = SystemSetting(
            id=str(uuid.uuid4()),
            key=key,
            value=value,
            description=description,
            updated_by=updated_by,
        )
        session.add(setting)
    await session.flush()
    return setting


async def remove(session: AsyncSession, key: str) -> bool:
    """删掉一行（未 commit）。返回是否真删到了东西 —— 404 由调用方决定怎么报。"""
    setting = await get_by_key(session, key)
    if setting is None:
        return False
    await session.delete(setting)
    await session.flush()
    return True


async def public_overrides(session: AsyncSession) -> list[tuple[str, str]]:
    """`public_config:` 前缀的行，去掉前缀后的 (名字, 原始字符串)。

    前缀是存储布局，所以由这层知道；**解析不是**，`json.loads` 与坏值原样透出留在 API。
    """
    result = await session.execute(
        select(SystemSetting).where(SystemSetting.key.like(f"{PUBLIC_PREFIX}%"))
    )
    return [
        (setting.key.replace(PUBLIC_PREFIX, "", 1), setting.value)
        for setting in result.scalars().all()
    ]


__all__ = ["PUBLIC_PREFIX", "get_by_key", "list_page", "public_overrides", "remove", "save"]
