"""Tests for Cross-reference Module - MT-1.

测试交叉引用引擎服务和 API 端点。
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.api.crossref import get_crossref_engine
from app.services.crossref import CrossRefEngine, EntityType, RelationshipType


@pytest.fixture(autouse=True)
def reset_crossref_engine():
    """每个测试前重置全局引擎单例，避免状态累积。"""
    engine = get_crossref_engine()
    engine.reset()
    yield
    engine.reset()


class TestCrossRefEngine:
    """交叉引用引擎服务测试。"""

    def test_index_entity(self):
        """测试索引实体。"""
        engine = CrossRefEngine()
        entity_id = engine.index_entity(
            entity_id="proj-001",
            entity_type=EntityType.PROJECT,
            title="某市政道路工程审计",
            metadata={"year": 2024, "region": "江西"},
        )
        assert entity_id == "proj-001"
        assert engine.entity_count == 1

        entity = engine.get_entity("proj-001")
        assert entity is not None
        assert entity.title == "某市政道路工程审计"
        assert entity.metadata["year"] == 2024

    def test_index_entity_auto_id(self):
        """测试自动生成实体 ID。"""
        engine = CrossRefEngine()
        entity_id = engine.index_entity(
            entity_id="",
            entity_type=EntityType.FINDING,
            title="超概算问题",
        )
        assert entity_id  # 非空
        assert engine.entity_count == 1

    def test_add_relationship(self):
        """测试创建关系。"""
        engine = CrossRefEngine()
        engine.index_entity("proj-001", EntityType.PROJECT, "项目 A")
        engine.index_entity("finding-001", EntityType.FINDING, "发现 1")

        rel_id = engine.add_relationship(
            source_id="proj-001",
            target_id="finding-001",
            relationship_type=RelationshipType.REFERENCES,
            weight=0.9,
            metadata={"confidence": "high"},
        )
        assert rel_id
        assert engine.relationship_count == 1

    def test_add_relationship_invalid_entity(self):
        """测试创建关系时实体不存在。"""
        engine = CrossRefEngine()
        engine.index_entity("proj-001", EntityType.PROJECT, "项目 A")

        with pytest.raises(ValueError, match="目标实体不存在"):
            engine.add_relationship(
                source_id="proj-001",
                target_id="finding-999",
                relationship_type=RelationshipType.REFERENCES,
            )

    def test_find_related(self):
        """测试查找相关实体。"""
        engine = CrossRefEngine()
        engine.index_entity("proj-001", EntityType.PROJECT, "项目 A")
        engine.index_entity("finding-001", EntityType.FINDING, "发现 1")
        engine.index_entity("finding-002", EntityType.FINDING, "发现 2")
        engine.index_entity("case-001", EntityType.CASE, "案例 1")

        engine.add_relationship("proj-001", "finding-001", RelationshipType.REFERENCES, 0.9)
        engine.add_relationship("proj-001", "finding-002", RelationshipType.REFERENCES, 0.8)
        engine.add_relationship("proj-001", "case-001", RelationshipType.SIMILAR_TO, 0.7)

        # 查找所有相关
        related = engine.find_related("proj-001")
        assert len(related) == 3

        # 按实体类型过滤
        related_findings = engine.find_related(
            "proj-001",
            entity_type=EntityType.FINDING,
        )
        assert len(related_findings) == 2
        assert all(r["entity"]["entity_type"] == "finding" for r in related_findings)

        # 按关系类型过滤
        related_refs = engine.find_related(
            "proj-001",
            relationship_type=RelationshipType.REFERENCES,
        )
        assert len(related_refs) == 2

    def test_find_related_empty(self):
        """测试查找无关联实体。"""
        engine = CrossRefEngine()
        engine.index_entity("proj-001", EntityType.PROJECT, "项目 A")

        related = engine.find_related("proj-001")
        assert len(related) == 0

    def test_get_cross_references(self):
        """测试获取关系图谱。"""
        engine = CrossRefEngine()
        engine.index_entity("proj-001", EntityType.PROJECT, "项目 A")
        engine.index_entity("finding-001", EntityType.FINDING, "发现 1")
        engine.index_entity("case-001", EntityType.CASE, "案例 1")

        engine.add_relationship("proj-001", "finding-001", RelationshipType.REFERENCES)
        engine.add_relationship("finding-001", "case-001", RelationshipType.SUPPORTS)

        # 深度 1: proj-001 + finding-001
        graph = engine.get_cross_references("proj-001", depth=1)
        assert graph["center_entity_id"] == "proj-001"
        assert len(graph["nodes"]) == 2
        assert len(graph["edges"]) == 1

        # 深度 2: proj-001 + finding-001 + case-001
        graph = engine.get_cross_references("proj-001", depth=2)
        assert len(graph["nodes"]) == 3
        assert len(graph["edges"]) == 2

    def test_remove_entity(self):
        """测试移除实体级联删除关系。"""
        engine = CrossRefEngine()
        engine.index_entity("proj-001", EntityType.PROJECT, "项目 A")
        engine.index_entity("finding-001", EntityType.FINDING, "发现 1")
        engine.add_relationship("proj-001", "finding-001", RelationshipType.REFERENCES)

        assert engine.entity_count == 2
        assert engine.relationship_count == 1

        removed = engine.remove_entity("proj-001")
        assert removed is True
        assert engine.entity_count == 1
        assert engine.relationship_count == 0

        # 再次移除不存在的实体
        removed = engine.remove_entity("proj-001")
        assert removed is False

    def test_remove_relationship(self):
        """测试移除关系。"""
        engine = CrossRefEngine()
        engine.index_entity("proj-001", EntityType.PROJECT, "项目 A")
        engine.index_entity("finding-001", EntityType.FINDING, "发现 1")
        rel_id = engine.add_relationship("proj-001", "finding-001", RelationshipType.REFERENCES)

        assert engine.relationship_count == 1

        removed = engine.remove_relationship(rel_id)
        assert removed is True
        assert engine.relationship_count == 0

        # 再次移除不存在的关系
        removed = engine.remove_relationship(rel_id)
        assert removed is False

    def test_statistics(self):
        """测试统计信息。"""
        engine = CrossRefEngine()
        engine.index_entity("proj-001", EntityType.PROJECT, "项目 A")
        engine.index_entity("finding-001", EntityType.FINDING, "发现 1")
        engine.index_entity("finding-002", EntityType.FINDING, "发现 2")
        engine.add_relationship("proj-001", "finding-001", RelationshipType.REFERENCES)
        engine.add_relationship("proj-001", "finding-002", RelationshipType.SIMILAR_TO)

        stats = engine.statistics()
        assert stats["entity_count"] == 3
        assert stats["relationship_count"] == 2
        assert stats["by_entity_type"]["project"] == 1
        assert stats["by_entity_type"]["finding"] == 2
        assert stats["by_relationship_type"]["references"] == 1
        assert stats["by_relationship_type"]["similar_to"] == 1


class TestCrossRefAPI:
    """交叉引用 API 端点测试。"""

    def test_index_entity_api(self, client: TestClient, auth_headers: dict):
        """测试 API 索引实体。"""
        payload = {
            "entity_id": "proj-001",
            "entity_type": "project",
            "title": "某市政道路工程审计",
            "metadata": {"year": 2024},
        }
        response = client.post("/api/v1/crossref/index", json=payload, headers=auth_headers)
        assert response.status_code == 200
        data = response.json()["data"]
        assert data["entity_id"] == "proj-001"
        assert data["entity_type"] == "project"
        assert data["title"] == "某市政道路工程审计"

    def test_create_relationship_api(self, client: TestClient, auth_headers: dict):
        """测试 API 创建关系。"""
        # 先索引两个实体
        client.post(
            "/api/v1/crossref/index",
            json={"entity_id": "proj-001", "entity_type": "project", "title": "项目 A"},
            headers=auth_headers,
        )
        client.post(
            "/api/v1/crossref/index",
            json={"entity_id": "finding-001", "entity_type": "finding", "title": "发现 1"},
            headers=auth_headers,
        )

        # 创建关系
        payload = {
            "source_id": "proj-001",
            "target_id": "finding-001",
            "relationship_type": "references",
            "weight": 0.9,
        }
        response = client.post("/api/v1/crossref/index", json=payload, headers=auth_headers)
        assert response.status_code == 200
        data = response.json()["data"]
        assert data["source_id"] == "proj-001"
        assert data["target_id"] == "finding-001"
        assert data["relationship_type"] == "references"

    def test_find_related_api(self, client: TestClient, auth_headers: dict):
        """测试 API 查找相关实体。"""
        # 准备数据
        client.post(
            "/api/v1/crossref/index",
            json={"entity_id": "proj-001", "entity_type": "project", "title": "项目 A"},
            headers=auth_headers,
        )
        client.post(
            "/api/v1/crossref/index",
            json={"entity_id": "finding-001", "entity_type": "finding", "title": "发现 1"},
            headers=auth_headers,
        )
        client.post(
            "/api/v1/crossref/index",
            json={
                "source_id": "proj-001",
                "target_id": "finding-001",
                "relationship_type": "references",
            },
            headers=auth_headers,
        )

        # 查询相关实体
        response = client.get(
            "/api/v1/crossref/project/proj-001/related",
            headers=auth_headers,
        )
        assert response.status_code == 200
        data = response.json()["data"]
        assert data["entity_id"] == "proj-001"
        assert data["count"] == 1
        assert data["related"][0]["entity"]["entity_id"] == "finding-001"

    def test_find_related_with_filters(self, client: TestClient, auth_headers: dict):
        """测试 API 带过滤条件查找相关实体。"""
        # 准备数据
        client.post(
            "/api/v1/crossref/index",
            json={"entity_id": "proj-001", "entity_type": "project", "title": "项目 A"},
            headers=auth_headers,
        )
        client.post(
            "/api/v1/crossref/index",
            json={"entity_id": "finding-001", "entity_type": "finding", "title": "发现 1"},
            headers=auth_headers,
        )
        client.post(
            "/api/v1/crossref/index",
            json={"entity_id": "case-001", "entity_type": "case", "title": "案例 1"},
            headers=auth_headers,
        )
        client.post(
            "/api/v1/crossref/index",
            json={
                "source_id": "proj-001",
                "target_id": "finding-001",
                "relationship_type": "references",
            },
            headers=auth_headers,
        )
        client.post(
            "/api/v1/crossref/index",
            json={
                "source_id": "proj-001",
                "target_id": "case-001",
                "relationship_type": "similar_to",
            },
            headers=auth_headers,
        )

        # 按目标实体类型过滤
        response = client.get(
            "/api/v1/crossref/project/proj-001/related?target_type=finding",
            headers=auth_headers,
        )
        assert response.status_code == 200
        data = response.json()["data"]
        assert data["count"] == 1
        assert data["related"][0]["entity"]["entity_type"] == "finding"

        # 按关系类型过滤
        response = client.get(
            "/api/v1/crossref/project/proj-001/related?rel_type=similar_to",
            headers=auth_headers,
        )
        assert response.status_code == 200
        data = response.json()["data"]
        assert data["count"] == 1
        assert data["related"][0]["entity"]["entity_id"] == "case-001"

    def test_get_graph_api(self, client: TestClient, auth_headers: dict):
        """测试 API 获取关系图谱。"""
        # 准备数据
        client.post(
            "/api/v1/crossref/index",
            json={"entity_id": "proj-001", "entity_type": "project", "title": "项目 A"},
            headers=auth_headers,
        )
        client.post(
            "/api/v1/crossref/index",
            json={"entity_id": "finding-001", "entity_type": "finding", "title": "发现 1"},
            headers=auth_headers,
        )
        client.post(
            "/api/v1/crossref/index",
            json={
                "source_id": "proj-001",
                "target_id": "finding-001",
                "relationship_type": "references",
            },
            headers=auth_headers,
        )

        # 获取图谱
        response = client.get(
            "/api/v1/crossref/graph?entity_id=proj-001&depth=1",
            headers=auth_headers,
        )
        assert response.status_code == 200
        data = response.json()["data"]
        assert data["center_entity_id"] == "proj-001"
        assert data["depth"] == 1
        assert len(data["nodes"]) == 2
        assert len(data["edges"]) == 1

    def test_get_stats_api(self, client: TestClient, auth_headers: dict):
        """测试 API 获取统计信息。"""
        # 准备数据
        client.post(
            "/api/v1/crossref/index",
            json={"entity_id": "proj-001", "entity_type": "project", "title": "项目 A"},
            headers=auth_headers,
        )
        client.post(
            "/api/v1/crossref/index",
            json={"entity_id": "finding-001", "entity_type": "finding", "title": "发现 1"},
            headers=auth_headers,
        )
        client.post(
            "/api/v1/crossref/index",
            json={
                "source_id": "proj-001",
                "target_id": "finding-001",
                "relationship_type": "references",
            },
            headers=auth_headers,
        )

        # 获取统计
        response = client.get("/api/v1/crossref/stats", headers=auth_headers)
        assert response.status_code == 200
        data = response.json()["data"]
        assert data["entity_count"] == 2
        assert data["relationship_count"] == 1
        assert data["by_entity_type"]["project"] == 1
        assert data["by_entity_type"]["finding"] == 1

    def test_invalid_entity_type(self, client: TestClient, auth_headers: dict):
        """测试无效实体类型。"""
        payload = {
            "entity_id": "invalid-001",
            "entity_type": "invalid_type",
            "title": "测试",
        }
        response = client.post("/api/v1/crossref/index", json=payload, headers=auth_headers)
        assert response.status_code == 400

    def test_entity_not_found(self, client: TestClient, auth_headers: dict):
        """测试查询不存在的实体。"""
        response = client.get(
            "/api/v1/crossref/project/nonexistent/related",
            headers=auth_headers,
        )
        assert response.status_code == 404
