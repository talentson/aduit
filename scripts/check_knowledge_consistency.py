#!/usr/bin/env python3
"""
审计规则一致性检查脚本
检查审计规则之间的一致性和关联性
"""

import json
import sys
from pathlib import Path
from typing import Dict, List, Set

def load_json(file_path: Path) -> Dict:
    """加载 JSON 文件"""
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:
        print(f"❌ 文件读取错误: {file_path}")
        print(f"   错误信息: {e}")
        return None

def check_duplicate_ids(data: Dict) -> List[str]:
    """检查重复的 ID"""
    errors = []
    seen_ids = set()

    for reg in data.get('audit_regulations', []):
        reg_id = reg.get('id')
        if reg_id in seen_ids:
            errors.append(f"❌ 重复的法规 ID: {reg_id}")
        seen_ids.add(reg_id)

    for issue in data.get('audit_issues', []):
        issue_id = issue.get('id')
        if issue_id in seen_ids:
            errors.append(f"❌ 重复的问题 ID: {issue_id}")
        seen_ids.add(issue_id)

    for case in data.get('audit_cases', []):
        case_id = case.get('id')
        if case_id in seen_ids:
            errors.append(f"❌ 重复的案例 ID: {case_id}")
        seen_ids.add(case_id)

    return errors

def check_orphan_regulations(data: Dict) -> List[str]:
    """检查孤立的法规（没有被任何问题引用）"""
    warnings = []

    # 收集所有被引用的问题
    referenced_regs = set()
    for issue in data.get('audit_issues', []):
        for reg in issue.get('regulations', []):
            referenced_regs.add(reg.strip())

    # 检查每条法规是否被引用
    for reg in data.get('audit_regulations', []):
        reg_id = reg.get('id')
        reg_name = reg.get('name', '')

        # 检查是否在任何法规引用中被提及
        is_referenced = any(reg_id in ref or reg_name in ref for ref in referenced_regs)

        if not is_referenced and not any(r.get('id') == reg_id for r in data.get('audit_regulations', [])):
            # 可能是孤立的
            pass

    return warnings

def check_case_legal_basis(data: Dict) -> List[str]:
    """检查案例的法规引用是否存在于法规库"""
    errors = []

    # 构建法规 ID 和名称集合
    regulation_ids = {r['id'] for r in data.get('audit_regulations', [])}
    regulation_names = {r['name'] for r in data.get('audit_regulations', [])}

    for case in data.get('audit_cases', []):
        case_id = case.get('id')
        case_title = case.get('title')

        for legal_basis in case.get('legal_basis', []):
            legal_basis_clean = legal_basis.strip()

            # 检查是否匹配任何法规 ID
            found = False
            for reg_id in regulation_ids:
                if reg_id in legal_basis_clean or legal_basis_clean in reg_id:
                    found = True
                    break

            if not found:
                # 检查是否匹配法规名称
                for reg_name in regulation_names:
                    if reg_name in legal_basis_clean:
                        found = True
                        break

            if not found:
                errors.append(
                    f"⚠️ 案例 [{case_id}] 引用了未在法规库中找到的法规: {legal_basis_clean}"
                )

    return errors

def check_keyword_consistency(data: Dict) -> List[str]:
    """检查问题关键词的一致性"""
    warnings = []

    all_keywords = []
    for issue in data.get('audit_issues', []):
        all_keywords.extend(issue.get('keywords', []))

    # 检查重复关键词
    keyword_count = {}
    for kw in all_keywords:
        keyword_count[kw] = keyword_count.get(kw, 0) + 1

    # 找出高频相似关键词
    similar_groups = {}
    for kw1 in all_keywords:
        for kw2 in all_keywords:
            if kw1 != kw2 and (kw1 in kw2 or kw2 in kw1):
                group_key = min(kw1, kw2)
                if group_key not in similar_groups:
                    similar_groups[group_key] = set()
                similar_groups[group_key].add(kw1)
                similar_groups[group_key].add(kw2)

    for group_key, keywords in similar_groups.items():
        if len(keywords) > 1:
            warnings.append(
                f"⚠️ 可能存在重复的相似关键词: {', '.join(sorted(keywords))}"
            )

    return warnings

def check_category_consistency(data: Dict) -> List[str]:
    """检查分类一致性"""
    warnings = []

    # 问题分类
    issue_categories = {issue.get('category') for issue in data.get('audit_issues', [])}
    print(f"\n📂 发现 {len(issue_categories)} 个问题分类:")
    for cat in sorted(issue_categories):
        print(f"   - {cat}")

    # 案例分类
    case_categories = {case.get('category') for case in data.get('audit_cases', [])}
    print(f"\n📂 发现 {len(case_categories)} 个案例分类:")
    for cat in sorted(case_categories):
        print(f"   - {cat}")

    # 检查案例分类是否覆盖问题分类
    issue_cats_not_in_cases = issue_categories - case_categories
    if issue_cats_not_in_cases:
        warnings.append(
            f"⚠️ 以下问题分类没有对应案例: {', '.join(sorted(issue_cats_not_in_cases))}"
        )

    return warnings

def main():
    """主函数"""
    print("=" * 60)
    print("🔍 审计规则一致性检查")
    print("=" * 60)

    # 查找 knowledge_index.json
    possible_paths = [
        Path('app/data/knowledge_index.json'),
        Path('app/data/knowledge_index'),
        Path('data/knowledge_index.json'),
    ]

    index_path = None
    for path in possible_paths:
        if path.exists():
            if path.is_file():
                index_path = path
                break
            elif path.is_dir():
                json_files = list(path.glob('*.json'))
                if json_files:
                    index_path = json_files[0]
                    break

    if not index_path:
        print("❌ 未找到 knowledge_index.json 文件")
        sys.exit(1)

    print(f"\n📂 加载文件: {index_path}\n")

    data = load_json(index_path)
    if data is None:
        sys.exit(1)

    all_issues = []

    # 执行各项检查
    print("-" * 60)

    print("\n1️⃣ 检查重复 ID...")
    id_errors = check_duplicate_ids(data)
    if id_errors:
        all_issues.extend(id_errors)
        for err in id_errors:
            print(f"   {err}")
    else:
        print("   ✅ 没有发现重复 ID")

    print("\n2️⃣ 检查案例法规引用...")
    case_errors = check_case_legal_basis(data)
    if case_errors:
        all_issues.extend(case_errors)
        for err in case_errors:
            print(f"   {err}")
    else:
        print("   ✅ 所有案例法规引用都有效")

    print("\n3️⃣ 检查关键词一致性...")
    kw_warnings = check_keyword_consistency(data)
    if kw_warnings:
        all_issues.extend(kw_warnings)
        for warn in kw_warnings:
            print(f"   {warn}")
    else:
        print("   ✅ 关键词一致性检查通过")

    print("\n4️⃣ 检查分类一致性...")
    cat_warnings = check_category_consistency(data)
    if cat_warnings:
        all_issues.extend(cat_warnings)
        for warn in cat_warnings:
            print(f"   {warn}")
    else:
        print("   ✅ 分类一致性检查通过")

    print("\n" + "-" * 60)

    if all_issues:
        errors = [i for i in all_issues if i.startswith('❌')]
        warnings = [i for i in all_issues if i.startswith('⚠️')]

        print(f"\n📊 检查结果:")
        print(f"   错误: {len(errors)}")
        print(f"   警告: {len(warnings)}")

        if errors:
            print("\n❌ 检查未通过，存在错误")
            sys.exit(1)
        else:
            print("\n✅ 检查通过（仅有警告）")
            sys.exit(0)
    else:
        print("\n✅ 所有检查通过！")
        sys.exit(0)

if __name__ == '__main__':
    main()