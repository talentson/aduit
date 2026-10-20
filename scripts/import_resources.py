"""从资源收集目录批量导入高质量审计数据到知识库。

扫描 资源收集/ 目录下的 markdown 文件，自动分类为法规、方法、案例、问题，
追加到 knowledge_base/ 目录的 JSON 文件中。
"""
import json
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

KB_DIR = Path("knowledge_base")
RES_DIR = Path("资源收集")

CATEGORY_KEYWORDS = {
    "regulation": [
        "法", "条例", "规定", "办法", "准则", "规则", "细则", "规范",
        "法律", "法规", "规章", "制度", "标准", "通知", "意见", "决定",
    ],
    "method": [
        "方法", "指南", "手册", "经验", "技巧", "流程", "步骤", "方案",
        "实务", "操作", "指引", "秘籍", "经验分享", "怎样", "如何",
    ],
    "case": [
        "案例", "实例", "实例", "纠纷", "判例", "示例", "索赔",
    ],
    "issue": [
        "问题", "违规", "违纪", "定性", "处罚", "误区", "风险",
        "处理", "常见", "漏洞",
    ],
}


def classify_file(filename: str, content: str) -> str:
    """根据文件名和内容分类。"""
    name = filename.lower()
    text = (filename + content[:500]).lower()

    scores = {"regulation": 0, "method": 0, "case": 0, "issue": 0}
    for cat, keywords in CATEGORY_KEYWORDS.items():
        for kw in keywords:
            if kw in name:
                scores[cat] += 3
            if kw in text:
                scores[cat] += 1

    if "案例" in filename or "索赔" in filename or "纠纷" in filename:
        scores["case"] += 5
    if "法规" in filename or "法" in filename and "办法" not in filename:
        scores["regulation"] += 5
    if "方法" in filename or "经验" in filename or "手册" in filename:
        scores["method"] += 5
    if "问题" in filename or "定性" in filename or "违规" in filename:
        scores["issue"] += 5

    best = max(scores, key=scores.get)
    return best if scores[best] > 0 else "regulation"


def extract_title(content: str, filename: str) -> str:
    """从markdown内容提取标题。"""
    for line in content.split("\n")[:20]:
        line = line.strip()
        if line.startswith("#"):
            return line.lstrip("#").strip()
    return Path(filename).stem


def extract_sections(content: str) -> dict:
    """提取文档中的章节。"""
    sections = {}
    current_section = "正文"
    current_text = []
    for line in content.split("\n"):
        stripped = line.strip()
        if stripped.startswith("#"):
            if current_text:
                sections[current_section] = "\n".join(current_text).strip()
            current_section = stripped.lstrip("#").strip()
            current_text = []
        else:
            if stripped:
                current_text.append(stripped)
    if current_text:
        sections[current_section] = "\n".join(current_text).strip()
    return sections


def clean_markdown(text: str) -> str:
    """清理markdown标记。"""
    text = re.sub(r'#{1,6}\s*', '', text)
    text = re.sub(r'\*\*(.+?)\*\*', r'\1', text)
    text = re.sub(r'\*(.+?)\*', r'\1', text)
    text = re.sub(r'`(.+?)`', r'\1', text)
    text = re.sub(r'\[(.+?)\]\(.+?\)', r'\1', text)
    text = re.sub(r'\|.+\|', '', text)
    text = re.sub(r'^[-=]+$', '', text, flags=re.MULTILINE)
    return text.strip()


def truncate(text: str, max_len: int = 3000) -> str:
    """截断过长文本。"""
    text = text.strip()
    if len(text) <= max_len:
        return text
    return text[:max_len] + "..."


def scan_markdown_files() -> list[tuple[Path, str]]:
    """扫描所有markdown文件。"""
    files = []
    for md_file in RES_DIR.rglob("*.md"):
        if ".sync-conflict" in md_file.name:
            continue
        try:
            content = md_file.read_text(encoding="utf-8")
            if len(content.strip()) < 50:
                continue
            files.append((md_file, content))
        except Exception as e:
            print(f"  跳过 {md_file}: {e}")
    return files


def main():
    print("=" * 60)
    print("批量导入资源收集目录中的审计资料到知识库")
    print("=" * 60)

    reg_path = KB_DIR / "regulations" / "regulations.json"
    case_path = KB_DIR / "cases" / "cases.json"
    method_path = KB_DIR / "methods" / "methods.json"
    issue_path = KB_DIR / "issues" / "issues.json"

    regs = json.loads(reg_path.read_text(encoding="utf-8")) if reg_path.exists() else {}
    cases = json.loads(case_path.read_text(encoding="utf-8")) if case_path.exists() else {}
    methods = json.loads(method_path.read_text(encoding="utf-8")) if method_path.exists() else {}
    issues = json.loads(issue_path.read_text(encoding="utf-8")) if issue_path.exists() else {}

    existing_titles = set()
    for d in [regs, cases, methods, issues]:
        for _key, val in d.items():
            name_key = None
            for nk in ["regulation_name", "case_name", "method_name", "issue_name", "title", "name"]:
                if nk in val:
                    name_key = val[nk]
                    break
            if name_key:
                existing_titles.add(name_key)

    print(f"已有数据: 法规={len(regs)}, 案例={len(cases)}, 方法={len(methods)}, 问题={len(issues)}")
    print(f"已有标题数: {len(existing_titles)}")

    files = scan_markdown_files()
    print(f"找到markdown文件: {len(files)} 个")

    added = {"regulation": 0, "method": 0, "case": 0, "issue": 0}
    skipped = 0

    for _idx, (md_file, content) in enumerate(files):
        title = extract_title(content, md_file.name)
        if title in existing_titles:
            skipped += 1
            continue

        category = classify_file(md_file.name, content)
        cleaned = clean_markdown(content)
        truncated = truncate(cleaned, 4000)

        rel_path = str(md_file.relative_to(RES_DIR))
        now = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")

        if category == "regulation":
            reg_id = f"REG_RES_{len(regs) + 1:04d}"
            regs[reg_id] = {
                "regulation_id": reg_id,
                "regulation_name": title,
                "regulation_type": "法规文件",
                "promulgation_authority": "相关机关",
                "promulgation_date": "",
                "effective_date": "",
                "articles": [
                    {"number": "内容", "content": truncated}
                ],
                "status": "有效",
                "created_at": now,
                "tags": ["审计法规", Path(rel_path).parts[0] if len(Path(rel_path).parts) > 1 else "导入资料"],
                "source_path": rel_path,
            }
            existing_titles.add(title)
            added["regulation"] += 1

        elif category == "case":
            case_id = f"CASE_RES_{len(cases) + 1:04d}"
            cases[case_id] = {
                "case_id": case_id,
                "case_name": title,
                "case_type": "审计案例",
                "audit_target": "",
                "audit_period": "",
                "issues": [{"severity": "一般", "description": truncate(truncated, 200)}],
                "methods": ["查阅资料"],
                "regulations": [],
                "lessons": truncated[:1000],
                "tags": ["审计案例"],
                "source_path": rel_path,
                "created_at": now,
            }
            existing_titles.add(title)
            added["case"] += 1

        elif category == "method":
            method_id = f"METHOD_RES_{len(methods) + 1:04d}"
            methods[method_id] = {
                "method_id": method_id,
                "method_name": title,
                "method_type": "审计方法",
                "description": truncated[:2000],
                "applicable_scope": "各类审计项目",
                "steps": truncated[:2000],
                "tools_required": [],
                "tags": ["审计方法", "实务经验"],
                "source_path": rel_path,
                "created_at": now,
            }
            existing_titles.add(title)
            added["method"] += 1

        elif category == "issue":
            issue_id = f"ISSUE_RES_{len(issues) + 1:04d}"
            issues[issue_id] = {
                "issue_id": issue_id,
                "issue_name": title,
                "issue_category": "违规问题",
                "description": truncated[:2000],
                "severity": "一般",
                "legal_basis": "",
                "penalty_basis": "",
                "typical_scenario": truncated[:500],
                "detection_method": "",
                "tags": ["审计问题", "违规定性"],
                "source_path": rel_path,
                "created_at": now,
            }
            existing_titles.add(title)
            added["issue"] += 1

    reg_path.write_text(json.dumps(regs, ensure_ascii=False, indent=2), encoding="utf-8")
    case_path.write_text(json.dumps(cases, ensure_ascii=False, indent=2), encoding="utf-8")
    method_path.write_text(json.dumps(methods, ensure_ascii=False, indent=2), encoding="utf-8")
    issue_path.write_text(json.dumps(issues, ensure_ascii=False, indent=2), encoding="utf-8")

    print("\n导入完成:")
    print(f"  新增法规: {added['regulation']} 条")
    print(f"  新增案例: {added['case']} 条")
    print(f"  新增方法: {added['method']} 条")
    print(f"  新增问题: {added['issue']} 条")
    print(f"  跳过重复: {skipped} 个")
    print(f"\n更新后总数: 法规={len(regs)}, 案例={len(cases)}, 方法={len(methods)}, 问题={len(issues)}")
    print("\n现在运行 scripts/rebuild_knowledge.py 来重建数据库和知识图谱")


if __name__ == "__main__":
    main()
