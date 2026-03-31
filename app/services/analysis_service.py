"""
智能分析服务
使用LLM分析文档内容,识别关键信息和潜在问题
"""

from typing import Dict, Any, List, Optional
from datetime import datetime

from app.adapters.llm_adapter import LLMAdapter
from app.core.logger import logger


class AnalysisResult:
    """分析结果"""
    
    def __init__(
        self,
        document_id: str,
        key_content: List[str],
        issues: List[Dict[str, Any]],
        risks: List[Dict[str, Any]],
        suggestions: List[str],
        analyzed_at: datetime
    ):
        self.document_id = document_id
        self.key_content = key_content
        self.issues = issues
        self.risks = risks
        self.suggestions = suggestions
        self.analyzed_at = analyzed_at
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "document_id": self.document_id,
            "key_content": self.key_content,
            "issues": self.issues,
            "risks": self.risks,
            "suggestions": self.suggestions,
            "analyzed_at": self.analyzed_at.isoformat()
        }


class AnalysisService:
    """智能分析服务"""
    
    def __init__(self, llm_adapter: LLMAdapter):
        """
        初始化分析服务
        
        Args:
            llm_adapter: LLM适配器
        """
        self.llm_adapter = llm_adapter
    
    async def analyze(
        self,
        document_path: str,
        document_id: str,
        content: str,
        knowledge_context: Optional[Dict[str, Any]] = None
    ) -> AnalysisResult:
        """
        分析文档内容
        
        Args:
            document_path: 文档路径
            document_id: 文档ID
            content: 文档内容
            knowledge_context: 知识库上下文
            
        Returns:
            分析结果
        """
        logger.info(f"开始分析文档: {document_id}")
        
        # 调用LLM分析
        analysis = await self.llm_adapter.analyze_document(
            content=content,
            knowledge_context=knowledge_context,
            analysis_type="audit_material"
        )
        
        # 提取关键内容
        key_content = self._extract_key_content(analysis)
        
        # 识别潜在问题
        issues = self._identify_issues(analysis)
        
        # 评估风险
        risks = self._assess_risks(analysis)
        
        # 生成建议
        suggestions = self._generate_suggestions(analysis)
        
        result = AnalysisResult(
            document_id=document_id,
            key_content=key_content,
            issues=issues,
            risks=risks,
            suggestions=suggestions,
            analyzed_at=datetime.utcnow()
        )
        
        logger.info(
            f"文档分析完成: {document_id}, "
            f"关键内容: {len(key_content)}, "
            f"问题: {len(issues)}, "
            f"风险: {len(risks)}"
        )
        
        return result
    
    def _extract_key_content(self, analysis: Dict[str, Any]) -> List[str]:
        """
        提取关键内容
        
        Args:
            analysis: 分析结果
            
        Returns:
            关键内容列表
        """
        key_content = []
        
        # 从分析结果中提取
        if "key_content" in analysis:
            if isinstance(analysis["key_content"], list):
                key_content.extend(analysis["key_content"])
            elif isinstance(analysis["key_content"], str):
                key_content.append(analysis["key_content"])
        
        # 如果有摘要
        if "summary" in analysis:
            key_content.append(f"摘要: {analysis['summary']}")
        
        # 如果有重点
        if "highlights" in analysis and isinstance(analysis["highlights"], list):
            key_content.extend(analysis["highlights"])
        
        # 如果没有提取到,使用默认
        if not key_content:
            key_content.append("未能提取关键内容")
        
        return key_content
    
    def _identify_issues(self, analysis: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        识别潜在问题
        
        Args:
            analysis: 分析结果
            
        Returns:
            问题列表
        """
        issues = []
        
        # 从分析结果中提取问题
        if "issues" in analysis and isinstance(analysis["issues"], list):
            for issue in analysis["issues"]:
                if isinstance(issue, dict):
                    issues.append({
                        "title": issue.get("title", "未命名问题"),
                        "description": issue.get("description", ""),
                        "severity": issue.get("severity", "medium"),
                        "category": issue.get("category", "general"),
                        "evidence": issue.get("evidence", "")
                    })
                elif isinstance(issue, str):
                    issues.append({
                        "title": issue,
                        "description": "",
                        "severity": "medium",
                        "category": "general",
                        "evidence": ""
                    })
        
        # 如果有潜在问题字段
        if "potential_issues" in analysis and isinstance(analysis["potential_issues"], list):
            for issue in analysis["potential_issues"]:
                issues.append({
                    "title": issue if isinstance(issue, str) else issue.get("title", ""),
                    "description": "",
                    "severity": "medium",
                    "category": "potential",
                    "evidence": ""
                })
        
        return issues
    
    def _assess_risks(self, analysis: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        评估风险
        
        Args:
            analysis: 分析结果
            
        Returns:
            风险列表
        """
        risks = []
        
        # 从分析结果中提取风险
        if "risks" in analysis and isinstance(analysis["risks"], list):
            for risk in analysis["risks"]:
                if isinstance(risk, dict):
                    risks.append({
                        "title": risk.get("title", "未命名风险"),
                        "description": risk.get("description", ""),
                        "level": risk.get("level", "medium"),
                        "impact": risk.get("impact", ""),
                        "mitigation": risk.get("mitigation", "")
                    })
                elif isinstance(risk, str):
                    risks.append({
                        "title": risk,
                        "description": "",
                        "level": "medium",
                        "impact": "",
                        "mitigation": ""
                    })
        
        # 如果有风险评估字段
        if "risk_assessment" in analysis and isinstance(analysis["risk_assessment"], list):
            for risk in analysis["risk_assessment"]:
                risks.append({
                    "title": risk if isinstance(risk, str) else risk.get("title", ""),
                    "description": "",
                    "level": "medium",
                    "impact": "",
                    "mitigation": ""
                })
        
        return risks
    
    def _generate_suggestions(self, analysis: Dict[str, Any]) -> List[str]:
        """
        生成建议
        
        Args:
            analysis: 分析结果
            
        Returns:
            建议列表
        """
        suggestions = []
        
        # 从分析结果中提取建议
        if "suggestions" in analysis and isinstance(analysis["suggestions"], list):
            suggestions.extend(analysis["suggestions"])
        
        # 如果有建议字段
        if "recommendations" in analysis and isinstance(analysis["recommendations"], list):
            suggestions.extend(analysis["recommendations"])
        
        # 如果有改进建议
        if "improvement_suggestions" in analysis and isinstance(analysis["improvement_suggestions"], list):
            suggestions.extend(analysis["improvement_suggestions"])
        
        return suggestions
    
    async def batch_analyze(
        self,
        documents: List[Dict[str, Any]],
        knowledge_context: Optional[Dict[str, Any]] = None
    ) -> List[AnalysisResult]:
        """
        批量分析文档
        
        Args:
            documents: 文档列表
            knowledge_context: 知识库上下文
            
        Returns:
            分析结果列表
        """
        results = []
        
        for doc in documents:
            try:
                result = await self.analyze(
                    document_path=doc.get("path", ""),
                    document_id=doc.get("id", ""),
                    content=doc.get("content", ""),
                    knowledge_context=knowledge_context
                )
                results.append(result)
            except Exception as e:
                logger.error(f"分析文档 {doc.get('id')} 失败: {e}")
        
        return results
