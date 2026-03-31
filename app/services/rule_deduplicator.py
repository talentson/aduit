"""
规则去重功能
识别和删除重复的审计规则，合并性能数据
"""

import json
from typing import Dict, List, Any, Optional, Tuple
from pathlib import Path
from collections import defaultdict

from app.core.logger import logger


class RuleDeduplicator:
    """规则去重器"""

    def __init__(self, rules_file: str = "app/data/audit_rules.json"):
        """
        初始化规则去重器

        Args:
            rules_file: 规则文件路径
        """
        self.rules_file = Path(rules_file)
        self.rules: List[Dict[str, Any]] = []
        self.performance_data: Dict[str, Any] = {}
        
        logger.info(f"RuleDeduplicator initialized with file: {rules_file}")

    def load_rules(self) -> bool:
        """
        加载规则数据

        Returns:
            bool: 是否成功加载
        """
        try:
            if self.rules_file.exists():
                with open(self.rules_file, 'r', encoding='utf-8') as f:
                    self.rules = json.load(f)
                logger.info(f"Loaded {len(self.rules)} rules")
                return True
            else:
                logger.warning(f"Rules file not found: {self.rules_file}")
                return False
        except Exception as e:
            logger.error(f"Failed to load rules: {str(e)}")
            return False

    def load_performance_data(self, performance_file: str = "app/data/rule_performance.json") -> bool:
        """
        加载性能数据

        Args:
            performance_file: 性能数据文件路径

        Returns:
            bool: 是否成功加载
        """
        try:
            perf_path = Path(performance_file)
            if perf_path.exists():
                with open(perf_path, 'r', encoding='utf-8') as f:
                    self.performance_data = json.load(f)
                logger.info(f"Loaded performance data for {len(self.performance_data)} rules")
                return True
            else:
                logger.warning(f"Performance file not found: {perf_path}")
                return False
        except Exception as e:
            logger.error(f"Failed to load performance data: {str(e)}")
            return False

    def find_duplicates(self) -> Dict[str, List[str]]:
        """
        查找重复规则

        Returns:
            Dict[str, List[str]]: 重复规则映射 {主规则ID: [重复规则ID列表]}
        """
        duplicates = defaultdict(list)
        
        # 按关键词和类别分组
        rule_groups = defaultdict(list)
        for rule in self.rules:
            # 创建规则签名（基于关键词和类别）
            keywords = tuple(sorted(rule.get('keywords', [])))
            category = rule.get('category', '')
            signature = (category, keywords)
            rule_groups[signature].append(rule)

        # 识别重复组
        for signature, group in rule_groups.items():
            if len(group) > 1:
                # 找到主规则（通常是R开头的，而不是E开头的）
                main_rule = None
                duplicate_rules = []

                for rule in group:
                    rule_id = rule.get('id', '')
                    if rule_id.startswith('R'):
                        main_rule = rule
                    else:
                        duplicate_rules.append(rule)

                # 如果没有R开头的规则，使用第一个作为主规则
                if main_rule is None:
                    main_rule = group[0]
                    duplicate_rules = group[1:]

                if main_rule and duplicate_rules:
                    main_id = main_rule.get('id')
                    duplicate_ids = [r.get('id') for r in duplicate_rules]
                    duplicates[main_id] = duplicate_ids
                    logger.info(f"Found duplicates: {main_id} <- {duplicate_ids}")

        return dict(duplicates)

    def merge_performance_data(self, main_rule_id: str, duplicate_rule_ids: List[str]) -> Dict[str, Any]:
        """
        合并性能数据

        Args:
            main_rule_id: 主规则ID
            duplicate_rule_ids: 重复规则ID列表

        Returns:
            Dict[str, Any]: 合并后的性能数据
        """
        merged_performance = {
            'matches': 0,
            'false_positives': 0,
            'true_positives': 0,
            'confidence': 0.0,
            'performance_score': 0.0
        }

        # 收集所有规则的性能数据
        all_rule_ids = [main_rule_id] + duplicate_rule_ids
        valid_performances = []

        for rule_id in all_rule_ids:
            if rule_id in self.performance_data:
                perf = self.performance_data[rule_id]
                valid_performances.append(perf)

                # 累加计数
                merged_performance['matches'] += perf.get('matches', 0)
                merged_performance['false_positives'] += perf.get('false_positives', 0)
                merged_performance['true_positives'] += perf.get('true_positives', 0)

        # 计算平均置信度和性能分数
        if valid_performances:
            merged_performance['confidence'] = sum(
                p.get('confidence', 0.5) for p in valid_performances
            ) / len(valid_performances)
            
            merged_performance['performance_score'] = sum(
                p.get('performance_score', 0.0) for p in valid_performances
            ) / len(valid_performances)

        logger.info(f"Merged performance for {main_rule_id}: {merged_performance}")
        return merged_performance

    def deduplicate_rules(self, dry_run: bool = False) -> Dict[str, Any]:
        """
        执行规则去重

        Args:
            dry_run: 是否为试运行（不实际修改文件）

        Returns:
            Dict[str, Any]: 去重结果
        """
        # 加载数据
        if not self.load_rules():
            return {
                'success': False,
                'error': 'Failed to load rules'
            }

        self.load_performance_data()

        # 查找重复规则
        duplicates = self.find_duplicates()

        if not duplicates:
            logger.info("No duplicates found")
            return {
                'success': True,
                'duplicates_found': 0,
                'rules_removed': 0,
                'message': 'No duplicates found'
            }

        # 统计信息
        total_duplicates = sum(len(ids) for ids in duplicates.values())
        rules_to_remove = []
        merged_performances = {}

        # 处理每组重复规则
        for main_rule_id, duplicate_ids in duplicates.items():
            # 合并性能数据
            merged_perf = self.merge_performance_data(main_rule_id, duplicate_ids)
            merged_performances[main_rule_id] = merged_perf

            # 记录要删除的规则
            rules_to_remove.extend(duplicate_ids)

            logger.info(f"Will remove duplicates {duplicate_ids} and keep {main_rule_id}")

        # 如果不是试运行，执行删除
        if not dry_run:
            # 过滤掉要删除的规则
            filtered_rules = [
                rule for rule in self.rules
                if rule.get('id') not in rules_to_remove
            ]

            # 保存更新后的规则
            try:
                with open(self.rules_file, 'w', encoding='utf-8') as f:
                    json.dump(filtered_rules, f, ensure_ascii=False, indent=2)
                
                logger.info(f"Saved {len(filtered_rules)} rules (removed {len(rules_to_remove)})")

                # 更新性能数据文件
                if self.performance_data:
                    # 移除重复规则的性能数据
                    for rule_id in rules_to_remove:
                        self.performance_data.pop(rule_id, None)

                    # 更新主规则的性能数据
                    for main_rule_id, merged_perf in merged_performances.items():
                        if main_rule_id in self.performance_data:
                            self.performance_data[main_rule_id].update(merged_perf)

                    # 保存性能数据
                    perf_file = Path("app/data/rule_performance.json")
                    with open(perf_file, 'w', encoding='utf-8') as f:
                        json.dump(self.performance_data, f, ensure_ascii=False, indent=2)

            except Exception as e:
                logger.error(f"Failed to save rules: {str(e)}")
                return {
                    'success': False,
                    'error': f'Failed to save rules: {str(e)}'
                }

        # 返回结果
        result = {
            'success': True,
            'duplicates_found': len(duplicates),
            'rules_removed': len(rules_to_remove),
            'duplicate_groups': duplicates,
            'merged_performances': merged_performances,
            'dry_run': dry_run
        }

        logger.info(f"Deduplication completed: {result}")
        return result

    def validate_no_duplicates(self) -> Tuple[bool, List[str]]:
        """
        验证规则中无重复

        Returns:
            Tuple[bool, List[str]]: (是否无重复, 重复规则ID列表)
        """
        self.load_rules()
        duplicates = self.find_duplicates()

        if duplicates:
            duplicate_ids = []
            for main_id, dup_ids in duplicates.items():
                duplicate_ids.extend(dup_ids)
            return False, duplicate_ids
        
        return True, []


def deduplicate_audit_rules(rules_file: str = "app/data/audit_rules.json",
                           dry_run: bool = False) -> Dict[str, Any]:
    """
    便捷函数：执行规则去重

    Args:
        rules_file: 规则文件路径
        dry_run: 是否为试运行

    Returns:
        Dict[str, Any]: 去重结果
    """
    deduplicator = RuleDeduplicator(rules_file)
    return deduplicator.deduplicate_rules(dry_run=dry_run)
