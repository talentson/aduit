"""
增强版合同风险分析测试用例
"""
import pytest
import asyncio
from datetime import datetime
from pathlib import Path

from app.contract_risk.models import (
    ContractDocument, ContractMetadata, ContractClause,
    RiskLevel, RiskCategory, ClauseType, ContractType
)
from app.contract_risk.core.enhanced_analyzer import (
    EnhancedContractRiskAnalyzer, AnalysisProgress
)


class TestEnhancedContractRiskAnalyzer:
    """增强版分析器测试"""

    def test_initialization(self):
        """测试初始化"""
        analyzer = EnhancedContractRiskAnalyzer(
            enable_ocr=True,
            enable_ai=True,
            enable_web_search=True
        )

        assert analyzer.base_analyzer is not None
        # OCR/AI/Web服务可能初始化失败，所以不强制要求
        assert analyzer.enable_ocr == True
        assert analyzer.enable_ai == True
        assert analyzer.enable_web_search == True

    def test_initialization_without_services(self):
        """测试不启用服务的初始化"""
        analyzer = EnhancedContractRiskAnalyzer(
            enable_ocr=False,
            enable_ai=False,
            enable_web_search=False
        )

        assert analyzer.ocr_service is None
        assert analyzer.ai_service is None
        assert analyzer.web_search_service is None

    @pytest.mark.asyncio
    async def test_analyze_single_contract(self, tmp_path):
        """测试单个合同分析"""
        # 创建测试文件
        contract_file = tmp_path / "test_contract.txt"
        contract_file.write_text("""
        采购合同

        甲方：ABC公司
        乙方：XYZ公司

        第一条 合同标的
        甲方向乙方购买设备一批。

        第二条 价格
        合同总价为人民币100万元。

        第三条 付款方式
        乙方交付货物后，甲方支付全部货款。
        """)

        analyzer = EnhancedContractRiskAnalyzer(
            enable_ocr=False,
            enable_ai=False,
            enable_web_search=False
        )

        report = await analyzer.analyze_single_contract(
            file_path=str(contract_file),
            contract_name="测试采购合同",
            contract_type=ContractType.PURCHASE
        )

        assert report is not None
        assert report.contract_name == "测试采购合同"
        assert report.risk_level in RiskLevel
        assert len(report.risk_indicators) > 0

    @pytest.mark.asyncio
    async def test_analyze_single_contract_with_progress(self, tmp_path):
        """测试带进度的单个合同分析"""
        contract_file = tmp_path / "test_contract.txt"
        contract_file.write_text("测试合同内容")

        analyzer = EnhancedContractRiskAnalyzer(
            enable_ocr=False,
            enable_ai=False,
            enable_web_search=False
        )

        progress_list = []

        def progress_callback(progress):
            progress_list.append(progress)

        report = await analyzer.analyze_single_contract(
            file_path=str(contract_file),
            contract_name="测试合同",
            progress_callback=progress_callback
        )

        assert report is not None
        assert len(progress_list) > 0

    @pytest.mark.asyncio
    async def test_analyze_multiple_contracts(self, tmp_path):
        """测试批量分析多个合同"""
        # 创建多个测试文件
        files = []
        for i in range(3):
            file = tmp_path / f"contract_{i}.txt"
            file.write_text(f"测试合同 {i}")
            files.append(str(file))

        analyzer = EnhancedContractRiskAnalyzer(
            enable_ocr=False,
            enable_ai=False,
            enable_web_search=False
        )

        result = await analyzer.analyze_multiple_contracts(
            file_paths=files,
            contract_names=[f"合同{i}" for i in range(3)],
            max_concurrent=2
        )

        assert result is not None
        assert result.total_contracts == 3
        assert result.analyzed_contracts == 3
        assert result.failed_contracts == 0
        assert len(result.results) == 3

    @pytest.mark.asyncio
    async def test_analyze_multiple_contracts_with_progress(self, tmp_path):
        """测试带进度的批量分析"""
        files = []
        for i in range(2):
            file = tmp_path / f"contract_{i}.txt"
            file.write_text(f"测试合同 {i}")
            files.append(str(file))

        analyzer = EnhancedContractRiskAnalyzer(
            enable_ocr=False,
            enable_ai=False,
            enable_web_search=False
        )

        progress_list = []

        def progress_callback(progress):
            progress_list.append(progress)

        result = await analyzer.analyze_multiple_contracts(
            file_paths=files,
            contract_names=["合同1", "合同2"],
            progress_callback=progress_callback
        )

        assert result is not None
        assert len(progress_list) > 0

    @pytest.mark.asyncio
    async def test_analyze_with_different_formats(self, tmp_path):
        """测试不同格式的文件分析"""
        # TXT文件
        txt_file = tmp_path / "contract.txt"
        txt_file.write_text("TXT格式合同内容")

        analyzer = EnhancedContractRiskAnalyzer(
            enable_ocr=False,
            enable_ai=False,
            enable_web_search=False
        )

        report = await analyzer.analyze_single_contract(
            file_path=str(txt_file),
            contract_name="TXT合同"
        )

        assert report is not None

    @pytest.mark.asyncio
    async def test_concurrent_limit(self, tmp_path):
        """测试并发限制"""
        # 创建10个文件
        files = []
        for i in range(10):
            file = tmp_path / f"contract_{i}.txt"
            file.write_text(f"合同 {i}")
            files.append(str(file))

        analyzer = EnhancedContractRiskAnalyzer(
            enable_ocr=False,
            enable_ai=False,
            enable_web_search=False
        )

        # 限制并发数为3
        result = await analyzer.analyze_multiple_contracts(
            file_paths=files,
            contract_names=[f"合同{i}" for i in range(10)],
            max_concurrent=3
        )

        assert result.total_contracts == 10
        assert result.analyzed_contracts == 10
        assert result.summary.get("concurrent_workers") == 3

    @pytest.mark.asyncio
    async def test_error_handling(self, tmp_path):
        """测试错误处理"""
        # 不存在的文件
        non_existent = tmp_path / "non_existent.txt"

        analyzer = EnhancedContractRiskAnalyzer(
            enable_ocr=False,
            enable_ai=False,
            enable_web_search=False
        )

        with pytest.raises(Exception):
            await analyzer.analyze_single_contract(
                file_path=str(non_existent),
                contract_name="不存在的合同"
            )

    @pytest.mark.asyncio
    async def test_batch_error_handling(self, tmp_path):
        """测试批量分析错误处理"""
        # 一个存在的文件和一个不存在的文件
        good_file = tmp_path / "good.txt"
        good_file.write_text("正常合同")

        bad_file = tmp_path / "bad.txt"  # 不创建

        analyzer = EnhancedContractRiskAnalyzer(
            enable_ocr=False,
            enable_ai=False,
            enable_web_search=False
        )

        result = await analyzer.analyze_multiple_contracts(
            file_paths=[str(good_file), str(bad_file)],
            contract_names=["正常合同", "错误合同"]
        )

        assert result.total_contracts == 2
        assert result.analyzed_contracts == 1
        assert result.failed_contracts == 1


class TestAnalysisProgress:
    """分析进度测试"""

    def test_progress_creation(self):
        """测试进度创建"""
        progress = AnalysisProgress(
            total=10,
            completed=5,
            current_file="test.txt",
            status="分析中",
            percentage=50.0
        )

        assert progress.total == 10
        assert progress.completed == 5
        assert progress.percentage == 50.0


class TestOCRIntegration:
    """OCR集成测试"""

    @pytest.mark.asyncio
    async def test_ocr_disabled(self, tmp_path):
        """测试OCR禁用"""
        contract_file = tmp_path / "contract.txt"
        contract_file.write_text("测试内容")

        analyzer = EnhancedContractRiskAnalyzer(enable_ocr=False)

        report = await analyzer.analyze_single_contract(
            file_path=str(contract_file),
            contract_name="测试合同"
        )

        assert report is not None

    @pytest.mark.asyncio
    async def test_ocr_fallback(self, tmp_path):
        """测试OCR回退"""
        # 创建一个空文件，触发OCR
        contract_file = tmp_path / "contract.txt"
        contract_file.write_text("")

        analyzer = EnhancedContractRiskAnalyzer(
            enable_ocr=False,
            enable_ai=False,
            enable_web_search=False
        )

        # 应该抛出异常，因为无法读取内容
        with pytest.raises(Exception):
            await analyzer.analyze_single_contract(
                file_path=str(contract_file),
                contract_name="空合同"
            )


class TestAIIntegration:
    """AI集成测试"""

    @pytest.mark.asyncio
    async def test_ai_disabled(self, tmp_path):
        """测试AI禁用"""
        contract_file = tmp_path / "contract.txt"
        contract_file.write_text("测试内容")

        analyzer = EnhancedContractRiskAnalyzer(enable_ai=False)

        report = await analyzer.analyze_single_contract(
            file_path=str(contract_file),
            contract_name="测试合同"
        )

        assert report is not None


class TestWebSearchIntegration:
    """网络搜索集成测试"""

    @pytest.mark.asyncio
    async def test_web_search_disabled(self, tmp_path):
        """测试网络搜索禁用"""
        contract_file = tmp_path / "contract.txt"
        contract_file.write_text("测试内容")

        analyzer = EnhancedContractRiskAnalyzer(enable_web_search=False)

        report = await analyzer.analyze_single_contract(
            file_path=str(contract_file),
            contract_name="测试合同"
        )

        assert report is not None


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
