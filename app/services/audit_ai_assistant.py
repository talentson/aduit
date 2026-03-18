import os
import json
import re
from typing import List, Dict, Any, Optional
from pathlib import Path
from app.services.document_parser_optimized import create_parser
from app.services.audit_analyzer_optimized import create_analyzer
from app.services.llm_service import llm_manager
from app.services.audit_rules_database import audit_rules_database as rules_db
from app.core.logger import logger


class AuditAIAssistant:
    """审计AI助手 - 智能分析文档/表格，识别审计问题，输出法依据和处理处罚建议"""
    
    def __init__(self):
        self.parser = create_parser(enable_ocr=True)
        self.analyzer = create_analyzer(max_workers=2)
        self.rules_db = rules_db
        
    def analyze_documents(
        self,
        file_paths: List[str],
        project_name: str,
        audit_target: str,
        audit_period: str,
        audit_type: str = "general"
    ) -> Dict[str, Any]:
        """分析上传的文档/表格，识别审计问题"""
        
        logger.info(f"开始AI分析: 项目={project_name}, 文件数={len(file_paths)}")
        
        # 1. 解析文档
        parsed_data = self.parser.parse_files(file_paths)
        
        # 2. 提取关键信息
        extracted_info = self._extract_key_info(parsed_data)
        
        # 3. 匹配规则库
        matched_rules = self._match_rules(extracted_info)
        
        # 4. 使用AI进行深度分析
        audit_issues = self._ai_analyze_issues(
            extracted_info, 
            matched_rules,
            project_name,
            audit_target,
            audit_period
        )
        
        # 5. 为每个问题添加法依据和处理处罚建议
        enriched_issues = self._enrich_issues_with_legal_basis(audit_issues)
        
        # 6. 生成审计建议
        suggestions = self._generate_suggestions(enriched_issues)
        
        return {
            "success": True,
            "project_name": project_name,
            "audit_target": audit_target,
            "audit_period": audit_period,
            "summary": {
                "total_issues": len(enriched_issues),
                "critical_count": sum(1 for i in enriched_issues if i.get("severity") == "重大"),
                "important_count": sum(1 for i in enriched_issues if i.get("severity") == "重要"),
                "general_count": sum(1 for i in enriched_issues if i.get("severity") == "一般")
            },
            "issues": enriched_issues,
            "suggestions": suggestions,
            "extracted_info": extracted_info,
            "matched_rules_count": len(matched_rules)
        }
    
    def _extract_key_info(self, parsed_data: Dict) -> Dict[str, Any]:
        """提取关键信息"""
        info = {
            "texts": [],
            "tables": [],
            "financial_data": [],
            "persons": [],
            "organizations": [],
            "money_amounts": []
        }
        
        # 提取文本
        for doc in parsed_data.get("documents", []):
            text = doc.get("text", "")
            if text:
                info["texts"].append(text[:5000])  # 限制长度
                
        # 提取表格
        for table in parsed_data.get("tables", []):
            table_info = {
                "headers": table.get("headers", []),
                "rows": table.get("rows", [])[:50]  # 限制行数
            }
            info["tables"].append(table_info)
            
        # 提取金额
        money_pattern = re.compile(r'(\d+(?:\.\d+)?)\s*(万|亿|元|千元|万元)')
        for text in info["texts"]:
            matches = money_pattern.findall(text)
            for amount, unit in matches:
                info["money_amounts"].append({"amount": amount, "unit": unit})
        
        return info
    
    def _match_rules(self, extracted_info: Dict) -> List[Dict]:
        """匹配规则库"""
        matched = []
        
        # 搜索关键词
        search_keywords = [
            "违规", "违法", "违反", "未按规定", "未按照", "擅自",
            "套取", "截留", "挪用", "侵占", "骗取", "超标", "超标准",
            "未经批准", "未履行", "未执行", "未落实", "虚假"
        ]
        
        # 合并所有文本进行搜索
        all_text = " ".join(extracted_info.get("texts", []))
        
        for keyword in search_keywords:
            if keyword in all_text:
                # 从规则库搜索
                rules = self.rules_db.search_rules(keyword)[:5]
                matched.extend(rules)
        
        # 去重
        seen = set()
        unique_matched = []
        for rule in matched:
            if rule.get("id") not in seen:
                seen.add(rule.get("id"))
                unique_matched.append(rule)
        
        return unique_matched[:20]  # 限制返回数量
    
    def _ai_analyze_issues(
        self,
        extracted_info: Dict,
        matched_rules: List[Dict],
        project_name: str,
        audit_target: str,
        audit_period: str
    ) -> List[Dict[str, Any]]:
        """使用AI分析问题"""
        
        # 构建提示
        context = self._build_analysis_context(extracted_info, matched_rules)
        
        prompt = f"""你是一名经验丰富的审计专家。请根据以下审计资料分析存在的审计问题。

## 项目信息
- 审计项目：{project_name}
- 审计对象：{audit_target}
- 审计期间：{audit_period}

## 审计资料摘要
{context}

## 分析要求
1. 根据提供的资料，识别可能存在的审计问题
2. 对每个问题，说明：
   - 问题名称
   - 问题描述（具体表现）
   - 严重程度（重大/重要/一般）
   - 涉及的金额（如有）
3. 问题数量控制在5-10个之间，突出重点问题

请以JSON数组格式输出，每个问题包含以下字段：
{{"name": "问题名称", "description": "问题描述", "severity": "严重程度", "amount": "涉及金额"}}

只输出JSON数组，不要其他内容。
"""
        
        try:
            result = llm_manager.generate(
                model="ollama",
                prompt=prompt,
                temperature=0.3,
                max_tokens=3000
            )
            
            # 解析JSON结果
            issues = self._parse_json_response(result)
            return issues if issues else []
            
        except Exception as e:
            logger.error(f"AI分析失败: {str(e)}")
            return []
    
    def _build_analysis_context(self, extracted_info: Dict, matched_rules: List[Dict]) -> str:
        """构建分析上下文"""
        context_parts = []
        
        # 添加相关规则
        if matched_rules:
            context_parts.append("## 可能适用的审计规则")
            for rule in matched_rules[:10]:
                context_parts.append(f"- {rule.get('name', '')}: {rule.get('description', '')[:200]}")
        
        # 添加文本摘要
        if extracted_info.get("texts"):
            context_parts.append("\n## 审计资料内容摘要")
            for i, text in enumerate(extracted_info["texts"][:3], 1):
                context_parts.append(f"\n【文档{i}】\n{text[:1500]}")
        
        # 添加表格信息
        if extracted_info.get("tables"):
            context_parts.append("\n## 表格数据")
            for i, table in enumerate(extracted_info["tables"][:3], 1):
                context_parts.append(f"\n【表格{i}】")
                if table.get("headers"):
                    context_parts.append(f"表头: {', '.join(table['headers'])}")
                if table.get("rows"):
                    for row in table["rows"][:5]:
                        context_parts.append(f"数据行: {row}")
        
        return "\n".join(context_parts)
    
    def _parse_json_response(self, response: str) -> List[Dict]:
        """解析JSON响应"""
        try:
            # 尝试提取JSON数组
            json_match = re.search(r'\[[\s\S]*\]', response)
            if json_match:
                return json.loads(json_match.group())
        except json.JSONDecodeError:
            pass
        return []
    
    def _enrich_issues_with_legal_basis(self, issues: List[Dict]) -> List[Dict]:
        """为问题添加法依据和处理处罚建议"""
        enriched = []
        
        for issue in issues:
            issue_name = issue.get("name", "")
            issue_desc = issue.get("description", "")
            
            # 搜索相关规则
            rules = self.rules_db.search_rules(issue_name)[:3]
            
            # 提取法依据和处理处罚
            regulation_basis = []
            handling_basis = []
            
            for rule in rules:
                if rule.get("regulation_basis"):
                    regulation_basis.extend(rule["regulation_basis"][:2])
                if rule.get("handling"):
                    handling_basis.append(rule["handling"])
            
            enriched_issue = {
                "name": issue.get("name", ""),
                "description": issue.get("description", ""),
                "severity": issue.get("severity", "一般"),
                "amount": issue.get("amount", ""),
                "regulation_basis": regulation_basis[:3],  # 最多3条
                "handling_basis": handling_basis[:2],  # 最多2条
                "legal_analysis": self._generate_legal_analysis(issue, rules)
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

相关法规条目:
{chr(10).join([f'- {r.get("name", "")}: {r.get("regulation_basis", [])}' for r in rules[:3]])}

请用100字以内说明适用的法依据和处理处罚建议。
"""
        
        try:
            result = llm_manager.generate(
                model="ollama",
                prompt=prompt,
                temperature=0.3,
                max_tokens=500
            )
            return result
        except:
            return "建议依据相关法律法规进行处理。"
    
    def _generate_suggestions(self, issues: List[Dict]) -> List[str]:
        """生成审计建议"""
        if not issues:
            return ["未发现重大问题，建议继续加强内部控制。"]
        
        # 按严重程度分组
        critical = [i for i in issues if i.get("severity") == "重大"]
        important = [i for i in issues if i.get("severity") == "重要"]
        
        prompt = f"""作为审计专家，请为以下审计问题生成审计建议。

发现的问题:
{chr(10).join([f'{i+1}. {issue.get("name", "")} ({issue.get("severity", "")})' for i, issue in enumerate(issues)])}

要求:
1. 针对重大问题，提出具体整改建议
2. 针对重要问题，提出改进建议
3. 建议要具体可操作
4. 语气正式、专业

请以JSON数组格式输出建议列表。
"""
        
        try:
            result = llm_manager.generate(
                model="ollama",
                prompt=prompt,
                temperature=0.5,
                max_tokens=2000
            )
            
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
            suggestions.append(f"针对发现的{len(critical)}个重大问题，建议立即组织整改，明确整改责任人和整改时限。")
        
        if important:
            suggestions.append(f"针对{len(important)}个重要问题，建议相关单位完善内部控制制度，加强日常监督。")
        
        suggestions.append("建议加强财务管理和会计核算工作，确保各项经济业务合法合规。")
        suggestions.append("建议建立健全问题整改长效机制，防止类似问题再次发生。")
        
        return suggestions


# 创建全局实例
audit_ai_assistant = AuditAIAssistant()
