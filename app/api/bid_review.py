"""招投标审查 API — 围标串标检测核心模块。

提供:
  - 围串标检测（POST /bid-review/collusion/detect）
  - 串标分析（POST /bid-review/collusion/analyze）
  - 相似度矩阵（GET /bid-review/collusion/similarity-matrix）
  - 合规审查（POST /bid-review/compliance/check）

结论存储（Phase 1 Task 3 / R5）:
  - 检测运行、跨项目筛查、串标审查记录、合规审查记录一律写入 `audit_findings`
    （见 app/services/finding_service.py），进程重启不再丢失结论。
    原先承载这三类结论的三个模块级 dict 已整体删除 —— 读路径都来自数据库后，
    留一份"写了不读"的缓存只会让人误判状态。
  - Phase 2 Task 5B 把剩下的五类过程产物全部落库（表 `bid_review_artifacts`，
    唯一读写口 `app/services/bid_artifact_service.py`）。五类 = `kind` 的五个取值：
    **compliance_result**（`/compliance/check`、`/compliance/analyze` 的结果与
    `/compliance/results` 的列表）、**document**（`/documents/upload` 的元数据，
    并新增读取端点 `GET /bid-review/documents/{doc_id}` —— 那份元数据历史上
    **只写不读**，用户上传后完全取不回来）、**full_review**
    （`/full-review/records*` 与 `/records*` 的读写删）、**report**
    （`/reports*` 的列表/登记/取回/下载/删除；列表改为真分页，
    下载字节与迁移前逐字一致，见 `_report_download_response`）、
    **batch_result**（`/documents/upload` 的批量分析结果与
    `/documents/batch/{id}`、`/documents/batch/{id}/image-matches`）。
    本文件**不再有模块级 dict 充当任何产物的权威存储**，守卫用例见
    `tests/test_bid_review_artifact_endpoints.py::test_no_module_level_dict_is_left_as_storage`。
    `POST /records` 过去铸一个 `rec-` 句柄返回却哪儿都不写（幽灵记录），现在写进
    `full_review` 并保留句柄，回归用例钉"返回的句柄必须能 GET 到"。
  - 来源标记（R6）：本模块全部结论出自规则引擎，落库时恒为
    source="rule_engine" / llm_provider="none"，绝不伪造成 llm/hybrid/mock。

授权（Phase 1 修复轮 2 / FIX-R2c + Task 5 修复轮 FIX-2）:
  - 三个 DELETE 端点（`/collusion/records/{id}`、`/compliance/records/{id}`、
    `/records/{id}`）不再只认"已登录"，改为 `require_action(Resource.DATA, Action.DELETE)`
    —— 权限矩阵里这一档只给 admin/superadmin。已落库的审计结论谁能删是 Phase 1 的
    硬指标，不是回归而是补漏，已记 docs/KNOWN_GAPS.md N44。
  - 两个 record **创建**端点（`POST /collusion/records`、`POST /compliance/records`）
    改为 `require_action(Resource.DATA, Action.CREATE)`（auditor/admin/superadmin）。
    它们把请求体里的 `severity` 直接写成结论行的严重度，而 Task 5 的门禁正是按这一列
    拦正式文书：登录即能写 意味着任何人都能 jam 别人家的项目（评审 Critical #2，
    已 [proved]）。同一列在落库前还要过 `finding_service.normalize_severity()`，
    词表外的值一律 medium + warning —— 授权挡住"谁能写"，词表挡住"写成什么"。
  - **本轮没有收紧**的：`/collusion/detect`、`/collusion/screen-cross-project` 这类
    "从调用方给的数据里算结论"的端点仍按原样只要求登录（裁定明确：它们是计算，不是
    人工登记的结论；有用例 `test_detect_endpoints_keep_their_current_gate_fix2` 钉住
    今天的行为，免得后来人以为已全覆盖）。其余读路由同样维持原状，扩面属 Phase 3。

文书产出与门禁（Phase 1 Task 5 修复轮 2 / FIX2-3，评审 Important #7）:
  - `POST /bid-review/reports` 是一个**文书产出方**：它登记的东西会被
    `GET /bid-review/reports/{id}/download` 当作"审查报告.txt"发给使用者，
    带 `status="completed"` 的对外形状，而 Task 5 的门禁过去完全看不见它。
    现在请求体带 `project_id` 时先认项目（不存在即 404）、再过
    `app/services/report_gate.py::assert_reportable`（未复核高危结论即 409），
    **被拒不写进 `bid_review_artifacts`**（写发生在门禁之后，409/404 时事务回滚，
    所以既列不出来也下载不到 —— 有用例钉住）。
  - 仍**没有**被门禁覆盖的两件事，记在 docs/KNOWN_GAPS.md N55，不臆造门禁：
    请求体不带 `project_id` 时（没有可判断的归档键）与这份"报告"整体是调用方自报的文本。
    （Phase 2 Task 5B 改的是"存在哪儿"：报告现在是一行产物，不再随进程消失；
    N55 里"重启即丢"那半句已不成立，台账在同一工作项里更新。）
  - 行号会漂，所以本文件不再用 `:NNN` 指代自身位置，一律写路由名或函数名。
"""
from __future__ import annotations

import asyncio
import json
import weakref
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from fastapi import (
    APIRouter,
    Body,
    Depends,
    File,
    Form,
    HTTPException,
    Path as FPath,
    Query,
    Request,
    Response,
    UploadFile,
)
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db, get_db_transaction
from app.api.response import api_success
from app.core.errors import not_found
from app.core.exceptions import AppError, ServiceUnavailableError
from app.core.logging import get_logger
from app.core.offload import run_blocking
from app.core.permissions import Action, Resource, require_action
from app.infrastructure.bid_models import (
    KIND_BATCH_RESULT,
    KIND_COMPLIANCE_RESULT,
    KIND_DOCUMENT,
    KIND_FULL_REVIEW,
    KIND_REPORT,
)
from app.infrastructure.models import Project
from app.services.bid_artifact_service import (
    MAX_PAGE_SIZE,
    delete_artifact,
    get_artifact,
    list_artifacts,
    payload_of,
    save_artifact,
)
from app.services.bid_collusion import (
    get_collusion_detector,
    get_evidence_chain_assessor,
    result_to_dict,
)
from app.services.finding_service import (
    ENVELOPE_KIND,
    delete_findings_by_ref,
    find_findings_by_ref,
    finding_detail,
    legacy_payload,
    list_findings,
    record_findings,
    record_raw_finding,
)
from app.services.report_gate import assert_reportable_traced

logger = get_logger("audit.api.bid_review")

router = APIRouter(dependencies=[Depends(get_current_user)])


def _ok(**kwargs) -> dict:
    return api_success(data=kwargs)


def _empty_page() -> dict:
    return api_success(data={"items": [], "total": 0, "page": 1, "page_size": 20})


# 结论落库时使用的模块名与真实来源标记（R6）
_MODULE = "bid_review"
_RULE_META = {"source": "rule_engine", "llm_provider": "none"}

# 检测/筛查 summary 里的风险口径 → audit_findings.severity 的既定词表
_RISK_LEVEL_TO_SEVERITY = {"高风险": "high", "中风险": "medium", "低风险": "low"}

# 一次检测运行由"1 条信封 + N 条结论"组成，删除时按这套 kind 整体清理。
# 信封 kind 不在这里重复定义：它只能来自 finding_service.ENVELOPE_KIND
# （`ENVELOPE_KINDS` 就是由它组成的集合），否则默认排除口径与本模块的
# kind 字面量迟早会各说各话（评审 FIX-R2e）。结论 kind 是本模块自己写的 detection。
_CONCLUSION_KIND = "detection"
_RUN_KINDS: tuple[str, ...] = (ENVELOPE_KIND, _CONCLUSION_KIND)
_RECORD_KINDS = ("collusion", "compliance")


def _run_severity(payload: dict) -> str:
    """把规则引擎给出的风险等级折算成行上的 severity，默认 medium。"""
    level = str((payload.get("summary") or {}).get("risk_level") or "")
    return _RISK_LEVEL_TO_SEVERITY.get(level, "medium")


def _record_title(record: dict, record_id: str) -> str:
    """R5 的标题规则：title → name → issue → 兜底为记录 ID。"""
    return str(record.get("title") or record.get("name") or record.get("issue") or f"审查记录 {record_id}")


def _apply_server_handle(record: dict, *, handle: str, body: dict, endpoint: str, user: dict | None) -> dict:
    """把响应与落库里的 `id` 钉在**服务端句柄**上（Phase 2 Task 5 修复轮 F-2 裁定）。

    形状病在这里：三条登记端点都返回 `{…, **body}`，body 自带 `id` 时 `data.id` 会被客户端
    那个值覆盖，**而行存在服务端 `ref_id` 下** —— 调用方拿响应里的 id 去 `GET /reports/{id}`
    落到 `status="unknown"` 兜底体、`DELETE` 删 0 行、列表里也搜不到。本任务立的裁定是
    "交出去的句柄必须 GET 得到"，所以句柄只能有一份权威。

    **为什么不反过来**（拿 body 的 id 当 `ref_id`）：`bid_review_artifacts` 的唯一键是
    `kind + ref_id`，**不含 `project_id`** —— 两个项目各自用一个自报句柄（例如都叫
    "2026年审计报告"）就会**静默覆盖掉对方的产物**。幽灵句柄是取不回来，那个是丢别人的数据。

    这是**对外可见的行为变化**（调用方原来拿到自己写进去的 id，现在拿到能查回来的那一个），
    所以不许静默替换：替换过就 `logger.warning` 留痕，口径见 `docs/KNOWN_GAPS.md` 9-B。
    """
    declared = body.get("id")
    declared_text = str(declared).strip() if declared is not None else ""
    if declared_text and declared_text != handle:
        logger.warning(
            "客户端自报句柄已被服务端句柄替换: endpoint=%s 客户端自报=%r 服务端句柄=%s user=%s"
            "（响应与库里的 id 一律认服务端句柄；唯一键 kind+ref_id 不含 project_id，"
            "采信客户端句柄会让跨项目撞车静默覆盖别人的产物）",
            endpoint,
            declared,
            handle,
            (user or {}).get("id"),
        )
    record["id"] = handle
    return record


def _record_severity(record: dict) -> str:
    """取记录里的严重度**原文**（缺省 medium）。

    这里刻意不做校验：真正的收口在 `finding_service._new_finding()` →
    `normalize_severity()`（修复轮 FIX-2），`record_findings()` 与
    `record_raw_finding()` 两条写路径共用同一个词表，端点侧再判一次只会分裂口径。
    原文仍然留在 `detail_json` 与响应负载里（那是调用方说的话，不是结论的级别）。
    """
    return str(record.get("severity") or "medium")


def _project_ref(body: dict, run_id: str) -> str:
    """R5：project_id 这一列在没有项目上下文时退化为该运行/记录自身的 ID（N42）。

    这里必须先 strip（评审 FIX-R2b）：`body.get("project_id") or run_id` 里
    `"   "` 是 truthy，会一路走到服务层的 `_normalize_project_id()` 并抛 ValueError
    —— 服务层那道守卫是对的（NOT NULL 列 + N42 的句柄不能是空值），但一个用户手抖
    敲出的空格不该把一次**已经算完**的检测整个打成 500 并回滚。端点是"用户给的值
    变成没意义"的地方，所以规范化放在端点侧：空白就当成没填，退回本次运行句柄。
    """
    return str(body.get("project_id") or "").strip() or run_id


async def _store_detection_run(
    session: AsyncSession,
    *,
    body: dict,
    run_id: str,
    title: str,
    payload: dict,
    ref_key: str,
    user: dict | None,
) -> None:
    """一次检测/筛查落库：1 条 detection_run 信封 + 每条 finding 一行 detection。

    信封与结论分开存（R5）：
      - 信封保存整个响应 dict，`/collusion/results`、`/collusion/evidence-chain`、
        相似度矩阵靠它逐键还原历史响应（summary / risk_score 不能被重建出来，
        否则审计员重启后看到的风险等级会被悄悄改掉）；
      - 结论（findings）各自成行，才是真正要长期可追溯的审计结论。
    每条结论把本次运行的编号写进自己的 detail，这样按编号能整批找回、也能整批删除。
    """
    project_id = _project_ref(body, run_id)
    await record_raw_finding(
        session,
        project_id=project_id,
        module=_MODULE,
        kind=ENVELOPE_KIND,
        title=title,
        detail=payload,
        severity=_run_severity(payload),
        source_meta=_RULE_META,
        user_id=(user or {}).get("id"),
    )
    items = [{**f, ref_key: run_id} for f in payload.get("findings", []) if isinstance(f, dict)]
    if items:
        await record_findings(
            session,
            project_id=project_id,
            module=_MODULE,
            kind=_CONCLUSION_KIND,
            items=items,
            source_meta=_RULE_META,
            user_id=(user or {}).get("id"),
        )


@router.post("/collusion/detect", summary="检测围标串标")
async def detect_collusion(
    request: Request,
    body: dict = Body(default_factory=dict),
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_transaction),
):
    """
    根据投标数据检测围标串标嫌疑。

    Body 格式:
    ```json
    {
      "project_name": "XX工程招标项目",
      "control_price": 10000000,
      "bidders": [
        {
          "company_name": "A建设有限公司",
          "bid_price": 9850000,
          "legal_person": "张三",
          "mac_address": "00:1A:2B:3C:4D:5E",
          "ip_address": "192.168.1.100",
          "is_winner": true
        },
        ...
      ]
    }
    ```

    可选 "project_id"：提供则本次检测的信封与结论都按该项目归档；不提供时
    以本次检测 ID 作为归档键（audit_findings.project_id 的第二重含义，
    docs/KNOWN_GAPS.md N42）。检测结论会写入 audit_findings（kind=detection），
    本次运行的完整响应另存一行 kind=detection_run 的信封，重启后仍可查回。
    """
    project_name = body.get("project_name", "未知项目")
    control_price = float(body.get("control_price", 0) or 0)
    bidders = body.get("bidders", [])

    if not bidders:
        return _ok(
            detection_id=f"cd-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}",
            status="completed",
            suspicious_count=0,
            summary={"risk_level": "无法评估", "risk_score": 0, "findings_count": 0, "message": "未提供投标人数据"},
            findings=[],
        )

    detector = get_collusion_detector()
    result = detector.analyze(project_name, bidders, control_price)
    result_dict = result_to_dict(result)

    detection_id = f"cd-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}"
    result_dict["detection_id"] = detection_id
    result_dict["status"] = "completed"
    result_dict["risk_summary"] = result.summary
    await _store_detection_run(
        session,
        body=body,
        run_id=detection_id,
        title=f"检测 {project_name}",
        payload=result_dict,
        ref_key="detection_id",
        user=user,
    )

    logger.info("围串标检测完成: project=%s, bidders=%d, findings=%d, risk=%s",
                project_name, len(bidders), len(result.findings), result.summary.get("risk_level"))

    return _ok(**result_dict)


@router.post("/collusion/analyze", summary="深度分析围串标")
async def analyze_collusion(
    request: Request,
    body: dict = Body(default_factory=dict),
    user: dict = Depends(get_current_user),
):
    """深度串标分析（包含报价规律分析、关联关系网络等）。"""
    project_name = body.get("project_name", "未知项目")
    control_price = float(body.get("control_price", 0) or 0)
    bidders = body.get("bidders", [])

    if not bidders:
        return _ok(
            analysis_id=f"ca-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}",
            status="completed",
            findings=[],
            summary={"risk_level": "无数据", "risk_score": 0},
        )

    detector = get_collusion_detector()
    result = detector.analyze(project_name, bidders, control_price)
    rd = result_to_dict(result)

    findings_by_severity = {"重大": 0, "重要": 0, "一般": 0}
    for f in rd["findings"]:
        sev = f.get("severity", "一般")
        findings_by_severity[sev] = findings_by_severity.get(sev, 0) + 1

    involved_bidders = set()
    for f in rd["findings"]:
        for b in f.get("bidders", []):
            involved_bidders.add(b)

    return _ok(
        analysis_id=f"ca-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}",
        status="completed",
        project_name=project_name,
        bid_count=len(bidders),
        findings=rd["findings"],
        suspicious_pairs=rd["suspicious_pairs"],
        summary=rd["summary"],
        findings_by_severity=findings_by_severity,
        involved_bidders=list(involved_bidders),
        risk_groups=rd["risk_groups"],
    )


@router.post("/collusion/screen-cross-project", summary="全量数据筛查(文章第1/3/4/5步)")
async def screen_cross_project(
    request: Request,
    body: dict = Body(default_factory=dict),
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_transaction),
):
    """对被审计单位全量投标项目清单执行围串标筛查(文章5步审计路径)。

    整合能力:
      - 第1步 跨项目4种嫌疑判据(供应商集中/采购工程师固定/投标失败后中标/频率异常)
      - 第3步 陪标高风险画像(3特征聚合)
      - 第4步 4类证据完整性评估(同质化/关联穿透/资金往来/采购端串通)
      - 第5步 证据分层与分层次表述(疑点/待核实/已定性)

    Body 格式:
    {
      "projects": [
        {
          "project_name": "XX采购项目1",
          "purchase_engineer": "张工",
          "bidders": [
            {"company_name":"A公司","is_winner":true,"bid_price":100,
             "parent_company":"X集团","invitation_type":"directed"},
            ...
          ]
        },
        ...
      ]
    }
    """
    projects = body.get("projects", [])
    if not projects:
        return _ok(
            screening_id=f"sc-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}",
            status="completed",
            summary={"risk_level": "无法评估", "risk_score": 0,
                     "message": "未提供项目数据"},
            findings=[],
            profiles=[],
            evidence_chain={},
        )

    detector = get_collusion_detector()
    result = detector.analyze_cross_project_screening(projects)
    rd = result_to_dict(result)

    screening_id = f"sc-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}"
    rd["screening_id"] = screening_id
    rd["status"] = "completed"
    await _store_detection_run(
        session,
        body=body,
        run_id=screening_id,
        title=f"跨项目筛查 {len(projects)} 个项目",
        payload=rd,
        ref_key="screening_id",
        user=user,
    )

    logger.info("全量筛查完成: projects=%d, findings=%d, risk=%s, evidence_chain=%s",
                len(projects), len(result.findings),
                result.summary.get("risk_level"),
                result.summary.get("evidence_chain_completeness"))

    return _ok(**rd)


@router.get("/collusion/evidence-chain", summary="4类证据完整性评估")
async def assess_evidence_chain(
    request: Request,
    detection_id: str = Query(..., description="检测结果ID(来自 detect/analyze/screen-cross-project)"),
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    """基于已有检测结果,评估文章第4步4类证据完整性。

    返回:
      - categories: 4类证据各自命中情况与完整性
      - overall_completeness: 总体完整性(0~1)
      - is_complete_chain: 是否构成完整证据链
      - gap_actions: 缺失证据类的补充取证建议
    """
    rows = await find_findings_by_ref(
        session, module=_MODULE, ref=detection_id, kinds=(ENVELOPE_KIND,)
    )
    if not rows:
        raise HTTPException(404, f"检测结果不存在: {detection_id}")
    result_data = finding_detail(rows[0])

    # 将 dict findings 还原为简单对象供 assessor 使用
    findings_list = result_data.get("findings", [])
    assessor = get_evidence_chain_assessor()

    # 构造轻量 finding 对象(assessor 只用到 finding_type/title/severity)
    class _LiteFinding:
        def __init__(self, d: dict):
            self.finding_type = d.get("type", "")
            self.title = d.get("title", "")
            self.severity = d.get("severity", "")

    lite_findings = [_LiteFinding(f) for f in findings_list]
    assessment = assessor.assess(lite_findings)  # type: ignore[arg-type]
    return _ok(detection_id=detection_id, **assessment)


@router.get("/collusion/results", summary="查询串标检测结果")
async def list_collusion_results(
    request: Request,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    """列表来自 audit_findings 的 detection_run 信封行（重启后仍然在）。

    排序沿用历史口径：按 detection_id 倒序，跨项目筛查（只有 screening_id）在旧实现里
    取到空串、排在末尾 —— 那是历史响应的一部分，本步不改行为，只做数据源迁移。
    """
    rows = await list_findings(session, module=_MODULE, kind=ENVELOPE_KIND, limit=500)
    items = [legacy_payload(r) for r in rows]
    items.sort(key=lambda x: x.get("detection_id", ""), reverse=True)
    start = (page - 1) * page_size
    end = start + page_size
    return _ok(
        items=items[start:end],
        total=len(items),
        page=page,
        page_size=page_size,
    )


@router.get("/collusion/records", summary="查询审查记录")
async def list_collusion_review_records(
    request: Request,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    rows = await list_findings(session, module=_MODULE, kind="collusion", limit=500)
    items = [legacy_payload(r) for r in rows]
    items.sort(key=lambda x: x.get("id", ""), reverse=True)
    start = (page - 1) * page_size
    return _ok(items=items[start:start + page_size], total=len(items), page=page, page_size=page_size)


@router.post("/collusion/records", summary="创建审查记录")
async def create_collusion_record(
    request: Request,
    body: dict = Body(default_factory=dict),
    user: dict = Depends(require_action(Resource.DATA, Action.CREATE)),
    session: AsyncSession = Depends(get_db_transaction),
):
    """落一条可被复核的串标审查结论，需要 `(DATA, CREATE)`（修复轮 FIX-2）。

    这条路由原先只靠 router 级的 `Depends(get_current_user)`，而 `severity` 取自请求体
    （`_record_severity`）—— 评审 [proved] 一个新注册的 role=user 账号 POST
    `{"project_id": 别人的项目, "severity": "high"}` 拿到 200，此后该项目对管理员的
    每一条正式文书都 409。结论表不能是"登录了就能投书"的信箱，姿势与
    FIX-R2c 收紧三个 DELETE 端点一致（`app/api/data_collection.py:226` 同形）。
    severity 本身另有一层：落库前由 `finding_service.normalize_severity()` 按词表归一，
    词表外的值只能是 medium（见该模块 docstring）。

    句柄（收口轮工作项 4）：响应与 `detail_json` 里的 `id` **一律是服务端那个 `cr-<时间戳>`**，
    body 自带 `id` 会被替换并打 warning。GET/DELETE 走 `find_findings_by_ref()` 的两步查找，
    第二步是从 `detail_json` 里捞编号 —— 采信客户端编号等于给同一行发第二份权威，
    两个项目用同一个自报编号时还会跨项目互相读到/删掉对方的行。
    """
    record_id = f"cr-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}"
    # 句柄只有一份权威（收口轮工作项 4；Task 5 修复轮 F-2 的裁定补到这两条端点上）：
    # 以前这里是 `{"id": record_id, …, **body}`，body 自带 `id` 就把服务端句柄顶掉，
    # 而那个自报编号会进 `detail_json` 并被 `finding_service.find_findings_by_ref()` 的
    # 第二步查找（`:500-511`，LIKE 预筛 + `_row_carries_ref()` 复核）当成合法键，删除同一个判据 ——
    # 一行两个权威，且两个项目用同一个自报编号时能跨项目读到/删掉别人的行。
    record = _apply_server_handle(
        {"status": "pending", "created_by": user.get("id"), "created_at": datetime.utcnow().isoformat() + "Z", **body},
        handle=record_id,
        body=body,
        endpoint="POST /collusion/records",
        user=user,
    )
    await record_raw_finding(
        session,
        project_id=_project_ref(body, record_id),
        module=_MODULE,
        kind="collusion",
        title=_record_title(record, record_id),
        detail=record,
        severity=_record_severity(record),
        source_meta=_RULE_META,
        user_id=user.get("id"),
    )
    return _ok(**record)


@router.delete("/collusion/records/{record_id}")
async def delete_collusion_record(
    request: Request,
    record_id: str = FPath(...),
    user: dict = Depends(require_action(Resource.DATA, Action.DELETE)),
    session: AsyncSession = Depends(get_db_transaction),
):
    """硬删除（与历史 API 行为一致）。已落库的审计结论被无痕删除是合规隐患，
    正解是 Task 5 的 reviewed/审批流程，见 docs/KNOWN_GAPS.md N43。

    鉴权（评审 FIX-R2c）：本路由原先只靠 router 上的 `Depends(get_current_user)`，
    等于任何登录用户都能删掉已落库的审计结论。权限矩阵里 `(DATA, DELETE)` 只给
    admin/superadmin（`app/core/permissions.py`），这里按矩阵收口，姿势与
    `app/api/data_collection.py:226` 一致。这是一处**行为变化**，已记 N44。
    """
    await delete_findings_by_ref(session, module=_MODULE, ref=record_id, kinds=_RUN_KINDS + ("collusion",))
    return _ok(id=record_id, deleted=True)


@router.get("/collusion/similarity-matrix", summary="投标人相似度矩阵")
async def collusion_similarity_matrix(
    request: Request,
    detection_id: str = Query(None),
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    """
    返回投标人两两之间的相似度矩阵，用于前端热力图展示。
    如果指定detection_id则返回对应检测结果的矩阵，否则返回空结构。
    """
    rows = (
        await find_findings_by_ref(session, module=_MODULE, ref=detection_id, kinds=(ENVELOPE_KIND,))
        if detection_id
        else []
    )
    if rows:
        result_data = finding_detail(rows[0])
        bidders_set = set()
        for f in result_data.get("findings", []):
            for b in f.get("bidders", []):
                bidders_set.add(b)
        bidders_list = list(bidders_set)
        matrix = []
        for i, b1 in enumerate(bidders_list):
            for j, b2 in enumerate(bidders_list):
                if i < j:
                    pair_sim = 0.0
                    reasons = []
                    for f in result_data.get("findings", []):
                        if b1 in f.get("bidders", []) and b2 in f.get("bidders", []):
                            pair_sim += f.get("risk_score", 0) / 25.0
                            reasons.append(f.get("title", ""))
                    matrix.append({
                        "bidder_a": b1,
                        "bidder_b": b2,
                        "similarity": min(1.0, round(pair_sim, 2)),
                        "reasons": reasons,
                    })
        return _ok(
            matrix=matrix,
            bidders=bidders_list,
            summary=f"共{bidders_list.__len__()}家投标人，发现{len(matrix)}对可疑组合",
        )
    return _ok(matrix=[], bidders=[], summary="暂无串标分析数据，请先执行检测")


@router.post("/collusion/analyze-stream")
async def analyze_collusion_stream(
    request: Request,
    body: dict = Body(default_factory=dict),
    user: dict = Depends(get_current_user),
):
    """SSE 流式分析。"""
    import json

    from fastapi.responses import StreamingResponse

    project_name = body.get("project_name", "未知项目")
    bidders = body.get("bidders", [])

    async def generate():
        yield f"data: {json.dumps({'type': 'progress', 'stage': 'start', 'message': '开始分析...', 'progress': 10})}\n\n"
        if bidders:
            yield f"data: {json.dumps({'type': 'progress', 'stage': 'metadata', 'message': '检查元数据雷同...', 'progress': 30})}\n\n"
            yield f"data: {json.dumps({'type': 'progress', 'stage': 'price', 'message': '分析报价规律...', 'progress': 60})}\n\n"
            yield f"data: {json.dumps({'type': 'progress', 'stage': 'relation', 'message': '检查关联关系...', 'progress': 85})}\n\n"
            detector = get_collusion_detector()
            result = detector.analyze(project_name, bidders, float(body.get("control_price", 0) or 0))
            rd = result_to_dict(result)
            yield f"data: {json.dumps({'type': 'done', **rd})}\n\n"
        else:
            yield f"data: {json.dumps({'type': 'done', 'findings': [], 'summary': {'risk_level': '无数据'}})}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(generate(), media_type="text/event-stream")


# ─── 合规审查 ───

@router.post("/compliance/check", summary="招投标合规检查")
async def check_compliance(
    request: Request,
    body: dict = Body(default_factory=dict),
    user: dict | None = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_transaction),
):
    """
    招投标合规检查，返回合规问题清单。
    检查项包括:
      - 是否应招未招
      - 公告时间合规性
      - 评标委员会组成合规性
      - 投标人资格条件是否排他
      - 中标通知书发放时效
      - 合同签订时效

    结果按 `kind="compliance_result"` 写进 `bid_review_artifacts`（Phase 2 Task 5B）。
    此前它住的是本模块的一个进程级 dict：进程一重启，`/compliance/results`
    就返回空列表，调用方分不清"检查没做过"和"结果没了"。句柄仍是 `cc-<时间戳>`，
    同一秒内的两次检查走服务层的 upsert（与旧 dict 的覆盖语义一致，不新增行为）。
    """
    issues = []
    body.get("project_type", "")
    body.get("bid_eval_days", 0)
    notice_period = body.get("notice_period_days", 0)
    committee_count = body.get("committee_count", 0)
    expert_ratio = body.get("expert_ratio", 0.0)
    contract_days = body.get("contract_sign_days", 0)
    estimated_amount = float(body.get("estimated_amount", 0) or 0)

    if estimated_amount >= 4000000 and not body.get("open_bidding", True):
        issues.append({"type": "no_public_bidding", "severity": "重大", "description": "施工单项合同估算价≥400万元必须公开招标"})
    if notice_period and notice_period < 20:
        issues.append({"type": "short_notice", "severity": "重要", "description": f"招标公告发布至投标截止不足20天（当前{notice_period}天）"})
    if committee_count and committee_count < 5:
        issues.append({"type": "small_committee", "severity": "重要", "description": f"评标委员会成员不足5人（当前{committee_count}人）"})
    if expert_ratio and expert_ratio < 2/3:
        issues.append({"type": "low_expert_ratio", "severity": "重要", "description": f"评标专家占比不足三分之二（当前{expert_ratio*100:.0f}%）"})
    if contract_days and contract_days > 30:
        issues.append({"type": "late_contract", "severity": "一般", "description": f"中标通知书发出后超过30天才签订合同（{contract_days}天）"})

    compliant = len(issues) == 0
    check_id = f"cc-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}"
    risk_level = "高风险" if any(i["severity"] == "重大" for i in issues) else "中风险" if issues else "合规"
    result_data = {
        "check_id": check_id,
        "status": "completed",
        "compliant": compliant,
        "issues": issues,
        "issues_count": len(issues),
        "risk_level": risk_level,
        "project_id": body.get("project_id", ""),
        "project_name": body.get("project_name", ""),
        "created_at": datetime.utcnow().isoformat() + "Z",
    }
    await save_artifact(
        session,
        kind=KIND_COMPLIANCE_RESULT,
        ref_id=check_id,
        title=f"合规检查 {str(body.get('project_name') or '').strip() or '未命名项目'}",
        payload=result_data,
        project_id=str(body.get("project_id") or "").strip() or None,
        project_name=str(body.get("project_name") or "").strip(),
        status="completed",
        user_id=(user or {}).get("id"),
    )
    return _ok(**result_data)


def _check_compliance_internal(body: dict) -> list[dict]:
    """纯逻辑合规检查，不依赖FastAPI上下文，供内部调用。"""
    issues = []
    notice_period = body.get("notice_period_days", 0)
    committee_count = body.get("committee_count", 0)
    expert_ratio = body.get("expert_ratio", 0.0)
    contract_days = body.get("contract_sign_days", 0)
    estimated_amount = float(body.get("estimated_amount", 0) or 0)

    if estimated_amount >= 4000000 and not body.get("open_bidding", True):
        issues.append({"type": "no_public_bidding", "severity": "重大", "description": "施工单项合同估算价≥400万元必须公开招标"})
    if notice_period and notice_period < 20:
        issues.append({"type": "short_notice", "severity": "重要", "description": f"招标公告发布至投标截止不足20天（当前{notice_period}天）"})
    if committee_count and committee_count < 5:
        issues.append({"type": "small_committee", "severity": "重要", "description": f"评标委员会成员不足5人（当前{committee_count}人）"})
    if expert_ratio and expert_ratio < 2/3:
        issues.append({"type": "low_expert_ratio", "severity": "重要", "description": f"评标专家占比不足三分之二（当前{expert_ratio*100:.0f}%）"})
    if contract_days and contract_days > 30:
        issues.append({"type": "late_contract", "severity": "一般", "description": f"中标通知书发出后超过30天才签订合同（{contract_days}天）"})
    return issues


@router.get("/compliance/results", summary="查询合规检查结果")
async def list_compliance_results(
    request: Request,
    project_id: str | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    """合规检查结果列表（读 `bid_review_artifacts`，Phase 2 Task 5B）。

    `total` 是全量条数、不是本页长度（服务层单独 count），排序改为
    `created_at DESC, ref_id ASC`：句柄是 `cc-<秒级时间戳>`，所以顺序与过去的
    `check_id` 逆序一致，多出来的 `ref_id` 只是同一秒内的确定性 tiebreak。
    """
    rows, total = await list_artifacts(
        session,
        kind=KIND_COMPLIANCE_RESULT,
        project_id=project_id,
        page=page,
        page_size=page_size,
    )
    return _ok(items=[payload_of(row) for row in rows], total=total, page=page, page_size=page_size)


@router.get("/compliance/records")
async def list_compliance_review_records(
    request: Request,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    rows = await list_findings(session, module=_MODULE, kind="compliance", limit=500)
    items = [legacy_payload(r) for r in rows]
    items.sort(key=lambda x: x.get("id", ""), reverse=True)
    start = (page - 1) * page_size
    return _ok(items=items[start:start + page_size], total=len(items), page=page, page_size=page_size)


@router.post("/compliance/records")
async def create_compliance_record(
    request: Request,
    body: dict = Body(default_factory=dict),
    user: dict = Depends(require_action(Resource.DATA, Action.CREATE)),
    session: AsyncSession = Depends(get_db_transaction),
):
    """落一条可被复核的合规审查结论，需要 `(DATA, CREATE)`（修复轮 FIX-2）。

    与 `/collusion/records` 同一个洞、同一味药：`severity` 来自请求体、路由只认"已登录"，
    任何人都能凭一个词把某个项目的文书流水线拦住。
    句柄同那条：响应与库里的 `id` 认服务端那个 `cpr-<时间戳>`，自报编号被替换时留 warning
    （收口轮工作项 4；这一步查找的第二步会从 `detail_json` 捞编号，两份权威必然出错）。
    """
    record_id = f"cpr-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}"
    # 同 /collusion/records：句柄只有服务端那一份是权威（收口轮工作项 4）。
    record = _apply_server_handle(
        {"status": "pending", "created_at": datetime.utcnow().isoformat() + "Z", **body},
        handle=record_id,
        body=body,
        endpoint="POST /compliance/records",
        user=user,
    )
    await record_raw_finding(
        session,
        project_id=_project_ref(body, record_id),
        module=_MODULE,
        kind="compliance",
        title=_record_title(record, record_id),
        detail=record,
        severity=_record_severity(record),
        source_meta=_RULE_META,
        user_id=user.get("id"),
    )
    return _ok(**record)


@router.get("/compliance/records/{record_id}")
async def get_compliance_record(
    request: Request,
    record_id: str = FPath(...),
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    rows = await find_findings_by_ref(session, module=_MODULE, ref=record_id, kinds=("compliance",))
    rec = legacy_payload(rows[0]) if rows else {"id": record_id, "status": "unknown"}
    return _ok(**rec)


@router.delete("/compliance/records/{record_id}")
async def delete_compliance_record(
    request: Request,
    record_id: str = FPath(...),
    user: dict = Depends(require_action(Resource.DATA, Action.DELETE)),
    session: AsyncSession = Depends(get_db_transaction),
):
    """硬删除，同 /collusion/records/{id}（合规隐患见 N43，鉴权按矩阵收口见 FIX-R2c/N44）。"""
    await delete_findings_by_ref(session, module=_MODULE, ref=record_id, kinds=("compliance",))
    return _ok(id=record_id, deleted=True)


@router.post("/compliance/analyze")
async def analyze_compliance(
    request: Request,
    body: dict = Body(default_factory=dict),
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_transaction),
):
    """与 `/compliance/check` 同一实现，因此同样把结果落进 `bid_review_artifacts`
    （kind=compliance_result）。session 必须透传：漏掉它的话这条别名路径会写不进库，
    而它的响应形状与 `/check` 一模一样，没人能看出少了一行。"""
    return await check_compliance(request, body, user, session)


@router.post("/compliance/analyze-stream")
async def analyze_compliance_stream(
    request: Request,
    body: dict = Body(default_factory=dict),
    user: dict = Depends(get_current_user),
):
    import json

    from fastapi.responses import StreamingResponse

    async def generate():
        yield f"data: {json.dumps({'type': 'progress', 'message': '检查招标程序合规性...', 'progress': 30})}\n\n"
        yield f"data: {json.dumps({'type': 'progress', 'message': '检查评标过程合规性...', 'progress': 60})}\n\n"
        yield f"data: {json.dumps({'type': 'done', 'findings': []})}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(generate(), media_type="text/event-stream")


# ─── 全流程审查 ───

@router.get("/full-review/records")
async def list_full_review_records(
    request: Request,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    """全流程审查记录列表（读 `bid_review_artifacts`，kind=full_review，Phase 2 Task 5B）。

    `total` 是全量条数（服务层单独 count），不再是本页长度。
    """
    rows, total = await list_artifacts(
        session, kind=KIND_FULL_REVIEW, page=page, page_size=page_size
    )
    return _ok(items=[payload_of(row) for row in rows], total=total, page=page, page_size=page_size)


@router.post("/full-review/records")
async def create_full_review_record(
    request: Request,
    body: dict = Body(default_factory=dict),
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_transaction),
):
    """登记一条全流程审查记录并落库（kind=full_review）。

    句柄仍是 `fr-<时间戳>`；`project_id` 只作过滤键，**不像 `audit_findings` 那样
    退化成运行句柄**（N42 那一重含义是结论表独有的，产物表的 project_id 可空）。
    **响应与库里的 `id` 一律是服务端那个句柄**（修复轮 F-2）：body 自带 `id` 时它会被替换掉并
    打 warning，因为交出去的句柄必须 GET 得到，而客户端的编号在库里没有对应行。
    鉴权与过去一致（只要登录），本任务不动权限面。
    """
    record_id = f"fr-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}"
    record = _apply_server_handle(
        {"status": "pending", "created_at": datetime.utcnow().isoformat() + "Z", **body},
        handle=record_id,
        body=body,
        endpoint="POST /full-review/records",
        user=user,
    )
    await save_artifact(
        session,
        kind=KIND_FULL_REVIEW,
        ref_id=record_id,
        title=_record_title(record, record_id),
        payload=record,
        project_id=str(body.get("project_id") or "").strip() or None,
        project_name=str(body.get("project_name") or "").strip(),
        status=str(record.get("status") or "pending"),
        user_id=user.get("id"),
    )
    return _ok(**record)


@router.get("/full-review/records/{record_id}")
async def get_full_review_record(
    request: Request,
    record_id: str = FPath(...),
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    """按句柄取回一条记录。

    查不到**仍然**返回历史的那份 `{"id": …, "status": "unknown"}` 兜底体（200）。
    这是今天对外就有形状的行为，本任务只把读路径从 RAM 换成表，不改响应契约 ——
    "兜底体让人分不清没有过与没了"是 N43/N55 记着的账，改它需要一次独立裁定
    （新增的 `/documents/{doc_id}` 没有历史，所以那条直接回 404）。
    """
    row = await get_artifact(session, kind=KIND_FULL_REVIEW, ref_id=record_id)
    if row is None:
        return _ok(id=record_id, status="unknown")
    return _ok(**payload_of(row))


@router.delete("/full-review/records/{record_id}")
async def delete_full_review_record(
    request: Request,
    record_id: str = FPath(...),
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_transaction),
):
    """删除 = `delete_artifact` 的**硬删行**（返回 0/1），不是标记，见 N43 的账。

    响应形状与过去逐字一致（`{id, deleted: true}`），删不存在的句柄也回 200 ——
    那是旧 dict `pop(…, None)` 的幂等语义。真删掉 0 行时打一条 warning，
    把"调用方以为删了但库里本来没有"留在日志里，而不是改响应形状。
    鉴权与过去一致（只要登录）；本任务不放宽也不顺手收紧。
    """
    deleted = await delete_artifact(session, kind=KIND_FULL_REVIEW, ref_id=record_id)
    if not deleted:
        logger.warning(
            "全流程审查记录按句柄删除时库里没有这一行（0 行受影响）: ref_id=%s user=%s",
            record_id,
            user.get("id"),
        )
    return _ok(id=record_id, deleted=True)


@router.post("/full-review/analyze")
async def analyze_full_review(
    request: Request,
    body: dict = Body(default_factory=dict),
    user: dict = Depends(get_current_user),
):
    return await run_full_review(request, body, user)


@router.post("/full-review/run", summary="全流程招标审查")
async def run_full_review(
    request: Request,
    body: dict = Body(default_factory=dict),
    user: dict = Depends(get_current_user),
):
    """执行包含串标检测+合规检查的全流程审查。"""
    bidders = body.get("bidders", [])
    project_name = body.get("project_name", "未知项目")
    control_price = float(body.get("control_price", 0) or 0)

    all_findings = []
    risk_scores = 0

    if bidders:
        detector = get_collusion_detector()
        bid_result = detector.analyze(project_name, bidders, control_price)
        for f in bid_result.findings:
            all_findings.append({"category": "collusion", "severity": f.severity, "title": f.title, "description": f.description})
            risk_scores += f.risk_score

    compliance_issues = _check_compliance_internal(body)
    for iss in compliance_issues:
        all_findings.append({"category": "compliance", "severity": iss["severity"], "title": iss["type"], "description": iss["description"]})
        risk_scores += {"重大": 15, "重要": 8, "一般": 3}.get(iss["severity"], 0)

    if risk_scores >= 50:
        risk_level = "高风险"
    elif risk_scores >= 25:
        risk_level = "中风险"
    elif risk_scores >= 10:
        risk_level = "低风险"
    else:
        risk_level = "正常"

    return _ok(
        run_id=f"fr-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}",
        status="completed",
        project_name=project_name,
        issues_found=len(all_findings),
        findings=all_findings,
        risk_score=risk_scores,
        risk_level=risk_level,
    )


# 聚合视图里产物侧的取数上限：`list_findings` 的 limit=500 是 Phase 1 就定下的口径，
# 这里沿用同一个数，免得同一个列表里两条读路径"看不全"的程度不一样。
_AGGREGATE_CAP = 500


async def _load_full_review_payloads(
    session: AsyncSession, cap: int = _AGGREGATE_CAP
) -> tuple[list[dict], int]:
    """按页把 `full_review` 产物读到聚合视图需要的量，返回 `(本页集合, 全量条数)`。

    服务层的 `list_artifacts` 有 `MAX_PAGE_SIZE=200` 的上限（那是给分页端点的，不是给
    导出用的），所以这里循环取页直到读满 `cap` 或读到底。
    过去 `all_records.extend(那个 dict 的全部 values())` 一次给全部，而 RAM 里攒了多少条
    没人设限；落库之后必须**显式说出上限**并把触顶留痕在日志里，否则"只看到最近 500 条"
    会被下一个人读成"一共就这些"。
    """
    collected: list[dict] = []
    total = 0
    page = 1
    while len(collected) < cap:
        rows, total = await list_artifacts(
            session, kind=KIND_FULL_REVIEW, page=page, page_size=min(MAX_PAGE_SIZE, cap)
        )
        if not rows:
            break
        collected.extend(payload_of(row) for row in rows)
        page += 1
    limited = collected[:cap]
    # 触顶判据是"库里的条数 > 本次真的交出去的条数"。写成 `total > len(collected)` 会漏：
    # 按页取数会一次多取一页（501 条时 collected 攒到 600 才停），600 > 501 为假，
    # 于是**截断了却不留痕**（第一次被测出来，见 tests/test_bid_review_artifact_endpoints.py::
    # test_records_aggregate_caps_at_500_and_says_so）。
    truncated = total > len(limited)
    if truncated:
        logger.warning(
            "审查记录聚合视图里的 full_review 只取了最近 %d 条（库里该类共 %d 条）",
            len(limited),
            total,
        )
    return limited, total


@router.get("/records", summary="审查记录列表")
async def list_records(
    request: Request,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    """聚合视图：串标/合规审查记录（`audit_findings`）+ 全流程审查记录
    （`bid_review_artifacts`，kind=full_review）。Phase 2 Task 5B 之后这个列表
    **不再读进程内存**，重启后照样能列出来；两侧各自的上限见 `_AGGREGATE_CAP`
    与 `list_findings(limit=500)`。

    **响应里的 `truncated` 只说 full_review 那一侧**（它按页取、可能触 `_AGGREGATE_CAP`）。
    结论那一侧同样是 `limit=500` 截着取，但今天既不比较总数也不置旗标 —— 别把
    `truncated: false` 读成"整个视图一条没少"。补那一侧要先决定 `total` 的口径
    （库里真实数 vs 视图可示数），登记在案，不在本次修复轮里顺手改。
    """
    all_records: list[dict] = []
    for kind in _RECORD_KINDS:
        rows = await list_findings(session, module=_MODULE, kind=kind, limit=500)
        all_records.extend(legacy_payload(r) for r in rows)
    full_reviews, full_review_total = await _load_full_review_payloads(session)
    all_records.extend(full_reviews)
    all_records.sort(key=lambda x: x.get("created_at", ""), reverse=True)
    start = (page - 1) * page_size
    # `total` 是**下界**，不是"库里共有多少条"的完整答案：full_review 那一侧用真实条数补回来了
    # （`full_review_total`），而结论那一侧仍按 `list_findings(limit=500)` **每种 kind 各截 500**
    # 且不比较总数，超出部分根本进不了这个加法 —— 库里 501 条 collusion + 501 条 full_review
    # 时这里报 1001，真实是 1002。
    # 为什么取"下界 + 明说截断"而不是"视图可服务条数"：把截断读成完整正是上一版刚被治过的病
    # （旧实现 `total=len(all_records)`，501 条 full_review 时报 500）。代价是分页不变量不再闭合：
    # `ceil(total/page_size)` 可能翻出一个空页。口径目前只有这一处生效
    # （`/collusion/records`、`/compliance/records` 仍是 `total=len(items)`），
    # 统一三条列表的 `total` 口径归最终整枝那一轮，与 N70(a) 打包处理。
    truncated = full_review_total > len(full_reviews)
    total = len(all_records) + max(0, full_review_total - len(full_reviews))
    return _ok(
        items=all_records[start : start + page_size],
        total=total,
        page=page,
        page_size=page_size,
        truncated=truncated,
    )


@router.post("/records")
async def create_record(
    request: Request,
    body: dict = Body(default_factory=dict),
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_transaction),
):
    """登记一条审查记录：**过去这里哪儿都不写**（铸一个 `rec-` 句柄就返回，幽灵记录）。

    改前：`POST /records` 铸一个 `rec-<时间戳>` 返回给用户，`app/` 里没有任何一处写它 ——
    调用方拿着句柄去 GET 只会得到 `{"status": "unknown"}`，等于每次调用都造一个查不回来的键。
    Task 5B 的裁定是**写入 `full_review` 并保留句柄**，不是改成 410 —— 调用方手里那个
    句柄必须能 GET 到，否则这条端点每次返回都在制造一个查不回来的键。
    修复轮 F-2 把同一条裁定补完：body 自带 `id` 时**也要用服务端句柄**（原来 `**body` 会把它
    覆盖成客户端那个编号，于是"返回的句柄 GET 得到"在这条路径上又破了），替换时打 warning 留痕。
    回归用例：`test_post_records_handle_is_getable_not_a_ghost` 与
    `test_record_response_handle_is_the_server_one`（断两条 GET 路径都查得回且 `status != "unknown"`，
    并用 `_fetch_row` 断库里的 `ref_id` 就是响应给的那个）。
    """
    record_id = f"rec-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}"
    record = _apply_server_handle(
        {"status": "pending", "created_at": datetime.utcnow().isoformat() + "Z", **body},
        handle=record_id,
        body=body,
        endpoint="POST /records",
        user=user,
    )
    await save_artifact(
        session,
        kind=KIND_FULL_REVIEW,
        ref_id=record_id,
        title=_record_title(record, record_id),
        payload=record,
        project_id=str(body.get("project_id") or "").strip() or None,
        project_name=str(body.get("project_name") or "").strip(),
        status=str(record.get("status") or "pending"),
        user_id=user.get("id"),
    )
    return _ok(**record)


@router.get("/records/{record_id}")
async def get_record(
    request: Request,
    record_id: str = FPath(...),
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    """查找顺序与历史一致：检测运行 → 串标记录 → 合规记录 → 全流程记录 → unknown。

    最后一档"全流程记录"过去读的是进程内存，现在与前几档一样读库（kind=full_review）；
    真的四档都没有时才回历史的那份 `status="unknown"` 兜底体（形状不变，理由见
    `GET /full-review/records/{record_id}` 的说明）。
    """
    rows = await find_findings_by_ref(
        session, module=_MODULE, ref=record_id, kinds=(ENVELOPE_KIND, *_RECORD_KINDS)
    )
    if rows:
        rec = legacy_payload(rows[0])
    else:
        row = await get_artifact(session, kind=KIND_FULL_REVIEW, ref_id=record_id)
        rec = payload_of(row) if row is not None else {"id": record_id, "status": "unknown"}
    return _ok(**rec)


@router.delete("/records/{record_id}")
async def delete_record(
    request: Request,
    record_id: str = FPath(...),
    user: dict = Depends(require_action(Resource.DATA, Action.DELETE)),
    session: AsyncSession = Depends(get_db_transaction),
):
    """删除该编号对应的信封行、其全部结论行，以及同句柄的全流程产物行。

    鉴权同另外两个 DELETE 路由：`require_action(Resource.DATA, Action.DELETE)`，
    只给 admin/superadmin（评审 FIX-R2c，行为变化记 N44）—— 本任务**没有**放宽它。
    两侧都是**硬删行**（`delete_findings_by_ref` 与 `delete_artifact`），无痕的隐患
    仍然记在 N43，本步不新增软删列。
    """
    removed_findings = await delete_findings_by_ref(
        session, module=_MODULE, ref=record_id, kinds=_RUN_KINDS + _RECORD_KINDS
    )
    removed_artifact = await delete_artifact(session, kind=KIND_FULL_REVIEW, ref_id=record_id)
    if not removed_findings and not removed_artifact:
        logger.warning(
            "审查记录删除请求在两张表里都没有命中任何行（0 行受影响）: ref_id=%s user=%s",
            record_id,
            user.get("id"),
        )
    return _ok(id=record_id, deleted=True)


# ─── 报告 ───


@router.get("/reports")
async def list_reports(
    request: Request,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    """审查报告列表（读 `bid_review_artifacts`，kind=report，Phase 2 Task 5B）。

    **真分页**（brief 点名的第二处既有缺陷）：改前这条端点收了 `page/page_size`
    却返回未切片的全量 —— "我只拿到最近一页"与"一共就这么些"在响应里长得一模一样。
    现在 `items` 是切过的本页，`total` 是服务层单独 `count()` 的全量条数，
    越界页回空列表而不是回绕。对外那四个键 `items,total,page,page_size` 的形状不变。
    """
    rows, total = await list_artifacts(session, kind=KIND_REPORT, page=page, page_size=page_size)
    return _ok(items=[payload_of(row) for row in rows], total=total, page=page, page_size=page_size)


@router.post("/reports")
async def create_report(
    request: Request,
    body: dict = Body(default_factory=dict),
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_transaction),
):
    """登记一份招投标审查报告，写入 `bid_review_artifacts`（kind=report）。

    FIX2-3（评审 Important #7）：这是一个**文书产出方** —— 它给出的东西会被
    `GET /bid-review/reports/{id}/download` 当作"审查报告.txt"发给使用者，
    标题与 `status="completed"` 都是对外文书的形状，而 Task 5 的门禁从来看不见这条路
    （评审 [proved]）。现在：请求体里带了 `project_id` 就**先认项目、再过门禁**，
    与 `app/api/report_v2.py` 的 `POST /` 同一口径（凭空的句柄不能当免门禁通行证用，
    见 FIX2-1 / N54）；**被拒不写库**（409/404 都在写之前抛出，事务回滚），
    所以既列不出来也下载不到 —— 这一条与迁移前一样，并有回归用例钉住。

    依赖从 `get_db` 改成 `get_db_transaction` 是这次迁移的必要条件，不是顺手改：
    旧实现把 dict 赋值放在门禁之后，而门禁只读不写；换成落库之后，写必须发生在
    一个会提交的事务里（服务层只 `flush()` 不 `commit()`，提交权属于调用方）。

    句柄（修复轮 F-2）：`data.id` **恒为服务端铸出的 `rpt-<时间戳>`**，body 自带别的 `id` 时
    它会被替换掉并打 warning —— 原来是 `**body` 把它覆盖成客户端自报的编号，而行存在服务端
    `ref_id` 下，于是"返回的句柄必须 GET 得到"这条裁定在这条路径上形同虚设。
    不采信客户端编号的理由见 `_apply_server_handle`（唯一键 `kind+ref_id` 不含 `project_id`）。

    两件如实的局限（口径见 docs/KNOWN_GAPS.md N55，本轮**不**臆造门禁）：
    * 请求体里**没有** `project_id` 时这份文书照旧产出 —— 这一列承载项目句柄的方式
      只有这一处（前端表单 `frontend/src/modules/bid-review/pages/Reports.tsx` 的
      `project_id` 项是必填，但 API 本身不强制），无句柄就无从判断，拦住它属于猜测
      而不是审计（与门禁"空白句柄放行"同一条口径）。这一支会打 warning。
    * 这一份"报告"整体仍是**调用方自报的文本**（`{**body}` 原样入库），服务端不汇总
      任何数据。变的是"重启即丢"那一半：现在它是一行 `bid_review_artifacts`，
      重启后仍可列表、仍可下载、仍可按句柄删除。真正的解是按证据/底稿建门禁
      —— 文书正文读的是 `evidences`/`work_papers`（N52），属后续任务。
    """
    declared_project_id = str(body.get("project_id") or "").strip()
    if declared_project_id:
        project_row = (await session.execute(
            select(Project).where(Project.id == declared_project_id)
        )).scalar_one_or_none()
        if project_row is None:
            raise not_found("项目", declared_project_id)
        await assert_reportable_traced(
            session, project_id=declared_project_id, user=user, request=request
        )
    else:
        logger.warning(
            "bid-review 审查报告在没有项目句柄的情况下产出（门禁无法判断，已知绕过 N55）: title=%r user=%s",
            body.get("title"),
            user.get("id"),
        )
    report_id = f"rpt-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}"
    report = _apply_server_handle(
        {"status": "completed", "created_at": datetime.utcnow().isoformat() + "Z", **body},
        handle=report_id,
        body=body,
        endpoint="POST /reports",
        user=user,
    )
    await save_artifact(
        session,
        kind=KIND_REPORT,
        ref_id=report_id,
        title=_record_title(report, report_id),
        payload=report,
        project_id=declared_project_id or None,
        project_name=str(body.get("project_name") or "").strip(),
        status=str(report.get("status") or "completed"),
        user_id=user.get("id"),
    )
    return _ok(**report)


@router.get("/reports/{report_id}")
async def get_report(
    request: Request,
    report_id: str = FPath(...),
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    """按句柄取回一份报告；查不到回历史的兜底体（形状与迁移前逐字一致）。"""
    row = await get_artifact(session, kind=KIND_REPORT, ref_id=report_id)
    if row is None:
        return _ok(id=report_id, status="unknown", content="", summary="")
    return _ok(**payload_of(row))


def _report_download_response(report_id: str, report: dict) -> Response:
    """把一份报告渲染成"审查报告.txt"的下载响应（迁移前后同一份实现，逐字照搬）。

    这段逻辑本任务**只换了数据来源**（进程 dict → `bid_review_artifacts` 的一行），
    字节层的判据是"同一个 payload → 同一串正文 + 同一个 `Content-Disposition`"：
    `content` 为空才退 `summary`、dict/list 走 `json.dumps(ensure_ascii=False, indent=2)`、
    非字符串走 `str()`、文件名 `f"{title}.txt"` 经 `quote()` 后放进
    `filename*=UTF-8''…`。对照用例
    `test_download_bytes_match_the_pre_migration_renderer` 把改前的实现原样抄了一份当参照，
    覆盖 **六种**报告形状（中文字符串正文 / dict 正文 / 只有 summary / list 正文 /
    非字符串正文 / 标题含需百分号编码的字符与空格），而不是只断"能下载"。
    """
    title = report.get("title", f"审查报告-{report_id}")
    content = report.get("content") or report.get("summary") or ""
    if isinstance(content, (dict, list)):
        content = json.dumps(content, ensure_ascii=False, indent=2)
    elif not isinstance(content, str):
        content = str(content)
    filename = f"{title}.txt"
    encoded_filename = quote(filename)
    return Response(
        content=content,
        media_type="text/plain; charset=utf-8",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{encoded_filename}",
        },
    )


@router.get("/reports/{report_id}/download", summary="下载招投标审查报告")
async def download_report(
    request: Request,
    report_id: str = FPath(...),
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    """下载"审查报告.txt"。这份产物是**交付物**，也是本任务存在的原因（重启不再丢正文）。"""
    row = await get_artifact(session, kind=KIND_REPORT, ref_id=report_id)
    if row is None:
        report = {
            "id": report_id,
            "status": "unknown",
            "content": "",
            "summary": "",
            "title": f"审查报告-{report_id}",
        }
    else:
        report = payload_of(row)
    return _report_download_response(report_id, report)


@router.delete("/reports/{report_id}")
async def delete_report(
    request: Request,
    report_id: str = FPath(...),
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_transaction),
):
    """删除一份报告 = `delete_artifact` 的**硬删行**（返回 0/1，不是标记，见 N43 的账）。

    鉴权与迁移前一致（这条今天就是"只要登录"），本任务**没有**放宽它，也没有顺手收紧；
    响应形状 `{id, deleted: true}` 逐字保留，包括删不存在的句柄也回 200 的幂等语义
    （旧 dict 的 `pop(…, None)` 就是这个形状）。0 行受影响时打 warning 留痕。
    """
    deleted = await delete_artifact(session, kind=KIND_REPORT, ref_id=report_id)
    if not deleted:
        logger.warning(
            "审查报告按句柄删除时库里没有这一行（0 行受影响）: ref_id=%s user=%s",
            report_id,
            user.get("id"),
        )
    return _ok(id=report_id, deleted=True)


# ─── 批量投标文档上传与图片相似度检测 ───

# 共享可变对象的串行化锁（P2-1 修复轮 B1；锁本体见 F-5.3）。
# 这**不是**防重入的装饰品：`BidBatchAnalyzer.analyze_batch()`
# (app/services/bid_doc_parser.py:571) 在比对前会就地改写文档对象上的指纹
# （`ei.fingerprint.bidder_name = doc.bidder_name`），而那些 `ParsedBidDocument`
# 同时被 `get_bid_batch_analyzer()` 这个单例（其 `img_detector` 就是
# `get_image_similarity_detector()` 的进程级单例，app/services/bid_doc_parser.py:79）
# 反复读取，而两个请求并发时读的是**同一批文档对象**。两次 analyze_batch 并发跑就是
# "一边改写共享指纹、一边拿它们算相似度"，结果取决于调度顺序。
# （Phase 2 Task 5B：文档元数据落库后不再有进程级 dict 持有那些对象，但共享的
#  是**单例检测器与文档对象本身**，所以这把锁的理由与形状都不变。）
# 解析本身已经挪进线程池（见下面两个 _*_sync），循环里的 await 不再天然串行，
# 所以这把锁是唯一的串行点。
#
# F-5.3：锁**不能**是模块级的 `asyncio.Lock()` 实例。3.12 的 `_LoopBoundMixin`
# 是在第一次"需要等待"时（即真被争用、要走 `create_future()` 那条慢路径）才把
# 锁绑到当时的 loop 上，此后换个 loop 再争用它就是
# `RuntimeError: <asyncio.locks.Lock object ...> is bound to a different event loop`。
# 单 worker 的生产进程只有一个 loop，所以这个坑今天只在测试面显形：
# pytest-asyncio 每个用例一个新 loop，只要有两个用例先后争用同一把模块锁，
# 第二个就 500（修复前实测正是如此）。改成**按当前运行 loop 惰性建锁**：
# 同一个 loop 内仍然串行（这才是锁的职责），不同 loop 各拿各的锁。
# WeakKeyDictionary 保证 loop 关闭后那把锁不会一直被字典强引用着。
_BATCH_ANALYSIS_GUARDS: weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Lock] = (
    weakref.WeakKeyDictionary()
)


def _batch_analysis_guard() -> asyncio.Lock:
    """当前事件循环专属的串行锁（必须在运行中的循环里调用）。"""
    loop = asyncio.get_running_loop()
    lock = _BATCH_ANALYSIS_GUARDS.get(loop)
    if lock is None:
        lock = asyncio.Lock()
        _BATCH_ANALYSIS_GUARDS[loop] = lock
    return lock


def _save_bid_upload_sync(parser, fileobj, filename: str, bidder_name: str):
    """/documents/upload 的"解析 + 图片落盘"单元，同步跑在解析线程里。

    `parser.save_upload` 是 `async def`，但它内部零 await 的同步阻塞占绝对多数
    （fitz 逐页提图、`img_save.write_bytes`、指纹计算、OCR 兜底），把它留在事件
    循环上就还是 P2-1。本仓不允许改 `app/services/bid_doc_parser.py`（不在本轮
    文件范围），所以这里用线程内的 `asyncio.run` 驱动那个协程——形状与
    `app/services/bank_flow_analyzer.py:517` 的既有写法一致。

    线程内自建 loop 不会把活儿再甩回解析池：`OcrRegistry.initialize()` 检测到
    调用方已在解析线程里时直接跑同步核心
    （`app/services/ocr/registry.py` 的 `_caller_is_already_off_the_loop`），
    而 `OcrBackendAdapter.recognize` 用的是**本临时 loop 自己的** executor。
    Phase 3 把 `save_upload` 改成真同步函数后，这层壳就该删掉。
    """
    return asyncio.run(parser.save_upload(fileobj, filename, bidder_name=bidder_name))


def _analyze_bid_batch_sync(analyzer, project_name: str, documents: list) -> dict:
    """同上：`analyze_batch` 是 `async def` 但内部**一个 await 都没有**
    （纯 CPU 的两两指纹比对 + 元数据/文本/报价检查），所以只能在线程里
    `asyncio.run` 驱动它。真正的收益是那份 O(n²) 比对不再占着事件循环。"""
    return asyncio.run(analyzer.analyze_batch(project_name, documents))

ALLOWED_BID_EXTENSIONS = {".pdf", ".docx", ".doc", ".xlsx", ".xls",
                          ".png", ".jpg", ".jpeg", ".bmp", ".tiff", ".tif",
                          ".txt", ".csv"}


@router.post("/documents/upload", summary="批量上传投标文档")
async def upload_bid_documents(
    request: Request,
    project_name: str = Form(default="未命名项目"),
    files: list[UploadFile] = File(...),
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_transaction),
):
    """
    批量上传多家投标单位文档（支持PDF/Word/Excel/图片/文本格式）。
    每个文件名格式建议: 单位名称_文件名.扩展名，系统自动识别投标人名称。

    每份解析成功的文档按 `kind="document"` 落一行元数据（Phase 2 Task 5B）。
    过去那份文档元数据住在本模块的进程级 dict 里，是**唯一写入点、零读取点** ——
    用户上传后那份元数据在任何响应里都取不回来（只在批量结果的 documents 数组里
    重复一份），所以本步同时新增 `GET /bid-review/documents/{doc_id}`。图片字节仍然
    只在磁盘上（`{upload_dir}/bid_review/images/`），落库的是元数据，不放大 payload。

    **两个短事务**（Phase 2 Task 5 修复轮 F-3，评审 Important #3）：写锁不再跨过批量分析。
    改前的形状是"逐文件 `save_artifact`（服务层 `flush()` → 真 INSERT）在循环里，提交发生在
    整个请求结束"（`app/api/deps.py` 的 `get_db_transaction`），而**之后**才跑
    `analyze_batch` —— 于是一次大标书批次的解析/比对时长内，这条请求一直占着 SQLite 的 WAL
    写锁，本进程任何其它写者（另一条上传、结论登记、审计事件）都要排队，配置是
    `busy_timeout=30000`/`timeout=30`（`app/infrastructure/database.py`），超过就是
    `database is locked` 500。今天的形状：
      1. 循环只做解析；解析完成后在**一个短事务**里把 N 行 `document` 元数据写完并提交；
      2. 批量分析在**任何写事务之外**跑（`_batch_analysis_guard()` 的串行窗口与写锁无关）；
      3. 分析结果在**另一个短事务**里写 `batch_result` 并提交。
    带来的新保证（有用例钉住 `test_document_metadata_survives_a_failed_batch_analysis`）：
    **分析失败时文档元数据已经在库里**，不会跟着请求一起回滚
    （改前是 dict + 请求级提交，分析抛异常就整批不留）。

    两处如实的说明：
    * 这里**不**用注入的那个 `session` 写产物（它的提交属于请求结束，正是本条要拆开的东西），
      而是就地 `get_container().database().transaction()` 开短事务；依赖注入的形状不动。
    * **状态码契约没有变**：分析整体失败仍然是 5xx（`run_blocking` 包成
      `ServiceUnavailableError` → 503，其它异常 → 500），信封与抛出点也和拆事务之前一致。
      修复轮 1 一度把它改成"200 + `errors` 一条 + 分析派生键一律 `null`"，被复审实测否掉：
      本仓**运行时唯一**的消费者 `frontend/src/modules/bid-review/pages/Collusion.tsx` 的失败链
      整条按状态码建（`if (!resp.ok) throw`），从不读 `errors`，还无条件解引用
      `analysisResult.risk_summary.risk_level` —— 200 + `null` 会让它弹"分析完成"再崩渲染。
      代价要写明白：5xx 的信封里没有 `doc_id`，而 `document` 这一类**没有列表端点**
      （唯一的读取点是按精确 `doc_id` 的 `GET /bid-review/documents/{doc_id}`），所以失败那一次
      调用方手里拿不到句柄，这笔"已经在库里"今天只能由运维/裸 SQL 兑现。
      "要不要给 document 开一个列表端点"登记为残余，属另行裁定。
    """
    from app.core.container import get_container
    from app.services.bid_doc_parser import ParsedBidDocument, get_bid_batch_analyzer, get_bid_doc_parser

    parser = get_bid_doc_parser()
    parsed_docs: list[ParsedBidDocument] = []
    errors = []

    for uf in files:
        try:
            original_name = uf.filename or "unknown"
            suffix = Path(original_name).suffix.lower()
            if suffix not in ALLOWED_BID_EXTENSIONS:
                errors.append({"file": original_name, "error": f"不支持的格式: {suffix}"})
                continue

            bidder_name = ""
            stem = Path(original_name).stem
            if "_" in stem:
                bidder_name = stem.split("_", 1)[0]
            elif "-" in stem and len(stem.split("-")[0]) <= 20:
                bidder_name = stem.split("-", 1)[0]

            doc = await run_blocking(
                _save_bid_upload_sync,
                parser,
                uf.file,
                original_name,
                bidder_name,
                label="bid_review.save_upload",
            )
            parsed_docs.append(doc)
        except ServiceUnavailableError as pe:
            # 逐文件容错（Task 1 F3 口径）：`run_blocking` 把线程里的任何异常统一
            # 翻成 503 `ServiceUnavailableError`，而它是 `AppError` 的子类——若落到
            # 下面的 `except AppError: raise`，一份坏标书就会否决整批上传。
            # 改前的行为是"记 error、整批继续"，这条分支是为了不回归才存在的。
            logger.warning("批量上传跳过无法解析的文件 %s: %s", uf.filename, pe)
            errors.append({"file": uf.filename, "error": str(pe)})
        except AppError:
            raise
        except Exception as e:
            logger.error("上传文档处理失败 %s: %s", uf.filename, e, exc_info=True)
            errors.append({"file": uf.filename, "error": str(e)})

    # ── 短事务 1：N 行 document 元数据在这里就提交（修复轮 F-3）──
    # 不用注入的 session：它的提交属于请求结束，而那正是本条要拆开的东西。
    async with get_container().database().transaction() as tx:
        for doc in parsed_docs:
            await save_artifact(
                tx,
                kind=KIND_DOCUMENT,
                ref_id=doc.doc_id,
                title=f"{doc.bidder_name or '未识别投标人'} - {doc.filename}",
                payload=_doc_to_dict(doc),
                project_name=project_name,
                status="completed" if doc.parse_success else "failed",
                user_id=(user or {}).get("id"),
            )

    documents_out = [
        {"doc_id": d.doc_id, "filename": d.filename, "bidder_name": d.bidder_name,
         "file_type": d.file_type, "file_size": d.file_size,
         "images_extracted": len(d.extracted_images),
         "text_length": len(d.text_content), "ocr_used": d.ocr_used,
         "parse_success": d.parse_success, "error": d.error}
        for d in parsed_docs
    ]

    analyzer = get_bid_batch_analyzer()
    # 共享可变对象必须串行：见 `_batch_analysis_guard` 的注释。锁要包住整个
    # analyze_batch（包括它对指纹 bidder_name 的就地改写与被它读取的进程级检测器），
    # 但不包括下面的 `_batch_to_dict`/记账——那部分只读，留在锁外以免无谓排队。
    # F-3：这个窗口现在**不与任何写事务重叠**（上面那个短事务已经提交完了）。
    batch_result = None
    try:
        async with _batch_analysis_guard():
            batch_result = await run_blocking(
                _analyze_bid_batch_sync,
                analyzer,
                project_name,
                parsed_docs,
                label="bid_review.analyze_batch",
            )
    except Exception:
        # 可见失败**并且照常抛出**。文档元数据已经在上一个短事务里提交了，所以这里抛出
        # 不会把它带走（这是 F-3 的全部保证，与状态码无关）；而把失败折算成 200 + 一堆
        # `null` 会让本仓**运行时唯一**的消费者（`frontend/src/modules/bid-review/pages/Collusion.tsx`；
        # 另有 `frontend/src/api/bid-review.ts:112-132` 是同一条 URL 的第二个封装，今天零调用点）
        # 走 `data.code === 0` 分支、弹"分析完成"，然后在 `analysisResult.risk_summary.risk_level`
        # 上空指针崩渲染 —— 它的失败信号链整条是按状态码建的（`if (!resp.ok) throw`），
        # 全模块没有任何一处读 `errors`。控制者的 503/500 契约因此保持不变。
        logger.error(
            "批量分析失败，但文档元数据已登记在库（%d 条，可按 GET /bid-review/documents/{doc_id} 取回）: project=%s",
            len(parsed_docs),
            project_name,
            exc_info=True,
        )
        raise

    # ── 短事务 2：批量结果在另一个短事务里提交 ──
    batch_dict = _batch_to_dict(batch_result)
    async with get_container().database().transaction() as tx:
        await save_artifact(
            tx,
            kind=KIND_BATCH_RESULT,
            ref_id=batch_result.batch_id,
            title=f"批量分析 {project_name}",
            payload=batch_dict,
            project_name=project_name,
            status="completed",
            user_id=(user or {}).get("id"),
        )

    findings_summary = {
        "image_match_groups": batch_result.risk_summary["image_match_groups"],
        "metadata_issues": batch_result.risk_summary["metadata_issues"],
        "text_similarity_groups": batch_result.risk_summary["text_similarity_groups"],
        "price_findings": batch_result.risk_summary.get("price_findings", 0),
    }

    logger.info("批量投标文档上传完成: project=%s, docs=%d, image_matches=%d, risk=%s",
                project_name, len(parsed_docs),
                batch_result.risk_summary["image_match_groups"],
                batch_result.risk_summary["risk_level"])

    return _ok(
        batch_id=batch_result.batch_id,
        project_name=project_name,
        total_files=len(files),
        parsed_count=len(parsed_docs),
        error_count=len(errors),
        errors=errors,
        documents=documents_out,
        findings_summary=findings_summary,
        risk_summary=batch_result.risk_summary,
        image_matches=batch_result.image_matches,
        metadata_matches=batch_result.metadata_matches,
        text_similarity_groups=batch_result.text_similarity_groups,
        price_findings=batch_result.price_findings,
    )


@router.get("/documents/{doc_id}", summary="获取单份投标文档元数据")
async def get_bid_document(
    request: Request,
    doc_id: str = FPath(...),
    user: dict = Depends(require_action(Resource.DOCUMENT, Action.READ)),
    session: AsyncSession = Depends(get_db),
):
    """按 `doc_id` 取回一份上传文档的元数据（Phase 2 Task 5B 新增读取端点）。

    这条端点是本任务**新长的**：上传文档那份元数据历史上只有一个写入点、零个读取点，
    除了上传响应里的那个 `documents` 数组，元数据再也取不回来。因为没有历史契约，
    这里不复制"查不到就回一个 `status=unknown` 兜底 dict"那种坏形状（那正是
    `/reports/{id}`、`/records/{id}` 今天让人把"数据没了"读成"从来没有过"的原因），
    而是照批量结果那条端点的口径 **404**。

    鉴权用矩阵里的 `(Resource.DOCUMENT, Action.READ)` = user/auditor/reviewer/admin/
    superadmin，比同文件里那些"只要登录"的老读路由**更严**，不放宽任何既有权限。
    """
    row = await get_artifact(session, kind=KIND_DOCUMENT, ref_id=doc_id)
    if row is None:
        raise not_found("投标文档", doc_id)
    return _ok(**payload_of(row))


@router.get("/documents/batch/{batch_id}", summary="获取批量分析结果")
async def get_batch_result(
    request: Request,
    batch_id: str,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    """获取批量文档分析完整结果（读 `bid_review_artifacts`，kind=batch_result）。

    那份结果是深度嵌套的（`_batch_to_dict`：documents/images/matches/risk_summary），
    原样存进 payload、原样还（`payload_of` 不改键位）。改前它住在本模块的进程级 dict 里，
    重启之后这条端点一律 404，而上传响应里的 `batch_id` 已经在调用方手里。
    """
    row = await get_artifact(session, kind=KIND_BATCH_RESULT, ref_id=batch_id)
    if row is None:
        raise HTTPException(404, f"批次不存在: {batch_id}")
    return _ok(**payload_of(row))


@router.get("/documents/batch/{batch_id}/image-matches", summary="获取图片相似匹配详情")
async def get_image_matches(
    request: Request,
    batch_id: str,
    severity: str = Query(default="", description="按严重度过滤: 重大/重要/一般"),
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    """获取跨投标人图片相似匹配组详情（同一行 payload 里的 `image_matches`）。"""
    row = await get_artifact(session, kind=KIND_BATCH_RESULT, ref_id=batch_id)
    if row is None:
        raise HTTPException(404, f"批次不存在: {batch_id}")
    matches = payload_of(row).get("image_matches", [])
    if severity:
        matches = [m for m in matches if m.get("severity") == severity]
    return _ok(
        batch_id=batch_id,
        matches=matches,
        total=len(matches),
    )


@router.get("/documents/image/{image_id}", summary="获取提取的图片文件")
async def get_extracted_image(
    request: Request,
    image_id: str,
    token: str = Query(default="", description="访问令牌(用于img标签)"),
):
    """获取从文档中提取的图片（用于前端预览）。支持Authorization头或token查询参数认证。"""
    from fastapi.responses import FileResponse

    from app.core.config import get_settings
    from app.core.security import decode_token

    settings = get_settings()
    auth_header = request.headers.get("Authorization", "")
    actual_token = ""
    if auth_header.startswith("Bearer "):
        actual_token = auth_header.removeprefix("Bearer ").strip()
    elif token:
        actual_token = token

    if not actual_token:
        raise HTTPException(401, "Missing authorization")

    try:
        decode_token(actual_token, settings.secret_key, expected_type="access")
    except AppError:
        raise
    except Exception:
        raise HTTPException(401, "Invalid token")

    img_dir = Path(settings.upload_dir) / "bid_review" / "images"
    for ext in ("png", "jpg", "jpeg", "bmp", "tiff", "gif", "webp"):
        candidate = img_dir / f"{image_id}.{ext}"
        if candidate.exists():
            return FileResponse(str(candidate))
    raise HTTPException(404, "图片不存在")


@router.get("/collusion/supported-formats", summary="获取支持的文档格式")
async def get_supported_formats(user: dict = Depends(get_current_user)):
    """返回围串标审查支持上传的文件格式清单。"""
    return _ok(
        formats=[
            {"ext": ".pdf", "label": "PDF文档", "desc": "投标文件PDF版，自动提取文本+内嵌图片+OCR扫描件"},
            {"ext": ".docx/.doc", "label": "Word文档", "desc": "Word格式投标文件，提取文本/作者/元数据/内嵌图片"},
            {"ext": ".xlsx/.xls", "label": "Excel表格", "desc": "报价清单Excel，自动提取报价数据"},
            {"ext": ".png/.jpg/.jpeg/.bmp/.tiff", "label": "图片/扫描件", "desc": "扫描件/照片/截图，自动OCR识别+图片指纹"},
            {"ext": ".txt/.csv", "label": "文本文件", "desc": "纯文本/CSV数据"},
        ],
        image_detection_types=[
            {"type": "identical", "label": "完全相同", "severity": "重大", "desc": "MD5一致，字节级相同图片"},
            {"type": "nearly_identical", "label": "高度雷同", "severity": "重大", "desc": "压缩/格式转换后仍可识别为同一图片"},
            {"type": "scaled", "label": "缩放雷同", "severity": "重要", "desc": "对原图放大/缩小/调整分辨率后使用"},
            {"type": "same_angle", "label": "同角度拍摄", "severity": "重要", "desc": "同一角度拍摄/翻拍/屏幕翻拍"},
            {"type": "cropped", "label": "裁剪雷同", "severity": "一般", "desc": "对同一图片局部裁剪/截取后使用"},
        ],
    )


# ─── 辅助函数 ───

def _doc_to_dict(doc) -> dict:
    """将 ParsedBidDocument 转为可序列化字典（不含图片字节）。"""
    return {
        "doc_id": doc.doc_id,
        "filename": doc.filename,
        "bidder_name": doc.bidder_name,
        "file_type": doc.file_type,
        "file_size": doc.file_size,
        "md5": doc.md5,
        "text_length": len(doc.text_content),
        "metadata": doc.metadata,
        "images_count": len(doc.extracted_images),
        "images": [{"image_id": ei.image_id, "source_filename": ei.source_filename,
                    "page_num": ei.page_num, "width": ei.width, "height": ei.height,
                    "format": ei.format}
                   for ei in doc.extracted_images],
        "ocr_used": doc.ocr_used,
        "parse_success": doc.parse_success,
        "error": doc.error,
        "price_data": doc.price_data,
    }


def _batch_to_dict(batch) -> dict:
    return {
        "batch_id": batch.batch_id,
        "project_name": batch.project_name,
        "analyzed_at": batch.analyzed_at,
        "documents": [_doc_to_dict(d) for d in batch.documents],
        "image_matches": batch.image_matches,
        "metadata_matches": batch.metadata_matches,
        "text_similarity_groups": batch.text_similarity_groups,
        "price_findings": batch.price_findings,
        "risk_summary": batch.risk_summary,
    }
