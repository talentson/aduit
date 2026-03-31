"""文档层审计任务服务 - 实现风险分析、报告生成"""

import json
from typing import List, Dict, Any, Optional
from dataclasses import dataclass, field
from datetime import datetime

from app.core.logger import logger


@dataclass
class RiskAnalysisResult:
    """风险分析结果"""
    project_name: str
    risk_points: List[Dict[str, Any]] = field(default_factory=list)
    overall_risk_level: str = "中"
    recommendations: List[str] = field(default_factory=list)
    confidence: float = 0.0


@dataclass
class AuditReport:
    """审计报告"""
    project_name: str
    report_type: str
    content: str = ""
    sections: Dict[str, str] = field(default_factory=dict)
    findings: List[Dict[str, Any]] = field(default_factory=list)
    generated_at: str = ""


REPORT_TEMPLATES = {
    "财务审计报告": {
        "sections": ["审计概况", "审计依据", "审计范围", "审计发现", "审计结论", "审计建议"],
        "description": "对财务报表的真实性、合法性进行审计"
    },
    "绩效审计报告": {
        "sections": ["项目概况", "绩效目标", "评价指标", "评价结论", "问题分析", "改进建议"],
        "description": "对项目绩效目标实现情况进行审计"
    },
    "合规审计报告": {
        "sections": ["审计背景", "合规要求", "合规检查", "违规事项", "整改建议"],
        "description": "对法规政策执行情况进行审计"
    },
    "经济责任审计报告": {
        "sections": ["基本情况", "职责履行", "重大决策", "财经纪律", "廉政情况", "审计评价"],
        "description": "对领导干部经济责任履行情况进行审计"
    }
}


class DocumentLayerService:
    """文档层审计任务服务"""

    RISK_KEYWORDS = {
        "高": ["重大违规", "巨额损失", "严重后果", "犯罪", "移送"],
        "中": ["违规", "损失", "问题", "缺陷", "不足"],
        "低": ["瑕疵", "不规范", "待改进", "建议"]
    }

    def __init__(self, llm_service=None, knowledge_service=None):
        self.llm = llm_service
        self.knowledge = knowledge_service

    async def analyze_risk(
        self,
        project_background: str,
        materials: str = ""
    ) -> RiskAnalysisResult:
        """分析审计风险"""
        risk_level = self._assess_risk_level(project_background + materials)

        risk_points = self._extract_risk_points(project_background + materials)

        prompt = f"""请对以下审计项目进行风险分析。

项目背景: {project_background}
相关资料: {materials}

请分析：
1. 主要风险点（列出3-5个）
2. 风险等级评估（高/中/低）
3. 建议的审计程序"""

        recommendations = []
        if self.llm:
            try:
                response = await self.llm.chat([{"role": "user", "content": prompt}])
                parsed = self._parse_risk_response(response)
                risk_points = parsed.get("risk_points", risk_points)
                recommendations = parsed.get("recommendations", [])
            except Exception as e:
                logger.error(f"风险分析失败: {e}")

        return RiskAnalysisResult(
            project_name=project_background[:50],
            risk_points=risk_points,
            overall_risk_level=risk_level,
            recommendations=recommendations,
            confidence=0.75
        )

    def _assess_risk_level(self, text: str) -> str:
        """评估风险等级"""
        for level, keywords in self.RISK_KEYWORDS.items():
            for keyword in keywords:
                if keyword in text:
                    return level
        return "中"

    def _extract_risk_points(self, text: str) -> List[Dict[str, Any]]:
        """提取风险点"""
        risk_points = []

        for level, keywords in self.RISK_KEYWORDS.items():
            for keyword in keywords:
                if keyword in text:
                    risk_points.append({
                        "description": f"发现{keyword}相关风险",
                        "level": level,
                        "keyword": keyword
                    })

        return risk_points[:5]

    def _parse_risk_response(self, response: str) -> Dict[str, Any]:
        """解析风险分析响应"""
        result = {
            "risk_points": [],
            "recommendations": []
        }

        lines = response.strip().split('\n')
        current_section = None

        for line in lines:
            if "风险点" in line or "1." in line:
                current_section = "risk_points"
            elif "审计程序" in line or "建议" in line or "3." in line:
                current_section = "recommendations"
            elif current_section and line.strip():
                if current_section == "risk_points":
                    result["risk_points"].append({
                        "description": line.strip(),
                        "level": "中"
                    })
                elif current_section == "recommendations":
                    result["recommendations"].append(line.strip())

        return result

    async def generate_report(
        self,
        project_name: str,
        findings: List[Dict[str, Any]],
        report_type: str = "财务审计报告"
    ) -> AuditReport:
        """生成审计报告"""
        template = REPORT_TEMPLATES.get(report_type, REPORT_TEMPLATES["财务审计报告"])

        findings_text = "\n".join([
            f"- {f.get('title', '未知问题')}: {f.get('description', '')}"
            for f in findings
        ])

        prompt = f"""请根据以下审计发现生成{report_type}。

项目名称: {project_name}
审计发现:
{findings_text}

请按照以下结构生成报告:
{', '.join(template['sections'])}

请生成完整、专业的审计报告。"""

        sections = {}
        content = ""

        if self.llm:
            try:
                response = await self.llm.chat([{"role": "user", "content": prompt}])
                content = response
                sections = self._parse_report_sections(response, template["sections"])
            except Exception as e:
                logger.error(f"报告生成失败: {e}")
                content = f"报告生成失败: {e}"

        return AuditReport(
            project_name=project_name,
            report_type=report_type,
            content=content,
            sections=sections,
            findings=findings,
            generated_at=datetime.now().isoformat()
        )

    def _parse_report_sections(
        self,
        content: str,
        section_names: List[str]
    ) -> Dict[str, str]:
        """解析报告章节"""
        sections = {}
        lines = content.split('\n')
        current_section = None
        current_content = []

        for line in lines:
            found_section = False
            for section_name in section_names:
                if section_name in line:
                    if current_section:
                        sections[current_section] = '\n'.join(current_content)
                    current_section = section_name
                    current_content = []
                    found_section = True
                    break

            if not found_section and current_section:
                current_content.append(line)

        if current_section:
            sections[current_section] = '\n'.join(current_content)

        return sections

    def list_report_types(self) -> List[Dict[str, str]]:
        """列出支持的报告类型"""
        return [
            {"type": rt, "description": info["description"]}
            for rt, info in REPORT_TEMPLATES.items()
        ]

    async def process(
        self,
        data: Dict[str, Any],
        task_type: str = "risk"
    ) -> Any:
        """处理文档层任务"""
        if task_type == "risk":
            return await self.analyze_risk(
                data.get("project_background", ""),
                data.get("materials", "")
            )
        elif task_type == "report":
            return await self.generate_report(
                data.get("project_name", "审计项目"),
                data.get("findings", []),
                data.get("report_type", "财务审计报告")
            )
        else:
            raise ValueError(f"不支持的任务类型: {task_type}")


def create_document_layer_service(
    llm_service=None,
    knowledge_service=None
) -> DocumentLayerService:
    """创建文档层服务实例"""
    return DocumentLayerService(llm_service, knowledge_service)
