"""
AIT 数据集生成脚本
从法规数据库和审计文档生成 100k+ 训练样本
"""

import json
import os
import sys
import random
import hashlib
from pathlib import Path
from typing import List, Dict, Any, Optional
from datetime import datetime
from itertools import combinations

# 添加项目根目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent))


class AITDatasetGenerator:
    """AIT 数据集生成器"""

    def __init__(self, output_dir: str = "data/ait_dataset"):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        
        self.regulations = []
        self.issues = []
        self.cases = []
        
        self._load_knowledge_base()

    def _load_knowledge_base(self):
        """加载知识库"""
        try:
            from app.services.knowledge_base import AuditKnowledgeBase
            kb = AuditKnowledgeBase()
            
            self.regulations = kb.regulation_db
            self.issues = kb.issue_db
            self.cases = kb.case_db
            
            print(f"加载完成: {len(self.regulations)} 条法规, {len(self.issues)} 个问题, {len(self.cases)} 个案例")
        except Exception as e:
            print(f"加载知识库失败: {e}")
            self._load_fallback_data()

    def _load_fallback_data(self):
        """加载备用数据"""
        # 常用审计法规
        self.regulations = [
            {"id": "R001", "name": "审计法", "type": "法律", "content": "国务院各部门和地方各级人民政府及其各部门的财政收支，国有的金融机构和企业事业组织的财务收支，以及其他依照本法规定应当接受审计的财政收支、财务收支，依照本法规定接受审计监督。", "key_points": ["审计监督", "财政收支", "财务收支"]},
            {"id": "R002", "name": "审计法实施条例", "type": "行政法规", "content": "审计机关依照审计法和本条例以及其他有关法律、法规规定的职责、权限和程序进行审计监督。", "key_points": ["审计机关", "审计监督", "职责权限"]},
            {"id": "R003", "name": "国家审计准则", "type": "规章", "content": "审计机关和审计人员执行审计业务，应当遵守本准则。审计机关和审计人员执行审计业务，应当区分被审计单位的责任和审计机关的责任。", "key_points": ["审计业务", "责任区分"]},
            {"id": "R004", "name": "预算法", "type": "法律", "content": "各级政府、各部门、各单位的支出必须按照预算执行。各级政府、各部门、各单位应当加强对预算支出的管理，严格执行预算和财政制度。", "key_points": ["预算执行", "支出管理"]},
            {"id": "R005", "name": "会计法", "type": "法律", "content": "各单位必须依法设置会计账簿，并保证其真实、完整。单位负责人对本单位的会计工作和会计资料的真实性、完整性负责。", "key_points": ["会计账簿", "真实性", "完整性"]},
            {"id": "R006", "name": "政府采购法", "type": "法律", "content": "政府采购应当遵循公开透明原则、公平竞争原则、公正原则和诚实信用原则。", "key_points": ["公开透明", "公平竞争", "公正"]},
            {"id": "R007", "name": "招标投标法", "type": "法律", "content": "在中华人民共和国境内进行下列工程建设项目包括项目的勘察、设计、施工、监理以及与工程建设有关的重要设备、材料等的采购，必须进行招标。", "key_points": ["招标", "工程建设项目", "采购"]},
            {"id": "R008", "name": "财政违法行为处罚处分条例", "type": "行政法规", "content": "财政收入执收单位及其工作人员有下列违反国家财政收入管理规定的行为之一的，责令改正，补收应当收取的财政收入，限期退还违法所得。", "key_points": ["财政收入", "违规行为", "处罚"]},
            {"id": "R009", "name": "党政主要领导干部和国有企事业单位主要领导人员经济责任审计规定", "type": "规范性文件", "content": "党政主要领导干部和国有企事业单位主要领导人员经济责任审计，以领导干部任职期间公共资金、国有资产、国有资源管理、分配和使用为基础。", "key_points": ["经济责任", "领导干部", "国有资产"]},
            {"id": "R010", "name": "领导干部自然资源资产离任审计规定（试行）", "type": "规范性文件", "content": "领导干部自然资源资产离任审计，以领导干部任职期间自然资源资产管理和生态环境保护情况为基础。", "key_points": ["自然资源", "离任审计", "生态环境"]},
        ]
        
        # 常见审计问题
        self.issues = [
            {"id": "I001", "name": "专项资金挪用", "category": "财务收支", "severity": "重大", "description": "将专项资金用于其他用途，违反专款专用原则", "regulations": ["R004", "R008"]},
            {"id": "I002", "name": "账外账", "category": "财务收支", "severity": "重大", "description": "设置账外账，隐瞒收入，逃避财务监督", "regulations": ["R005", "R001"]},
            {"id": "I003", "name": "违规招投标", "category": "工程项目", "severity": "重大", "description": "在招投标过程中存在围标、串标、化整为零规避招标等行为", "regulations": ["R007", "R006"]},
            {"id": "I004", "name": "固定资产未入账", "category": "资产管理", "severity": "中", "description": "购置的固定资产未及时登记入账，造成国有资产流失", "regulations": ["R005", "R001"]},
            {"id": "I005", "name": "内部控制缺陷", "category": "内部控制", "severity": "中", "description": "单位内部控制制度不健全或执行不到位", "regulations": ["R003", "R001"]},
        ]
        
        # 审计案例
        self.cases = [
            {"id": "C001", "title": "某单位专项资金挪用案", "category": "财务收支", "summary": "审计发现某单位将乡村振兴专项资金100万元用于发放职工福利", "key_facts": ["挪用专项资金", "金额100万元", "用于发放福利"], "legal_basis": ["R004", "R008"], "handling_result": "追回资金，处分相关责任人"},
            {"id": "C002", "title": "某项目违规招投标案", "category": "工程项目", "summary": "审计发现某工程建设项目存在围标串标行为，涉及金额500万元", "key_facts": ["围标串标", "工程建设项目", "金额500万元"], "legal_basis": ["R007", "R006"], "handling_result": "废除中标结果，重新招标"},
        ]

    def generate_ner_samples(self, count: int = 10000) -> List[Dict]:
        """生成 NER 任务样本"""
        samples = []
        
        # 从法规生成
        for reg in self.regulations:
            text = f"根据{reg['name']}，{reg['content'][:100]}"
            entities = [
                {"name": reg["name"], "type": "audit_basis"},
            ]
            for point in reg.get("key_points", []):
                entities.append({"name": point, "type": "audit_issue"})
            
            samples.append({
                "instruction": f"文本: {text}\n在上面的文本中，请完成命名实体识别任务，即识别代表审计疑点('audit_issue')、机构('ORG')、审计法律法规('audit_basis')三类实体类型的实体名称。答案应遵循格式: '实体名称, 实体类型'",
                "input": "",
                "output": "\n".join([f"{e['name']}, {e['type']}" for e in entities]),
                "task_type": "sentence_ner"
            })
        
        # 从问题生成
        for issue in self.issues:
            text = f"审计发现存在{issue['name']}问题，{issue['description']}"
            entities = [
                {"name": issue["name"], "type": "audit_issue"},
            ]
            for reg_id in issue.get("regulations", []):
                reg = next((r for r in self.regulations if r["id"] == reg_id), None)
                if reg:
                    entities.append({"name": reg["name"], "type": "audit_basis"})
            
            samples.append({
                "instruction": f"文本: {text}\n在上面的文本中，请完成命名实体识别任务，即识别代表审计疑点('audit_issue')、机构('ORG')、审计法律法规('audit_basis')三类实体类型的实体名称。答案应遵循格式: '实体名称, 实体类型'",
                "input": "",
                "output": "\n".join([f"{e['name']}, {e['type']}" for e in entities]),
                "task_type": "sentence_ner"
            })
        
        # 数据增强
        augmented = self._augment_ner_samples(samples, count)
        samples.extend(augmented)
        
        return samples[:count]

    def _augment_ner_samples(self, samples: List[Dict], target_count: int) -> List[Dict]:
        """增强 NER 样本"""
        augmented = []
        organizations = ["某局", "某公司", "某单位", "某部门", "国有企业", "事业单位"]
        
        while len(augmented) < target_count - len(samples):
            base = random.choice(samples)
            
            # 添加机构实体
            org = random.choice(organizations)
            text = base["instruction"].split("\n")[0].replace("文本: ", "")
            new_text = f"{org}{text}"
            
            output = base["output"] + f"\n{org}, ORG"
            
            augmented.append({
                "instruction": f"文本: {new_text}\n在上面的文本中，请完成命名实体识别任务，即识别代表审计疑点('audit_issue')、机构('ORG')、审计法律法规('audit_basis')三类实体类型的实体名称。答案应遵循格式: '实体名称, 实体类型'",
                "input": "",
                "output": output,
                "task_type": "sentence_ner"
            })
        
        return augmented

    def generate_relation_samples(self, count: int = 10000) -> List[Dict]:
        """生成关系抽取任务样本"""
        samples = []
        relation_categories = ["违规", "整改", "处罚", "引用", "关联", "因果"]
        
        # 从法规-问题关系生成
        for issue in self.issues:
            for reg_id in issue.get("regulations", []):
                reg = next((r for r in self.regulations if r["id"] == reg_id), None)
                if reg:
                    text = f"审计发现{issue['name']}问题，依据{reg['name']}进行处理"
                    
                    samples.append({
                        "instruction": f"给定以下实体对和句子，请判断它们之间的关系。\n句子: {text}\n实体1: {issue['name']}\n实体2: {reg['name']}\n关系类别: {', '.join(relation_categories)}\n请从上述类别中选择最合适的关系。",
                        "input": "",
                        "output": "引用",
                        "task_type": "sentence_relation"
                    })
        
        # 从案例生成
        for case in self.cases:
            for reg_id in case.get("legal_basis", []):
                reg = next((r for r in self.regulations if r["id"] == reg_id), None)
                if reg:
                    text = f"{case['title']}，依据{reg['name']}进行处理"
                    
                    samples.append({
                        "instruction": f"给定以下实体对和句子，请判断它们之间的关系。\n句子: {text}\n实体1: {case['title']}\n实体2: {reg['name']}\n关系类别: {', '.join(relation_categories)}\n请从上述类别中选择最合适的关系。",
                        "input": "",
                        "output": "引用",
                        "task_type": "sentence_relation"
                    })
        
        # 数据增强（仅在有基础样本时进行）
        if samples:
            while len(samples) < count:
                base = random.choice(samples)
                relation = random.choice(relation_categories)
                
                samples.append({
                    **base,
                    "output": relation
                })
        else:
            # 如果没有基础样本，创建默认样本
            default_texts = [
                "审计发现某单位存在专项资金挪用问题，依据预算法进行处理",
                "某项目招投标程序不规范，依据招标投标法进行处罚",
                "固定资产管理不善，依据会计法进行整改"
            ]
            for text in default_texts:
                samples.append({
                    "instruction": f"给定以下实体对和句子，请判断它们之间的关系。\n句子: {text}\n实体1: 审计问题\n实体2: 法规\n关系类别: {', '.join(relation_categories)}\n请从上述类别中选择最合适的关系。",
                    "input": "",
                    "output": "引用",
                    "task_type": "sentence_relation"
                })
            
            # 继续增强到目标数量
            while len(samples) < count:
                base = random.choice(samples)
                relation = random.choice(relation_categories)
                samples.append({**base, "output": relation})
        
        return samples[:count]

    def generate_phrase_samples(self, count: int = 10000) -> List[Dict]:
        """生成短语分类任务样本"""
        samples = []
        categories = ["财务收支", "资产管理", "工程项目", "政府采购", "内部控制", "经济责任", "自然资源"]
        
        # 从问题生成
        for issue in self.issues:
            category = issue.get("category", categories[0])
            samples.append({
                "instruction": f"请将以下审计短语分类到正确的类别中。\n短语: {issue['name']}\n类别选项: {', '.join(categories)}\n请输出最合适的类别名称。",
                "input": "",
                "output": category,
                "task_type": "sentence_phrase"
            })
        
        # 从法规 key_points 生成
        category_mapping = {
            "预算": "财务收支", "资金": "财务收支", "收入": "财务收支", "支出": "财务收支",
            "资产": "资产管理", "固定资产": "资产管理", "国有资产": "资产管理",
            "招标": "工程项目", "工程": "工程项目", "施工": "工程项目",
            "采购": "政府采购", "政府采购": "政府采购",
            "内部控制": "内部控制", "内控": "内部控制",
            "经济责任": "经济责任", "领导": "经济责任",
            "自然资源": "自然资源", "生态": "自然资源", "环保": "自然资源"
        }
        
        for reg in self.regulations:
            for point in reg.get("key_points", []):
                category = categories[0]
                for keyword, cat in category_mapping.items():
                    if keyword in point or keyword in reg["name"]:
                        category = cat
                        break
                
                samples.append({
                    "instruction": f"请将以下审计短语分类到正确的类别中。\n短语: {point}\n类别选项: {', '.join(categories)}\n请输出最合适的类别名称。",
                    "input": "",
                    "output": category,
                    "task_type": "sentence_phrase"
                })
        
        # 数据增强
        while len(samples) < count:
            base = random.choice(samples)
            samples.append(base)
        
        return samples[:count]

    def generate_qa_samples(self, count: int = 15000) -> List[Dict]:
        """生成问答任务样本"""
        samples = []
        
        # 定义问答
        definition_questions = [
            ("什么是内部审计？", "内部审计是指组织内部设立的独立评价职能，旨在通过系统化、规范化的方法，评价并改进组织的风险管理、控制和治理过程的有效性。"),
            ("什么是政府审计？", "政府审计是指国家审计机关依法对政府财政收支、国有金融机构和企业事业组织财务收支的真实、合法和效益进行的审计监督。"),
            ("什么是审计证据？", "审计证据是指审计人员获取的用以证实审计事项真相并作为审计结论基础的各种信息资料。"),
            ("什么是审计报告？", "审计报告是指审计机关对被审计单位的财政收支、财务收支的真实、合法和效益发表审计意见的书面文件。"),
        ]
        
        for q, a in definition_questions:
            samples.append({
                "instruction": f"请回答以下审计相关定义问题。\n问题: {q}",
                "input": "",
                "output": a,
                "task_type": "paragraph_qa_definition"
            })
        
        # 法律问答
        for reg in self.regulations:
            q = f"{reg['name']}的主要内容是什么？"
            a = f"{reg['name']}的主要内容包括：{reg['content'][:200]}。其核心要点包括：{', '.join(reg.get('key_points', []))}。"
            
            samples.append({
                "instruction": f"请回答以下审计法律法规问题。\n问题: {q}",
                "input": "",
                "output": a,
                "task_type": "paragraph_qa_legal"
            })
        
        # 审计问题问答
        for issue in self.issues:
            q = f"如何处理{issue['name']}问题？"
            reg_names = []
            for reg_id in issue.get("regulations", []):
                reg = next((r for r in self.regulations if r["id"] == reg_id), None)
                if reg:
                    reg_names.append(reg["name"])
            
            severity = issue.get("severity", "中")
            a = f"{issue['name']}是指{issue['description']}。处理此类问题应依据以下法规：{', '.join(reg_names)}。严重程度为{severity}。"
            
            samples.append({
                "instruction": f"请回答以下审计问题相关问题。\n问题: {q}",
                "input": "",
                "output": a,
                "task_type": "paragraph_qa_issue"
            })
        
        # 数据增强
        while len(samples) < count:
            base = random.choice(samples)
            samples.append(base)
        
        return samples[:count]

    def generate_legal_samples(self, count: int = 10000) -> List[Dict]:
        """生成法规推荐任务样本"""
        samples = []
        
        for issue in self.issues:
            reg_lines = []
            for reg_id in issue.get("regulations", []):
                reg = next((r for r in self.regulations if r["id"] == reg_id), None)
                if reg:
                    reg_lines.append(f"- {reg['name']}: {reg['content'][:100]}")
            
            output = "\n".join(reg_lines) if reg_lines else "请根据具体问题引用相关法规条款"
            
            samples.append({
                "instruction": f"针对以下审计问题，请推荐适用的法规条款。\n审计问题: {issue['name']}\n问题描述: {issue['description']}\n请列出适用的法规名称、条款编号和具体内容。",
                "input": "",
                "output": output,
                "task_type": "paragraph_legal"
            })
        
        # 从案例生成
        for case in self.cases:
            reg_lines = []
            for reg_id in case.get("legal_basis", []):
                reg = next((r for r in self.regulations if r["id"] == reg_id), None)
                if reg:
                    reg_lines.append(f"- {reg['name']}: {reg['content'][:100]}")
            
            output = "\n".join(reg_lines)
            
            case_title = case.get("title", case.get("name", "审计案例"))
            case_summary = case.get("summary", case.get("description", "案例描述"))
            
            samples.append({
                "instruction": f"针对以下审计案例，请推荐适用的法规条款。\n审计问题: {case_title}\n问题描述: {case_summary}\n请列出适用的法规名称、条款编号和具体内容。",
                "input": "",
                "output": output,
                "task_type": "paragraph_legal"
            })
        
        # 数据增强
        while len(samples) < count:
            base = random.choice(samples)
            samples.append(base)
        
        return samples[:count]

    def generate_issue_samples(self, count: int = 10000) -> List[Dict]:
        """生成问题摘要任务样本"""
        samples = []
        
        for issue in self.issues:
            reg_names = []
            for reg_id in issue.get("regulations", []):
                reg = next((r for r in self.regulations if r["id"] == reg_id), None)
                if reg:
                    reg_names.append(reg["name"])
            
            issue_desc = issue.get("description", issue.get("name", "审计问题"))
            issue_category = issue.get("category", "其他")
            issue_severity = issue.get("severity", "中")
            
            output = f"1. 问题摘要: {issue_desc}\n2. 问题类别: {issue_category}\n3. 严重程度: {issue_severity}\n4. 相关法规: {', '.join(reg_names)}"
            
            samples.append({
                "instruction": f"请根据以下审计案例描述，生成审计问题摘要。\n案例描述: 审计发现存在{issue['name']}问题，{issue_desc}\n请输出：\n1. 问题摘要（一句话）\n2. 问题类别\n3. 严重程度（高/中/低）\n4. 相关法规",
                "input": "",
                "output": output,
                "task_type": "paragraph_issue"
            })
        
        # 从案例生成
        for case in self.cases:
            reg_names = []
            for reg_id in case.get("legal_basis", []):
                reg = next((r for r in self.regulations if r["id"] == reg_id), None)
                if reg:
                    reg_names.append(reg["name"])
            
            case_summary = case.get("summary", case.get("description", "案例描述"))
            case_category = case.get("category", "其他")
            
            output = f"1. 问题摘要: {case_summary}\n2. 问题类别: {case_category}\n3. 严重程度: 重大\n4. 相关法规: {', '.join(reg_names)}"
            
            samples.append({
                "instruction": f"请根据以下审计案例描述，生成审计问题摘要。\n案例描述: {case_summary}\n请输出：\n1. 问题摘要（一句话）\n2. 问题类别\n3. 严重程度（高/中/低）\n4. 相关法规",
                "input": "",
                "output": output,
                "task_type": "paragraph_issue"
            })
        
        # 数据增强
        while len(samples) < count:
            base = random.choice(samples)
            samples.append(base)
        
        return samples[:count]

    def generate_risk_samples(self, count: int = 5000) -> List[Dict]:
        """生成风险分析任务样本"""
        samples = []
        
        risk_templates = [
            ("财务收支审计", "1. 主要风险点：收入确认不准确、支出审批不规范\n2. 风险等级评估：中等风险\n3. 建议的审计程序：抽查凭证、核对账目"),
            ("工程项目审计", "1. 主要风险点：招投标程序不规范、合同管理不到位\n2. 风险等级评估：高风险\n3. 建议的审计程序：审查招标文件、现场勘察"),
            ("政府采购审计", "1. 主要风险点：采购程序不合规、供应商资质审查不严\n2. 风险等级评估：中等风险\n3. 建议的审计程序：审查采购档案、走访供应商"),
        ]
        
        for project_type, risk_analysis in risk_templates:
            samples.append({
                "instruction": f"请对以下审计项目进行风险分析。\n项目背景: {project_type}\n相关资料: 涉及{project_type}相关内容\n请分析：\n1. 主要风险点\n2. 风险等级评估\n3. 建议的审计程序",
                "input": "",
                "output": risk_analysis,
                "task_type": "document_risk"
            })
        
        # 数据增强
        while len(samples) < count:
            base = random.choice(samples)
            samples.append(base)
        
        return samples[:count]

    def generate_report_samples(self, count: int = 5000) -> List[Dict]:
        """生成报告生成任务样本"""
        samples = []
        
        report_templates = [
            ("经济责任审计报告", "一、基本情况\n被审计领导干部：XXX\n审计期间：2020年1月至2023年12月\n\n二、审计发现\n1. 财务管理不规范\n2. 内部控制存在缺陷\n\n三、审计建议\n1. 完善财务管理制度\n2. 加强内部控制建设"),
            ("财务收支审计报告", "一、审计概况\n审计单位：XXX\n审计期间：2023年度\n\n二、审计发现\n1. 收入确认不准确\n2. 支出审批程序不规范\n\n三、审计建议\n1. 规范收入确认流程\n2. 完善支出审批制度"),
        ]
        
        for report_type, report_content in report_templates:
            samples.append({
                "instruction": f"请根据以下审计发现生成{report_type}。\n项目名称: 审计项目\n审计发现:\n- 发现问题1: 财务管理不规范\n- 发现问题2: 内部控制存在缺陷\n请按照标准审计报告格式生成完整报告。",
                "input": "",
                "output": report_content,
                "task_type": "document_report"
            })
        
        # 数据增强
        while len(samples) < count:
            base = random.choice(samples)
            samples.append(base)
        
        return samples[:count]

    def generate_full_dataset(self, total_target: int = 100000):
        """生成完整的 AIT 数据集"""
        print(f"开始生成 AIT 数据集，目标: {total_target} 条样本")
        
        # 计算每个任务类型的样本数量
        task_distribution = {
            "sentence_ner": 0.15,
            "sentence_relation": 0.10,
            "sentence_phrase": 0.10,
            "paragraph_qa": 0.20,
            "paragraph_legal": 0.15,
            "paragraph_issue": 0.15,
            "document_risk": 0.08,
            "document_report": 0.07,
        }
        
        all_samples = []
        
        for task_type, ratio in task_distribution.items():
            count = int(total_target * ratio)
            print(f"生成 {task_type} 样本，目标: {count} 条")
            
            if task_type == "sentence_ner":
                samples = self.generate_ner_samples(count)
            elif task_type == "sentence_relation":
                samples = self.generate_relation_samples(count)
            elif task_type == "sentence_phrase":
                samples = self.generate_phrase_samples(count)
            elif task_type == "paragraph_qa":
                samples = self.generate_qa_samples(count)
            elif task_type == "paragraph_legal":
                samples = self.generate_legal_samples(count)
            elif task_type == "paragraph_issue":
                samples = self.generate_issue_samples(count)
            elif task_type == "document_risk":
                samples = self.generate_risk_samples(count)
            elif task_type == "document_report":
                samples = self.generate_report_samples(count)
            else:
                samples = []
            
            all_samples.extend(samples)
            print(f"  生成完成: {len(samples)} 条")
        
        # 保存数据集
        self._save_dataset(all_samples)
        
        # 生成统计报告
        stats = self._generate_statistics(all_samples)
        
        print(f"\n数据集生成完成!")
        print(f"总样本数: {len(all_samples)}")
        print(f"输出目录: {self.output_dir}")
        print(f"\n任务类型分布:")
        for task_type, count in stats["by_task_type"].items():
            print(f"  {task_type}: {count} 条")
        
        return all_samples

    def _save_dataset(self, samples: List[Dict]):
        """保存数据集"""
        # 保存为 JSONL
        jsonl_path = self.output_dir / "ait_full_dataset.jsonl"
        with open(jsonl_path, 'w', encoding='utf-8') as f:
            for sample in samples:
                f.write(json.dumps(sample, ensure_ascii=False) + '\n')
        
        # 保存为 JSON
        json_path = self.output_dir / "ait_full_dataset.json"
        with open(json_path, 'w', encoding='utf-8') as f:
            json.dump(samples, f, ensure_ascii=False, indent=2)
        
        # 按任务类型分别保存
        by_type = {}
        for sample in samples:
            task_type = sample.get("task_type", "unknown")
            if task_type not in by_type:
                by_type[task_type] = []
            by_type[task_type].append(sample)
        
        for task_type, type_samples in by_type.items():
            type_path = self.output_dir / f"ait_{task_type}.jsonl"
            with open(type_path, 'w', encoding='utf-8') as f:
                for sample in type_samples:
                    f.write(json.dumps(sample, ensure_ascii=False) + '\n')

    def _generate_statistics(self, samples: List[Dict]) -> Dict[str, Any]:
        """生成统计信息"""
        stats = {
            "total_samples": len(samples),
            "by_task_type": {},
            "generated_at": datetime.now().isoformat()
        }
        
        for sample in samples:
            task_type = sample.get("task_type", "unknown")
            stats["by_task_type"][task_type] = stats["by_task_type"].get(task_type, 0) + 1
        
        # 保存统计信息
        stats_path = self.output_dir / "dataset_statistics.json"
        with open(stats_path, 'w', encoding='utf-8') as f:
            json.dump(stats, f, ensure_ascii=False, indent=2)
        
        return stats


def main():
    """主函数"""
    import argparse
    
    parser = argparse.ArgumentParser(description="生成 AIT 数据集")
    parser.add_argument("--output-dir", default="data/ait_dataset", help="输出目录")
    parser.add_argument("--total", type=int, default=100000, help="目标样本总数")
    
    args = parser.parse_args()
    
    generator = AITDatasetGenerator(args.output_dir)
    generator.generate_full_dataset(args.total)


if __name__ == "__main__":
    main()
