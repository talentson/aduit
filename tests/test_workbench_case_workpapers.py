"""只读底稿清单、受控预览和下载 API。"""
from __future__ import annotations

import sqlite3
from pathlib import Path

from test_workbench_case_preparation_api import preparation_env  # noqa: F401

from auditengine import lib

BASE = "/api/v1/workbench-cases/{project_id}/workpapers"


def _url(env, suffix: str = "") -> str:
    return BASE.format(project_id=env["project_id"]) + suffix


def _get(env, suffix: str = "", **params):
    return env["client"].get(_url(env, suffix), params=params, headers=env["headers"])


def _issue(issue_id: str, workpaper_id: str, **values) -> dict:
    row = dict.fromkeys(lib.ISSUE_HEADER, "")
    row.update({
        "问题编号": issue_id,
        "问题标题": f"合成问题{issue_id}",
        "底稿编号": workpaper_id,
        "证据编号": "ZJ-001",
        "流转状态": "组长复核",
        "整改状态": "整改中",
        "复核留痕路径": "03_实施/底稿/review.md",
    })
    row.update(values)
    return row


def _write_issues(project: Path, rows: list[dict]) -> None:
    lib.write_csv(project / "问题台账.csv", rows, lib.ISSUE_HEADER)


def test_empty_workpaper_directory_is_explicit_and_read_only(preparation_env):  # noqa: F811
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
    response = _get(env)
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["read_only"] is True
    assert data["files"] == []
    assert data["groups"] == []
    assert data["summary"]["total_files"] == 0
    assert data["empty_code"] == "no_supported_files"
    assert operation_count() == before_operations


def test_groups_formats_issues_evidence_and_missing_registrations(preparation_env):  # noqa: F811
    env = preparation_env
    project = env["project_dir"]
    directory = project / "03_实施" / "底稿"
    directory.mkdir(parents=True)
    (directory / "DG-001_合同问题.md").write_text("# 合成底稿\n", encoding="utf-8")
    (directory / "DG-001_合同问题.docx").write_bytes(b"synthetic docx")
    (directory / "DG-001_合同问题.pdf").write_bytes(b"%PDF-1.4 synthetic")
    (directory / "DG-002_unlinked_draft.md").write_text("# 未登记\n", encoding="utf-8")
    (directory / "notes.txt").write_text("not supported", encoding="utf-8")
    (directory / "nested").mkdir()
    (directory / "nested" / "DG-003_递归.md").write_text("nested", encoding="utf-8")

    _write_issues(project, [
        _issue("WT-001", "DG-001"),
        _issue("WT-002", "DG-001", 证据编号="ZJ-002、ZJ-003", 流转状态="部门复核"),
        _issue("WT-404", "DG-404", 问题标题="登记文件缺失"),
    ])

    response = _get(env)
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    groups = {group["id"]: group for group in data["groups"]}

    assert set(groups) == {"DG-001", "DG-002", "DG-404"}
    assert [file["format"] for file in groups["DG-001"]["files"]] == ["md", "docx", "pdf"]
    assert groups["DG-001"]["registered"] is True
    assert [issue["id"] for issue in groups["DG-001"]["issues"]] == ["WT-001", "WT-002"]
    assert groups["DG-001"]["evidence_ids"] == ["ZJ-001", "ZJ-002", "ZJ-003"]
    assert groups["DG-001"]["review_paths"] == ["03_实施/底稿/review.md"]
    assert groups["DG-001"]["flow_statuses"] == ["组长复核", "部门复核"]
    assert groups["DG-002"]["registered"] is False
    assert groups["DG-002"]["unlinked"] is True
    assert groups["DG-404"]["missing_registered"] is True
    assert groups["DG-404"]["files"] == []
    assert data["summary"]["total_files"] == 4
    assert data["summary"]["unlinked_groups"] == 1
    assert data["summary"]["missing_registered"] == 1


def test_broken_issue_ledger_degrades_but_keeps_file_list(preparation_env):  # noqa: F811
    env = preparation_env
    project = env["project_dir"]
    directory = project / "03_实施" / "底稿"
    directory.mkdir(parents=True)
    (directory / "DG-001_合同.md").write_text("# 合同", encoding="utf-8")
    ledger = project / "问题台账.csv"
    ledger.write_text("问题编号,错误列\nWT-001,值\n", encoding="utf-8-sig")

    response = _get(env)
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert len(data["files"]) == 1
    assert data["issues_available"] is False
    assert any(warning["code"] == "ISSUE_LEDGER_READ_FAILED" for warning in data["warnings"])


def test_missing_issue_ledger_is_not_reported_as_available(preparation_env):  # noqa: F811
    env = preparation_env
    (env["project_dir"] / "问题台账.csv").unlink()

    response = _get(env)
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["issues_available"] is False
    assert any(warning["code"] == "ISSUE_LEDGER_MISSING" for warning in data["warnings"])


def test_text_binary_and_download_have_distinct_contracts(preparation_env):  # noqa: F811
    env = preparation_env
    directory = env["project_dir"] / "03_实施" / "底稿"
    directory.mkdir(parents=True)
    markdown = directory / "DG-001_合同.md"
    markdown.write_text("# 合成底稿\n\n联系电话 13812345678\n", encoding="utf-8")
    pdf = directory / "DG-001_合同.pdf"
    pdf.write_bytes(b"%PDF-1.4 synthetic")

    text = _get(env, "/text", path="03_实施/底稿/DG-001_合同.md")
    assert text.status_code == 200, text.text
    assert text.json()["data"]["text"].startswith("# 合成底稿")
    assert text.json()["data"]["sha256"]
    assert "13812345678" in text.json()["data"]["text"]

    binary = _get(env, "/binary", path="03_实施/底稿/DG-001_合同.pdf")
    assert binary.status_code == 200, binary.text
    assert binary.content == b"%PDF-1.4 synthetic"
    assert binary.headers["content-type"] == "application/pdf"
    assert binary.headers["cache-control"] == "no-store"
    assert "attachment" not in binary.headers.get("content-disposition", "")

    download = _get(env, "/download", path="03_实施/底稿/DG-001_合同.pdf")
    assert download.status_code == 200, download.text
    assert download.content == binary.content
    assert "attachment" in download.headers["content-disposition"]
    assert download.headers["cache-control"] == "no-store"

    markdown_download = _get(env, "/download", path="03_实施/底稿/DG-001_合同.md")
    assert markdown_download.status_code == 200, markdown_download.text
    assert markdown_download.content.startswith("# 合成底稿".encode())
    assert "attachment" in markdown_download.headers["content-disposition"]


def test_text_docx_extracts_paragraphs_and_tables(preparation_env):  # noqa: F811
    from docx import Document

    env = preparation_env
    directory = env["project_dir"] / "03_实施" / "底稿"
    directory.mkdir(parents=True)
    path = directory / "DG-001_合同.docx"
    document = Document()
    document.add_paragraph("合成正文")
    table = document.add_table(rows=1, cols=1)
    table.cell(0, 0).text = "合成表格"
    document.save(path)

    response = _get(env, "/text", path="03_实施/底稿/DG-001_合同.docx")
    assert response.status_code == 200, response.text
    text = response.json()["data"]["text"]
    assert "合成正文" in text
    assert "合成表格" in text


def test_unsafe_wrong_format_missing_and_oversize_files_fail_closed(preparation_env):  # noqa: F811
    env = preparation_env
    project = env["project_dir"]
    directory = project / "03_实施" / "底稿"
    directory.mkdir(parents=True)
    (directory / "DG-001_合同.md").write_text("ok", encoding="utf-8")
    (directory / "DG-001_合同.txt").write_text("secret", encoding="utf-8")

    cases = [
        ("/text", "../问题台账.csv", 422),
        ("/text", "C:/Windows/win.ini", 422),
        ("/text", "03_实施/底稿/DG-001_合同.txt", 422),
        ("/text", "03_实施/底稿/DG-404_缺失.md", 404),
        ("/binary", "03_实施/底稿/DG-001_合同.md", 422),
        ("/binary", "03_实施/底稿/DG-001_合同.txt", 422),
    ]
    for suffix, path, expected in cases:
        response = _get(env, suffix, path=path)
        assert response.status_code == expected, (suffix, path, response.status_code, response.text)
        assert str(env["root"]) not in response.text


def test_workpaper_endpoints_require_authentication(preparation_env):  # noqa: F811
    env = preparation_env
    assert env["client"].get(_url(env)).status_code == 401
    assert env["client"].get(_url(env, "/text"), params={"path": "x.md"}).status_code == 401
