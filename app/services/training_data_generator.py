"""
训练数据生成器
从知识库自动生成训练数据
"""

import json
import random
import asyncio
from typing import Dict, List, Any, Optional
from pathlib import Path
from collections import Counter

from app.core.logger import logger

# 尝试导入知识库
try:
    from app.services.unified_knowledge_base import UnifiedKnowledgeBase
    _kb_available = True
except ImportError:
    _kb_available = False
    UnifiedKnowledgeBase = None


class TrainingDataGenerator:
    """训练数据生成器"""

    def __init__(self, knowledge_base: Optional[Any] = None):
        """
        初始化训练数据生成器

        Args:
            knowledge_base: 知识库实例
        """
        if knowledge_base:
            self.kb = knowledge_base
        elif _kb_available:
            self.kb = UnifiedKnowledgeBase()
        else:
            self.kb = None
            logger.warning("Knowledge base not available")

        self.samples: List[Dict[str, Any]] = []
        
        logger.info("TrainingDataGenerator initialized")

    def generate_qa_from_regulations(self, regulations: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        从法规生成问答对

        Args:
            regulations: 法规列表

        Returns:
            List[Dict[str, Any]]: 问答对列表
        """
        qa_pairs = []

        for reg in regulations:
            title = reg.get('title', '')
            content = reg.get('content', '')
            keywords = reg.get('metadata', {}).get('keywords', [])

            if not content:
                continue

            # 生成法规解读问答
            qa_pairs.append({
                'instruction': '请解读以下法规条文',
                'input': content,
                'output': f"该法规条文来自{title}，主要规定了{', '.join(keywords[:3])}相关内容。",
                'type': 'qa',
                'source': 'regulation',
                'source_id': reg.get('id'),
                'quality_score': 0.8
            })

            # 生成适用场景问答
            if keywords:
                qa_pairs.append({
                    'instruction': f"该法规适用于哪些场景？",
                    'input': title,
                    'output': f"该法规主要适用于{', '.join(keywords)}等场景。",
                    'type': 'qa',
                    'source': 'regulation',
                    'source_id': reg.get('id'),
                    'quality_score': 0.7
                })

        logger.info(f"Generated {len(qa_pairs)} QA pairs from {len(regulations)} regulations")
        return qa_pairs

    def generate_qa_from_cases(self, cases: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        从案例生成问答对

        Args:
            cases: 案例列表

        Returns:
            List[Dict[str, Any]]: 问答对列表
        """
        qa_pairs = []

        for case in cases:
            title = case.get('title', '')
            content = case.get('content', '')
            category = case.get('category', '')

            if not content:
                continue

            # 生成问题识别问答
            qa_pairs.append({
                'instruction': '请分析以下案例中存在的问题',
                'input': content[:500],  # 限制输入长度
                'output': f"该案例属于{category}类别，主要问题包括：{content[200:400] if len(content) > 400 else content}",
                'type': 'qa',
                'source': 'case',
                'source_id': case.get('id'),
                'quality_score': 0.75
            })

            # 生成整改建议问答
            qa_pairs.append({
                'instruction': f'针对{category}问题，应如何整改？',
                'input': title,
                'output': f"建议：1.完善相关制度；2.加强监督检查；3.规范操作流程。",
                'type': 'qa',
                'source': 'case',
                'source_id': case.get('id'),
                'quality_score': 0.7
            })

        logger.info(f"Generated {len(qa_pairs)} QA pairs from {len(cases)} cases")
        return qa_pairs

    def generate_qa_from_rules(self, rules: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        从规则生成问答对

        Args:
            rules: 规则列表

        Returns:
            List[Dict[str, Any]]: 问答对列表
        """
        qa_pairs = []

        for rule in rules:
            rule_id = rule.get('id', '')
            keywords = rule.get('keywords', [])
            category = rule.get('category', '')
            suggestion = rule.get('suggestion', '')

            if not keywords:
                continue

            # 生成规则匹配问答
            qa_pairs.append({
                'instruction': '请判断以下内容是否涉及审计问题',
                'input': f"内容包含关键词：{', '.join(keywords)}",
                'output': f"该内容可能涉及{category}问题，建议关注。",
                'type': 'qa',
                'source': 'rule',
                'source_id': rule_id,
                'quality_score': 0.8
            })

            # 生成处理建议问答
            if suggestion:
                qa_pairs.append({
                    'instruction': f'发现{category}问题后应如何处理？',
                    'input': f"问题类别：{category}",
                    'output': suggestion,
                    'type': 'qa',
                    'source': 'rule',
                    'source_id': rule_id,
                    'quality_score': 0.85
                })

        logger.info(f"Generated {len(qa_pairs)} QA pairs from {len(rules)} rules")
        return qa_pairs

    def generate_ner_samples(self, entities: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        生成NER训练样本

        Args:
            entities: 实体列表

        Returns:
            List[Dict[str, Any]]: NER样本列表
        """
        ner_samples = []

        for entity_group in entities:
            text = entity_group.get('text', '')
            entity_list = entity_group.get('entities', [])

            if not text or not entity_list:
                continue

            # 构建BIO标注
            labels = ['O'] * len(text)
            
            for entity in entity_list:
                start = entity.get('position', 0)
                entity_type = entity.get('type', 'ENTITY')
                entity_text = entity.get('text', '')
                length = len(entity_text)

                if start < len(text) and start + length <= len(text):
                    labels[start] = f'B-{entity_type}'
                    for i in range(1, length):
                        if start + i < len(text):
                            labels[start + i] = f'I-{entity_type}'

            ner_samples.append({
                'instruction': '请识别文本中的审计相关实体',
                'input': text,
                'output': ' '.join(labels),
                'type': 'ner',
                'source': 'entity',
                'quality_score': 0.9
            })

        logger.info(f"Generated {len(ner_samples)} NER samples")
        return ner_samples

    def generate_relation_samples(self, relations: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        生成关系抽取样本

        Args:
            relations: 关系列表

        Returns:
            List[Dict[str, Any]]: 关系样本列表
        """
        relation_samples = []

        for relation in relations:
            text = relation.get('text', '')
            entity1 = relation.get('entity1', '')
            entity2 = relation.get('entity2', '')
            relation_type = relation.get('relation_type', '')

            if not all([text, entity1, entity2, relation_type]):
                continue

            relation_samples.append({
                'instruction': '请识别文本中实体之间的关系',
                'input': text,
                'output': f"{entity1} --[{relation_type}]--> {entity2}",
                'type': 'relation',
                'source': 'relation',
                'quality_score': 0.85
            })

        logger.info(f"Generated {len(relation_samples)} relation samples")
        return relation_samples

    def quality_filter(self, samples: List[Dict[str, Any]], 
                      min_quality_score: float = 0.7) -> List[Dict[str, Any]]:
        """
        质量过滤

        Args:
            samples: 样本列表
            min_quality_score: 最小质量分数

        Returns:
            List[Dict[str, Any]]: 过滤后的样本列表
        """
        filtered = [
            sample for sample in samples
            if sample.get('quality_score', 0) >= min_quality_score
        ]

        logger.info(f"Filtered {len(samples)} samples to {len(filtered)} (quality >= {min_quality_score})")
        return filtered

    def balance_categories(self, samples: List[Dict[str, Any]],
                          max_per_category: int = 100) -> List[Dict[str, Any]]:
        """
        类别平衡

        Args:
            samples: 样本列表
            max_per_category: 每个类别的最大样本数

        Returns:
            List[Dict[str, Any]]: 平衡后的样本列表
        """
        # 按类型分组
        by_type = {}
        for sample in samples:
            sample_type = sample.get('type', 'unknown')
            if sample_type not in by_type:
                by_type[sample_type] = []
            by_type[sample_type].append(sample)

        # 平衡每个类型
        balanced = []
        for sample_type, type_samples in by_type.items():
            if len(type_samples) > max_per_category:
                # 随机采样
                selected = random.sample(type_samples, max_per_category)
            else:
                selected = type_samples
            
            balanced.extend(selected)
            logger.info(f"Type {sample_type}: {len(type_samples)} -> {len(selected)} samples")

        logger.info(f"Balanced {len(samples)} samples to {len(balanced)}")
        return balanced

    def generate_training_data(self, 
                              sources: List[str] = None,
                              min_samples: int = 500,
                              min_quality_score: float = 0.7,
                              balance: bool = True) -> Dict[str, Any]:
        """
        生成训练数据

        Args:
            sources: 数据源列表（['regulations', 'cases', 'rules']）
            min_samples: 最小样本数
            min_quality_score: 最小质量分数
            balance: 是否平衡类别

        Returns:
            Dict[str, Any]: 生成结果
        """
        if sources is None:
            sources = ['regulations', 'cases', 'rules']

        all_samples = []

        # 从各数据源生成样本
        if 'regulations' in sources and self.kb:
            # 获取法规
            regulations = self._get_regulations()
            qa_pairs = self.generate_qa_from_regulations(regulations)
            all_samples.extend(qa_pairs)

        if 'cases' in sources and self.kb:
            # 获取案例
            cases = self._get_cases()
            qa_pairs = self.generate_qa_from_cases(cases)
            all_samples.extend(qa_pairs)

        if 'rules' in sources:
            # 获取规则
            rules = self._get_rules()
            qa_pairs = self.generate_qa_from_rules(rules)
            all_samples.extend(qa_pairs)

        # 质量过滤
        filtered_samples = self.quality_filter(all_samples, min_quality_score)

        # 类别平衡
        if balance:
            balanced_samples = self.balance_categories(filtered_samples)
        else:
            balanced_samples = filtered_samples

        # 检查样本数量
        if len(balanced_samples) < min_samples:
            logger.warning(f"Generated {len(balanced_samples)} samples, less than minimum {min_samples}")

        # 统计信息
        stats = {
            'total_samples': len(balanced_samples),
            'by_type': Counter(s.get('type', 'unknown') for s in balanced_samples),
            'by_source': Counter(s.get('source', 'unknown') for s in balanced_samples),
            'avg_quality': sum(s.get('quality_score', 0) for s in balanced_samples) / len(balanced_samples) if balanced_samples else 0
        }

        self.samples = balanced_samples

        logger.info(f"Training data generation completed: {stats}")
        return {
            'samples': balanced_samples,
            'statistics': stats
        }

    def save_to_jsonl(self, output_file: str) -> bool:
        """
        保存为JSONL格式

        Args:
            output_file: 输出文件路径

        Returns:
            bool: 是否成功保存
        """
        try:
            output_path = Path(output_file)
            output_path.parent.mkdir(parents=True, exist_ok=True)

            with open(output_path, 'w', encoding='utf-8') as f:
                for sample in self.samples:
                    line = json.dumps(sample, ensure_ascii=False)
                    f.write(line + '\n')

            logger.info(f"Saved {len(self.samples)} samples to {output_file}")
            return True
        except Exception as e:
            logger.error(f"Failed to save samples: {str(e)}")
            return False

    def _get_regulations(self) -> List[Dict[str, Any]]:
        """获取法规数据"""
        try:
            from app.services.training_data.integration import RegulationFetcher
            fetcher = RegulationFetcher()
            return asyncio.run(fetcher.fetch_all())
        except ImportError:
            return []

    def _get_cases(self) -> List[Dict[str, Any]]:
        """获取案例数据"""
        try:
            from app.services.training_data.integration import CaseFetcher
            fetcher = CaseFetcher()
            return asyncio.run(fetcher.fetch_all())
        except ImportError:
            return []

    def _get_rules(self) -> List[Dict[str, Any]]:
        """获取规则数据"""
        try:
            rules_file = Path("app/data/audit_rules.json")
            if rules_file.exists():
                with open(rules_file, 'r', encoding='utf-8') as f:
                    return json.load(f)
        except Exception as e:
            logger.error(f"Failed to load rules: {str(e)}")
        
        return []
