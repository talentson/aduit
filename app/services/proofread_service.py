"""
全文校对服务
提供文本校对、错误检查和格式验证功能
"""

from typing import Dict, Any, List, Optional
from datetime import datetime
import re

from app.adapters.llm_adapter import LLMAdapter
from app.core.logger import logger


class ProofreadResult:
    """校对结果"""
    
    def __init__(
        self,
        errors: List[Dict[str, Any]],
        warnings: List[Dict[str, Any]],
        suggestions: List[str],
        score: float,
        proofread_at: datetime
    ):
        self.errors = errors
        self.warnings = warnings
        self.suggestions = suggestions
        self.score = score
        self.proofread_at = proofread_at
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "errors": self.errors,
            "warnings": self.warnings,
            "suggestions": self.suggestions,
            "score": self.score,
            "proofread_at": self.proofread_at.isoformat(),
            "error_count": len(self.errors),
            "warning_count": len(self.warnings)
        }


class ProofreadService:
    """全文校对服务"""
    
    def __init__(self, llm_adapter: LLMAdapter):
        """
        初始化校对服务
        
        Args:
            llm_adapter: LLM适配器
        """
        self.llm_adapter = llm_adapter
    
    async def proofread(
        self,
        content: str,
        check_types: Optional[List[str]] = None
    ) -> ProofreadResult:
        """
        校对文本
        
        Args:
            content: 待校对内容
            check_types: 检查类型列表(spelling, grammar, format, all)
            
        Returns:
            校对结果
        """
        logger.info("开始全文校对")
        
        if not check_types:
            check_types = ["spelling", "grammar", "format"]
        
        errors = []
        warnings = []
        suggestions = []
        
        # 1. 基础检查
        if "spelling" in check_types:
            spelling_errors = self._check_spelling(content)
            errors.extend(spelling_errors)
        
        if "grammar" in check_types:
            grammar_errors = self._check_grammar(content)
            errors.extend(grammar_errors)
        
        if "format" in check_types:
            format_warnings = self._check_format(content)
            warnings.extend(format_warnings)
        
        # 2. LLM深度校对
        try:
            llm_result = await self._llm_proofread(content)
            errors.extend(llm_result.get("errors", []))
            warnings.extend(llm_result.get("warnings", []))
            suggestions.extend(llm_result.get("suggestions", []))
        except Exception as e:
            logger.error(f"LLM校对失败: {e}")
        
        # 3. 计算得分
        score = self._calculate_score(content, errors, warnings)
        
        result = ProofreadResult(
            errors=errors,
            warnings=warnings,
            suggestions=suggestions,
            score=score,
            proofread_at=datetime.utcnow()
        )
        
        logger.info(
            f"校对完成, 错误: {len(errors)}, "
            f"警告: {len(warnings)}, 得分: {score}"
        )
        
        return result
    
    def _check_spelling(self, content: str) -> List[Dict[str, Any]]:
        """
        检查拼写错误
        
        Args:
            content: 内容
            
        Returns:
            错误列表
        """
        errors = []
        
        # 常见错别字检查
        common_typos = {
            "帐户": "账户",
            "帐号": "账号",
            "登陆": "登录",
            "申核": "审核",
            "查检": "检查"
        }
        
        for wrong, correct in common_typos.items():
            if wrong in content:
                # 找到所有出现位置
                for match in re.finditer(wrong, content):
                    errors.append({
                        "type": "spelling",
                        "position": match.start(),
                        "wrong": wrong,
                        "correct": correct,
                        "message": f"错别字: '{wrong}' 应为 '{correct}'",
                        "severity": "error"
                    })
        
        return errors
    
    def _check_grammar(self, content: str) -> List[Dict[str, Any]]:
        """
        检查语法错误
        
        Args:
            content: 内容
            
        Returns:
            错误列表
        """
        errors = []
        
        # 检查重复词语
        duplicate_pattern = r'(\b\w+\b)\s+\1'
        for match in re.finditer(duplicate_pattern, content):
            word = match.group(1)
            errors.append({
                "type": "grammar",
                "position": match.start(),
                "message": f"重复词语: '{word}'",
                "severity": "warning"
            })
        
        # 检查标点符号
        # 连续标点
        punctuation_pattern = r'[。，、；：？！]{2,}'
        for match in re.finditer(punctuation_pattern, content):
            errors.append({
                "type": "grammar",
                "position": match.start(),
                "message": f"连续标点符号: '{match.group()}'",
                "severity": "warning"
            })
        
        return errors
    
    def _check_format(self, content: str) -> List[Dict[str, Any]]:
        """
        检查格式问题
        
        Args:
            content: 内容
            
        Returns:
            警告列表
        """
        warnings = []
        
        # 检查段落长度
        paragraphs = content.split('\n\n')
        for i, para in enumerate(paragraphs):
            if len(para) > 500:
                warnings.append({
                    "type": "format",
                    "position": i,
                    "message": f"段落过长({len(para)}字符),建议分段",
                    "severity": "info"
                })
        
        # 检查空行过多
        if '\n\n\n' in content:
            warnings.append({
                "type": "format",
                "message": "存在过多空行,建议调整格式",
                "severity": "info"
            })
        
        return warnings
    
    async def _llm_proofread(self, content: str) -> Dict[str, Any]:
        """
        使用LLM进行深度校对
        
        Args:
            content: 内容
            
        Returns:
            校对结果
        """
        prompt = f"""
请对以下文本进行校对,检查以下问题:
1. 错别字和用词错误
2. 语法错误
3. 表达不当
4. 逻辑问题
5. 格式问题

文本内容:
{content[:2000]}

请以JSON格式返回结果,包含:
- errors: 错误列表
- warnings: 警告列表
- suggestions: 改进建议
"""
        
        try:
            response = await self.llm_adapter.client.generate(
                prompt=prompt,
                temperature=0.3,
                max_tokens=2000
            )
            
            # 解析响应
            import json
            if "{" in response and "}" in response:
                try:
                    return json.loads(response)
                except:
                    pass
            
            return {
                "errors": [],
                "warnings": [],
                "suggestions": [response]
            }
        
        except Exception as e:
            logger.error(f"LLM校对失败: {e}")
            return {
                "errors": [],
                "warnings": [],
                "suggestions": []
            }
    
    def _calculate_score(
        self,
        content: str,
        errors: List[Dict[str, Any]],
        warnings: List[Dict[str, Any]]
    ) -> float:
        """
        计算校对得分
        
        Args:
            content: 内容
            errors: 错误列表
            warnings: 警告列表
            
        Returns:
            得分(0-100)
        """
        if not content:
            return 0.0
        
        # 基础分100
        score = 100.0
        
        # 每个错误扣5分
        error_count = len([e for e in errors if e.get("severity") == "error"])
        score -= error_count * 5
        
        # 每个警告扣2分
        warning_count = len([w for w in warnings if w.get("severity") == "warning"])
        score -= warning_count * 2
        
        # 每个提示扣1分
        info_count = len([w for w in warnings if w.get("severity") == "info"])
        score -= info_count * 1
        
        # 确保得分在0-100之间
        return max(0.0, min(100.0, score))
    
    async def batch_proofread(
        self,
        contents: List[str]
    ) -> List[ProofreadResult]:
        """
        批量校对
        
        Args:
            contents: 内容列表
            
        Returns:
            校对结果列表
        """
        results = []
        
        for content in contents:
            try:
                result = await self.proofread(content)
                results.append(result)
            except Exception as e:
                logger.error(f"批量校对失败: {e}")
        
        return results
