"""Task 4：准备文书渲染、真实门禁、WARN 接受与恢复的合成 API 测试。

所有案卷均位于 pytest tmp_path；测试数据全部为最小合成内容，不包含附录 A
的单位、人员、日期或正文，也不访问真实业务根。
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from docx import Document

from app.core.security import create_access_token

PROJECT_CODE = "2026-101"
API = "/api/v1/workbench-cases"
DOCUMENTS = {
    "audit_notice": "02_准备/审计通知书.md",
    "implementation_plan": "02_准备/审计实施方案.md",
    "data_notice": "02_准备/提供资料通知书.md",
    "handover": "02_准备/资料交接台账.md",
    "commitment": "02_准备/被审计单位承诺书.md",
}
MARKER = "演练样本·非真实文书"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_md(project_dir: Path, relative: str, title: str) -> Path:
    path = project_dir / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        f"---\n文书类型: {title}\n---\n# {title}\n\n"
        "合成说明：仅用于自动化测试。\n\n"
        "| 合成栏目 | 合成值 |\n|---|---|\n| 测试项 | 最小值 |\n",
        encoding="utf-8",
    )
    return path


def all_md_hashes(project_dir: Path) -> dict[str, str]:
    return {relative: sha256(project_dir / relative) for relative in DOCUMENTS.values()}


def docx_text(path: Path) -> str:
    doc = Document(str(path))
    parts = [p.text for p in doc.paragraphs]
    for table in doc.tables:
        for row in table.rows:
            parts.extend(cell.text for cell in row.cells)
    return "\n".join(parts)


def connect(settings) -> sqlite3.Connection:
    raw = settings.database_url.removeprefix("sqlite+aiosqlite:///")
    con = sqlite3.connect(raw, timeout=10)
    con.row_factory = sqlite3.Row
    return con


def create_user(settings, username: str, role: str = "user") -> tuple[str, dict[str, str]]:
    user_id = f"user-{username}"
    now = datetime.now(UTC).isoformat()
    with connect(settings) as con:
        con.execute(
            "INSERT OR REPLACE INTO users "
            "(id, username, email, hashed_password, role, is_active, mfa_enabled, created_at, updated_at) "
            "VALUES (?, ?, ?, 'not-used', ?, 1, 0, ?, ?)",
            (user_id, username, f"{username}@example.invalid", role, now, now),
        )
    token = create_access_token({"sub": user_id, "role": role}, settings.secret_key)
    return user_id, {"Authorization": f"Bearer {token}"}


@pytest.fixture
def case_env(isolated_settings, client: TestClient, auth_headers, tmp_path: Path, monkeypatch):
    from app.workbench_case import locks as lock_module

    root = tmp_path / "synthetic-root"
    project_dir = root / f"{PROJECT_CODE}_synthetic"
    project_dir.mkdir(parents=True)
    monkeypatch.setattr(isolated_settings, "workbench_case_enabled", True)
    monkeypatch.setattr(isolated_settings, "workbench_case_roots", {"drill": str(root)})
    monkeypatch.setattr(lock_module, "_PROJECT_ASYNC_LOCKS", lock_module.KeyedAsyncLock())

    entered = client.post(f"{API}/drill/enter", headers=auth_headers)
    assert entered.status_code == 200, entered.text
    project_id = entered.json()["data"]["project_id"]

    # 文书与门禁路由由 app.api.v1.router 统一挂载；重复 include 会造成不稳定匹配。
    for key, relative in DOCUMENTS.items():
        write_md(project_dir, relative, f"合成文书 {key}")
    return {
        "client": client,
        "headers": auth_headers,
        "settings": isolated_settings,
        "root": root,
        "project_dir": project_dir,
        "project_id": project_id,
    }


def render_request(env, hashes: dict[str, str] | None = None):
    return env["client"].post(
        f"{API}/{env['project_id']}/prepare/documents/render",
        headers=env["headers"],
        json={"expected_md_hashes": hashes if hashes is not None else all_md_hashes(env["project_dir"])},
    )


def test_render_all_five_marks_body_and_is_idempotent(case_env):
    env = case_env
    first = render_request(env)
    assert first.status_code == 200, first.text
    data = first.json()["data"]
    assert data["status"] == "complete", data["documents"]
    assert len(data["documents"]) == 5
    assert {item["document"] for item in data["documents"]} == set(DOCUMENTS)
    assert set(data["md_hashes"]) == set(DOCUMENTS.values())
    assert len(data["changed_files"]) == 5

    for item in data["documents"]:
        assert item["status"] in {"rendered", "unchanged"}
        assert item["marker_verified"] is True
        assert item["size"] > 0
        assert len(item["sha256"]) == 64
        md_path = env["project_dir"] / item["md_path"]
        docx_path = env["project_dir"] / item["docx_path"]
        assert md_path.is_file() and docx_path.is_file()
        assert MARKER in md_path.read_text(encoding="utf-8")
        text = docx_text(docx_path)
        assert MARKER in text
        assert "合成栏目" in text or "最小值" in text
        assert item["sha256"] == sha256(docx_path)

    # 用首次响应的新哈希再次渲染；标识不得在 Markdown 或 DOCX 中重复插入。
    second = render_request(env, data["md_hashes"])
    assert second.status_code == 200, second.text
    second_data = second.json()["data"]
    assert second_data["status"] == "complete", second_data["documents"]
    assert second_data["changed_files"] == []
    for relative in DOCUMENTS.values():
        assert (env["project_dir"] / relative).read_text(encoding="utf-8").count(MARKER) == 1
    for item in second_data["documents"]:
        text = docx_text(env["project_dir"] / item["docx_path"])
        assert text.count(MARKER) == 1
