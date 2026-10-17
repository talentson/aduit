"""数据脱敏和 PII 检测 API - MT-4。

提供:
  - POST /mask - 对 payload 中的敏感数据脱敏
  - POST /detect - 检测 payload 中的 PII(不脱敏)
  - GET /rules - 列出脱敏规则和 PII 类别
  - POST /test - 在样本数据上测试脱敏效果
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request

from app.api.deps import get_current_user
from app.api.response import api_success
from app.core.data_masking import mask_response_data
from app.core.logging import get_logger
from app.security.pii import PIICategory, PIIDetector

logger = get_logger("audit.masking_api")
router = APIRouter(dependencies=[Depends(get_current_user)])


# ─── 辅助函数 ───

def _count_masked_fields(original: Any, masked: Any) -> int:
    """递归比较原始和脱敏后的数据,统计被脱敏的字段数。"""
    count = 0
    if isinstance(original, dict) and isinstance(masked, dict):
        for k in original:
            if k in masked:
                if original[k] != masked[k]:
                    count += 1
                count += _count_masked_fields(original[k], masked[k])
    elif isinstance(original, list) and isinstance(masked, list):
        for o, m in zip(original, masked, strict=False):
            count += _count_masked_fields(o, m)
    return count


def _extract_text_from_data(data: Any) -> list[str]:
    """从 dict/list/str 中提取所有字符串值用于 PII 检测。"""
    texts: list[str] = []
    if isinstance(data, str):
        texts.append(data)
    elif isinstance(data, dict):
        for v in data.values():
            texts.extend(_extract_text_from_data(v))
    elif isinstance(data, list):
        for item in data:
            texts.extend(_extract_text_from_data(item))
    return texts


def _detect_pii_in_data(data: Any, categories: set[PIICategory] | None = None) -> list[dict]:
    """递归检测数据中的 PII,返回匹配列表。"""
    detector = PIIDetector(categories=categories)
    matches: list[dict] = []

    def _detect_recursive(obj: Any, path: str = "") -> None:
        if isinstance(obj, str):
            if len(obj) >= 11:  # 只检测有足够长度的字符串
                detected = detector.detect(obj)
                for m in detected:
                    matches.append({
                        "category": m.category.value,
                        "value": m.value,
                        "start": m.start,
                        "end": m.end,
                        "masked": m.masked or "",
                        "path": path,
                    })
        elif isinstance(obj, dict):
            for k, v in obj.items():
                _detect_recursive(v, f"{path}.{k}" if path else k)
        elif isinstance(obj, list):
            for i, item in enumerate(obj):
                _detect_recursive(item, f"{path}[{i}]")

    _detect_recursive(data)
    return matches


# ─── 端点 ───

@router.post("/mask", summary="MT-4 数据脱敏")
async def mask_data(request: Request, body: dict[str, Any]):
    """MT-4: 对 payload 中的敏感数据脱敏。

    请求体:
      - data: 待脱敏的数据(支持 dict/list/str)
      - deep: 是否递归处理嵌套结构(默认 true)

    返回:
      - masked_data: 脱敏后的数据
      - fields_masked: 被脱敏的字段数
      - original_type: 原始数据类型
    """
    data = body.get("data")
    deep = body.get("deep", True)

    if data is None:
        raise HTTPException(400, "缺少 data 字段")

    original_type = type(data).__name__
    masked = mask_response_data(data, deep=deep)
    fields_masked = _count_masked_fields(data, masked)

    return api_success(data={
        "masked_data": masked,
        "fields_masked": fields_masked,
        "original_type": original_type,
    })


@router.post("/detect", summary="MT-4 PII 检测")
async def detect_pii(request: Request, body: dict[str, Any]):
    """MT-4: 检测 payload 中的 PII(不脱敏)。

    请求体:
      - data: 待检测的数据(支持 dict/list/str)

    返回:
      - total_matches: 检测到的 PII 总数
      - matches: 匹配详情列表
      - categories_found: 发现的 PII 类别
    """
    data = body.get("data")
    if data is None:
        raise HTTPException(400, "缺少 data 字段")

    matches = _detect_pii_in_data(data)
    categories_found = list({m["category"] for m in matches})

    return api_success(data={
        "total_matches": len(matches),
        "matches": matches,
        "categories_found": categories_found,
    })


@router.get("/rules", summary="MT-4 脱敏规则列表")
async def list_rules(request: Request):
    """MT-4: 列出脱敏规则和 PII 类别。

    返回:
      - rules: 脱敏规则列表(含示例)
      - pii_categories: 支持的 PII 类别
      - secret_keys: 已知敏感字段 key
    """
    # 脱敏规则(基于 app/core/data_masking.py 和 app/security/masking.py)
    rules = [
        {
            "category": "phone",
            "description": "中国大陆手机号:前 3 + **** + 后 4",
            "example_input": "13812345678",
            "example_output": "138****5678",
        },
        {
            "category": "id_card",
            "description": "身份证:前 6 + ******** + 后 4",
            "example_input": "110101199001011234",
            "example_output": "110101********1234",
        },
        {
            "category": "bank_card",
            "description": "银行卡:前 4 + **** + 后 4",
            "example_input": "6222021234567890123",
            "example_output": "6222***********0123",
        },
        {
            "category": "email",
            "description": "邮箱:首尾字符 + **** + @domain",
            "example_input": "john.doe@example.com",
            "example_output": "j*******e@example.com",
        },
        {
            "category": "name",
            "description": "姓名:保留姓,其余 *",
            "example_input": "张三",
            "example_output": "张*",
        },
        {
            "category": "secret_keys",
            "description": "已知敏感 key(password/token 等)直接替换为 [REDACTED]",
            "example_input": "password: mysecret",
            "example_output": "password: [REDACTED]",
        },
    ]

    # PII 类别
    pii_categories = [
        {"value": cat.value, "name": cat.name}
        for cat in PIICategory
    ]

    # 已知敏感 key(从 data_masking.py 导入)
    from app.core.data_masking import _SECRET_KEYS
    secret_keys = sorted(_SECRET_KEYS)

    return api_success(data={
        "rules": rules,
        "pii_categories": pii_categories,
        "secret_keys": secret_keys,
    })


@router.post("/test", summary="MT-4 脱敏测试")
async def test_masking(request: Request, body: dict[str, Any]):
    """MT-4: 在样本数据上测试脱敏效果。

    请求体:
      - sample_data: 待测试的样本数据
      - categories: 限定检测的 PII 类别(可选)

    返回:
      - original: 原始数据
      - masked: 脱敏后数据
      - pii_detected: 检测到的 PII 列表
      - summary: 摘要信息
    """
    sample_data = body.get("sample_data")
    categories_filter = body.get("categories")

    if sample_data is None:
        raise HTTPException(400, "缺少 sample_data 字段")

    # 解析类别过滤
    categories_set = None
    if categories_filter:
        categories_set = set()
        for cat_str in categories_filter:
            try:
                categories_set.add(PIICategory(cat_str))
            except ValueError:
                raise HTTPException(400, f"未知的 PII 类别: {cat_str}")

    # 脱敏
    masked = mask_response_data(sample_data, deep=True)

    # PII 检测
    pii_detected = _detect_pii_in_data(sample_data, categories=categories_set)

    # 生成摘要
    fields_masked = _count_masked_fields(sample_data, masked)
    summary = f"检测到 {len(pii_detected)} 处 PII,脱敏了 {fields_masked} 个字段"

    return api_success(data={
        "original": sample_data,
        "masked": masked,
        "pii_detected": pii_detected,
        "summary": summary,
    })


__all__ = ["router"]
