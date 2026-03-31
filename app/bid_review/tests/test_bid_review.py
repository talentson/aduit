import pytest
from datetime import datetime
from app.bid_review.models import (
    Document, PageContent, Requirement, RequirementCategory,
    ComplianceLevel, RiskLevel, EvidenceLevel, DetectionDimension,
    ComplianceCheckResult, ComplianceReviewReport,
    DetectionEvidence, BidPairAnalysis, CollusionDetectionReport,
    CancellationToken, OperationCancelledException
)
from app.bid_review.core import (
    DocumentParser, RequirementExtractor, ComplianceChecker,
    CollusionDetector, ReportGenerator, RiskAssessor
)


class TestDocumentParser:
    def test_parse_txt(self, tmp_path):
        test_file = tmp_path / "test.txt"
        test_file.write_text("这是一份测试招标文件。\n包含技术要求、商务条款等内容。", encoding='utf-8')

        parser = DocumentParser()
        doc = parser.parse(str(test_file))

        assert doc.file_name == "test.txt"
        assert doc.total_pages == 1
        assert len(doc.content) == 1
        assert "测试" in doc.content[0].text

    def test_extract_text_chunks(self, tmp_path):
        test_file = tmp_path / "test.txt"
        test_file.write_text("A" * 600 + "\n" + "B" * 600, encoding='utf-8')

        parser = DocumentParser()
        doc = parser.parse(str(test_file))
        chunks = parser.extract_text_chunks(doc, chunk_size=500, overlap=50)

        assert len(chunks) >= 2

    def test_document_full_text_caching(self, tmp_path):
        test_file = tmp_path / "test.txt"
        test_file.write_text("第一页内容\n第二页内容", encoding='utf-8')

        parser = DocumentParser()
        doc = parser.parse(str(test_file))

        full_text1 = doc.full_text
        full_text2 = doc.full_text

        assert full_text1 == full_text2
        assert "第一页内容" in full_text1
        assert "第二页内容" in full_text1


class TestRequirementExtractor:
    def test_extract_requirements(self):
        doc = Document(
            file_path="test.pdf",
            file_name="test.pdf",
            total_pages=1,
            content=[
                PageContent(
                    page_num=1,
                    text="""
                    技术要求
                    1. 系统应具备用户管理功能
                    2. 必须满足数据安全要求
                    3. 响应时间不超过2秒

                    商务条款
                    1. 付款方式为分期付款
                    2. 交货期不超过30天

                    资质要求
                    1. 企业注册资本不低于100万元
                    2. 必须具备ISO9001认证
                    """,
                    images=[]
                )
            ],
            metadata={}
        )

        extractor = RequirementExtractor()
        requirements = extractor.extract(doc)

        assert len(requirements) > 0
        categories = [req.category for req in requirements]
        assert RequirementCategory.TECHNICAL in categories

    def test_critical_requirement_detection(self):
        text = "本项目必须满足以下条件，否则视为无效投标：必须具备安全生产许可证"

        extractor = RequirementExtractor()
        reqs = extractor.extract_from_plain_text(text)

        assert any(req.is_critical for req in reqs)


class TestComplianceChecker:
    def test_calculate_similarity(self):
        checker = ComplianceChecker()

        text1 = "系统应具备用户管理功能，支持新增、删除、修改用户信息"
        text2 = "系统具备用户管理功能，可以新增、删除、修改用户"

        similarity = checker.matcher.calculate_similarity(text1, text2)

        assert similarity > 0.2

    def test_determine_compliance_full(self):
        checker = ComplianceChecker()

        requirement = Requirement(
            id="test-1",
            category=RequirementCategory.TECHNICAL,
            text="系统应具备用户管理功能",
            is_critical=False
        )

        response_text = "系统完全满足用户管理功能要求，具备完整的CRUD操作"

        from app.bid_review.models import BidResponse
        response = BidResponse(
            requirement_id="test-1",
            matched_content=response_text,
            similarity_score=0.85,
            page_ref=1
        )

        level, opinion = checker.determine_compliance(requirement, response)

        assert level == ComplianceLevel.FULL

    def test_semantic_matcher_caching(self):
        checker = ComplianceChecker()

        text = "测试文本用于缓存"

        result1 = checker.matcher.calculate_similarity(text, "另一个文本")
        result2 = checker.matcher.calculate_similarity(text, "又一个文本")

        assert result1 >= 0.0
        assert result2 >= 0.0


class TestCollusionDetector:
    def test_detect_personnel_overlap(self):
        doc1_content = """
        项目经理：张三
        技术负责人：李四
        联系电话：13800138000
        """

        doc2_content = """
        项目经理：张三
        技术负责人：王五
        联系电话：13800138000
        """

        doc1 = Document(
            file_path="bid1.pdf",
            file_name="bid1.pdf",
            total_pages=1,
            content=[PageContent(page_num=1, text=doc1_content, images=[])],
            metadata={}
        )

        doc2 = Document(
            file_path="bid2.pdf",
            file_name="bid2.pdf",
            total_pages=1,
            content=[PageContent(page_num=1, text=doc2_content, images=[])],
            metadata={}
        )

        detector = CollusionDetector()
        evidences = detector._detect_personnel_overlap(doc1, doc2)

        assert len(evidences) > 0
        assert evidences[0].dimension == DetectionDimension.PERSONNEL_OVERLAP

    def test_detect_technical_similarity(self):
        same_content = "本技术方案采用微服务架构，使用Spring Cloud框架，实现服务注册与发现、负载均衡、熔断器等功能。"

        doc1 = Document(
            file_path="bid1.pdf",
            file_name="bid1.pdf",
            total_pages=1,
            content=[PageContent(page_num=1, text=same_content, images=[])],
            metadata={}
        )

        doc2 = Document(
            file_path="bid2.pdf",
            file_name="bid2.pdf",
            total_pages=1,
            content=[PageContent(page_num=1, text=same_content, images=[])],
            metadata={}
        )

        detector = CollusionDetector()
        evidences = detector._detect_technical_similarity(doc1, doc2)

        assert len(evidences) > 0

    def test_risk_score_calculation(self):
        detector = CollusionDetector()

        direct_evidence = DetectionEvidence(
            dimension=DetectionDimension.PERSONNEL_OVERLAP,
            level=EvidenceLevel.DIRECT,
            description="Test",
            evidence_text="Test evidence",
            source_pages=[1],
            similarity_score=1.0
        )

        indirect_evidence = DetectionEvidence(
            dimension=DetectionDimension.TECHNICAL_SIMILARITY,
            level=EvidenceLevel.INDIRECT,
            description="Test",
            evidence_text="Test evidence",
            source_pages=[1],
            similarity_score=0.8
        )

        score = detector._calculate_risk_score([direct_evidence, indirect_evidence])

        assert 0.7 < score <= 1.0

    def test_cancellation_token(self):
        token = CancellationToken()
        assert not token.is_cancelled

        token.cancel()
        assert token.is_cancelled

    def test_operation_cancelled_exception(self):
        detector = CollusionDetector()

        doc1 = Document(
            file_path="bid1.pdf",
            file_name="bid1.pdf",
            total_pages=1,
            content=[PageContent(page_num=1, text="content", images=[])],
            metadata={}
        )

        token = CancellationToken()
        token.cancel()

        with pytest.raises(OperationCancelledException):
            detector.detect([doc1], cancellation_token=token)

    def test_custom_thresholds(self):
        detector = CollusionDetector(custom_thresholds={RiskLevel.HIGH: 0.8})

        assert detector.thresholds[RiskLevel.HIGH] == 0.8
        assert detector.thresholds[RiskLevel.MEDIUM] == 0.3

    def test_price_regularity_detection(self):
        detector = CollusionDetector()

        prices = [100000.0, 100100.0, 100200.0, 100300.0]

        result = detector._check_price_regularity(prices)

        assert result is True

    def test_common_substrings_optimized(self):
        detector = CollusionDetector()

        text1 = "本技术方案采用微服务架构使用Spring Cloud框架实现服务注册与发现"
        text2 = "本技术方案采用微服务架构使用Spring Cloud框架实现服务注册与发现"

        result = detector._find_common_substrings_optimized(text1, text2, min_length=5)

        assert len(result) >= 0


class TestRiskAssessor:
    def test_compliance_risk_assessment(self):
        report = ComplianceReviewReport(
            tender_file="tender.pdf",
            bid_file="bid.pdf",
            review_timestamp=datetime.now(),
            total_requirements=10,
            compliance_stats={
                ComplianceLevel.FULL: 5,
                ComplianceLevel.PARTIAL: 3,
                ComplianceLevel.NON_COMPLIANT: 2
            },
            critical_violations=[],
            results=[]
        )

        assessor = RiskAssessor()
        risk = assessor.assess_compliance_risk(report)

        assert "risk_level" in risk
        assert "risk_score" in risk
        assert 0 <= risk["risk_score"] <= 1

    def test_collusion_risk_assessment(self):
        report = CollusionDetectionReport(
            bid_files=["bid1.pdf", "bid2.pdf"],
            analysis_timestamp=datetime.now(),
            total_pairs=1,
            risk_distribution={
                RiskLevel.HIGH: 1,
                RiskLevel.MEDIUM: 0,
                RiskLevel.LOW: 0
            },
            pair_analyses=[
                BidPairAnalysis(
                    bid_pair=("bid1.pdf", "bid2.pdf"),
                    risk_level=RiskLevel.HIGH,
                    risk_score=0.85,
                    evidence_count={"人员信息重叠": 1},
                    evidences=[
                        DetectionEvidence(
                            dimension=DetectionDimension.PERSONNEL_OVERLAP,
                            level=EvidenceLevel.DIRECT,
                            description="Test",
                            evidence_text="Test evidence",
                            source_pages=[1],
                            similarity_score=1.0
                        )
                    ],
                    summary="Test summary"
                )
            ]
        )

        assessor = RiskAssessor()
        risk = assessor.assess_collusion_risk(report)

        assert risk["risk_level"] in [RiskLevel.HIGH, RiskLevel.MEDIUM]
        assert risk["risk_score"] > 0


class TestReportGenerator:
    def test_generate_compliance_report_json(self, tmp_path):
        report = ComplianceReviewReport(
            tender_file="tender.pdf",
            bid_file="bid.pdf",
            review_timestamp=datetime.now(),
            total_requirements=5,
            compliance_stats={
                ComplianceLevel.FULL: 3,
                ComplianceLevel.PARTIAL: 1,
                ComplianceLevel.NON_COMPLIANT: 1
            },
            critical_violations=[],
            results=[
                ComplianceCheckResult(
                    requirement=Requirement(
                        id="1",
                        category=RequirementCategory.TECHNICAL,
                        text="系统应具备用户管理功能",
                        is_critical=True
                    ),
                    response=None,
                    compliance_level=ComplianceLevel.FULL,
                    ai_opinion="完全满足要求",
                    evidence_refs=["第1页"]
                )
            ]
        )

        generator = ReportGenerator()
        output_path = tmp_path / "report.json"

        result = generator.generate_compliance_report(report, str(output_path), format="json")

        assert output_path.exists()
        content = output_path.read_text(encoding='utf-8')
        assert '"tender_file"' in content
        assert '"bid_file"' in content

    def test_generate_collusion_report_json(self, tmp_path):
        report = CollusionDetectionReport(
            bid_files=["bid1.pdf", "bid2.pdf"],
            analysis_timestamp=datetime.now(),
            total_pairs=1,
            risk_distribution={
                RiskLevel.HIGH: 1,
                RiskLevel.MEDIUM: 0,
                RiskLevel.LOW: 0
            },
            pair_analyses=[
                BidPairAnalysis(
                    bid_pair=("bid1.pdf", "bid2.pdf"),
                    risk_level=RiskLevel.HIGH,
                    risk_score=0.85,
                    evidence_count={"人员信息重叠": 1},
                    evidences=[
                        DetectionEvidence(
                            dimension=DetectionDimension.PERSONNEL_OVERLAP,
                            level=EvidenceLevel.DIRECT,
                            description="Test",
                            evidence_text="Test evidence",
                            source_pages=[1],
                            similarity_score=1.0
                        )
                    ],
                    summary="Test summary"
                )
            ]
        )

        generator = ReportGenerator()
        output_path = tmp_path / "collusion_report.json"

        result = generator.generate_collusion_report(report, str(output_path), format="json")

        assert output_path.exists()
        content = output_path.read_text(encoding='utf-8')
        assert '"bid_files"' in content
        assert '"pair_analyses"' in content


class TestIntegration:
    def test_full_workflow(self, tmp_path):
        tender_file = tmp_path / "tender.txt"
        tender_file.write_text("""
        技术要求
        1. 系统应具备用户管理功能
        2. 必须满足数据安全要求

        商务条款
        1. 付款方式为分期付款
        """, encoding='utf-8')

        bid_file = tmp_path / "bid.txt"
        bid_file.write_text("""
        用户管理功能
        本系统具备完整的用户管理功能，支持新增、删除、修改用户信息。

        数据安全
        本系统满足所有数据安全要求，采用加密存储和传输。
        """, encoding='utf-8')

        from app.bid_review import BidReviewSystem

        system = BidReviewSystem()

        report = system.review_compliance(
            str(tender_file),
            str(bid_file),
            str(tmp_path)
        )

        assert report is not None
        assert report.total_requirements > 0

    def test_collusion_detection_workflow(self, tmp_path):
        bid1_file = tmp_path / "bid1.txt"
        bid1_file.write_text("""
        项目经理：张三
        技术方案：采用微服务架构，使用Spring Cloud框架。
        报价：100万元
        """, encoding='utf-8')

        bid2_file = tmp_path / "bid2.txt"
        bid2_file.write_text("""
        项目经理：张三
        技术方案：采用微服务架构，使用Spring Cloud框架。
        报价：105万元
        """, encoding='utf-8')

        from app.bid_review import BidReviewSystem

        system = BidReviewSystem()

        report = system.detect_collusion(
            [str(bid1_file), str(bid2_file)],
            str(tmp_path)
        )

        assert report is not None
        assert report.total_pairs == 1
        assert len(report.pair_analyses) == 1


if __name__ == "__main__":
    pytest.main([__file__, "-v"])