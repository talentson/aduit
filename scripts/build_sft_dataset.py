"""
从 SelfEvolutionEngine 和 Qwen3Service 构建 Alpaca 格式 SFT 训练数据。
输出: app/data/training/train.jsonl, app/data/training/val.jsonl

用法:
    python scripts/build_sft_dataset.py
    python scripts/build_sft_dataset.py --no-model  # 不使用模型生成(规则兜底)
"""

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.ai.self_evolution import evolution_engine
from app.core.config import config as app_config
from app.core.logger import logger


def load_learning_data():
    samples = []
    for ld in evolution_engine.learning_data:
        for issue in ld.issues:
            if issue.get("description") and issue.get("category"):
                samples.append({
                    "description": issue.get("description", ""),
                    "category": issue.get("category", ""),
                    "severity": issue.get("severity", "\u4e00\u822c"),
                    "regulations": issue.get("regulations", []),
                    "project": ld.project_name,
                    "target": ld.audit_target,
                    "period": ld.audit_period,
                })
    logger.info(f"\u4ece SelfEvolutionEngine \u52a0\u8f7d\u4e86 {len(samples)} \u6761\u6837\u672c")
    return samples


def generate_sft_sample(qwen_service, sample, template_type):
    description = sample["description"]
    category = sample["category"]
    severity = sample["severity"]
    regulations = ", ".join(sample["regulations"][:3])

    templates = {
        "issue_analysis": {
            "instruction": "\u4f60\u662f\u4e00\u4f4d\u4e13\u4e1a\u7684\u5ba1\u8ba1\u4eba\u5458\uff0c\u8bf7\u5206\u6790\u4ee5\u4e0b\u5ba1\u8ba1\u6587\u6863\u5185\u5bb9\uff0c\u8bc6\u522b\u5176\u4e2d\u53ef\u80fd\u5b58\u5728\u7684\u95ee\u9898\u3002",
            "input": f"\u95ee\u9898\u7c7b\u522b: {category}\n\u4e25\u91cd\u7a0b\u5ea6: {severity}\n\u63cf\u8ff0: {description}",
            "generate": lambda svc: svc.analyze_issue(description, temperature=0.3)
        },
        "regulation_match": {
            "instruction": "\u4f60\u662f\u4e00\u4f4d\u5ba1\u8ba1\u6cd5\u89c4\u4e13\u5bb6\uff0c\u8bf7\u6839\u636e\u4ee5\u4e0b\u95ee\u9898\u63cf\u8ff0\uff0c\u5339\u914d\u9002\u7528\u7684\u6cd5\u89c4\u6761\u6b3e\u3002",
            "input": f"\u95ee\u9898\u63cf\u8ff0: {description}\n\u5df2\u77e5\u6cd5\u89c4: {regulations}",
            "generate": lambda svc: svc.match_regulation(description, temperature=0.3)
        },
        "report_generation": {
            "instruction": "\u4f60\u662f\u4e00\u4f4d\u5ba1\u8ba1\u62a5\u544a\u64b0\u5199\u4e13\u5bb6\uff0c\u8bf7\u6839\u636e\u4ee5\u4e0b\u5ba1\u8ba1\u53d1\u73b0\uff0c\u64b0\u5199\u5ba1\u8ba1\u62a5\u544a\u7684\u76f8\u5173\u7ae0\u8282\u3002",
            "input": f"\u5ba1\u8ba1\u53d1\u73b0: {description}\n\u95ee\u9898\u7c7b\u522b: {category}\n\u4e25\u91cd\u7a0b\u5ea6: {severity}",
            "generate": lambda svc: svc.generate_report(description, temperature=0.3)
        },
        "evidence_extract": {
            "instruction": "\u8bf7\u4ece\u4ee5\u4e0b\u6587\u6863\u5185\u5bb9\u4e2d\u63d0\u53d6\u5ba1\u8ba1\u8bc1\u636e\u4fe1\u606f\u3002",
            "input": description,
            "generate": lambda svc: svc.extract_evidence(description, temperature=0.3)
        },
        "risk_assessment": {
            "instruction": "\u8bf7\u5bf9\u4ee5\u4e0b\u5ba1\u8ba1\u53d1\u73b0\u8fdb\u884c\u98ce\u9669\u8bc4\u4f30\u3002",
            "input": f"\u5ba1\u8ba1\u53d1\u73b0: {description}\n\u95ee\u9898\u7c7b\u522b: {category}",
            "generate": lambda svc: svc.assess_risk(description, temperature=0.3)
        },
    }

    t = templates.get(template_type, templates["issue_analysis"])
    try:
        output = t["generate"](qwen_service)
        return {
            "instruction": t["instruction"],
            "input": t["input"],
            "output": output if output else f"\u8be5\u95ee\u9898\u5c5e\u4e8e{category}\u7c7b\u8fdd\u89c4\uff0c\u4e25\u91cd\u7a0b\u5ea6\u4e3a{severity}\u3002\u6d89\u53ca\u6cd5\u89c4: {regulations}\u3002"
        }
    except Exception as e:
        logger.warning(f"\u751f\u6210\u6837\u672c\u5931\u8d25: {e}")
        return None


def _build_rule_based_sample(sample, template_type):
    c = sample["category"]
    s = sample["severity"]
    d = sample["description"]
    t = sample.get("target", "\u5f85\u786e\u8ba4")

    templates = {
        "issue_analysis": {
            "instruction": "\u4f60\u662f\u4e00\u4f4d\u4e13\u4e1a\u7684\u5ba1\u8ba1\u4eba\u5458\uff0c\u8bf7\u5206\u6790\u4ee5\u4e0b\u5ba1\u8ba1\u6587\u6863\u5185\u5bb9\uff0c\u8bc6\u522b\u5176\u4e2d\u53ef\u80fd\u5b58\u5728\u7684\u95ee\u9898\u3002",
            "input": f"\u95ee\u9898\u7c7b\u522b: {c}\n\u63cf\u8ff0: {d}",
            "output": f"\u8be5\u95ee\u9898\u5c5e\u4e8e{c}\u7c7b\u95ee\u9898\uff0c\u4e25\u91cd\u7a0b\u5ea6\u4e3a{s}\u3002\u5efa\u8bae\u8fdb\u4e00\u6b65\u6536\u96c6\u8bc1\u636e\u6750\u6599\uff0c\u6838\u5b9e\u95ee\u9898\u4e8b\u5b9e\uff0c\u5e76\u4f9d\u636e\u76f8\u5173\u6cd5\u89c4\u8fdb\u884c\u5b9a\u6027\u5904\u7406\u3002"
        },
        "regulation_match": {
            "instruction": "\u4f60\u662f\u4e00\u4f4d\u5ba1\u8ba1\u6cd5\u89c4\u4e13\u5bb6\uff0c\u8bf7\u6839\u636e\u4ee5\u4e0b\u95ee\u9898\u63cf\u8ff0\uff0c\u5339\u914d\u9002\u7528\u7684\u6cd5\u89c4\u6761\u6b3e\u3002",
            "input": f"\u95ee\u9898\u63cf\u8ff0: {d}",
            "output": f"\u5bf9\u4e8e{c}\u7c7b\u95ee\u9898\uff0c\u5e94\u53c2\u8003\u300a\u5ba1\u8ba1\u6cd5\u300b\u300a\u9884\u7b97\u6cd5\u300b\u7b49\u76f8\u5173\u6cd5\u89c4\u6761\u6b3e\u3002\u5177\u4f53\u9700\u6839\u636e\u95ee\u9898\u4e8b\u5b9e\u786e\u5b9a\u9002\u7528\u7684\u6cd5\u89c4\u4f9d\u636e\u3002"
        },
        "report_generation": {
            "instruction": "\u4f60\u662f\u4e00\u4f4d\u5ba1\u8ba1\u62a5\u544a\u64b0\u5199\u4e13\u5bb6\uff0c\u8bf7\u6839\u636e\u4ee5\u4e0b\u5ba1\u8ba1\u53d1\u73b0\uff0c\u64b0\u5199\u5ba1\u8ba1\u62a5\u544a\u7684\u76f8\u5173\u7ae0\u8282\u3002",
            "input": f"\u5ba1\u8ba1\u53d1\u73b0: {d}",
            "output": f"\u4e00\u3001\u5ba1\u8ba1\u53d1\u73b0\u7684\u4e3b\u8981\u95ee\u9898\n\u53d1\u73b0{c}\u65b9\u9762\u95ee\u9898\uff1a{d}\n\n\u4e8c\u3001\u95ee\u9898\u5b9a\u6027\u548c\u6cd5\u89c4\u4f9d\u636e\n\u8be5\u95ee\u9898\u5b9a\u6027\u4e3a{c}\uff0c\u4e25\u91cd\u7a0b\u5ea6{s}\u3002\n\n\u4e09\u3001\u5ba1\u8ba1\u5efa\u8bae\n\u5efa\u8bae\u88ab\u5ba1\u8ba1\u5355\u4f4d\u9488\u5bf9\u4e0a\u8ff0\u95ee\u9898\u8fdb\u884c\u6574\u6539\uff0c\u5b8c\u5584\u76f8\u5173\u5236\u5ea6\u3002"
        },
        "evidence_extract": {
            "instruction": "\u8bf7\u4ece\u4ee5\u4e0b\u6587\u6863\u5185\u5bb9\u4e2d\u63d0\u53d6\u5ba1\u8ba1\u8bc1\u636e\u4fe1\u606f\u3002",
            "input": d,
            "output": f"\u5173\u952e\u4e8b\u5b9e: {d}\n\u6d89\u53ca\u91d1\u989d: \u5f85\u786e\u8ba4\n\u65f6\u95f4\u8282\u70b9: \u5f85\u786e\u8ba4\n\u8d23\u4efb\u4e3b\u4f53: {t}\n\u8bc1\u636e\u6765\u6e90: \u5ba1\u8ba1\u53d6\u8bc1\u5355"
        },
        "risk_assessment": {
            "instruction": "\u8bf7\u5bf9\u4ee5\u4e0b\u5ba1\u8ba1\u53d1\u73b0\u8fdb\u884c\u98ce\u9669\u8bc4\u4f30\u3002",
            "input": f"\u5ba1\u8ba1\u53d1\u73b0: {d}",
            "output": f"\u98ce\u9669\u7b49\u7ea7: {'\u9ad8' if s == '\u91cd\u5927' else '\u4e2d' if s == '\u91cd\u8981' else '\u4f4e'}\n\u98ce\u9669\u7c7b\u578b: {c}\n\u6f5c\u5728\u5f71\u54cd: \u9700\u8fdb\u4e00\u6b65\u8bc4\u4f30\n\u5efa\u8bae\u5173\u6ce8\u7a0b\u5ea6: {'\u91cd\u70b9\u5173\u6ce8' if s in ('\u91cd\u5927', '\u91cd\u8981') else '\u5e38\u89c4\u5173\u6ce8'}"
        },
    }
    return templates.get(template_type, templates["issue_analysis"])


def _build_fallback_samples():
    from app.core.config import config as cfg
    samples = []
    for category in cfg.ISSUE_CATEGORIES:
        samples.append({
            "description": f"{category}\u76f8\u5173\u95ee\u9898\uff0c\u9700\u8981\u8fdb\u4e00\u6b65\u5206\u6790",
            "category": category,
            "severity": "\u4e00\u822c",
            "regulations": [],
            "project": "\u57fa\u7840\u8bad\u7ec3\u6570\u636e",
            "target": "\u7cfb\u7edf\u81ea\u52a8\u751f\u6210",
            "period": "N/A",
        })
    return samples


def main():
    parser = argparse.ArgumentParser(description="\u6784\u5efa SFT \u8bad\u7ec3\u6570\u636e")
    parser.add_argument("--no-model", action="store_true", help="\u4e0d\u4f7f\u7528\u6a21\u578b\u751f\u6210(\u89c4\u5219\u5166\u5e95)")
    args = parser.parse_args()

    output_dir = app_config.BASE_DIR / "data" / "training"
    output_dir.mkdir(parents=True, exist_ok=True)

    samples = load_learning_data()
    if not samples:
        logger.warning("\u65e0\u53ef\u7528\u7684\u8bad\u7ec3\u6570\u636e\uff0c\u5c06\u4f7f\u7528\u914d\u7f6e\u4e2d\u7684\u95ee\u9898\u5206\u7c7b\u6784\u9020\u57fa\u7840\u6837\u672c")
        samples = _build_fallback_samples()

    qwen_service = None
    if not args.no_model:
        try:
            from app.services.qwen_service import get_qwen_service
            qwen_service = get_qwen_service()
        except Exception as e:
            logger.warning(f"\u6a21\u578b\u670d\u52a1\u4e0d\u53ef\u7528: {e}")

    template_types = ["issue_analysis", "regulation_match", "report_generation", "evidence_extract", "risk_assessment"]

    sft_data = []
    for sample in samples:
        for ttype in template_types:
            if qwen_service:
                sft_sample = generate_sft_sample(qwen_service, sample, ttype)
            else:
                sft_sample = _build_rule_based_sample(sample, ttype)
            if sft_sample:
                sft_data.append(sft_sample)

    split_idx = int(len(sft_data) * 0.8)
    train_data = sft_data[:split_idx]
    val_data = sft_data[split_idx:]

    train_path = output_dir / "train.jsonl"
    val_path = output_dir / "val.jsonl"

    with open(train_path, "w", encoding="utf-8") as f:
        for item in train_data:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")

    with open(val_path, "w", encoding="utf-8") as f:
        for item in val_data:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")

    logger.info(f"\u8bad\u7ec3\u6570\u636e\u5df2\u4fdd\u5b58: train={len(train_data)}\u6761 -> {train_path}")
    logger.info(f"\u9a8c\u8bc1\u6570\u636e\u5df2\u4fdd\u5b58: val={len(val_data)}\u6761 -> {val_path}")
    print(f"Done: train={len(train_data)}, val={len(val_data)}")


if __name__ == "__main__":
    main()
