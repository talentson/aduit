#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
生成审计指令微调数据集
基于AuditWen论文定义的三大任务类型
"""

import json
import os
import sys
from pathlib import Path
from datetime import datetime

sys.path.insert(0, str(Path(__file__).parent.parent))


def load_audit_corpus():
    """加载审计语料"""
    regulations = []
    issues = []

    reg_path = "app/data/knowledge_index.json"
    if os.path.exists(reg_path):
        with open(reg_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
            regulations = data.get("audit_regulations", [])

    issue_path = "app/data/audit_rules.json"
    if os.path.exists(issue_path):
        with open(issue_path, 'r', encoding='utf-8') as f:
            issues = json.load(f)

    return regulations, issues


def generate_ner_samples(regulations, issues):
    """生成NER训练样本"""
    samples = []

    samples.append({
        "id": "ner_001",
        "task": "ner",
        "instruction": "请从以下审计文本中识别出所有审计实体(问题、依据、机构)",
        "input": "某市财政局违规将预算资金转移至下属单位，存在严重的财务管理问题。依据《预算法》第三十二条规定，此类行为应当予以纠正。",
        "output": json.dumps({
            "entities": [
                {"text": "预算资金转移", "type": "audit-issue", "start": 6, "end": 12},
                {"text": "《预算法》第三十二条", "type": "audit-basis", "start": 23, "end": 36},
                {"text": "某市财政局", "type": "audit-organization", "start": 0, "end": 5}
            ]
        }, ensure_ascii=False)
    })

    samples.append({
        "id": "ner_002",
        "task": "ner",
        "instruction": "识别审计文本中的三类实体",
        "input": "审计发现该单位存在套取专项资金的问题，违反了《财政违法行为处罚处分条例》第六条的规定，涉及单位为本级政府部门。",
        "output": json.dumps({
            "entities": [
                {"text": "套取专项资金", "type": "audit-issue"},
                {"text": "《财政违法行为处罚处分条例》第六条", "type": "audit-basis"},
                {"text": "本级政府部门", "type": "audit-organization"}
            ]
        }, ensure_ascii=False)
    })

    samples.append({
        "id": "ner_003",
        "task": "ner",
        "instruction": "从以下文本中提取审计实体",
        "input": "经审计发现，某某公司在项目招标过程中存在围标串标行为，违反了《招标投标法》第三条的规定。",
        "output": json.dumps({
            "entities": [
                {"text": "围标串标", "type": "audit-issue"},
                {"text": "《招标投标法》第三条", "type": "audit-basis"},
                {"text": "某某公司", "type": "audit-organization"}
            ]
        }, ensure_ascii=False)
    })

    for i, issue in enumerate(issues[:10]):
        category = issue.get("category", "未知类别")
        keywords = issue.get("keywords", [])
        description = issue.get("description", "")

        samples.append({
            "id": f"ner_issue_{i}",
            "task": "ner",
            "instruction": f"识别审计问题中的实体",
            "input": f"{category}：{description}。涉及关键词：{', '.join(keywords[:3])}",
            "output": json.dumps({
                "entities": [
                    {"text": description[:20], "type": "audit-issue"},
                    {"text": category, "type": "category"}
                ]
            }, ensure_ascii=False)
        })

    return samples


def generate_relation_samples(regulations, issues):
    """生成关系分类训练样本"""
    samples = []

    relation_templates = [
        ("fraud_of_audit", "欺诈类审计关系", "该单位{fraud}行为构成审计问题"),
        ("item_of_audit", "审计项目关联", "此问题属于{item}审计范围"),
        ("law_of_audit", "法律依据关系", "依据{law}进行处理"),
        ("method_of_audit", "审计方法关系", "采用{method}方法进行审计"),
        ("org_of_audit", "组织关联关系", "由{org}负责审计"),
        ("achievement_of_audit", "审计成果关系", "形成{achievement}审计成果"),
    ]

    samples.append({
        "id": "rel_001",
        "task": "relation",
        "instruction": "分析以下文本中审计实体之间的关系",
        "input": "审计发现该单位存在套取专项资金的问题，违反了《财政违法行为处罚处分条例》第六条的规定。",
        "output": json.dumps([
            {"from": "套取专项资金", "to": "《财政违法行为处罚处分条例》第六条", "relation": "law_of_audit"},
            {"from": "该单位", "to": "套取专项资金", "relation": "item_of_audit"}
        ], ensure_ascii=False)
    })

    samples.append({
        "id": "rel_002",
        "task": "relation",
        "instruction": "识别实体对之间的关系类型",
        "input": "根据《预算法》相关规定，对该单位的预算管理问题进行了审计。",
        "output": json.dumps([
            {"from": "预算管理问题", "to": "《预算法》", "relation": "law_of_audit"}
        ], ensure_ascii=False)
    })

    return samples


def generate_qa_samples(regulations, issues):
    """生成问答训练样本"""
    samples = []

    for i, reg in enumerate(regulations[:20]):
        name = reg.get("name", "")
        content = reg.get("content", "")[:200]
        key_points = reg.get("key_points", [])

        samples.append({
            "id": f"qa_reg_{i}",
            "task": "qa",
            "instruction": f"请解释{name}的主要内容和要点",
            "input": "",
            "output": f"{content}\n\n要点: {', '.join(key_points)}"
        })

        samples.append({
            "id": f"qa_reg_q_{i}",
            "task": "qa",
            "instruction": f"在审计{name}时，应该关注哪些重点？",
            "input": f"法规名称: {name}",
            "output": f"审计重点: {', '.join(key_points)}"
        })

    for i, issue in enumerate(issues[:20]):
        category = issue.get("category", "")
        description = issue.get("description", "")
        suggestion = issue.get("suggestion", "")
        keywords = issue.get("keywords", [])

        samples.append({
            "id": f"qa_issue_{i}",
            "task": "qa",
            "instruction": f"审计中遇到{category}问题应如何处理？",
            "input": f"问题类别: {category}",
            "output": f"处理建议: {suggestion}"
        })

        samples.append({
            "id": f"qa_issue_detect_{i}",
            "task": "qa",
            "instruction": f"如何识别{description}的情况？",
            "input": "审计中发现的疑似违规情况",
            "output": f"识别要点: 注意{', '.join(keywords[:3])}等关键词"
        })

    return samples


def generate_report_samples(regulations, issues):
    """生成报告生成训练样本"""
    samples = []

    samples.append({
        "id": "report_001",
        "task": "report",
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

    samples.append({
        "id": "report_002",
        "task": "report",
        "instruction": "生成审计问题汇总报告",
        "input": """审计项目: 2023年度预算执行情况审计
发现问题:
1. 超预算支出200万元
2. 违规采购50万元
3. 资产闲置100万元""",
        "output": """2023年度预算执行情况审计报告

一、审计概况
本次审计涵盖预算执行的合法性、合规性和效益性。

二、主要问题
1. 超预算支出：涉及金额200万元，未经审批擅自调整预算。
2. 违规采购：采购程序不规范，涉及金额50万元。
3. 资产闲置：部分资产未及时投入使用，涉及金额100万元。

三、审计建议
1. 严格预算执行程序
2. 规范采购流程
3. 加强资产管理"""
    })

    return samples


def generate_all_samples():
    """生成所有训练样本"""
    regulations, issues = load_audit_corpus()

    all_samples = []

    all_samples.extend(generate_ner_samples(regulations, issues))
    all_samples.extend(generate_relation_samples(regulations, issues))
    all_samples.extend(generate_qa_samples(regulations, issues))
    all_samples.extend(generate_report_samples(regulations, issues))

    return all_samples


def main():
    print("="*60)
    print("生成审计指令微调数据集")
    print("="*60)

    samples = generate_all_samples()

    output_dir = Path("models/audit-lora")
    output_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    output_file = output_dir / f"instruction_train_{timestamp}.json"

    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump({
            "data": samples,
            "metadata": {
                "total_samples": len(samples),
                "generated_at": datetime.now().isoformat(),
                "tasks": {
                    "ner": len([s for s in samples if s["task"] == "ner"]),
                    "relation": len([s for s in samples if s["task"] == "relation"]),
                    "qa": len([s for s in samples if s["task"] == "qa"]),
                    "report": len([s for s in samples if s["task"] == "report"]),
                }
            }
        }, f, ensure_ascii=False, indent=2)

    print(f"样本统计:")
    print(f"  NER样本: {len([s for s in samples if s['task'] == 'ner'])}")
    print(f"  关系分类样本: {len([s for s in samples if s['task'] == 'relation'])}")
    print(f"  问答样本: {len([s for s in samples if s['task'] == 'qa'])}")
    print(f"  报告生成样本: {len([s for s in samples if s['task'] == 'report'])}")
    print(f"  总计: {len(samples)}")
    print(f"\n训练数据已保存: {output_file}")

    simple_output = output_dir / "instruction_train.json"
    with open(simple_output, 'w', encoding='utf-8') as f:
        json.dump(samples, f, ensure_ascii=False, indent=2)

    print(f"简化格式已保存: {simple_output}")

    return str(simple_output)


if __name__ == "__main__":
    output_path = main()
    print(f"\n训练数据路径: {output_path}")
