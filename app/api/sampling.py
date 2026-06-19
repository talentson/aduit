"""审计抽样 API - MT-2。

提供四种审计抽样方法的 REST API:
  - 随机抽样
  - 分层抽样
  - 货币单元抽样
  - 系统抽样
"""
from __future__ import annotations

import threading
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request

from app.api.deps import get_current_user
from app.api.response import api_success
from app.api.schemas import (
    MonetarySamplingRequest,
    RandomSamplingRequest,
    SamplingMethodsResponse,
    SamplingResponse,
    StratifiedSamplingRequest,
    SystematicSamplingRequest,
)
from app.core.logging import get_logger
from app.services.sampling import AVAILABLE_METHODS, SamplingEngine, build_sampling_engine

logger = get_logger("audit.sampling_api")
router = APIRouter(dependencies=[Depends(get_current_user)])

# ─── 模块级单例(线程安全懒加载) ───
_engine_lock = threading.Lock()
_engine_instance: SamplingEngine | None = None


def get_sampling_engine() -> SamplingEngine:
    """获取全局抽样引擎单例。"""
    global _engine_instance
    if _engine_instance is not None:
        return _engine_instance
    with _engine_lock:
        if _engine_instance is not None:
            return _engine_instance
        _engine_instance = build_sampling_engine()
        return _engine_instance


def _result_to_response(result) -> dict[str, Any]:
    """SamplingResult → dict。"""
    return SamplingResponse(
        method=result.method,
        sample_size=result.sample_size,
        population_size=result.population_size,
        confidence_level=result.confidence_level,
        items=result.items,
        metadata=result.metadata,
    ).model_dump()


# ─── 端点 ───

@router.post("/random", summary="MT-2 随机抽样")
async def random_sampling(request: Request, body: RandomSamplingRequest):
    """MT-2: 随机抽样。"""
    engine = get_sampling_engine()
    try:
        result = engine.random_sample(
            population=body.population,
            sample_size=body.sample_size,
            confidence_level=body.confidence_level,
        )
        return api_success(data=_result_to_response(result))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/stratified", summary="MT-2 分层抽样")
async def stratified_sampling(request: Request, body: StratifiedSamplingRequest):
    """MT-2: 分层抽样。"""
    engine = get_sampling_engine()
    try:
        result = engine.stratified_sample(
            population=body.population,
            strata_field=body.strata_field,
            sample_size=body.sample_size,
            confidence_level=body.confidence_level,
        )
        return api_success(data=_result_to_response(result))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/monetary", summary="MT-2 货币单元抽样")
async def monetary_sampling(request: Request, body: MonetarySamplingRequest):
    """MT-2: 货币单元抽样。"""
    engine = get_sampling_engine()
    try:
        result = engine.monetary_unit_sample(
            items=body.items,
            values=body.values,
            sample_size=body.sample_size,
            confidence_level=body.confidence_level,
        )
        return api_success(data=_result_to_response(result))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/systematic", summary="MT-2 系统抽样")
async def systematic_sampling(request: Request, body: SystematicSamplingRequest):
    """MT-2: 系统抽样。"""
    engine = get_sampling_engine()
    try:
        result = engine.systematic_sample(
            population=body.population,
            interval=body.interval,
            confidence_level=body.confidence_level,
        )
        return api_success(data=_result_to_response(result))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/methods", summary="MT-2 可用抽样方法列表")
async def list_methods(request: Request):
    """MT-2: 获取可用抽样方法列表。"""
    from app.api.schemas import SamplingMethodInfo
    
    methods = [SamplingMethodInfo(**m) for m in AVAILABLE_METHODS]
    payload = SamplingMethodsResponse(
        methods=methods,
        total=len(methods),
    )
    return api_success(data=payload.model_dump())


__all__ = ["router", "get_sampling_engine"]
