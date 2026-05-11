import json
import os
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional
from functools import wraps

from app.services.legacy_audit import OptimizedAuditAnalyzer
from app.core.logger import logger
from app.core.fault_tolerance import (
    RetryConfig,
    retry_on_failure,
    CircuitBreakerConfig,
    fault_manager,
    ComponentStatus,
)
from app.core.circuit_breaker import get_ai_circuit_breaker, get_ollama_circuit_breaker
from app.services.audit_rules_database import audit_rules_database as rules_db
from app.services.document_parser import create_parser
from app.services.llm_service import llm_manager


def create_analyzer(max_workers=4):
    return OptimizedAuditAnalyzer(max_workers)


class AIServiceError(Exception):
    """AI服务异常"""
    pass


class AnalysisSession:
    """分析会话 - 支持断点续传"""
    
    def __init__(self, session_id: str, project_name: str):
        self.session_id = session_id
        self.project_name = project_name
        self.current_step = "initialized"
        self.completed_steps = []
        self.partial_results = {}
        self.start_time = time.time()
        self.errors = []
    
    def mark_step_complete(self, step: str, result: Any = None):
        """标记步骤完成"""
        self.completed_steps.append(step)
        self.current_step = step
        if result is not None:
            self.partial_results[step] = result
        logger.info(f"会话 {self.session_id}: 步骤 {step} 完成")
    
    def add_error(self, step: str, error: Exception):
        """记录错误"""
        self.errors.append({
            "step": step,
            "error": str(error),
            "timestamp": time.time()
        })
    
    def get_progress(self) -> Dict:
        """获取进度"""
        return {
            "session_id": self.session_id,
            "current_step": self.current_step,
            "completed_steps": self.completed_steps,
            "error_count": len(self.errors),
            "elapsed_time": time.time() - self.start_time
        }


class AuditAIAssistant:
    """审计AI助手 - 智能分析文档/表格，识别审计问题，输出法依据和处理处罚建议"""

    # 审计问题分类标签体系
    ISSUE_CATEGORIES = {
        "财务收支": ["预算执行", "资金使用", "会计核算", "财务报表"],
        "资产管理": ["资产核算", "资产处置", "资产收益", "资产保全"],
        "工程项目": ["工程招标", "工程施工", "工程结算", "工程验收"],
        "政府采购": ["采购程序", "采购合同", "采购验收", "采购付款"],
        "内部控制": ["制度建设", "执行情况", "监督检查", "责任追究"],
        "合规管理": ["法律法规执行", "政策落实", "程序合规", "文件管理"]
    }

    def __init__(self, parser=None, analyzer=None, rules_db=None, llm_svc=None):
        self.parser = parser or create_parser(enable_ocr=True)
        self.analyzer = analyzer or create_analyzer(max_workers=4)
        self.rules_db = rules_db or globals().get("rules_db")
        self.llm_svc = llm_svc or llm_manager
        self.model_priority = ["ollama-llama3", "ollama-phi3", "deepseek-chat", "gpt-3.5-turbo", "gpt-4"]

    def analyze_documents(
        self,
        file_paths: List[str],
        project_name: str,
        audit_target: str,
        audit_period: str,
        audit_type: str = "general",
    ) -> Dict[str, Any]:
        import uuid
        session = AnalysisSession(str(uuid.uuid4())[:8], project_name)
        logger.info(f"开始AI分析: 项目={project_name}, 文件数={len(file_paths)}, 会话={session.session_id}")

        try:
            parsed_data = self._safe_parse_documents(file_paths, session)
            extracted_info = self._extract_key_info(parsed_data)
            session.mark_step_complete("extract", extracted_info)

            matched_rules = self._match_rules(extracted_info)
            session.mark_step_complete("match_rules", matched_rules)

            audit_issues = self._safe_analyze_issues(
                extracted_info, matched_rules, project_name, audit_target, audit_period, audit_type, session
            )

            enriched_issues = self._safe_enrich_issues(audit_issues, session)
            enriched_issues = self._link_evidence_to_issues(enriched_issues, extracted_info, file_paths)
            suggestions = self._generate_suggestions(enriched_issues)
            session.mark_step_complete("generate_suggestions")

            return {
                "success": True,
                "session_id": session.session_id,
                "project_name": project_name,
                "audit_target": audit_target,
                "audit_period": audit_period,
                "summary": {
                    "total_issues": len(enriched_issues),
                    "critical_count": sum(1 for i in enriched_issues if i.get("severity") == "重大"),
                    "important_count": sum(1 for i in enriched_issues if i.get("severity") == "重要"),
                    "general_count": sum(1 for i in enriched_issues if i.get("severity") == "一般"),
                    "categories": self._get_issue_categories(enriched_issues)
                },
                "issues": enriched_issues,
                "suggestions": suggestions,
                "extracted_info": extracted_info,
                "matched_rules_count": len(matched_rules),
                "progress": session.get_progress(),
            }
        except Exception as e:
            logger.error(f"分析文档失败: 会话={session.session_id}, 错误={str(e)}")
            return {
                "success": False,
                "session_id": session.session_id,
                "error": str(e),
                "project_name": project_name,
                "audit_target": audit_target,
                "audit_period": audit_period,
                "issues": [],
                "suggestions": [],
                "partial_results": session.partial_results,
                "progress": session.get_progress(),
            }

    def _safe_parse_documents(self, file_paths: List[str], session: AnalysisSession) -> Dict:
        retry_config = RetryConfig(max_attempts=3, base_delay=1.0, base=2.0)
        last_error = None

        for attempt in range(retry_config.max_attempts):
            try:
                parsed_data = self.parser.parse_files(file_paths)
                session.mark_step_complete("parse_documents", {"file_count": len(file_paths)})
                return parsed_data
            except Exception as e:
                last_error = e
                session.add_error("parse_documents", e)
                logger.warning(f"文档解析第{attempt+1}次失败: {e}")

                if attempt < retry_config.max_attempts - 1:
                    delay = retry_config.base_delay * (retry_config.base ** attempt)
                    logger.info(f"等待{delay:.1f}秒后重试")
                    time.sleep(delay)

        logger.error(f"文档解析失败，使用降级处理: {last_error}")
        return {"documents": [], "tables": [], "fallback": True, "error": str(last_error)}

    def _safe_analyze_issues(self, extracted_info, matched_rules, project_name, audit_target, audit_period, audit_type, session):
        circuit_breaker = get_ai_circuit_breaker()

        try:
            if circuit_breaker.is_open:
                logger.warning("AI服务熔断器开启，使用规则引擎降级")
                session.add_error("ai_analyze", Exception("Circuit breaker open"))
                return self._generate_fallback_issues(extracted_info)

            return circuit_breaker.execute_sync(
                self._ai_analyze_issues,
                extracted_info, matched_rules, project_name, audit_target, audit_period, audit_type
            )
        except Exception as e:
            session.add_error("ai_analyze", e)
            logger.error(f"AI分析失败: {e}")
            return self._generate_fallback_issues(extracted_info)

    def _safe_enrich_issues(self, audit_issues: List[Dict], session: AnalysisSession) -> List[Dict]:
        enriched = []
        ollama_breaker = get_ollama_circuit_breaker()

        for idx, issue in enumerate(audit_issues):
            try:
                if ollama_breaker.is_open:
                    enriched.append({**issue, "legal_basis": "法依据查询服务暂时不可用"})
                else:
                    enriched_issue = ollama_breaker.execute_sync(self._enrich_single_issue, issue)
                    enriched.append(enriched_issue)
            except Exception as e:
                session.add_error(f"enrich_issue_{idx}", e)
                enriched.append({**issue, "legal_basis": f"法依据查询失败: {str(e)}"})

        session.mark_step_complete("enrich_issues", {"count": len(enriched)})
        return enriched

    def _enrich_single_issue(self, issue: Dict) -> Dict:
        prompt = f"""请为以下审计问题提供法依据和处理处罚建议：

问题: {issue.get('name', '')}
描述: {issue.get('description', '')}
类别: {issue.get('category', '')}

请提供：
1. 相关法律法规条款
2. 处理处罚建议

简短回复。"""

        try:
            result = self.llm_svc.generate(model="ollama-llama3", prompt=prompt, temperature=0.2, max_tokens=500)
            return {**issue, "legal_basis": result if result else "法依据查询无结果"}
        except Exception as e:
            return {**issue, "legal_basis": f"法依据查询失败: {str(e)}"}

    def _extract_key_info(self, parsed_data: Dict) -> Dict[str, Any]:
        """提取关键信息"""
        info = {
            "texts": [],
            "tables": [],
            "financial_data": [],
            "persons": [],
            "organizations": [],
            "money_amounts": [],
            "dates": [],
        }

        # 提取文本
        for doc in parsed_data.get("documents", []):
            text = doc.get("content", "")
            if text:
                info["texts"].append(text[:8000])  # 增加文本长度限制

        # 提取表格
        for table in parsed_data.get("tables", []):
            table_info = {
                "headers": table.get("headers", table.get("data", [])[0] if table.get("data") else []),
                "rows": table.get("rows", table.get("data", [])[1:] if table.get("data") else [])[:100],  # 增加行数限制
                "source": table.get("sheet_name", table.get("page", "unknown"))
            }
            info["tables"].append(table_info)

        # 提取金额
        money_pattern = re.compile(r"(\d+(?:\.\d+)?)\s*(万|亿|元|千元|万元|亿美元|亿日元)")
        for text in info["texts"]:
            matches = money_pattern.findall(text)
            for amount, unit in matches:
                info["money_amounts"].append({"amount": amount, "unit": unit})

        # 提取日期
        date_pattern = re.compile(r"(\d{4}[年/-]\d{1,2}[月/-]\d{1,2}[日]?)")
        for text in info["texts"]:
            matches = date_pattern.findall(text)
            info["dates"].extend(matches)

        return info

    def _match_rules(self, extracted_info: Dict) -> List[Dict]:
        """匹配规则库"""
        matched = []

        # 扩展关键词列表
        search_keywords = [
            "违规", "违法", "违反", "未按规定", "未按照", "擅自", "套取", "截留", "挪用", "侵占",
            "骗取", "超标", "超标准", "未经批准", "未履行", "未执行", "未落实", "虚假",
            "漏报", "错报", "瞒报", "虚报", "伪造", "变造", "篡改", "违规操作",
            "程序不合规", "手续不全", "资料缺失", "审批缺失", "监督不力", "管理漏洞"
        ]

        # 合并所有文本进行搜索
        all_text = " ".join(extracted_info.get("texts", []))

        for keyword in search_keywords:
            if keyword in all_text:
                # 从规则库搜索
                rules = self.rules_db.search_rules(keyword)[:8]
                matched.extend(rules)

        # 去重
        seen = set()
        unique_matched = []
        for rule in matched:
            rule_id = rule.get("id", rule.get("name", ""))
            if rule_id not in seen:
                seen.add(rule_id)
                unique_matched.append(rule)

        return unique_matched[:30]  # 增加返回数量

    def _ai_analyze_issues(
        self,
        extracted_info: Dict,
        matched_rules: List[Dict],
        project_name: str,
        audit_target: str,
        audit_period: str,
        audit_type: str
    ) -> List[Dict[str, Any]]:
        """使用AI分析问题"""

        # 构建提示
        context = self._build_analysis_context(extracted_info, matched_rules)

        # 根据审计类型调整提示
        type_specific_prompt = ""
        if audit_type == "financial":
            type_specific_prompt = "特别关注财务收支、预算执行、会计核算等方面的问题。"
        elif audit_type == "engineering":
            type_specific_prompt = "特别关注工程项目招标、施工、结算、验收等方面的问题。"
        elif audit_type == "asset":
            type_specific_prompt = "特别关注资产管理、处置、收益等方面的问题。"

        prompt = f"""你是一名经验丰富的审计专家。请根据以下审计资料分析存在的审计问题。

## 项目信息
- 审计项目：{project_name}
- 审计对象：{audit_target}
- 审计期间：{audit_period}
- 审计类型：{audit_type}

## 审计资料摘要
{context}

## 分析要求
1. 根据提供的资料，识别可能存在的审计问题
2. 对每个问题，说明：
   - 问题名称
   - 问题描述（具体表现）
   - 严重程度（重大/重要/一般）
   - 涉及的金额（如有）
   - 问题类别（从以下类别中选择：财务收支、资产管理、工程项目、政府采购、内部控制、合规管理）
3. 问题数量控制在8-15个之间，突出重点问题
4. {type_specific_prompt}

请以JSON数组格式输出，每个问题包含以下字段：
{"name": "问题名称", "description": "问题描述", "severity": "严重程度", "amount": "涉及金额", "category": "问题类别"}

只输出JSON数组，不要其他内容。
"""

        try:
            # 尝试使用多个模型，增加回退策略
            result = None
            last_error = None
            
            for model in self.model_priority:
                try:
                    logger.info(f"尝试使用模型: {model}")
                    result = self.llm_svc.generate(
                        model=model, prompt=prompt, temperature=0.2, max_tokens=4000
                    )
                    if result and result.strip():
                        logger.info(f"模型 {model} 生成成功")
                        break
                except Exception as e:
                    last_error = e
                    logger.warning(f"模型 {model} 调用失败: {str(e)}")
                    continue
            
            if not result:
                logger.error(f"所有模型调用失败: {str(last_error)}")
                return self._generate_fallback_issues(extracted_info)

            # 解析JSON结果
            issues = self._parse_json_response(result)
            
            # 验证和修复问题数据
            if issues:
                issues = self._validate_issues(issues)
            else:
                issues = self._generate_fallback_issues(extracted_info)
                
            return issues

        except Exception as e:
            logger.error(f"AI分析失败: {str(e)}")
            return self._generate_fallback_issues(extracted_info)

    def _build_analysis_context(self, extracted_info: Dict, matched_rules: List[Dict]) -> str:
        """构建分析上下文"""
        context_parts = []

        # 添加相关规则
        if matched_rules:
            context_parts.append("## 可能适用的审计规则")
            for rule in matched_rules[:15]:
                context_parts.append(
                    f"- {rule.get('name', '')}: {rule.get('description', '')[:300]}"
                )

        # 添加文本摘要
        if extracted_info.get("texts"):
            context_parts.append("\n## 审计资料内容摘要")
            for i, text in enumerate(extracted_info["texts"][:5], 1):
                context_parts.append(f"\n【文档{i}】\n{text[:2000]}")

        # 添加表格信息
        if extracted_info.get("tables"):
            context_parts.append("\n## 表格数据")
            for i, table in enumerate(extracted_info["tables"][:5], 1):
                context_parts.append(f"\n【表格{i}】(来源: {table.get('source', 'unknown')})")
                if table.get("headers"):
                    context_parts.append(f"表头: {', '.join(table['headers'])}")
                if table.get("rows"):
                    for row in table["rows"][:10]:
                        context_parts.append(f"数据行: {row}")

        # 添加金额信息
        if extracted_info.get("money_amounts"):
            context_parts.append("\n## 金额信息")
            amounts = extracted_info["money_amounts"][:20]
            for amt in amounts:
                context_parts.append(f"- {amt['amount']}{amt['unit']}")

        return "\n".join(context_parts)

    def _parse_json_response(self, response: str) -> List[Dict]:
        """解析JSON响应"""
        try:
            # 尝试提取JSON数组
            json_match = re.search(r"\[[\s\S]*\]", response)
            if json_match:
                return json.loads(json_match.group())
            # 尝试提取JSON对象
            json_match = re.search(r"\{[\s\S]*\}", response)
            if json_match:
                return [json.loads(json_match.group())]
        except json.JSONDecodeError as e:
            logger.error(f"JSON解析失败: {str(e)}")
        return []

    def _validate_issues(self, issues: List[Dict]) -> List[Dict]:
        """验证和修复问题数据"""
        validated_issues = []
        
        for issue in issues:
            # 确保必要字段存在
            if not issue.get("name"):
                continue
            
            # 标准化严重程度
            severity = issue.get("severity", "一般")
            if severity not in ["重大", "重要", "一般"]:
                issue["severity"] = "一般"
            
            # 确保类别存在
            if not issue.get("category"):
                # 基于问题名称自动分类
                issue["category"] = self._auto_classify_issue(issue.get("name", ""))
            
            validated_issues.append(issue)
        
        return validated_issues

    def _auto_classify_issue(self, issue_name: str) -> str:
        """自动分类问题"""
        category_keywords = {
            "财务收支": ["预算", "资金", "会计", "财务", "收支", "报表"],
            "资产管理": ["资产", "设备", "固定资产", "资产处置"],
            "工程项目": ["工程", "项目", "招标", "施工", "结算"],
            "政府采购": ["采购", "招标", "合同"],
            "内部控制": ["内控", "制度", "流程", "监督"],
            "合规管理": ["合规", "法规", "政策", "程序"]
        }
        
        for category, keywords in category_keywords.items():
            for keyword in keywords:
                if keyword in issue_name:
                    return category
        
        return "合规管理"  # 默认类别

    def _generate_fallback_issues(self, extracted_info: Dict) -> List[Dict]:
        """生成备用问题列表"""
        fallback_issues = []
        
        # 基于提取的信息生成基本问题
        if extracted_info.get("money_amounts"):
            fallback_issues.append({
                "name": "资金使用情况异常",
                "description": "发现多笔金额交易，需要进一步核实资金使用的合规性。",
                "severity": "重要",
                "amount": f"涉及{len(extracted_info['money_amounts'])}笔交易",
                "category": "财务收支"
            })
        
        if extracted_info.get("tables"):
            fallback_issues.append({
                "name": "表格数据异常",
                "description": "发现表格数据存在异常，需要进一步核实数据的真实性和准确性。",
                "severity": "一般",
                "amount": "",
                "category": "财务收支"
            })
        
        if not fallback_issues:
            fallback_issues.append({
                "name": "审计资料分析",
                "description": "需要对提供的审计资料进行进一步分析，以确定是否存在违规问题。",
                "severity": "一般",
                "amount": "",
                "category": "合规管理"
            })
        
        return fallback_issues

    def _enrich_issues_with_legal_basis(self, issues: List[Dict]) -> List[Dict]:
        """为问题添加法依据和处理处罚建议"""
        enriched = []

        for issue in issues:
            issue_name = issue.get("name", "")
            issue_desc = issue.get("description", "")
            issue_category = issue.get("category", "")

            # 搜索相关规则
            search_terms = [issue_name, issue_category]
            rules = []
            for term in search_terms:
                if term:
                    rules.extend(self.rules_db.search_rules(term)[:5])

            # 去重规则
            seen_rule_ids = set()
            unique_rules = []
            for rule in rules:
                rule_id = rule.get("id", rule.get("name", ""))
                if rule_id not in seen_rule_ids:
                    seen_rule_ids.add(rule_id)
                    unique_rules.append(rule)
            rules = unique_rules[:5]

            # 提取法依据和处理处罚
            regulation_basis = []
            handling_basis = []

            for rule in rules:
                if rule.get("regulation_basis"):
                    regulation_basis.extend(rule["regulation_basis"][:3])
                if rule.get("handling"):
                    handling_basis.append(rule["handling"])

            enriched_issue = {
                "name": issue.get("name", ""),
                "description": issue.get("description", ""),
                "severity": issue.get("severity", "一般"),
                "amount": issue.get("amount", ""),
                "category": issue.get("category", "合规管理"),
                "regulation_basis": regulation_basis[:5],  # 增加法依据数量
                "handling_basis": handling_basis[:3],  # 增加处理处罚数量
                "legal_analysis": self._generate_legal_analysis(issue, rules),
                "evidence_links": []  # 预留证据链链接
            }

            enriched.append(enriched_issue)

        return enriched

    def _generate_legal_analysis(self, issue: Dict, rules: List[Dict]) -> str:
        """生成法依据分析"""
        if not rules:
            return "根据审计判断，该问题需要依据相关法律法规进行处理。"

        # 使用AI生成法依据分析
        prompt = f"""作为审计专家，请为以下审计问题提供法依据分析：

问题: {issue.get('name', '')}
描述: {issue.get('description', '')}
类别: {issue.get('category', '')}

相关法规条目:
{chr(10).join([f'- {r.get("name", "")}: {r.get("regulation_basis", ["无"])[:2]}' for r in rules[:5]])}

请用150字以内说明适用的法依据和处理处罚建议，要具体、专业、符合审计实务要求。
"""

        try:
            # 尝试使用多个模型
            result = None
            for model in self.model_priority:
                try:
                    result = self.llm_svc.generate(
                        model=model, prompt=prompt, temperature=0.2, max_tokens=600
                    )
                    if result:
                        break
                except Exception:
                    continue
            if not result:
                return "建议依据相关法律法规进行处理。"
            return result
        except Exception:
            return "建议依据相关法律法规进行处理。"

    def _generate_suggestions(self, issues: List[Dict]) -> List[str]:
        """生成审计建议"""
        if not issues:
            return ["未发现重大问题，建议继续加强内部控制。"]

        # 按严重程度和类别分组
        critical = [i for i in issues if i.get("severity") == "重大"]
        important = [i for i in issues if i.get("severity") == "重要"]
        general = [i for i in issues if i.get("severity") == "一般"]
        
        # 按类别分组
        category_issues = {}
        for issue in issues:
            category = issue.get("category", "其他")
            if category not in category_issues:
                category_issues[category] = []
            category_issues[category].append(issue)

        prompt = f"""作为审计专家，请为以下审计问题生成审计建议。

## 发现的问题

### 重大问题 ({len(critical)}个):
{chr(10).join([f'- {issue.get("name", "")} ({issue.get("category", "")})' for issue in critical])}

### 重要问题 ({len(important)}个):
{chr(10).join([f'- {issue.get("name", "")} ({issue.get("category", "")})' for issue in important])}

### 一般问题 ({len(general)}个):
{chr(10).join([f'- {issue.get("name", "")} ({issue.get("category", "")})' for issue in general[:5]])}

## 按类别分布:
{chr(10).join([f'- {category}: {len(issues)}个问题' for category, issues in category_issues.items()])}

## 要求:
1. 针对重大问题，提出具体整改建议，包括责任落实和整改时限
2. 针对重要问题，提出改进建议，包括制度完善和流程优化
3. 针对一般问题，提出预防建议
4. 建议要具体可操作，符合审计实务要求
5. 语气正式、专业

请以JSON数组格式输出建议列表，每个建议为一个字符串。
"""

        try:
            # 尝试使用多个模型
            result = None
            for model in self.model_priority:
                try:
                    result = self.llm_svc.generate(
                        model=model, prompt=prompt, temperature=0.4, max_tokens=3000
                    )
                    if result:
                        break
                except Exception:
                    continue
            if not result:
                return self._default_suggestions(issues)

            # 尝试解析JSON
            suggestions = self._parse_json_response(result)
            if suggestions:
                return suggestions
        except Exception as e:
            logger.error(f"生成建议失败: {str(e)}")

        # 默认建议
        return self._default_suggestions(issues)

    def _default_suggestions(self, issues: List[Dict]) -> List[str]:
        """生成默认建议"""
        suggestions = []

        critical = [i for i in issues if i.get("severity") == "重大"]
        important = [i for i in issues if i.get("severity") == "重要"]

        if critical:
            suggestions.append(
                f"针对发现的{len(critical)}个重大问题，建议立即组织整改，明确整改责任人和整改时限，确保问题得到及时解决。"
            )

        if important:
            suggestions.append(
                f"针对{len(important)}个重要问题，建议相关单位完善内部控制制度，加强日常监督，防止类似问题再次发生。"
            )

        suggestions.append("建议加强财务管理和会计核算工作，确保各项经济业务合法合规。")
        suggestions.append("建议建立健全问题整改长效机制，定期开展自查自纠。")
        suggestions.append("建议加强对审计发现问题的跟踪检查，确保整改措施落实到位。")

        return suggestions

    def _get_issue_categories(self, issues: List[Dict]) -> Dict[str, int]:
        """获取问题分类统计"""
        categories = {}
        for issue in issues:
            category = issue.get("category", "其他")
            categories[category] = categories.get(category, 0) + 1
        return categories

    def _link_evidence_to_issues(
        self,
        enriched_issues: List[Dict],
        extracted_info: Dict[str, Any],
        file_paths: List[str],
    ) -> List[Dict]:
        """为问题链接相关证据"""
        import uuid
        
        linked_issues = []
        texts = extracted_info.get("texts", [])
        tables = extracted_info.get("tables", [])
        
        for issue in enriched_issues:
            issue_keywords = set()
            issue_name = issue.get("name", "")
            issue_desc = issue.get("description", "")
            issue_category = issue.get("category", "")
            
            for text in [issue_name, issue_desc, issue_category]:
                if text:
                    words = re.split(r'[,，.。;；:：\s]+', text)
                    issue_keywords.update([w for w in words if len(w) >= 2])
            
            evidence_links = []
            
            for idx, text in enumerate(texts):
                relevance_score = 0
                matched_keywords = []
                
                for keyword in issue_keywords:
                    if keyword in text:
                        relevance_score += 1
                        matched_keywords.append(keyword)
                
                if relevance_score >= 2 or (relevance_score >= 1 and len(matched_keywords) >= 2):
                    paragraphs = text.split('\n')
                    relevant_paragraphs = []
                    
                    for para in paragraphs:
                        if any(kw in para for kw in matched_keywords):
                            relevant_paragraphs.append(para[:500])
                            if len(relevant_paragraphs) >= 3:
                                break
                    
                    if relevant_paragraphs:
                        source_file = file_paths[idx] if idx < len(file_paths) else f"document_{idx}"
                        evidence_id = f"ev_{uuid.uuid4().hex[:8]}"
                        
                        evidence_links.append({
                            "evidence_id": evidence_id,
                            "source": source_file,
                            "content": "\n".join(relevant_paragraphs)[:1000],
                            "relevance_score": relevance_score,
                            "matched_keywords": matched_keywords[:5],
                            "evidence_type": "text",
                        })
            
            for table in tables:
                table_content = str(table.get("rows", []))
                relevance_score = 0
                matched_keywords = []
                
                for keyword in issue_keywords:
                    if keyword in table_content:
                        relevance_score += 1
                        matched_keywords.append(keyword)
                
                if relevance_score >= 1:
                    source = table.get("source", "unknown")
                    evidence_id = f"ev_{uuid.uuid4().hex[:8]}"
                    
                    evidence_links.append({
                        "evidence_id": evidence_id,
                        "source": f"table_{source}",
                        "content": f"表格数据（{source}）：{table_content[:500]}",
                        "relevance_score": relevance_score,
                        "matched_keywords": matched_keywords[:5],
                        "evidence_type": "table",
                    })
            
            evidence_links.sort(key=lambda x: x["relevance_score"], reverse=True)
            evidence_links = evidence_links[:5]
            
            linked_issue = {**issue}
            linked_issue["evidence_links"] = evidence_links
            linked_issues.append(linked_issue)
        
        logger.info(f"证据链关联完成：{len(linked_issues)}个问题，共关联{sum(len(i.get('evidence_links', [])) for i in linked_issues)}条证据")
        return linked_issues


# 创建全局实例
audit_ai_assistant = AuditAIAssistant()