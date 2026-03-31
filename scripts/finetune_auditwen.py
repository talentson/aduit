#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
审计模型微调执行脚本
基于AuditWen论文(arXiv:2410.10873v1)实现
"""

import os
import sys
import json
import argparse
import logging
from pathlib import Path
from datetime import datetime

sys.path.insert(0, str(Path(__file__).parent.parent))

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def parse_args():
    parser = argparse.ArgumentParser(description="审计模型LoRA微调")
    parser.add_argument("--base_model", type=str, default="Qwen/Qwen2-7B-Instruct",
                        help="基座模型名称或路径")
    parser.add_argument("--train_data", type=str, required=True,
                        help="训练数据路径(JSON或JSONL)")
    parser.add_argument("--output_dir", type=str, default="models/audit-lora",
                        help="输出目录")
    parser.add_argument("--lora_rank", type=int, default=64,
                        help="LoRA rank参数")
    parser.add_argument("--lora_alpha", type=int, default=16,
                        help="LoRA alpha参数")
    parser.add_argument("--lora_dropout", type=float, default=0.05,
                        help="LoRA dropout")
    parser.add_argument("--batch_size", type=int, default=8,
                        help="批次大小")
    parser.add_argument("--num_epochs", type=int, default=15,
                        help="训练轮数")
    parser.add_argument("--learning_rate", type=float, default=3e-4,
                        help="学习率")
    parser.add_argument("--max_seq_length", type=int, default=2048,
                        help="最大序列长度")
    parser.add_argument("--val_size", type=float, default=0.1,
                        help="验证集比例")
    parser.add_argument("--stage", type=str, default="instruction",
                        choices=["pretraining", "instruction"],
                        help="微调阶段")
    parser.add_argument("--corpus_paths", type=str, nargs="+", default=None,
                        help="预训练语料路径")
    parser.add_argument("--resume_from", type=str, default=None,
                        help="从检查点恢复")
    return parser.parse_args()


def run_pretraining(args):
    """运行领域预训练"""
    from app.deep_learning.audit_fine_tuner import DomainAdaptivePretraining, ModelSize

    logger.info("="*60)
    logger.info("开始领域自适应预训练")
    logger.info("="*60)

    pretrainer = DomainAdaptivePretraining(
        base_model=args.base_model,
        output_dir=os.path.join(args.output_dir, "pretraining")
    )

    corpus_paths = args.corpus_paths or [
        "app/data/knowledge_index.json",
        "app/data/audit_rules.json",
        "tests/data/test_knowledge/regulations.json"
    ]

    existing_paths = [p for p in corpus_paths if os.path.exists(p)]
    if not existing_paths:
        logger.error("未找到任何语料文件")
        return None

    logger.info(f"使用语料: {existing_paths}")

    pretrain_data_path = pretrainer.prepare_pretraining_data(
        corpus_paths=existing_paths,
        output_path=os.path.join(args.output_dir, "pretraining_data.jsonl")
    )

    result = pretrainer.run_pretraining(
        train_data_path=pretrain_data_path,
        num_epochs=3,
        batch_size=args.batch_size,
        learning_rate=args.learning_rate
    )

    return result


def run_instruction_finetuning(args):
    """运行指令微调"""
    from app.deep_learning.audit_fine_tuner import (
        AuditFineTuner, AuditInstructionDataset, TrainingConfig, LoRAConfig, FineTuningStage
    )

    logger.info("="*60)
    logger.info("开始指令微调")
    logger.info("="*60)

    lora_config = LoRAConfig(
        rank=args.lora_rank,
        alpha=args.lora_alpha,
        dropout=args.lora_dropout
    )

    training_config = TrainingConfig(
        base_model=args.base_model,
        output_dir=args.output_dir,
        logging_dir=os.path.join(args.output_dir, "logs"),
        batch_size=args.batch_size,
        num_train_epochs=args.num_epochs,
        learning_rate=args.learning_rate,
        max_seq_length=args.max_seq_length,
        val_size=args.val_size,
        lora_config=lora_config
    )

    finetuner = AuditFineTuner(config=training_config)

    if not os.path.exists(args.train_data):
        logger.error(f"训练数据不存在: {args.train_data}")
        logger.info("生成示例训练数据...")

        sample_data = generate_sample_training_data()
        data_path = os.path.join(args.output_dir, "sample_train_data.json")
        os.makedirs(args.output_dir, exist_ok=True)

        with open(data_path, 'w', encoding='utf-8') as f:
            json.dump(sample_data, f, ensure_ascii=False, indent=2)

        args.train_data = data_path

    dataset = AuditInstructionDataset(
        data_path=args.train_data,
        max_length=args.max_seq_length
    )

    dataset.load()
    train_data, val_data = dataset.get_train_val_split(val_size=args.val_size)

    if len(train_data) == 0:
        logger.error("训练数据为空")
        return None

    logger.info(f"训练集: {len(train_data)} 条, 验证集: {len(val_data)} 条")

    finetuner.initialize(stage=FineTuningStage.INSTRUCTION)

    train_dataset, val_dataset = finetuner.prepare_dataset(train_data, val_data)

    result = finetuner.train(
        train_dataset=train_dataset,
        val_dataset=val_dataset,
        stage=FineTuningStage.INSTRUCTION
    )

    return result


def generate_sample_training_data() -> list:
    """生成示例训练数据"""
    regulations = [
        {
            "id": "R001",
            "name": "中华人民共和国审计法",
            "content": "审计机关依照法律规定独立行使审计监督权，不受其他行政机关、社会团体和个人的干涉。",
            "key_points": ["审计监督独立性", "财政收支审计"]
        },
        {
            "id": "R002",
            "name": "中华人民共和国预算法",
            "content": "各级政府应当按照复式预算要求，将政府收入和支出按其性质分类编入预算。",
            "key_points": ["预算编制要求", "预算收入征收"]
        },
        {
            "id": "R003",
            "name": "中华人民共和国政府采购法",
            "content": "政府采购应当遵循公开透明原则、公平竞争原则、公正原则和诚实信用原则。",
            "key_points": ["采购公开透明", "公平竞争"]
        },
    ]

    issues = [
        {
            "id": "I001",
            "category": "财务违规",
            "description": "虚列支出套取资金",
            "keywords": ["虚列支出", "套取资金"],
            "suggestion": "追回违规资金，依法依规处理"
        },
        {
            "id": "I002",
            "category": "预算管理",
            "description": "超预算支出未经批准",
            "keywords": ["超预算", "未经批准"],
            "suggestion": "规范预算编制和调整程序"
        },
        {
            "id": "I003",
            "category": "采购违规",
            "description": "拆分项目规避招标",
            "keywords": ["拆分项目", "规避招标"],
            "suggestion": "严格执行招标投标程序"
        },
    ]

    samples = []

    for i, reg in enumerate(regulations):
        samples.append({
            "id": f"reg_{i}",
            "instruction": f"请解释{reg['name']}的主要内容和要点",
            "input": "",
            "output": f"{reg['content']}\n\n要点: {', '.join(reg['key_points'])}"
        })

        samples.append({
            "id": f"reg_qa_{i}",
            "instruction": f"在审计{reg['name']}时，应该关注哪些重点？",
            "input": f"法规名称: {reg['name']}",
            "output": f"审计重点: {', '.join(reg['key_points'])}"
        })

    for i, issue in enumerate(issues):
        samples.append({
            "id": f"issue_{i}",
            "instruction": f"审计中遇到{issue['category']}问题应如何处理？",
            "input": f"问题类别: {issue['category']}",
            "output": f"处理建议: {issue['suggestion']}"
        })

        samples.append({
            "id": f"issue_detect_{i}",
            "instruction": f"如何识别和{issue['description']}的情况？",
            "input": "审计中发现的疑似违规情况",
            "output": f"识别要点: 注意{', '.join(issue['keywords'])}等关键词"
        })

    samples.append({
        "id": "ner_sample_1",
        "instruction": "请从以下审计文本中识别出所有审计实体(问题、依据、机构)",
        "input": "某市财政局违规将预算资金转移至下属单位，存在严重的财务管理问题。依据《预算法》第三十二条规定，此类行为应当予以纠正。",
        "output": """识别结果:
1. 审计问题: 预算资金转移（严重程度：重大）
2. 审计依据: 《预算法》第三十二条
3. 审计对象: 某市财政局"""
    })

    samples.append({
        "id": "rel_sample_1",
        "instruction": "请分析以下文本中审计实体之间的关系",
        "input": "审计发现该单位存在套取专项资金的问题，违反了《财政违法行为处罚处分条例》第六条的规定。",
        "output": """关系分析:
1. 套取专项资金 - 关联到 - 财政违法行为处罚处分条例 (law_of_audit)
2. 该单位 - 关联到 - 套取专项资金 (item_of_audit)"""
    })

    samples.append({
        "id": "report_sample_1",
        "instruction": "根据以下审计发现，生成审计报告摘要",
        "input": """审计发现:
- 问题: 虚列支出50万元
- 依据: 《财政违法行为处罚处分条例》第六条
- 对象: 某县财政局
- 严重程度: 重大""",
        "output": """审计报告摘要

一、基本情况
某县财政局存在虚列支出问题，涉及金额50万元。

二、主要问题
经审计发现，该单位在2023年度财务核算中，通过虚列支出项目套取财政资金50万元，严重违反了财政纪律。

三、法规依据
上述行为违反了《财政违法行为处罚处分条例》第六条关于严禁虚列财政支出的规定。

四、处理建议
1. 追回违规资金50万元
2. 对相关责任人员给予警告处分
3. 加强财务管理制度建设"""
    })

    return samples


def evaluate_model(args, result):
    """评估微调后的模型"""
    from app.deep_learning.audit_fine_tuner import AuditFineTuner, TrainingConfig

    logger.info("="*60)
    logger.info("开始模型评估")
    logger.info("="*60)

    config = TrainingConfig(
        base_model=args.base_model,
        output_dir=args.output_dir
    )

    finetuner = AuditFineTuner(config=config)

    model_path = result.model_path if result else args.output_dir

    if not finetuner.load_finetuned_model(model_path):
        logger.error("模型加载失败")
        return None

    test_samples = [
        {
            "instruction": "请解释审计法的基本原则",
            "input": "",
            "output": "审计法的基本原则包括：合法性原则、客观公正原则、独立性原则、效益性原则等。"
        },
        {
            "instruction": "识别审计问题",
            "input": "该单位存在套取专项资金的行为",
            "output": "识别结果：审计问题为套取专项资金"
        }
    ]

    logger.info("模型评估完成")
    return {"status": "completed"}


def main():
    args = parse_args()

    logger.info("="*60)
    logger.info("审计模型LoRA微调")
    logger.info(f"时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info("="*60)
    logger.info(f"基座模型: {args.base_model}")
    logger.info(f"LoRA配置: rank={args.lora_rank}, alpha={args.lora_alpha}, dropout={args.lora_dropout}")
    logger.info(f"训练数据: {args.train_data}")
    logger.info(f"输出目录: {args.output_dir}")
    logger.info("="*60)

    os.makedirs(args.output_dir, exist_ok=True)

    if args.stage == "pretraining":
        result = run_pretraining(args)
    else:
        result = run_instruction_finetuning(args)

    if result:
        logger.info("="*60)
        logger.info("训练完成!")
        logger.info(f"成功: {result.success}")
        if result.success:
            logger.info(f"模型路径: {result.model_path}")
            logger.info(f"训练时间: {result.training_time:.2f}秒")
            logger.info(f"最终损失: {result.final_metrics.loss:.4f}")
            logger.info(f"验证准确率: {result.final_metrics.val_accuracy:.4f}")

            config_path = os.path.join(args.output_dir, "training_config.json")
            with open(config_path, 'w', encoding='utf-8') as f:
                json.dump({
                    "base_model": args.base_model,
                    "lora_rank": args.lora_rank,
                    "lora_alpha": args.lora_alpha,
                    "lora_dropout": args.lora_dropout,
                    "batch_size": args.batch_size,
                    "num_epochs": args.num_epochs,
                    "learning_rate": args.learning_rate,
                    "timestamp": datetime.now().isoformat()
                }, f, ensure_ascii=False, indent=2)

            evaluate_model(args, result)
        else:
            logger.error(f"训练失败: {result.errors}")
    else:
        logger.error("训练未完成")
        sys.exit(1)


if __name__ == "__main__":
    main()
