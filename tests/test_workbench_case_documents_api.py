"""文书渲染/下载 API 的授权、哈希与响应契约。"""
from __future__ import annotations

from docx import Document
from test_workbench_case_preparation_api import _get, preparation_env  # noqa: F401

from app.workbench_case.documents import MARKER


def test_render_and_download_http_contract(preparation_env, monkeypatch):  # noqa: F811
    env = preparation_env
    directory = env["project_dir"] / "02_准备"
    for name in ("审计通知书", "审计实施方案", "提供资料通知书", "资料交接台账", "被审计单位承诺书"):
        (directory / f"{name}.md").write_text(
            f"---\n文书类型: {name}\n---\n# {name}\n\n合成正文。\n", encoding="utf-8",
        )
    from auditengine import render as engine_render

    def fake_render(md_path, *args, **kwargs):
        target = md_path.with_suffix(".docx")
        Document().save(str(target))
        return target

    monkeypatch.setattr(engine_render, "render", fake_render)
    current = _get(env)
    response = env["client"].post(
        f"/api/v1/workbench-cases/{env['project_id']}/prepare/documents/render",
        headers=env["headers"], json={"expected_md_hashes": current["file_hashes"]},
    )
    assert response.status_code == 200, response.text
    result = response.json()["data"]
    assert result["status"] == "complete", result["documents"]
    assert all(item["marker_verified"] for item in result["documents"])

    first = result["documents"][0]
    downloaded = env["client"].get(
        f"/api/v1/workbench-cases/{env['project_id']}/prepare/documents/download",
        headers=env["headers"], params={"path": first["docx_path"]},
    )
    assert downloaded.status_code == 200, downloaded.text
    assert downloaded.content.startswith(b"PK")
    assert downloaded.headers["x-document-sha256"] == first["sha256"]

    missing = env["client"].get(
        f"/api/v1/workbench-cases/{env['project_id']}/prepare/documents/download",
        headers=env["headers"], params={"path": "02_准备/未登记.docx"},
    )
    assert missing.status_code == 404
    assert missing.json()["data"]["code"] == "document_not_registered"

    unauthorized = env["client"].get(
        f"/api/v1/workbench-cases/{env['project_id']}/prepare/documents/download",
        params={"path": first["docx_path"]},
    )
    markdown = env["client"].get(
        f"/api/v1/workbench-cases/{env['project_id']}/prepare/documents/source",
        headers=env["headers"], params={"path": first["md_path"]},
    )
    assert markdown.status_code == 200, markdown.text
    assert "演练标识" in markdown.content.decode("utf-8")

    preview = env["client"].get(
        f"/api/v1/workbench-cases/{env['project_id']}/prepare/documents/text",
        headers=env["headers"], params={"path": first["docx_path"]},
    )
    assert preview.status_code == 200, preview.text
    assert preview.json()["data"]["marker_verified"] is True

    only = env["client"].post(
        f"/api/v1/workbench-cases/{env['project_id']}/prepare/documents/render",
        headers=env["headers"],
        json={"expected_md_hashes": _get(env)["file_hashes"], "only": "audit_notice"},
    )
    assert only.status_code == 200, only.text
    assert len(only.json()["data"]["documents"]) == 1
    assert only.json()["data"]["documents"][0]["document"] == "audit_notice"

    unauthorized = env["client"].get(
        f"/api/v1/workbench-cases/{env['project_id']}/prepare/documents/download",
        params={"path": first["docx_path"]},
    )
    assert unauthorized.status_code == 401


def test_render_rejects_stale_docx_as_conflict(preparation_env, monkeypatch):  # noqa: F811
    env = preparation_env
    directory = env["project_dir"] / "02_准备"
    for name in ("审计通知书", "审计实施方案", "提供资料通知书", "资料交接台账", "被审计单位承诺书"):
        (directory / f"{name}.md").write_text(
            f"---\n文书类型: {name}\n---\n# {name}\n\n合成正文。\n", encoding="utf-8",
        )
    from auditengine import render as engine_render

    def stale(*args, **kwargs):
        raise engine_render.StaleTarget("可能被手工修改")

    monkeypatch.setattr(engine_render, "render", stale)
    current = _get(env)
    response = env["client"].post(
        f"/api/v1/workbench-cases/{env['project_id']}/prepare/documents/render",
        headers=env["headers"], json={"expected_md_hashes": current["file_hashes"]},
    )
    # 五份均失败，但逐项返回；不是全部成功，也不覆盖。
    assert response.status_code == 200
    assert response.json()["data"]["status"] == "partial"
    documents = response.json()["data"]["documents"]
    assert all(
        item.get("code") == "stale_docx"
        for item in documents if item["status"] == "failed"
    ), documents
    assert MARKER  # 保持常量导入，避免测试误删统一标识语义。
