"""
审计法规引用校验模块
校验审计问题定性依据和处理处罚依据的准确性和时效性
"""

import re
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple
from dataclasses import dataclass, field

from app.core.logger import logger


class RegulationType(Enum):
    """法规类型"""
    LAW = "law"                     # 法律
    REGULATION = "regulation"      # 行政法规
    RULE = "rule"                    # 规章
   规范性文件 = "normative"          # 规范性文件
    INTERNAL = "internal"           # 内部制度


class ValidationStatus(Enum):
    """校验状态"""
    VALID = "valid"                 # 有效
    EXPIRED = "expired"             # 已废止
    PARTIALLY_VALID = "partially_valid"  # 部分有效
    INVALID = "invalid"            # 无效
    UNKNOWN = "unknown"            # 未知


@dataclass
class Regulation:
    """法规条目"""
    id: str
    name: str                       # 法规名称
    type: RegulationType            # 法规类型
    article: str                   # 具体条款，如"第XX条"
    content: str                    # 条款内容摘要
    effective_date: str = ""       # 生效日期
    expiry_date: str = ""          # 失效日期
    issuing_authority: str = ""     # 发布机关
    relevance_score: float = 0.0   # 相关度评分


@dataclass
class ValidationResult:
    """校验结果"""
    status: ValidationStatus
    message: str
    suggestions: List[str] = field(default_factory=list)
    related_regulations: List[Regulation] = field(default_factory=list)


class RegulationValidator:
    """法规引用校验器"""
    
    # 常见审计法规库（简化版）
    COMMON_REGULATIONS = {
        "审计法": {
            "type": RegulationType.LAW,
            "issuing_authority": "全国人大常委会",
            "effective_date": "1995-01-01",
            "latest_version": "2022-01-01"  # 最新修订
        },
        "审计法实施条例": {
            "type": RegulationType.REGULATION,
            "issuing_authority": "国务院",
            "effective_date": "1997-10-21"
        },
        "国家审计准则": {
            "type": RegulationType.RULE,
            "issuing_authority": "审计署",
            "effective_date": "2011-01-01"
        },
        "财政违法行为处罚处分条例": {
            "type": RegulationType.REGULATION,
            "issuing_authority": "国务院",
            "effective_date": "2005-02-01"
        },
        "党政主要领导干部和国有企事业单位主要领导人员经济责任审计规定": {
            "type": RegulationType.NORMATIVE,
            "issuing_authority": "中共中央办公厅 国务院办公厅",
            "effective_date": "2019-07-15"
        },
        "领导干部自然资源资产离任审计规定（试行）": {
            "type": RegulationType.NORMATIVE,
            "issuing_authority": "中共中央办公厅 国务院办公厅",
            "effective_date": "2017-06-29"
        },
        "预算法": {
            "type": RegulationType.LAW,
            "issuing_authority": "全国人大常委会",
            "effective_date": "2015-01-01"
        },
        "会计法": {
            "type": RegulationType.LAW,
            "issuing_authority": "全国人大常委会",
            "effective_date": "2017-11-04"
        },
        "政府采购法": {
            "type": RegulationType.LAW,
            "issuing_authority": "全国人大常委会",
            "effective_date": "2003-01-01"
        },
        "招标投标法": {
            "type": RegulationType.LAW,
            "issuing_authority": "全国人大常委会",
            "effective_date": "2000-01-01"
        }
    }
    
    # 法规条款模式
    ARTICLE_PATTERNS = [
        r"第[一二三四五六七八九十百千\d]+条",
        r"第[一二三四五六七八九十百千\d]+款",
        r"第[一二三四五六七八九十百千\d]+项",
        r"第[一二三四五六七八九十百千\d]+目",
    ]
    
    def __init__(self):
        self.custom_regulations: Dict[str, Regulation] = {}
    
    def add_custom_regulation(self, regulation: Regulation):
        """添加自定义法规"""
        self.custom_regulations[regulation.id] = regulation
    
    def validate_citation(
        self,
        regulation_basis: List[str],
        issue_category: str = ""
    ) -> ValidationResult:
        """
        校验法规引用
        
        Args:
            regulation_basis: 法依据列表
            issue_category: 问题类别
        
        Returns:
            校验结果
        """
        if not regulation_basis:
            return ValidationResult(
                status=ValidationStatus.INVALID,
                message="未提供法依据",
                suggestions=["请引用具体的法律法规条款"]
            )
        
        validated_count = 0
        expired_count = 0
        invalid_count = 0
        suggestions = []
        related_regs = []
        
        for citation in regulation_basis:
            # 解析法规引用
            parsed = self._parse_citation(citation)
            if parsed:
                # 校验法规
                result = self._validate_single_regulation(parsed)
                if result["status"] == "valid":
                    validated_count += 1
                elif result["status"] == "expired":
                    expired_count += 1
                else:
                    invalid_count += 1
                
                if result.get("suggestion"):
                    suggestions.extend(result["suggestion"])
            else:
                invalid_count += 1
                suggestions.append(f"无法解析法依据引用: {citation}")
        
        # 综合判断
        if invalid_count > 0:
            status = ValidationStatus.INVALID
            message = f"{invalid_count}条法依据引用无效"
        elif expired_count > 0:
            status = ValidationStatus.PARTIALLY_VALID
            message = f"{expired_count}条法依据已失效或被修订"
        elif validated_count > 0:
            status = ValidationStatus.VALID
            message = f"法依据引用有效（共{validated_count}条）"
        else:
            status = ValidationStatus.UNKNOWN
            message = "无法确定法依据有效性"
        
        return ValidationResult(
            status=status,
            message=message,
            suggestions=suggestions[:5],  # 最多5条建议
            related_regulations=related_regs
        )
    
    def _parse_citation(self, citation: str) -> Optional[Dict[str, str]]:
        """解析法规引用"""
        citation = citation.strip()
        
        # 匹配法规名称和条款
        patterns = [
            r"《(.+?)》第(.+?)条",  # 《法规名》第X条
            r"《(.+?)》(.+?)$",       # 《法规名》其他
            r"(.+?)第(.+?)条",       # 法规名第X条（无书名号）
        ]
        
        for pattern in patterns:
            match = re.search(pattern, citation)
            if match:
                groups = match.groups()
                if len(groups) >= 2:
                    return {
                        "name": groups[0].strip(),
                        "article": groups[1].strip(),
                        "original": citation
                    }
        
        return None
    
    def _validate_single_regulation(self, parsed: Dict[str, str]) -> Dict[str, Any]:
        """校验单条法规"""
        name = parsed.get("name", "")
        
        # 查找法规库
        reg_info = self.COMMON_REGULATIONS.get(name)
        
        if reg_info is None:
            # 尝试模糊匹配
            for known_name in self.COMMON_REGULATIONS.keys():
                if name in known_name or known_name in name:
                    reg_info = self.COMMON_REGULATIONS[known_name]
                    break
        
        if reg_info is None:
            return {
                "status": "unknown",
                "name": name,
                "suggestion": f"法规 '{name}' 未在常用法规库中找到，请确认引用是否准确"
            }
        
        # 检查是否指定了具体条款
        article = parsed.get("article", "")
        if not article:
            return {
                "status": "partially_valid",
                "name": name,
                "suggestion": f"《{name}》引用未指定具体条款，建议补充具体条款编号"
            }
        
        # 检查条款格式
        valid_article = False
        for pattern in self.ARTICLE_PATTERNS:
            if re.search(pattern, article):
                valid_article = True
                break
        
        if not valid_article:
            return {
                "status": "partially_valid",
                "name": name,
                "suggestion": f"条款格式可能不正确: {article}"
            }
        
        return {
            "status": "valid",
            "name": name,
            "article": article
        }
    
    def suggest_regulations(
        self,
        issue_name: str,
        issue_category: str,
        limit: int = 5
    ) -> List[Regulation]:
        """根据问题推荐适用的法规"""
        suggestions = []
        
        # 关键词匹配
        category_keywords = {
            "财务收支": ["审计法", "会计法", "预算法", "财政违法行为处罚处分条例"],
            "资产管理": ["审计法", "国有资产法", "企业国有资产法"],
            "工程项目": ["招标投标法", "政府采购法", "工程建设项目招标投标办法"],
            "政府采购": ["政府采购法", "招标投标法", "政府采购法实施条例"],
            "内部控制": ["国家审计准则", "内部审计准则"],
            "经济责任": ["党政主要领导干部和国有企事业单位主要领导人员经济责任审计规定"],
            "自然资源": ["领导干部自然资源资产离任审计规定（试行）"]
        }
        
        keywords = category_keywords.get(issue_category, [])
        
        for keyword in keywords:
            if keyword in self.COMMON_REGULATIONS:
                reg_info = self.COMMON_REGULATIONS[keyword]
                regulation = Regulation(
                    id=keyword,
                    name=keyword,
                    type=reg_info["type"],
                    article="",
                    content="",
                    effective_date=reg_info.get("effective_date", ""),
                    issuing_authority=reg_info.get("issuing_authority", ""),
                    relevance_score=0.9
                )
                suggestions.append(regulation)
        
        return suggestions[:limit]
    
    def check_completeness(
        self,
        issue_name: str,
        issue_severity: str,
        regulation_basis: List[str]
    ) -> Dict[str, Any]:
        """检查法依据引用的完整性"""
        issues = []
        
        # 检查是否为空
        if not regulation_basis:
            issues.append("缺少法依据引用")
            return {
                "complete": False,
                "issues": issues
            }
        
        # 检查数量
        if len(regulation_basis) < 2:
            issues.append("法依据引用数量偏少，建议至少引用2条相关法规")
        
        # 根据严重程度检查
        if issue_severity == "重大":
            # 重大问题需要更充分的法规支撑
            if len(regulation_basis) < 3:
                issues.append("重大问题建议引用更多法规条款以增强说服力")
        
        # 检查是否引用了具体条款
        has_specific_article = False
        for citation in regulation_basis:
            for pattern in self.ARTICLE_PATTERNS:
                if re.search(pattern, citation):
                    has_specific_article = True
                    break
            if has_specific_article:
                break
        
        if not has_specific_article:
            issues.append("建议引用具体条款而非仅引用法规名称")
        
        return {
            "complete": len(issues) == 0,
            "issues": issues
        }


# 全局校验器实例
regulation_validator = RegulationValidator()


# 便捷函数
def validate_regulation_citation(
    regulation_basis: List[str],
    issue_category: str = ""
) -> ValidationResult:
    """校验法规引用"""
    return regulation_validator.validate_citation(regulation_basis, issue_category)


def suggest_regulations_for_issue(
    issue_name: str,
    issue_category: str,
    limit: int = 5
) -> List[Regulation]:
    """推荐适用法规"""
    return regulation_validator.suggest_regulations(issue_name, issue_category, limit)


def check_regulation_completeness(
    issue_name: str,
    issue_severity: str,
    regulation_basis: List[str]
) -> Dict[str, Any]:
    """检查法依据完整性"""
    return regulation_validator.check_completeness(issue_name, issue_severity, regulation_basis)
