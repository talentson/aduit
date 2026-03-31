from typing import Dict, List, Optional
from dataclasses import dataclass


@dataclass
class PromptTemplate:
    name: str
    template: str
    description: str
    variables: List[str]


class AuditPromptTemplates:
    """审计专用Prompt模板库"""
    
    TEMPLATES = {
        "issue_analysis": PromptTemplate(
            name="issue_analysis",
            template="""你是一位经验丰富的审计专家。请根据以下审计问题进行分析：

问题描述：{issue_description}
问题类别：{issue_category}
严重程度：{severity}
涉及金额：{amount}

相关法规：
{regulations}

相关案例：
{cases}

请提供：
1. 问题定性分析
2. 法规依据引用
3. 处理建议
4. 风险评估""",
            description="审计问题分析",
            variables=["issue_description", "issue_category", "severity", "amount", "regulations", "cases"]
        ),
        
        "regulation_search": PromptTemplate(
            name="regulation_search",
            template="""请根据以下关键词搜索相关法规：

搜索关键词：{keywords}
法规模板：{category}
法规状态：{status} (有效/废止/修订)

搜索结果：
{results}

请判断这些法规是否适用于以下审计场景：
{audit_context}

并说明具体适用条款和理由。""",
            description="法规智能检索",
            variables=["keywords", "category", "status", "results", "audit_context"]
        ),
        
        "similar_case_matching": PromptTemplate(
            name="similar_case_matching",
            template="""请在审计案例库中查找与当前问题相似的历史案例：

当前问题特征：
{current_features}

历史案例：
{history_cases}

请分析：
1. 最相似案例的详情
2. 当年处理方式
3. 对当前审计的启示
4. 风险相似度评估""",
            description="相似案例匹配",
            variables=["current_features", "history_cases"]
        ),
        
        "evidence_requirement": PromptTemplate(
            name="evidence_requirement",
            template="""请分析以下审计发现所需的审计证据：

审计发现：{finding}
问题性质：{nature}

请提供：
1. 必需的审计证据类型
2. 证据获取方法
3. 关键审计程序
4. 可能的取证困难及建议""",
            description="审计证据要求",
            variables=["finding", "nature"]
        ),
        
        "rectification_suggestion": PromptTemplate(
            name="rectification_suggestion",
            template="""请为以下审计问题提供整改建议：

问题：{issue}
原因分析：{cause}
责任单位：{responsibility}

相关法规：{regulations}

请提供整改建议：
1. 整改措施
2. 整改时限建议
3. 责任追究建议
4. 长效机制建议""",
            description="整改建议生成",
            variables=["issue", "cause", "responsibility", "regulations"]
        ),
        
        "risk_assessment": PromptTemplate(
            name="risk_assessment",
            template="""请对以下审计事项进行风险评估：

事项描述：{description}
涉及金额：{amount}
影响范围：{impact_scope}

相关历史案例：{cases}

请评估：
1. 风险等级（高/中/低）
2. 风险因素分析
3. 可能产生的影响
4. 建议关注重点""",
            description="风险评估",
            variables=["description", "amount", "impact_scope", "cases"]
        ),
        
        "audit_conclusion": PromptTemplate(
            name="audit_conclusion",
            template="""请根据以下审计工作底稿生成审计结论：

审计发现：{findings}
审计意见：{opinion}
整改情况：{rectification}

请生成正式审计结论，包括：
1. 审计评价
2. 主要问题
3. 审计建议
4. 整改要求""",
            description="审计结论生成",
            variables=["findings", "opinion", "rectification"]
        )
    }
    
    @classmethod
    def get_template(cls, name: str) -> Optional[PromptTemplate]:
        return cls.TEMPLATES.get(name)
    
    @classmethod
    def format_prompt(cls, name: str, **kwargs) -> str:
        template = cls.get_template(name)
        if not template:
            return ""
        
        return template.template.format(**kwargs)
    
    @classmethod
    def list_templates(cls) -> List[str]:
        return list(cls.TEMPLATES.keys())


class ContextCompressor:
    """上下文压缩器 - 减少token使用同时保留关键信息"""
    
    @staticmethod
    def compress_regulation(regulation: Dict) -> str:
        name = regulation.get("name", "")
        content = regulation.get("content", "")
        key_points = regulation.get("key_points", [])
        
        compressed = f"【{name}】\n"
        if key_points:
            compressed += f"要点: {', '.join(key_points[:3])}\n"
        compressed += f"内容摘要: {content[:200]}..."
        
        return compressed
    
    @staticmethod
    def compress_issue(issue: Dict) -> str:
        category = issue.get("category", "")
        description = issue.get("description", "")
        severity = issue.get("severity", "")
        
        compressed = f"【{category}】[{severity}]\n"
        compressed += f"描述: {description[:150]}..."
        
        return compressed
    
    @staticmethod
    def compress_case(case: Dict) -> Dict:
        return {
            "title": case.get("title", ""),
            "summary": case.get("summary", "")[:200],
            "outcome": case.get("outcome", ""),
            "year": case.get("year", "")
        }
    
    @classmethod
    def compress_results(cls, results: List[Dict], max_items: int = 10) -> List[Dict]:
        compressed = []
        for item in results[:max_items]:
            item_type = item.get("category", item.get("metadata", {}).get("type", ""))
            
            if "法规" in item_type:
                compressed.append(cls.compress_regulation(item))
            elif "问题" in item_type:
                compressed.append(cls.compress_issue(item))
            elif "案例" in item_type:
                compressed.append(cls.compress_case(item))
            else:
                compressed.append(item.get("content", "")[:150])
        
        return compressed