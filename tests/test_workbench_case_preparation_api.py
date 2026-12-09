"""准备 PUT 的合成集成测试：真实引擎 SQLite/CSV + 隔离平台 TestClient。"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest
from test_workbench_case_binding import _create_user as create_binding_user
from test_workbench_case_preparation import synthetic_values

from auditengine import bootstrap, db, ledger, lib, store as engine_store

ENTER_URL = "/api/v1/workbench-cases/drill/enter"


def _create_user(settings, username: str) -> tuple[str, dict[str, str]]:
    return create_binding_user(settings, username, "user")

PROJECT_CODE = "2026-101"


def _make_case(root: Path) -> Path:
    project = root / f"{PROJECT_CODE}_合成测试项目_投资审计"
    (project / "02_准备").mkdir(parents=True)
    (root / "_系统").mkdir(parents=True, exist_ok=True)
    lib.write_csv(root / "_系统" / "项目台账.csv", [{
        "项目编号": PROJECT_CODE,
        "项目名称": "合成测试项目",
        "被审计单位": "合成测试单位",
        "审计类型": "政府投资审计",
        "阶段": "准备",
        "状态": "在办",
        "项目目录": project.name,
    }], lib.PROJECT_HEADER)
    item_path = project / "事项清单.csv"
    rows = []
    for number in range(1, 13):
        row = dict.fromkeys(lib.ITEM_HEADER, "")
        row.update({"事项编号": f"SX-{number:03d}", "事项名称": f"合成事项{number}", "责任人": ""})
        rows.append(row)
    lib.write_csv(item_path, rows, lib.ITEM_HEADER)
    lib.write_csv(project / "问题台账.csv", [], lib.ISSUE_HEADER)
    lib.write_csv(project / "证据台账.csv", [], lib.EVIDENCE_HEADER)
    (project / "00_项目信息.md").write_text(
        "# 合成项目卡\n\n- 项目名称：合成测试项目\n- 被审计单位：合成测试单位\n"
        "- 审计类型：政府投资审计\n- 当前阶段：准备\n", encoding="utf-8",
    )
    return project


@pytest.fixture
def preparation_env(isolated_settings, client, tmp_path, monkeypatch):
    root = tmp_path / "synthetic-preparation-root"
    root.mkdir()
    bootstrap.bootstrap_root(root)
    project = _make_case(root)
    monkeypatch.setattr(isolated_settings, "workbench_case_enabled", True)
    monkeypatch.setattr(isolated_settings, "workbench_case_roots", {"drill": str(root)})
    monkeypatch.setattr(isolated_settings, "workbench_case_draft_file", None)
    monkeypatch.setattr(isolated_settings, "backup_dir", str(tmp_path / "platform-backups"))
    from app.workbench_case import locks as lock_module

    monkeypatch.setattr(lock_module, "_PROJECT_ASYNC_LOCKS", lock_module.KeyedAsyncLock())
    monkeypatch.setattr(lock_module, "_PROJECT_SYNC_LOCKS", lock_module.KeyedSyncLock())
    owner_id, headers = _create_user(isolated_settings, "prep-owner")
    entered = client.post(ENTER_URL, headers=headers, json={"project_code": PROJECT_CODE})
    assert entered.status_code == 200, entered.text
    data = entered.json()["data"]
    return {
        **data, "owner_id": owner_id, "headers": headers, "client": client,
        "root": root, "project_dir": project, "settings": isolated_settings,
    }


def _get(env):
    response = env["client"].get(
        f"/api/v1/workbench-cases/{env['project_id']}/preparation", headers=env["headers"],
    )
    assert response.status_code == 200, response.text
    return response.json()["data"]


def _put(env, values, *, key="preparation-key-0001", version=None, hashes=None):
    current = _get(env)
    return env["client"].put(
        f"/api/v1/workbench-cases/{env['project_id']}/preparation",
        headers={**env["headers"], "Idempotency-Key": key},
        json={
            "values": values,
            "expected_version": current["version"] if version is None else version,
            "base_hashes": current["file_hashes"] if hashes is None else hashes,
        },
    )


def test_readonly_preflight_does_not_write_platform_records(preparation_env):
    env = preparation_env
    database_path = Path(env["settings"].database_url.removeprefix("sqlite+aiosqlite:///"))

    def counts():
        conn = sqlite3.connect(f"{database_path.as_uri()}?mode=ro", uri=True)
        try:
            version = conn.execute(
                "SELECT version FROM workbench_case_bindings WHERE project_id = ?",
                (env["project_id"],),
            ).fetchone()[0]
            operations = conn.execute(
                "SELECT COUNT(*) FROM workbench_case_operations WHERE project_id = ?",
                (env["project_id"],),
            ).fetchone()[0]
            idempotency = conn.execute(
                "SELECT COUNT(*) FROM workbench_case_idempotency WHERE project_id = ?",
                (env["project_id"],),
            ).fetchone()[0]
            return version, operations, idempotency
        finally:
            conn.close()

    before = counts()
    response = env["client"].post(
        f"/api/v1/workbench-cases/{env['project_id']}/preparation/preflight",
        headers=env["headers"], json={"values": {}},
    )
    assert response.status_code == 200, response.text
    assert counts() == before


def test_readonly_preflight_reports_ready_without_creating_ledger(preparation_env):
    env = preparation_env
    before = _get(env)
    values = synthetic_values(project_code=PROJECT_CODE)
    response = env["client"].post(
        f"/api/v1/workbench-cases/{env['project_id']}/preparation/preflight",
        headers=env["headers"], json={"values": values},
    )
    assert response.status_code == 200, response.text
    result = response.json()["data"]
    assert result["mode"] == "read_only"
    assert result["can_save"] is True, json.dumps(result["blockers"], ensure_ascii=False)
    assert result["status"] in {"ready", "ready_with_notices"}, [
        (item["code"], item["field"]) for item in result["manual"]
    ]
    assert result["summary"]["blocker_count"] == 0
    assert result["checks"]["ledger_database_created"] is False
    assert result["blockers"] == []
    assert not (env["root"] / "_系统" / "台账.db").exists()
    assert _get(env)["file_hashes"] == before["file_hashes"]


def test_readonly_preflight_classifies_stage_and_item_blockers(preparation_env):
    env = preparation_env
    current = _get(env)
    ledger.update_project(env["root"], PROJECT_CODE, "", {"阶段": "实施"})
    item_path = env["project_dir"] / "事项清单.csv"
    rows = lib.read_csv(item_path, lib.ITEM_HEADER)
    rows[0]["事项编号"] = "OLD-001"
    lib.write_csv(item_path, rows, lib.ITEM_HEADER)
    before = _get(env)["file_hashes"]

    response = env["client"].post(
        f"/api/v1/workbench-cases/{env['project_id']}/preparation/preflight",
        headers=env["headers"], json={"values": current["values"]},
    )
    assert response.status_code == 200, response.text
    result = response.json()["data"]
    assert result["status"] == "blocked"
    codes = {issue["code"] for issue in result["blockers"]}
    assert {"STAGE_MISMATCH", "ITEM_SET_MISMATCH"} <= codes
    for issue in result["blockers"]:
        assert issue["auto_fixable"] is False
        assert issue["action"]
        assert issue["category"] in {"business_stage", "item_set", "ledger", "mapping", "validation"}
    assert _get(env)["file_hashes"] == before


def test_readonly_preflight_keeps_legacy_date_as_manual_warning(preparation_env):
    env = preparation_env
    initial = _put(env, synthetic_values(project_code=PROJECT_CODE), key="preflight-legacy-initial")
    assert initial.status_code == 200, initial.text
    card_path = env["project_dir"] / "00_项目信息.md"
    lines = [
        "- 联网授权：是（合成旧模板说明，无日期位置）"
        if line.startswith("- 联网授权：") else line
        for line in card_path.read_text(encoding="utf-8").splitlines()
    ]
    card_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    values = synthetic_values(
        project_code=PROJECT_CODE,
        network_authorized="否",
        network_confirmation_date="2030-02-03",
    )
    response = env["client"].post(
        f"/api/v1/workbench-cases/{env['project_id']}/preparation/preflight",
        headers=env["headers"], json={"values": values},
    )
    assert response.status_code == 200, response.text
    result = response.json()["data"]
    assert result["can_save"] is True, json.dumps(result["blockers"], ensure_ascii=False)
    assert result["status"] == "ready_with_warnings"
    assert any(
        item["code"] == "MANUAL_CONFIRMATION_REQUIRED"
        and item["field"] == "network_confirmation_date"
        and item["requires_human"] is True
        for item in result["manual"]
    )


def test_readonly_preflight_reports_stale_hash_without_writing(preparation_env):
    env = preparation_env
    before = _get(env)
    stale = dict(before["file_hashes"])
    stale["00_项目信息.md"] = "0" * 64
    response = env["client"].post(
        f"/api/v1/workbench-cases/{env['project_id']}/preparation/preflight",
        headers=env["headers"],
        json={"values": before["values"], "base_hashes": stale},
    )
    assert response.status_code == 200, response.text
    result = response.json()["data"]
    assert result["can_save"] is False
    assert {item["code"] for item in result["blockers"]} >= {"HASH_BASELINE"}
    assert _get(env)["file_hashes"] == before["file_hashes"]


def test_readonly_preflight_classifies_unknown_field_without_plan_crash(preparation_env):
    env = preparation_env
    values = synthetic_values(project_code=PROJECT_CODE)
    values["unexpected_field"] = "synthetic-value"
    response = env["client"].post(
        f"/api/v1/workbench-cases/{env['project_id']}/preparation/preflight",
        headers=env["headers"], json={"values": values},
    )
    assert response.status_code == 200, response.text
    result = response.json()["data"]
    issue = next(item for item in result["blockers"] if item["code"] == "VALIDATION")
    assert issue["original_code"] == "UNKNOWN_FIELD"
    assert issue["field"] == "unexpected_field"
    assert "PREFLIGHT_INCOMPLETE" not in {item["code"] for item in result["blockers"]}
    assert result["checks"]["ledger_project_values_read"] is True
    assert result["can_save"] is False


def test_readonly_preflight_classifies_sqlite_connect_failure(preparation_env, monkeypatch):
    env = preparation_env
    values = synthetic_values(project_code=PROJECT_CODE)
    # 先正式建立隔离台账库，再让只读连接在预检阶段失败。
    assert _put(env, values, key="preflight-db-setup").status_code == 200
    import app.workbench_case.preparation_preflight as preflight_module

    original_connect = sqlite3.connect

    def failing_connect(target, *args, **kwargs):
        if kwargs.get("uri") and "mode=ro" in str(target):
            raise sqlite3.OperationalError("synthetic read-only failure")
        return original_connect(target, *args, **kwargs)

    monkeypatch.setattr(preflight_module.sqlite3, "connect", failing_connect)
    response = env["client"].post(
        f"/api/v1/workbench-cases/{env['project_id']}/preparation/preflight",
        headers=env["headers"], json={"values": values},
    )
    assert response.status_code == 200, response.text
    result = response.json()["data"]
    assert result["can_save"] is False
    assert "LEDGER_DB_UNREADABLE" in {item["code"] for item in result["blockers"]}


def test_readonly_preflight_reports_missing_support_dictionary(preparation_env):
    env = preparation_env
    (env["root"] / "_系统" / "数据字典" / "类别登记.csv").unlink()
    response = env["client"].post(
        f"/api/v1/workbench-cases/{env['project_id']}/preparation/preflight",
        headers=env["headers"], json={"values": synthetic_values(project_code=PROJECT_CODE)},
    )
    assert response.status_code == 200, response.text
    result = response.json()["data"]
    issue = next(item for item in result["blockers"] if item["code"] == "SUPPORT_FILE_MISSING")
    assert issue["file"] == "_系统/数据字典/类别登记.csv"
    assert issue["auto_fixable"] is False
    assert not (env["root"] / "_系统" / "数据字典" / "类别登记.csv").exists()


def test_readonly_preflight_reports_missing_and_duplicate_project_ledger(preparation_env):
    env = preparation_env
    ledger_path = env["root"] / "_系统" / "项目台账.csv"
    original_rows = lib.read_csv(ledger_path, lib.PROJECT_HEADER)

    ledger_path.unlink()
    missing = env["client"].post(
        f"/api/v1/workbench-cases/{env['project_id']}/preparation/preflight",
        headers=env["headers"], json={"values": {}},
    )
    assert missing.status_code == 200, missing.text
    missing_result = missing.json()["data"]
    assert "LEDGER_PROJECT_MISSING" in {item["code"] for item in missing_result["blockers"]}
    assert not ledger_path.exists()

    lib.write_csv(ledger_path, original_rows + [dict(original_rows[0])], lib.PROJECT_HEADER)
    duplicate = env["client"].post(
        f"/api/v1/workbench-cases/{env['project_id']}/preparation/preflight",
        headers=env["headers"], json={"values": {}},
    )
    assert duplicate.status_code == 200, duplicate.text
    duplicate_result = duplicate.json()["data"]
    issue = next(item for item in duplicate_result["blockers"] if item["code"] == "LEDGER_PROJECT_DUPLICATE")
    assert issue["details"]["row_count"] == 2

    ledger_path.write_text("synthetic,malformed\n", encoding="utf-8")
    malformed = env["client"].post(
        f"/api/v1/workbench-cases/{env['project_id']}/preparation/preflight",
        headers=env["headers"], json={"values": {}},
    )
    assert malformed.status_code == 200, malformed.text
    malformed_result = malformed.json()["data"]
    assert "LEDGER_READ_FAILED" in {item["code"] for item in malformed_result["blockers"]}


def test_readonly_preflight_sanitizes_read_ambiguity_warning(preparation_env, monkeypatch):
    env = preparation_env
    import app.workbench_case.preparation as preparation_module

    original_locate = preparation_module.locate_field

    def ambiguous_locate(project_dir, spec, **kwargs):
        if spec.key == "project_name":
            raise RuntimeError("synthetic ambiguous location with sensitive exception text")
        return original_locate(project_dir, spec, **kwargs)

    monkeypatch.setattr(preparation_module, "locate_field", ambiguous_locate)
    response = env["client"].post(
        f"/api/v1/workbench-cases/{env['project_id']}/preparation/preflight",
        headers=env["headers"], json={"values": synthetic_values(project_code=PROJECT_CODE)},
    )
    assert response.status_code == 200, response.text
    result = response.json()["data"]
    issue = next(item for item in result["manual"] if item["code"] == "READ_AMBIGUOUS")
    assert issue["field"] == "project_name"
    assert "sensitive exception text" not in json.dumps(result, ensure_ascii=False)
    assert "PREFLIGHT_INCOMPLETE" not in {item["code"] for item in result["blockers"]}


def test_readonly_preflight_blocks_missing_project_card(preparation_env):
    env = preparation_env
    current = _get(env)
    (env["project_dir"] / "00_项目信息.md").unlink()
    response = env["client"].post(
        f"/api/v1/workbench-cases/{env['project_id']}/preparation/preflight",
        headers=env["headers"], json={"values": current["values"]},
    )
    assert response.status_code == 200, response.text
    result = response.json()["data"]
    issue = next(item for item in result["blockers"] if item["code"] == "PROJECT_CARD_MISSING")
    assert issue["file"] == "00_项目信息.md"
    assert issue["auto_fixable"] is False
    assert not (env["project_dir"] / "00_项目信息.md").exists()


def test_readonly_preflight_gives_item_specific_read_failure_guidance(preparation_env):
    env = preparation_env
    (env["project_dir"] / "事项清单.csv").write_text("synthetic,malformed\n", encoding="utf-8")
    response = env["client"].post(
        f"/api/v1/workbench-cases/{env['project_id']}/preparation/preflight",
        headers=env["headers"], json={"values": {}},
    )
    assert response.status_code == 200, response.text
    result = response.json()["data"]
    issue = next(item for item in result["blockers"] if item["code"] == "ITEM_READ_FAILED")
    assert issue["file"] == "事项清单.csv"
    assert "事项清单" in issue["action"]


def test_first_save_imports_ledger_assigns_owners_and_supports_replay(preparation_env):
    env = preparation_env
    _get(env)
    assert not (env["root"] / "_系统" / "台账.db").exists()
    values = synthetic_values(project_code=PROJECT_CODE)
    response = _put(env, values)
    assert response.status_code == 200, response.text
    result = response.json()["data"]
    assert result["version"] == 2
    assert result["ledger_items_updated"] == 12
    assert result["recovery"]["status"] == "complete"
    current = _get(env)
    for key in ("sources", "groups", "required_fields"):
        assert result[key] == current[key]

    conn = db.connect(env["root"])
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            'SELECT "事项编号", "责任人" FROM item WHERE project_code=? ORDER BY "事项编号"',
            (PROJECT_CODE,),
        ).fetchall()
    finally:
        conn.close()
    assert len(rows) == 12
    assert [row["责任人"] for row in rows[:4]] == [values["group_leader"]] * 4
    assert [row["责任人"] for row in rows[4:9]] == [values["deputy_leader"]] * 5
    assert [row["责任人"] for row in rows[9:]] == [values["site_leader"]] * 3

    replay = _put(env, values, key="preparation-key-0001")
    assert replay.status_code == 200, replay.text
    assert replay.json()["data"]["recovery"]["operation_id"] == result["recovery"]["operation_id"]
    assert _get(env)["version"] == 2

    changed = dict(values, project_name="合成项目二次修改")
    second = _put(env, changed, key="preparation-key-0002")
    assert second.status_code == 200, second.text
    assert second.json()["data"]["version"] == 3
    assert _get(env)["values"]["project_name"] == "合成项目二次修改"


def test_save_and_replay_keep_draft_suggestions_like_get(preparation_env, tmp_path, monkeypatch):
    env = preparation_env
    draft = tmp_path / "approved-draft.json"
    draft.write_text(json.dumps({"values": {"project_name": "合成建议项目"}}, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(env["settings"], "workbench_case_draft_file", str(draft))
    values = synthetic_values(project_code=PROJECT_CODE)

    response = _put(env, values, key="preparation-save-with-draft")
    assert response.status_code == 200, response.text
    result = response.json()["data"]
    current = _get(env)
    assert result["suggested_values"] == current["suggested_values"]
    assert result["suggested_source"] == str(draft)

    replay = _put(env, values, key="preparation-save-with-draft")
    assert replay.status_code == 200, replay.text
    replayed = replay.json()["data"]
    assert replayed["suggested_values"] == current["suggested_values"]
    assert replayed["suggested_source"] == str(draft)


def test_first_save_does_not_echo_values_without_persistent_targets(preparation_env):
    env = preparation_env
    values = synthetic_values(project_code=PROJECT_CODE)
    response = _put(env, values, key="preparation-first-save-missing-targets")
    assert response.status_code == 200, response.text

    result = response.json()["data"]
    # 没有项目卡/台账/现存文书承载的必填值不能在 PUT 回显中伪装成已保存。
    assert result["values"]["audit_org"] == ""
    assert result["values"]["notice_issue_date"] == ""
    current = _get(env)
    assert current["values"].get("audit_org", "") == ""
    assert current["values"].get("notice_issue_date", "") == ""
    assert set(result["unpersisted_fields"]) >= {"audit_org", "notice_issue_date"}


def test_first_save_does_not_treat_placeholder_as_existing_value(preparation_env):
    env = preparation_env
    plan_path = env["project_dir"] / "02_准备" / "审计实施方案.md"
    plan_path.parent.mkdir(parents=True, exist_ok=True)
    plan_path.write_text(
        "---\n文书类型: 审计实施方案\n项目名称: 〔待补：建设项目名称〕\n编制日期: 2030-01-01\n---\n"
        "〔待补：建设单位全称〕〔待补：建设项目名称〕\n"
        "经〔待补：批准机构，如中共某某市委审计委员会〕批准，〔待补：审计机关全称〕决定对〔待补：建设项目名称〕审计。\n"
        "聚焦〔待补：建设项目名称〕。\n"
        "对象：〔待补：建设单位全称〕实施的〔待补：建设项目名称〕，包括〔待补：标段清单及合同段划分〕。\n"
        "时间：〔待补：起始年月〕至〔待补：截止年月〕。\n"
        "由〔待补：牵头科室〕牵头，〔待补：配合科室〕配合；组长为〔待补〕，现场负责人为〔待补〕，主审为〔待补〕。\n"
        "〔待补：组长〕负责统一组织；设〔待补：N〕个小组。\n"
        "1. 审计 1 组：〔待补：组长〕任组长，组员为〔待补〕。负责〔待补：对应 SX-001 至 SX-004〕。\n"
        "2. 审计 2 组：〔待补：组长〕任组长，组员为〔待补〕。负责〔待补：对应 SX-005 至 SX-009〕。\n"
        "3. 审计 3 组：〔待补：组长〕任组长，组员为〔待补〕。负责〔待补：对应 SX-010 至 SX-012〕。\n"
        "审计结束后，由〔待补〕编制底稿，授权〔待补〕复核。\n"
        "1. 审前调查阶段：〔待补：年月〕。\n"
        "2. 审计实施阶段：〔待补：年月〕。\n"
        "3. 拟定审计报告阶段：〔待补：年月〕形成初稿；〔待补：年月〕形成正式报告。\n",
        encoding="utf-8",
    )
    values = synthetic_values(project_code=PROJECT_CODE)
    response = _put(env, values, key="preparation-placeholder-first-save")
    assert response.status_code == 200, response.text
    text = plan_path.read_text(encoding="utf-8")
    assert "〔待补：牵头科室〕" not in text
    assert "〔待补：配合科室〕" not in text
    current = _get(env)
    assert current["values"]["lead_department"] == values["lead_department"]
    assert current["values"]["supporting_department"] == values["supporting_department"]


def test_legacy_network_date_is_not_echoed_as_saved(preparation_env):
    env = preparation_env
    initial = synthetic_values(project_code=PROJECT_CODE)
    first = _put(env, initial, key="preparation-legacy-network-initial")
    assert first.status_code == 200, first.text

    card_path = env["project_dir"] / "00_项目信息.md"
    card_lines = card_path.read_text(encoding="utf-8").splitlines()
    card_lines = [
        "- 联网授权：是（合成历史授权说明，不追加日期）"
        if line.startswith("- 联网授权：") else line
        for line in card_lines
    ]
    card_path.write_text("\n".join(card_lines) + "\n", encoding="utf-8")
    values = dict(initial, network_authorized="否", network_confirmation_date="2030-02-03")
    response = _put(env, values, key="preparation-legacy-network-date")
    assert response.status_code == 200, response.text
    result = response.json()["data"]
    assert result["values"]["network_authorized"] == "否"
    assert result["values"]["network_confirmation_date"] == ""
    warnings = [
        item for item in result["warnings"]
        if item["code"] == "MANUAL_CONFIRMATION_REQUIRED"
    ]
    assert len(warnings) == 1
    assert warnings[0]["field"] == "network_confirmation_date"

    text = card_path.read_text(encoding="utf-8")
    assert "- 联网授权：否（合成历史授权说明，不追加日期）" in text
    assert "2030-02-03" not in text
    current = _get(env)
    assert current["values"].get("network_confirmation_date", "") == ""
    assert any(
        item["code"] == "MANUAL_CONFIRMATION_REQUIRED"
        for item in current["warnings"]
    )

    second = _put(
        env, dict(values, network_confirmation_date=""),
        key="preparation-legacy-network-second",
    )
    assert second.status_code == 200, second.text
    second_result = second.json()["data"]
    assert any(
        item["code"] == "MANUAL_CONFIRMATION_REQUIRED"
        and item["field"] == "network_confirmation_date"
        for item in second_result["warnings"]
    )


def test_validation_conflict_and_idempotency_mismatch_do_not_write(preparation_env):
    env = preparation_env
    before = (env["project_dir"] / "00_项目信息.md").read_bytes()
    invalid = synthetic_values(project_code=PROJECT_CODE, missing_count="11")
    response = _put(env, invalid, key="preparation-invalid-1")
    assert response.status_code == 422, response.text
    assert response.json()["data"]["code"] == "validation_failed"
    assert (env["project_dir"] / "00_项目信息.md").read_bytes() == before

    valid = synthetic_values(project_code=PROJECT_CODE)
    assert _put(env, valid, key="preparation-original-1").status_code == 200
    mismatch = _put(env, dict(valid, project_name="不同请求"), key="preparation-original-1")
    assert mismatch.status_code == 409, mismatch.text
    assert mismatch.json()["data"]["code"] == "idempotency_conflict"

    current = _get(env)
    (env["project_dir"] / "00_项目信息.md").write_bytes(b"external edit\n")
    stale = _put(env, valid, key="preparation-stale-0001", version=current["version"], hashes=current["file_hashes"])
    assert stale.status_code == 409, stale.text
    assert stale.json()["data"]["code"] == "file_changed"
    assert (env["project_dir"] / "00_项目信息.md").read_bytes() == b"external edit\n"


def test_incomplete_hashes_and_stage_rollback_are_rejected(preparation_env):
    env = preparation_env
    valid = synthetic_values(project_code=PROJECT_CODE)
    current = _get(env)
    incomplete = dict(current["file_hashes"])
    incomplete.pop("00_项目信息.md")
    response = _put(env, valid, key="preparation-incomplete-hash", hashes=incomplete)
    assert response.status_code == 422, response.text
    assert response.json()["data"]["errors"][0]["code"] == "INCOMPLETE_HASHES"

    assert _put(env, valid, key="preparation-before-stage").status_code == 200
    with engine_store.enabled({"project"}):
        from auditengine import ledger
        ledger.update_project(env["root"], PROJECT_CODE, "", {"阶段": "实施"})
    _get(env)
    changed = dict(valid, stage="准备", project_name="不得回退的项目名")
    blocked = _put(env, changed, key="preparation-stage-mismatch")
    assert blocked.status_code == 422, blocked.text
    assert any(item["code"] == "STAGE_MISMATCH" for item in blocked.json()["data"]["errors"])
    with engine_store.enabled({"project"}):
        rows = ledger.query_project(env["root"], PROJECT_CODE)
    assert rows[0]["阶段"] == "实施"


def test_item_failure_rolls_back_only_completed_items_and_reports_recovery(
    preparation_env, monkeypatch,
):
    env = preparation_env
    assert _put(env, synthetic_values(project_code=PROJECT_CODE), key="preparation-initial").status_code == 200
    current = _get(env)
    values = dict(synthetic_values(project_code=PROJECT_CODE), group_leader="合成新组长", deputy_leader="合成新副组长")
    real_update = ledger.update_item
    calls = []

    def fail_third(root, code, item_id, fields):
        calls.append(item_id)
        if item_id == "SX-003" and fields.get("责任人") == values["group_leader"]:
            raise RuntimeError("synthetic third item failure")
        return real_update(root, code, item_id, fields)

    monkeypatch.setattr(ledger, "update_item", fail_third)
    response = _put(env, values, key="preparation-item-failure")
    assert response.status_code == 503, response.text
    payload = response.json()
    recovery = payload["data"]["recovery"] if payload.get("data") else None
    assert recovery is not None and recovery["status"] in {"rolled_back", "inconsistent"}
    assert "SX-001" in recovery["updated_item_ids"]
    assert "SX-002" in recovery["updated_item_ids"]
    assert "SX-003" not in recovery["updated_item_ids"]
    monkeypatch.setattr(ledger, "update_item", real_update)
    with engine_store.enabled({"item"}):
        rows = ledger.query_item(env["root"], PROJECT_CODE)
    owners = {row["事项编号"]: row["责任人"] for row in rows}
    assert all(owner == current["values"]["group_leader"] for item, owner in owners.items() if item <= "SX-004")


def test_external_csv_drift_is_read_not_silently_overwritten(preparation_env):
    env = preparation_env
    valid = synthetic_values(project_code=PROJECT_CODE)
    assert _put(env, valid, key="preparation-before-drift").status_code == 200
    ledger_csv = env["root"] / "_系统" / "项目台账.csv"
    rows = lib.read_csv(ledger_csv)
    rows[0]["审计组长"] = "外部CSV核对组长"
    lib.write_csv(ledger_csv, rows, lib.PROJECT_HEADER)

    drifted = _get(env)
    assert drifted["values"]["group_leader"] == "外部CSV核对组长"
    assert any(item["code"] == "LEDGER_CSV_DRIFT" for item in drifted["warnings"])
    submitted = dict(valid, group_leader="外部CSV核对组长")
    response = _put(env, submitted, key="preparation-after-drift")
    assert response.status_code == 200, response.text
    assert _get(env)["values"]["group_leader"] == "外部CSV核对组长"
    with engine_store.enabled({"project"}):
        db_rows = ledger.query_project(env["root"], PROJECT_CODE)
    assert db_rows[0]["审计组长"] == "外部CSV核对组长"


def test_unknown_field_is_422_and_missing_idempotency_key_is_400(preparation_env):
    env = preparation_env
    response = _put(env, {"not_registered": "x"}, key="preparation-unknown-1")
    assert response.status_code == 422, response.text
    assert response.json()["data"]["errors"][0]["field"] == "not_registered"

    current = _get(env)
    missing = env["client"].put(
        f"/api/v1/workbench-cases/{env['project_id']}/preparation",
        headers=env["headers"],
        json={"values": {}, "expected_version": current["version"], "base_hashes": {}},
    )
    assert missing.status_code == 400
