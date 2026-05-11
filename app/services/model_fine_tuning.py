import os
import json
import glob
from typing import Dict, List, Any, Optional
from datetime import datetime
from pathlib import Path
import random


class AuditCorpusCollector:
    """审计语料收集器"""
    
    def __init__(self, output_dir: str = "data/training_corpus"):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        
        self.corpus_sources = {
            "regulations": "app/data/knowledge_index.json",
            "issues": "data/audit_rules.json",
            "cases": None,
        }
    
    def collect_all(self) -> Dict[str, List[Dict]]:
        corpus = {
            "regulations": [],
            "issues": [],
            "cases": []
        }
        
        regulations = self._load_regulations()
        corpus["regulations"].extend(regulations)
        
        issues = self._load_issues()
        corpus["issues"].extend(issues)
        
        saved_path = self.output_dir / f"corpus_{datetime.now().strftime('%Y%m%d')}.json"
        with open(saved_path, 'w', encoding='utf-8') as f:
            json.dump(corpus, f, ensure_ascii=False, indent=2)
        
        logger.info(f"Collected {len(corpus['regulations'])} regulations, {len(corpus['issues'])} issues")
        
        return corpus
    
    def _load_regulations(self) -> List[Dict]:
        path = self.corpus_sources["regulations"]
        if not path or not os.path.exists(path):
            return []
        
        with open(path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        regulations = data.get("audit_regulations", [])
        
        formatted = []
        for reg in regulations:
            content = f"""法规名称: {reg.get('name', '')}
法规编号: {reg.get('id', '')}
版本: {reg.get('version', '')}
类别: {reg.get('category', '')}
内容: {reg.get('content', '')}
要点: {', '.join(reg.get('key_points', []))}
相关内容: {', '.join(reg.get('related_issues', []))}"""
            
            formatted.append({
                "id": reg.get("id"),
                "text": content,
                "source": "regulation",
                "category": reg.get("category"),
                "keywords": reg.get("key_points", [])
            })
        
        return formatted
    
    def _load_issues(self) -> List[Dict]:
        path = self.corpus_sources["issues"]
        if not path or not os.path.exists(path):
            return []
        
        with open(path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        issues = data if isinstance(data, list) else data.get("issues", [])
        
        formatted = []
        for issue in issues:
            content = f"""问题类别: {issue.get('category', '')}
严重程度: {issue.get('severity', '')}
问题描述: {issue.get('description', '')}
涉及领域: {issue.get('domain', '')}
审计要点: {', '.join(issue.get('keywords', []))}
法规依据: {', '.join(issue.get('regulations', []))}
处理建议: {issue.get('suggestion', '')}"""
            
            formatted.append({
                "id": issue.get("id"),
                "text": content,
                "source": "issue",
                "category": issue.get("category"),
                "severity": issue.get("severity"),
                "keywords": issue.get("keywords", [])
            })
        
        return formatted
    
    def generate_instruction_data(
        self,
        corpus: Dict[str, List[Dict]],
        samples_per_category: int = 500
    ) -> List[Dict]:
        instruction_data = []
        
        for reg in corpus.get("regulations", []):
            samples = self._generate_regulation_samples(reg, samples_per_category)
            instruction_data.extend(samples)
        
        for issue in corpus.get("issues", []):
            samples = self._generate_issue_samples(issue, samples_per_category)
            instruction_data.extend(samples)
        
        output_path = self.output_dir / "instruction_train.json"
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(instruction_data, f, ensure_ascii=False, indent=2)
        
        logger.info(f"Generated {len(instruction_data)} instruction samples")
        
        return instruction_data
    
    def _generate_regulation_samples(self, reg: Dict, num_samples: int) -> List[Dict]:
        samples = []
        
        sample_templates = [
            {
                "instruction": f"请解释{reg.get('name', '')}的主要内容",
                "input": "",
                "output": f"{reg.get('content', '')}\n\n要点: {', '.join(reg.get('key_points', []))}"
            },
            {
                "instruction": f"{reg.get('name', '')什么情况下适用?",
                "input": "",
                "output": f"该法规适用于: {reg.get('content', '')[:200]}..."
            },
            {
                "instruction": f"根据{reg.get('category', '')}类法规,哪些情况需要关注?",
                "input": f"法规类别: {reg.get('category', '')}",
                "output": f"需要关注的要点: {', '.join(reg.get('key_points', []))}"
            }
        ]
        
        for i, t in enumerate(sample_templates[:num_samples]):
            samples.append({
                "id": f"reg_{reg.get('id')}_{i}",
                "instruction": t["instruction"],
                "input": t["input"],
                "output": t["output"],
                "source": "regulation"
            })
        
        return samples
    
    def _generate_issue_samples(self, issue: Dict, num_samples: int) -> List[Dict]:
        samples = []
        
        sample_templates = [
            {
                "instruction": f"审计中遇到{issue.get('category', '')}问题应如何处理?",
                "input": f"问题类别: {issue.get('category', '')}, 严重程度: {issue.get('severity', '')}",
                "output": f"处理建议: {issue.get('suggestion', '')}"
            },
            {
                "instruction": f"在什么情况下会产生{issue.get('category', '')}问题?",
                "input": "",
                "output": f"问题描述: {issue.get('description', '')}"
            },
            {
                "instruction": f"{issue.get('severity', '')}级别的审计问题有哪些特点和风险?",
                "input": f"严重程度: {issue.get('severity', '')}",
                "output": f"风险说明: {issue.get('description', '')}\n审计要点: {', '.join(issue.get('keywords', []))}"
            }
        ]
        
        for i, t in enumerate(sample_templates[:num_samples]):
            samples.append({
                "id": f"issue_{issue.get('id')}_{i}",
                "instruction": t["instruction"],
                "input": t["input"],
                "output": t["output"],
                "source": "issue"
            })
        
        return samples


class AuditVocabularyBuilder:
    """审计领域词汇表构建器"""
    
    def __init__(self):
        self.vocabulary = {
            "regulatory_terms": set(),
            "audit_terms": set(),
            "financial_terms": set(),
            "technical_terms": set()
        }
    
    def build_from_corpus(self, corpus: Dict[str, List[Dict]]) -> Dict:
        for item in corpus.get("regulations", []) + corpus.get("issues", []):
            keywords = item.get("keywords", [])
            
            for kw in keywords:
                if any(t in kw for t in ["法", "条例", "规定", "办法"]):
                    self.vocabulary["regulatory_terms"].add(kw)
                elif any(t in kw for t in ["审计", "检查", "监督"]):
                    self.vocabulary["audit_terms"].add(kw)
                elif any(t in kw for t in ["财务", "预算", "资金", "资产"]):
                    self.vocabulary["financial_terms"].add(kw)
                else:
                    self.vocabulary["technical_terms"].add(kw)
        
        return self.get_vocabulary()
    
    def get_vocabulary(self) -> Dict[str, List[str]]:
        return {
            "regulatory_terms": list(self.vocabulary["regulatory_terms"]),
            "audit_terms": list(self.vocabulary["audit_terms"]),
            "financial_terms": list(self.vocabulary["financial_terms"]),
            "technical_terms": list(self.vocabulary["technical_terms"]),
            "total_count": sum(len(v) for v in self.vocabulary.values())
        }
    
    def save(self, output_path: str = "data/training_corpus/vocabulary.json"):
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(self.get_vocabulary(), f, ensure_ascii=False, indent=2)
        
        logger.info(f"Saved {self.get_vocabulary()['total_count']} vocabulary terms")


class AuditLoRAConfig:
    """审计领域LoRA微调配置"""
    
    BASE_CONFIG = {
        "base_model": "Qwen/Qwen2-7B-Instruct",
        "lora_r": 16,
        "lora_alpha": 32,
        "lora_dropout": 0.1,
        "target_modules": ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
        "bias": "none",
        "task_type": "CAUSAL_LM",
        "mode": "train",
        "gradient_accumulation_steps": 4,
        "per_device_train_batch_size": 4,
        "learning_rate": 3e-4,
        "num_train_epochs": 3,
        "max_seq_length": 2048,
        "logging_steps": 10,
        "save_steps": 100,
        "eval_steps": 100,
        "warmup_steps": 100,
    }
    
    AUDIT_SPECIFIC = {
        "output_dir": "models/audit-lora",
        "logging_dir": "logs/audit-lora",
        "train_file": "data/training_corpus/instruction_train.json",
        "template": "qwen",
        "finetuning_type": "lora",
        "fp16": True,
        "ddp_find_unused_parameters": False,
        "val_size": 0.1,
        "max_grad_norm": 0.5,
        "lr_scheduler_type": "cosine",
        "save_total_limit": 3,
    }
    
    @classmethod
    def get_config(cls) -> Dict:
        config = cls.BASE_CONFIG.copy()
        config.update(cls.AUDIT_SPECIFIC)
        return config
    
    @classmethod
    def save_config(cls, output_path: str = "config/lora_audit.yaml"):
        import yaml
        
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        
        with open(output_path, 'w', encoding='utf-8') as f:
            yaml.dump(cls.get_config(), f, default_flow_style=False)
        
        logger.info(f"Config saved to {output_path}")


def prepare_training_pipeline():
    """准备训练流水线"""
    logger.info("="*50)
    logger.info("开始准备审计领域模型训练数据")
    logger.info("="*50)
    
    collector = AuditCorpusCollector()
    corpus = collector.collect_all()
    
    instruction_data = collector.generate_instruction_data(corpus)
    
    vocab_builder = AuditVocabularyBuilder()
    vocabulary = vocab_builder.build_from_corpus(corpus)
    vocab_builder.save()
    
    logger.info(f"\n训练数据准备完成:")
    logger.info(f"- 法规数量: {len(corpus.get('regulations', []))}")
    logger.info(f"- 问题数量: {len(corpus.get('issues', []))}")
    logger.info(f"- 指令样本: {len(instruction_data)}")
    logger.info(f"- 词汇数量: {vocabulary.get('total_count', 0)}")
    
    logger.info("\n下一步: 使用llamafactory或unsloth进行LoRA微调")
    logger.info("命令参考:")
    logger.info("  llamafactory-cli train examples/audit_lora.yaml")


if __name__ == "__main__":
    prepare_training_pipeline()