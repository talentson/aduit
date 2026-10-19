"""银行流水分析 API — 异常交易检测与资金流向追踪。

提供:
  - 银行流水导入(Excel/CSV): POST /bank-flow/import
  - 异常交易分析: POST /bank-flow/analyze
  - 可疑交易查询: GET /bank-flow/analyze/suspicious
  - 交易模式分析: GET /bank-flow/analyze/patterns
  - 月度流量/可视化: GET /bank-flow/visualization
  - 统计概览: GET /bank-flow/stats
"""
from __future__ import annotations

import asyncio
import tempfile
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Body, Depends, File, HTTPException, Query, Request, UploadFile

from app.api.deps import get_current_user
from app.api.response import api_success
from app.core.config import get_settings
from app.core.errors import unavailable
from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.core.offload import run_blocking
from app.services.bank_flow_analyzer import (
    get_bank_flow_analyzer,
    result_to_dict,
)

logger = get_logger("audit.api.bank_flow")

router = APIRouter(dependencies=[Depends(get_current_user)])

_analysis_results: dict[str, dict] = {}
_imported_flows: dict[str, dict] = {}


def _import_budget_seconds() -> float:
    """一次导入的调用方预算，来自 `settings.bank_flow_import_timeout_seconds`。

    为什么要有这个配置而不是沿用 `run_blocking` 的 90s 默认值：`parse_pdf` /
    `parse_image` 的扫描件分支要把整份文件交给 OCR（逐页、每页受
    `ocr_timeout_seconds` 约束），90s 对一份几十页的扫描对账单并不宽裕；
    而"预算不够"必须是**显式 503**，不是把超时关掉。实测正常规模（3000 行）：
    excel 单次 0.79s、4 并发共 1.84s，csv 单次 0.32s、4 并发共 0.98s，
    默认 120s 有充分余量。
    """
    return float(get_settings().bank_flow_import_timeout_seconds)


async def _parse_in_non_pool_thread(fn, path: str, label: str, budget: float) -> list:
    """把 `parse_pdf` / `parse_image` 挪出事件循环，但**外壳不占解析池槽位**。

    为什么这两个分支不能像 excel/csv 那样直接 `run_blocking`：
    `BankFlowAnalyzer.parse_pdf` 走到扫描件分支时，会在**自己所在的线程里**
    `asyncio.run(DocumentService.extract_text(...))`
    （`app/services/bank_flow_analyzer.py:517,540`），而 `extract_text` 内部
    就是 `run_blocking` → 专用解析池。外层若也占一个解析池槽位，就变成
    "持有一个槽位、等第二个槽位"。本机 `parse_max_workers=4`、内层 0.5s、
    调用方预算 4s 实测（脚本见报告）:

        [A 全程 run_blocking] n=4: 4.01s, 异常=4, 之后解析池探针=-2.00s
        [B 外壳走 to_thread ] n=4: 0.51s, 异常=0, 之后解析池探针=0.05s

    A 形状下 4 个并发导入不只自己全部超时，还把**整个解析池**卡到内层超时为止
    ——文档、知识库、数据采集的解析一起陪葬。所以这里让"等待的外壳"落在默认
    executor（它只是阻塞等待，不做 CPU 活），真正的解析工作仍然只有内层那一次
    进解析池：槽位不嵌套，超时照样生效，`_import_budget_seconds()` 到点仍是
    显式 503。Phase 3 把那两个 `asyncio.run` 拆掉之后，这条应该回归统一的
    `run_blocking`。

    F-5.4：`budget` 由调用方读**一次**再传进来。原来这里是第二次读
    （调用方 `app/api/bank_flow.py` 的 excel/csv 分支读第一次、这里读第二次），
    两条分支上"这次导入的预算"就不是同一个数：`.env` 或配置在两次读取之间变了、
    或者将来给调用方加"按文件规模算预算"的逻辑时，PDF/图片分支会静默地用一份
    与 Excel/CSV 不同的预算去判 503 —— 而同一个导入端点的对外语义应当是同一个数。
    """
    try:
        return await asyncio.wait_for(asyncio.to_thread(fn, path), timeout=budget)
    except TimeoutError as e:
        logger.error("银行流水解析超时（%s，上限 %.0fs）: %s", label, budget, e, exc_info=True)
        raise unavailable(
            "bank_flow_import",
            f"银行流水解析超时（{label}，超过 {budget:.0f} 秒未完成）。"
            "请缩小文件或用带文本层的对账单；服务本身仍在运行。",
            details={"label": label, "timeout_seconds": budget},
        ) from e


def _ok(**kwargs) -> dict:
    return api_success(data=kwargs)


def _empty_page() -> dict:
    return api_success(data={"items": [], "total": 0, "page": 1, "page_size": 20})


@router.post("/import", summary="导入银行流水")
async def import_bank_flow(
    request: Request,
    file: UploadFile | None = File(None),
    user: dict = Depends(get_current_user),
):
    """
    导入银行流水文件(Excel/CSV)。
    支持multipart上传文件或JSON body中直接传transactions数组。
    """
    analyzer = get_bank_flow_analyzer()
    import_id = f"import-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}"
    transactions = []
    account_name = ""
    account_number = ""
    filename = "direct-upload"

    if file and file.filename:
        filename = file.filename
        suffix = Path(file.filename or "upload.xlsx").suffix.lower()
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            content = await file.read()
            tmp.write(content)
            tmp_path = tmp.name
        try:
            budget = _import_budget_seconds()
            if suffix in (".xlsx", ".xls"):
                # 纯同步 CPU（pandas），没有嵌套风险 → 直接进解析池
                transactions = await run_blocking(
                    analyzer.parse_excel, tmp_path, timeout=budget, label="bank_flow.parse_excel"
                )
            elif suffix == ".csv":
                transactions = await run_blocking(
                    analyzer.parse_csv, tmp_path, timeout=budget, label="bank_flow.parse_csv"
                )
            elif suffix == ".pdf":
                transactions = await _parse_in_non_pool_thread(
                    analyzer.parse_pdf, tmp_path, "bank_flow.parse_pdf", budget
                )
            elif suffix in (".png", ".jpg", ".jpeg", ".bmp", ".tiff", ".tif", ".webp"):
                transactions = await _parse_in_non_pool_thread(
                    analyzer.parse_image, tmp_path, "bank_flow.parse_image", budget
                )
            else:
                raise HTTPException(400, f"不支持的文件格式: {suffix}，支持的格式：Excel(.xlsx/.xls)、CSV、PDF、图片(.png/.jpg/.jpeg/.bmp/.tiff/.webp)")
        finally:
            try:
                Path(tmp_path).unlink()
            except OSError:
                pass
    else:
        try:
            body = await request.json()
            if isinstance(body, dict):
                raw_txs = body.get("transactions", [])
                transactions = raw_txs
                account_name = body.get("account_name", "")
                account_number = body.get("account_number", "")
        except AppError:
            raise
        except Exception:
            pass

    if not transactions:
        return _ok(
            import_id=import_id,
            status="empty",
            transactions_imported=0,
            message="未解析到交易记录",
        )

    result = analyzer.analyze(transactions, account_name, account_number)
    rd = result_to_dict(result)

    _imported_flows[import_id] = {
        "import_id": import_id,
        "filename": filename,
        "status": "completed",
        "transactions_imported": result.total_transactions,
        "total_inflow": result.total_inflow,
        "total_outflow": result.total_outflow,
        "imported_at": datetime.utcnow().isoformat() + "Z",
        "account_name": result.account_name,
        "account_number": result.account_number,
        "analysis": rd,
    }
    _analysis_results[import_id] = rd

    logger.info("银行流水导入: %d 笔交易, 流入%.2f, 流出%.2f, 异常%d项",
                result.total_transactions, result.total_inflow, result.total_outflow,
                len(result.anomalies))

    return _ok(
        import_id=import_id,
        analysis_id=import_id,
        status="completed",
        transactions_imported=result.total_transactions,
        total_inflow=result.total_inflow,
        total_outflow=result.total_outflow,
        net_flow=result.net_flow,
        anomaly_count=len(result.anomalies),
        risk_summary=result.risk_summary,
        transactions=rd.get("transactions", []),
        anomalies=rd["anomalies"],
        message=f"成功导入{result.total_transactions}笔交易记录",
    )


@router.post("/analyze", summary="分析银行流水")
async def analyze_bank_flow(
    request: Request,
    body: dict = Body(default_factory=dict),
    user: dict = Depends(get_current_user),
):
    """
    分析银行流水异常交易。
    可传入import_id分析已导入的数据，或直接传入transactions数组。
    """
    analyzer = get_bank_flow_analyzer()
    import_id = body.get("import_id", "")

    if import_id and import_id in _analysis_results:
        rd = _analysis_results[import_id]
        analysis_id = import_id
    elif import_id and import_id in _imported_flows:
        rd = _imported_flows[import_id].get("analysis", {})
        _analysis_results[import_id] = rd
        analysis_id = import_id
    else:
        transactions = body.get("transactions", [])
        result = analyzer.analyze(
            transactions,
            body.get("account_name", ""),
            body.get("account_number", ""),
        )
        rd = result_to_dict(result)
        analysis_id = f"analysis-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}"
        _analysis_results[analysis_id] = rd

    return _ok(
        analysis_id=analysis_id,
        status="completed",
        total_transactions=rd.get("total_transactions", 0),
        total_inflow=rd.get("total_inflow", 0),
        total_outflow=rd.get("total_outflow", 0),
        net_flow=rd.get("net_flow", 0),
        anomalies_found=len(rd.get("anomalies", [])),
        risk_summary=rd.get("risk_summary", {}),
        transactions=rd.get("transactions", []),
        anomalies=rd.get("anomalies", []),
        counterparty_stats=rd.get("counterparty_stats", {}),
        monthly_flow=rd.get("monthly_flow", []),
        message=f"分析完成，发现{len(rd.get('anomalies', []))}项异常交易",
    )


@router.get("/analyze/suspicious", summary="获取可疑交易")
async def get_suspicious_transactions(
    request: Request,
    analysis_id: str | None = Query(None),
    severity: str | None = Query(None),
    anomaly_type: str | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: dict = Depends(get_current_user),
):
    """获取可疑/异常交易列表（扁平化为单笔交易）。"""
    all_suspicious_txs = []
    all_anomalies = []
    if analysis_id and analysis_id in _analysis_results:
        all_anomalies = _analysis_results[analysis_id].get("anomalies", [])
    elif _analysis_results:
        latest_key = sorted(_analysis_results.keys())[-1]
        all_anomalies = _analysis_results[latest_key].get("anomalies", [])

    severity_order = {"重大": 0, "重要": 1, "一般": 2}
    for a in all_anomalies:
        if severity and a.get("severity") != severity:
            continue
        if anomaly_type and a.get("type") != anomaly_type:
            continue
        for tx in a.get("transactions", []):
            tx_item = dict(tx)
            tx_item["anomaly_type"] = a.get("type")
            tx_item["anomaly_title"] = a.get("title")
            tx_item["anomaly_severity"] = a.get("severity")
            tx_item["anomaly_description"] = a.get("description")
            tx_item["risk_score"] = a.get("risk_score", 0)
            tx_item["_sort_key"] = (severity_order.get(a.get("severity", "一般"), 3), -a.get("risk_score", 0))
            all_suspicious_txs.append(tx_item)

    all_suspicious_txs.sort(key=lambda x: x.get("_sort_key", (3, 0)))
    start = (page - 1) * page_size
    items = all_suspicious_txs[start:start + page_size]
    for it in items:
        it.pop("_sort_key", None)

    return _ok(
        items=items,
        total=len(all_suspicious_txs),
        page=page,
        page_size=page_size,
    )


@router.get("/analyze/patterns", summary="交易模式分析")
async def get_transaction_patterns(
    request: Request,
    analysis_id: str | None = Query(None),
    user: dict = Depends(get_current_user),
):
    """分析交易模式和规律。"""
    if analysis_id and analysis_id in _analysis_results:
        rd = _analysis_results[analysis_id]
    elif _analysis_results:
        latest_key = sorted(_analysis_results.keys())[-1]
        rd = _analysis_results[latest_key]
    else:
        return _ok(patterns=[], monthly_flow=[], top_counterparties=[], summary="暂无交易数据")

    monthly = rd.get("monthly_flow", [])
    cp_stats = rd.get("counterparty_stats", {})
    top_cps = cp_stats.get("top", [])[:10] if isinstance(cp_stats, dict) else []

    patterns = []
    if monthly:
        max_month = max(monthly, key=lambda m: m["inflow"] + m["outflow"])
        patterns.append({"type": "peak_month", "description": f"交易峰值月份: {max_month['month']}，合计{max_month['inflow']+max_month['outflow']:,.2f}元"})
    anomalies_by_type = {}
    for a in rd.get("anomalies", []):
        t = a.get("type", "unknown")
        anomalies_by_type[t] = anomalies_by_type.get(t, 0) + 1
    for atype, cnt in anomalies_by_type.items():
        patterns.append({"type": atype, "count": cnt, "description": f"发现{cnt}笔{atype}类型异常"})

    return _ok(
        patterns=patterns,
        monthly_flow=monthly,
        top_counterparties=top_cps,
        counterparty_count=cp_stats.get("total_counterparties", 0) if isinstance(cp_stats, dict) else 0,
        summary=f"覆盖{len(monthly)}个月，共{cp_stats.get('total_counterparties', 0)}个交易对手方",
    )


@router.get("/analyze/anomalies", summary="获取异常类型统计")
async def get_anomalies(
    request: Request,
    method: str | None = Query(None),
    analysis_id: str | None = Query(None),
    user: dict = Depends(get_current_user),
):
    """按类型统计异常。"""
    anomalies = []
    if analysis_id and analysis_id in _analysis_results:
        anomalies = _analysis_results[analysis_id].get("anomalies", [])
    else:
        for ar in _analysis_results.values():
            anomalies.extend(ar.get("anomalies", []))

    by_type = {}
    by_severity = {"重大": 0, "重要": 0, "一般": 0}
    for a in anomalies:
        t = a.get("type", "unknown")
        s = a.get("severity", "一般")
        if t not in by_type:
            by_type[t] = {"type": t, "count": 0, "total_amount": 0}
        by_type[t]["count"] += 1
        by_type[t]["total_amount"] += a.get("related_amount", 0)
        by_severity[s] = by_severity.get(s, 0) + 1

    return _ok(
        by_type=list(by_type.values()),
        by_severity=by_severity,
        total=len(anomalies),
        total_suspicious_amount=sum(a.get("related_amount", 0) for a in anomalies),
    )


@router.get("/visualization", summary="可视化数据")
async def get_visualization(
    request: Request,
    analysis_id: str | None = Query(None),
    user: dict = Depends(get_current_user),
):
    """获取可视化图表数据。"""
    if analysis_id and analysis_id in _analysis_results:
        rd = _analysis_results[analysis_id]
    elif _analysis_results:
        latest_key = sorted(_analysis_results.keys())[-1]
        rd = _analysis_results[latest_key]
    else:
        return _ok(monthly_flow=[], category_distribution=[], trend=[], summary="暂无可视化数据")

    monthly = rd.get("monthly_flow", [])
    cp_stats = rd.get("counterparty_stats", {})
    top_cps = cp_stats.get("top", [])[:8] if isinstance(cp_stats, dict) else []
    category_dist = [{"name": cp["name"][:20], "amount": cp["total"]} for cp in top_cps]

    trend = []
    for m in monthly:
        trend.append({"date": m["month"], "inflow": m["inflow"], "outflow": m["outflow"], "net": m["net"]})

    return _ok(
        monthly_flow=monthly,
        category_distribution=category_dist,
        trend=trend,
        top_counterparties=top_cps,
        date_range=rd.get("date_range", ["", ""]),
        summary=f"时间跨度{len(monthly)}个月，共{rd.get('total_transactions', 0)}笔交易",
    )


@router.get("/stats", summary="统计概览")
async def get_bank_flow_stats(
    request: Request,
    analysis_id: str | None = Query(None),
    user: dict = Depends(get_current_user),
):
    """获取银行流水统计概览。"""
    if analysis_id and analysis_id in _analysis_results:
        rd = _analysis_results[analysis_id]
    elif _analysis_results:
        latest_key = sorted(_analysis_results.keys())[-1]
        rd = _analysis_results[latest_key]
    else:
        return _ok(
            total_transactions=0,
            total_inflow=0.0,
            total_outflow=0.0,
            net_flow=0.0,
            anomaly_count=0,
            avg_transaction=0.0,
            risk_level="无数据",
        )

    avg_tx = (rd["total_inflow"] + rd["total_outflow"]) / max(rd["total_transactions"], 1)
    return _ok(
        total_transactions=rd["total_transactions"],
        total_inflow=rd["total_inflow"],
        total_outflow=rd["total_outflow"],
        net_flow=rd["net_flow"],
        opening_balance=rd.get("opening_balance", 0),
        closing_balance=rd.get("closing_balance", 0),
        anomaly_count=len(rd.get("anomalies", [])),
        avg_transaction=round(avg_tx, 2),
        risk_summary=rd.get("risk_summary", {}),
        date_range=rd.get("date_range", ["", ""]),
        imports_count=len(_imported_flows),
    )


@router.get("/imports", summary="已导入流水列表")
async def list_imports(
    request: Request,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: dict = Depends(get_current_user),
):
    items = list(_imported_flows.values())
    items.sort(key=lambda x: x.get("imported_at", ""), reverse=True)
    start = (page - 1) * page_size
    return _ok(items=items[start:start+page_size], total=len(items), page=page, page_size=page_size)
