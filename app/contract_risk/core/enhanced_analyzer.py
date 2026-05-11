"""
增强版合同风险分析服务

集成OCR识别、AI辅助分析和网络搜索功能
"""
from app.core.logger import logger
import asyncio
import time
from typing import List, Dict, Optional, Any, Tuple
from pathlib import Path
from dataclasses import dataclass

from app.contract_risk.models import (
    ContractDocument, ContractMetadata, ContractClause,
    RiskAnalysisReport, BatchAnalysisResult, ContractType,
    RiskLevel, RiskCategory, ClauseType, RiskIndicator
)
from app.contract_risk.core.analyzer import ContractRiskAnalyzer

# logger migrated to app.core.logger
@dataclass
class AnalysisProgress:
    """分析进度"""
    total: int
    completed: int
    current_file: str
    status: str
    percentage: float


class EnhancedContractRiskAnalyzer:
    """增强版合同风险分析器"""

    def __init__(
        self,
        enable_ocr: bool = True,
        enable_ai: bool = True,
        enable_web_search: bool = True,
        llm_client: Optional[Any] = None
    ):
        """
        初始化增强版分析器

        Args:
            enable_ocr: 是否启用OCR
            enable_ai: 是否启用AI分析
            enable_web_search: 是否启用网络搜索
            llm_client: 大语言模型客户端
        """
        self.base_analyzer = ContractRiskAnalyzer(llm_client)
        self.enable_ocr = enable_ocr
        self.enable_ai = enable_ai
        self.enable_web_search = enable_web_search

        # 初始化服务
        self.ocr_service = None
        self.ai_service = None
        self.web_search_service = None

        if enable_ocr:
            self._init_ocr_service()

        if enable_ai:
            self._init_ai_service()

        if enable_web_search:
            self._init_web_search_service()

    def _init_ocr_service(self):
        """初始化OCR服务"""
        try:
            from app.services.ocr_service import OCRService
            self.ocr_service = OCRService()
            logger.info("OCR service initialized")
        except Exception as e:
            logger.warning(f"Failed to initialize OCR service: {e}")
            self.ocr_service = None

    def _init_ai_service(self):
        """初始化AI服务"""
        try:
            from app.services.audit_ai_assistant import audit_ai_assistant
            self.ai_service = audit_ai_assistant
            logger.info("AI service initialized")
        except Exception as e:
            logger.warning(f"Failed to initialize AI service: {e}")
            self.ai_service = None

    def _init_web_search_service(self):
        """初始化网络搜索服务"""
        try:
            from app.api.web_search import web_search_service
            self.web_search_service = web_search_service
            logger.info("Web search service initialized")
        except Exception as e:
            logger.warning(f"Failed to initialize web search service: {e}")
            self.web_search_service = None

    async def extract_text_with_ocr(
        self,
        file_path: str
    ) -> Tuple[str, Dict[str, Any]]:
        """
        使用OCR提取文本

        Args:
            file_path: 文件路径

        Returns:
            (提取的文本, OCR元数据)
        """
        if not self.ocr_service:
            return "", {}

        try:
            result = await self.ocr_service.recognize(file_path)
            text = result.get("text", "")
            metadata = {
                "ocr_confidence": result.get("confidence", 0),
                "ocr_pages": result.get("pages", 0),
                "ocr_time": result.get("time", 0)
            }
            return text, metadata
        except Exception as e:
            logger.error(f"OCR failed for {file_path}: {e}")
            return "", {}

    async def ai_analyze_contract(
        self,
        contract_text: str,
        contract_name: str
    ) -> Dict[str, Any]:
        """
        AI辅助分析合同

        Args:
            contract_text: 合同文本
            contract_name: 合同名称

        Returns:
            AI分析结果
        """
        if not self.ai_service:
            return {}

        try:
            # 使用AI助手分析
            result = self.ai_service.analyze_documents(
                file_paths=[],  # 不需要文件路径，直接分析文本
                project_name=contract_name,
                audit_target="合同风险分析",
                audit_period="",
                audit_type="contract_risk",
                custom_text=contract_text[:5000]  # 限制文本长度
            )
            return result
        except Exception as e:
            logger.error(f"AI analysis failed: {e}")
            return {}

    async def web_search_legal_basis(
        self,
        risk_description: str,
        keywords: List[str]
    ) -> List[Dict[str, str]]:
        """
        网络搜索法律依据

        Args:
            risk_description: 风险描述
            keywords: 关键词列表

        Returns:
            搜索结果列表
        """
        if not self.web_search_service:
            return []

        try:
            # 构建搜索查询
            query = f"合同法 {risk_description} {' '.join(keywords[:3])}"

            # 执行搜索
            results = await self.web_search_service.search(
                query=query,
                num_results=5
            )

            return results
        except Exception as e:
            logger.error(f"Web search failed: {e}")
            return []

    async def analyze_single_contract(
        self,
        file_path: str,
        contract_name: str,
        contract_type: ContractType = ContractType.OTHER,
        enable_semantic: bool = True,
        progress_callback: Optional[callable] = None
    ) -> RiskAnalysisReport:
        """
        分析单个合同

        Args:
            file_path: 文件路径
            contract_name: 合同名称
            contract_type: 合同类型
            enable_semantic: 是否启用语义分析
            progress_callback: 进度回调函数

        Returns:
            风险分析报告
        """
        if progress_callback:
            progress_callback(AnalysisProgress(
                total=1,
                completed=0,
                current_file=contract_name,
                status="读取文件",
                percentage=0
            ))

        # 读取文件内容
        text, metadata = await self._read_contract_file(file_path)

        if not text and self.enable_ocr:
            # 如果常规读取失败，尝试OCR
            if progress_callback:
                progress_callback(AnalysisProgress(
                    total=1,
                    completed=0,
                    current_file=contract_name,
                    status="OCR识别",
                    percentage=20
                ))

            text, ocr_metadata = await self.extract_text_with_ocr(file_path)
            metadata.update(ocr_metadata)

        if not text:
            raise ValueError(f"无法读取文件内容: {file_path}")

        if progress_callback:
            progress_callback(AnalysisProgress(
                total=1,
                completed=0,
                current_file=contract_name,
                status="解析条款",
                percentage=40
            ))

        # 创建合同文档对象
        contract_id = str(uuid.uuid4()) if 'uuid' in dir() else f"contract_{int(time.time())}"
        import uuid
        contract_id = str(uuid.uuid4())

        contract_metadata = ContractMetadata(
            contract_id=contract_id,
            contract_name=contract_name,
            contract_type=contract_type,
            total_pages=metadata.get("pages", 1),
            file_path=file_path,
            file_size=Path(file_path).stat().st_size if Path(file_path).exists() else 0
        )

        # 解析条款
        clauses = self._parse_clauses(text, contract_id)

        contract = ContractDocument(
            metadata=contract_metadata,
            clauses=clauses,
            full_text=text
        )

        if progress_callback:
            progress_callback(AnalysisProgress(
                total=1,
                completed=0,
                current_file=contract_name,
                status="风险分析",
                percentage=60
            ))

        # 执行基础分析
        report = self.base_analyzer.analyze_contract(
            contract,
            enable_semantic_analysis=enable_semantic,
            enable_llm_analysis=False
        )

        # AI辅助分析
        if self.enable_ai and self.ai_service:
            if progress_callback:
                progress_callback(AnalysisProgress(
                    total=1,
                    completed=0,
                    current_file=contract_name,
                    status="AI分析",
                    percentage=80
                ))

            ai_result = await self.ai_analyze_contract(text, contract_name)
            if ai_result:
                # 合并AI分析结果
                report = self._merge_ai_result(report, ai_result)

        # 网络搜索法律依据
        if self.enable_web_search and self.web_search_service:
            if progress_callback:
                progress_callback(AnalysisProgress(
                    total=1,
                    completed=0,
                    current_file=contract_name,
                    status="搜索法律依据",
                    percentage=90
                ))

            # 为高风险指标搜索法律依据
            for indicator in report.risk_indicators[:3]:  # 只搜索前3个
                if indicator.severity == RiskLevel.HIGH:
                    search_results = await self.web_search_legal_basis(
                        indicator.description,
                        indicator.legal_basis
                    )
                    if search_results:
                        indicator.legal_basis.extend([
                            r.get("title", "") for r in search_results[:2]
                        ])

        if progress_callback:
            progress_callback(AnalysisProgress(
                total=1,
                completed=1,
                current_file=contract_name,
                status="完成",
                percentage=100
            ))

        return report

    async def analyze_multiple_contracts(
        self,
        file_paths: List[str],
        contract_names: List[str],
        contract_types: Optional[List[ContractType]] = None,
        enable_semantic: bool = True,
        max_concurrent: int = 3,
        progress_callback: Optional[callable] = None
    ) -> BatchAnalysisResult:
        """
        批量分析多个合同

        Args:
            file_paths: 文件路径列表
            contract_names: 合同名称列表
            contract_types: 合同类型列表
            enable_semantic: 是否启用语义分析
            max_concurrent: 最大并发数
            progress_callback: 进度回调函数

        Returns:
            批量分析结果
        """
        import uuid
        start_time = time.time()

        if not contract_types:
            contract_types = [ContractType.OTHER] * len(file_paths)

        results = []
        failed_count = 0
        completed = 0

        # 使用信号量控制并发
        semaphore = asyncio.Semaphore(max_concurrent)

        async def analyze_with_semaphore(
            idx: int,
            file_path: str,
            contract_name: str,
            contract_type: ContractType
        ):
            nonlocal completed, failed_count

            async with semaphore:
                try:
                    report = await self.analyze_single_contract(
                        file_path,
                        contract_name,
                        contract_type,
                        enable_semantic,
                        None  # 单个文件不使用内部进度回调
                    )
                    completed += 1

                    if progress_callback:
                        progress_callback(AnalysisProgress(
                            total=len(file_paths),
                            completed=completed,
                            current_file=contract_name,
                            status="分析中",
                            percentage=(completed / len(file_paths)) * 100
                        ))

                    return report
                except Exception as e:
                    logger.error(f"Failed to analyze {contract_name}: {e}")
                    failed_count += 1
                    return None

        # 创建所有任务
        tasks = [
            analyze_with_semaphore(idx, fp, cn, ct)
            for idx, (fp, cn, ct) in enumerate(zip(file_paths, contract_names, contract_types))
        ]

        # 并发执行
        task_results = await asyncio.gather(*tasks)

        # 收集成功的结果
        for result in task_results:
            if result:
                results.append(result)

        analysis_time = time.time() - start_time

        # 汇总统计
        risk_distribution = {
            RiskLevel.HIGH: 0,
            RiskLevel.MEDIUM: 0,
            RiskLevel.LOW: 0,
            RiskLevel.NONE: 0
        }
        for report in results:
            risk_distribution[report.risk_level] += 1

        summary = {
            "total_contracts": len(file_paths),
            "analyzed_contracts": len(results),
            "failed_contracts": failed_count,
            "analysis_time": analysis_time,
            "risk_distribution": {k.value: v for k, v in risk_distribution.items()},
            "average_risk_score": sum(r.risk_score for r in results) / len(results) if results else 0,
            "concurrent_workers": max_concurrent
        }

        return BatchAnalysisResult(
            batch_id=str(uuid.uuid4()),
            total_contracts=len(file_paths),
            analyzed_contracts=len(results),
            failed_contracts=failed_count,
            analysis_time=analysis_time,
            results=results,
            summary=summary,
            status="completed"
        )

    async def _read_contract_file(
        self,
        file_path: str
    ) -> Tuple[str, Dict[str, Any]]:
        """读取合同文件"""
        path = Path(file_path)
        suffix = path.suffix.lower()
        metadata = {}

        try:
            if suffix == ".txt":
                # 尝试多种编码
                for encoding in ['utf-8', 'gbk', 'gb2312', 'utf-8-sig']:
                    try:
                        with open(path, "r", encoding=encoding) as f:
                            return f.read(), metadata
                    except UnicodeDecodeError as exc:
                        logger.warning(f"[contract_risk.core.enhanced_analyzer] Silent UnicodeDecodeError: {exc}", exc_info=True)
                        continue
                # 如果所有编码都失败，返回空
                return "", metadata

            elif suffix == ".pdf":
                # 使用PDF解析器
                from app.bid_review.core.document_parser import DocumentParser
                parser = DocumentParser()
                doc = parser.parse_pdf(file_path)
                metadata["pages"] = doc.total_pages
                return doc.full_text, metadata

            elif suffix in [".docx", ".doc"]:
                # 使用DOCX解析器
                from app.bid_review.core.document_parser import DocumentParser
                parser = DocumentParser()
                doc = parser.parse_docx(file_path)
                metadata["pages"] = doc.total_pages
                return doc.full_text, metadata

            elif suffix in [".jpg", ".jpeg", ".png", ".bmp"]:
                # 图片文件，使用OCR
                if self.ocr_service:
                    text, ocr_meta = await self.extract_text_with_ocr(file_path)
                    metadata.update(ocr_meta)
                    return text, metadata

            else:
                logger.warning(f"Unsupported file format: {suffix}")
                return "", metadata

        except Exception as e:
            logger.error(f"Failed to read file {file_path}: {e}")
            return "", metadata

    def _parse_clauses(
        self,
        text: str,
        contract_id: str
    ) -> List[ContractClause]:
        """解析合同条款"""
        import re

        clauses = []
        clause_id = 1

        # 条款分割模式
        patterns = [
            r"第[一二三四五六七八九十百]+条[：:](.*?)(?=第[一二三四五六七八九十百]+条|$)",
            r"\d+[\.、](.*?)(?=\d+[\.、]|$)",
        ]

        for pattern in patterns:
            matches = re.findall(pattern, text, re.DOTALL)
            for match in matches:
                content = match.strip()
                if len(content) > 20:  # 忽略太短的内容
                    clause_type = self._determine_clause_type(content)

                    clause = ContractClause(
                        clause_id=f"{contract_id}_C{clause_id:03d}",
                        clause_type=clause_type,
                        content=content,
                        page_num=1,
                        position=text.find(content),
                        is_key_clause=self._is_key_clause(content)
                    )
                    clauses.append(clause)
                    clause_id += 1

        return clauses

    def _determine_clause_type(self, content: str) -> ClauseType:
        """判断条款类型"""
        type_keywords = {
            ClauseType.PRICE: ["价格", "价款", "金额", "费用"],
            ClauseType.PAYMENT: ["付款", "支付", "结算", "付款方式"],
            ClauseType.DELIVERY: ["交付", "交货", "提供", "交付时间"],
            ClauseType.QUALITY: ["质量", "品质", "标准", "验收"],
            ClauseType.WARRANTY: ["保证", "保修", "质保", "担保"],
            ClauseType.LIABILITY: ["责任", "赔偿", "损失", "损害"],
            ClauseType.BREACH: ["违约", "违约金", "违约责任"],
            ClauseType.CONFIDENTIALITY: ["保密", "商业秘密", "机密"],
            ClauseType.TERMINATION: ["解除", "终止", "撤销", "解除条件"],
            ClauseType.DISPUTE: ["争议", "纠纷", "仲裁", "诉讼", "管辖"],
            ClauseType.INTELLECTUAL: ["知识产权", "专利", "著作权", "商标"],
        }

        for clause_type, keywords in type_keywords.items():
            for keyword in keywords:
                if keyword in content:
                    return clause_type

        return ClauseType.SCOPE

    def _is_key_clause(self, content: str) -> bool:
        """判断是否为关键条款"""
        key_keywords = [
            "价格", "价款", "付款", "违约", "责任",
            "解除", "终止", "争议", "管辖"
        ]
        return any(kw in content for kw in key_keywords)

    def _merge_ai_result(
        self,
        report: RiskAnalysisReport,
        ai_result: Dict[str, Any]
    ) -> RiskAnalysisReport:
        """合并AI分析结果"""
        # 如果AI分析发现了新的问题，添加到风险指标中
        if "issues" in ai_result:
            for idx, issue in enumerate(ai_result["issues"][:5]):  # 最多添加5个
                try:
                    indicator = RiskIndicator(
                        indicator_id=f"AI_{idx+1:03d}",
                        category=RiskCategory.CLAUSE_VAGUE,  # 默认类别
                        description=issue.get("description", ""),
                        severity=RiskLevel.MEDIUM,  # 默认中等风险
                        affected_clauses=[],
                        legal_basis=issue.get("legal_basis", []),
                        suggestion=issue.get("suggestion", ""),
                        confidence=0.8,
                        context=""
                    )
                    report.risk_indicators.append(indicator)
                except Exception as e:
                    logger.error(f"Failed to add AI indicator: {e}")

        # 更新建议
        if "recommendations" in ai_result:
            report.recommendations.extend(ai_result["recommendations"][:3])

        return report
