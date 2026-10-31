"""特征化测试（第七刀的前置裁判）：`app/api/auth.py` 里 profile / change-password / mfa 全族的查询点。

写这个文件时 `app/api/auth.py` 一个字节都没动（md5 与核对命令见
`.superpowers/refactor/R2_auth_characterization_report.md`），所以这里每一条断言钉的都是
**今天能被观察到的行为**，不评判它对不对：

- 状态码、`message` 的中文原文、响应里有哪些键 —— 今天是什么就断什么。
- 觉得是 bug 的写在注释里（标了「现状，非主张」），断言仍按现状写。
- 分支可达性：**先在真实请求上跑一遍**再决定写不写断言。打不到的分支不编断言，
  列进报告的「未钉住的分支 + 为什么进不去」表。

现量（简报要求动手前自己再跑一遍确认，别照抄）：

```
$ git -c safe.directory='*' grep -l -- "auth/profile" HEAD -- tests | wc -l
0
```
`auth/change-password`、`mfa/`、`用户名或邮箱已存在`、`该邮箱已被其他用户占用`、
`用户不存在或已被禁用` 同样为 0（逐条跑过，原始输出贴在报告里）。

覆盖的查询点（行号按 `app/api/auth.py` 当前版本，即未修改的 HEAD 版本）：

| 行 | 端点 | 本文件钉住的支 |
|-----|------|----------------|
| :162 | POST /auth/register | 只有**邮箱**撞车那一支（用户名那一支已由 `tests/test_api_smoke.py:142` 钉住状态码） |
| :227 | POST /auth/login | 库里没这个人 → 401（`tests/test_api_smoke.py:54` 钉的是"有这个人但密码错"那一支） |
| :372 | POST /auth/refresh | 行被删 → 401；`is_active=False` → 401；都还活跃 → 200（反向确认） |
| :396 | GET /auth/me | 「查不到」那一支**打不到**（被 `deps.get_current_user` 挡在前面），只钉外层那张脸 |
| :526 :535 | PUT /auth/profile | 换邮箱成功（含库里落账）/ 撞别人邮箱 409 / 重交自己的邮箱走前门短路 / 大小写归一 / 库里大写邮箱交小写不算撞车（M-a 的唯一可能的洞）/ full_name 静默忽略 / 邮箱形状 422 / `.local` 放行 / 缺 body 422 / PATCH 405 / 只动自己那行 / :526 的「查不到」打不到 |
| :594 | POST /auth/change-password | 改密成功（含哈希真的换了）/ 当前密码错 401 / 新旧相同 400（且顺序在验密之后）/ 弱新密码 422 / :594 的「查不到」打不到 |
| :644 | POST /auth/mfa/setup | setup 三键形状 / 库里存的是密文且 `mfa_enabled` 仍 False / 已启用 400 / 「查不到」打不到 |
| :691 | POST /auth/mfa/enable | 没 setup 400 / 码形状 422 / 码错 400 且不开启 / 码对 200 且开启 / 已启用幂等 200（连码都不验）/ 「查不到」打不到 |
| :720 | POST /auth/mfa/disable | 密码错 401 且 MFA 仍开着（M-c 的靶）/ 密码对 200 + 两个字段都清 / 没启用过也能"禁用" / 「查不到」打不到 |
| :757 | POST /auth/mfa/verify | 两段式全链 200 / 码错 400 / MFA 已关 400 / 行被删 401 / 账户禁用 401 / 假 token 今天 500（`:747` 那行日志的 bug，作对照钉住） |

TOTP 码：`app/core/security.py:204 verify_totp` 是本仓库自己实现的（没有 pyotp 依赖）。
本文件用同文件的 `_hotp(secret, int(time.time()) // TOTP_PERIOD)` 取码，
**所以那些断言依赖 `_hotp`：它们钉的是"HTTP 面认这把码"，不钉算法**。哪天换实现，这几条要连着改。

限流：`register`/`login`/`refresh`/`change-password`/四个 mfa 端点都挂
`@limiter.limit(TIER_LOGIN)`（`app/api/rate_limits.py:6` = "5/minute"，按被装饰函数分桶），
所以每个用例在同一端点上最多打 2 次；真出现 429 会被如实报成断言失败，不会被当成通过。
"""
from __future__ import annotations

import time
import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select, update

from app.core.container import get_container
from app.core.security import TOTP_PERIOD, TOTP_WINDOW, _hotp
from app.infrastructure.models import User

REGISTER = "/api/v1/auth/register"
LOGIN = "/api/v1/auth/login"
REFRESH = "/api/v1/auth/refresh"
ME = "/api/v1/auth/me"
PROFILE = "/api/v1/auth/profile"
CHANGE_PASSWORD = "/api/v1/auth/change-password"
MFA_SETUP = "/api/v1/auth/mfa/setup"
MFA_ENABLE = "/api/v1/auth/mfa/enable"
MFA_DISABLE = "/api/v1/auth/mfa/disable"
MFA_VERIFY = "/api/v1/auth/mfa/verify"

# 满足 app/core/security.py:97 validate_password_strength（大小写 + 数字 + 特殊字符、≥8 位）
PASSWORD = "Charter@2026!"
NEW_PASSWORD = "Zq7!wE2r4tYp"


# ─── 小工具 ───
def _message(resp: Any) -> str:
    """错误响应体今天的形状是 `{code, message, data, request_id}`。

    见 `app/api/error_handler.py:96 http_exception_handler`：`HTTPException.detail` 被搬到
    `message` 键上，**不是** FastAPI 默认的 `{"detail": ...}`。断言文案一律走这里；
    写 `resp.json()["detail"]` 的话会 KeyError（那是错误，不是打红），所以这里先把键查出来。
    """
    body = resp.json()
    assert {"code", "message"} <= set(body), f"错误响应体不是今天这套形状：{body}"
    return body["message"]


def _data(resp: Any) -> dict[str, Any]:
    assert resp.status_code == 200, f"期望 200，实际 {resp.status_code}: {resp.text[:300]}"
    return resp.json()["data"]


async def _read_user(uid: str) -> dict[str, Any] | None:
    """直接读测试那把一次性库里的 `users` 行 —— 用来证明"响应说的话库里真落了"。"""
    async with get_container().database().session() as session:
        row = (await session.execute(select(User).where(User.id == uid))).scalar_one_or_none()
        if row is None:
            return None
        return {
            "id": row.id,
            "username": row.username,
            "email": row.email,
            "role": row.role,
            "is_active": row.is_active,
            "mfa_enabled": row.mfa_enabled,
            "mfa_secret": row.mfa_secret,
            "hashed_password": row.hashed_password,
        }


async def _write_user(uid: str, **values: Any) -> None:
    async with get_container().database().transaction() as session:
        await session.execute(update(User).where(User.id == uid).values(**values))


async def _delete_user(uid: str) -> None:
    """删掉那一行（简报「分支可达性」那一节点名的路径）。

    `users.id` 没有被任何外键引用（`grep -rn 'ForeignKey("users' app/` → 0 处），
    所以删行不会被约束挡下来。
    """
    async with get_container().database().transaction() as session:
        await session.execute(delete(User).where(User.id == uid))


def _register(client: TestClient, *, email: str | None = None) -> dict[str, Any]:
    """走真实 HTTP 注册一个"第二个用户"。

    注册本身就返回 token 对，所以不用自己铸 token；`email` 显式传进来时用来造撞车。
    返回 `{"id", "username", "email", "headers", "refresh_token"}`。
    """
    uniq = "cc" + uuid.uuid4().hex[:10]
    body = {"username": uniq, "email": email or f"{uniq}@example.com", "password": PASSWORD}
    resp = client.post(REGISTER, json=body)
    assert resp.status_code == 200, f"注册辅助失败 {resp.status_code}: {resp.text[:300]}"
    data = resp.json()["data"]
    return {
        "id": data["user"]["id"],
        "username": body["username"],
        "email": body["email"],
        "headers": {"Authorization": f"Bearer {data['access_token']}"},
        "refresh_token": data["refresh_token"],
    }


def _current_totp(secret: str) -> str:
    """当步的码。

    **这条依赖 `app/core/security.py:186 _hotp`**（从"实现自己的定义"里取值），
    于是它钉的是"HTTP 面认这把码"，不钉算法。
    """
    return _hotp(secret, int(time.time()) // TOTP_PERIOD)


def _accepted_codes(secret: str) -> set[str]:
    """今天 `verify_totp` 会接受的那 `2*TOTP_WINDOW+1` 个码（同样拿 `_hotp` 算）。"""
    step = int(time.time()) // TOTP_PERIOD
    return {_hotp(secret, step + delta) for delta in range(-TOTP_WINDOW, TOTP_WINDOW + 1)}


def _not_accepted_code(secret: str) -> str:
    """一定落在窗口外的 6 位码 —— 钉"码错"那一支，不靠碰运气。"""
    accepted = _accepted_codes(secret)
    for candidate in ("000000", "111111", "222222", "333333", "444444",
                      "555555", "666666", "777777", "888888", "999999"):
        if candidate not in accepted:
            return candidate
    raise AssertionError("这把密钥的可用码把 10 个候选全占了，造不出「码错」")


def _me_id(client: TestClient, headers: dict) -> str:
    return _data(client.get(ME, headers=headers))["id"]


# ─── #1 :162 register 的 `(username == X) | (email == Y)` ───
def test_register_conflict_on_email_only_arm_is_409_with_the_shared_message(
    client: TestClient,
) -> None:
    """用户名是新的、只有**邮箱**撞车 —— 钉 `| (User.email == body.email)` 那一支。

    `tests/test_api_smoke.py:142` 已经钉住用户名撞车的 409，但它没断文案，也没走
    "只有邮箱撞"这一支。两支在 `:163` 同一个 OR 里：下沉时把任一侧弄丢，这条才红得了。
    """
    victim = _register(client)
    resp = client.post(REGISTER, json={
        "username": "brand" + uuid.uuid4().hex[:6],
        "email": victim["email"],
        "password": PASSWORD,
    })
    assert resp.status_code == 409, f"只有邮箱撞车时今天不是 409：{resp.status_code} {resp.text[:300]}"
    assert _message(resp) == "用户名或邮箱已存在"


# ─── #2 :227 login 的 `where(User.username == X)` ───
def test_login_username_not_in_db_is_401_with_the_unified_message(client: TestClient) -> None:
    """库里没这个人 → 今天返回的是**与密码错误同一个**文案（防用户名枚举）。

    这一支里 `:233 verify_password(body.password, _get_dummy_hash())` 那发假 bcrypt 与
    `:240 record_standalone_event` 的链上留痕都从响应面上看不见，本文件不钉它们。
    """
    ghost = "ghost" + uuid.uuid4().hex[:8]
    resp = client.post(LOGIN, json={"username": ghost, "password": PASSWORD})
    assert resp.status_code == 401, resp.text[:300]
    assert _message(resp) == "用户名或密码错误"


# ─── #3 :372 refresh 的 `where(User.id == uid)` ───
async def test_refresh_after_the_row_was_deleted_is_401(client: TestClient) -> None:
    """`:376` 的 `not user` 那一支**进得去**：refresh 不走 `get_current_user`，
    它自己验签（`:357`），所以行没了照样能打到这条查询。
    """
    victim = _register(client)
    login = client.post(LOGIN, json={"username": victim["username"], "password": PASSWORD})
    refresh_token = _data(login)["refresh_token"]

    await _delete_user(victim["id"])

    resp = client.post(REFRESH, json={"refresh_token": refresh_token})
    assert resp.status_code == 401, f"行被删后 refresh 今天不是 401：{resp.status_code} {resp.text[:300]}"
    assert _message(resp) == "用户不存在或已被禁用"


async def test_refresh_after_account_disabled_is_the_same_401(client: TestClient) -> None:
    """`:376` 的另一侧 `not user.is_active` —— 今天的响应与删行**同一个码、同一句文案**。

    现状，非主张：调用方分不出"被删"与"被禁用"。
    """
    victim = _register(client)
    login = client.post(LOGIN, json={"username": victim["username"], "password": PASSWORD})
    refresh_token = _data(login)["refresh_token"]

    await _write_user(victim["id"], is_active=False)

    resp = client.post(REFRESH, json={"refresh_token": refresh_token})
    assert resp.status_code == 401, resp.text[:300]
    assert _message(resp) == "用户不存在或已被禁用"


def test_refresh_for_a_still_active_user_is_200(client: TestClient) -> None:
    """反向确认上面两条不是"所有 refresh 都 401"：行还在、还活跃 → 200 + 新 access_token。

    没有这条，"refresh 整个坏了"也能让上面两条一起绿。
    """
    victim = _register(client)
    login = client.post(LOGIN, json={"username": victim["username"], "password": PASSWORD})
    data = _data(login)

    body = _data(client.post(REFRESH, json={"refresh_token": data["refresh_token"]}))
    assert set(body) == {"access_token", "token_type"}, sorted(body)
    assert body["token_type"] == "bearer", body


# ─── :396 /auth/me 与 :526 :594 :644 :691 :720 的「by id 查不到」：今天打不到 ───
SHADOWED_BY_GET_CURRENT_USER = [
    ("get", ME, None),
    ("put", PROFILE, {"email": "shadowed@example.com"}),
    ("post", CHANGE_PASSWORD, {"current_password": PASSWORD, "new_password": NEW_PASSWORD}),
    ("post", MFA_SETUP, None),
    ("post", MFA_ENABLE, {"code": "123456"}),
    ("post", MFA_DISABLE, {"current_password": PASSWORD}),
]


@pytest.mark.parametrize(
    "method,path,body",
    SHADOWED_BY_GET_CURRENT_USER,
    ids=["me", "profile", "change-password", "mfa-setup", "mfa-enable", "mfa-disable"],
)
async def test_deleted_user_row_hits_the_deps_face_not_the_endpoints_own_404(
    client: TestClient, method: str, path: str, body: dict | None
) -> None:
    """把简报「分支可达性」那一节的判断落成可执行的形状（六个端点各一条）。

    注册 → 拿真 token → SQL 删掉那行 → 打端点。今天拿到的是 `app/api/deps.py:151` 的
    **401「账号不存在或已被删除」**，而**不是** auth.py 自己那句 404「用户不存在」
    （`:529` `:597` `:647` `:694` `:723`）或 :396 那句 401「用户不存在」——
    `get_current_user` 已经查过库了（`deps.py:144 session.get(User, …)`），行不存在就在
    依赖层收尾，端点里那条 `select(User).where(User.id == …)` 根本不执行。

    所以这六条查询的「查不到」那一支在 HTTP 面上**不可达**，本文件不为它写断言（报告单列）。
    这条断言本身不是空的：谁要是把 deps 那次查库挪走或改掉，这里的 status 或 message 立刻对不上。
    """
    victim = _register(client)
    await _delete_user(victim["id"])

    resp = client.request(method, path, json=body, headers=victim["headers"])
    assert resp.status_code == 401, (
        f"{method.upper()} {path} 今天不是 401：{resp.status_code} {resp.text[:300]}"
    )
    assert _message(resp) == "账号不存在或已被删除", f"{path} 的守门人换了，见本条 docstring"


async def test_disabled_account_token_is_rejected_by_deps_before_profile_queries(
    client: TestClient,
) -> None:
    """`is_active=False` 同样被 deps 挡在端点之前（`deps.py:153`），
    于是 `:526` 那条查询也轮不到执行 —— 记在这里，免得下沉时误以为它有两种失败。
    """
    victim = _register(client)
    await _write_user(victim["id"], is_active=False)

    resp = client.put(PROFILE, json={"email": "later@example.com"}, headers=victim["headers"])
    assert resp.status_code == 401, resp.text[:300]
    assert _message(resp) == "账号已被禁用，请联系管理员"


# ─── #5/#6 :526 :535 PUT /auth/profile ───
async def test_profile_email_change_returns_the_updated_shape_and_actually_writes_the_row(
    client: TestClient, auth_headers: dict
) -> None:
    """`:526` 查到行 + `:535` 查不到冲突 → `:540` 赋值 → 200。

    同时钉响应**键集合**：有更新时是 `{id, username, email, role, is_active}`（`:558`），
    没有更新时换成带 `message` 的另一套形状（`:549`）—— 同一个端点两种形状。
    这条路由没有 `response_model`，契约判据看不见这个分叉，只能靠这里钉。
    """
    new_email = "moved-" + uuid.uuid4().hex[:8] + "@example.com"
    resp = client.put(PROFILE, json={"email": new_email}, headers=auth_headers)
    body = _data(resp)
    assert set(body) == {"id", "username", "email", "role", "is_active"}, sorted(body)
    assert body["email"] == new_email, body
    assert body["username"] == "admin", body
    assert body["is_active"] is True, body

    # 响应说改了不算数：库里那行必须真的换了
    row = await _read_user(body["id"])
    assert row is not None
    assert row["email"] == new_email, f"响应 200 但库里还是 {row['email']}"


async def test_profile_email_taken_by_another_user_is_409(client: TestClient, auth_headers: dict) -> None:
    """`:535` 的冲突那一支 —— 简报的 **M-b** 就打在这里。

    造法全走真实面：注册出"别人"（邮箱已知），admin 把自己换成那个邮箱。
    `users.email` 上有唯一约束（`app/infrastructure/models.py:26`），所以"别人占着这个邮箱"
    造得出来，而"自己占着自己的邮箱"造不出来（M-a 为什么打不死，见报告 §4）。
    """
    other = _register(client)
    uid = _me_id(client, auth_headers)

    resp = client.put(PROFILE, json={"email": other["email"]}, headers=auth_headers)
    assert resp.status_code == 409, f"今天应当 409，实际 {resp.status_code}: {resp.text[:300]}"
    assert _message(resp) == "该邮箱已被其他用户占用"

    row = await _read_user(uid)
    assert row["email"] != other["email"], "409 之后 admin 的邮箱居然被改写了"
    assert (await _read_user(other["id"]))["email"] == other["email"], "409 把别人的行改了"


async def test_profile_write_only_touches_the_callers_own_row(
    client: TestClient, auth_headers: dict
) -> None:
    """`:526`/`:540` 按 `user["id"]` 认人：别人的行一个字都不许动。

    两个用户并存（admin 靠 fixture、另一个靠注册），只换自己的邮箱。
    """
    other = _register(client)
    uid = _me_id(client, auth_headers)

    _data(client.put(PROFILE, json={"email": "only-mine@example.com"}, headers=auth_headers))
    assert (await _read_user(uid))["email"] == "only-mine@example.com"
    assert (await _read_user(other["id"]))["email"] == other["email"], "改到了别人那行"


def test_profile_resubmitting_its_own_stored_email_short_circuits_before_the_query(
    client: TestClient, auth_headers: dict
) -> None:
    """`:533` 的 `body.email != db_user.email` 是 `:535` 的**前门**。

    把库里已经是的那个邮箱再交一遍 → 不发占用查询 → 200 + 带 `message`
    「无更新字段(或字段暂不支持)」的那套形状（`:549`）。

    这条存在的一个理由：简报的 M-a（去掉 `:535` 的 `User.id != user_id`）只有在这支
    能被前门放进查询时才可能被打红；前门在，M-a 就是等价变异（实测见报告 §4）。
    """
    _data(client.put(PROFILE, json={"email": "same-once@example.com"}, headers=auth_headers))

    body = _data(client.put(PROFILE, json={"email": "same-once@example.com"}, headers=auth_headers))
    assert set(body) == {"id", "username", "email", "role", "message"}, sorted(body)
    assert body["message"] == "无更新字段(或字段暂不支持)", body


def test_profile_only_full_name_and_phone_is_silently_ignored(client: TestClient, auth_headers: dict) -> None:
    """`full_name`/`phone` 模型里没有 → 今天**既不 422 也不 400**，静默忽略走「无更新」形状。

    现状，非主张：`:544` 只打一行 `logger.info`，响应里也不回声这两个字段。
    """
    body = _data(client.put(PROFILE, json={"full_name": "张三", "phone": "13800000000"}, headers=auth_headers))
    assert body["message"] == "无更新字段(或字段暂不支持)", body
    assert "full_name" not in body and "phone" not in body, body


async def test_profile_email_is_normalized_before_the_conflict_query(
    client: TestClient, auth_headers: dict
) -> None:
    """`:507` 的校验器把邮箱 `strip().lower()` 了**才**拿去比对，钉住这个大小写口径。

    交 "  Mixed-Case@Example.COM  " → 落库的是去空格小写的版本。
    这条同时是 M-a 的对照面：SQLite 的 `=`（BINARY 排序）与 Python 的 `!=` 同语义，
    所以"自己撞自己"在唯一约束 + 前门短路之下构造不出来。
    """
    body = _data(client.put(PROFILE, json={"email": "  Mixed-Case@Example.COM  "}, headers=auth_headers))
    assert body["email"] == "mixed-case@example.com", body
    row = await _read_user(body["id"])
    assert row["email"] == "mixed-case@example.com", row


def test_profile_rejects_a_malformed_email_at_the_schema_layer(client: TestClient, auth_headers: dict) -> None:
    """`:507` 的宽松校验（为 `admin@audit.local` 放行 `.local`）仍然要求 `@` 与 TLD 里的 `.`。

    钉 422 而不是 400/409：这一支在查询**之前**，既不执行 `:526` 也不执行 `:535`。
    """
    resp = client.put(PROFILE, json={"email": "no-at-sign"}, headers=auth_headers)
    assert resp.status_code == 422, resp.text[:300]


def test_profile_local_tld_is_accepted_by_the_lenient_validator(client: TestClient, auth_headers: dict) -> None:
    """与上一条配对：`.local` 这种保留 TLD 今天**能过**（R101-R110 注释就是为它写的）。"""
    body = _data(client.put(PROFILE, json={"email": "ops@host.local"}, headers=auth_headers))
    assert body["email"] == "ops@host.local", body


async def test_profile_mixed_case_stored_email_is_not_a_conflict_under_binary_compare(
    client: TestClient, auth_headers: dict
) -> None:
    """`:536` 的比较是 **字节比较**：库里存着大写邮箱、提交小写形式 → 今天算"改邮箱成功"，不算撞车。

    这条是简报 M-a（去掉 `User.id != user_id`）的**唯一可能的洞**：
    只有当 `:533` 的 Python `!=` 与 `:536` 的 SQL `=` 语义不一致时，
    "自己撞自己"才可能被构造出来。实测两边都是字节比较（`users.email` 建表时
    没有 `COLLATE NOCASE`，SQLite 默认 BINARY；见报告 §4 的 `CreateTable` 输出），
    所以这条在 M-a 之下**照样绿** —— 那正是 M-a 打不死的直接证据，不是断言写空了。
    """
    uid = _me_id(client, auth_headers)
    await _write_user(uid, email="Legacy.Mail@Example.TEST")

    body = _data(client.put(PROFILE, json={"email": "legacy.mail@example.test"}, headers=auth_headers))
    assert body["email"] == "legacy.mail@example.test", body
    assert (await _read_user(uid))["email"] == "legacy.mail@example.test"


def test_profile_is_put_only_so_patch_today_is_405(client: TestClient, auth_headers: dict) -> None:
    """简报的表里写的是 `PATCH /auth/profile`，**代码里是 `@router.put`（`:513`）**。

    今天对同一个路径发 PATCH 得到 405（auth.py 没注册 PATCH 别名）。钉住这条是为了让
    第七刀别顺手把方法改掉：改方法是契约变化，不是分层。
    """
    resp = client.patch(PROFILE, json={"email": "patched@example.com"}, headers=auth_headers)
    assert resp.status_code == 405, f"PATCH 今天不是 405：{resp.status_code} {resp.text[:300]}"


def test_profile_requires_a_body(client: TestClient, auth_headers: dict) -> None:
    """`body: UpdateProfileRequest = Body(...)`（`:516`）—— 不带请求体时今天 422，不是 200。"""
    resp = client.put(PROFILE, headers=auth_headers)
    assert resp.status_code == 422, f"缺 body 今天不是 422：{resp.status_code} {resp.text[:300]}"


# ─── #7 :594 POST /auth/change-password ───
async def test_change_password_success_flips_the_hash_and_reports_the_fixed_message(
    client: TestClient, auth_headers: dict, admin_user: dict
) -> None:
    """`:594` 查到行 → 验密通过 → `:607` 换哈希 → 200「密码修改成功」。

    响应面只有一个 `message` 键（`:610`），钉住键集合；真正的证据是
    "旧口令立刻不能用、新口令能用"，两次 login 都在同一条用例里跑。
    """
    uid = _me_id(client, auth_headers)
    before = await _read_user(uid)

    body = _data(client.post(
        CHANGE_PASSWORD,
        json={"current_password": admin_user["password"], "new_password": NEW_PASSWORD},
        headers=auth_headers,
    ))
    assert set(body) == {"message"}, sorted(body)
    assert body["message"] == "密码修改成功", body

    after = await _read_user(uid)
    assert after["hashed_password"] != before["hashed_password"], "改密 200 但哈希没换"

    old = client.post(LOGIN, json={"username": admin_user["username"], "password": admin_user["password"]})
    assert old.status_code == 401, f"旧口令还能登录：{old.status_code}"
    assert _message(old) == "用户名或密码错误"
    assert client.post(
        LOGIN, json={"username": admin_user["username"], "password": NEW_PASSWORD}
    ).status_code == 200


def test_change_password_wrong_current_is_401_and_leaves_the_password_alone(
    client: TestClient, auth_headers: dict, admin_user: dict
) -> None:
    """`:600` 那一支：401「当前密码错误」，且**不许**把哈希换掉。

    只断状态码的话，"401 但顺手改了密码"这种形状就漏了，所以补一次原口令复验。
    """
    resp = client.post(
        CHANGE_PASSWORD,
        json={"current_password": "not-the-password-at-all", "new_password": NEW_PASSWORD},
        headers=auth_headers,
    )
    assert resp.status_code == 401, resp.text[:300]
    assert _message(resp) == "当前密码错误"

    still = client.post(LOGIN, json={"username": admin_user["username"], "password": admin_user["password"]})
    assert still.status_code == 200, f"401 之后原口令居然不能用了：{still.status_code} {still.text[:200]}"


def test_change_password_refuses_the_same_password_but_only_after_verifying(
    client: TestClient, auth_headers: dict, admin_user: dict
) -> None:
    """`:604` 的 400「新密码不能与当前密码相同」—— 它在 `:600` 的验密**之后**。

    所以拿错的当前密码去交同样的新密码，今天得到的是 401 而不是 400。
    两支都钉住，顺序就钉住了（下沉时把两个检查对调，这两条同时打红）。

    第二个请求里的口令 "Definitely-Wrong-1!" 是**故意**挑成大写开头的：
    `new_password` 的强度校验（`:571` → `validate_password_strength`）跑在路由之前，
    小写版本的 "definitely-wrong-1!" 会在 Pydantic 层就得 422（实测，见报告 §3 的失败记录），
    那样这一支根本没被走到，断言就空了。
    """
    same = client.post(
        CHANGE_PASSWORD,
        json={"current_password": admin_user["password"], "new_password": admin_user["password"]},
        headers=auth_headers,
    )
    assert same.status_code == 400, f"新旧相同今天不是 400：{same.status_code} {same.text[:300]}"
    assert _message(same) == "新密码不能与当前密码相同"

    wrong = client.post(
        CHANGE_PASSWORD,
        json={"current_password": "Definitely-Wrong-1!", "new_password": "Definitely-Wrong-1!"},
        headers=auth_headers,
    )
    assert wrong.status_code == 401, wrong.text[:300]
    assert _message(wrong) == "当前密码错误"


def test_change_password_weak_new_password_is_422_before_any_query(
    client: TestClient, auth_headers: dict, admin_user: dict
) -> None:
    """强度规则挂在 `ChangePasswordRequest._validate_new_password`（`:571`）上 → 422，
    `:594` 那条查询根本不执行。钉住"当前密码对不对根本不参与"这一点。
    """
    resp = client.post(
        CHANGE_PASSWORD,
        json={"current_password": admin_user["password"], "new_password": "short"},
        headers=auth_headers,
    )
    assert resp.status_code == 422, resp.text[:300]


# ─── #8 :644 POST /auth/mfa/setup ───
def test_mfa_setup_returns_secret_and_otpauth_uri_with_the_same_secret_inside(
    client: TestClient, auth_headers: dict
) -> None:
    """`:644` 查到行、MFA 未启用 → 生成密钥、写库、返回三个键。

    `data.secret` 就是**明文基址**（简报说从 URI 里取 `secret=`，响应直接给了同一个值，
    URI 里也必须出现同一个值 —— 两条都断）。
    `qr_code_url` 是 `provisioning_uri` 的别名（`:675`，代码里已标 DEPRECATED）。
    """
    body = _data(client.post(MFA_SETUP, headers=auth_headers))
    assert set(body) == {"secret", "provisioning_uri", "qr_code_url"}, sorted(body)
    assert body["provisioning_uri"].startswith("otpauth://totp/"), body["provisioning_uri"][:80]
    assert body["qr_code_url"] == body["provisioning_uri"]
    assert f"secret={body['secret']}" in body["provisioning_uri"], body


async def test_mfa_setup_persists_an_encrypted_secret_and_does_not_enable_mfa(
    client: TestClient, auth_headers: dict
) -> None:
    """setup 之后库里那行的 `mfa_secret` **不是**明文基址，而 `mfa_enabled` 还没被打开。

    这是 setup/enable 分成两步的全部意义，钉住它免得下沉时把两个端点合并。
    """
    body = _data(client.post(MFA_SETUP, headers=auth_headers))
    row = await _read_user(_me_id(client, auth_headers))
    assert row["mfa_enabled"] is False, "setup 就把 mfa_enabled 打开了，与两步绑定的契约不符"
    assert row["mfa_secret"] is not None and row["mfa_secret"] != body["secret"], (
        "库里存的是明文基址？encrypt_mfa_secret 那一步被跳过了"
    )


def test_mfa_setup_when_already_enabled_is_400(client: TestClient, auth_headers: dict) -> None:
    """`:649` 的「已启用」那一支。造法走真实面：setup → 用 `_hotp` 的码 enable → 再 setup。"""
    secret = _data(client.post(MFA_SETUP, headers=auth_headers))["secret"]
    assert client.post(MFA_ENABLE, json={"code": _current_totp(secret)}, headers=auth_headers).status_code == 200

    resp = client.post(MFA_SETUP, headers=auth_headers)
    assert resp.status_code == 400, f"已启用时 setup 今天不是 400：{resp.status_code} {resp.text[:300]}"
    assert _message(resp) == "MFA已启用，如需重新配置请先禁用"


# ─── #9 :691 POST /auth/mfa/enable ───
def test_mfa_enable_without_setup_is_400(client: TestClient, auth_headers: dict) -> None:
    """`:698`：没有 `mfa_secret` 就拒绝 —— 这一支**在验码之前**，所以合法形状下随便什么码都行。"""
    resp = client.post(MFA_ENABLE, json={"code": "123456"}, headers=auth_headers)
    assert resp.status_code == 400, resp.text[:300]
    assert _message(resp) == "请先调用 /mfa/setup 生成密钥"


@pytest.mark.parametrize("code", ["12345", "abcdef", "1234567"], ids=["short", "letters", "long"])
def test_mfa_enable_code_shape_is_rejected_by_the_schema(
    client: TestClient, auth_headers: dict, code: str
) -> None:
    """`MFAEnableRequest.code` 的 `pattern=r"^\\d{6}$"`（`:621`）→ 422，`:691` 不执行。"""
    resp = client.post(MFA_ENABLE, json={"code": code}, headers=auth_headers)
    assert resp.status_code == 422, f"{code!r} 竟然过了形状校验：{resp.status_code} {resp.text[:200]}"


async def test_mfa_enable_with_a_wrong_code_is_400_and_stays_disabled(
    client: TestClient, auth_headers: dict
) -> None:
    """`:701 verify_totp` 不过 → 400「验证码错误」，且 `mfa_enabled` 不许被打开。"""
    uid = _me_id(client, auth_headers)
    secret = _data(client.post(MFA_SETUP, headers=auth_headers))["secret"]

    resp = client.post(MFA_ENABLE, json={"code": _not_accepted_code(secret)}, headers=auth_headers)
    assert resp.status_code == 400, f"码错今天不是 400：{resp.status_code} {resp.text[:300]}"
    assert _message(resp) == "验证码错误"

    assert (await _read_user(uid))["mfa_enabled"] is False, "码错却把 MFA 打开了"


async def test_mfa_enable_with_the_hotp_code_of_this_step_turns_mfa_on(
    client: TestClient, auth_headers: dict
) -> None:
    """`:704` 那一支：码对 → 200「MFA已启用」+ 库里 `mfa_enabled=True`。

    **依赖 `_hotp`**（见模块 docstring）：这条钉的是"HTTP 面认当步的码"，不钉算法。
    """
    uid = _me_id(client, auth_headers)
    secret = _data(client.post(MFA_SETUP, headers=auth_headers))["secret"]

    body = _data(client.post(MFA_ENABLE, json={"code": _current_totp(secret)}, headers=auth_headers))
    assert body == {"message": "MFA已启用", "mfa_enabled": True}, body

    assert (await _read_user(uid))["mfa_enabled"] is True, "响应说启用了，库里还是 False"


def test_mfa_enable_is_idempotent_and_skips_the_code_check_when_already_enabled(
    client: TestClient, auth_headers: dict
) -> None:
    """`:696` 的幂等那一支：已启用时**连码都不验**，交一个窗口外的码照样 200 同一套响应。

    现状，非主张：这一支与 `:706` 成功那支的响应体一模一样，
    调用方分不出"我刚启用"与"本来就启用"。
    """
    secret = _data(client.post(MFA_SETUP, headers=auth_headers))["secret"]
    first = _data(client.post(MFA_ENABLE, json={"code": _current_totp(secret)}, headers=auth_headers))
    assert first == {"message": "MFA已启用", "mfa_enabled": True}, first

    again = _data(client.post(MFA_ENABLE, json={"code": _not_accepted_code(secret)}, headers=auth_headers))
    assert again == {"message": "MFA已启用", "mfa_enabled": True}, (
        f"已启用时这一支今天不看码；响应变了：{again}"
    )


# ─── #10 :720 POST /auth/mfa/disable ───
async def test_mfa_disable_with_wrong_password_is_401_and_keeps_mfa_enabled(
    client: TestClient, auth_headers: dict
) -> None:
    """`:725` 那一支 —— 简报的 **M-c** 就打在这里（去掉取反后密码错也放行）。

    所以除了 401 那句文案，还必须断"库里 MFA 仍然开着、密钥仍然在"：
    M-c 让 `:728 :729` 那两行写真的执行，只断状态码才抓不住。
    """
    uid = _me_id(client, auth_headers)
    secret = _data(client.post(MFA_SETUP, headers=auth_headers))["secret"]
    assert client.post(MFA_ENABLE, json={"code": _current_totp(secret)}, headers=auth_headers).status_code == 200

    resp = client.post(MFA_DISABLE, json={"current_password": "totally-wrong-pass1!"}, headers=auth_headers)
    assert resp.status_code == 401, f"密码错今天不是 401：{resp.status_code} {resp.text[:300]}"
    assert _message(resp) == "当前密码错误"

    row = await _read_user(uid)
    assert row["mfa_enabled"] is True, "401 但 MFA 已经被关了 —— 验密那道门没起作用"
    assert row["mfa_secret"] is not None, "401 但密钥已经被清了"


async def test_mfa_disable_with_the_right_password_clears_both_columns(
    client: TestClient, auth_headers: dict, admin_user: dict
) -> None:
    """`:728`：密码对 → `mfa_enabled=False` **且** `mfa_secret=None`，200。

    两个字段都断，因为 `:729` 清空密钥这件事只在库里看得见。
    """
    uid = _me_id(client, auth_headers)
    secret = _data(client.post(MFA_SETUP, headers=auth_headers))["secret"]
    assert client.post(MFA_ENABLE, json={"code": _current_totp(secret)}, headers=auth_headers).status_code == 200

    body = _data(client.post(MFA_DISABLE, json={"current_password": admin_user["password"]}, headers=auth_headers))
    assert body == {"message": "MFA已禁用", "mfa_enabled": False}, body

    row = await _read_user(uid)
    assert row["mfa_enabled"] is False and row["mfa_secret"] is None, row


async def test_mfa_disable_on_an_never_enabled_account_still_reports_success(
    client: TestClient, auth_headers: dict, admin_user: dict
) -> None:
    """没启用过 MFA 也能"禁用"成功 —— `:725` 只看密码，不看状态。

    现状，非主张：`mfa_enabled: false` 这句话可能是"我刚关掉"也可能是"本来就没开"，
    响应面分不出来。与 `enable` 的幂等支正好对称。
    """
    uid = _me_id(client, auth_headers)
    body = _data(client.post(MFA_DISABLE, json={"current_password": admin_user["password"]}, headers=auth_headers))
    assert body == {"message": "MFA已禁用", "mfa_enabled": False}, body
    assert (await _read_user(uid))["mfa_secret"] is None


# ─── #11 :757 POST /auth/mfa/verify ───
def _new_user_with_mfa_enabled(client: TestClient) -> dict[str, Any]:
    """真实面造一个"MFA 已启用"的用户：register → setup → enable（用 `_hotp` 的码）。"""
    victim = _register(client)
    secret = _data(client.post(MFA_SETUP, headers=victim["headers"]))["secret"]
    assert client.post(MFA_ENABLE, json={"code": _current_totp(secret)}, headers=victim["headers"]).status_code == 200
    victim["secret"] = secret
    return victim


def _mfa_login_token(client: TestClient, victim: dict[str, Any]) -> str:
    """登录一个已启用 MFA 的账户，拿 `type=mfa_pending` 的临时 token。"""
    body = _data(client.post(LOGIN, json={"username": victim["username"], "password": PASSWORD}))
    assert body["mfa_required"] is True, f"这个账户今天应当被要求 MFA：{body}"
    assert "access_token" not in body, f"启用 MFA 的登录今天不该发正式 token：{sorted(body)}"
    assert set(body) == {"mfa_required", "mfa_token", "user"}, sorted(body)
    return body["mfa_token"]


def test_mfa_verify_full_two_step_flow_returns_the_token_pair(client: TestClient) -> None:
    """`:757` 查到行、活跃、已启用、码对 → 200 + access/refresh + `mfa_required: False`。

    这条同时钉住"登录第一段不发 token、verify 才发"，那是两步流程的全部意义。
    """
    victim = _new_user_with_mfa_enabled(client)
    mfa_token = _mfa_login_token(client, victim)

    body = _data(client.post(MFA_VERIFY, json={
        "mfa_token": mfa_token, "code": _current_totp(victim["secret"])
    }))
    assert set(body) == {"access_token", "refresh_token", "token_type", "mfa_required", "user"}, sorted(body)
    assert body["mfa_required"] is False, body
    assert body["user"]["username"] == victim["username"], body["user"]
    assert body["user"]["mfa_enabled"] is True, body["user"]

    who = client.get(ME, headers={"Authorization": f"Bearer {body['access_token']}"})
    assert _data(who)["id"] == victim["id"], who.text[:300]


def test_mfa_verify_with_a_wrong_code_is_400(client: TestClient) -> None:
    """`:765`：码错 → 400「验证码错误」—— 与 `:761` 的 401 是两支，别混。"""
    victim = _new_user_with_mfa_enabled(client)
    mfa_token = _mfa_login_token(client, victim)

    resp = client.post(MFA_VERIFY, json={
        "mfa_token": mfa_token, "code": _not_accepted_code(victim["secret"])
    })
    assert resp.status_code == 400, f"码错今天不是 400：{resp.status_code} {resp.text[:300]}"
    assert _message(resp) == "验证码错误"


def test_mfa_verify_after_the_mfa_was_turned_off_is_400(client: TestClient) -> None:
    """`:762`：临时 token 还在有效期内，但 MFA 已被关掉 → 400「该用户未启用MFA」。

    路径全程走真实面：登录拿临时 token → `/mfa/disable` → 拿旧 token 来 verify。
    （`create_mfa_temp_token` 默认 5 分钟有效，同一条用例里不会过期。）
    """
    victim = _new_user_with_mfa_enabled(client)
    mfa_token = _mfa_login_token(client, victim)

    assert client.post(MFA_DISABLE, json={"current_password": PASSWORD}, headers=victim["headers"]).status_code == 200

    resp = client.post(MFA_VERIFY, json={"mfa_token": mfa_token, "code": _current_totp(victim["secret"])})
    assert resp.status_code == 400, f"已禁用后 verify 今天不是 400：{resp.status_code} {resp.text[:300]}"
    assert _message(resp) == "该用户未启用MFA"


async def test_mfa_verify_after_the_row_was_deleted_is_401(client: TestClient) -> None:
    """`:760` 的 `not db_user` —— **这一支进得去**（verify 不走 get_current_user，它自己验签）。

    先把 mfa_token 拿到手，再用 SQL 把那行删掉。
    """
    victim = _new_user_with_mfa_enabled(client)
    mfa_token = _mfa_login_token(client, victim)

    await _delete_user(victim["id"])

    resp = client.post(MFA_VERIFY, json={"mfa_token": mfa_token, "code": _current_totp(victim["secret"])})
    assert resp.status_code == 401, f"行被删后今天不是 401：{resp.status_code} {resp.text[:300]}"
    assert _message(resp) == "用户不存在或已禁用"


async def test_mfa_verify_after_the_account_was_disabled_is_the_same_401(client: TestClient) -> None:
    """`:760` 的另一侧 `not db_user.is_active` —— 与删行同一句文案、同一个码（现状，非主张）。"""
    victim = _new_user_with_mfa_enabled(client)
    mfa_token = _mfa_login_token(client, victim)

    await _write_user(victim["id"], is_active=False)

    resp = client.post(MFA_VERIFY, json={"mfa_token": mfa_token, "code": _current_totp(victim["secret"])})
    assert resp.status_code == 401, resp.text[:300]
    assert _message(resp) == "用户不存在或已禁用"


def test_mfa_verify_with_a_bogus_session_token_today_is_a_500_not_the_intended_401(
    client: TestClient,
) -> None:
    """`:748` 那句 401「MFA验证会话已过期，请重新登录」**今天打不到** —— 先被 `:747` 那行日志炸掉。

    实测形状（原文贴在报告 §3/§5）：`{"code":500,"message":"服务暂时不可用,请稍后重试",
    "data":null,"request_id":…,"error_type":"TypeError",…}`。

    链子是：`auth.py:747 logger.warning("MFA验证失败 - 无效临时token: %s", e)`
    → `app/core/logging.py:190 SensitiveDataFilter.filter` 把 `record.msg` **原地**改写
    （`_VALUE_PATTERN` 看见 `token: %s` 就把 `%s` 当值替成 `***REDACTED***`）
    → `record.args` 还留着那一个参数 → `msg % args` 抛
    `TypeError: not all arguments converted during string formatting`
    → `app/middleware/error_boundary.py` 兜成 500。

    **现状，非主张（这是 bug）**：任何进到这个 `except` 的请求（token 过期 / 类型不对 /
    根本不是 JWT）都是 500，`:748` 那一支恒不可达。觉得该修的是另一票；
    修好之后这条要连着改成 401 +「MFA验证会话已过期，请重新登录」。

    它对本票的意义是：`:757` 那条查询在这里**根本没执行**，所以上面几条 verify 用例的
    401/400 不能拿"token 是假的"去造 —— 只有**真 mfa_pending token** 才走得到查询点。
    """
    resp = client.post(MFA_VERIFY, json={"mfa_token": "not-a-real-mfa-token", "code": "123456"})
    assert resp.status_code == 500, (
        f"今天假 token 得到的是 500（`:747` 那行日志把格式化炸了）；"
        f"变成了 {resp.status_code} 说明日志或 error_boundary 改了，本条要重写：{resp.text[:300]}"
    )
    assert _message(resp) == "服务暂时不可用,请稍后重试"
    assert resp.json()["error_type"] == "TypeError", resp.json().keys()


def test_mfa_verify_ignores_the_authorization_header(client: TestClient) -> None:
    """`/mfa/verify` 不挂 `get_current_user` —— 带不带 Authorization 都是同一条路（`:736` 的签名里没有 user）。

    这正是「行被删/被禁用」那一支在这条查询上打得通、而在另外六条上打不通的原因。
    """
    victim = _new_user_with_mfa_enabled(client)
    mfa_token = _mfa_login_token(client, victim)

    anon = client.post(MFA_VERIFY, json={
        "mfa_token": mfa_token, "code": _current_totp(victim["secret"])
    })
    with_own_token = client.post(
        MFA_VERIFY,
        json={"mfa_token": mfa_token, "code": _current_totp(victim["secret"])},
        headers=victim["headers"],
    )
    assert anon.status_code == with_own_token.status_code == 200, (
        f"{anon.status_code} / {with_own_token.status_code}：verify 开始看 Authorization 头了"
    )
