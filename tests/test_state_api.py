"""MT-5 — 项目状态同步 API 测试。"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


# ─── sync_state.py 单元测试 ───

def test_parse_state_md_extracts_versions():
    """解析 STATE.md 应提取出版本号。"""
    from scripts.sync_state import parse_state_md

    state_file = Path(__file__).resolve().parent.parent / ".planning" / "STATE.md"
    if not state_file.exists():
        pytest.skip("STATE.md 不存在")
    content = state_file.read_text(encoding="utf-8")
    state = parse_state_md(content)

    assert state["backend_version"] != ""
    assert state["frontend_version"] != ""
    assert "v" not in state["backend_version"]  # 只保留数字版本号


def test_parse_state_md_extracts_phases():
    """解析 STATE.md 应提取出阶段进度。"""
    from scripts.sync_state import parse_state_md

    state_file = Path(__file__).resolve().parent.parent / ".planning" / "STATE.md"
    if not state_file.exists():
        pytest.skip("STATE.md 不存在")
    content = state_file.read_text(encoding="utf-8")
    state = parse_state_md(content)

    phases = state["phases"]
    assert isinstance(phases, list)
    assert len(phases) > 0
    # 每个阶段应有必要字段
    for p in phases:
        assert "phase" in p
        assert "name" in p
        assert "completed" in p


def test_parse_state_md_extracts_risks():
    """解析 STATE.md 应提取出风险列表。"""
    from scripts.sync_state import parse_state_md

    state_file = Path(__file__).resolve().parent.parent / ".planning" / "STATE.md"
    if not state_file.exists():
        pytest.skip("STATE.md 不存在")
    content = state_file.read_text(encoding="utf-8")
    state = parse_state_md(content)

    risks = state["risks"]
    assert isinstance(risks, list)
    assert len(risks) > 0
    for r in risks:
        assert "risk" in r
        assert "resolved" in r


def test_sync_state_creates_snapshot(tmp_path):
    """sync_state 应生成 JSON 快照文件。"""
    from scripts.sync_state import sync_state

    state_file = Path(__file__).resolve().parent.parent / ".planning" / "STATE.md"
    if not state_file.exists():
        pytest.skip("STATE.md 不存在")

    # 使用临时目录作为快照输出
    import scripts.sync_state as mod
    original_snapshot = mod.SNAPSHOT_FILE
    mod.SNAPSHOT_FILE = tmp_path / "state_snapshot.json"
    try:
        result = sync_state(state_file)
        assert "synced_at" in result
        assert "backend_version" in result
        assert (tmp_path / "state_snapshot.json").exists()
        # 验证是合法 JSON
        loaded = json.loads((tmp_path / "state_snapshot.json").read_text(encoding="utf-8"))
        assert loaded["backend_version"] == result["backend_version"]
    finally:
        mod.SNAPSHOT_FILE = original_snapshot


def test_sync_state_file_not_found():
    """STATE.md 不存在时应抛出 FileNotFoundError。"""
    from scripts.sync_state import sync_state

    with pytest.raises(FileNotFoundError):
        sync_state(Path("/nonexistent/STATE.md"))


# ─── API 端点测试 ───

def test_state_current_requires_auth(client):
    """/state/current 不带 token 必须 401。"""
    r = client.get("/api/v1/state/current")
    assert r.status_code == 401


def test_state_current(client, auth_headers):
    """/state/current 返回解析后的项目状态。"""
    r = client.get("/api/v1/state/current", headers=auth_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["code"] == 0
    data = body["data"]
    assert "backend_version" in data
    assert "frontend_version" in data
    assert "phases" in data
    assert "risks" in data
    assert "read_ms" in data


def test_state_metrics_requires_auth(client):
    """/state/metrics 不带 token 必须 401。"""
    r = client.get("/api/v1/state/metrics")
    assert r.status_code == 401


def test_state_metrics(client, auth_headers):
    """/state/metrics 返回关键指标。"""
    r = client.get("/api/v1/state/metrics", headers=auth_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["code"] == 0
    data = body["data"]
    assert "backend_version" in data
    assert "phase_progress" in data
    assert "task_progress" in data
    assert "risks" in data
    # 阶段进度结构
    pp = data["phase_progress"]
    assert "total" in pp
    assert "completed" in pp
    assert "pending" in pp
    assert pp["total"] >= pp["completed"]


def test_state_sync_requires_auth(client):
    """/state/sync POST 不带 token 必须 401。"""
    r = client.post("/api/v1/state/sync")
    assert r.status_code == 401


def test_state_sync(client, auth_headers):
    """/state/sync 触发同步并返回快照。"""
    r = client.post("/api/v1/state/sync", headers=auth_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["code"] == 0
    data = body["data"]
    assert data["synced"] is True
    assert "snapshot_path" in data
    assert "backend_version" in data
