"""
多模型融合分析模块
实现规则引擎、机器学习模型和大语言模型的融合分析
"""

import asyncio
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Callable
from enum import Enum

from app.core.logger import logger


class ModelType(Enum):
    """模型类型"""
    RULE_BASED = "rule_based"
    ML_MODEL = "ml_model"
    LLM_MODEL = "llm_model"
    STATISTICAL = "statistical"


@dataclass
class ModelResult:
    """模型分析结果"""
    model_type: ModelType
    model_name: str
    issues: List[Dict[str, Any]]
    confidence: float
    processing_time: float
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class FusedResult:
    """融合后的结果"""
    issues: List[Dict[str, Any]]
    overall_confidence: float
    model_contributions: Dict[str, float]
    explanation: str
    processing_time: float


class ModelAnalyzer:
    """单个模型分析器基类"""
    
    def __init__(self, model_type: ModelType, model_name: str):
        self.model_type = model_type
        self.model_name = model_name
    
    async def analyze(self, data: Dict[str, Any], context: Optional[Dict[str, Any]] = None) -> ModelResult:
        """执行分析"""
        raise NotImplementedError


class RuleBasedAnalyzer(ModelAnalyzer):
    """规则引擎分析器"""
    
    def __init__(self, rules: List[Dict[str, Any]]):
        super().__init__(ModelType.RULE_BASED, "rule_engine")
        self.rules = rules
    
    async def analyze(self, data: Dict[str, Any], context: Optional[Dict[str, Any]] = None) -> ModelResult:
        """基于规则的分析"""
        start_time = time.time()
        issues = []
        
        text = data.get("text", "")
        
        for rule in self.rules:
            # 检查关键词匹配
            keywords = rule.get("keywords", [])
            matched_keywords = [kw for kw in keywords if kw in text]
            
            if matched_keywords:
                issues.append({
                    "rule_id": rule.get("id"),
                    "category": rule.get("category"),
                    "severity": rule.get("severity"),
                    "description": f"发现关键词: {', '.join(matched_keywords)}",
                    "matched_keywords": matched_keywords,
                    "regulations": rule.get("regulations", []),
                    "suggestion": rule.get("suggestion", "")
                })
        
        processing_time = time.time() - start_time
        confidence = 0.9 if issues else 0.5  # 规则匹配置信度较高
        
        return ModelResult(
            model_type=self.model_type,
            model_name=self.model_name,
            issues=issues,
            confidence=confidence,
            processing_time=processing_time
        )


class StatisticalAnalyzer(ModelAnalyzer):
    """统计分析器"""
    
    def __init__(self):
        super().__init__(ModelType.STATISTICAL, "statistical")
    
    async def analyze(self, data: Dict[str, Any], context: Optional[Dict[str, Any]] = None) -> ModelResult:
        """统计分析"""
        start_time = time.time()
        issues = []
        
        # 提取数值数据
        amounts = data.get("amounts", [])
        if amounts:
            import numpy as np
            
            amounts_np = np.array(amounts)
            mean = np.mean(amounts_np)
            std = np.std(amounts_np)
            
            # 检测异常值（Z-score > 3）
            z_scores = np.abs((amounts_np - mean) / std) if std > 0 else np.zeros_like(amounts_np)
            anomalies = amounts_np[z_scores > 3]
            
            for amount in anomalies:
                issues.append({
                    "category": "金额异常",
                    "severity": "重要",
                    "description": f"金额 {amount:.2f} 偏离均值较大（Z-score > 3）",
                    "amount": float(amount),
                    "mean": float(mean),
                    "std": float(std)
                })
        
        processing_time = time.time() - start_time
        confidence = 0.7 if issues else 0.5
        
        return ModelResult(
            model_type=self.model_type,
            model_name=self.model_name,
            issues=issues,
            confidence=confidence,
            processing_time=processing_time
        )


class LLMAnalyzer(ModelAnalyzer):
    """大语言模型分析器"""
    
    def __init__(self, llm_client: Any):
        super().__init__(ModelType.LLM_MODEL, "llm")
        self.llm_client = llm_client
    
    async def analyze(self, data: Dict[str, Any], context: Optional[Dict[str, Any]] = None) -> ModelResult:
        """LLM分析"""
        start_time = time.time()
        issues = []
        
        try:
            # 构建分析提示
            text = data.get("text", "")
            prompt = f"""请分析以下审计文本，识别可能存在的问题：

{text}

请以JSON格式返回分析结果，包括：
1. 问题类别
2. 严重程度（重大/重要/一般）
3. 问题描述
4. 相关法规
5. 改进建议
"""
            
            # 调用LLM（这里使用模拟响应）
            # response = await self.llm_client.chat(prompt)
            
            # 模拟响应
            if "虚列" in text or "套取" in text:
                issues.append({
                    "category": "财务违规",
                    "severity": "重大",
                    "description": "LLM检测到可能的财务违规行为",
                    "regulations": ["《财政违法行为处罚处分条例》"],
                    "suggestion": "建议进一步核实相关凭证和资金流向"
                })
            
            confidence = 0.85
            
        except Exception as e:
            logger.error(f"LLM分析失败: {e}")
            confidence = 0.3
        
        processing_time = time.time() - start_time
        
        return ModelResult(
            model_type=self.model_type,
            model_name=self.model_name,
            issues=issues,
            confidence=confidence,
            processing_time=processing_time
        )


class FusionStrategy:
    """融合策略"""
    
    @staticmethod
    def weighted_fusion(results: List[ModelResult], weights: Optional[Dict[ModelType, float]] = None) -> FusedResult:
        """加权融合"""
        if weights is None:
            weights = {
                ModelType.RULE_BASED: 0.4,
                ModelType.STATISTICAL: 0.2,
                ModelType.LLM_MODEL: 0.3,
                ModelType.ML_MODEL: 0.1
            }
        
        all_issues = []
        total_confidence = 0.0
        total_weight = 0.0
        contributions = {}
        total_time = 0.0
        
        for result in results:
            weight = weights.get(result.model_type, 0.1)
            weighted_confidence = result.confidence * weight
            
            total_confidence += weighted_confidence
            total_weight += weight
            total_time += result.processing_time
            
            contributions[result.model_name] = weighted_confidence
            
            # 为每个问题添加来源信息
            for issue in result.issues:
                issue_copy = issue.copy()
                issue_copy["source_model"] = result.model_name
                issue_copy["model_confidence"] = result.confidence
                all_issues.append(issue_copy)
        
        overall_confidence = total_confidence / total_weight if total_weight > 0 else 0.0
        
        # 去重和排序
        unique_issues = FusionStrategy._deduplicate_issues(all_issues)
        sorted_issues = sorted(unique_issues, key=lambda x: x.get("model_confidence", 0), reverse=True)
        
        # 生成解释
        explanation = FusionStrategy._generate_explanation(results, contributions)
        
        return FusedResult(
            issues=sorted_issues,
            overall_confidence=overall_confidence,
            model_contributions=contributions,
            explanation=explanation,
            processing_time=total_time
        )
    
    @staticmethod
    def voting_fusion(results: List[ModelResult], threshold: int = 2) -> FusedResult:
        """投票融合"""
        issue_votes: Dict[str, List[Dict[str, Any]]] = {}
        total_time = 0.0
        
        for result in results:
            total_time += result.processing_time
            
            for issue in result.issues:
                # 使用类别作为投票键
                key = issue.get("category", "unknown")
                if key not in issue_votes:
                    issue_votes[key] = []
                
                issue_copy = issue.copy()
                issue_copy["source_model"] = result.model_name
                issue_votes[key].append(issue_copy)
        
        # 只保留投票数超过阈值的问题
        final_issues = []
        contributions = {}
        
        for category, votes in issue_votes.items():
            if len(votes) >= threshold:
                # 合并投票结果
                merged_issue = votes[0].copy()
                merged_issue["vote_count"] = len(votes)
                merged_issue["voting_models"] = [v["source_model"] for v in votes]
                final_issues.append(merged_issue)
                
                for vote in votes:
                    model = vote["source_model"]
                    contributions[model] = contributions.get(model, 0) + 1
        
        overall_confidence = len(final_issues) / max(len(issue_votes), 1)
        explanation = f"投票融合：{len(final_issues)} 个问题获得 {threshold} 票以上支持"
        
        return FusedResult(
            issues=final_issues,
            overall_confidence=overall_confidence,
            model_contributions=contributions,
            explanation=explanation,
            processing_time=total_time
        )
    
    @staticmethod
    def _deduplicate_issues(issues: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """去重"""
        seen = set()
        unique = []
        
        for issue in issues:
            # 使用类别和描述作为唯一键
            key = (issue.get("category", ""), issue.get("description", "")[:50])
            
            if key not in seen:
                seen.add(key)
                unique.append(issue)
        
        return unique
    
    @staticmethod
    def _generate_explanation(results: List[ModelResult], contributions: Dict[str, float]) -> str:
        """生成解释"""
        lines = ["多模型融合分析结果："]
        
        for result in results:
            lines.append(f"- {result.model_name}: 发现 {len(result.issues)} 个问题，置信度 {result.confidence:.2f}")
        
        lines.append(f"\n总体置信度基于各模型贡献加权计算。")
        
        return "\n".join(lines)


class MultiModelAnalyzer:
    """多模型融合分析器"""
    
    def __init__(self, rules: Optional[List[Dict[str, Any]]] = None, llm_client: Any = None):
        """初始化多模型分析器"""
        self.analyzers: List[ModelAnalyzer] = []
        self._executor = ThreadPoolExecutor(max_workers=4)
        
        # 添加规则分析器
        if rules:
            self.analyzers.append(RuleBasedAnalyzer(rules))
        
        # 添加统计分析器
        self.analyzers.append(StatisticalAnalyzer())
        
        # 添加LLM分析器
        if llm_client:
            self.analyzers.append(LLMAnalyzer(llm_client))
    
    def add_analyzer(self, analyzer: ModelAnalyzer):
        """添加分析器"""
        self.analyzers.append(analyzer)
    
    async def analyze(
        self,
        data: Dict[str, Any],
        context: Optional[Dict[str, Any]] = None,
        fusion_strategy: str = "weighted"
    ) -> FusedResult:
        """执行多模型分析
        
        Args:
            data: 待分析数据
            context: 上下文信息
            fusion_strategy: 融合策略（weighted/voting）
            
        Returns:
            融合后的分析结果
        """
        start_time = time.time()
        
        # 并行执行所有分析器
        tasks = [analyzer.analyze(data, context) for analyzer in self.analyzers]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # 过滤异常结果
        valid_results = [r for r in results if isinstance(r, ModelResult)]
        
        # 记录异常
        for i, r in enumerate(results):
            if isinstance(r, Exception):
                logger.error(f"分析器 {self.analyzers[i].model_name} 执行失败: {r}")
        
        # 融合结果
        if fusion_strategy == "voting":
            fused = FusionStrategy.voting_fusion(valid_results)
        else:
            fused = FusionStrategy.weighted_fusion(valid_results)
        
        total_time = time.time() - start_time
        logger.info(f"多模型分析完成，耗时 {total_time:.2f}秒，发现 {len(fused.issues)} 个问题")
        
        return fused
    
    def get_analyzer_info(self) -> List[Dict[str, Any]]:
        """获取分析器信息"""
        return [
            {
                "type": analyzer.model_type.value,
                "name": analyzer.model_name
            }
            for analyzer in self.analyzers
        ]


# 默认规则集
DEFAULT_RULES = [
    {
        "id": "R001",
        "category": "财务违规",
        "keywords": ["虚列支出", "套取资金", "虚报冒领", "虚假发票"],
        "severity": "重大",
        "regulations": ["《财政违法行为处罚处分条例》第六条"],
        "suggestion": "追回违规资金，追究相关人员责任"
    },
    {
        "id": "R002",
        "category": "预算管理",
        "keywords": ["超预算", "无预算支出", "预算调整不规范"],
        "severity": "重要",
        "regulations": ["《预算法》"],
        "suggestion": "规范预算管理，严格执行预算审批程序"
    },
    {
        "id": "R003",
        "category": "采购违规",
        "keywords": ["规避招标", "串通投标", "虚假招标"],
        "severity": "重大",
        "regulations": ["《政府采购法》"],
        "suggestion": "重新组织采购，追究相关人员责任"
    }
]


# 全局多模型分析器实例
multi_model_analyzer = MultiModelAnalyzer(rules=DEFAULT_RULES)
