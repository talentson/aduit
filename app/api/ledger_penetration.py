"""科目余额跨年穿透分析 API（"九把穿透刀·跨年轨迹穿透"对外服务）。

把 app.services.ledger_penetration 的纯计算引擎暴露为 HTTP 端点，
前端/其它服务可上传多年科目余额（或经 finance_data_importer 解析后的结果），
直接获得结构化疑点 + 可读报告。

注意: 本端点只做"异常发现"，不直接定性；是否构成问题须结合证据三角与现场核查。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.api.deps import get_current_user
from app.services.ledger_penetration import (
    PenetrationConfig,
    SubjectBalance,
    render_report,
    run_penetration,
)

router = APIRouter(
    tags=["科目余额穿透"],
    dependencies=[Depends(get_current_user)],
)


class SubjectBalanceIn(BaseModel):
    """单条科目年末余额（归一化输入）。"""

    year: int = Field(..., description="会计年度")
    code: str = Field(..., description="科目编码(可含父/子级)")
    name: str = Field(..., description="科目名称")
    direction: str = Field(..., description="'借' 或 '贷'（余额方向）")
    end_balance: float = Field(..., description="年末余额绝对值(正数)")
    level: int = Field(0, description="科目级次(可选)")


class PenetrationConfigIn(BaseModel):
    """阈值配置（均可选，缺省用引擎默认值）。"""

    prefix_len: int = 4
    yoy_pct_threshold: float = 0.40
    yoy_abs_threshold: float = 10_000.0
    major_abs_threshold: float = 1_000_000.0
    jump_abs_threshold: float = 50_000.0
    zero_eps: float = 1.0
    reverse_abs_threshold: float = 50_000.0
    reverse_tolerance: float = 0.02


class LedgerPenetrationRequest(BaseModel):
    records: list[SubjectBalanceIn] = Field(..., min_length=1, description="多年科目余额记录")
    config: PenetrationConfigIn | None = Field(None, description="可选阈值覆盖")


class LedgerPenetrationResponse(BaseModel):
    findings: list[dict[str, Any]]
    summary: dict[str, Any]
    report: str


@router.post("/analyze", summary="跨年科目余额穿透分析", response_model=LedgerPenetrationResponse)
async def analyze_ledger_penetration(req: LedgerPenetrationRequest):
    """对上传的多年科目余额执行穿透分析。

    聚合口径: 按 4 位科目编码前缀聚合(+借/-贷 净额)。
    报警规则: R1 同比异动(>40%且|Δ|>阈值) / R2 由0骤增 / R3 两科目同额反向。
    """
    cfg = PenetrationConfig(**req.config.model_dump()) if req.config else PenetrationConfig()
    records = [
        SubjectBalance(r.year, r.code, r.name, r.direction, r.end_balance, r.level)
        for r in req.records
    ]
    result = run_penetration(records, cfg)
    return LedgerPenetrationResponse(
        findings=result.findings,
        summary=result.summary,
        report=render_report(result),
    )
