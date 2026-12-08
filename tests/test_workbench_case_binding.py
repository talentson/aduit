"""Task 2：工作台案卷绑定、根目录安全、授权、幂等与锁的合成测试。

所有业务目录均位于 pytest 的 tmp_path；不读取或复制真实案卷。
"""
from __future__ import annotations

import asyncio
import json
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.security import create_access_token

PROJECT_CODE = "2026-101"
ENTER_URL = "/api/v1/workbench-cases/drill/enter"


def _db_path(settings) -> Path:
    raw = settings.database_url.removeprefix("sqlite+aiosqlite:///")
    return Path(raw)


def _connect(settings) -> sqlite3.Connection:
    con = sqlite3.connect(_db_path(settings), timeout=10)
    con.row_factory = sqlite3.Row
    return con


def _create_user(settings, username: str, role: str = "user") -> tuple[str, str]:
    user_id = f"user-{username}"
    now = datetime.now(UTC).isoformat()
    with _connect(settings) as con:
        con.execute(
            "INSERT OR REPLACE INTO users "
            "(id, username, email, hashed_password, role, is_active, mfa_enabled, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, 1, 0, ?, ?)",
            (user_id, username, f"{username}@example.invalid", "not-used", role, now, now),
        )
    token = create_access_token({"sub": user_id, "role": role}, settings.secret_key)
    return user_id, {"Authorization": f"Bearer {token}"}


def _admin_id_and_headers(settings, auth_headers) -> tuple[str, dict[str, str]]:
    with _connect(settings) as con:
        row = con.execute(
            "SELECT id FROM users WHERE username = ?",
            (settings.default_admin_username,),
        ).fetchone()
    assert row is not None, "管理员尚未初始化"
    return row["id"], auth_headers


def _counts(settings) -> dict[str, int]:
    with _connect(settings) as con:
        return {
            table: con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            for table in ("projects", "workbench_case_bindings", "workbench_case_operations")
        }


@pytest.fixture
def case_env(isolated_settings, client: TestClient, tmp_path: Path, monkeypatch):
    root = tmp_path / "synthetic-drill-root"
    project_dir = root / f"{PROJECT_CODE}_synthetic"
    project_dir.mkdir(parents=True)
    (project_dir / "synthetic-marker.txt").write_text("synthetic only", encoding="utf-8")
    monkeypatch.setattr(isolated_settings, "workbench_case_enabled", True)
    monkeypatch.setattr(isolated_settings, "workbench_case_roots", {"drill": str(root)})
    # 每个 TestClient 有独立事件循环；避免上一用例的 asyncio.Lock 跨循环复用。
    from app.workbench_case import locks as lock_module

    monkeypatch.setattr(lock_module, "_PROJECT_ASYNC_LOCKS", lock_module.KeyedAsyncLock())
    return {"root": root, "project_dir": project_dir, "client": client, "settings": isolated_settings}


def test_settings_defaults_and_json_env_parsing(monkeypatch):
    from app.core.config import Settings

    kwargs = {
        "_env_file": None,
        "env": "test",
        "secret_key": "a-strong-test-secret-without-weak-words-1234567890",
        "default_admin_password": "synthetic-placeholder",
    }
    disabled = Settings(**kwargs)
    assert disabled.workbench_case_enabled is False
    assert disabled.workbench_case_roots == {}

    enabled = Settings(
        **kwargs,
        workbench_case_enabled=True,
        workbench_case_roots=json.dumps({"drill": "D:/synthetic-root"}),
    )
    assert enabled.workbench_case_enabled is True
    assert enabled.workbench_case_roots == {"drill": "D:/synthetic-root"}

    monkeypatch.setenv("WORKBENCH_CASE_ROOTS", "drill=D:/synthetic-root;second=E:/synthetic-two")
    # kwargs 不含该字段，因此这里专门验证 EnvSettingsSource 的真实环境变量解析。
    parsed_env = Settings(**kwargs)
    assert parsed_env.workbench_case_roots == {
        "drill": "D:/synthetic-root", "second": "E:/synthetic-two",
    }


def test_project_resolution_rejects_unknown_invalid_duplicate_and_missing_root(case_env):
    from app.workbench_case.paths import (
        CasePathError,
        InvalidProjectPathError,
        resolve_project_directory,
    )

    settings = case_env["settings"]
    resolved = resolve_project_directory(settings, "drill", PROJECT_CODE)
    assert resolved.project_dir == case_env["project_dir"].resolve()
    assert resolved.relative_dir == case_env["project_dir"].name

    for root_key in ("unknown", "../drill", "a/b", ""):
        with pytest.raises(CasePathError):
            resolve_project_directory(settings, root_key, PROJECT_CODE)

    for code in ("2026-102", f"{PROJECT_CODE}_../escape", f"/absolute/{PROJECT_CODE}", ".."):
        with pytest.raises(InvalidProjectPathError):
            resolve_project_directory(settings, "drill", code)

    second = case_env["root"] / f"{PROJECT_CODE}_second"
    second.mkdir()
    with pytest.raises(InvalidProjectPathError, match="唯一"):
        resolve_project_directory(settings, "drill", PROJECT_CODE)
    second.rmdir()

    missing_root = case_env["root"].parent / "missing-root"
    settings.workbench_case_roots = {"drill": str(missing_root)}
    with pytest.raises(InvalidProjectPathError):
        resolve_project_directory(settings, "drill", PROJECT_CODE)


def test_stored_relative_directory_rejects_absolute_parent_and_link_escape(case_env, tmp_path):
    from app.workbench_case.paths import CasePathError, resolve_binding_directory

    settings = case_env["settings"]
    for relative in ("../outside", "/absolute", "C:/absolute", f"{PROJECT_CODE}_synthetic/../../x"):
        with pytest.raises(CasePathError):
            resolve_binding_directory(settings, "drill", relative)

    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "synthetic-outside-marker.txt").write_text("outside", encoding="utf-8")
    link = case_env["root"] / f"{PROJECT_CODE}_link"
    link_error = None
    try:
        link.symlink_to(outside, target_is_directory=True)
    except OSError as exc:
        link_error = exc
        if hasattr(__import__("_winapi"), "CreateJunction"):
            # Windows 普通账号可能无 symlink 权限；目录联接不需要该权限，仍真实测试逃逸解析。
            import _winapi

            try:
                _winapi.CreateJunction(str(outside), str(link))
            except OSError as junction_exc:
                link_error = junction_exc
    if not link.is_dir() or not (link / "synthetic-outside-marker.txt").is_file():
        pytest.skip(f"当前环境无法构造可解析的目录链接（非安全断言通过）：{link_error}")
    with pytest.raises(CasePathError, match="逃逸|根"):
        resolve_binding_directory(settings, "drill", link.name)


def test_internal_preparation_link_cannot_escape_bound_project(case_env, tmp_path):
    from app.workbench_case.paths import CasePathError, resolve_binding_directory

    settings = case_env["settings"]
    project_dir = case_env["project_dir"]
    outside = tmp_path / "outside-preparation"
    outside.mkdir()
    link = project_dir / "02_准备"
    if link.exists():
        pytest.skip("该夹具已存在真实准备目录，不覆盖")
    link_error = None
    try:
        link.symlink_to(outside, target_is_directory=True)
    except OSError as exc:
        link_error = exc
        if hasattr(__import__("_winapi"), "CreateJunction"):
            import _winapi
            try:
                _winapi.CreateJunction(str(outside), str(link))
            except OSError as junction_exc:
                link_error = junction_exc
    if not link.is_dir():
        pytest.skip(f"当前环境无法构造内部目录链接：{link_error}")
    with pytest.raises(CasePathError, match="02_准备.*逃逸"):
        resolve_binding_directory(settings, "drill", project_dir.name)


def test_enter_creates_once_reuses_and_never_copies_case_files(case_env, auth_headers):
    client = case_env["client"]
    settings = case_env["settings"]
    before = sorted(p.relative_to(case_env["root"]).as_posix() for p in case_env["root"].rglob("*"))

    first = client.post(ENTER_URL, headers=auth_headers)
    assert first.status_code == 200, first.text
    assert first.json()["code"] == 0
    first_data = first.json()["data"]
    assert first_data["created"] is True
    assert first_data["project_code"] == PROJECT_CODE
    assert first_data["root_key"] == "drill"
    assert first_data["relative_dir"] == case_env["project_dir"].name
    assert first_data["project_name"].startswith("2026-101")
    assert "隔离演练" in first_data["project_name"]
    assert "演练" in first_data["description"]
    project_id = first_data["project_id"]

    second = client.post(
        ENTER_URL,
        headers=auth_headers,
        json={"project_code": PROJECT_CODE},
    )
    assert second.status_code == 200, second.text
    second_data = second.json()["data"]
    assert second_data["created"] is False
    assert second_data["project_id"] == project_id
    assert _counts(settings)["projects"] == 1
    assert _counts(settings)["workbench_case_bindings"] == 1

    binding = client.get(f"/api/v1/workbench-cases/{project_id}/binding", headers=auth_headers)
    assert binding.status_code == 200, binding.text
    assert binding.json()["data"]["project_id"] == project_id
    assert binding.json()["data"]["version"] == 1

    after = sorted(p.relative_to(case_env["root"]).as_posix() for p in case_env["root"].rglob("*"))
    assert after == before, "进入项目不得在案卷根中创建或复制文件"


def test_enter_and_binding_authentication_authorization_and_404(
    case_env, auth_headers, tmp_path
):
    client = case_env["client"]
    settings = case_env["settings"]
    owner_id, owner_headers = _create_user(settings, "case-owner")
    intruder_id, intruder_headers = _create_user(settings, "case-intruder")
    super_id, super_headers = _create_user(settings, "case-super", "superadmin")

    assert client.post(ENTER_URL).status_code == 401
    assert client.get("/api/v1/workbench-cases/not-bound/binding").status_code == 401

    entered = client.post(ENTER_URL, headers=owner_headers, json={"project_code": PROJECT_CODE})
    assert entered.status_code == 200, entered.text
    data = entered.json()["data"]
    project_id = data["project_id"]
    assert data["created_by"] == owner_id

    assert client.get(
        f"/api/v1/workbench-cases/{project_id}/binding", headers=intruder_headers
    ).status_code == 403
    repeated = client.post(ENTER_URL, headers=intruder_headers, json={"project_code": PROJECT_CODE})
    assert repeated.status_code == 403, repeated.text

    assert client.get(
        f"/api/v1/workbench-cases/{project_id}/binding", headers=auth_headers
    ).status_code == 200
    assert client.get(
        f"/api/v1/workbench-cases/{project_id}/binding", headers=super_headers
    ).status_code == 200
    assert client.post(ENTER_URL, headers=auth_headers).status_code == 200
    assert client.get(
        "/api/v1/workbench-cases/does-not-exist/binding", headers=owner_headers
    ).status_code == 404

    # 未绑定的普通项目也必须是 404，不能泄露或伪造案卷产物。
    now = datetime.now(UTC).isoformat()
    with _connect(settings) as con:
        con.execute(
            "INSERT INTO projects (id, name, description, status, created_by, created_at, updated_at) "
            "VALUES ('ordinary-project', 'ordinary', '', 'draft', ?, ?, ?)",
            (owner_id, now, now),
        )
    assert client.get(
        "/api/v1/workbench-cases/ordinary-project/binding", headers=owner_headers
    ).status_code == 404


def test_idempotent_replay_does_not_bypass_current_binding_acl(case_env):
    client = case_env["client"]
    settings = case_env["settings"]
    owner_id, owner_headers = _create_user(settings, "idem-owner")
    admin_id, admin_headers = _create_user(settings, "idem-admin", "admin")
    assert owner_id and admin_id

    entered = client.post(ENTER_URL, headers=owner_headers)
    assert entered.status_code == 200, entered.text
    project_id = entered.json()["data"]["project_id"]
    replay_headers = {**admin_headers, "Idempotency-Key": "admin-enter-key"}
    assert client.post(ENTER_URL, headers=replay_headers).status_code == 200

    with _connect(settings) as con:
        con.execute("UPDATE users SET role = 'user' WHERE id = ?", (admin_id,))

    denied = client.post(ENTER_URL, headers=replay_headers)
    assert denied.status_code == 403, denied.text
    assert client.get(
        f"/api/v1/workbench-cases/{project_id}/binding", headers=admin_headers
    ).status_code == 403


def test_idempotent_replay_requires_live_binding_and_project(case_env, auth_headers):
    client = case_env["client"]
    settings = case_env["settings"]
    headers = {**auth_headers, "Idempotency-Key": "delete-then-replay-key"}
    first = client.post(ENTER_URL, headers=headers)
    assert first.status_code == 200, first.text
    project_id = first.json()["data"]["project_id"]

    with _connect(settings) as con:
        fk_enabled = con.execute("PRAGMA foreign_keys").fetchone()[0]
        if fk_enabled:
            con.execute("PRAGMA foreign_keys = OFF")
        con.execute("DELETE FROM workbench_case_bindings WHERE project_id = ?", (project_id,))
        con.execute("DELETE FROM projects WHERE id = ?", (project_id,))
        con.commit()

    response = client.post(ENTER_URL, headers=headers)
    assert response.status_code in (404, 409), response.text
    assert project_id not in response.text
    assert response.status_code != 200


def test_replay_rejects_orphan_binding_before_returning_old_project(case_env, auth_headers):
    client = case_env["client"]
    settings = case_env["settings"]
    headers = {**auth_headers, "Idempotency-Key": "orphan-binding-replay-key"}
    first = client.post(ENTER_URL, headers=headers)
    assert first.status_code == 200, first.text
    project_id = first.json()["data"]["project_id"]

    with _connect(settings) as con:
        con.execute("PRAGMA foreign_keys = OFF")
        con.execute("DELETE FROM projects WHERE id = ?", (project_id,))
        con.commit()
        assert con.execute(
            "SELECT COUNT(*) FROM workbench_case_bindings WHERE project_id = ?", (project_id,)
        ).fetchone()[0] == 1

    response = client.post(ENTER_URL, headers=headers)
    assert response.status_code in (404, 409), response.text
    assert project_id not in response.text


def test_enter_conflicts_when_bound_project_directory_changes(case_env, auth_headers, tmp_path):
    client = case_env["client"]
    settings = case_env["settings"]
    first = client.post(ENTER_URL, headers=auth_headers)
    assert first.status_code == 200, first.text

    old_dir = case_env["project_dir"]
    archived = tmp_path / "archived-original"
    old_dir.rename(archived)
    replacement = case_env["root"] / "2026-101_replacement"
    replacement.mkdir()

    response = client.post(ENTER_URL, headers=auth_headers)
    assert response.status_code == 409, response.text
    assert _counts(settings)["projects"] == 1
    assert _counts(settings)["workbench_case_bindings"] == 1


def test_invalid_root_and_project_code_are_rejected(case_env, auth_headers):
    client = case_env["client"]
    for url in (
        "/api/v1/workbench-cases/not-configured/enter",
        "/api/v1/workbench-cases/../drill/enter",
    ):
        response = client.post(url, headers=auth_headers, json={"project_code": PROJECT_CODE})
        # 未开放任意 root_key 的浏览器入口：未知路由/规范化后的地址均不得进入。
        assert response.status_code in (404, 405), response.text

    for code in ("2026-102", "../escape", "/absolute/path"):
        response = client.post(ENTER_URL, headers=auth_headers, json={"project_code": code})
        assert response.status_code in (400, 404), response.text
    path_body = client.post(ENTER_URL, headers=auth_headers, json={"path": "D:/must-not-be-accepted"})
    assert path_body.status_code == 422, path_body.text
    root_body = client.post(ENTER_URL, headers=auth_headers, json={"root_key": "drill"})
    assert root_body.status_code == 422, root_body.text
    assert _counts(case_env["settings"])["workbench_case_bindings"] == 0


def test_disabled_workbench_returns_404(case_env, auth_headers, monkeypatch):
    monkeypatch.setattr(case_env["settings"], "workbench_case_enabled", False)
    response = case_env["client"].post(ENTER_URL, headers=auth_headers)
    assert response.status_code == 404


def test_concurrent_enter_creates_exactly_one_project_and_binding(case_env, auth_headers):
    client = case_env["client"]
    settings = case_env["settings"]
    workers = 6
    barrier = threading.Barrier(workers)

    def enter(_index: int):
        barrier.wait(timeout=10)
        return client.post(ENTER_URL, headers=auth_headers, json={"project_code": PROJECT_CODE})

    with ThreadPoolExecutor(max_workers=workers) as pool:
        responses = list(pool.map(enter, range(workers)))

    assert all(r.status_code == 200 for r in responses), [r.text for r in responses if r.status_code != 200]
    project_ids = {r.json()["data"]["project_id"] for r in responses}
    assert len(project_ids) == 1
    assert _counts(settings)["projects"] == 1
    assert _counts(settings)["workbench_case_bindings"] == 1


def test_concurrent_enter_commits_before_lock_release(case_env, auth_headers):
    """外层依赖提交被故意延迟时，锁内提交仍必须让后入者看见首个绑定。"""
    from app.api.deps import get_db_transaction
    from app.core.container import get_container

    client = case_env["client"]
    db = get_container().database()

    async def delayed_outer_commit():
        async with db.transaction() as session:
            yield session
            # 模拟端点返回后、依赖上下文退出前的提交延迟。
            await asyncio.sleep(0.4)

    client.app.dependency_overrides[get_db_transaction] = delayed_outer_commit
    barrier = threading.Barrier(2)

    def enter():
        barrier.wait(timeout=10)
        return client.post(ENTER_URL, headers=auth_headers)

    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(pool.map(lambda _: enter(), range(2)))
    finally:
        client.app.dependency_overrides.pop(get_db_transaction, None)

    assert all(r.status_code == 200 for r in responses), [r.text for r in responses]
    ids = {r.json()["data"]["project_id"] for r in responses}
    assert len(ids) == 1
    assert _counts(case_env["settings"])["projects"] == 1
    assert _counts(case_env["settings"])["workbench_case_bindings"] == 1


def test_enter_idempotency_key_and_operation_audit_metadata(case_env, auth_headers):
    client = case_env["client"]
    settings = case_env["settings"]
    headers = {**auth_headers, "Idempotency-Key": "synthetic-enter-key"}

    first = client.post(ENTER_URL, headers=headers)
    second = client.post(ENTER_URL, headers=headers)
    assert first.status_code == second.status_code == 200
    assert first.json()["data"] == second.json()["data"]

    with _connect(settings) as con:
        idem = con.execute(
            "SELECT actor, idempotency_key, action, request_hash, response_json, status "
            "FROM workbench_case_idempotency"
        ).fetchall()
        operations = con.execute(
            "SELECT actor, action, result, project_id, metadata_json FROM workbench_case_operations"
        ).fetchall()
    assert len(idem) == 1
    assert idem[0]["idempotency_key"] == "synthetic-enter-key"
    assert idem[0]["status"] == "succeeded"
    assert len(idem[0]["request_hash"]) == 64
    assert json.loads(idem[0]["response_json"])["project_id"] == first.json()["data"]["project_id"]
    assert operations
    assert all(row["actor"] and row["action"] and row["result"] for row in operations)
    assert all(row["project_id"] for row in operations)
    serialized = json.dumps([dict(row) for row in operations], ensure_ascii=False)
    assert "synthetic-enter-key" not in serialized
    assert "synthetic-marker" not in serialized


async def test_idempotency_replay_hash_conflict_and_sensitive_metadata_redaction(tmp_path):
    from app.workbench_case.audit import record_operation
    from app.workbench_case.idempotency import (
        IdempotencyConflict,
        find_idempotent,
        fingerprint_request,
        save_idempotent,
    )

    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'service.db'}")
    Session = async_sessionmaker(engine, expire_on_commit=False)
    async with engine.begin() as conn:
        from app.infrastructure.models import Base

        await conn.run_sync(Base.metadata.create_all)

    request_hash = fingerprint_request("synthetic-action", {"project_code": PROJECT_CODE})
    async with Session() as session:
        assert await find_idempotent(
            session, actor="actor-1", key="key-1", action="synthetic-action", request_hash=request_hash
        ) is None
        await save_idempotent(
            session,
            actor="actor-1",
            key="key-1",
            action="synthetic-action",
            request_hash=request_hash,
            response={"ok": True},
            status="succeeded",
        )
        await session.commit()

    async with Session() as session:
        replay = await find_idempotent(
            session, actor="actor-1", key="key-1", action="synthetic-action", request_hash=request_hash
        )
        assert replay is not None
        assert json.loads(replay.response_json) == {"ok": True}
        with pytest.raises(IdempotencyConflict):
            await find_idempotent(
                session, actor="actor-1", key="key-1", action="synthetic-action",
                request_hash="0" * 64,
            )
        await record_operation(
            session,
            actor="actor-1",
            action="synthetic-action",
            result="succeeded",
            metadata={"project_code": PROJECT_CODE, "password": "MUST-NOT-BE-STORED", "body": "MUST-NOT-BE-STORED"},
        )
        await session.commit()
        raw = await session.execute(__import__("sqlalchemy").text(
            "SELECT metadata_json FROM workbench_case_operations"
        ))
        metadata_raw = raw.scalar_one()
        assert "MUST-NOT-BE-STORED" not in metadata_raw
        assert "[REDACTED]" in metadata_raw
    await engine.dispose()


def test_keyed_async_and_sync_locks_serialize_same_key_only():
    from app.workbench_case.locks import KeyedAsyncLock, KeyedSyncLock

    async def exercise_async():
        lock = KeyedAsyncLock()
        active = 0
        maximum = 0

        async def worker():
            nonlocal active, maximum
            async with lock.for_key("project-1"):
                active += 1
                maximum = max(maximum, active)
                await asyncio.sleep(0.01)
                active -= 1

        await asyncio.gather(*(worker() for _ in range(5)))
        assert maximum == 1

    asyncio.run(exercise_async())

    lock = KeyedSyncLock()
    active = 0
    maximum = 0
    guard = threading.Lock()
    barrier = threading.Barrier(4)

    def worker():
        nonlocal active, maximum
        barrier.wait(timeout=10)
        with lock.for_key("project-1"):
            with guard:
                active += 1
                maximum = max(maximum, active)
            time.sleep(0.01)
            with guard:
                active -= 1

    threads = [threading.Thread(target=worker) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)
        assert not thread.is_alive()
    assert maximum == 1
