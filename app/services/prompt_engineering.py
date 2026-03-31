"""
增强版审计提示词管理系统
提供提示词模板库、自动优化、版本控制和效果评估
"""

import json
import time
import hashlib
import threading
from typing import Any, Dict, List, Optional, Callable
from dataclasses import dataclass, field
from enum import Enum
from datetime import datetime
import re

from app.core.logger import logger


class PromptType(str, Enum):
    """提示词类型"""
    AUDIT_ANALYSIS = "audit_analysis"
    ISSUE_IDENTIFICATION = "issue_identification"
    REGULATION_MATCHING = "regulation_matching"
    CASE_RETRIEVAL = "case_retrieval"
    RISK_ASSESSMENT = "risk_assessment"
    SUGGESTION_GENERATION = "suggestion_generation"
    REPORT_GENERATION = "report_generation"
    KNOWLEDGE_QA = "knowledge_qa"
    ENTITY_EXTRACTION = "entity_extraction"
    RELATION_EXTRACTION = "relation_extraction"


class AuditScene(str, Enum):
    """审计场景"""
    FINANCIAL_AUDIT = "financial_audit"
    COMPLIANCE_AUDIT = "compliance_audit"
    IT_AUDIT = "it_audit"
    PERFORMANCE_AUDIT = "performance_audit"
    SPECIAL_AUDIT = "special_audit"
    INVESTIGATION = "investigation"


@dataclass
class PromptTemplate:
    """提示词模板"""
    id: str
    name: str
    type: PromptType
    scene: AuditScene
    content: str
    description: str = ""
    variables: List[str] = field(default_factory=list)
    examples: List[Dict[str, str]] = field(default_factory=list)
    version: str = "1.0.0"
    author: str = "system"
    created_at: str = ""
    updated_at: str = ""
    usage_count: int = 0
    avg_rating: float = 0.0
    is_active: bool = True
    tags: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class PromptVersion:
    """提示词版本"""
    version: str
    content: str
    changelog: str = ""
    author: str = "system"
    created_at: str = ""
    rating: float = 0.0
    usage_count: int = 0


@dataclass
class PromptEvaluation:
    """提示词评估结果"""
    prompt_id: str
    version: str
    accuracy: float = 0.0
    relevance: float = 0.0
    coherence: float = 0.0
    efficiency: float = 0.0
    overall_score: float = 0.0
    feedback: str = ""
    evaluated_at: str = ""


class PromptTemplateLibrary:
    """提示词模板库"""

    def __init__(self):
        self.templates: Dict[str, PromptTemplate] = {}
        self.versions: Dict[str, List[PromptVersion]] = {}
        self.evaluations: Dict[str, List[PromptEvaluation]] = {}
        self._lock = threading.Lock()
        self._initialize_default_templates()

    def _initialize_default_templates(self):
        """初始化默认模板"""
        default_templates = [
            self._create_audit_analysis_template(),
            self._create_issue_identification_template(),
            self._create_regulation_matching_template(),
            self._create_case_retrieval_template(),
            self._create_risk_assessment_template(),
            self._create_suggestion_generation_template(),
            self._create_report_generation_template(),
            self._create_entity_extraction_template(),
        ]

        for template in default_templates:
            self.add_template(template)

    def _create_audit_analysis_template(self) -> PromptTemplate:
        return PromptTemplate(
            id="tpl_audit_analysis_v1",
            name="审计分析模板",
            type=PromptType.AUDIT_ANALYSIS,
            scene=AuditScene.FINANCIAL_AUDIT,
            content="""你是一名资深审计专家，负责分析审计资料并识别违规问题。

## 审计项目信息
- 项目名称：{project_name}
- 被审计单位：{audit_target}
- 审计期间：{audit_period}

## 审计资料
{document_content}

## 审计要求
1. 仔细阅读审计资料，识别所有潜在的违规问题
2. 对每个问题，提供：
   - 问题描述
   - 涉及金额（如适用）
   - 违反的具体法规条款
   - 问题严重程度（重大/重要/一般）
   - 整改建议
3. 按照问题严重程度从高到低排序
4. 给出综合评价和风险提示

请用JSON格式输出分析结果。""",
            description="通用的审计分析提示词模板",
            variables=["project_name", "audit_target", "audit_period", "document_content"],
            examples=[
                {
                    "input": "某县财政局2021年虚列支出1200万元...",
                    "output": "[识别出虚列支出、违规发放津补贴等问题]"
                }
            ],
            version="1.0.0",
            created_at=datetime.now().isoformat(),
            tags=["审计分析", "通用", "财务审计"]
        )

    def _create_issue_identification_template(self) -> PromptTemplate:
        return PromptTemplate(
            id="tpl_issue_id_v1",
            name="问题识别模板",
            type=PromptType.ISSUE_IDENTIFICATION,
            scene=AuditScene.COMPLIANCE_AUDIT,
            content="""你是一个专业的审计问题识别助手。

## 上下文信息
- 审计类型：{audit_type}
- 重点关注领域：{focus_areas}

## 待分析内容
{content_to_analyze}

## 已知问题类型
{known_issue_types}

## 输出要求
请从内容中识别所有符合以下特征的问题：
1. 违反法规制度的行为
2. 不符合财务规范的操作
3. 违反中央八项规定精神的情况
4. 存在风险的决策或行为

对每个识别出的问题，请提供：
- 问题类别
- 具体描述
- 证据摘要
- 建议的处理方式

输出格式：JSON数组""",
            description="专门用于识别审计问题的提示词模板",
            variables=["audit_type", "focus_areas", "content_to_analyze", "known_issue_types"],
            version="1.0.0",
            created_at=datetime.now().isoformat(),
            tags=["问题识别", "合规审计"]
        )

    def _create_regulation_matching_template(self) -> PromptTemplate:
        return PromptTemplate(
            id="tpl_reg_match_v1",
            name="法规匹配模板",
            type=PromptType.REGULATION_MATCHING,
            scene=AuditScene.FINANCIAL_AUDIT,
            content="""你是一个专业的法规匹配助手。

## 问题描述
{issue_description}

## 已知的相关法规
{available_regulations}

## 审计场景
{audit_scene}

## 任务
根据问题描述，从可用法规中选择最相关的法规条款，并解释匹配理由。

## 输出格式
```json
{
  "matched_regulations": [
    {
      "regulation_name": "法规名称",
      "article": "具体条款",
      "match_reason": "匹配理由",
      "applicability_score": 0.0-1.0
    }
  ],
  "analysis": "综合分析"
}
```""",
            description="用于将审计问题与相关法规进行匹配的提示词模板",
            variables=["issue_description", "available_regulations", "audit_scene"],
            version="1.0.0",
            created_at=datetime.now().isoformat(),
            tags=["法规匹配", "法务"]
        )

    def _create_case_retrieval_template(self) -> PromptTemplate:
        return PromptTemplate(
            id="tpl_case_ret_v1",
            name="案例检索模板",
            type=PromptType.CASE_RETRIEVAL,
            scene=AuditScene.SPECIAL_AUDIT,
            content="""你是一个审计案例检索助手。

## 当前审计问题
{current_issue}

## 问题特征
- 行业领域：{industry}
- 问题类型：{issue_category}
- 涉及金额：{amount_range}

## 任务
在知识库中检索与当前问题最相似的历史审计案例。

## 输出要求
对每个检索到的案例，提供：
- 案例名称
- 相似点
- 处理结果
- 可借鉴经验

输出格式：JSON数组""",
            description="用于检索相似审计案例的提示词模板",
            variables=["current_issue", "industry", "issue_category", "amount_range"],
            version="1.0.0",
            created_at=datetime.now().isoformat(),
            tags=["案例检索", "经验借鉴"]
        )

    def _create_risk_assessment_template(self) -> PromptTemplate:
        return PromptTemplate(
            id="tpl_risk_assess_v1",
            name="风险评估模板",
            type=PromptType.RISK_ASSESSMENT,
            scene=AuditScene.PERFORMANCE_AUDIT,
            content="""你是一个风险评估专家。

## 已识别的审计问题
{identified_issues}

## 被审计单位背景
{entity_background}

## 任务
对已识别的问题进行风险评估，包括：
1. 风险等级（高/中/低）
2. 风险因素分析
3. 潜在后果
4. 风险应对建议

## 输出格式
```json
{
  "overall_risk_level": "高/中/低",
  "risk_items": [
    {
      "issue": "问题描述",
      "risk_level": "高/中/低",
      "risk_factors": ["风险因素"],
      "potential_consequences": ["潜在后果"],
      "mitigation_suggestions": ["缓解建议"]
    }
  ]
}
```""",
            description="用于审计风险评估的提示词模板",
            variables=["identified_issues", "entity_background"],
            version="1.0.0",
            created_at=datetime.now().isoformat(),
            tags=["风险评估", "风险管理"]
        )

    def _create_suggestion_generation_template(self) -> PromptTemplate:
        return PromptTemplate(
            id="tpl_suggest_v1",
            name="整改建议生成模板",
            type=PromptType.SUGGESTION_GENERATION,
            scene=AuditScene.FINANCIAL_AUDIT,
            content="""你是一个审计整改建议专家。

## 审计发现问题
{issues}

## 适用法规
{applicable_regulations}

## 整改要求
针对每个问题，提供：
1. 立即整改措施
2. 长效机制建议
3. 责任部门建议
4. 整改进度要求

## 输出格式
```json
{
  "suggestions": [
    {
      "issue": "对应的问题",
      "immediate_actions": ["立即整改措施"],
      "long_term_measures": ["长效机制"],
      "responsible_department": "责任部门",
      "timeline": "整改进度要求"
    }
  ]
}
```""",
            description="用于生成审计整改建议的提示词模板",
            variables=["issues", "applicable_regulations"],
            version="1.0.0",
            created_at=datetime.now().isoformat(),
            tags=["整改建议", "审计整改"]
        )

    def _create_report_generation_template(self) -> PromptTemplate:
        return PromptTemplate(
            id="tpl_report_gen_v1",
            name="审计报告生成模板",
            type=PromptType.REPORT_GENERATION,
            scene=AuditScene.FINANCIAL_AUDIT,
            content="""你是一个专业的审计报告撰写专家。

## 报告信息
- 报告类型：{report_type}
- 被审计单位：{audit_target}
- 审计期间：{audit_period}
- 审计机构：{audit_organization}

## 审计发现
{audit_findings}

## 统计数据
{statistics}

## 任务
撰写一份完整的审计报告，包括：
1. 报告摘要
2. 基本情况
3. 审计评价
4. 主要问题（分项详述）
5. 整改建议
6. 附件清单

请使用正式的公文写作风格，保持客观、准确、严谨。""",
            description="用于生成完整审计报告的提示词模板",
            variables=["report_type", "audit_target", "audit_period", "audit_organization", "audit_findings", "statistics"],
            version="1.0.0",
            created_at=datetime.now().isoformat(),
            tags=["报告生成", "文档撰写"]
        )

    def _create_entity_extraction_template(self) -> PromptTemplate:
        return PromptTemplate(
            id="tpl_entity_ext_v1",
            name="实体抽取模板",
            type=PromptType.ENTITY_EXTRACTION,
            scene=AuditScene.IT_AUDIT,
            content="""你是一个信息抽取专家。

## 待抽取文本
{input_text}

## 目标实体类型
{entity_types}

## 任务
从文本中抽取指定类型的实体。

## 实体类型定义
{entity_definitions}

## 输出格式
```json
{
  "entities": [
    {
      "text": "实体文本",
      "type": "实体类型",
      "start_position": 0,
      "end_position": 10,
      "confidence": 0.95
    }
  ]
}
```""",
            description="用于从审计文档中抽取实体的提示词模板",
            variables=["input_text", "entity_types", "entity_definitions"],
            version="1.0.0",
            created_at=datetime.now().isoformat(),
            tags=["实体抽取", "信息抽取"]
        )

    def add_template(self, template: PromptTemplate) -> bool:
        """添加模板"""
        with self._lock:
            if template.id in self.templates:
                return False

            template.created_at = datetime.now().isoformat()
            template.updated_at = datetime.now().isoformat()
            self.templates[template.id] = template
            self.versions[template.id] = [PromptVersion(
                version=template.version,
                content=template.content,
                created_at=template.created_at
            )]
            return True

    def get_template(self, template_id: str) -> Optional[PromptTemplate]:
        """获取模板"""
        return self.templates.get(template_id)

    def get_templates_by_type(self, prompt_type: PromptType) -> List[PromptTemplate]:
        """按类型获取模板"""
        return [t for t in self.templates.values() if t.type == prompt_type and t.is_active]

    def get_templates_by_scene(self, scene: AuditScene) -> List[PromptTemplate]:
        """按场景获取模板"""
        return [t for t in self.templates.values() if t.scene == scene and t.is_active]

    def update_template(self, template_id: str, updates: Dict[str, Any]) -> bool:
        """更新模板"""
        with self._lock:
            if template_id not in self.templates:
                return False

            template = self.templates[template_id]

            for key, value in updates.items():
                if hasattr(template, key):
                    setattr(template, key, value)

            template.updated_at = datetime.now().isoformat()

            new_version = PromptVersion(
                version=template.version,
                content=template.content,
                created_at=datetime.now().isoformat()
            )
            self.versions[template_id].append(new_version)

            return True

    def delete_template(self, template_id: str) -> bool:
        """删除模板"""
        with self._lock:
            if template_id in self.templates:
                self.templates[template_id].is_active = False
                return True
            return False

    def search_templates(self, query: str) -> List[PromptTemplate]:
        """搜索模板"""
        query_lower = query.lower()
        results = []
        for template in self.templates.values():
            if (query_lower in template.name.lower() or
                query_lower in template.description.lower() or
                any(query_lower in tag.lower() for tag in template.tags)):
                results.append(template)
        return results


class PromptOptimizer:
    """提示词优化器"""

    def __init__(self, library: PromptTemplateLibrary):
        self.library = library

    def optimize_prompt(
        self,
        base_template_id: str,
        optimization_goals: List[str],
        sample_inputs: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """优化提示词"""
        base_template = self.library.get_template(base_template_id)
        if not base_template:
            return {"success": False, "error": "模板不存在"}

        original_outputs = []
        for sample in sample_inputs:
            filled = self._fill_template(base_template.content, sample)
            original_outputs.append(filled)

        optimizations_applied = []

        if "clarity" in optimization_goals:
            optimized_content = self._improve_clarity(base_template.content)
            optimizations_applied.append("clarity")

        if "structure" in optimization_goals:
            optimized_content = self._improve_structure(base_template.content)
            optimizations_applied.append("structure")

        if "examples" in optimization_goals:
            optimized_content = self._add_examples(base_template.content, sample_inputs[:2])
            optimizations_applied.append("examples")

        if "constraints" in optimization_goals:
            optimized_content = self._add_constraints(base_template.content)
            optimizations_applied.append("constraints")

        return {
            "success": True,
            "original_template": base_template.content,
            "optimized_content": optimized_content,
            "optimizations_applied": optimizations_applied,
            "estimated_improvement": "10-30%"
        }

    def _fill_template(self, template: str, variables: Dict[str, Any]) -> str:
        """填充模板变量"""
        result = template
        for key, value in variables.items():
            placeholder = "{" + key + "}"
            if placeholder in result:
                result = result.replace(placeholder, str(value))
        return result

    def _improve_clarity(self, content: str) -> str:
        """提高清晰度"""
        content = re.sub(r'\s+', ' ', content)
        content = re.sub(r'([，。；、])(\S)', r'\1 \2', content)

        if '##' not in content:
            lines = content.split('\n')
            improved_lines = []
            for line in lines:
                if len(line) > 80 and '：' not in line:
                    line = line[:80] + '...'
                improved_lines.append(line)
            content = '\n'.join(improved_lines)

        return content

    def _improve_structure(self, content: str) -> str:
        """改进结构"""
        sections = []

        if '##' not in content:
            parts = content.split('\n\n')
            for i, part in enumerate(parts):
                if part.strip():
                    sections.append(f"## 部分 {i+1}\n{part.strip()}")
            content = '\n\n'.join(sections)

        if '## 输出格式' not in content and '输出格式' in content:
            content = content.replace('输出格式', '## 输出格式\n输出格式')

        return content

    def _add_examples(self, content: str, examples: List[Dict[str, Any]]) -> str:
        """添加示例"""
        if not examples:
            return content

        example_section = "\n\n## 示例\n"
        for i, example in enumerate(examples, 1):
            if isinstance(example, dict) and 'input' in example:
                example_section += f"示例{i}:\n输入: {example['input'][:200]}...\n"
                if 'output' in example:
                    example_section += f"输出: {example['output'][:200]}...\n\n"

        if '## 示例' in content:
            content = re.sub(r'## 示例.*?(?=\n##|\Z)', example_section.strip(), content, flags=re.DOTALL)
        else:
            content += example_section

        return content

    def _add_constraints(self, content: str) -> str:
        """添加约束条件"""
        constraints = """

## 约束条件
- 请严格按照指定格式输出
- 不要添加任何解释性文字
- 确保输出的JSON格式有效"""
        content += constraints
        return content


class PromptEngine:
    """提示词引擎"""

    def __init__(self):
        self.library = PromptTemplateLibrary()
        self.optimizer = PromptOptimizer(self.library)
        self._lock = threading.Lock()

    def render_prompt(
        self,
        template_id: str,
        variables: Dict[str, Any],
        enable_dynamic_optimization: bool = True
    ) -> str:
        """渲染提示词"""
        template = self.library.get_template(template_id)
        if not template:
            return f"错误：模板 {template_id} 不存在"

        with self._lock:
            template.usage_count += 1

        content = template.content

        for key, value in variables.items():
            placeholder = "{" + key + "}"
            if placeholder in content:
                content = content.replace(placeholder, str(value))

        if enable_dynamic_optimization:
            content = self._apply_dynamic_optimization(content, variables)

        return content

    def _apply_dynamic_optimization(self, content: str, variables: Dict[str, Any]) -> str:
        """应用动态优化"""
        content_length = len(content)

        if content_length > 4000:
            if '## 输出要求' not in content and '输出格式' in content:
                constraint = "\n\n注意：请简洁明了地回答，避免冗长描述。"
                content += constraint

        if '金额' in variables or 'amount' in str(variables).lower():
            if '金额' not in content:
                content += "\n\n注意：涉及金额时请明确单位（万元/亿元）。"

        return content

    def select_best_template(
        self,
        prompt_type: PromptType,
        scene: AuditScene,
        criteria: List[str] = None
    ) -> Optional[PromptTemplate]:
        """选择最佳模板"""
        templates = self.library.get_templates_by_type(prompt_type)

        if scene:
            scene_templates = self.library.get_templates_by_scene(scene)
            templates.extend(scene_templates)

        templates = list({t.id: t for t in templates}.values())

        if not templates:
            return None

        criteria = criteria or ["usage_count", "avg_rating"]
        templates.sort(
            key=lambda t: (
                t.usage_count if "usage_count" in criteria else 0,
                t.avg_rating if "avg_rating" in criteria else 0
            ),
            reverse=True
        )

        return templates[0]

    def evaluate_prompt(
        self,
        prompt_id: str,
        output_quality: Dict[str, float],
        feedback: str = ""
    ) -> PromptEvaluation:
        """评估提示词效果"""
        evaluation = PromptEvaluation(
            prompt_id=prompt_id,
            version=self.library.get_template(prompt_id).version if self.library.get_template(prompt_id) else "unknown",
            accuracy=output_quality.get("accuracy", 0.0),
            relevance=output_quality.get("relevance", 0.0),
            coherence=output_quality.get("coherence", 0.0),
            efficiency=output_quality.get("efficiency", 0.0),
            overall_score=sum(output_quality.values()) / len(output_quality) if output_quality else 0.0,
            feedback=feedback,
            evaluated_at=datetime.now().isoformat()
        )

        if prompt_id not in self.library.evaluations:
            self.library.evaluations[prompt_id] = []
        self.library.evaluations[prompt_id].append(evaluation)

        self._update_template_rating(prompt_id)

        return evaluation

    def _update_template_rating(self, prompt_id: str):
        """更新模板评分"""
        evaluations = self.library.evaluations.get(prompt_id, [])
        if evaluations:
            avg_rating = sum(e.overall_score for e in evaluations) / len(evaluations)
            template = self.library.get_template(prompt_id)
            if template:
                template.avg_rating = avg_rating


_prompt_engine: Optional[PromptEngine] = None


def get_prompt_engine() -> PromptEngine:
    """获取提示词引擎单例"""
    global _prompt_engine
    if _prompt_engine is None:
        _prompt_engine = PromptEngine()
    return _prompt_engine


def create_audit_prompt(
    audit_type: str,
    document_content: str,
    options: Optional[Dict[str, Any]] = None
) -> str:
    """快速创建审计提示词"""
    engine = get_prompt_engine()

    options = options or {}

    template_id = "tpl_audit_analysis_v1"
    if audit_type == "compliance":
        template_id = "tpl_issue_id_v1"
    elif audit_type == "risk":
        template_id = "tpl_risk_assess_v1"

    variables = {
        "project_name": options.get("project_name", "未命名项目"),
        "audit_target": options.get("audit_target", "未指定单位"),
        "audit_period": options.get("audit_period", "未指定期间"),
        "document_content": document_content[:4000]
    }

    return engine.render_prompt(template_id, variables)
