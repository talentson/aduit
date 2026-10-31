"""用户查表（重构批 2 第七刀）：把 `app/api/auth.py` 里 11 条 `session.execute` 挪出路由层。

为什么这一刀值得单独一层：`select(User).where(User.id == user_id)` 这一模一样的形状
在改之前**重复 8 次**（`auth.py:372 :396 :526 :594 :644 :691 :720 :757`）。
重复不是风格问题，是分叉风险 —— 八份里任何一份被"顺手加一个过滤条件"（比如只认 `is_active` 的），
剩下七份就与之不同，而这八个调用点对"查不到"的处置**本来就不一致**（401 / 404 / 「用户不存在或已禁用」），
那种不一致是有意的，不该被一次复制粘贴抹平。

**留在这里的只有"怎么问库"**；下面这些一律留在 API 层，不许往下搬：
- 状态码与文案（401「用户不存在」/ 404「用户不存在」/ 401「用户名或密码错误」…）；
- `is_active` 的判断（`by_id` 返回的是行本身，禁用与否由调用方决定 —— 有的端点禁用即 401，
  有的只要求行存在）；
- 失败留痕与限流记账（登录失败那条链上有 `login_failed` 事件，见 `auth.py` 的 D1-B 注释）。

一件事必须说清楚，别把这一层读成"八个分支都被测到了"：
`by_id` 的"查不到"这一支**在 HTTP 面上今天打不到** —— `app/api/deps.py:144` 的 `get_current_user`
自己先 `session.get(User, …)` 并回 401「账号不存在或已被删除」，端点的那条 select 轮不到执行。
六个端点各演过一遍（`.superpowers/refactor/R2_auth_characterization_report.md` §5），
所以 `tests/test_auth_profile_and_mfa.py` 钉的是外层那道真实闸，不是这里的 `None`。
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.models import User


async def by_id(session: AsyncSession, user_id: object) -> User | None:
    """按主键取用户，取不到返回 `None`（不抛）。

    八个调用点各自决定"没有这个用户"意味着 401 还是 404、要不要连带看 `is_active`。
    """
    return (
        await session.execute(select(User).where(User.id == user_id))
    ).scalar_one_or_none()


async def by_username(session: AsyncSession, username: str) -> User | None:
    """登录用的按名取人。

    只有"精确匹配"这一条语义，没有大小写不敏感、没有 `is_active` 过滤 ——
    禁用账号必须仍然被取到，否则登录端点分不清"没这个人"和"有但被禁"，
    而这两种情况给用户的文案与链上留痕都不一样（见 `auth.py` 的 login）。
    """
    return (
        await session.execute(select(User).where(User.username == username))
    ).scalar_one_or_none()


async def conflicting_account(
    session: AsyncSession, username: str, email: str
) -> User | None:
    """注册前的撞号检查：用户名**或**邮箱已被占用时返回那一行。

    `or` 而不是 `and` 是现状，也是这条查询唯一的存在理由 —— 它决定了 409「用户名或邮箱已存在」
    这句话能不能说出口。返回值只被当作布尔用（`auth.py` 里判完就抛），
    所以这里不返回"撞的是哪一项"；真要区分，改的是端点的文案而不是这条查询。
    """
    return (
        await session.execute(
            select(User).where((User.username == username) | (User.email == email))
        )
    ).scalar_one_or_none()


async def other_with_email(
    session: AsyncSession, email: str, *, exclude_user_id: object
) -> User | None:
    """改邮箱时的占位检查：库里**别人**是否已用这个邮箱。

    `exclude_user_id` 不是可选修饰：少了它，用户提交一个与自己当前邮箱不同的地址时
    会撞上自己的行。为什么今天仍然看不到"没这个谓词会怎样"的用例 ——
    `auth.py:533` 先判了 `body.email != db_user.email`，加上 `users.email` 列上有 `UNIQUE`
    且 SQLite 默认 BINARY 比较（无 `COLLATE NOCASE`），"自己撞自己"在 HTTP 面构造不出来；
    这个谓词是防御性的，去掉它是一个**等价变异**（实现者票把那条洞写成用例在变异在位时跑过，
    结论见 R2 报告 §4）。
    """
    return (
        await session.execute(
            select(User).where(User.email == email, User.id != exclude_user_id)
        )
    ).scalar_one_or_none()


__all__ = ["by_id", "by_username", "conflicting_account", "other_with_email"]
