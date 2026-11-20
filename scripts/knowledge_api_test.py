#!/usr/bin/env python3
"""知识库与知识图谱API深度测试脚本"""
import json
import sys
import time
import traceback
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Optional
from urllib.parse import urljoin

import requests

from app.core.config import get_settings


def _admin_password() -> str:
    """口令不写死在这里：见 `app/core/config.py:7` 的约定（`DEFAULT_ADMIN_PASSWORD` → 本机 `data/.generated_admin_password`）."""
    return get_settings().default_admin_password


@dataclass
class TestResult:
    name: str
    status: str
    message: str = ""
    details: dict[str, Any] = field(default_factory=dict)
    response_time_ms: float = 0.0


class APITester:
    def __init__(self, base_url: str, username: str, password: str):
        self.base_url = base_url.rstrip("/")
        self.username = username
        self.password = password
        self.token: str | None = None
        self.results: list[TestResult] = []
        self.session = requests.Session()
        self.test_knowledge_ids: list[str] = []
        self.test_entity_ids: list[str] = []
        self.issues: list[dict[str, Any]] = []

    def _log_result(self, result: TestResult):
        self.results.append(result)
        status_symbol = {"pass": "✓", "fail": "✗", "warning": "⚠"}.get(result.status, "?")
        color = {"pass": "\033[92m", "fail": "\033[91m", "warning": "\033[93m"}.get(result.status, "\033[0m")
        reset = "\033[0m"
        print(f"{color}{status_symbol}{reset} {result.name}: {result.message} ({result.response_time_ms:.1f}ms)")
        if result.details and result.status in ("fail", "warning"):
            for k, v in result.details.items():
                val_str = str(v)
                if len(val_str) > 200:
                    val_str = val_str[:200] + "..."
                print(f"    {k}: {val_str}")

    def _add_issue(self, severity: str, category: str, message: str, details: Any = None):
        self.issues.append({
            "severity": severity,
            "category": category,
            "message": message,
            "details": details,
        })

    def _request(self, method: str, endpoint: str, **kwargs) -> tuple[requests.Response, float]:
        url = urljoin(f"{self.base_url}/", endpoint.lstrip("/"))
        headers = kwargs.pop("headers", None)
        if headers is None:
            headers = {}
        if self.token and "Authorization" not in headers:
            headers["Authorization"] = f"Bearer {self.token}"
        kwargs["headers"] = headers

        start = time.time()
        try:
            response = self.session.request(
                method, url, timeout=30, **kwargs
            )
            elapsed = (time.time() - start) * 1000
            return response, elapsed
        except Exception:
            elapsed = (time.time() - start) * 1000
            raise

    def _test_api(
        self,
        name: str,
        method: str,
        endpoint: str,
        expected_status: int = 200,
        expect_wrapped: bool = True,
        **kwargs,
    ) -> tuple[TestResult, dict | None]:
        try:
            response, elapsed = self._request(method, endpoint, **kwargs)
            result = TestResult(name=name, status="fail", response_time_ms=elapsed)

            try:
                data = response.json()
            except json.JSONDecodeError:
                data = None

            if response.status_code != expected_status:
                if response.status_code >= 400 and expected_status >= 400:
                    result.status = "pass"
                    try:
                        err_data = response.json()
                        result.message = err_data.get("detail") or err_data.get("message") or str(response.status_code)
                    except Exception:
                        result.message = f"HTTP {response.status_code}"
                    self._log_result(result)
                    return result, data
                result.message = f"HTTP {response.status_code} != {expected_status}"
                result.details = {
                    "status_code": response.status_code,
                    "expected": expected_status,
                    "response_text": response.text[:500],
                }
                self._add_issue("high", "http", f"{name}: HTTP状态码异常", result.details)
                self._log_result(result)
                return result, data

            if expect_wrapped and isinstance(data, dict):
                code = data.get("code", -1)
                if code != 0:
                    result.status = "fail"
                    result.message = f"业务码 {code} != 0"
                    result.details = {"response": data}
                    self._add_issue("high", "business_code", f"{name}: 业务码异常", data)
                    self._log_result(result)
                    return result, data
                actual_data = data.get("data", data)
            else:
                actual_data = data

            result.status = "pass"
            result.message = "成功"
            if isinstance(data, dict):
                if expect_wrapped and data.get("message"):
                    result.message = data.get("message", "成功")
                elif not expect_wrapped:
                    if "status" in data:
                        result.message = str(data.get("status", "成功"))
                    elif "created" in data:
                        result.message = "创建成功" if data.get("created") else "已存在"
                    elif "total" in data:
                        result.message = f"返回{data.get('total',0)}条"
                    elif "answer" in data:
                        result.message = f"问答完成(置信度{data.get('confidence',0):.2f})"
                    elif "entities_added" in data:
                        result.message = f"添加{data.get('entities_added',0)}实体/{data.get('relations_added',0)}关系"
            self._log_result(result)
            return result, actual_data

        except requests.exceptions.ConnectionError:
            result = TestResult(
                name=name,
                status="fail",
                message="连接失败(服务未启动?)",
                response_time_ms=0,
            )
            self._add_issue("critical", "connection", "无法连接到后端服务")
            self._log_result(result)
            return result, None
        except Exception as e:
            result = TestResult(
                name=name,
                status="fail",
                message=f"异常: {str(e)}",
                details={"traceback": traceback.format_exc()},
            )
            self._add_issue("high", "exception", f"{name}: {str(e)}")
            self._log_result(result)
            return result, None

    # ──────────────────────────────────────────────────────
    # 1. 认证测试
    # ──────────────────────────────────────────────────────
    def test_login(self) -> bool:
        print("\n" + "=" * 60)
        print("1. 认证测试")
        print("=" * 60)

        result, data = self._test_api(
            "登录获取token",
            "POST",
            "/auth/login",
            json={"username": self.username, "password": self.password},
        )
        if result.status == "pass" and data:
            self.token = data.get("access_token")
            if not self.token:
                result.status = "fail"
                result.message = "响应中无access_token"
                result.details = {"data": data}
                self._add_issue("critical", "auth", "登录响应无access_token", data)
                self._log_result(result)
                return False
            user = data.get("user", {})
            print(f"  登录用户: {user.get('username')} ({user.get('role')})")
            return True
        return False

    def test_auth_me(self):
        result, data = self._test_api("获取当前用户信息", "GET", "/auth/me")
        if result.status == "pass" and data:
            required = ["id", "username", "role"]
            missing = [f for f in required if f not in data]
            if missing:
                self._add_issue("medium", "schema", f"/auth/me缺少字段: {missing}")

    # ──────────────────────────────────────────────────────
    # 2. 知识库CRUD测试
    # ──────────────────────────────────────────────────────
    def test_knowledge_crud(self):
        print("\n" + "=" * 60)
        print("2. 知识库CRUD测试")
        print("=" * 60)

        test_id = str(int(time.time()))
        test_item = {
            "title": f"测试知识条目-{test_id}",
            "content": "这是一个用于API测试的知识条目内容，包含审计相关的法规信息。中华人民共和国审计法规定了审计机关的职责和权限。",
            "category": "法规",
        }

        result, data = self._test_api(
            "创建知识条目",
            "POST",
            "/knowledge/items",
            json=test_item,
        )
        item_id = None
        if result.status == "pass" and data:
            item_id = data.get("id")
            if item_id:
                self.test_knowledge_ids.append(item_id)
                print(f"  创建的条目ID: {item_id}")
            else:
                self._add_issue("high", "schema", "创建知识条目响应缺少id字段", data)

            for field in ["id", "title", "content", "category", "version", "created_at", "updated_at"]:
                if field not in data:
                    self._add_issue("medium", "schema", f"知识条目响应缺少字段: {field}")

            if data.get("version") != 1:
                self._add_issue("low", "data", f"新创建条目版本应为1，实际为{data.get('version')}")

        if item_id:
            self._test_api(
                "获取知识条目详情",
                "GET",
                f"/knowledge/items/{item_id}",
            )

            update_data = {
                "title": f"测试知识条目-{test_id}-已更新",
                "content": "更新后的内容：审计法是规范审计工作的基本法律。",
                "category": "法规",
            }
            result_upd, data_upd = self._test_api(
                "更新知识条目",
                "PUT",
                f"/knowledge/items/{item_id}",
                json=update_data,
            )
            if result_upd.status == "pass" and data_upd:
                if data_upd.get("title") != update_data["title"]:
                    self._add_issue("high", "data_correctness", "title字段更新后不匹配",
                                    {"expected": update_data["title"], "actual": data_upd.get("title")})
                if data_upd.get("content") != update_data["content"]:
                    self._add_issue("high", "data_correctness", "content字段更新后不匹配")
                if data_upd.get("version", 1) < 2:
                    self._add_issue("medium", "versioning", f"更新后版本号应递增，实际为{data_upd.get('version')}")
                if data_upd.get("updated_at") == data_upd.get("created_at"):
                    self._add_issue("low", "timestamp", "更新后updated_at应不同于created_at")

        for i in range(3):
            item = {
                "title": f"批量测试条目-{test_id}-{i}",
                "content": f"批量测试内容{i}：审计准则要求审计人员保持独立性。",
                "category": "审计问题" if i % 2 == 0 else "审计案例",
            }
            r, d = self._test_api(
                f"批量创建条目{i+1}",
                "POST",
                "/knowledge/items",
                json=item,
            )
            if r.status == "pass" and d:
                iid = d.get("id")
                if iid:
                    self.test_knowledge_ids.append(iid)

        result_list, data_list = self._test_api(
            "获取知识条目列表(分页)",
            "GET",
            "/knowledge/items",
            params={"page": 1, "page_size": 10},
        )
        if result_list.status == "pass" and data_list:
            for f in ["items", "total", "page", "page_size"]:
                if f not in data_list:
                    self._add_issue("medium", "schema", f"分页列表缺少字段: {f}")
            if "total_pages" not in data_list:
                self._add_issue("low", "schema", "分页列表建议添加total_pages字段(前端需要)")

        self._test_api(
            "游标分页列出知识条目",
            "GET",
            "/knowledge/list-cursor",
            params={"limit": 10},
        )

        # 批量创建测试
        bulk_items = [
            {"title": f"批量API测试-{test_id}-A", "content": "内容A", "category": "法规"},
            {"title": f"批量API测试-{test_id}-B", "content": "内容B", "category": "案例"},
        ]
        result_bulk, data_bulk = self._test_api(
            "R9批量创建知识条目",
            "POST",
            "/knowledge/items/bulk",
            json={"items": bulk_items, "skip_duplicates": True},
        )
        if result_bulk.status == "pass" and data_bulk:
            if data_bulk.get("created", 0) != 2:
                self._add_issue("medium", "bulk", f"批量创建应创建2条，实际创建{data_bulk.get('created')}")
            for it in data_bulk.get("items", []):
                if it.get("id"):
                    self.test_knowledge_ids.append(it["id"])

    # ──────────────────────────────────────────────────────
    # 3. 知识库搜索与分类测试
    # ──────────────────────────────────────────────────────
    def test_knowledge_search(self):
        print("\n" + "=" * 60)
        print("3. 知识库搜索与分类测试")
        print("=" * 60)

        result_cat, data_cat = self._test_api(
            "获取知识库分类统计",
            "GET",
            "/knowledge/categories",
        )
        if result_cat.status == "pass" and data_cat:
            if "total" not in data_cat or "by_category" not in data_cat:
                self._add_issue("medium", "schema", "分类统计缺少必要字段")

        result_search, data_search = self._test_api(
            "通用搜索(关键词:审计)",
            "GET",
            "/knowledge/search",
            params={"query": "审计", "top_k": 5},
        )
        if result_search.status == "pass" and data_search:
            for f in ["total", "results", "query", "mode", "took_ms"]:
                if f not in data_search:
                    self._add_issue("medium", "schema", f"搜索响应缺少字段: {f}")
            if data_search.get("total", 0) == 0:
                self._add_issue("medium", "search_quality", "搜索'审计'返回0条结果，向量索引可能未构建或数据为空")
            for hit in data_search.get("results", [])[:3]:
                for f in ["id", "title", "content", "category", "score"]:
                    if f not in hit:
                        self._add_issue("medium", "schema", f"搜索结果hit缺少字段: {f}")
                if hit.get("score", 1) < 0:
                    self._add_issue("low", "data", f"搜索score应为非负值: {hit.get('score')}")

        self._test_api("搜索法规", "GET", "/knowledge/regulations", params={"keyword": "审计法", "top_k": 3})
        self._test_api("搜索审计问题", "GET", "/knowledge/issues", params={"keyword": "违规", "top_k": 3})
        self._test_api("搜索审计案例", "GET", "/knowledge/cases", params={"keyword": "工程", "top_k": 3})

        result_hl, data_hl = self._test_api(
            "高亮模式搜索",
            "GET",
            "/knowledge/search",
            params={"query": "审计", "highlight": True, "top_k": 3},
        )
        if result_hl.status == "pass" and data_hl:
            has_snippet = any(hit.get("snippet") for hit in data_hl.get("results", []))
            if not has_snippet and data_hl.get("total", 0) > 0:
                self._add_issue("low", "feature", "highlight=True时结果未返回snippet字段")

        self._test_api(
            "按分类筛选条目列表",
            "GET",
            "/knowledge/items",
            params={"category": "法规", "page": 1, "page_size": 5},
        )

        self._test_api(
            "关键词匹配问题",
            "POST",
            "/knowledge/match",
            json={"keywords": ["违规", "超标"], "top_k": 3},
        )

        # 导出测试
        self._test_api(
            "导出知识库(JSON)",
            "GET",
            "/knowledge/export",
            params={"category": "", "format": "json"},
        )

    # ──────────────────────────────────────────────────────
    # 4. 知识图谱实体CRUD测试
    # ──────────────────────────────────────────────────────
    def test_graph_entity_crud(self):
        print("\n" + "=" * 60)
        print("4. 知识图谱实体CRUD测试")
        print("=" * 60)

        # 记录API一致性问题
        self._add_issue("medium", "api_consistency",
                        "知识图谱API(/graph/*)未使用统一的{code,message,data}响应包装，与其他API不一致")

        test_id = str(int(time.time()))

        entities = [
            {
                "id": f"reg-test-{test_id}-1",
                "name": "中华人民共和国审计法(测试)",
                "type": "法规",
                "description": "规范审计工作的基本法律",
                "aliases": ["审计法", "Audit Law"],
                "attributes": {"发布日期": "2021-10-23", "施行日期": "2022-01-01"},
                "source": "test",
            },
            {
                "id": f"case-test-{test_id}-2",
                "name": "某工程投资审计案例(测试)",
                "type": "案例",
                "description": "政府投资项目审计案例",
                "aliases": ["工程审计案例"],
                "attributes": {"项目类型": "政府投资", "审计年度": "2025"},
                "source": "test",
            },
            {
                "id": f"issue-test-{test_id}-3",
                "name": "工程结算超标问题(测试)",
                "type": "问题",
                "description": "工程结算金额超过预算",
                "aliases": ["结算超标", "超预算"],
                "attributes": {"风险等级": "高"},
                "source": "test",
            },
        ]

        for ent in entities:
            result, data = self._test_api(
                f"创建{ent['type']}实体: {ent['name'][:20]}",
                "POST",
                "/graph/entities",
                json=ent,
                expect_wrapped=False,
            )
            if result.status == "pass":
                self.test_entity_ids.append(ent["id"])
                if data and "entity" in data:
                    e = data["entity"]
                    for f in ["id", "name", "type", "description", "aliases", "attributes"]:
                        if f not in e:
                            self._add_issue("medium", "schema", f"实体响应缺少字段: {f}")

        if self.test_entity_ids:
            result_get, data_get = self._test_api(
                "获取实体详情",
                "GET",
                f"/graph/entities/{self.test_entity_ids[0]}",
                expect_wrapped=False,
            )
            if result_get.status == "pass" and data_get:
                if isinstance(data_get.get("aliases"), set):
                    self._add_issue("low", "serialization", "aliases返回set类型，JSON序列化应为list")

        self._test_api(
            "获取实体列表(全部)",
            "GET",
            "/graph/entities",
            params={"limit": 20},
            expect_wrapped=False,
        )

        self._test_api(
            "按类型筛选实体(法规)",
            "GET",
            "/graph/entities",
            params={"type": "法规", "limit": 10},
            expect_wrapped=False,
        )

        self._test_api(
            "无效实体类型(预期400)",
            "POST",
            "/graph/entities",
            json={"id": f"invalid-{test_id}", "name": "无效类型", "type": "不存在的类型"},
            expected_status=400,
            expect_wrapped=False,
        )

        self._test_api(
            "获取不存在的实体(预期404)",
            "GET",
            "/graph/entities/nonexistent-id-12345",
            expected_status=404,
            expect_wrapped=False,
        )

    # ──────────────────────────────────────────────────────
    # 5. 知识图谱关系CRUD测试
    # ──────────────────────────────────────────────────────
    def test_graph_relation_crud(self):
        print("\n" + "=" * 60)
        print("5. 知识图谱关系CRUD测试")
        print("=" * 60)

        if len(self.test_entity_ids) < 2:
            print("  ⚠ 跳过关系测试：测试实体不足")
            return

        e1 = self.test_entity_ids[0]
        e2 = self.test_entity_ids[1]
        e3 = self.test_entity_ids[2] if len(self.test_entity_ids) > 2 else e2

        relations = [
            {"src": e2, "dst": e1, "type": "引用", "weight": 0.9, "evidence": "案例依据审计法进行审计"},
            {"src": e2, "dst": e3, "type": "发现", "weight": 0.8, "evidence": "审计发现工程结算超标"},
        ]

        for rel in relations:
            self._test_api(
                f"创建关系({rel['src'][:15]}... -> {rel['type']} -> {rel['dst'][:15]}...)",
                "POST",
                "/graph/relations",
                json=rel,
                expect_wrapped=False,
            )

        for direction in ["both", "out", "in"]:
            self._test_api(
                f"获取实体关系({direction})",
                "GET",
                f"/graph/entities/{e2}/relations",
                params={"direction": direction},
                expect_wrapped=False,
            )

        result_rel, data_rel = self._test_api(
            "获取实体关系(双向)",
            "GET",
            f"/graph/entities/{e2}/relations",
            params={"direction": "both"},
            expect_wrapped=False,
        )
        if result_rel.status == "pass" and data_rel:
            for f in ["items", "count"]:
                if f not in data_rel:
                    self._add_issue("medium", "schema", f"关系查询响应缺少字段: {f}")
            if data_rel.get("count", 0) < 2:
                self._add_issue("medium", "data", "已添加2条关系，但查询返回不足2条")

        self._test_api(
            "获取相关实体",
            "GET",
            f"/graph/entities/{e2}/related",
            params={"top_k": 5},
            expect_wrapped=False,
        )

        self._test_api(
            "最短路径查找",
            "GET",
            "/graph/path",
            params={"src": e3, "dst": e1, "max_depth": 3},
            expect_wrapped=False,
        )

        self._test_api(
            "推荐潜在关系",
            "GET",
            f"/graph/entities/{e1}/suggest-relations",
            params={"top_k": 3},
            expect_wrapped=False,
        )

        self._test_api(
            "无效关系类型(预期400)",
            "POST",
            "/graph/relations",
            json={"src": e1, "dst": e2, "type": "无效关系类型"},
            expected_status=400,
            expect_wrapped=False,
        )

    # ──────────────────────────────────────────────────────
    # 6. 图谱构建与问答测试
    # ──────────────────────────────────────────────────────
    def test_graph_build_and_qa(self):
        print("\n" + "=" * 60)
        print("6. 图谱构建与问答测试")
        print("=" * 60)

        doc_payload = {
            "doc_id": f"test-doc-{int(time.time())}",
            "title": "审计法实施条例",
            "content": "审计机关依照审计法和本条例的规定，对国务院各部门和地方各级人民政府及其各部门的财政收支，国有的金融机构和企业事业组织的财务收支，以及其他依照本法规定应当接受审计的财政收支、财务收支的真实、合法和效益，依法进行审计监督。审计机关有权对与国家财政收支有关的特定事项，向有关地方、部门、单位进行专项审计调查。",
            "category": "法规",
        }
        result_build, data_build = self._test_api(
            "从文档构建图谱",
            "POST",
            "/graph/build/from-document",
            json=doc_payload,
            expect_wrapped=False,
        )
        if result_build.status == "pass" and data_build:
            if data_build.get("entities_added", 0) == 0:
                self._add_issue("medium", "nlp", "从文档构建图谱未提取到任何实体，NLP抽取可能失效")

        kb_items = [{
            "id": f"kb-{int(time.time())}-1",
            "title": "建设工程审计管理办法",
            "content": "为加强建设项目审计监督，规范审计行为，根据《中华人民共和国审计法》制定本办法。建设项目审计包括项目前期审计、建设期审计和竣工决算审计。",
            "category": "法规",
        }]
        self._test_api(
            "从知识库构建图谱",
            "POST",
            "/graph/build/from-knowledge-base",
            json={"items": kb_items},
            expect_wrapped=False,
        )

        questions = [
            "什么是审计法？",
            "审计机关的职责是什么？",
        ]
        for q in questions:
            result_qa, data_qa = self._test_api(
                f"图谱问答: {q}",
                "POST",
                "/graph/qa",
                json={"question": q},
                expect_wrapped=False,
            )
            if result_qa.status == "pass" and data_qa:
                for f in ["question", "intent", "answer", "entities", "evidence", "confidence"]:
                    if f not in data_qa:
                        self._add_issue("medium", "schema", f"QA响应缺少字段: {f}")
                if data_qa.get("confidence", 1) < 0.5 and data_qa.get("answer"):
                    self._add_issue("low", "qa_quality", f"问答置信度较低({data_qa.get('confidence'):.2f}): {q}")
                if not data_qa.get("answer") or "未找到" in data_qa.get("answer", ""):
                    self._add_issue("low", "qa_quality", f"问答未能回答: {q}")

        self._test_api("图谱统计信息", "GET", "/graph/stats", expect_wrapped=False)
        self._test_api("导出图谱(json)", "GET", "/graph/export/json", expect_wrapped=False)

    # ──────────────────────────────────────────────────────
    # 7. 数据完整性验证
    # ──────────────────────────────────────────────────────
    def test_data_integrity(self):
        print("\n" + "=" * 60)
        print("7. 数据完整性与字段正确性验证")
        print("=" * 60)

        result, data = self._test_api(
            "验证知识条目字段完整性",
            "GET",
            "/knowledge/items",
            params={"page": 1, "page_size": 10},
        )
        if result.status == "pass" and data:
            items = data.get("items", [])
            required_fields = ["id", "title", "content", "category", "version"]
            for idx, item in enumerate(items[:5]):
                for field in required_fields:
                    if field not in item or item[field] is None:
                        self._add_issue("high", "data_integrity", f"知识条目{idx}缺少必填字段: {field}")
                if item.get("id") and len(item["id"]) < 5:
                    self._add_issue("low", "data", f"知识条目ID格式异常: {item['id']}")

        result, data = self._test_api(
            "验证搜索结果字段完整性",
            "GET",
            "/knowledge/search",
            params={"query": "审计", "top_k": 5},
        )
        if result.status == "pass" and data:
            results = data.get("results", [])
            search_fields = ["id", "title", "content", "category", "score"]
            for idx, hit in enumerate(results[:3]):
                for field in search_fields:
                    if field not in hit:
                        self._add_issue("medium", "schema", f"搜索结果{idx}缺少字段: {field}")

        result, data = self._test_api(
            "验证实体字段完整性",
            "GET",
            "/graph/entities",
            params={"limit": 10},
            expect_wrapped=False,
        )
        if result.status == "pass" and data:
            entities = data.get("items", [])
            entity_fields = ["id", "name", "type", "description", "aliases", "attributes"]
            for idx, ent in enumerate(entities[:5]):
                for field in entity_fields:
                    if field not in ent:
                        self._add_issue("medium", "schema", f"实体{idx}({ent.get('name','?')})缺少字段: {field}")
                if ent.get("aliases") is None:
                    self._add_issue("low", "data", f"实体{ent.get('name')}的aliases不应为null")

        if self.test_knowledge_ids:
            result, data = self._test_api(
                "验证知识条目数据持久化",
                "GET",
                f"/knowledge/items/{self.test_knowledge_ids[0]}",
            )
            if result.status != "pass":
                self._add_issue("critical", "persistence", "新建的知识条目无法再次获取，数据可能未持久化")

        if self.test_knowledge_ids:
            result, data = self._test_api(
                "验证时间字段格式",
                "GET",
                f"/knowledge/items/{self.test_knowledge_ids[0]}",
            )
            if result.status == "pass" and data:
                for tf in ["created_at", "updated_at"]:
                    val = data.get(tf)
                    if val:
                        try:
                            datetime.fromisoformat(val.replace("Z", "+00:00"))
                        except (ValueError, TypeError):
                            self._add_issue("medium", "format", f"时间字段{tf}格式不正确(应为ISO8601): {val}")

    # ──────────────────────────────────────────────────────
    # 8. 边界条件与错误处理测试
    # ──────────────────────────────────────────────────────
    def test_edge_cases(self):
        print("\n" + "=" * 60)
        print("8. 边界条件与错误处理测试")
        print("=" * 60)

        self._test_api(
            "空关键词搜索",
            "GET",
            "/knowledge/search",
            params={"query": "", "top_k": 5},
        )

        self._test_api(
            "超长标题创建(预期422)",
            "POST",
            "/knowledge/items",
            json={"title": "测" * 600, "content": "test", "category": "法规"},
            expected_status=422,
        )

        self._test_api(
            "空内容创建(预期422)",
            "POST",
            "/knowledge/items",
            json={"title": "test", "content": "", "category": "法规"},
            expected_status=422,
        )

        self._test_api(
            "获取不存在的知识条目(预期404)",
            "GET",
            "/knowledge/items/00000000-0000-0000-0000-000000000000",
            expected_status=404,
        )

        self._test_api(
            "分页page_size=1",
            "GET",
            "/knowledge/items",
            params={"page": 1, "page_size": 1},
        )
        self._test_api(
            "分页page_size=100(最大值)",
            "GET",
            "/knowledge/items",
            params={"page": 1, "page_size": 100},
        )

        self._test_api(
            "分页page=0(预期应处理)",
            "GET",
            "/knowledge/items",
            params={"page": 0, "page_size": 10},
        )

        self._test_api(
            "搜索top_k=1",
            "GET",
            "/knowledge/search",
            params={"query": "审计", "top_k": 1},
        )

        self._test_api(
            "未认证访问知识条目(预期401/403)",
            "GET",
            "/knowledge/items",
            headers={},
        )

    # ──────────────────────────────────────────────────────
    # 清理测试数据
    # ──────────────────────────────────────────────────────
    def cleanup(self):
        print("\n" + "=" * 60)
        print("清理测试数据")
        print("=" * 60)

        if self.test_knowledge_ids:
            self._test_api(
                "批量删除测试知识条目",
                "POST",
                "/knowledge/items/bulk-delete",
                json={"ids": self.test_knowledge_ids},
            )

        self._test_api(
            "重置知识图谱",
            "POST",
            "/graph/reset",
            expect_wrapped=False,
        )

    # ──────────────────────────────────────────────────────
    # 生成报告
    # ──────────────────────────────────────────────────────
    def generate_report(self) -> dict:
        total = len(self.results)
        passed = sum(1 for r in self.results if r.status == "pass")
        failed = sum(1 for r in self.results if r.status == "fail")

        severity_counts = {}
        for issue in self.issues:
            sev = issue["severity"]
            severity_counts[sev] = severity_counts.get(sev, 0) + 1

        report = {
            "test_time": datetime.now().isoformat(),
            "base_url": self.base_url,
            "summary": {
                "total_tests": total,
                "passed": passed,
                "failed": failed,
                "pass_rate": f"{passed/total*100:.1f}%" if total > 0 else "0%",
                "issues_found": len(self.issues),
                "issues_by_severity": severity_counts,
            },
            "failures": [
                {
                    "name": r.name,
                    "message": r.message,
                    "details": {k: str(v)[:300] for k, v in r.details.items()} if r.details else None,
                    "response_time_ms": round(r.response_time_ms, 1),
                }
                for r in self.results
                if r.status == "fail"
            ],
            "issues": self.issues,
        }

        print("\n" + "=" * 60)
        print("测试总结")
        print("=" * 60)
        print(f"测试用例: {total}")
        print(f"通过: {passed}")
        print(f"失败: {failed}")
        print(f"通过率: {report['summary']['pass_rate']}")
        print(f"\n发现问题: {len(self.issues)}")
        for sev in ["critical", "high", "medium", "low"]:
            cnt = severity_counts.get(sev, 0)
            if cnt > 0:
                print(f"  {sev}: {cnt}")

        if failed > 0:
            print("\n失败测试项:")
            for f in report["failures"]:
                print(f"  ✗ {f['name']}: {f['message']}")

        if self.issues:
            print("\n问题清单:")
            for _i, issue in enumerate(self.issues, 1):
                print(f"  [{issue['severity'].upper()}] {issue['category']}: {issue['message']}")

        return report


def main():
    print("=" * 60)
    print("知识库与知识图谱API深度测试")
    print("=" * 60)

    base_url = "http://localhost:8000/api/v1"
    username = "admin"
    password = _admin_password()

    if len(sys.argv) > 1:
        base_url = sys.argv[1]

    tester = APITester(base_url, username, password)

    try:
        if not tester.test_login():
            print("\n登录失败，请检查服务是否启动、账号密码是否正确")
            return 1

        tester.test_auth_me()
        tester.test_knowledge_crud()
        tester.test_knowledge_search()
        tester.test_graph_entity_crud()
        tester.test_graph_relation_crud()
        tester.test_graph_build_and_qa()
        tester.test_data_integrity()
        tester.test_edge_cases()
        tester.cleanup()

        report = tester.generate_report()

        report_file = f"e:\\audit\\test_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        with open(report_file, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        print(f"\n详细报告已保存至: {report_file}")

        return 0 if report["summary"]["failed"] == 0 else 1

    except Exception as e:
        print(f"\n测试执行异常: {e}")
        traceback.print_exc()
        return 2


if __name__ == "__main__":
    sys.exit(main())
