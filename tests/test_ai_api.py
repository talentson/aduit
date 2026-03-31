"""
AI模块API测试文件
测试所有AI模块的API端点
"""

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_ner_recognize_endpoint(client: AsyncClient):
    """测试NER识别API端点"""
    response = await client.post(
        "/api/v1/ai/ner/recognize",
        json={
            "text": "某公司存在套取资金问题，违反了《中华人民共和国审计法》的规定。",
            "use_ml_fallback": False
        }
    )
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert "entities" in data["data"]
    assert "statistics" in data["data"]


@pytest.mark.asyncio
async def test_ner_batch_endpoint(client: AsyncClient):
    """测试NER批量识别API端点"""
    response = await client.post(
        "/api/v1/ai/ner/batch",
        json={
            "texts": [
                "某公司存在套取资金问题。",
                "违反了《中华人民共和国审计法》的规定。"
            ],
            "use_ml_fallback": False
        }
    )
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert "results" in data["data"]
    assert len(data["data"]["results"]) == 2


@pytest.mark.asyncio
async def test_ner_entity_types_endpoint(client: AsyncClient):
    """测试NER实体类型列表端点"""
    response = await client.get("/api/v1/ai/ner/entity-types")
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert "entity_types" in data["data"]
    assert len(data["data"]["entity_types"]) == 3


@pytest.mark.asyncio
async def test_ner_empty_text(client: AsyncClient):
    """测试NER空文本处理"""
    response = await client.post(
        "/api/v1/ai/ner/recognize",
        json={"text": "", "use_ml_fallback": False}
    )
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is False
    assert data["error"]["code"] == "NER_001"


@pytest.mark.asyncio
async def test_relation_classify_endpoint(client: AsyncClient):
    """测试关系分类API端点"""
    response = await client.post(
        "/api/v1/ai/relation/classify",
        json={
            "entity1": {
                "text": "套取资金",
                "entity_type": "audit-issue",
                "start_pos": 3,
                "end_pos": 7
            },
            "entity2": {
                "text": "《中华人民共和国审计法》",
                "entity_type": "audit-basis",
                "start_pos": 12,
                "end_pos": 26
            },
            "context": "某公司套取资金，违反了《中华人民共和国审计法》的规定。"
        }
    )
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert "relation" in data["data"]


@pytest.mark.asyncio
async def test_relation_batch_endpoint(client: AsyncClient):
    """测试批量关系分类API端点"""
    response = await client.post(
        "/api/v1/ai/relation/classify-batch",
        json={
            "entities": [
                {"text": "某公司", "entity_type": "audit-organization", "start_pos": 0, "end_pos": 3},
                {"text": "套取资金", "entity_type": "audit-issue", "start_pos": 5, "end_pos": 9},
                {"text": "《中华人民共和国审计法》", "entity_type": "audit-basis", "start_pos": 15, "end_pos": 29}
            ],
            "context": "某公司套取资金，违反了《中华人民共和国审计法》的规定。"
        }
    )
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert "relations" in data["data"] or "total_relations" in data["data"]


@pytest.mark.asyncio
async def test_relation_types_endpoint(client: AsyncClient):
    """测试关系类型列表端点"""
    response = await client.get("/api/v1/ai/relation/relation-types")
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert "relation_types" in data["data"]


@pytest.mark.asyncio
async def test_legal_recommend_endpoint(client: AsyncClient):
    """测试法律推荐API端点"""
    response = await client.post(
        "/api/v1/ai/legal/recommend",
        json={
            "audit_issue": {
                "description": "某公司存在套取资金的财务问题",
                "issue_type": "财务问题",
                "severity": "重要",
                "involved_parties": ["某公司"],
                "monetary_amount": 1000000.0
            },
            "top_k": 3,
            "include_penalty": True
        }
    )
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert "recommended_laws" in data["data"] or "audit_issue" in data["data"]


@pytest.mark.asyncio
async def test_issue_summarize_endpoint(client: AsyncClient):
    """测试问题摘要API端点"""
    response = await client.post(
        "/api/v1/ai/issue/summarize",
        json={
            "case_description": "审计发现某公司在2023年度存在套取专项资金的问题，涉及金额约500万元。",
            "context": None
        }
    )
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert "issue_summary" in data["data"] or "issue_type" in data["data"]


@pytest.mark.asyncio
async def test_issue_summarize_batch_endpoint(client: AsyncClient):
    """测试批量问题摘要API端点"""
    response = await client.post(
        "/api/v1/ai/issue/summarize-batch",
        json={
            "case_descriptions": [
                "审计发现某公司存在套取资金问题。",
                "某单位违反规定进行采购。"
            ]
        }
    )
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert "summaries" in data["data"]


@pytest.mark.asyncio
async def test_report_generate_endpoint(client: AsyncClient):
    """测试报告生成API端点"""
    response = await client.post(
        "/api/v1/ai/report/generate",
        json={
            "workpaper_data": {
                "project_name": "2023年度财务审计",
                "audit_target": "某公司",
                "audit_period": "2023年1月至12月",
                "findings": [
                    {
                        "description": "套取专项资金",
                        "severity": "重大",
                        "category": "财务问题"
                    }
                ]
            },
            "report_type": "financial",
            "output_format": "json"
        }
    )
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert "report" in data["data"]


@pytest.mark.asyncio
async def test_report_merge_endpoint(client: AsyncClient):
    """测试工作底稿合并API端点"""
    response = await client.post(
        "/api/v1/ai/report/merge",
        json={
            "workpapers": [
                {
                    "project_name": "2023年度审计",
                    "audit_target": "某公司",
                    "audit_period": "2023年",
                    "findings": [{"description": "问题1", "severity": "一般"}]
                },
                {
                    "project_name": "2023年度审计",
                    "audit_target": "某公司",
                    "audit_period": "2023年",
                    "findings": [{"description": "问题2", "severity": "重要"}]
                }
            ],
            "merge_type": "by_issue",
            "report_type": "financial"
        }
    )
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True


@pytest.mark.asyncio
async def test_benchmark_tasks_endpoint(client: AsyncClient):
    """测试基准测试任务列表端点"""
    response = await client.get("/api/v1/ai/benchmark/tasks")
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert "tasks" in data["data"]


@pytest.mark.asyncio
async def test_benchmark_run_endpoint(client: AsyncClient):
    """测试基准测试执行端点"""
    response = await client.post(
        "/api/v1/ai/benchmark/run",
        json={
            "task_type": "audit_ner",
            "test_data": {
                "predictions": ["entity1", "entity2"],
                "references": ["entity1", "entity3"]
            }
        }
    )
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert "metrics" in data["data"]


@pytest.mark.asyncio
async def test_benchmark_metrics_endpoint(client: AsyncClient):
    """测试基准测试指标列表端点"""
    response = await client.get("/api/v1/ai/benchmark/metrics")
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert "metrics" in data["data"]


@pytest.mark.asyncio
async def test_invalid_task_type(client: AsyncClient):
    """测试无效任务类型"""
    response = await client.post(
        "/api/v1/ai/benchmark/run",
        json={
            "task_type": "invalid_task",
            "test_data": {}
        }
    )
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is False