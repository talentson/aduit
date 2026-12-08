"""只读证据台账 API：空表、双向关联、文件状态与路径安全。"""
from __future__ import annotations

import os
import sqlite3
from pathlib import Path

import pytest
from test_workbench_case_preparation_api import preparation_env  # noqa: F401

from auditengine import lib

EVIDENCE_URL = "/api/v1/workbench-cases/{project_id}/evidence"


def _url(env) -> str:
    return EVIDENCE_URL.format(project_id=env["project_id"])


def _get(env):
    response = env["client"].get(_url(env), headers=env["headers"])
    assert response.status_code == 200, response.text
    return response.json()["data"]


def _write_rows(path: Path, header: list[str], rows: list[dict]) -> None:
    lib.write_csv(path, rows, header)


def _evidence_row(evidence_id: str, **values) -> dict:
    row = dict.fromkeys(lib.EVIDENCE_HEADER, "")
    row.update({
        "证据编号": evidence_id,
        "证据名称": f"合成证据{evidence_id}",
        "证明事项": "合成证明事项",
        "完整性": "完整",
        "针对性": "针对合成事项",
        "取得时间": "2026-12-06",
    })
    row.update(values)
    return row


def test_empty_preparation_ledger_is_not_an_error_and_creates_no_records(
    preparation_env,  # noqa: F811
):
    env = preparation_env
    database_path = Path(env["settings"].database_url.removeprefix("sqlite+aiosqlite:///"))

    def operation_count() -> int:
        conn = sqlite3.connect(f"{database_path.as_uri()}?mode=ro", uri=True)
        try:
            return conn.execute(
                "SELECT COUNT(*) FROM workbench_case_operations WHERE project_id = ?",
                (env["project_id"],),
            ).fetchone()[0]
        finally:
            conn.close()

    before_operations = operation_count()
    before = (env["project_dir"] / "证据台账.csv").read_bytes()
    result = _get(env)

    assert result["read_only"] is True
    assert result["stage"] == "准备"
    assert result["ledger_present"] is True
    assert result["records"] == []
    assert result["summary"]["total"] == 0
    assert result["empty_code"] == "preparation_empty"
    assert result["warnings"] == []
    assert (env["project_dir"] / "证据台账.csv").read_bytes() == before
    assert not (env["root"] / "_系统" / "台账.db").exists()
    assert operation_count() == before_operations


def test_evidence_links_file_states_and_both_reference_directions(preparation_env):  # noqa: F811
    env = preparation_env
    project = env["project_dir"]

    items = lib.read_csv(project / "事项清单.csv", lib.ITEM_HEADER)
    items[0]["事项名称"] = "合成招投标事项"
    _write_rows(project / "事项清单.csv", lib.ITEM_HEADER, items)

    _write_rows(project / "问题台账.csv", lib.ISSUE_HEADER, [
        {
            "问题编号": "WT-001",
            "问题标题": "合成合同问题",
            "来源事项": "SX-001",
            "证据编号": "",
        },
        {
            "问题编号": "WT-002",
            "问题标题": "反填证据编号的问题",
            "来源事项": "SX-002",
            "证据编号": "ZJ-006",
        },
    ])

    evidence_dir = project / "03_实施" / "证据"
    evidence_dir.mkdir(parents=True)
    (evidence_dir / "ZJ-001_合同.pdf").write_bytes(b"synthetic pdf")
    (evidence_dir / "ZJ-002_凭证.txt").write_text("synthetic", encoding="utf-8")
    (evidence_dir / "ZJ-007_甲.txt").write_text("a", encoding="utf-8")
    (evidence_dir / "ZJ-007_乙.txt").write_text("b", encoding="utf-8")

    _write_rows(project / "证据台账.csv", lib.EVIDENCE_HEADER, [
        _evidence_row(
            "ZJ-001", 问题编号="WT-001",
            文件路径="03_实施/证据/ZJ-001_合同.pdf", 底稿编号="DG-001",
        ),
        _evidence_row("ZJ-002"),
        _evidence_row("ZJ-003", 问题编号="WT-001", 文件路径="03_实施/证据/ZJ-003_缺失.pdf"),
        _evidence_row("ZJ-004", 文件路径="../outside.pdf"),
        _evidence_row("ZJ-005", 问题编号="WT-404", 完整性="缺失"),
        _evidence_row("ZJ-006"),
        _evidence_row("ZJ-007"),
        _evidence_row("ZJ-008", 文件路径="C:/outside.pdf"),
    ])

    result = _get(env)
    records = {record["id"]: record for record in result["records"]}

    assert records["ZJ-001"]["issue_ids"] == ["WT-001"]
    assert records["ZJ-001"]["issues"][0]["title"] == "合成合同问题"
    assert records["ZJ-001"]["items"][0]["id"] == "SX-001"
    assert records["ZJ-001"]["items"][0]["name"] == "合成招投标事项"
    assert records["ZJ-001"]["workpaper_id"] == "DG-001"
    assert records["ZJ-001"]["file"]["status"] == "present"
    assert records["ZJ-001"]["file"]["path"] == "03_实施/证据/ZJ-001_合同.pdf"

    assert records["ZJ-002"]["file"]["status"] == "present"
    assert records["ZJ-002"]["file"]["source"] == "convention"
    assert records["ZJ-002"]["issue_ids"] == []

    assert records["ZJ-003"]["file"]["status"] == "missing"
    assert records["ZJ-003"]["file"]["path"].endswith("ZJ-003_缺失.pdf")
    assert records["ZJ-004"]["file"]["status"] == "unsafe"
    assert "outside" not in records["ZJ-004"]["file"].get("path", "")
    assert records["ZJ-005"]["issues"][0]["status"] == "missing"
    assert records["ZJ-005"]["file"]["status"] == "unregistered"
    assert records["ZJ-006"]["issue_ids"] == ["WT-002"]
    assert records["ZJ-006"]["items"][0]["id"] == "SX-002"
    assert records["ZJ-007"]["file"]["status"] == "ambiguous"
    assert len(records["ZJ-007"]["file"]["candidates"]) == 2
    assert records["ZJ-008"]["file"]["status"] == "unsafe"

    assert result["summary"]["total"] == 8
    assert result["summary"]["file_present"] == 2
    assert result["summary"]["file_missing"] == 1
    assert result["summary"]["file_unregistered"] == 2
    assert result["summary"]["file_ambiguous"] == 1
    assert result["summary"]["file_unsafe"] == 2
    assert result["summary"]["unresolved_issue_links"] == 1
    assert any(warning["code"] == "ISSUE_NOT_FOUND" for warning in result["warnings"])


def test_malformed_evidence_header_is_not_silently_treated_as_empty(preparation_env):  # noqa: F811
    env = preparation_env
    path = env["project_dir"] / "证据台账.csv"
    path.write_text("证据编号,错误列\nZJ-001,值\n", encoding="utf-8-sig")
    before = path.read_bytes()

    response = env["client"].get(_url(env), headers=env["headers"])

    assert response.status_code == 503, response.text
    assert response.json()["data"]["code"] == "evidence_read_failed"
    assert "证据台账" in response.json()["message"]
    assert str(env["root"]) not in response.text
    assert path.read_bytes() == before


def test_registered_path_symlink_escape_is_rejected(preparation_env, tmp_path):  # noqa: F811
    env = preparation_env
    project = env["project_dir"]
    outside = tmp_path / "outside-evidence"
    outside.mkdir()
    (outside / "secret.pdf").write_bytes(b"outside")
    link = project / "03_实施" / "证据"
    link.mkdir(parents=True)
    try:
        if os.name == "nt":
            import _winapi

            _winapi.CreateJunction(str(outside), str(link / "escape"))
        else:
            (link / "escape").symlink_to(outside, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("当前账户无创建目录联接/符号链接权限")
    _write_rows(project / "证据台账.csv", lib.EVIDENCE_HEADER, [
        _evidence_row("ZJ-001", 文件路径="03_实施/证据/escape/secret.pdf"),
    ])

    result = _get(env)
    assert result["records"][0]["file"]["status"] == "unsafe"
    assert "outside-evidence" not in str(result["records"][0])


def test_business_root_relative_path_cannot_read_another_project(preparation_env):  # noqa: F811
    env = preparation_env
    other = env["root"] / "2099-999_其他项目"
    other.mkdir()
    secret = other / "03_实施" / "证据"
    secret.mkdir(parents=True)
    (secret / "ZJ-001_其他项目.pdf").write_bytes(b"other project")
    relative = f"{other.name}/03_实施/证据/ZJ-001_其他项目.pdf"
    _write_rows(env["project_dir"] / "证据台账.csv", lib.EVIDENCE_HEADER, [
        _evidence_row("ZJ-001", 文件路径=relative),
    ])

    result = _get(env)
    # 不再回退到业务根：当前项目内没有该文件，因此只能是 missing，而非 present。
    assert result["records"][0]["file"]["status"] == "missing"
    assert result["records"][0]["file"]["source"] == "registered"


def test_evidence_endpoint_requires_authentication(preparation_env):  # noqa: F811
    env = preparation_env
    response = env["client"].get(_url(env))
    assert response.status_code == 401
