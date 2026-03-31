"""
AI辅助优化服务
提供内容优化和法规合规性验证功能
"""

from typing import Dict, Any, List, Optional
from datetime import datetime

from app.adapters.llm_adapter import LLMAdapter
from app.core.logger import logger


class OptimizationResult:
    """优化结果"""
    
    def __init__(
        self,
        original_content: str,
        optimized_content: str,
        suggestions: List[str],
        modifications: List[Dict[str, Any]],
        optimized_at: datetime
    ):
        self.original_content = original_content
        self.optimized_content = optimized_content
        self.suggestions = suggestions
        self.modifications = modifications
        self.optimized_at = optimized_at
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "original_content": self.original_content,
            "optimized_content": self.optimized_content,
            "suggestions": self.suggestions,
            "modifications": self.modifications,
            "optimized_at": self.optimized_at.isoformat()
        }


class ComplianceResult:
    """合规性验证结果"""
    
    def __init__(
        self,
        is_compliant: bool,
        violations: List[Dict[str, Any]],
        suggestions: List[str],
        verified_at: datetime
    ):
        self.is_compliant = is_compliant
        self.violations = violations
        self.suggestions = suggestions
        self.verified_at = verified_at
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "is_compliant": self.is_compliant,
            "violations": self.violations,
            "suggestions": self.suggestions,
            "verified_at": self.verified_at.isoformat()
        }


class AIOptimizationService:
    """AI辅助优化服务"""
    
    def __init__(self, llm_adapter: LLMAdapter):
        """
        初始化AI优化服务
        
        Args:
            llm_adapter: LLM适配器
        """
        self.llm_adapter = llm_adapter
    
    async def optimize_content(
        self,
        content: str,
        optimization_type: str = "workpaper",
        context: Optional[Dict[str, Any]] = None
    ) -> OptimizationResult:
        """
        优化内容
        
        Args:
            content: 待优化内容
            optimization_type: 优化类型(workpaper/report/evidence)
            context: 上下文信息
            
        Returns:
            优化结果
        """
        logger.info(f"开始优化内容, 类型: {optimization_type}")
        
        # 调用LLM优化
        optimization = await self.llm_adapter.optimize_content(
            content=content,
            optimization_type=optimization_type
        )
        
        # 提取优化后的内容
        optimized_content = optimization.get("optimized_content", content)
        
        # 提取建议
        suggestions = optimization.get("suggestions", [])
        if isinstance(suggestions, str):
            suggestions = [suggestions]
        
        # 提取修改说明
        modifications = optimization.get("modifications", [])
        if not modifications:
            modifications = self._calculate_modifications(content, optimized_content)
        
        result = OptimizationResult(
            original_content=content,
            optimized_content=optimized_content,
            suggestions=suggestions,
            modifications=modifications,
            optimized_at=datetime.utcnow()
        )
        
        logger.info(f"内容优化完成, 修改数: {len(modifications)}")
        
        return result
    
    async def verify_compliance(
        self,
        content: str,
        regulations: List[str],
        document_type: str = "workpaper"
    ) -> ComplianceResult:
        """
        验证法规合规性
        
        Args:
            content: 待验证内容
            regulations: 法规列表
            document_type: 文档类型
            
        Returns:
            合规性验证结果
        """
        logger.info(f"开始合规性验证, 法规数: {len(regulations)}")
        
        # 调用LLM验证
        verification = await self.llm_adapter.verify_compliance(
            content=content,
            regulations=regulations
        )
        
        # 提取验证结果
        is_compliant = verification.get("is_compliant", True)
        
        # 提取违规项
        violations = verification.get("violations", [])
        if isinstance(violations, str):
            violations = [{"description": violations}]
        
        # 提取整改建议
        suggestions = verification.get("suggestions", [])
        if isinstance(suggestions, str):
            suggestions = [suggestions]
        
        result = ComplianceResult(
            is_compliant=is_compliant,
            violations=violations,
            suggestions=suggestions,
            verified_at=datetime.utcnow()
        )
        
        logger.info(
            f"合规性验证完成, "
            f"合规: {is_compliant}, "
            f"违规项: {len(violations)}"
        )
        
        return result
    
    async def optimize_and_verify(
        self,
        content: str,
        regulations: List[str],
        optimization_type: str = "workpaper"
    ) -> Dict[str, Any]:
        """
        优化并验证合规性
        
        Args:
            content: 待优化内容
            regulations: 法规列表
            optimization_type: 优化类型
            
        Returns:
            综合结果
        """
        logger.info("开始优化并验证合规性")
        
        # 1. 优化内容
        optimization_result = await self.optimize_content(
            content=content,
            optimization_type=optimization_type
        )
        
        # 2. 验证优化后的内容
        compliance_result = await self.verify_compliance(
            content=optimization_result.optimized_content,
            regulations=regulations,
            document_type=optimization_type
        )
        
        # 3. 如果不合规,添加警告
        if not compliance_result.is_compliant:
            logger.warning("优化后的内容存在合规性问题")
        
        return {
            "optimization": optimization_result.to_dict(),
            "compliance": compliance_result.to_dict(),
            "needs_review": not compliance_result.is_compliant
        }
    
    def _calculate_modifications(
        self,
        original: str,
        optimized: str
    ) -> List[Dict[str, Any]]:
        """
        计算修改内容
        
        Args:
            original: 原始内容
            optimized: 优化后内容
            
        Returns:
            修改列表
        """
        modifications = []
        
        # 简单的文本比较
        if original != optimized:
            # 计算长度变化
            length_diff = len(optimized) - len(original)
            
            modifications.append({
                "type": "content_change",
                "description": f"内容已优化,长度变化: {length_diff} 字符",
                "original_length": len(original),
                "optimized_length": len(optimized)
            })
        
        return modifications
    
    async def batch_optimize(
        self,
        contents: List[Dict[str, Any]],
        optimization_type: str = "workpaper"
    ) -> List[OptimizationResult]:
        """
        批量优化
        
        Args:
            contents: 内容列表
            optimization_type: 优化类型
            
        Returns:
            优化结果列表
        """
        results = []
        
        for item in contents:
            try:
                result = await self.optimize_content(
                    content=item.get("content", ""),
                    optimization_type=optimization_type,
                    context=item.get("context")
                )
                results.append(result)
            except Exception as e:
                logger.error(f"批量优化失败: {e}")
        
        return results


class ComplianceChecker:
    """法规合规性检查器"""
    
    def __init__(self, llm_adapter: LLMAdapter):
        """
        初始化合规性检查器
        
        Args:
            llm_adapter: LLM适配器
        """
        self.llm_adapter = llm_adapter
    
    async def check(
        self,
        content: str,
        regulations: List[str]
    ) -> ComplianceResult:
        """
        检查合规性
        
        Args:
            content: 待检查内容
            regulations: 法规列表
            
        Returns:
            检查结果
        """
        verification = await self.llm_adapter.verify_compliance(
            content=content,
            regulations=regulations
        )
        
        return ComplianceResult(
            is_compliant=verification.get("is_compliant", True),
            violations=verification.get("violations", []),
            suggestions=verification.get("suggestions", []),
            verified_at=datetime.utcnow()
        )
    
    async def check_batch(
        self,
        items: List[Dict[str, Any]]
    ) -> List[ComplianceResult]:
        """
        批量检查
        
        Args:
            items: 检查项列表
            
        Returns:
            检查结果列表
        """
        results = []
        
        for item in items:
            try:
                result = await self.check(
                    content=item.get("content", ""),
                    regulations=item.get("regulations", [])
                )
                results.append(result)
            except Exception as e:
                logger.error(f"批量检查失败: {e}")
        
        return results
