"""
规则优化器
分析规则性能模式，提供优化建议
"""

import re
from typing import Dict, List, Any, Optional
from collections import Counter
from datetime import datetime

from app.core.logger import logger


class RuleOptimizer:
    """规则优化器"""

    def __init__(self):
        """初始化规则优化器"""
        logger.info("RuleOptimizer initialized")

    def expand_keywords(self, rule_id: str, matched_cases: List[Dict[str, Any]],
                       top_k: int = 5) -> List[str]:
        """
        扩展关键词

        Args:
            rule_id: 规则ID
            matched_cases: 匹配的案例列表
            top_k: 返回建议数量

        Returns:
            List[str]: 建议的新关键词列表
        """
        try:
            if not matched_cases:
                return []

            # 收集所有案例中的词汇
            all_words = []
            for case in matched_cases:
                content = case.get('content', '')
                # 简单分词（按空格和标点）
                words = re.findall(r'[\u4e00-\u9fff]+', content)  # 提取中文词汇
                all_words.extend(words)

            # 统计词频
            word_freq = Counter(all_words)

            # 过滤常见词和停用词
            stopwords = {'的', '了', '是', '在', '有', '和', '等', '中', '为', '以'}
            filtered_words = [
                (word, freq) for word, freq in word_freq.items()
                if word not in stopwords and len(word) >= 2 and freq >= 2
            ]

            # 按频率排序
            filtered_words.sort(key=lambda x: x[1], reverse=True)

            # 返回前top_k个词
            suggested_keywords = [word for word, freq in filtered_words[:top_k]]

            logger.info(f"Suggested {len(suggested_keywords)} keywords for rule {rule_id}")
            return suggested_keywords

        except Exception as e:
            logger.error(f"Failed to expand keywords: {str(e)}")
            return []

    def refine_patterns(self, rule_id: str, false_positive_cases: List[Dict[str, Any]]) -> Optional[str]:
        """
        优化正则模式

        Args:
            rule_id: 规则ID
            false_positive_cases: 假阳性案例列表

        Returns:
            Optional[str]: 优化后的正则模式
        """
        try:
            if not false_positive_cases:
                return None

            # 分析假阳性案例的特征
            # 找出导致误报的共同模式
            
            # 这里简化实现，实际应该：
            # 1. 分析假阳性案例的共同特征
            # 2. 识别导致误报的模式
            # 3. 调整正则表达式以排除这些模式

            # 示例：如果假阳性案例都包含某个特定词汇，添加排除模式
            common_words = []
            for case in false_positive_cases:
                content = case.get('content', '')
                words = re.findall(r'[\u4e00-\u9fff]+', content)
                common_words.extend(words)

            word_freq = Counter(common_words)
            most_common = word_freq.most_common(3)

            if most_common:
                # 构建排除模式
                exclude_words = [word for word, freq in most_common if freq >= 2]
                if exclude_words:
                    # 返回优化建议（不直接修改模式）
                    suggestion = f"Consider excluding contexts containing: {', '.join(exclude_words)}"
                    logger.info(f"Pattern refinement suggestion for rule {rule_id}: {suggestion}")
                    return suggestion

            return None

        except Exception as e:
            logger.error(f"Failed to refine patterns: {str(e)}")
            return None

    def merge_similar_rules(self, rule_ids: List[str], 
                           rules: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        建议合并相似规则

        Args:
            rule_ids: 规则ID列表
            rules: 规则数据

        Returns:
            Optional[Dict[str, Any]]: 合并建议
        """
        try:
            if len(rule_ids) < 2:
                return None

            # 收集规则信息
            rule_infos = []
            for rule_id in rule_ids:
                if rule_id in rules:
                    rule = rules[rule_id]
                    rule_infos.append({
                        'id': rule_id,
                        'keywords': set(rule.get('keywords', [])),
                        'category': rule.get('category', ''),
                        'patterns': set(rule.get('patterns', []))
                    })

            if len(rule_infos) < 2:
                return None

            # 计算规则相似度
            # 基于关键词重叠度
            all_keywords = [r['keywords'] for r in rule_infos]
            keyword_overlap = self._calculate_set_overlap(all_keywords)

            # 基于类别相同性
            categories = [r['category'] for r in rule_infos]
            same_category = len(set(categories)) == 1

            # 如果相似度足够高，建议合并
            if keyword_overlap > 0.8 and same_category:
                # 合并关键词
                merged_keywords = set()
                for keywords in all_keywords:
                    merged_keywords.update(keywords)

                # 合并模式
                merged_patterns = set()
                for r in rule_infos:
                    merged_patterns.update(r['patterns'])

                suggestion = {
                    'type': 'merge',
                    'rule_ids': rule_ids,
                    'reason': f"High similarity ({keyword_overlap:.2f}) and same category",
                    'merged_keywords': list(merged_keywords),
                    'merged_patterns': list(merged_patterns),
                    'category': categories[0],
                    'priority': 'medium'
                }

                logger.info(f"Suggested merge for rules {rule_ids}")
                return suggestion

            return None

        except Exception as e:
            logger.error(f"Failed to merge similar rules: {str(e)}")
            return None

    def split_overly_broad_rules(self, rule_id: str, 
                                rule: Dict[str, Any],
                                matched_cases: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        """
        建议拆分过于宽泛的规则

        Args:
            rule_id: 规则ID
            rule: 规则数据
            matched_cases: 匹配的案例列表

        Returns:
            Optional[Dict[str, Any]]: 拆分建议
        """
        try:
            # 检查规则是否过于宽泛
            keywords = rule.get('keywords', [])
            patterns = rule.get('patterns', [])

            # 如果关键词太少或模式太宽泛，可能需要拆分
            if len(keywords) < 2 and len(patterns) == 0:
                return None

            # 分析匹配案例的类别分布
            category_dist = Counter()
            for case in matched_cases:
                category = case.get('category', '未分类')
                category_dist[category] += 1

            # 如果案例分布在多个不同类别，建议拆分
            if len(category_dist) > 2:
                # 为每个主要类别创建新规则建议
                split_suggestions = []
                for category, count in category_dist.most_common(3):
                    if count >= 5:  # 至少5个案例
                        split_suggestions.append({
                            'category': category,
                            'keywords': keywords[:3],  # 使用部分关键词
                            'estimated_matches': count
                        })

                if len(split_suggestions) > 1:
                    suggestion = {
                        'type': 'split',
                        'rule_id': rule_id,
                        'reason': f"Rule matches {len(category_dist)} different categories",
                        'split_suggestions': split_suggestions,
                        'priority': 'low'
                    }

                    logger.info(f"Suggested split for rule {rule_id}")
                    return suggestion

            return None

        except Exception as e:
            logger.error(f"Failed to split overly broad rules: {str(e)}")
            return None

    def analyze_rule_performance(self, rules: Dict[str, Any],
                                performance_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        分析规则性能

        Args:
            rules: 规则数据
            performance_data: 性能数据

        Returns:
            Dict[str, Any]: 性能分析结果
        """
        try:
            analysis = {
                'total_rules': len(rules),
                'rules_with_performance': len(performance_data),
                'performance_distribution': {
                    'high': 0,  # > 0.8
                    'medium': 0,  # 0.5-0.8
                    'low': 0  # < 0.5
                },
                'issues': [],
                'recommendations': []
            }

            for rule_id, perf in performance_data.items():
                score = perf.get('performance_score', 0)

                if score > 0.8:
                    analysis['performance_distribution']['high'] += 1
                elif score > 0.5:
                    analysis['performance_distribution']['medium'] += 1
                else:
                    analysis['performance_distribution']['low'] += 1

                    # 记录低性能问题
                    analysis['issues'].append({
                        'rule_id': rule_id,
                        'type': 'low_performance',
                        'score': score,
                        'matches': perf.get('matches', 0)
                    })

            # 生成建议
            if analysis['performance_distribution']['low'] > 0:
                analysis['recommendations'].append({
                    'type': 'disable_low_performance',
                    'count': analysis['performance_distribution']['low'],
                    'reason': 'Disable rules with performance score < 0.5'
                })

            logger.info(f"Performance analysis completed: {analysis['performance_distribution']}")
            return analysis

        except Exception as e:
            logger.error(f"Failed to analyze rule performance: {str(e)}")
            return {'error': str(e)}

    def _calculate_set_overlap(self, sets: List[set]) -> float:
        """
        计算集合重叠度

        Args:
            sets: 集合列表

        Returns:
            float: 重叠度（0-1）
        """
        if len(sets) < 2:
            return 0.0

        # 计算所有集合的交集
        intersection = sets[0]
        for s in sets[1:]:
            intersection = intersection & s

        # 计算所有集合的并集
        union = sets[0]
        for s in sets[1:]:
            union = union | s

        # Jaccard相似度
        if len(union) == 0:
            return 0.0

        return len(intersection) / len(union)

    def generate_optimization_suggestions(self, rules: Dict[str, Any],
                                         performance_data: Dict[str, Any],
                                         feedback_data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        生成优化建议

        Args:
            rules: 规则数据
            performance_data: 性能数据
            feedback_data: 反馈数据

        Returns:
            List[Dict[str, Any]]: 优化建议列表
        """
        suggestions = []

        try:
            # 1. 性能分析
            perf_analysis = self.analyze_rule_performance(rules, performance_data)
            suggestions.extend(perf_analysis.get('recommendations', []))

            # 2. 关键词扩展建议
            for rule_id, feedbacks in feedback_data.items():
                true_positives = [fb for fb in feedbacks if fb.get('is_true_positive')]
                if len(true_positives) >= 5:
                    # 有足够的真阳性案例，建议扩展关键词
                    suggested_keywords = self.expand_keywords(rule_id, true_positives)
                    if suggested_keywords:
                        suggestions.append({
                            'type': 'expand_keywords',
                            'rule_id': rule_id,
                            'keywords': suggested_keywords,
                            'reason': f"Based on {len(true_positives)} true positive cases",
                            'priority': 'medium'
                        })

            # 3. 模式优化建议
            for rule_id, feedbacks in feedback_data.items():
                false_positives = [fb for fb in feedbacks if not fb.get('is_true_positive')]
                if len(false_positives) >= 3:
                    # 有足够的假阳性案例，建议优化模式
                    pattern_suggestion = self.refine_patterns(rule_id, false_positives)
                    if pattern_suggestion:
                        suggestions.append({
                            'type': 'refine_pattern',
                            'rule_id': rule_id,
                            'suggestion': pattern_suggestion,
                            'reason': f"Based on {len(false_positives)} false positive cases",
                            'priority': 'high'
                        })

            logger.info(f"Generated {len(suggestions)} optimization suggestions")
            return suggestions

        except Exception as e:
            logger.error(f"Failed to generate optimization suggestions: {str(e)}")
            return []
