#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
资源收集文件夹 -> 知识库 & 知识图谱 智能导入脚本

功能:
  1. 递归扫描"资源收集"目录下所有 .md 文件
  2. 智能分类: 基于路径/文件名/内容关键词 -> 6大分类(审计准则/法律法规/内部控制/财务管理/风险管理/典型案例)
  3. 去重: 基于内容hash + 标题相似度
  4. 结构化提取: 从法规/案例/问题文档中提取关键字段
  5. 写入 knowledge_index.json (扩充种子数据)
  6. 构建知识图谱节点和关系

用法:
  python scripts/import_resource_collection.py [--source DIR] [--dry-run] [--limit N]
"""

import argparse
import hashlib
import json
import os
import re
import sys
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

# ── 项目路径 ──────────────────────────────────────────────
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

DATA_DIR = PROJECT_ROOT / "app" / "data"
KNOWLEDGE_INDEX_PATH = DATA_DIR / "knowledge_index.json"
CATEGORIES_PATH = DATA_DIR / "knowledge_index_categories.json"

# ── 分类关键词映射 ──────────────────────────────────────────

# 6大知识分类
CATEGORY_AUDIT_STANDARD = "审计准则"
CATEGORY_LAW_REGULATION = "法律法规"
CATEGORY_INTERNAL_CONTROL = "内部控制"
CATEGORY_FINANCIAL_MANAGEMENT = "财务管理"
CATEGORY_RISK_MANAGEMENT = "风险管理"
CATEGORY_TYPICAL_CASE = "典型案例"

# 路径关键词 -> 分类
PATH_CATEGORY_MAP = {
    # 法律法规
    "法规": CATEGORY_LAW_REGULATION,
    "法律": CATEGORY_LAW_REGULATION,
    "条例": CATEGORY_LAW_REGULATION,
    "规章": CATEGORY_LAW_REGULATION,
    "规定": CATEGORY_LAW_REGULATION,
    "办法": CATEGORY_LAW_REGULATION,
    "招标": CATEGORY_LAW_REGULATION,
    "采购": CATEGORY_LAW_REGULATION,
    "建筑法规": CATEGORY_LAW_REGULATION,
    "公路法规": CATEGORY_LAW_REGULATION,
    "造价法规": CATEGORY_LAW_REGULATION,
    "涉农资金法规": CATEGORY_LAW_REGULATION,
    "民生法规": CATEGORY_LAW_REGULATION,
    "水利水电法规": CATEGORY_LAW_REGULATION,
    "北大法宝": CATEGORY_LAW_REGULATION,
    # 典型案例
    "案例": CATEGORY_TYPICAL_CASE,
    "报告": CATEGORY_TYPICAL_CASE,
    "经验介绍": CATEGORY_TYPICAL_CASE,
    "培训": CATEGORY_TYPICAL_CASE,
    "课件": CATEGORY_TYPICAL_CASE,
    "试题": CATEGORY_TYPICAL_CASE,
    # 财务管理
    "财务": CATEGORY_FINANCIAL_MANAGEMENT,
    "预算": CATEGORY_FINANCIAL_MANAGEMENT,
    "造价": CATEGORY_FINANCIAL_MANAGEMENT,
    "造价员": CATEGORY_FINANCIAL_MANAGEMENT,
    "成本": CATEGORY_FINANCIAL_MANAGEMENT,
    "工程管理": CATEGORY_FINANCIAL_MANAGEMENT,
    "结算": CATEGORY_FINANCIAL_MANAGEMENT,
    # 内部控制
    "内控": CATEGORY_INTERNAL_CONTROL,
    "合规": CATEGORY_INTERNAL_CONTROL,
    "审计程序": CATEGORY_INTERNAL_CONTROL,
    "文书": CATEGORY_INTERNAL_CONTROL,
    "档案": CATEGORY_INTERNAL_CONTROL,
    "投资项目审计程序": CATEGORY_INTERNAL_CONTROL,
    "跟踪审计": CATEGORY_INTERNAL_CONTROL,
    # 风险管理
    "风险": CATEGORY_RISK_MANAGEMENT,
    "安全": CATEGORY_RISK_MANAGEMENT,
    # 审计准则
    "准则": CATEGORY_AUDIT_STANDARD,
    "指南": CATEGORY_AUDIT_STANDARD,
    "操作指南": CATEGORY_AUDIT_STANDARD,
    "审计文书": CATEGORY_AUDIT_STANDARD,
    "定性表述": CATEGORY_AUDIT_STANDARD,
}

# 内容关键词 -> 分类 (优先级高于路径)
CONTENT_CATEGORY_KEYWORDS = {
    CATEGORY_LAW_REGULATION: [
        "中华人民共和国", "国务院", "令第", "实施细则", "实施条例",
        "主席令", "部令", "规定第", "办法第", "条例第",
        "本法自", "本办法自", "本规定自", "本条例自",
        "财政违法行为", "政府采购法", "招标投标法", "审计法",
        "会计法", "预算法", "建筑法", "合同法",
    ],
    CATEGORY_TYPICAL_CASE: [
        "审计发现", "审计调查", "违规金额", "责令改正",
        "追回", "挪用", "套取", "案例", "审计结果",
        "处理决定", "处罚", "处分", "移送司法机关",
    ],
    CATEGORY_FINANCIAL_MANAGEMENT: [
        "预算编制", "预算执行", "决算", "收支",
        "会计核算", "财务报表", "资产管理", "负债",
        "工程造价", "概算", "结算审核", "工程变更",
    ],
    CATEGORY_INTERNAL_CONTROL: [
        "内部控制", "内控规范", "监督机制", "审批流程",
        "不相容职务", "内部审计", "审计程序", "审计方案",
        "审计通知书", "审计工作底稿", "审计报告",
    ],
    CATEGORY_RISK_MANAGEMENT: [
        "风险评估", "风险识别", "风险应对", "风险监控",
        "安全漏洞", "数据泄露", "信息安全", "网络安全",
    ],
    CATEGORY_AUDIT_STANDARD: [
        "审计准则", "审计标准", "审计规范", "质量控制",
        "审计方法", "审计程序规定", "审计文书格式",
    ],
}

# 子分类映射 (从路径中提取)
SUBCATEGORY_PATTERNS = {
    # 法律法规子分类
    "国家法律": ["中华人民共和国"],
    "行政法规": ["条例", "规定", "办法"],
    "党内法规": ["党内", "中央", "八项规定", "厉行节约"],
    "部门规章": ["通知", "意见", "规范", "指引"],
    # 典型案例子分类
    "政府审计案例": ["政府", "部门", "机关", "财政"],
    "企业审计案例": ["企业", "公司", "国企", "上市公司"],
    "行业案例": ["医院", "学校", "高校", "银行"],
    "大案要案": ["千万", "亿", "特大", "重大"],
}

# ── 法规文档结构化提取 ─────────────────────────────────────

# 法规标题模式
REGULATION_TITLE_PATTERNS = [
    re.compile(r'《(.+?)》'),
    re.compile(r'(.+?(?:法|条例|规定|办法|意见|通知|细则|标准|规范))$'),
]

# 法规版本模式
VERSION_PATTERNS = [
    re.compile(r'(\d{4})年(?:修订|修正|修改|更新|施行)'),
    re.compile(r'(\d{4})年\d{1,2}月\d{1,2}日'),
]

# 要点提取
KEY_POINT_PATTERNS = [
    re.compile(r'(?:第[一二三四五六七八九十百]+章|第\d+章)\s+(.+)'),
    re.compile(r'关键[要点条][:：]\s*(.+)'),
]


def compute_content_hash(content: str) -> str:
    """计算内容hash，用于去重"""
    # 标准化：去除空白和标点后计算hash
    normalized = re.sub(r'\s+', '', content)
    normalized = re.sub(r'[，。、；：\u201c\u201d\u2018\u2019\uff01\uff1f\uff08\uff09()【】\[\]《》<>]', '', normalized)
    return hashlib.md5(normalized.encode('utf-8', errors='replace')).hexdigest()[:16]


def compute_title_hash(title: str) -> str:
    """计算标题hash"""
    normalized = title.strip().lower()
    normalized = re.sub(r'\s+', '', normalized)
    return hashlib.md5(normalized.encode('utf-8', errors='replace')).hexdigest()[:12]


def classify_by_path(rel_path: str) -> Optional[str]:
    """基于文件相对路径中的关键词进行分类"""
    path_lower = rel_path.lower().replace('\\', '/')

    # 按路径层级从深到浅匹配（更具体的路径优先）
    parts = path_lower.split('/')
    for part in reversed(parts):
        for keyword, category in PATH_CATEGORY_MAP.items():
            if keyword in part:
                return category
    return None


def classify_by_content(content: str, title: str) -> Optional[str]:
    """基于内容关键词进行分类"""
    text = f"{title} {content[:3000]}"  # 只看前3000字

    category_scores = {}
    for category, keywords in CONTENT_CATEGORY_KEYWORDS.items():
        score = sum(1 for kw in keywords if kw in text)
        if score > 0:
            category_scores[category] = score

    if category_scores:
        return max(category_scores, key=category_scores.get)
    return None


def determine_subcategory(category: str, title: str, content: str, rel_path: str) -> str:
    """确定子分类"""
    text = f"{title} {content[:2000]}"
    path_text = rel_path.replace('\\', '/')

    for subcategory, patterns in SUBCATEGORY_PATTERNS.items():
        for pattern in patterns:
            if pattern in text or pattern in path_text:
                return subcategory

    # 默认子分类
    default_subs = {
        CATEGORY_LAW_REGULATION: "行业规范",
        CATEGORY_TYPICAL_CASE: "行业案例",
        CATEGORY_FINANCIAL_MANAGEMENT: "财务审计方法",
        CATEGORY_INTERNAL_CONTROL: "内控规范",
        CATEGORY_RISK_MANAGEMENT: "风险识别",
        CATEGORY_AUDIT_STANDARD: "审计准则",
    }
    return default_subs.get(category, "未分类")


def extract_regulation_info(title: str, content: str) -> Dict[str, Any]:
    """从法规文档中提取结构化信息"""
    info = {
        "name": title,
        "version": "",
        "category": "行政法规",
        "content": "",
        "key_points": [],
        "related_issues": [],
    }

    # 提取法规名称
    for pattern in REGULATION_TITLE_PATTERNS:
        match = pattern.search(title)
        if match:
            info["name"] = match.group(1) if match.lastindex else match.group(0)
            break

    # 提取版本
    for pattern in VERSION_PATTERNS:
        match = pattern.search(f"{title} {content[:500]}")
        if match:
            info["version"] = f"{match.group(1)}年修订" if "修订" in content[:500] else f"{match.group(1)}年施行"
            break

    # 判断法规类别
    if "中华人民共和国" in title:
        info["category"] = "国家法律"
    elif any(kw in title for kw in ["党内", "中央", "八项规定", "厉行节约"]):
        info["category"] = "党内法规"
    elif any(kw in title for kw in ["通知", "意见", "规范", "指引", "指南"]):
        info["category"] = "部门规章"
    elif any(kw in title for kw in ["条例", "规定", "办法"]):
        info["category"] = "行政法规"

    # 提取内容摘要（取前500字）
    clean_content = content.strip()
    # 移除markdown标记
    clean_content = re.sub(r'^#+\s+', '', clean_content, flags=re.MULTILINE)
    clean_content = re.sub(r'\*+([^*]+)\*+', r'\1', clean_content)
    clean_content = re.sub(r'\s+', ' ', clean_content).strip()
    info["content"] = clean_content[:500]

    # 提取关键要点
    key_points = set()
    for pattern in KEY_POINT_PATTERNS:
        for match in pattern.finditer(content[:5000]):
            if match.lastindex:
                key_points.add(match.group(1).strip()[:30])

    # 从内容中提取关键短语
    if not key_points:
        # 尝试从章节标题中提取
        chapter_pattern = re.compile(r'(?:第[一二三四五六七八九十百]+章|第\d+章)\s+(.+)', re.MULTILINE)
        for match in chapter_pattern.finditer(content[:5000]):
            point = match.group(1).strip()[:30]
            if point and len(point) > 2:
                key_points.add(point)

    if not key_points:
        # 从前几段提取关键短语
        sentences = re.split(r'[。；]', content[:2000])
        for sent in sentences[:5]:
            sent = sent.strip()
            if len(sent) > 4 and len(sent) < 40:
                key_points.add(sent[:30])

    info["key_points"] = list(key_points)[:5]
    return info


def extract_issue_info(title: str, content: str, category: str) -> Dict[str, Any]:
    """从审计问题文档中提取结构化信息"""
    info = {
        "category": "",
        "severity": "一般",
        "keywords": [],
        "description": "",
        "regulations": [],
        "handling": "",
        "suggestion": "",
    }

    # 提取问题大类-小类
    big_category = ""
    for cat_keyword in ["财务违规", "预算管理", "资产管理", "采购违规", "违反八项规定",
                         "合同管理", "工程项目", "专项资金", "内部控制", "信息系统",
                         "社保基金", "环保资金", "扶贫领域", "税务合规", "绩效管理",
                         "人事管理", "会议培训", "财务报告"]:
        if cat_keyword in title or cat_keyword in content[:1000]:
            big_category = cat_keyword
            break

    if not big_category:
        big_category = category

    # 尝试提取小类
    small_cat = ""
    for line in content[:500].split('\n'):
        if '类型' in line or '类别' in line or '分类' in line:
            small_cat = line.split('：')[-1].strip() if '：' in line else ""
            break

    info["category"] = f"{big_category}-{small_cat}" if small_cat else big_category

    # 判断严重程度
    if any(kw in content[:2000] for kw in ["重大", "严重", "巨额", "挪用", "骗取"]):
        info["severity"] = "重大"
    elif any(kw in content[:2000] for kw in ["重要", "较大", "违规"]):
        info["severity"] = "重要"
    else:
        info["severity"] = "一般"

    # 提取关键词
    keywords = set()
    # 从标题提取
    title_words = re.findall(r'[\u4e00-\u9fa5]{2,6}', title)
    keywords.update(title_words[:3])

    # 从内容高频词提取
    word_freq = defaultdict(int)
    for word in re.findall(r'[\u4e00-\u9fa5]{2,4}', content[:3000]):
        if word not in {'的', '了', '在', '是', '和', '有', '对', '为', '以', '等', '或', '及'}:
            word_freq[word] += 1
    top_words = sorted(word_freq.items(), key=lambda x: x[1], reverse=True)[:8]
    keywords.update(w for w, _ in top_words)
    info["keywords"] = list(keywords)[:8]

    # 提取描述
    clean_content = re.sub(r'^#+\s+', '', content, flags=re.MULTILINE)
    clean_content = re.sub(r'\s+', ' ', clean_content).strip()
    info["description"] = clean_content[:300]

    # 提取法规引用
    reg_refs = re.findall(r'《([^》]+)》', content[:5000])
    info["regulations"] = [f"《{r}》" for r in reg_refs[:5]]

    # 提取处理方式和建议
    for line in content[:3000].split('\n'):
        line = line.strip()
        if '处理' in line and len(line) > 5 and not info["handling"]:
            info["handling"] = line[:100]
        elif '建议' in line and len(line) > 5 and not info["suggestion"]:
            info["suggestion"] = line[:100]

    return info


def extract_case_info(title: str, content: str) -> Dict[str, Any]:
    """从案例文档中提取结构化信息"""
    info = {
        "title": title,
        "category": "",
        "case_type": "典型案例",
        "summary": "",
        "key_facts": [],
        "legal_basis": [],
        "handling_result": "",
        "lessons": "",
    }

    # 判断案例类型
    if any(kw in f"{title} {content[:1000]}" for kw in ["大案", "要案", "千万", "亿元"]):
        info["case_type"] = "大案要案"
    elif any(kw in f"{title} {content[:1000]}" for kw in ["医院", "学校", "高校", "银行", "国企"]):
        info["case_type"] = "行业案例"
    else:
        info["case_type"] = "典型案例"

    # 提取案例分类
    for cat_kw in ["财务违规", "采购违规", "违反八项规定", "社保基金", "扶贫",
                    "资产管理", "教育", "医疗", "工程"]:
        if cat_kw in title or cat_kw in content[:1000]:
            info["category"] = cat_kw
            break
    if not info["category"]:
        info["category"] = "其他"

    # 提取摘要
    clean_content = re.sub(r'^#+\s+', '', content, flags=re.MULTILINE)
    clean_content = re.sub(r'\s+', ' ', clean_content).strip()
    info["summary"] = clean_content[:500]

    # 提取关键事实
    facts = []
    for line in content[:3000].split('\n'):
        line = line.strip()
        if any(kw in line for kw in ['万元', '元', '资金', '违规', '挪用', '套取', '骗取']):
            if len(line) > 5 and len(line) < 100:
                facts.append(line[:80])
    info["key_facts"] = facts[:5]

    # 提取法律依据
    reg_refs = re.findall(r'《([^》]+)》', content[:5000])
    info["legal_basis"] = [f"《{r}》" for r in reg_refs[:5]]

    # 提取处理结果
    for line in content[:5000].split('\n'):
        line = line.strip()
        if any(kw in line for kw in ['追回', '没收', '处罚', '处分', '移送', '追究']):
            if len(line) > 5 and not info["handling_result"]:
                info["handling_result"] = line[:200]
                break

    # 提取经验教训
    for line in content[:5000].split('\n'):
        line = line.strip()
        if any(kw in line for kw in ['教训', '启示', '经验', '建议', '应当', '应该']):
            if len(line) > 5 and not info["lessons"]:
                info["lessons"] = line[:200]
                break

    return info


class ResourceImporter:
    """资源收集智能导入器"""

    def __init__(self, source_dir: str, dry_run: bool = False, limit: int = 0):
        self.source_dir = Path(source_dir)
        self.dry_run = dry_run
        self.limit = limit

        # 加载现有知识库
        self.knowledge_data = self._load_json(KNOWLEDGE_INDEX_PATH, {
            "audit_regulations": [],
            "audit_issues": [],
            "audit_cases": [],
            "industry_knowledge": {}
        })

        # 去重集合
        self.existing_hashes: Set[str] = set()
        self.existing_titles: Dict[str, str] = {}  # title_hash -> title

        # 统计
        self.stats = {
            "total_files": 0,
            "processed": 0,
            "skipped_duplicate": 0,
            "skipped_empty": 0,
            "skipped_sync_conflict": 0,
            "imported_regulations": 0,
            "imported_issues": 0,
            "imported_cases": 0,
            "imported_general": 0,
            "errors": 0,
        }

        # 知识图谱数据
        self.graph_nodes: List[Dict[str, Any]] = []
        self.graph_edges: List[Dict[str, Any]] = []

        # 分类统计
        self.category_counts: Dict[str, int] = defaultdict(int)

        # 初始化去重集合
        self._init_dedup()

    def _load_json(self, path: Path, default: Any = None) -> Any:
        """加载JSON文件"""
        if path.exists():
            try:
                with open(path, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception as e:
                print(f"  [WARN] 加载 {path} 失败: {e}")
        return default if default is not None else {}

    def _save_json(self, path: Path, data: Any):
        """保存JSON文件"""
        if self.dry_run:
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def _init_dedup(self):
        """从现有知识库中初始化去重集合"""
        # 从法规中提取
        for reg in self.knowledge_data.get("audit_regulations", []):
            name = reg.get("name", "")
            content = reg.get("content", "")
            if name:
                self.existing_titles[compute_title_hash(name)] = name
            if content:
                self.existing_hashes.add(compute_content_hash(content))

        # 从问题中提取
        for issue in self.knowledge_data.get("audit_issues", []):
            desc = issue.get("description", "")
            if desc:
                self.existing_hashes.add(compute_content_hash(desc))
            cat = issue.get("category", "")
            if cat:
                self.existing_titles[compute_title_hash(cat)] = cat

        # 从案例中提取
        for case in self.knowledge_data.get("audit_cases", []):
            title = case.get("title", "")
            summary = case.get("summary", "")
            if title:
                self.existing_titles[compute_title_hash(title)] = title
            if summary:
                self.existing_hashes.add(compute_content_hash(summary))

        print(f"  已有知识条目: 法规={len(self.knowledge_data.get('audit_regulations', []))}, "
              f"问题={len(self.knowledge_data.get('audit_issues', []))}, "
              f"案例={len(self.knowledge_data.get('audit_cases', []))}")
        print(f"  去重集合: content_hashes={len(self.existing_hashes)}, title_hashes={len(self.existing_titles)}")

    def _is_duplicate(self, title: str, content: str) -> bool:
        """检查是否重复"""
        # 1. 内容hash去重
        content_hash = compute_content_hash(content)
        if content_hash in self.existing_hashes:
            return True

        # 2. 标题hash去重
        title_hash = compute_title_hash(title)
        if title_hash in self.existing_titles:
            # 标题完全相同也算重复
            return True

        # 3. 内容高度相似检查（简易版：取前200字）
        if len(content) > 100:
            prefix_hash = compute_content_hash(content[:200])
            # 这里的prefix_hash不能直接和existing_hashes比较，
            # 但我们可以在后续添加时记录
            pass

        return False

    def _record_added(self, title: str, content: str):
        """记录已添加的条目，用于后续去重"""
        self.existing_hashes.add(compute_content_hash(content))
        self.existing_titles[compute_title_hash(title)] = title

    def scan_files(self) -> List[Path]:
        """扫描所有.md文件"""
        md_files = []
        if not self.source_dir.exists():
            print(f"  [ERROR] 源目录不存在: {self.source_dir}")
            return md_files

        print(f"\n[1] 扫描目录: {self.source_dir}")
        for ext in ['*.md']:
            for fp in self.source_dir.rglob(ext):
                # 跳过 .sync 目录下的冲突文件
                if '.sync' in str(fp):
                    continue
                # 跳过 convert_log
                if fp.name == 'convert_log.txt':
                    continue
                md_files.append(fp)

        self.stats["total_files"] = len(md_files)
        print(f"  找到 {len(md_files)} 个 .md 文件")
        return md_files

    def read_file_content(self, filepath: Path) -> Optional[str]:
        """读取文件内容"""
        try:
            # 限制文件大小（50MB）
            if filepath.stat().st_size > 50 * 1024 * 1024:
                print(f"  [SKIP] 文件过大: {filepath.name}")
                return None

            for encoding in ['utf-8', 'gbk', 'gb2312', 'utf-16']:
                try:
                    content = filepath.read_text(encoding=encoding)
                    return content
                except (UnicodeDecodeError, UnicodeError):
                    continue

            print(f"  [WARN] 无法解码: {filepath.name}")
            return None
        except Exception as e:
            print(f"  [ERROR] 读取失败 {filepath.name}: {e}")
            self.stats["errors"] += 1
            return None

    def process_file(self, filepath: Path) -> Optional[Dict[str, Any]]:
        """处理单个文件 -> 分类 + 结构化"""
        rel_path = str(filepath.relative_to(self.source_dir))
        title = filepath.stem  # 文件名（无扩展名）作为标题

        # 清理标题
        title = re.sub(r'\.sync-conflict-\d+-\w+', '', title)  # 移除sync冲突后缀
        title = re.sub(r'[_\s]+', ' ', title).strip()
        if len(title) > 150:
            title = title[:150]

        # 读取内容
        content = self.read_file_content(filepath)
        if not content:
            self.stats["skipped_empty"] += 1
            return None

        # 跳过sync冲突文件
        if '.sync-conflict-' in filepath.name:
            self.stats["skipped_sync_conflict"] += 1
            return None

        # 跳过转换失败的占位符内容
        invalid_markers = ['无法解析', '转换失败', 'Package not found', '无法自动解析', '*此文件']
        if any(m in content[:200] for m in invalid_markers):
            self.stats["skipped_empty"] += 1
            return None

        # 跳过内容太短的文件
        clean_len = len(re.sub(r'\s+', '', content))
        if clean_len < 30:
            self.stats["skipped_empty"] += 1
            return None

        # 去重检查
        if self._is_duplicate(title, content):
            self.stats["skipped_duplicate"] += 1
            return None

        # 智能分类
        category = classify_by_content(content, title) or classify_by_path(rel_path)
        if not category:
            category = CATEGORY_LAW_REGULATION  # 默认归入法律法规

        subcategory = determine_subcategory(category, title, content, rel_path)

        # 更新分类统计
        self.category_counts[f"{category}/{subcategory}"] += 1

        # 根据分类提取结构化信息
        result = {
            "source_file": rel_path,
            "title": title,
            "category": category,
            "subcategory": subcategory,
            "content": content,
        }

        if category == CATEGORY_LAW_REGULATION:
            reg_info = extract_regulation_info(title, content)
            result["structured"] = reg_info
            result["item_type"] = "regulation"
        elif category == CATEGORY_TYPICAL_CASE:
            case_info = extract_case_info(title, content)
            result["structured"] = case_info
            result["item_type"] = "case"
        elif category in [CATEGORY_FINANCIAL_MANAGEMENT, CATEGORY_INTERNAL_CONTROL,
                          CATEGORY_RISK_MANAGEMENT, CATEGORY_AUDIT_STANDARD]:
            issue_info = extract_issue_info(title, content, category)
            result["structured"] = issue_info
            result["item_type"] = "issue"
        else:
            result["structured"] = {}
            result["item_type"] = "general"

        return result

    def add_to_knowledge_base(self, item: Dict[str, Any]):
        """将处理后的条目添加到知识库数据结构中"""
        item_type = item["item_type"]
        structured = item.get("structured", {})
        category = item["category"]
        content = item["content"]
        title = item["title"]

        if item_type == "regulation":
            # 确定新ID
            existing_regs = self.knowledge_data.get("audit_regulations", [])
            max_num = 0
            for reg in existing_regs:
                if reg.get("id", "").startswith("R"):
                    try:
                        num = int(reg["id"][1:])
                        max_num = max(max_num, num)
                    except ValueError:
                        pass
            new_id = f"R{max_num + 1:03d}"

            reg_entry = {
                "id": new_id,
                "name": structured.get("name", title),
                "version": structured.get("version", ""),
                "category": structured.get("category", "行业规范"),
                "content": structured.get("content", content[:500]),
                "key_points": structured.get("key_points", []),
                "related_issues": [],
                "source_path": item.get("source_file", ""),
                "subcategory": item.get("subcategory", ""),
            }

            if not self.dry_run:
                self.knowledge_data.setdefault("audit_regulations", []).append(reg_entry)

            self.stats["imported_regulations"] += 1
            self._record_add_to_graph(reg_entry, "regulation")

        elif item_type == "case":
            existing_cases = self.knowledge_data.get("audit_cases", [])
            max_num = 0
            for case in existing_cases:
                if case.get("id", "").startswith("C"):
                    try:
                        num = int(case["id"][1:])
                        max_num = max(max_num, num)
                    except ValueError:
                        pass
            new_id = f"C{max_num + 1:03d}"

            case_entry = {
                "id": new_id,
                "title": structured.get("title", title),
                "category": structured.get("category", "其他"),
                "case_type": structured.get("case_type", "典型案例"),
                "summary": structured.get("summary", content[:500]),
                "key_facts": structured.get("key_facts", []),
                "legal_basis": structured.get("legal_basis", []),
                "handling_result": structured.get("handling_result", ""),
                "lessons": structured.get("lessons", ""),
                "source_path": item.get("source_file", ""),
                "subcategory": item.get("subcategory", ""),
            }

            if not self.dry_run:
                self.knowledge_data.setdefault("audit_cases", []).append(case_entry)

            self.stats["imported_cases"] += 1
            self._record_add_to_graph(case_entry, "case")

        elif item_type == "issue":
            existing_issues = self.knowledge_data.get("audit_issues", [])
            max_num = 0
            for issue in existing_issues:
                if issue.get("id", "").startswith("I"):
                    try:
                        num = int(issue["id"][1:])
                        max_num = max(max_num, num)
                    except ValueError:
                        pass
            new_id = f"I{max_num + 1:03d}"

            issue_entry = {
                "id": new_id,
                "category": structured.get("category", item.get("subcategory", "其他")),
                "severity": structured.get("severity", "一般"),
                "keywords": structured.get("keywords", []),
                "description": structured.get("description", content[:300]),
                "regulations": structured.get("regulations", []),
                "handling": structured.get("handling", ""),
                "suggestion": structured.get("suggestion", ""),
                "source_path": item.get("source_file", ""),
                "knowledge_category": category,
            }

            if not self.dry_run:
                self.knowledge_data.setdefault("audit_issues", []).append(issue_entry)

            self.stats["imported_issues"] += 1
            self._record_add_to_graph(issue_entry, "issue")

        else:
            self.stats["imported_general"] += 1

        self._record_added(title, content)

    def _record_add_to_graph(self, entry: Dict[str, Any], node_type: str):
        """记录知识图谱节点和关系"""
        entry_id = entry.get("id", "")
        name = entry.get("name", entry.get("title", ""))

        if not name:
            return

        # 创建节点
        node = {
            "id": f"kg_{entry_id}",
            "name": name,
            "type": node_type,
            "properties": {
                "source": entry.get("source_path", ""),
                "category": entry.get("category", ""),
            },
            "labels": [node_type, entry.get("category", "")],
        }
        self.graph_nodes.append(node)

        # 创建关系：法规 -> 相关问题
        if node_type == "regulation":
            related_ids = entry.get("related_issues", [])
            for rid in related_ids:
                self.graph_edges.append({
                    "id": f"ke_{entry_id}_{rid}",
                    "source_id": f"kg_{entry_id}",
                    "target_id": f"kg_{rid}",
                    "type": "引用",
                    "properties": {},
                })

        # 创建关系：案例 -> 法规引用
        elif node_type == "case":
            for ref in entry.get("legal_basis", []):
                self.graph_edges.append({
                    "id": f"ke_{entry_id}_ref_{hash(ref) % 10000}",
                    "source_id": f"kg_{entry_id}",
                    "target_id": f"kg_ref_{compute_title_hash(ref)}",
                    "type": "引用",
                    "properties": {"ref_name": ref},
                })

        # 创建关系：问题 -> 法规引用
        elif node_type == "issue":
            for ref in entry.get("regulations", []):
                self.graph_edges.append({
                    "id": f"ke_{entry_id}_reg_{hash(ref) % 10000}",
                    "source_id": f"kg_{entry_id}",
                    "target_id": f"kg_ref_{compute_title_hash(ref)}",
                    "type": "依据",
                    "properties": {"ref_name": ref},
                })

    def save_knowledge_base(self):
        """保存知识库数据"""
        if self.dry_run:
            print("\n  [DRY-RUN] 跳过保存")
            return

        print(f"\n[4] 保存知识库数据...")

        # 备份原文件
        if KNOWLEDGE_INDEX_PATH.exists():
            backup_path = KNOWLEDGE_INDEX_PATH.with_suffix('.json.bak')
            import shutil
            shutil.copy2(KNOWLEDGE_INDEX_PATH, backup_path)
            print(f"  备份: {backup_path}")

        # 保存知识索引
        self._save_json(KNOWLEDGE_INDEX_PATH, self.knowledge_data)
        print(f"  已保存: {KNOWLEDGE_INDEX_PATH}")

        # 保存知识图谱数据
        graph_data = {
            "nodes": self.graph_nodes,
            "edges": self.graph_edges,
            "metadata": {
                "import_time": datetime.now().isoformat(),
                "total_nodes": len(self.graph_nodes),
                "total_edges": len(self.graph_edges),
            }
        }
        graph_path = DATA_DIR / "knowledge_graph_import.json"
        self._save_json(graph_path, graph_data)
        print(f"  已保存: {graph_path}")

        # 更新分类文件（合并新发现的子分类）
        categories = self._load_json(CATEGORIES_PATH, {})
        for cat_sub in self.category_counts:
            parts = cat_sub.split("/", 1)
            if len(parts) == 2:
                cat, sub = parts
                if cat in categories:
                    existing_subs = categories[cat].get("子分类", [])
                    if sub not in existing_subs:
                        existing_subs.append(sub)
                        categories[cat]["子分类"] = existing_subs
        self._save_json(CATEGORIES_PATH, categories)
        print(f"  已更新: {CATEGORIES_PATH}")

    def run(self):
        """执行导入"""
        start_time = time.time()

        print("=" * 60)
        print("资源收集 -> 知识库 & 知识图谱 智能导入")
        print("=" * 60)
        print(f"  源目录: {self.source_dir}")
        print(f"  Dry-run: {self.dry_run}")
        print(f"  限数: {self.limit or '无限制'}")

        # 1. 扫描文件
        files = self.scan_files()
        if not files:
            print("  未找到文件，退出")
            return

        # 2. 处理文件
        print(f"\n[2] 处理文件...")
        processed = 0
        for filepath in files:
            if self.limit > 0 and processed >= self.limit:
                print(f"  达到限制 ({self.limit})，停止处理")
                break

            result = self.process_file(filepath)
            if result:
                self.add_to_knowledge_base(result)
                processed += 1

            self.stats["processed"] += 1

            # 进度输出
            if self.stats["processed"] % 500 == 0:
                elapsed = time.time() - start_time
                rate = self.stats["processed"] / elapsed if elapsed > 0 else 0
                eta = (len(files) - self.stats["processed"]) / rate if rate > 0 else 0
                print(f"  [{self.stats['processed']}/{len(files)}] "
                      f"{self.stats['processed']/len(files)*100:.1f}% "
                      f"速率:{rate:.1f}个/秒 "
                      f"ETA:{eta/60:.1f}分")

        # 3. 构建知识图谱关系
        print(f"\n[3] 构建知识图谱关系...")
        self._build_graph_relations()

        # 4. 保存
        self.save_knowledge_base()

        # 5. 报告
        elapsed = time.time() - start_time
        self._print_report(elapsed)

    def _build_graph_relations(self):
        """构建知识图谱关系"""
        # 基于法规引用关系
        regulations = self.knowledge_data.get("audit_regulations", [])
        issues = self.knowledge_data.get("audit_issues", [])
        cases = self.knowledge_data.get("audit_cases", [])

        # 法规之间的引用关系
        for reg in regulations:
            for related_id in reg.get("related_issues", []):
                # 查找对应法规
                for other_reg in regulations:
                    if other_reg.get("id") == related_id:
                        self.graph_edges.append({
                            "id": f"ke_rel_{reg['id']}_{related_id}",
                            "source_id": f"kg_{reg['id']}",
                            "target_id": f"kg_{related_id}",
                            "type": "相关",
                            "properties": {},
                        })

        # 问题 -> 法规的引用关系
        for issue in issues:
            for ref in issue.get("regulations", []):
                # 查找对应法规
                for reg in regulations:
                    if reg.get("name", "") in ref:
                        self.graph_edges.append({
                            "id": f"ke_iss_{issue['id']}_{reg['id']}",
                            "source_id": f"kg_{issue['id']}",
                            "target_id": f"kg_{reg['id']}",
                            "type": "依据",
                            "properties": {},
                        })
                        break

        # 案例 -> 法规的引用关系
        for case in cases:
            for ref in case.get("legal_basis", []):
                for reg in regulations:
                    if reg.get("name", "") in ref:
                        self.graph_edges.append({
                            "id": f"ke_case_{case['id']}_{reg['id']}",
                            "source_id": f"kg_{case['id']}",
                            "target_id": f"kg_{reg['id']}",
                            "type": "引用",
                            "properties": {},
                        })
                        break

        print(f"  图谱节点: {len(self.graph_nodes)}")
        print(f"  图谱关系: {len(self.graph_edges)}")

    def _print_report(self, elapsed: float):
        """打印导入报告"""
        print("\n" + "=" * 60)
        print("导入完成 - 统计报告")
        print("=" * 60)
        print(f"  总耗时: {elapsed:.1f} 秒 ({elapsed/60:.1f} 分钟)")
        print(f"  处理速率: {self.stats['processed']/elapsed:.1f} 个/秒")
        print(f"")
        print(f"  文件统计:")
        print(f"    总文件数: {self.stats['total_files']}")
        print(f"    已处理:   {self.stats['processed']}")
        print(f"    内容为空: {self.stats['skipped_empty']}")
        print(f"    重复跳过: {self.stats['skipped_duplicate']}")
        print(f"    冲突跳过: {self.stats['skipped_sync_conflict']}")
        print(f"    处理错误: {self.stats['errors']}")
        print(f"")
        print(f"  导入统计:")
        print(f"    法规条目: {self.stats['imported_regulations']}")
        print(f"    问题条目: {self.stats['imported_issues']}")
        print(f"    案例条目: {self.stats['imported_cases']}")
        print(f"    通用条目: {self.stats['imported_general']}")
        print(f"")
        print(f"  知识库总规模:")
        print(f"    法规: {len(self.knowledge_data.get('audit_regulations', []))}")
        print(f"    问题: {len(self.knowledge_data.get('audit_issues', []))}")
        print(f"    案例: {len(self.knowledge_data.get('audit_cases', []))}")
        print(f"")
        print(f"  知识图谱:")
        print(f"    节点: {len(self.graph_nodes)}")
        print(f"    关系: {len(self.graph_edges)}")
        print(f"")
        print(f"  分类分布 (Top 20):")
        sorted_cats = sorted(self.category_counts.items(), key=lambda x: x[1], reverse=True)
        for cat, count in sorted_cats[:20]:
            print(f"    {cat}: {count}")

        if self.dry_run:
            print(f"\n  *** DRY-RUN 模式: 未实际写入任何数据 ***")


def main():
    parser = argparse.ArgumentParser(description="资源收集 -> 知识库 & 知识图谱 智能导入")
    parser.add_argument("--source", default=str(PROJECT_ROOT / "资源收集"),
                        help="资源收集目录路径")
    parser.add_argument("--dry-run", action="store_true",
                        help="试运行，不写入任何数据")
    parser.add_argument("--limit", type=int, default=0,
                        help="限制处理文件数量 (0=不限制)")
    args = parser.parse_args()

    importer = ResourceImporter(
        source_dir=args.source,
        dry_run=args.dry_run,
        limit=args.limit,
    )
    importer.run()


if __name__ == "__main__":
    main()
