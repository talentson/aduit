"""脱敏副本生成、双人复核与受控下载 API；只使用合成案卷。"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path

from test_workbench_case_binding import _create_user as create_user
from test_workbench_case_preparation_api import preparation_env  # noqa: F401

BASE = "/api/v1/workbench-cases/{project_id}/masked-exports"


def _url(env, suffix: str = "") -> str:
    return BASE.format(project_id=env["project_id"]) + suffix


def _source(env, relative: str = "03_实施/证据/ZJ-001_合成.txt", content: str = "电话13812345678") -> str:
    path = env["project_dir"] / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return relative


def _generate(env, path: str, *, terms=None, key="mask-generate-0001", headers=None):
    return env["client"].post(
        _url(env),
        headers={**(headers or env["headers"]), "Idempotency-Key": key},
        json={"source_path": path, "extra_terms": terms or []},
    )


def _review(env, export_id: str, decision: str, *, note="已核对合成副本", confirmed=True, headers=None):
    return env["client"].post(
        _url(env, f"/{export_id}/review"),
        headers=headers or env["headers"],
        json={"decision": decision, "note": note, "confirmation_checked": confirmed},
    )


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_generate_is_idempotent_and_never_modifies_source(preparation_env):  # noqa: F811
    env = preparation_env
    source = _source(env)
    original = (env["project_dir"] / source).read_bytes()

    response = _generate(env, source, terms=["合成单位"])
    assert response.status_code == 200, response.text
    batch = response.json()["data"]
    assert batch["status"] == "pending"
    assert batch["source_path"] == source
    assert batch["source_sha256"] == _sha256(env["project_dir"] / source)
    assert batch["replacement_counts"]["phone"] == 1
    assert batch["replacement_counts"].get("custom_term", 0) == 0
    assert batch["warnings"]
    assert "13812345678" not in response.text
    assert "合成单位" not in response.text
    assert (env["project_dir"] / source).read_bytes() == original

    replay = _generate(env, source, terms=["合成单位"])
    assert replay.status_code == 200, replay.text
    assert replay.json()["data"]["id"] == batch["id"]

    listed = env["client"].get(_url(env), headers=env["headers"])
    assert listed.status_code == 200, listed.text
    assert len(listed.json()["data"]["items"]) == 1
    assert listed.json()["data"]["items"][0]["review_note"] is None
    operations = sqlite3.connect(env["settings"].database_url.removeprefix("sqlite+aiosqlite:///"))
    try:
        metadata = operations.execute(
            "SELECT metadata_json FROM workbench_case_operations "
            "WHERE action = 'masked_export.generate' ORDER BY created_at DESC LIMIT 1"
        ).fetchone()[0]
    finally:
        operations.close()
    assert json.loads(metadata)["replacement_total"] == 1


def test_pending_and_rejected_cannot_download_and_creator_cannot_approve(preparation_env):  # noqa: F811
    env = preparation_env
    source = _source(env)
    batch = _generate(env, source).json()["data"]

    pending = env["client"].get(_url(env, f"/{batch['id']}/download"), headers=env["headers"])
    assert pending.status_code == 409

    own = _review(env, batch["id"], "approved")
    assert own.status_code == 403, own.text

    reviewer_id, reviewer_headers = create_user(env["settings"], "mask-reviewer", "reviewer")
    # 既有案卷 ACL 不会仅因 reviewer 角色开放；显式把该合成用户设为绑定创建者之外的管理员。
    # 另建管理员用于验证职责分离，普通 reviewer 的 ACL 拒绝单独断言。
    forbidden = _review(env, batch["id"], "approved", headers=reviewer_headers)
    assert forbidden.status_code == 403

    admin_id, admin_headers = create_user(env["settings"], "mask-second-admin", "admin")
    assert admin_id != env["owner_id"]
    approved = _review(env, batch["id"], "approved", headers=admin_headers)
    assert approved.status_code == 200, approved.text
    assert approved.json()["data"]["reviewed_by"] == admin_id

    downloaded = env["client"].get(_url(env, f"/{batch['id']}/download"), headers=admin_headers)
    assert downloaded.status_code == 200, downloaded.text
    assert "13812345678" not in downloaded.content.decode("utf-8")
    assert "attachment" in downloaded.headers["content-disposition"]
    assert downloaded.headers["cache-control"] == "no-store"


def test_rejection_requires_reason_and_blocks_download(preparation_env):  # noqa: F811
    env = preparation_env
    batch = _generate(env, _source(env), key="mask-generate-reject").json()["data"]
    _review(env, batch["id"], "approved", note="", headers=env["headers"])
    second_id, headers = create_user(env["settings"], "mask-reject-admin", "admin")

    missing_reason = _review(env, batch["id"], "rejected", note="", headers=headers)
    assert missing_reason.status_code == 422
    not_confirmed = _review(env, batch["id"], "approved", confirmed=False, headers=headers)
    assert not_confirmed.status_code == 422

    rejected = _review(env, batch["id"], "rejected", note="仍有姓名未处理", headers=headers)
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()["data"]["status"] == "rejected"
    history = env["client"].get(_url(env), headers=headers).json()["data"]["items"]
    assert history[0]["review_note"] == "仍有姓名未处理"
    blocked = env["client"].get(_url(env, f"/{batch['id']}/download"), headers=headers)
    assert blocked.status_code == 409


def test_docx_batch_preview_extracts_masked_text_from_verified_bytes(preparation_env):  # noqa: F811
    from docx import Document

    env = preparation_env
    relative = "03_实施/底稿/DG-001_合成.docx"
    path = env["project_dir"] / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    document = Document()
    document.add_paragraph("DOCX 预览手机号 13812345678")
    document.save(path)

    batch = _generate(env, relative, key="mask-docx-preview").json()["data"]
    response = env["client"].get(_url(env, f"/{batch['id']}/preview"), headers=env["headers"])

    assert response.status_code == 200, response.text
    preview = response.json()["data"]
    assert preview["format"] == "docx"
    assert "13812345678" not in preview["text"]
    assert "手机号已脱敏" in preview["text"]


def test_preview_rejects_tampered_copy_without_returning_contents(preparation_env):  # noqa: F811
    env = preparation_env
    batch = _generate(env, _source(env), key="mask-preview-tamper").json()["data"]
    output = (
        Path(env["settings"].backup_dir) / "workbench-masked-exports"
        / env["project_id"] / batch["id"] / "masked.txt"
    )
    output.write_text("被篡改的预览内容", encoding="utf-8")

    response = env["client"].get(_url(env, f"/{batch['id']}/preview"), headers=env["headers"])

    assert response.status_code == 409
    assert response.json()["data"]["code"] == "copy_changed"
    assert "被篡改的预览内容" not in response.text


def test_changed_source_or_tampered_copy_invalidates_download(preparation_env):  # noqa: F811
    env = preparation_env
    source = _source(env)
    batch = _generate(env, source, key="mask-generate-tamper").json()["data"]
    _, headers = create_user(env["settings"], "mask-tamper-admin", "admin")
    assert _review(env, batch["id"], "approved", headers=headers).status_code == 200

    export_root = Path(env["settings"].backup_dir) / "workbench-masked-exports" / env["project_id"] / batch["id"]
    copy = next(export_root.glob("*"))
    original_copy_hash = _sha256(copy)
    copy.write_text("被外部篡改", encoding="utf-8")
    denied = env["client"].get(_url(env, f"/{batch['id']}/download"), headers=headers)
    assert denied.status_code == 409
    assert _sha256(copy) != original_copy_hash

    copy.write_bytes(b"")  # 再破坏副本仍应拒绝，不会重新生成或读取原件代替。
    denied_again = env["client"].get(_url(env, f"/{batch['id']}/download"), headers=headers)
    assert denied_again.status_code == 409


def test_outdated_rule_batch_cannot_be_reviewed_or_downloaded(preparation_env):  # noqa: F811
    env = preparation_env
    batch = _generate(env, _source(env), key="mask-generate-old-rule").json()["data"]
    database_path = Path(env["settings"].database_url.removeprefix("sqlite+aiosqlite:///"))
    connection = sqlite3.connect(database_path)
    try:
        connection.execute(
            "UPDATE workbench_masked_exports SET rule_version = 'pii-v0' WHERE id = ?",
            (batch["id"],),
        )
        connection.commit()
    finally:
        connection.close()
    _, headers = create_user(env["settings"], "mask-old-rule-admin", "admin")

    review = _review(env, batch["id"], "approved", headers=headers)
    assert review.status_code == 409
    assert review.json()["data"]["code"] == "rule_version_outdated"
    download = env["client"].get(_url(env, f"/{batch['id']}/download"), headers=headers)
    assert download.status_code == 409
    assert download.json()["data"]["code"] == "rule_version_outdated"


def test_changed_source_requires_new_generation(preparation_env):  # noqa: F811
    env = preparation_env
    source = _source(env)
    batch = _generate(env, source, key="mask-generate-source-change").json()["data"]
    _, headers = create_user(env["settings"], "mask-source-admin", "admin")
    assert _review(env, batch["id"], "approved", headers=headers).status_code == 200
    (env["project_dir"] / source).write_text("原件后来变化", encoding="utf-8")

    response = env["client"].get(_url(env, f"/{batch['id']}/download"), headers=headers)
    assert response.status_code == 409
    assert response.json()["data"]["code"] == "source_changed"


def test_workpaper_generation_works_when_evidence_directory_is_absent(preparation_env):  # noqa: F811
    env = preparation_env
    evidence_dir = env["project_dir"] / "03_实施/证据"
    if evidence_dir.exists():
        assert not any(evidence_dir.iterdir())
        evidence_dir.rmdir()
    source = _source(env, "03_实施/底稿/DG-001_合成.md")

    response = _generate(env, source, key="mask-workpaper-without-evidence-dir")

    assert response.status_code == 200, response.text
    assert response.json()["data"]["source_path"] == source


def test_only_evidence_and_workpaper_first_level_are_allowed(preparation_env):  # noqa: F811
    env = preparation_env
    ledger = "证据台账.csv"
    (env["project_dir"] / ledger).write_text("secret", encoding="utf-8")
    nested = _source(env, "03_实施/证据/nested/ZJ-002.txt")
    outside = "00_项目信息.md"
    for path in (ledger, nested, outside, "../其他项目/证据.txt", "C:/Windows/win.ini"):
        response = _generate(env, path, key=f"bad-{hashlib.sha256(path.encode()).hexdigest()[:12]}")
        assert response.status_code in (404, 422), (path, response.status_code, response.text)
        assert str(env["root"]) not in response.text


def test_too_many_extra_terms_error_does_not_echo_them(preparation_env):  # noqa: F811
    env = preparation_env
    _source(env)
    terms = [f"绝密附加词{i:03d}" for i in range(101)]
    response = _generate(env, "03_实施/证据/ZJ-001_合成.txt", terms=terms, key="mask-too-many-terms")
    assert response.status_code == 422
    assert response.json()["data"]["code"] == "invalid_extra_terms"
    assert "绝密附加词" not in response.text
    assert not any((env["project_dir"] / "03_实施/证据").glob("masked*"))


async def test_generate_and_review_use_non_blocking_async_project_lock(monkeypatch, tmp_path):
    from types import SimpleNamespace

    import app.workbench_case.masked_exports_api as api

    class Database:
        async def rollback(self):
            return None

        async def commit(self):
            return None

    def forbidden_sync_lock(_project_id):
        raise AssertionError("异步端点不得持有会阻塞事件循环的线程锁")

    async def begin(*_args, **_kwargs):
        return None, object()

    async def create(*_args, **_kwargs):
        return {
            "id": "export-1", "rule_version": "pii-v2",
            "replacement_counts": {}, "replacement_total": 0,
        }

    async def review(*_args, **_kwargs):
        return {"id": "export-1", "status": "approved"}

    async def get_row(*_args, **_kwargs):
        return object()

    async def noop(*_args, **_kwargs):
        return None

    monkeypatch.setattr(api, "project_sync_lock", forbidden_sync_lock, raising=False)
    monkeypatch.setattr(api, "_project_dir", lambda *_args: tmp_path)
    monkeypatch.setattr(api, "begin_or_replay", begin)
    monkeypatch.setattr(api, "create_batch", create)
    monkeypatch.setattr(api, "record_operation", noop)
    monkeypatch.setattr(api, "complete", noop)
    monkeypatch.setattr(api, "get_batch", get_row)
    monkeypatch.setattr(api, "review_batch", review)

    case = SimpleNamespace(binding=SimpleNamespace(root_key="drill", relative_dir="p"))
    user = {"id": "actor-1", "role": "admin"}
    settings = SimpleNamespace(secret_key="synthetic-secret-key-for-lock-test")
    database = Database()

    generated = await api.generate_export(
        "project-1", api.GenerateRequest(source_path="03_实施/底稿/a.txt"),
        "12345678", case, user, database, settings,
    )
    reviewed = await api.review_export(
        "project-1", "export-1",
        api.ReviewRequest(decision="approved", note="已核对", confirmation_checked=True),
        case, user, database, settings,
    )

    assert generated["data"]["id"] == "export-1"
    assert reviewed["data"]["status"] == "approved"


def test_audit_commit_failure_removes_uncommitted_copy_and_keeps_source(preparation_env, monkeypatch):  # noqa: F811
    env = preparation_env
    source = _source(env)
    original = (env["project_dir"] / source).read_bytes()

    async def fail_audit(*_args, **_kwargs):
        raise RuntimeError("synthetic audit write failure")

    import app.workbench_case.masked_exports_api as api

    monkeypatch.setattr(api, "record_operation", fail_audit)
    response = _generate(env, source, key="mask-generate-commit-failure")

    assert response.status_code == 503
    export_root = Path(env["settings"].backup_dir) / "workbench-masked-exports" / env["project_id"]
    assert not export_root.exists() or not any(path for path in export_root.iterdir())
    assert (env["project_dir"] / source).read_bytes() == original


def test_requires_authentication(preparation_env):  # noqa: F811
    env = preparation_env
    assert env["client"].get(_url(env)).status_code == 401
    assert _generate(env, "x.txt", headers={"Authorization": "Bearer invalid"}).status_code == 401
