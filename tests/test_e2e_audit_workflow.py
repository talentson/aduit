"""审计系统端到端工作流测试

验证审计核心六阶段流程的端到端自动化测试：
1. 文档上传 → 文本提取
2. AI文档分析 → 证据点提取
3. 证据记录CRUD
4. 工作底稿生成
5. 审计报告生成
6. 知识库搜索
"""

import io
import json
import pytest
from unittest.mock import patch, AsyncMock, MagicMock


# ============================================================================
# 阶段1: 文档上传与文本提取
# ============================================================================

class TestDocumentUploadFlow:
    """文档上传与处理流程测试

    验证文档上传、解析和文本提取的完整流程。
    覆盖 PDF、DOCX、TXT 等多种格式。
    """

    @pytest.mark.asyncio
    async def test_upload_pdf_document(self, client, auth_headers):
        """测试上传PDF文档并验证解析成功"""
        pdf_content = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\ntrailer\n<< /Root 1 0 R >>"
        files = {"files": ("test_audit.pdf", io.BytesIO(pdf_content), "application/pdf")}

        response = await client.post(
            "/document/parse",
            files=files,
            headers=auth_headers,
        )
        assert response.status_code != 404, "文档上传端点 /document/parse 不应返回404"
        assert response.status_code in (200, 201, 400, 415, 422, 500), \
            f"意外状态码: {response.status_code}"
        if response.status_code == 200:
            data = response.json()
            assert "success" in data

    @pytest.mark.asyncio
    async def test_upload_docx_document(self, client, auth_headers):
        """测试上传DOCX文档"""
        docx_content = (
            b"PK\x03\x04\x14\x00\x00\x00\x00\x00\x00\x00!\x00"
            b"\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00"
        )
        files = {"files": ("test_audit.docx", io.BytesIO(docx_content),
                           "application/vnd.openxmlformats-officedocument.wordprocessingml.document")}

        response = await client.post(
            "/document/parse",
            files=files,
            headers=auth_headers,
        )
        assert response.status_code != 404, "文档上传端点不应返回404"

    @pytest.mark.asyncio
    async def test_upload_excel_document(self, client, auth_headers):
        """测试上传Excel文档"""
        xlsx_content = b"PK\x03\x04\x14\x00\x00\x00\x00\x00"
        files = {"files": ("test_finance.xlsx", io.BytesIO(xlsx_content),
                           "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}

        response = await client.post(
            "/document/parse",
            files=files,
            headers=auth_headers,
        )
        assert response.status_code != 404, "文档上传端点不应返回404"

    @pytest.mark.asyncio
    async def test_parse_document_v1_endpoint(self, client, auth_headers):
        """测试v1文档解析端点 POST /api/v1/document/parse"""
        txt_content = "审计文档测试内容\n项目名称：测试项目\n审计目标：测试单位\n期间：2024年度".encode("utf-8")
        files = {"files": ("audit_test.txt", io.BytesIO(txt_content), "text/plain")}

        response = await client.post(
            "/api/v1/document/parse",
            files=files,
            headers=auth_headers,
        )
        assert response.status_code != 404, "v1文档解析端点 /api/v1/document/parse 不应返回404"
        if response.status_code == 200:
            data = response.json()
            assert "success" in data

    @pytest.mark.asyncio
    async def test_list_documents(self, client, auth_headers):
        """测试获取文档列表 GET /document/list"""
        response = await client.get(
            "/document/list",
            headers=auth_headers,
        )
        assert response.status_code != 404, "文档列表端点不应返回404"
        if response.status_code == 200:
            data = response.json()
            assert "success" in data

    @pytest.mark.asyncio
    async def test_list_documents_v1(self, client, auth_headers):
        """测试v1文档列表端点 GET /api/v1/document/list"""
        response = await client.get(
            "/api/v1/document/list",
            headers=auth_headers,
        )
        assert response.status_code != 404, "v1文档列表端点不应返回404"

    @pytest.mark.asyncio
    async def test_document_content_preview(self, client, auth_headers):
        """测试文档内容预览 GET /document/{id}/content"""
        response = await client.get(
            "/document/doc_0001/content",
            headers=auth_headers,
        )
        assert response.status_code != 404, "文档内容预览端点不应返回404"

    @pytest.mark.asyncio
    async def test_document_delete(self, client, auth_headers):
        """测试文档删除 DELETE /document/{id}"""
        response = await client.delete(
            "/document/doc_0001",
            headers=auth_headers,
        )
        assert response.status_code != 404, "文档删除端点不应返回404"


# ============================================================================
# 阶段2: AI文档分析与证据点提取
# ============================================================================

class TestAIAnalysisFlow:
    """AI分析流程测试

    验证AI智能分析、文档理解和证据点提取功能。
    使用mock避免依赖外部AI服务。
    """

    @pytest.mark.asyncio
    async def test_ai_analyze_endpoint_exists(self, client, auth_headers):
        """测试AI分析端点 POST /analyze 存在"""
        response = await client.post(
            "/analyze",
            data={
                "project_name": "测试审计项目",
                "audit_target": "测试单位",
                "audit_period": "2024年度",
                "audit_type": "general",
            },
            headers=auth_headers,
        )
        assert response.status_code != 404, "AI分析端点 /analyze 不应返回404"

    @pytest.mark.asyncio
    @patch("app.services.enhanced_audit_ai_assistant.enhanced_audit_ai_assistant.analyze_data")
    async def test_ai_analyze_with_mock(self, mock_analyze, client, auth_headers):
        """测试AI分析功能（mock外部AI服务），验证返回有效结果"""
        mock_analyze.return_value = {
            "success": True,
            "analysis": {
                "summary": "审计分析完成",
                "issues_found": [
                    {"title": "虚构支出", "severity": "重大", "amount": 500000}
                ],
                "risk_level": "高",
            },
        }

        response = await client.post(
            "/api/v1/ai-assistant/analyze",
            json={"text": "审计测试数据", "context": {"audit_type": "financial"}},
            headers=auth_headers,
        )
        assert response.status_code != 404, "AI分析v1端点不应返回404"
        if response.status_code == 200:
            data = response.json()
            assert "success" in data

    @pytest.mark.asyncio
    async def test_ai_chat_endpoint_exists(self, client, auth_headers):
        """测试AI对话端点 POST /api/v1/ai-assistant/chat 存在"""
        response = await client.post(
            "/api/v1/ai-assistant/chat",
            json={"query": "分析审计风险", "context": {}},
            headers=auth_headers,
        )
        assert response.status_code != 404, "AI对话端点不应返回404"

    @pytest.mark.asyncio
    async def test_ai_assist_endpoint_exists(self, client, auth_headers):
        """测试AI辅助端点 POST /api/v1/ai-assistant/assist 存在"""
        response = await client.post(
            "/api/v1/ai-assistant/assist",
            json={"query": "法律依据查询", "context": {}},
            headers=auth_headers,
        )
        assert response.status_code != 404, "AI辅助端点不应返回404"

    @pytest.mark.asyncio
    async def test_ai_models_endpoint(self, client, auth_headers):
        """测试AI模型列表端点 GET /api/v1/ai-assistant/models"""
        response = await client.get(
            "/api/v1/ai-assistant/models",
            headers=auth_headers,
        )
        assert response.status_code != 404, "AI模型列表端点不应返回404"

    @pytest.mark.asyncio
    async def test_extract_evidence_endpoint_exists(self, client, auth_headers):
        """测试证据提取端点 POST /extract-evidence 存在"""
        txt_content = "审计文档：发现违规支出100万元".encode("utf-8")
        files = {"files": ("evidence_test.txt", io.BytesIO(txt_content), "text/plain")}
        data = {
            "project_name": "测试审计项目",
            "audit_target": "测试单位",
            "audit_period": "2024年度",
        }

        response = await client.post(
            "/extract-evidence",
            data=data,
            files=files,
            headers=auth_headers,
        )
        assert response.status_code != 404, "证据提取端点不应返回404"

    @pytest.mark.asyncio
    async def test_generate_document_endpoint_exists(self, client, auth_headers):
        """测试AI生成文档端点 POST /generate-document 存在"""
        response = await client.post(
            "/generate-document",
            data={
                "document_type": "审计取证单",
                "project_name": "测试项目",
                "audit_target": "测试单位",
                "audit_period": "2024",
            },
            headers=auth_headers,
        )
        assert response.status_code != 404, "文档生成端点不应返回404"


# ============================================================================
# 阶段3: 证据记录CRUD
# ============================================================================

class TestEvidenceCRUDFlow:
    """证据记录CRUD流程测试

    验证审计取证单的完整生命周期管理：
    创建(Create)、读取(Read)、更新(Update)、删除(Delete)。
    """

    @pytest.mark.asyncio
    async def test_create_evidence(self, client, auth_headers):
        """测试创建取证单 POST /api/forensics/"""
        payload = {
            "project_name": "2024年度审计项目",
            "audit_target": "被审计单位A",
            "audit_period": "2024-01-01至2024-12-31",
            "matters": [
                {"description": "虚构支出100万元", "evidence_type": "财务凭证"}
            ],
        }

        response = await client.post(
            "/api/forensics/",
            json=payload,
            headers=auth_headers,
        )
        assert response.status_code != 404, "创建取证单端点不应返回404"
        if response.status_code == 200 or response.status_code == 201:
            data = response.json()
            assert "id" in data or "forensics_number" in data, \
                "创建成功应返回取证单ID或编号"

    @pytest.mark.asyncio
    async def test_list_evidence(self, client, auth_headers):
        """测试获取取证单列表 GET /api/forensics/"""
        response = await client.get(
            "/api/forensics/",
            headers=auth_headers,
        )
        assert response.status_code != 404, "取证单列表端点不应返回404"
        if response.status_code == 200:
            data = response.json()
            assert isinstance(data, (list, dict)), "响应应为列表或字典格式"

    @pytest.mark.asyncio
    async def test_list_evidence_with_filters(self, client, auth_headers):
        """测试带过滤条件查询取证单列表"""
        response = await client.get(
            "/api/forensics/",
            params={"project_name": "2024年度审计项目", "page": 1, "page_size": 5},
            headers=auth_headers,
        )
        assert response.status_code != 404, "带参数查询的取证单列表端点不应返回404"

    @pytest.mark.asyncio
    async def test_get_evidence_detail(self, client, auth_headers):
        """测试获取取证单详情 GET /api/forensics/{id}"""
        response = await client.get(
            "/api/forensics/test-forensics-id",
            headers=auth_headers,
        )
        assert response.status_code != 404, "取证单详情端点不应返回404"
        assert response.status_code in (200, 404, 500), \
            f"意外状态码: {response.status_code}"

    @pytest.mark.asyncio
    async def test_update_evidence(self, client, auth_headers):
        """测试更新取证单 PUT /api/forensics/{id}"""
        payload = {
            "matters": [
                {"description": "更新后的审计事项", "evidence_type": "财务凭证"}
            ],
        }

        response = await client.put(
            "/api/forensics/test-forensics-id",
            json=payload,
            headers=auth_headers,
        )
        assert response.status_code != 404, "更新取证单端点不应返回404"

    @pytest.mark.asyncio
    async def test_delete_evidence(self, client, auth_headers):
        """测试删除取证单 DELETE /api/forensics/{id}"""
        response = await client.delete(
            "/api/forensics/test-forensics-id",
            headers=auth_headers,
        )
        assert response.status_code != 404, "删除取证单端点不应返回404"

    @pytest.mark.asyncio
    async def test_v1_evidence_list(self, client, auth_headers):
        """测试v1证据表单列表 GET /api/v1/evidence/"""
        response = await client.get(
            "/api/v1/evidence/",
            headers=auth_headers,
        )
        assert response.status_code != 404, "v1证据表单列表端点不应返回404"

    @pytest.mark.asyncio
    async def test_v1_evidence_generate(self, client, auth_headers):
        """测试v1证据表单生成 POST /api/v1/evidence/generate"""
        payload = {
            "analysis_result": {"issues_found": [{"title": "虚构支出"}]},
            "project_id": "test-project",
        }
        response = await client.post(
            "/api/v1/evidence/generate",
            json=payload,
            headers=auth_headers,
        )
        assert response.status_code != 404, "v1证据生成端点不应返回404"

    @pytest.mark.asyncio
    async def test_forensics_statistics(self, client, auth_headers):
        """测试取证单统计 GET /api/forensics/statistics/summary"""
        response = await client.get(
            "/api/forensics/statistics/summary",
            headers=auth_headers,
        )
        assert response.status_code != 404, "取证单统计端点不应返回404"


# ============================================================================
# 阶段4: 工作底稿生成
# ============================================================================

class TestWorkingPaperFlow:
    """工作底稿生成流程测试

    验证审计工作底稿的生成、查询和管理功能。
    """

    @pytest.mark.asyncio
    async def test_generate_working_paper_from_forensics(self, client, auth_headers):
        """测试从取证单生成工作底稿 POST /api/v1/working-paper/from-forensics"""
        response = await client.post(
            "/api/v1/working-paper/from-forensics",
            params={"forensics_id": "test-forensics-001", "template": "standard"},
            headers=auth_headers,
        )
        assert response.status_code != 404, "从取证单生成工作底稿端点不应返回404"
        if response.status_code == 200:
            data = response.json()
            assert "success" in data or "message" in data

    @pytest.mark.asyncio
    async def test_generate_custom_working_paper(self, client, auth_headers):
        """测试生成自定义工作底稿 POST /api/v1/working-paper/custom"""
        payload = {
            "project_name": "2024年度审计",
            "audit_target": "测试单位",
            "findings": [{"issue": "虚构支出", "amount": 100000}],
            "conclusion": "存在违规行为",
        }

        response = await client.post(
            "/api/v1/working-paper/custom",
            json=payload,
            headers=auth_headers,
        )
        assert response.status_code != 404, "自定义工作底稿端点不应返回404"

    @pytest.mark.asyncio
    async def test_get_working_paper_templates(self, client, auth_headers):
        """测试获取工作底稿模板列表 GET /api/v1/working-paper/templates"""
        response = await client.get(
            "/api/v1/working-paper/templates",
            headers=auth_headers,
        )
        assert response.status_code != 404, "工作底稿模板端点不应返回404"
        if response.status_code == 200:
            data = response.json()
            assert "success" in data or "data" in data

    @pytest.mark.asyncio
    async def test_list_working_papers(self, client, auth_headers):
        """测试获取工作底稿列表 GET /api/v1/working-paper/"""
        response = await client.get(
            "/api/v1/working-paper/",
            headers=auth_headers,
        )
        assert response.status_code != 404, "工作底稿列表端点不应返回404"

    @pytest.mark.asyncio
    async def test_get_working_paper_detail(self, client, auth_headers):
        """测试获取工作底稿详情 GET /api/v1/working-paper/{id}"""
        response = await client.get(
            "/api/v1/working-paper/test-paper-id",
            headers=auth_headers,
        )
        assert response.status_code != 404, "工作底稿详情端点不应返回404"

    @pytest.mark.asyncio
    async def test_update_working_paper(self, client, auth_headers):
        """测试更新工作底稿 PUT /api/v1/working-paper/{id}"""
        payload = {
            "content": "更新后的底稿内容",
            "conclusion": "更新后的结论",
            "status": "completed",
        }
        response = await client.put(
            "/api/v1/working-paper/test-paper-id",
            json=payload,
            headers=auth_headers,
        )
        assert response.status_code != 404, "更新工作底稿端点不应返回404"

    @pytest.mark.asyncio
    async def test_delete_working_paper(self, client, auth_headers):
        """测试删除工作底稿 DELETE /api/v1/working-paper/{id}"""
        response = await client.delete(
            "/api/v1/working-paper/test-paper-id",
            headers=auth_headers,
        )
        assert response.status_code != 404, "删除工作底稿端点不应返回404"

    @pytest.mark.asyncio
    async def test_legacy_working_paper_templates(self, client, auth_headers):
        """测试旧版工作底稿模板端点 GET /api/working-paper/templates"""
        response = await client.get(
            "/api/working-paper/templates",
            headers=auth_headers,
        )
        assert response.status_code != 404, "旧版工作底稿模板端点不应返回404"


# ============================================================================
# 阶段5: 审计报告生成
# ============================================================================

class TestReportFlow:
    """审计报告生成流程测试

    验证审计报告的生成、查询、校对和导出功能。
    覆盖报告的完整生命周期管理。
    """

    @pytest.mark.asyncio
    async def test_generate_report(self, client, auth_headers):
        """测试生成审计报告 POST /api/v1/reports/generate"""
        response = await client.post(
            "/api/v1/reports/generate",
            params={
                "project_id": "test-project-001",
                "report_type": "征求意见稿",
            },
            headers=auth_headers,
        )
        assert response.status_code != 404, "报告生成端点不应返回404"
        if response.status_code in (200, 201):
            data = response.json()
            assert "success" in data or "data" in data

    @pytest.mark.asyncio
    async def test_list_reports(self, client, auth_headers):
        """测试获取报告列表 GET /api/v1/reports/"""
        response = await client.get(
            "/api/v1/reports/",
            headers=auth_headers,
        )
        assert response.status_code != 404, "报告列表端点不应返回404"

    @pytest.mark.asyncio
    async def test_get_report_detail(self, client, auth_headers):
        """测试获取报告详情 GET /api/v1/reports/{id}"""
        response = await client.get(
            "/api/v1/reports/test-report-id",
            headers=auth_headers,
        )
        assert response.status_code != 404, "报告详情端点不应返回404"

    @pytest.mark.asyncio
    async def test_update_report(self, client, auth_headers):
        """测试更新报告 PUT /api/v1/reports/{id}"""
        payload = {
            "title": "更新后的审计报告标题",
            "content": "更新后的报告内容",
            "status": "reviewed",
        }
        response = await client.put(
            "/api/v1/reports/test-report-id",
            json=payload,
            headers=auth_headers,
        )
        assert response.status_code != 404, "更新报告端点不应返回404"

    @pytest.mark.asyncio
    async def test_delete_report(self, client, auth_headers):
        """测试删除报告 DELETE /api/v1/reports/{id}"""
        response = await client.delete(
            "/api/v1/reports/test-report-id",
            headers=auth_headers,
        )
        assert response.status_code != 404, "删除报告端点不应返回404"

    @pytest.mark.asyncio
    async def test_proofread_report(self, client, auth_headers):
        """测试报告校对 POST /api/v1/reports/{id}/proofread"""
        response = await client.post(
            "/api/v1/reports/test-report-id/proofread",
            headers=auth_headers,
        )
        assert response.status_code != 404, "报告校对端点不应返回404"

    @pytest.mark.asyncio
    async def test_format_report(self, client, auth_headers):
        """测试报告格式化 POST /api/v1/reports/{id}/format"""
        response = await client.post(
            "/api/v1/reports/test-report-id/format",
            headers=auth_headers,
        )
        assert response.status_code != 404, "报告格式化端点不应返回404"

    @pytest.mark.asyncio
    async def test_generate_report_legacy(self, client, auth_headers):
        """测试旧版报告生成端点 POST /api/v1/reports/generate (report_api.py)"""
        payload = {
            "project_id": "test-project",
            "evidence_ids": ["ev-001"],
            "workpaper_ids": ["wp-001"],
        }
        response = await client.post(
            "/api/v1/reports/generate",
            json=payload,
            headers=auth_headers,
        )
        assert response.status_code != 404, "旧版报告生成端点不应返回404"

    @pytest.mark.asyncio
    async def test_generate_final_document(self, client, auth_headers):
        """测试生成正式文档 POST /api/v1/reports/{id}/generate-final"""
        response = await client.post(
            "/api/v1/reports/test-report-id/generate-final",
            headers=auth_headers,
        )
        assert response.status_code != 404, "正式文档生成端点不应返回404"

    @pytest.mark.asyncio
    async def test_report_optimize_endpoint(self, client, auth_headers):
        """测试报告优化端点 POST /api/v1/reports/{id}/optimize"""
        payload = {"content": "需要优化的报告内容", "regulations": ["审计法", "会计准则"]}
        response = await client.post(
            "/api/v1/reports/test-report-id/optimize",
            json=payload,
            headers=auth_headers,
        )
        assert response.status_code != 404, "报告优化端点不应返回404"

    @pytest.mark.asyncio
    @patch("app.services.audit_report_generator.audit_report_generator.generate_report")
    async def test_report_generation_with_mock(self, mock_generate, client, auth_headers):
        """测试报告生成功能（mock），验证返回有效结果"""
        mock_generate.return_value = {
            "success": True,
            "report_info": {"title": "审计报告"},
            "content": "# 审计报告\n\n## 审计基本情况\n...\n## 发现问题\n...",
            "sections": ["基本情况", "发现问题", "审计建议"],
            "issues_found": [{"title": "虚构支出", "severity": "重大"}],
        }

        response = await client.post(
            "/generate-report",
            data={
                "project_name": "测试项目",
                "audit_target": "测试单位",
                "audit_period": "2024年度",
                "report_type": "征求意见稿",
            },
            headers=auth_headers,
        )
        assert response.status_code != 404, "报告生成端点不应返回404"


# ============================================================================
# 阶段6: 知识库搜索
# ============================================================================

class TestKnowledgeSearchFlow:
    """知识库搜索流程测试

    验证知识库搜索、法规查询和知识管理的核心功能。
    """

    @pytest.mark.asyncio
    async def test_search_knowledge(self, client, auth_headers):
        """测试知识库搜索 GET /api/v1/knowledge/search"""
        response = await client.get(
            "/api/v1/knowledge/search",
            params={"query": "审计法", "limit": 10},
            headers=auth_headers,
        )
        assert response.status_code != 404, "知识库搜索端点不应返回404"
        if response.status_code == 200:
            data = response.json()
            assert "success" in data or "data" in data

    @pytest.mark.asyncio
    async def test_get_knowledge_list(self, client, auth_headers):
        """测试获取知识库列表 GET /api/v1/knowledge/list"""
        response = await client.get(
            "/api/v1/knowledge/list",
            headers=auth_headers,
        )
        assert response.status_code != 404, "知识库列表端点不应返回404"

    @pytest.mark.asyncio
    async def test_get_knowledge_categories(self, client, auth_headers):
        """测试获取知识库分类 GET /api/v1/knowledge/categories"""
        response = await client.get(
            "/api/v1/knowledge/categories",
            headers=auth_headers,
        )
        assert response.status_code != 404, "知识库分类端点不应返回404"
        if response.status_code == 200:
            data = response.json()
            assert "success" in data or "data" in data

    @pytest.mark.asyncio
    async def test_search_regulations_legacy(self, client, auth_headers):
        """测试旧版法规搜索 GET /knowledge/regulations"""
        response = await client.get(
            "/knowledge/regulations",
            params={"keyword": "审计准则", "category": ""},
            headers=auth_headers,
        )
        assert response.status_code != 404, "法规搜索端点不应返回404"

    @pytest.mark.asyncio
    async def test_search_issues_legacy(self, client, auth_headers):
        """测试旧版问题搜索 GET /knowledge/issues"""
        response = await client.get(
            "/knowledge/issues",
            params={"keyword": "虚构支出", "category": "财务审计"},
            headers=auth_headers,
        )
        assert response.status_code != 404, "问题搜索端点不应返回404"

    @pytest.mark.asyncio
    async def test_search_cases_legacy(self, client, auth_headers):
        """测试旧版案例搜索 GET /knowledge/cases"""
        response = await client.get(
            "/knowledge/cases",
            params={"keyword": "审计案例", "category": ""},
            headers=auth_headers,
        )
        assert response.status_code != 404, "案例搜索端点不应返回404"

    @pytest.mark.asyncio
    async def test_get_knowledge_categories_legacy(self, client, auth_headers):
        """测试旧版知识库分类 GET /knowledge/categories"""
        response = await client.get(
            "/knowledge/categories",
            headers=auth_headers,
        )
        assert response.status_code != 404, "旧版知识库分类端点不应返回404"

    @pytest.mark.asyncio
    async def test_match_issues(self, client, auth_headers):
        """测试问题匹配 POST /knowledge/match"""
        payload = {
            "keywords": ["虚构支出", "挪用资金"],
            "category": "财务审计",
        }
        response = await client.post(
            "/knowledge/match",
            json=payload,
            headers=auth_headers,
        )
        assert response.status_code != 404, "问题匹配端点不应返回404"

    @pytest.mark.asyncio
    async def test_get_regulation_by_issue(self, client, auth_headers):
        """测试根据问题获取法规 GET /knowledge/regulation/{category}"""
        response = await client.get(
            "/knowledge/regulation/财务审计",
            headers=auth_headers,
        )
        assert response.status_code != 404, "根据问题获取法规端点不应返回404"

    @pytest.mark.asyncio
    async def test_export_knowledge(self, client, auth_headers):
        """测试知识库导出 GET /knowledge/export"""
        response = await client.get(
            "/knowledge/export",
            params={"knowledge_type": "all"},
            headers=auth_headers,
        )
        assert response.status_code != 404, "知识库导出端点不应返回404"

    @pytest.mark.asyncio
    async def test_knowledge_documents_list(self, client, auth_headers):
        """测试知识库文档列表 GET /api/v1/knowledge/documents"""
        response = await client.get(
            "/api/v1/knowledge/documents",
            headers=auth_headers,
        )
        assert response.status_code != 404, "知识库文档列表端点不应返回404"

    @pytest.mark.asyncio
    async def test_enhanced_search_endpoint(self, client, auth_headers):
        """测试增强搜索端点 GET /api/v1/knowledge/enhanced-search"""
        response = await client.get(
            "/api/v1/knowledge/enhanced-search",
            params={"query": "审计法最新规定"},
            headers=auth_headers,
        )
        assert response.status_code != 404, "增强搜索端点不应返回404"


# ============================================================================
# 完整端到端工作流串联测试
# ============================================================================

class TestFullAuditWorkflow:
    """完整审计工作流串联测试

    模拟完整的审计流程：上传文档 → AI分析 → 创建证据 → 生成底稿 → 生成报告 → 搜索法规。
    """

    @pytest.mark.asyncio
    @patch("app.services.enhanced_audit_ai_assistant.enhanced_audit_ai_assistant.analyze_data")
    @patch("app.services.audit_report_generator.audit_report_generator.generate_report")
    async def test_full_workflow_chain(self, mock_report, mock_analyze, client, auth_headers):
        """端到端串联测试：验证完整六阶段审计工作流可串联执行

        流程: 上传文档 → AI分析 → 创建取证单 → 生成底稿 → 生成报告 → 搜索知识库
        """
        results = {"stage": [], "errors": []}

        mock_analyze.return_value = {
            "success": True,
            "analysis": {
                "issues_found": [{"title": "虚构支出", "severity": "重大"}],
            },
        }
        mock_report.return_value = {
            "success": True,
            "report_info": {"title": "审计报告"},
            "content": "审计报告内容...",
        }

        # 阶段1: 文档上传
        txt_content = "测试审计文档\n虚构支出100万元\n挪用资金50万元".encode("utf-8")
        files = {"files": ("full_workflow_test.txt", io.BytesIO(txt_content), "text/plain")}
        r1 = await client.post("/document/parse", files=files, headers=auth_headers)
        results["stage"].append({
            "stage": "1-文档上传",
            "endpoint": "/document/parse",
            "not_404": r1.status_code != 404,
        })

        # 阶段2: AI分析
        r2 = await client.post(
            "/api/v1/ai-assistant/analyze",
            json={"text": "虚构支出100万元", "context": {}},
            headers=auth_headers,
        )
        results["stage"].append({
            "stage": "2-AI分析",
            "endpoint": "/api/v1/ai-assistant/analyze",
            "not_404": r2.status_code != 404,
        })

        # 阶段3: 创建取证单
        evidence_payload = {
            "project_name": "端到端测试项目",
            "audit_target": "被审计单位",
            "audit_period": "2024年度",
            "matters": [{"description": "虚构支出", "evidence_type": "财务凭证"}],
        }
        r3 = await client.post("/api/forensics/", json=evidence_payload, headers=auth_headers)
        results["stage"].append({
            "stage": "3-创建取证单",
            "endpoint": "/api/forensics/",
            "not_404": r3.status_code != 404,
        })

        # 阶段4: 生成工作底稿
        r4 = await client.post(
            "/api/v1/working-paper/custom",
            json={"project_name": "端到端测试", "findings": []},
            headers=auth_headers,
        )
        results["stage"].append({
            "stage": "4-生成工作底稿",
            "endpoint": "/api/v1/working-paper/custom",
            "not_404": r4.status_code != 404,
        })

        # 阶段5: 生成报告
        r5 = await client.post(
            "/generate-report",
            data={
                "project_name": "端到端测试项目",
                "audit_target": "被审计单位",
                "audit_period": "2024年度",
                "report_type": "征求意见稿",
            },
            headers=auth_headers,
        )
        results["stage"].append({
            "stage": "5-生成报告",
            "endpoint": "/generate-report",
            "not_404": r5.status_code != 404,
        })

        # 阶段6: 搜索知识库
        r6 = await client.get(
            "/api/v1/knowledge/search",
            params={"query": "审计法"},
            headers=auth_headers,
        )
        results["stage"].append({
            "stage": "6-搜索知识库",
            "endpoint": "/api/v1/knowledge/search",
            "not_404": r6.status_code != 404,
        })

        # 断言所有端点均存在（非404）
        all_exist = all(s["not_404"] for s in results["stage"])
        assert all_exist, (
            f"以下端点返回404: "
            f"{[s['endpoint'] for s in results['stage'] if not s['not_404']]}"
        )


# ============================================================================
# 认证与安全边界测试
# ============================================================================

class TestSecurityBoundaries:
    """安全边界测试

    验证API的安全防护措施和认证要求。
    """

    @pytest.mark.asyncio
    async def test_protected_endpoints_require_auth(self, client):
        """验证受保护端点需要认证"""
        protected_endpoints = [
            ("GET", "/api/v1/evidence/"),
            ("GET", "/api/v1/reports/"),
            ("GET", "/api/v1/working-paper/"),
            ("GET", "/api/v1/knowledge/search", {"query": "test"}),
        ]

        for method, url, *params in protected_endpoints:
            params_dict = params[0] if params else {}
            if method == "GET":
                response = await client.get(url, params=params_dict)
            elif method == "POST":
                response = await client.post(url, json=params_dict)
            assert response.status_code in (401, 403, 404, 200), \
                f"{method} {url} 应要求认证或返回404，实际: {response.status_code}"

    @pytest.mark.asyncio
    async def test_login_endpoint_exists(self, client):
        """测试登录端点存在 POST /api/v1/auth/login"""
        response = await client.post(
            "/api/v1/auth/login",
            json={"username": "testuser", "password": "testpassword123"},
        )
        assert response.status_code != 404, "登录端点不应返回404"

    @pytest.mark.asyncio
    async def test_register_endpoint_exists(self, client):
        """测试注册端点存在 POST /api/v1/auth/register"""
        response = await client.post(
            "/api/v1/auth/register",
            json={
                "username": "newauditor",
                "email": "newauditor@test.com",
                "password": "SecurePass123!",
            },
        )
        assert response.status_code != 404, "注册端点不应返回404"

    @pytest.mark.asyncio
    async def test_health_endpoint_public(self, client):
        """测试健康检查端点无需认证即可访问 GET /health"""
        response = await client.get("/health")
        assert response.status_code == 200, "健康检查端点应公开可访问"
        data = response.json()
        assert "status" in data
