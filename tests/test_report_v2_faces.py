"""第八刀（`app/api/report_v2.py` 下沉）的前置裁判：把那 5 条查询里今天零断言的分支钉住。

这一票只做重构批 2 固定三步里的第一步——**先证明每条查询被断到了**，再谈下沉。
每条断言钉的都是**今天可观察的行为原样**（特征化测试的定义），不是"应该怎样"：
简报与 `report_v2.py` 的模块 docstring 里有几处描述与现状不符（最典型是模板重名
"→400"，真实状态码是 422），一律以现状为准并写进注释/报告，不当作断言放宽的理由。

覆盖映射（对应简报"五条查询与要钉的分支"表；:N 按 HEAD 校准）：
  * `:384`  R46 `POST /` 查不到项目 → 本文件的 `test_manual_create_unknown_project_is_not_found`
  * `:479`  R47 `POST /from-project/{pid}` 查不到项目 → `test_from_project_unknown_project_is_not_found`
  * `:479`  存在性必须先于 :494 门禁 → `test_from_project_existence_precedes_the_gate`（变异 M-c 的靶）
  * `:503`  Evidence severity 投影 → **已由 `tests/test_report_severity_projection.py` 3 条真库断言覆盖，
            本文件不重复**（简报第 3 行明确要求"别重复写"）。
  * `:527`  WorkPaper 投影 + `:537` 的 `"status": w.status` → `test_from_project_prints_each_workpaper_status_into_the_document`（变异 M-b 的靶）
  * `:610`  ReportTemplate 重名查重（`:611`）→ `test_create_template_rejects_duplicate_name`（变异 M-a 的靶）

造数姿势（沿用 `tests/test_report_approval_gate.py` 的 R1）：
  * 只走 `client` / `auth_headers` 夹具（二者都依赖 `isolated_settings`：临时 sqlite + reset_container），
    **绝不裸调 `get_container()` 打开发库**；
  * 模块顶层 `import app.infrastructure.audit_models`，否则 `create_all(checkfirst=True)` 建不出 `audit_findings`；
  * 底稿状态要落到 approved/rejected 需要走 `app/api/workpapers.py` 的状态机（该文件此刻有并发会话改动），
    而本票只钉 `report_v2.py` 那条查询**逐字读 `WorkPaper.status` 列**的行为，所以底稿直写临时库，
    并在 `_seed_workpapers` 注释里说清为什么必须直写。
"""
from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

# 新模型在这里被导入即注册进 Base.metadata（R1，注释不能少：删掉它 audit_findings 建不出来）
import app.infrastructure.audit_models  # noqa: F401
from app.core.container import get_container
from app.infrastructure.models import Project, Report, ReportTemplate, WorkPaper
from app.services.finding_service import record_findings

USER = "00000000-0000-0000-0000-0000000000f6"
RULE_META = {"source": "rule_engine", "llm_provider": "none"}
REPORTS = "/api/v1/reports"
TEMPLATES = "/api/v1/reports/templates"


# ─── 造数 / 核对助手（全部走临时库，见模块 docstring）───


async def _seed_project(project_id: str, name: str = "第八刀前置裁判项目") -> None:
    async with get_container().database().transaction() as session:
        session.add(Project(id=project_id, name=name, created_by=USER))


async def _seed_unreviewed_high_finding(project_id: str) -> None:
    """落一条**未复核**的 high 结论：门禁若先于存在性检查跑到，就会拿它当拦路石（409）。

    `report_gate.assert_reportable` 只按 `project_id` + 高危词表 + `kind NOT IN ENVELOPE_KINDS`
    数 `audit_findings`，**不看 `projects` 表有没有这一行**——所以能在"没有项目行"的句柄上
    造出"门禁会拦"的形状，这正是顺序裁判（M-c）要用的前提。
    """
    async with get_container().database().transaction() as session:
        await record_findings(
            session,
            project_id=project_id,
            module="audit",
            kind="issue",
            items=[{"issue": "未批先建（用于顺序裁判）", "severity": "high", "source": "rule_engine"}],
            source_meta=RULE_META,
            user_id=USER,
        )


async def _seed_workpapers(project_id: str, items: list[tuple[str, str]]) -> None:
    """直写底稿（每项 `(status, conclusion)`）。

    为什么直写而不是走 `POST /api/v1/workpapers`：
      * 本票要钉的是 `report_v2.py:527` 那条查询 + `:537` 那一键 `"status": w.status` 的投影，
        它**逐字**读 `WorkPaper.status` 列，与底稿怎么被创建无关；
      * 把 status 推到 approved/rejected 要经过底稿状态机（draft→…→approved/rejected）的多次端点调用，
        而 `app/api/workpapers.py` 此刻正被另一会话改（工作树共享），其请求契约不确定——
        用它当夹具等于把本裁判挂在别人的改动上；
      * `conclusion` 是要被原样印进文书正文的字段，必须逐字可控。
    """
    async with get_container().database().transaction() as session:
        for status, conclusion in items:
            session.add(
                WorkPaper(
                    id=str(uuid.uuid4()),
                    project_id=project_id,
                    title="现场勘察底稿",
                    conclusion=conclusion,
                    status=status,
                    prepared_by=USER,
                )
            )


async def _report_count(project_id: str) -> int:
    async with get_container().database().session() as session:
        return int((await session.execute(
            select(func.count()).select_from(Report).where(Report.project_id == project_id)
        )).scalar_one())


async def _template_count(name: str) -> int:
    async with get_container().database().session() as session:
        return int((await session.execute(
            select(func.count()).select_from(ReportTemplate).where(ReportTemplate.name == name)
        )).scalar_one())


# ══════════════════════════════════════════════════════════════════
# 查询 #1（:384）：R46 `POST /api/v1/reports/` 查不到项目 → 404
# ══════════════════════════════════════════════════════════════════


@pytest.mark.parametrize("shape", ["valid-nonexistent-uuid", "malformed-handle"])
async def test_manual_create_unknown_project_is_not_found(
    client: TestClient, auth_headers, shape: str
) -> None:
    """`report_v2.py:384` 的 `select(Project).where(id==pid)` 查不到 → `:388` 抛 not_found。

    两条句柄形状都试（简报"可达性"那一节要求"逐条试，不许推理"）：
      * **合法但不存在**的 uuid —— 走 not_found（今天确实是这一支）；
      * **非法 uuid**（`to_uuid_str` 对非 UUID 是原样放行、**不校验**，见 `app/core/utils.py:31-35`）——
        今天同样落到 not_found(404)，而不是简报猜的"可能 400/422"。
    现状就钉现状：两者都是 404 + code=not_found + 文案"项目不存在" + 拒绝不落任何报告行。
    """
    handle = str(uuid.uuid4()) if shape == "valid-nonexistent-uuid" else "PROJ-not-a-uuid"
    payload = {
        "project_id": handle,
        "project_name": "别名项目",
        "issues": [{"issue": "未批先建", "severity": "high"}],
    }

    r = client.post(f"{REPORTS}/", json=payload, headers=auth_headers)
    assert r.status_code == 404, f"{shape} 本该 404：{r.status_code} {r.text[:300]}"
    body = r.json()
    assert body["code"] == "not_found", body
    assert body["message"] == "项目不存在", body
    # not_found("项目", body.project_id) 用的是**原始请求句柄**（不是 to_uuid_str 后的 pid），
    # 所以信封 data 里的 id 就是发进去的那个字符串。
    assert body["data"] == {"resource": "项目", "id": handle}, body
    # 拒绝必须无痕迹：一个报告行都不许多出来
    assert await _report_count(handle) == 0, "查不到项目时不得留下任何报告行"


# ══════════════════════════════════════════════════════════════════
# 查询 #2（:479）：R47 `POST /from-project/{pid}` 查不到项目 → 404
# ══════════════════════════════════════════════════════════════════


@pytest.mark.parametrize("shape", ["valid-nonexistent-uuid", "malformed-handle"])
async def test_from_project_unknown_project_is_not_found(
    client: TestClient, auth_headers, shape: str
) -> None:
    """`report_v2.py:479` 的同一句查询在 R47 上的形状：查不到 → `:485` 抛 not_found(404)。

    路径参数 `project_id: str` 不做 uuid 强校验，`to_uuid_str` 又对非 UUID 原样放行，
    所以非法句柄与合法但不存在的 uuid 今天**都**落到 not_found —— 与 R46 同一形状。
    """
    handle = str(uuid.uuid4()) if shape == "valid-nonexistent-uuid" else "not-a-uuid-xyz"

    r = client.post(f"{REPORTS}/from-project/{handle}", headers=auth_headers)
    assert r.status_code == 404, f"{shape} 本该 404：{r.status_code} {r.text[:300]}"
    body = r.json()
    assert body["code"] == "not_found", body
    assert body["message"] == "项目不存在", body
    # 这里 not_found("项目", project_id) 用的是路径里那一段原文。
    assert body["data"] == {"resource": "项目", "id": handle}, body
    assert await _report_count(handle) == 0, "项目不存在时不得留下报告行"


async def test_from_project_existence_precedes_the_gate(
    client: TestClient, auth_headers
) -> None:
    """存在性检查（:479→:485）必须**先于**门禁调用（:494）。

    这是简报"门禁与存在性的先后"那一条，也是变异 M-c 的靶：把 :485 的 raise 挪到 :494 的门禁
    调用之后，情形 A 就会先被门禁拦成 409，而不再说"项目不存在"。

    做法是不推理、直接造出"存在性会被门禁抢先"的那个形状：
      情形 A：`projects` 里没有这一行，但 `audit_findings` 里留着一条挂在同句柄上的未复核 high 结论
              —— 门禁看不见 projects、只数 findings，所以一旦抢先跑就必然 409。今天真实是 404。
      情形 B（对照）：项目**存在**且带同样的未复核 high 结论 → 门禁才会开口 409。
    """
    ghost = str(uuid.uuid4())
    await _seed_unreviewed_high_finding(ghost)  # 注意：**没有**对应的 Project 行

    a = client.post(f"{REPORTS}/from-project/{ghost}", headers=auth_headers)
    assert a.status_code == 404, f"项目不存在应当先说'项目不存在'，不该被门禁抢先：{a.status_code} {a.text[:300]}"
    assert a.json()["code"] == "not_found", a.json()
    assert a.json()["message"] == "项目不存在", a.json()
    # 不许把人引到"结论未复核"上去——这句话只可能来自门禁，出现在 404 里就说明顺序错了
    assert "未经复核" not in a.json()["message"], a.json()
    assert await _report_count(ghost) == 0, "404 这一支不落任何报告行（拒绝要无痕）"

    real = str(uuid.uuid4())
    await _seed_project(real)
    await _seed_unreviewed_high_finding(real)
    b = client.post(f"{REPORTS}/from-project/{real}", headers=auth_headers)
    assert b.status_code == 409, f"项目存在且有未复核 high 结论时门禁必须开口：{b.status_code} {b.text[:300]}"
    assert b.json()["code"] == "conflict", b.json()
    assert "未经复核" in b.json()["message"], b.json()


# ══════════════════════════════════════════════════════════════════
# 查询 #4（:527 + 投影键 :537）：底稿状态逐条印进正文，且不按状态过滤
# ══════════════════════════════════════════════════════════════════


async def test_from_project_prints_each_workpaper_status_into_the_document(
    client: TestClient, auth_headers
) -> None:
    """`report_v2.py:527` 查底稿 + `:537` 那一键 `"status": w.status` 的可观察结果。

    G1 要求"底稿状态要被印出来"：approved 与 rejected 两份底稿，正文末尾"文书依据与局限"里的
    `底稿结论状态分布` 必须**两个状态各计一次、不合并**（`_fmt_tally` 按 (-计数, 键) 排序，
    两个各 1 → `approved=1、rejected=1`）。汇总那一步**不按状态过滤**：被驳回的底稿，
    它的 conclusion 照样进正文第五节——这条不是 M-b 的目标（M-b 只删 status 键，不动 conclusion）。

    为什么从 download 读：`_to_report_response`（:237-256）的响应体里**没有正文字段**，
    `GET /{id}` 才把 `Report.content` 塞进 `data["content"]`；而 `GET /{id}/download` 返回的是
    **审计员实际拿到的那张纸的原始字节**，优先用它（简报第 4 行的裁定）。
    """
    project = str(uuid.uuid4())
    await _seed_project(project)
    approved_conclusion = "已核实工程签证手续齐备，结论：符合规范。"
    rejected_conclusion = "该底稿因取证不足被驳回，结论：不予采纳。"
    await _seed_workpapers(
        project,
        [("approved", approved_conclusion), ("rejected", rejected_conclusion)],
    )

    r = client.post(f"{REPORTS}/from-project/{project}", headers=auth_headers)
    assert r.status_code == 200, r.text[:300]
    report_id = r.json()["data"]["id"]

    dl = client.get(f"{REPORTS}/{report_id}/download", headers=auth_headers)
    assert dl.status_code == 200, dl.text[:200]
    content = dl.content.decode("utf-8")

    # 这一节必须在纸上（G1），且底稿状态分布这一行存在
    assert "底稿结论状态分布" in content, content[-600:]
    # 两个状态都出现、各自只计一次：既不被合并成一条，也不被抹成同一个值
    assert "approved=1、rejected=1" in content, (
        f"approved 与 rejected 必须分别印出、各自计数=1（不被合并）：\n{content[-600:]}"
    )
    # M-b（删掉 :537 的 status 键）的形状：投影缺 status → tally 退化为"未提供状态=2"
    assert "未提供状态" not in content, (
        "出现'未提供状态'说明底稿 status 没被读进投影（正是 M-b 要让它变红的那一步）"
    )
    # 汇总不按状态过滤：被驳回底稿的结论仍进正文
    assert approved_conclusion in content, "approved 底稿结论必须印进正文"
    assert rejected_conclusion in content, "rejected（被驳回）底稿的结论同样不得被过滤掉"


# ══════════════════════════════════════════════════════════════════
# 查询 #5（:610/:611）：R52 创建模板重名 → 拒绝 + 库里仍是 1 行
# ══════════════════════════════════════════════════════════════════


async def test_create_template_rejects_duplicate_name(
    client: TestClient, auth_headers
) -> None:
    """`report_v2.py:610` 的 `select(ReportTemplate).where(name == body.name)`（:611）命中 → `:614` 拒绝。

    现状与描述不一致，以现状为准（这是简报说的"特征化测试钉今天真实那一个"）：
    `raise bad_request("模板名称已存在")` 里的 `bad_request` 返回 `ValidationError`，
    而 `ValidationError.status_code == 422`（`app/core/exceptions.py:78-80`）——
    **不是**模块 docstring / 简报表里写的"400"。信封 code 也相应是 `validation_error`。

    别只看状态码：重名被拒后库里必须仍是 1 行（`ReportTemplate.name` 有 unique 约束，
    这条同时证明应用层查重真的拦在了写库之前）。M-a 把 :611 的匹配键改成 `body.name + "x"`
    → 应用层查重永不命中 → 撞 unique 约束 → 500，本条转红。
    """
    name = f"前置裁判自定义模板-{uuid.uuid4().hex[:12]}"
    body = {
        "name": name,
        "description": "第八刀前置裁判用",
        "format": "markdown",
        "content": "# {{title}}\n\n{{summary}}",
        "variables": ["title", "summary"],
    }

    first = client.post(TEMPLATES, json=body, headers=auth_headers)
    assert first.status_code == 200, first.text[:300]
    assert first.json()["data"]["name"] == name, first.json()
    assert await _template_count(name) == 1

    dup = client.post(TEMPLATES, json=body, headers=auth_headers)
    # 钉今天真实的那一个：422（不是 400）。见函数 docstring。
    assert dup.status_code == 422, f"重名现状是 422（bad_request→ValidationError）：{dup.status_code} {dup.text[:300]}"
    assert dup.json()["code"] == "validation_error", dup.json()
    assert dup.json()["message"] == "模板名称已存在", dup.json()
    # 状态码之外，库里仍只有一行
    assert await _template_count(name) == 1, "重名被拒后不得多插一行"
