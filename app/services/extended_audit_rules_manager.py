"""
扩展的审计规则管理器
在现有AuditRulesManager基础上添加性能反馈、自动禁用和优化建议功能
"""

import json
import time
import asyncio
from typing import Dict, List, Any, Optional
from pathlib import Path
from datetime import datetime, timedelta

from app.core.logger import logger
from app.services.audit_rules_manager import AuditRulesManager, RulePerformance


class ExtendedAuditRulesManager(AuditRulesManager):
    """扩展的审计规则管理器"""

    def __init__(self, config=None):
        """
        初始化扩展的规则管理器

        Args:
            config: 规则配置
        """
        super().__init__(config)
        
        # 加载反馈数据
        self.feedback_file = Path("app/data/rule_feedbacks.json")
        self.feedbacks: Dict[str, List[Dict[str, Any]]] = {}
        self._load_feedbacks()
        
        logger.info("ExtendedAuditRulesManager initialized")

    def _load_feedbacks(self) -> bool:
        """
        加载反馈数据

        Returns:
            bool: 是否成功加载
        """
        try:
            if self.feedback_file.exists():
                with open(self.feedback_file, 'r', encoding='utf-8') as f:
                    self.feedbacks = json.load(f)
                logger.info(f"Loaded feedbacks for {len(self.feedbacks)} rules")
                return True
            else:
                self.feedbacks = {}
                return False
        except Exception as e:
            logger.error(f"Failed to load feedbacks: {str(e)}")
            self.feedbacks = {}
            return False

    def _save_feedbacks(self) -> bool:
        """
        保存反馈数据

        Returns:
            bool: 是否成功保存
        """
        try:
            self.feedback_file.parent.mkdir(parents=True, exist_ok=True)
            
            with open(self.feedback_file, 'w', encoding='utf-8') as f:
                json.dump(self.feedbacks, f, ensure_ascii=False, indent=2)
            
            return True
        except Exception as e:
            logger.error(f"Failed to save feedbacks: {str(e)}")
            return False

    def apply_feedback(self, rule_id: str, is_true_positive: bool, 
                      case_id: Optional[str] = None, 
                      user_id: Optional[str] = None,
                      comment: Optional[str] = None) -> bool:
        """
        应用规则反馈

        Args:
            rule_id: 规则ID
            is_true_positive: 是否为真阳性
            case_id: 案例ID
            user_id: 用户ID
            comment: 反馈备注

        Returns:
            bool: 是否成功应用
        """
        try:
            # 记录反馈
            feedback = {
                'is_true_positive': is_true_positive,
                'case_id': case_id,
                'user_id': user_id,
                'comment': comment,
                'timestamp': datetime.now().isoformat()
            }

            if rule_id not in self.feedbacks:
                self.feedbacks[rule_id] = []
            
            self.feedbacks[rule_id].append(feedback)

            # 更新性能指标
            if rule_id in self.rule_performance:
                perf = self.rule_performance[rule_id]
                
                if is_true_positive:
                    perf.true_positives += 1
                else:
                    perf.false_positives += 1

                # 重新计算置信度
                total = perf.true_positives + perf.false_positives
                if total > 0:
                    perf.confidence = perf.true_positives / total

                # 更新性能分数
                perf.performance_score = self._calculate_performance_score(perf)

            # 保存数据
            self._save_feedbacks()
            self._save_performance()

            logger.info(f"Applied feedback for rule {rule_id}: is_true_positive={is_true_positive}")
            return True

        except Exception as e:
            logger.error(f"Failed to apply feedback: {str(e)}")
            return False

    def auto_disable_low_performance(self, threshold: float = 0.3) -> List[str]:
        """
        自动禁用低性能规则

        Args:
            threshold: 性能阈值

        Returns:
            List[str]: 被禁用的规则ID列表
        """
        disabled_rules = []

        try:
            for rule_id, perf in self.rule_performance.items():
                # 检查性能分数是否低于阈值
                if perf.performance_score < threshold and perf.matches > 10:
                    # 禁用规则
                    if rule_id in self.rules:
                        rule = self.rules[rule_id]
                        if rule.enabled:
                            rule.enabled = False
                            disabled_rules.append(rule_id)
                            logger.info(f"Auto-disabled rule {rule_id} due to low performance: {perf.performance_score}")

            # 保存规则
            if disabled_rules:
                self._save_rules()

            logger.info(f"Auto-disabled {len(disabled_rules)} rules")
            return disabled_rules

        except Exception as e:
            logger.error(f"Failed to auto-disable rules: {str(e)}")
            return []

    def suggest_keyword_expansion(self, rule_id: str, top_k: int = 5) -> List[str]:
        """
        建议关键词扩展

        Args:
            rule_id: 规则ID
            top_k: 返回建议数量

        Returns:
            List[str]: 建议的关键词列表
        """
        try:
            # 获取规则的反馈案例
            if rule_id not in self.feedbacks:
                return []

            # 收集真阳性案例
            true_positive_cases = [
                fb for fb in self.feedbacks[rule_id]
                if fb.get('is_true_positive', False)
            ]

            if not true_positive_cases:
                return []

            # 分析案例内容，提取高频词
            # 这里简化实现，实际应该分析案例内容
            # 假设从案例ID中提取关键词
            
            suggested_keywords = []
            
            try:
                from app.services.extraction.extractors.keyword_extractor import KeywordExtractor
                extractor = KeywordExtractor()
                case_text = " ".join(cases[:10])
                if case_text:
                    result = asyncio.run(extractor.extract(case_text))
                    if result and result.entities:
                        suggested_keywords = [e.text for e in result.entities]
            except ImportError:
                pass

            logger.info(f"Suggested {len(suggested_keywords)} keywords for rule {rule_id}")
            return suggested_keywords[:top_k]

        except Exception as e:
            logger.error(f"Failed to suggest keyword expansion: {str(e)}")
            return []

    def generate_optimization_report(self) -> Dict[str, Any]:
        """
        生成优化报告

        Returns:
            Dict[str, Any]: 优化报告
        """
        try:
            report = {
                'generated_at': datetime.now().isoformat(),
                'total_rules': len(self.rules),
                'enabled_rules': sum(1 for r in self.rules.values() if r.enabled),
                'disabled_rules': sum(1 for r in self.rules.values() if not r.enabled),
                'performance_summary': {},
                'low_performance_rules': [],
                'high_performance_rules': [],
                'suggestions': []
            }

            # 性能统计
            performance_scores = []
            for rule_id, perf in self.rule_performance.items():
                performance_scores.append(perf.performance_score)

                if perf.performance_score < 0.3 and perf.matches > 10:
                    report['low_performance_rules'].append({
                        'rule_id': rule_id,
                        'performance_score': perf.performance_score,
                        'matches': perf.matches,
                        'confidence': perf.confidence
                    })

                if perf.performance_score > 0.8:
                    report['high_performance_rules'].append({
                        'rule_id': rule_id,
                        'performance_score': perf.performance_score,
                        'matches': perf.matches,
                        'confidence': perf.confidence
                    })

            # 性能摘要
            if performance_scores:
                report['performance_summary'] = {
                    'avg_performance': sum(performance_scores) / len(performance_scores),
                    'max_performance': max(performance_scores),
                    'min_performance': min(performance_scores),
                    'rules_with_performance': len(performance_scores)
                }

            # 生成建议
            # 1. 低性能规则建议禁用
            for rule_info in report['low_performance_rules']:
                report['suggestions'].append({
                    'type': 'disable',
                    'rule_id': rule_info['rule_id'],
                    'reason': f"Low performance score: {rule_info['performance_score']:.2f}",
                    'priority': 'high'
                })

            # 2. 高性能规则建议扩展
            for rule_info in report['high_performance_rules']:
                suggested_keywords = self.suggest_keyword_expansion(rule_info['rule_id'])
                if suggested_keywords:
                    report['suggestions'].append({
                        'type': 'expand_keywords',
                        'rule_id': rule_info['rule_id'],
                        'suggested_keywords': suggested_keywords,
                        'reason': f"High performance rule, can expand keywords",
                        'priority': 'medium'
                    })

            logger.info(f"Generated optimization report with {len(report['suggestions'])} suggestions")
            return report

        except Exception as e:
            logger.error(f"Failed to generate optimization report: {str(e)}")
            return {
                'error': str(e),
                'generated_at': datetime.now().isoformat()
            }

    def _calculate_performance_score(self, perf: RulePerformance) -> float:
        """
        计算性能分数

        Args:
            perf: 性能数据

        Returns:
            float: 性能分数（0-1）
        """
        if perf.matches == 0:
            return 0.0

        # 综合考虑置信度、匹配次数和时间衰减
        confidence_score = perf.confidence
        
        # 匹配次数分数（对数缩放）
        import math
        match_score = min(1.0, math.log10(perf.matches + 1) / 3)

        # 时间衰减（最近使用的规则得分更高）
        days_since_last_use = (time.time() - perf.last_used) / 86400
        time_score = max(0.1, 1.0 - days_since_last_use / 30)  # 30天衰减

        # 综合分数
        performance_score = (
            0.5 * confidence_score +
            0.3 * match_score +
            0.2 * time_score
        )

        return performance_score

    def _save_performance(self) -> bool:
        """
        保存性能数据

        Returns:
            bool: 是否成功保存
        """
        try:
            perf_file = Path(self.config.rule_performance_file)
            perf_file.parent.mkdir(parents=True, exist_ok=True)

            perf_data = {}
            for rule_id, perf in self.rule_performance.items():
                perf_data[rule_id] = {
                    'matches': perf.matches,
                    'false_positives': perf.false_positives,
                    'true_positives': perf.true_positives,
                    'last_used': perf.last_used,
                    'confidence': perf.confidence,
                    'performance_score': perf.performance_score
                }

            with open(perf_file, 'w', encoding='utf-8') as f:
                json.dump(perf_data, f, ensure_ascii=False, indent=2)

            return True
        except Exception as e:
            logger.error(f"Failed to save performance: {str(e)}")
            return False

    def _save_rules(self) -> bool:
        """
        保存规则数据

        Returns:
            bool: 是否成功保存
        """
        try:
            rules_file = Path(self.config.rules_file)
            rules_file.parent.mkdir(parents=True, exist_ok=True)

            rules_data = []
            for rule in self.rules.values():
                rules_data.append({
                    'id': rule.id,
                    'category': rule.category,
                    'keywords': rule.keywords,
                    'severity': rule.severity,
                    'regulations': rule.regulations,
                    'suggestion': rule.suggestion,
                    'patterns': rule.patterns,
                    'min_amount': rule.min_amount,
                    'max_amount': rule.max_amount,
                    'context_window': rule.context_window,
                    'enabled': rule.enabled,
                    'created_at': rule.created_at,
                    'updated_at': rule.updated_at,
                    'version': rule.version
                })

            with open(rules_file, 'w', encoding='utf-8') as f:
                json.dump(rules_data, f, ensure_ascii=False, indent=2)

            return True
        except Exception as e:
            logger.error(f"Failed to save rules: {str(e)}")
            return False
