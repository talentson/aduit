"""同步任务 API 真实逻辑验证 — 消除"假成功/空转"回归测试。

验证点:
  1. stats 初始为空(total=0)而非谎报。
  2. create_sync_task 真实扫描源目录并导入, record_count/imported_tables 为真实非零值。
  3. 导入后 stats 真实聚合(total/completed 递增)。
  4. list/template 端点真实可用。
"""
import json

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_current_user


@pytest.fixture
def client(isolated_settings):
    # `isolated_settings` 不是装饰：本文件历史上**不请求**它，于是 `with TestClient(app)`
    # 会跑真实 lifespan，把 `.env` 指向的开发库当作测试目标库（N57(c) 记的正是这一条）。
    # 后果实测过一次：Phase 2 Task 5 新增 `bid_review_artifacts` 之后，一次全量跑用
    # `create_all(checkfirst=True)` 把这张表建进了开发库，把"data/audit.db md5 不变"
    # 那条门禁判据直接打破（表 0 行、无数据损失，但判据从此不可信）。
    #
    # `app.main` 在 import 时就执行 create_app()，因此这里刻意做成函数级导入：
    #   1) 顶层导入发生在 pytest collection 阶段，早于 tests/conftest.py 设
    #      `LLM_PROVIDER=mock`（conftest.py:35）。在 ENV=production 的机器上，
    #      Phase 1 完成定义 #5 的那道守卫会让整个会话 collection 直接报错。
    #   2) 模块级 create_app() 里的 setup_logging() 会摘掉 root handler，
    #      同会话里靠 caplog 的断言会静默捕不到东西（Task 4 评审记录的仓库级陷阱）。
    # 用 `create_app()` 现场建一个 app，而不是 `from app.main import app` 那个模块级单例：
    # 单例里的数据库句柄绑的是**第一次** import 时的那份 settings，而 `isolated_settings`
    # 每条用例换一个新的临时目录并在 teardown 删掉它 —— 于是第二条用例起
    # `sqlite3.OperationalError: unable to open database file`（实测过，别退回单例）。
    from app.main import create_app

    app = create_app()
    # SYSTEM.EXECUTE 自 2026-11-13 起只给 admin/superadmin（app/core/permissions.py:149），
    # 这条覆盖必须带 role，否则同步任务端点按"无权"403 —— 那是权限层的真实口径，不是测试该绕的坑。
    app.dependency_overrides[get_current_user] = lambda: {
        "id": "test-user", "username": "tester", "role": "admin"
    }
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture(autouse=True)
def clean_sync_tasks(client):
    """每个测试前清空同步任务,避免跨测试/真实 store 状态污染。"""
    r = client.get("/api/v1/sync/tasks", params={"page_size": 100})
    if r.status_code == 200:
        for item in r.json()["data"].get("items", []):
            client.delete(f"/api/v1/sync/tasks/{item['id']}")
    yield


def test_stats_initial_empty(client):
    r = client.get("/api/v1/sync/stats")
    assert r.status_code == 200, r.text
    d = r.json()["data"]
    assert d["total"] == 0
    assert d["completed"] == 0


def test_create_sync_task_real_import(client, tmp_path, monkeypatch):
    from app.services import path_guards

    monkeypatch.setattr(path_guards, "allowed_sync_roots", lambda: [tmp_path])
    src = tmp_path / "src"
    src.mkdir()
    (src / "a.json").write_text(json.dumps([{"x": 1}, {"x": 2}]))
    (src / "b.json").write_text(json.dumps([{"y": "a"}, {"y": "b"}, {"y": "c"}]))
    (src / "ignore.md").write_text("# not structured, skipped by default")

    r = client.post(
        "/api/v1/sync/tasks",
        json={"name": "验证同步", "source_dir": str(src), "data_type": "structured"},
    )
    assert r.status_code == 200, r.text
    d = r.json()["data"]
    # 真实导入: 2 个 json -> 5 行; .md 被 structured 过滤跳过
    assert d["status"] == "completed", d
    assert d["record_count"] == 5, d
    assert d["imported_tables"] == 2, d
    assert d["file_count"] == 2, d
    assert d["source_dir"] == str(src)

    # 任务持久化后可查
    gid = client.get(f"/api/v1/sync/tasks/{d['id']}")
    assert gid.status_code == 200
    assert gid.json()["data"]["record_count"] == 5


def test_stats_after_import(client, tmp_path, monkeypatch):
    from app.services import path_guards

    monkeypatch.setattr(path_guards, "allowed_sync_roots", lambda: [tmp_path])
    src = tmp_path / "src"
    src.mkdir()
    (src / "a.json").write_text(json.dumps([{"k": 1}, {"k": 2}, {"k": 3}]))

    client.post("/api/v1/sync/tasks", json={"source_dir": str(src), "data_type": "structured"})
    s = client.get("/api/v1/sync/stats").json()["data"]
    assert s["total"] >= 1
    assert s["completed"] >= 1
    assert s["success_rate"] > 0
    assert s["today_imports"] >= 3


def test_template_download_real(client):
    r = client.get("/api/v1/sync/template")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/csv")
    body = r.text
    assert "source_dir" in body
    assert "stub" not in body  # 不再是假模板


def test_export_tasks_real(client):
    r = client.get("/api/v1/sync/export-tasks")
    assert r.status_code == 200
    assert "items" in r.json()["data"]
