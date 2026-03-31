"""段落层审计任务服务 - 实现问答、法规推荐、问题摘要"""

from typing import List, Dict, Any, Optional
from dataclasses import dataclass, field

from app.core.logger import logger


@dataclass
class QAResult:
    """问答结果"""
    question: str
    answer: str
    confidence: float = 0.0
    sources: List[str] = field(default_factory=list)


@dataclass
class LegalRecommendation:
    """法规推荐结果"""
    issue: str
    regulations: List[Dict[str, str]] = field(default_factory=list)
    penalty_basis: str = ""
    confidence: float = 0.0


@dataclass
class IssueSummary:
    """审计问题摘要"""
    original_text: str
    summary: str = ""
    category: str = ""
    severity: str = "中"
    regulations: List[str] = field(default_factory=list)
    confidence: float = 0.0


class ParagraphLayerService:
    """段落层审计任务服务"""

    SEVERITY_KEYWORDS = {
        "高": ["重大", "严重", "特别", "巨额", "巨大"],
        "中": ["较大", "一定", "部分"],
        "低": ["轻微", "少量", "个别"]
    }

    CATEGORY_KEYWORDS = {
        "资金管理": ["资金", "拨款", "支出", "收入", "预算"],
        "采购管理": ["采购", "招标", "投标", "合同"],
        "资产管理": ["资产", "固定资产", "无形资产", "处置"],
        "财务管理": ["财务", "会计", "核算", "报表"],
        "内部控制": ["内控", "制度", "流程", "审批"]
    }

    def __init__(self, llm_service=None, knowledge_service=None):
        self.llm = llm_service
        self.knowledge = knowledge_service

    async def answer_question(
        self,
        question: str,
        context: Optional[str] = None
    ) -> QAResult:
        """回答审计相关问题"""
        knowledge_context = ""
        if self.knowledge:
            try:
                results = self.knowledge.search(question, search_type="hybrid", top_k=3)
                knowledge_context = "\n".join([r.content for r in results[:3]])
            except Exception as e:
                logger.warning(f"知识检索失败: {e}")

        prompt = f"""请回答以下审计相关问题。

问题: {question}

"""
        if context:
            prompt += f"参考信息:\n{context}\n\n"
        if knowledge_context:
            prompt += f"知识库参考:\n{knowledge_context}\n\n"

        prompt += "请基于审计准则和法规提供专业、准确的回答。"

        if self.llm:
            try:
                response = await self.llm.chat([{"role": "user", "content": prompt}])
                return QAResult(
                    question=question,
                    answer=response,
                    confidence=0.8,
                    sources=[knowledge_context[:100]] if knowledge_context else []
                )
            except Exception as e:
                logger.error(f"问答失败: {e}")

        return QAResult(
            question=question,
            answer="暂时无法回答该问题，请稍后重试。",
            confidence=0.0
        )

    async def recommend_laws(
        self,
        issue: str,
        description: str = ""
    ) -> LegalRecommendation:
        """推荐适用法规"""
        regulations = []

        if self.knowledge:
            try:
                results = self.knowledge.get_regulations_for_issue(issue)
                for r in results[:5]:
                    regulations.append({
                        "name": r.get("metadata", {}).get("title", "未知法规"),
                        "content": r.get("content", "")[:200],
                        "relevance": str(r.get("metadata", {}).get("relevance", 0))
                    })
            except Exception as e:
                logger.warning(f"法规检索失败: {e}")

        prompt = f"""针对以下审计问题，请推荐适用的法规条款。

审计问题: {issue}
问题描述: {description}

请列出适用的法规名称、条款编号和具体内容。

已检索到的相关法规:
"""
        for reg in regulations:
            prompt += f"- {reg['name']}: {reg['content'][:100]}...\n"

        prompt += "\n请基于以上信息，给出最相关的法规推荐。"

        if self.llm:
            try:
                response = await self.llm.chat([{"role": "user", "content": prompt}])
                return LegalRecommendation(
                    issue=issue,
                    regulations=regulations,
                    penalty_basis=response,
                    confidence=0.85
                )
            except Exception as e:
                logger.error(f"法规推荐失败: {e}")

        return LegalRecommendation(
            issue=issue,
            regulations=regulations,
            confidence=0.5
        )

    async def summarize_issue(self, case_description: str) -> IssueSummary:
        """生成审计问题摘要"""
        severity = self._detect_severity(case_description)
        category = self._detect_category(case_description)

        prompt = f"""请根据以下审计案例描述，生成审计问题摘要。

案例描述: {case_description}

请输出：
1. 问题摘要（一句话）
2. 问题类别
3. 严重程度（高/中/低）
4. 相关法规"""

        if self.llm:
            try:
                response = await self.llm.chat([{"role": "user", "content": prompt}])
                parsed = self._parse_summary_response(response)
                return IssueSummary(
                    original_text=case_description,
                    summary=parsed.get("summary", ""),
                    category=parsed.get("category", category),
                    severity=parsed.get("severity", severity),
                    regulations=parsed.get("regulations", []),
                    confidence=0.8
                )
            except Exception as e:
                logger.error(f"问题摘要失败: {e}")

        return IssueSummary(
            original_text=case_description,
            summary=case_description[:100],
            category=category,
            severity=severity,
            confidence=0.5
        )

    def _detect_severity(self, text: str) -> str:
        """检测严重程度"""
        for severity, keywords in self.SEVERITY_KEYWORDS.items():
            for keyword in keywords:
                if keyword in text:
                    return severity
        return "中"

    def _detect_category(self, text: str) -> str:
        """检测问题类别"""
        scores = {}
        for category, keywords in self.CATEGORY_KEYWORDS.items():
            score = sum(1 for kw in keywords if kw in text)
            if score > 0:
                scores[category] = score

        if scores:
            return max(scores, key=scores.get)
        return "其他"

    def _parse_summary_response(self, response: str) -> Dict[str, Any]:
        """解析摘要响应"""
        result = {
            "summary": "",
            "category": "",
            "severity": "中",
            "regulations": []
        }

        lines = response.strip().split('\n')
        for line in lines:
            if "摘要" in line or "1." in line:
                result["summary"] = line.split("：")[-1].split(":")[-1].strip()
            elif "类别" in line or "2." in line:
                result["category"] = line.split("：")[-1].split(":")[-1].strip()
            elif "严重" in line or "3." in line:
                for sev in ["高", "中", "低"]:
                    if sev in line:
                        result["severity"] = sev
                        break
            elif "法规" in line or "4." in line:
                result["regulations"].append(line.split("：")[-1].split(":")[-1].strip())

        return result

    async def process(
        self,
        text: str,
        task_type: str = "qa",
        **kwargs
    ) -> Any:
        """处理段落层任务"""
        if task_type == "qa":
            return await self.answer_question(text, kwargs.get("context"))
        elif task_type == "legal":
            return await self.recommend_laws(
                kwargs.get("issue", text),
                kwargs.get("description", "")
            )
        elif task_type == "summary":
            return await self.summarize_issue(text)
        else:
            raise ValueError(f"不支持的任务类型: {task_type}")


def create_paragraph_layer_service(
    llm_service=None,
    knowledge_service=None
) -> ParagraphLayerService:
    """创建段落层服务实例"""
    return ParagraphLayerService(llm_service, knowledge_service)
