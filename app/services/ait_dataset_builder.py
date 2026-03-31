"""AIT审计指令数据集构建工具"""

import json
import os
from pathlib import Path
from typing import List, Dict, Any, Optional
from datetime import datetime

from app.core.logger import logger


AIT_DATA_DIR = Path("app/data/ait_dataset")

SENTENCE_LEVEL_DIR = AIT_DATA_DIR / "sentence_level"
PARAGRAPH_LEVEL_DIR = AIT_DATA_DIR / "paragraph_level"
DOCUMENT_LEVEL_DIR = AIT_DATA_DIR / "document_level"


def init_directories():
    """初始化数据集目录结构"""
    for dir_path in [SENTENCE_LEVEL_DIR, PARAGRAPH_LEVEL_DIR, DOCUMENT_LEVEL_DIR]:
        dir_path.mkdir(parents=True, exist_ok=True)


def create_ner_instruction(
    text: str,
    entities: List[Dict[str, str]]
) -> Dict[str, Any]:
    """创建NER指令数据"""
    entity_output = "\n".join([
        f"{e['name']}, {e['type']}" for e in entities
    ])

    return {
        "instruction": f"文本: {text}\n在上面的文本中，请完成命名实体识别任务，即识别代表审计疑点('audit_issue')、机构('ORG')、审计法律法规('audit_basis')三类实体类型的实体名称。答案应遵循格式: '实体名称, 实体类型'",
        "input": "",
        "output": entity_output,
        "task_type": "sentence_ner"
    }


def create_relation_instruction(
    text: str,
    entity1: str,
    entity2: str,
    relation: str,
    relation_categories: List[str]
) -> Dict[str, Any]:
    """创建关系分类指令数据"""
    return {
        "instruction": f"给定以下实体对和句子，请判断它们之间的关系。\n句子: {text}\n实体1: {entity1}\n实体2: {entity2}\n关系类别: {', '.join(relation_categories)}\n请从上述类别中选择最合适的关系。",
        "input": "",
        "output": relation,
        "task_type": "sentence_relation"
    }


def create_phrase_classification_instruction(
    phrase: str,
    category: str,
    categories: List[str]
) -> Dict[str, Any]:
    """创建短语分类指令数据"""
    return {
        "instruction": f"请将以下审计短语分类到正确的类别中。\n短语: {phrase}\n类别选项: {', '.join(categories)}\n请输出最合适的类别名称。",
        "input": "",
        "output": category,
        "task_type": "sentence_phrase"
    }


def create_qa_instruction(
    question: str,
    answer: str
) -> Dict[str, Any]:
    """创建问答指令数据"""
    return {
        "instruction": f"请回答以下审计相关问题。\n问题: {question}",
        "input": "",
        "output": answer,
        "task_type": "paragraph_qa"
    }


def create_legal_recommendation_instruction(
    issue: str,
    description: str,
    regulations: List[Dict[str, str]]
) -> Dict[str, Any]:
    """创建法规推荐指令数据"""
    reg_output = "\n".join([
        f"- {r['name']}: {r['content']}" for r in regulations
    ])

    return {
        "instruction": f"针对以下审计问题，请推荐适用的法规条款。\n审计问题: {issue}\n问题描述: {description}\n请列出适用的法规名称、条款编号和具体内容。",
        "input": "",
        "output": reg_output,
        "task_type": "paragraph_legal"
    }


def create_issue_summary_instruction(
    case_description: str,
    summary: str,
    category: str,
    severity: str,
    regulations: List[str]
) -> Dict[str, Any]:
    """创建问题摘要指令数据"""
    output = f"1. 问题摘要: {summary}\n2. 问题类别: {category}\n3. 严重程度: {severity}\n4. 相关法规: {', '.join(regulations)}"

    return {
        "instruction": f"请根据以下审计案例描述，生成审计问题摘要。\n案例描述: {case_description}\n请输出：\n1. 问题摘要（一句话）\n2. 问题类别\n3. 严重程度（高/中/低）\n4. 相关法规",
        "input": "",
        "output": output,
        "task_type": "paragraph_issue"
    }


def create_risk_analysis_instruction(
    project_background: str,
    materials: str,
    risk_analysis: str
) -> Dict[str, Any]:
    """创建风险分析指令数据"""
    return {
        "instruction": f"请对以下审计项目进行风险分析。\n项目背景: {project_background}\n相关资料: {materials}\n请分析：\n1. 主要风险点\n2. 风险等级评估\n3. 建议的审计程序",
        "input": "",
        "output": risk_analysis,
        "task_type": "document_risk"
    }


def create_report_generation_instruction(
    project_name: str,
    findings: List[Dict[str, Any]],
    report_type: str,
    report_content: str
) -> Dict[str, Any]:
    """创建报告生成指令数据"""
    findings_text = "\n".join([
        f"- {f.get('title', '未知问题')}: {f.get('description', '')}"
        for f in findings
    ])

    return {
        "instruction": f"请根据以下审计发现生成{report_type}。\n项目名称: {project_name}\n审计发现:\n{findings_text}\n请按照标准审计报告格式生成完整报告。",
        "input": "",
        "output": report_content,
        "task_type": "document_report"
    }


def save_instruction_data(
    data: List[Dict[str, Any]],
    filename: str,
    level: str = "sentence"
):
    """保存指令数据"""
    init_directories()

    level_dirs = {
        "sentence": SENTENCE_LEVEL_DIR,
        "paragraph": PARAGRAPH_LEVEL_DIR,
        "document": DOCUMENT_LEVEL_DIR
    }

    output_dir = level_dirs.get(level, SENTENCE_LEVEL_DIR)
    output_path = output_dir / f"{filename}.json"

    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    logger.info(f"保存 {len(data)} 条指令数据到 {output_path}")


def load_instruction_data(filename: str, level: str = "sentence") -> List[Dict[str, Any]]:
    """加载指令数据"""
    level_dirs = {
        "sentence": SENTENCE_LEVEL_DIR,
        "paragraph": PARAGRAPH_LEVEL_DIR,
        "document": DOCUMENT_LEVEL_DIR
    }

    input_dir = level_dirs.get(level, SENTENCE_LEVEL_DIR)
    input_path = input_dir / f"{filename}.json"

    if not input_path.exists():
        logger.warning(f"文件不存在: {input_path}")
        return []

    with open(input_path, 'r', encoding='utf-8') as f:
        return json.load(f)


def get_dataset_statistics() -> Dict[str, Any]:
    """获取数据集统计信息"""
    stats = {
        "sentence_level": {},
        "paragraph_level": {},
        "document_level": {},
        "total": 0
    }

    for level_name, level_dir in [
        ("sentence_level", SENTENCE_LEVEL_DIR),
        ("paragraph_level", PARAGRAPH_LEVEL_DIR),
        ("document_level", DOCUMENT_LEVEL_DIR)
    ]:
        if level_dir.exists():
            for file in level_dir.glob("*.json"):
                try:
                    with open(file, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                        count = len(data) if isinstance(data, list) else 1
                        stats[level_name][file.stem] = count
                        stats["total"] += count
                except Exception as e:
                    logger.error(f"读取文件失败 {file}: {e}")

    return stats


def split_dataset(
    data: List[Dict[str, Any]],
    train_ratio: float = 0.8,
    val_ratio: float = 0.1,
    test_ratio: float = 0.1
) -> Dict[str, List[Dict[str, Any]]]:
    """分割数据集"""
    import random
    random.shuffle(data)

    total = len(data)
    train_end = int(total * train_ratio)
    val_end = train_end + int(total * val_ratio)

    return {
        "train": data[:train_end],
        "val": data[train_end:val_end],
        "test": data[val_end:]
    }


def create_sample_dataset():
    """创建示例数据集"""
    init_directories()

    ner_data = [
        create_ner_instruction(
            "通过对证券公司和国有企业审计，发现存在违规行为",
            [
                {"name": "证券公司", "type": "ORG"},
                {"name": "国有企业", "type": "ORG"},
                {"name": "违规行为", "type": "audit_issue"}
            ]
        ),
        create_ner_instruction(
            "根据招标投标法，某单位在采购过程中存在围标串标问题",
            [
                {"name": "招标投标法", "type": "audit_basis"},
                {"name": "某单位", "type": "ORG"},
                {"name": "围标串标", "type": "audit_issue"}
            ]
        )
    ]

    qa_data = [
        create_qa_instruction(
            "什么是内部审计？",
            "内部审计是指组织内部设立的独立评价职能，旨在通过系统化、规范化的方法，评价并改进组织的风险管理、控制和治理过程的有效性。"
        ),
        create_qa_instruction(
            "审计发现的主要类型有哪些？",
            "审计发现主要包括：1）违规问题；2）财务管理问题；3）内控缺陷；4）绩效问题；5）廉政问题。"
        )
    ]

    legal_data = [
        create_legal_recommendation_instruction(
            "专项资金挪用",
            "将专项资金用于其他用途",
            [
                {"name": "预算法", "content": "各级政府、各部门、各单位应当按照预算法的规定使用预算资金"},
                {"name": "财政违法行为处罚处分条例", "content": "截留、挪用财政资金的，责令改正，追回有关财政资金"}
            ]
        )
    ]

    save_instruction_data(ner_data, "ner_samples", "sentence")
    save_instruction_data(qa_data, "qa_samples", "paragraph")
    save_instruction_data(legal_data, "legal_samples", "paragraph")

    return get_dataset_statistics()


init_directories()
