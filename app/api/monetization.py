import json
import os
from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.api.deps import get_current_active_user

router = APIRouter(

    dependencies=[Depends(get_current_active_user)]

)


class SubscriptionTier(BaseModel):
    id: str
    name: str
    price: float
    billing_cycle: str
    features: List[str]
    limits: Dict[str, int]
    highlight: Optional[bool] = False
    badge: Optional[str] = None


class UsageMetrics(BaseModel):
    documents_analyzed: int = 0
    ai_queries_used: int = 0
    storage_used: float = 0.0
    revenue: float = 0.0


class PaymentRequest(BaseModel):
    tier_id: str
    payment_method: str
    user_id: Optional[str] = None


class ABTestEvent(BaseModel):
    test_id: str
    variant_id: str
    event_type: str
    metadata: Optional[Dict[str, Any]] = None


class MonetizationConfig:
    TIERS = [
        {
            "id": "free",
            "name": "免费版",
            "price": 0,
            "billing_cycle": "monthly",
            "features": [
                "每月5次审计分析",
                "基础AI助手",
                "最多上传10个文档",
                "基础报告生成",
                "社区支持",
            ],
            "limits": {
                "documentsPerMonth": 10,
                "analysesPerMonth": 5,
                "aiQueriesPerDay": 10,
                "storageGB": 1,
            },
            "highlight": False,
        },
        {
            "id": "pro",
            "name": "专业版",
            "price": 299,
            "billing_cycle": "monthly",
            "features": [
                "无限审计分析",
                "高级AI助手",
                "无限文档上传",
                "高级报告生成",
                "银行流水深度分析",
                "知识库完整访问",
                "优先技术支持",
                "API访问权限",
            ],
            "limits": {
                "documentsPerMonth": -1,
                "analysesPerMonth": -1,
                "aiQueriesPerDay": -1,
                "storageGB": 50,
            },
            "highlight": True,
            "badge": "最受欢迎",
        },
        {
            "id": "enterprise",
            "name": "企业版",
            "price": 999,
            "billing_cycle": "monthly",
            "features": [
                "专业版所有功能",
                "多用户协作",
                "自定义审计规则",
                "私有化部署支持",
                "专属客户经理",
                "SLA保障",
                "数据导出API",
                "定制化开发",
                "培训服务",
            ],
            "limits": {
                "documentsPerMonth": -1,
                "analysesPerMonth": -1,
                "aiQueriesPerDay": -1,
                "storageGB": 500,
            },
            "highlight": False,
            "badge": "企业首选",
        },
    ]

    AB_TESTS = {
        "pricing_display": {
            "id": "pricing_display",
            "name": "定价展示方式测试",
            "variants": [
                {
                    "id": "control",
                    "name": "标准定价",
                    "config": {"showMonthlyPrice": True, "highlightSavings": False},
                    "traffic": 50,
                },
                {
                    "id": "variant_a",
                    "name": "突出节省",
                    "config": {
                        "showMonthlyPrice": True,
                        "highlightSavings": True,
                        "savingsText": "年付省20%",
                    },
                    "traffic": 50,
                },
            ],
            "status": "running",
            "metrics": {"impressions": 0, "clicks": 0, "conversions": 0, "revenue": 0},
        },
        "upgrade_button": {
            "id": "upgrade_button",
            "name": "升级按钮文案测试",
            "variants": [
                {
                    "id": "control",
                    "name": "立即升级",
                    "config": {"text": "立即升级", "color": "primary"},
                    "traffic": 33,
                },
                {
                    "id": "variant_a",
                    "name": "开始免费试用",
                    "config": {"text": "开始免费试用", "color": "success"},
                    "traffic": 33,
                },
                {
                    "id": "variant_b",
                    "name": "解锁全部功能",
                    "config": {"text": "解锁全部功能", "color": "warning"},
                    "traffic": 34,
                },
            ],
            "status": "running",
            "metrics": {"impressions": 0, "clicks": 0, "conversions": 0, "revenue": 0},
        },
    }


@router.get("/tiers")
async def get_subscription_tiers():
    """获取所有订阅方案"""
    return {"success": True, "data": MonetizationConfig.TIERS}


@router.get("/tier/{tier_id}")
async def get_tier(tier_id: str):
    """获取特定订阅方案详情"""
    tier = next((t for t in MonetizationConfig.TIERS if t["id"] == tier_id), None)
    if not tier:
        raise HTTPException(status_code=404, detail="订阅方案不存在")
    return {"success": True, "data": tier}


@router.post("/check-feature")
async def check_feature_access(feature: str, tier_id: str = "free"):
    """检查功能访问权限"""
    tier = next((t for t in MonetizationConfig.TIERS if t["id"] == tier_id), None)
    if not tier:
        raise HTTPException(status_code=404, detail="订阅方案不存在")

    feature_access = {
        "audit_analysis": tier["limits"]["analysesPerMonth"] > 0
        or tier["limits"]["analysesPerMonth"] == -1,
        "ai_assistant": tier["limits"]["aiQueriesPerDay"] > 0
        or tier["limits"]["aiQueriesPerDay"] == -1,
        "document_upload": tier["limits"]["documentsPerMonth"] > 0
        or tier["limits"]["documentsPerMonth"] == -1,
        "bank_flow_analysis": tier_id != "free",
        "advanced_reports": tier_id != "free",
        "knowledge_base": tier_id != "free",
        "api_access": tier_id in ["pro", "enterprise"],
        "custom_rules": tier_id == "enterprise",
        "multi_user": tier_id == "enterprise",
    }

    has_access = feature_access.get(feature, False)

    return {
        "success": True,
        "data": {
            "feature": feature,
            "has_access": has_access,
            "tier": tier_id,
            "limits": tier["limits"],
        },
    }


@router.post("/usage/increment")
async def increment_usage(feature: str, user_id: Optional[str] = None):
    """增加使用量计数"""
    usage_file = f"app/data/usage_{user_id or 'default'}.json"

    try:
        if os.path.exists(usage_file):
            with open(usage_file, "r", encoding="utf-8") as f:
                usage = json.load(f)
        else:
            usage = {
                "documents_analyzed": 0,
                "ai_queries_used": 0,
                "storage_used": 0.0,
                "last_updated": datetime.now().isoformat(),
            }

        if feature == "audit_analysis":
            usage["documents_analyzed"] += 1
        elif feature == "ai_assistant":
            usage["ai_queries_used"] += 1
        elif feature == "document_upload":
            usage["documents_analyzed"] += 1

        usage["last_updated"] = datetime.now().isoformat()

        os.makedirs(os.path.dirname(usage_file), exist_ok=True)
        with open(usage_file, "w", encoding="utf-8") as f:
            json.dump(usage, f, ensure_ascii=False, indent=2)

        return {"success": True, "data": usage}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/usage/{user_id}")
async def get_usage(user_id: str):
    """获取用户使用量统计"""
    usage_file = f"app/data/usage_{user_id}.json"

    if os.path.exists(usage_file):
        with open(usage_file, "r", encoding="utf-8") as f:
            usage = json.load(f)
    else:
        usage = {
            "documents_analyzed": 0,
            "ai_queries_used": 0,
            "storage_used": 0.0,
            "last_updated": datetime.now().isoformat(),
        }

    return {"success": True, "data": usage}


@router.post("/payment/process")
async def process_payment(payment: PaymentRequest):
    """处理支付请求"""
    tier = next((t for t in MonetizationConfig.TIERS if t["id"] == payment.tier_id), None)
    if not tier:
        raise HTTPException(status_code=404, detail="订阅方案不存在")

    payment_record = {
        "tier_id": payment.tier_id,
        "amount": tier["price"],
        "payment_method": payment.payment_method,
        "user_id": payment.user_id,
        "status": "completed",
        "timestamp": datetime.now().isoformat(),
        "transaction_id": f"TXN_{datetime.now().strftime('%Y%m%d%H%M%S')}",
    }

    payment_file = f"app/data/payments_{payment.user_id or 'default'}.json"
    payments = []

    if os.path.exists(payment_file):
        with open(payment_file, "r", encoding="utf-8") as f:
            payments = json.load(f)

    payments.append(payment_record)

    os.makedirs(os.path.dirname(payment_file), exist_ok=True)
    with open(payment_file, "w", encoding="utf-8") as f:
        json.dump(payments, f, ensure_ascii=False, indent=2)

    return {"success": True, "data": payment_record, "message": "支付成功"}


@router.get("/ab-tests")
async def get_ab_tests():
    """获取所有A/B测试"""
    return {"success": True, "data": MonetizationConfig.AB_TESTS}


@router.get("/ab-test/{test_id}")
async def get_ab_test(test_id: str):
    """获取特定A/B测试"""
    test = MonetizationConfig.AB_TESTS.get(test_id)
    if not test:
        raise HTTPException(status_code=404, detail="A/B测试不存在")
    return {"success": True, "data": test}


@router.post("/ab-test/event")
async def track_ab_test_event(event: ABTestEvent):
    """跟踪A/B测试事件"""
    test = MonetizationConfig.AB_TESTS.get(event.test_id)
    if not test:
        raise HTTPException(status_code=404, detail="A/B测试不存在")

    event_record = {
        "test_id": event.test_id,
        "variant_id": event.variant_id,
        "event_type": event.event_type,
        "metadata": event.metadata,
        "timestamp": datetime.now().isoformat(),
    }

    events_file = f"app/data/ab_test_events_{event.test_id}.json"
    events = []

    if os.path.exists(events_file):
        with open(events_file, "r", encoding="utf-8") as f:
            events = json.load(f)

    events.append(event_record)

    os.makedirs(os.path.dirname(events_file), exist_ok=True)
    with open(events_file, "w", encoding="utf-8") as f:
        json.dump(events, f, ensure_ascii=False, indent=2)

    if event.event_type == "impression":
        test["metrics"]["impressions"] += 1
    elif event.event_type == "click":
        test["metrics"]["clicks"] += 1
    elif event.event_type == "conversion":
        test["metrics"]["conversions"] += 1
        if event.metadata and "revenue" in event.metadata:
            test["metrics"]["revenue"] += event.metadata["revenue"]

    return {"success": True, "message": "事件已记录"}


@router.get("/analytics/{user_id}")
async def get_analytics(user_id: str):
    """获取用户分析数据"""
    usage_file = f"app/data/usage_{user_id}.json"
    payments_file = f"app/data/payments_{user_id}.json"

    usage = {}
    payments = []

    if os.path.exists(usage_file):
        with open(usage_file, "r", encoding="utf-8") as f:
            usage = json.load(f)

    if os.path.exists(payments_file):
        with open(payments_file, "r", encoding="utf-8") as f:
            payments = json.load(f)

    total_revenue = sum(p.get("amount", 0) for p in payments)

    return {
        "success": True,
        "data": {
            "usage": usage,
            "payments": payments,
            "total_revenue": total_revenue,
            "conversion_rate": len(payments) / max(usage.get("documents_analyzed", 1), 1) * 100,
        },
    }


@router.get("/revenue/report")
async def get_revenue_report():
    """获取收入报告"""
    total_revenue = 0
    total_users = 0
    tier_distribution = {"free": 0, "pro": 0, "enterprise": 0}

    data_dir = "app/data"
    if os.path.exists(data_dir):
        for filename in os.listdir(data_dir):
            if filename.startswith("payments_") and filename.endswith(".json"):
                filepath = os.path.join(data_dir, filename)
                with open(filepath, "r", encoding="utf-8") as f:
                    payments = json.load(f)
                    for payment in payments:
                        total_revenue += payment.get("amount", 0)
                        tier = payment.get("tier_id", "free")
                        tier_distribution[tier] = tier_distribution.get(tier, 0) + 1
                    total_users += 1

    return {
        "success": True,
        "data": {
            "total_revenue": total_revenue,
            "total_users": total_users,
            "tier_distribution": tier_distribution,
            "average_revenue_per_user": total_revenue / max(total_users, 1),
            "report_date": datetime.now().isoformat(),
        },
    }
