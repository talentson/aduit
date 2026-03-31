#!/usr/bin/env python3
"""
Knowledge Index Validation Script
Validates knowledge_index.json format and content completeness
"""

import json
import sys
from pathlib import Path
from typing import Dict, List, Any

def load_json(file_path: Path) -> Dict:
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except json.JSONDecodeError as e:
        print(f"[ERROR] JSON parse error: {file_path}")
        print(f"   Error: {e}")
        return None
    except Exception as e:
        print(f"[ERROR] File read error: {file_path}")
        print(f"   Error: {e}")
        return None

def validate_regulation(reg: Dict, index: int) -> List[str]:
    errors = []
    required_fields = ['id', 'name', 'version', 'category', 'content', 'key_points', 'related_issues']

    for field in required_fields:
        if field not in reg:
            errors.append(f"  Regulation [{index}] missing required field: {field}")

    if 'id' in reg and not reg['id'].startswith('R'):
        errors.append(f"  Regulation [{index}] ID should start with 'R', current: {reg['id']}")

    if 'content' in reg and len(reg['content']) < 10:
        errors.append(f"  Regulation [{index}] content too short (< 10 chars)")

    return errors

def validate_issue(issue: Dict, index: int) -> List[str]:
    errors = []
    required_fields = ['id', 'category', 'severity', 'keywords', 'description', 'regulations', 'handling', 'suggestion']

    for field in required_fields:
        if field not in issue:
            errors.append(f"  Issue [{index}] missing required field: {field}")

    if 'id' in issue and not issue['id'].startswith('I'):
        errors.append(f"  Issue [{index}] ID should start with 'I', current: {issue['id']}")

    valid_severities = ['重大', '重要', '一般']
    if 'severity' in issue and issue['severity'] not in valid_severities:
        errors.append(f"  Issue [{index}] severity should be one of {valid_severities}, current: {issue['severity']}")

    if 'keywords' in issue and not isinstance(issue['keywords'], list):
        errors.append(f"  Issue [{index}] keywords should be a list")

    return errors

def validate_case(case: Dict, index: int) -> List[str]:
    errors = []
    required_fields = ['id', 'title', 'category', 'case_type', 'summary', 'key_facts', 'legal_basis', 'handling_result', 'lessons']

    for field in required_fields:
        if field not in case:
            errors.append(f"  Case [{index}] missing required field: {field}")

    if 'id' in case and not case['id'].startswith('C'):
        errors.append(f"  Case [{index}] ID should start with 'C', current: {case['id']}")

    if 'summary' in case and len(case['summary']) < 20:
        errors.append(f"  Case [{index}] summary too short (< 20 chars)")

    return errors

def validate_knowledge_index(data: Dict) -> tuple:
    all_errors = []

    print("[INFO] Validating audit regulations...")
    regulations = data.get('audit_regulations', [])
    for i, reg in enumerate(regulations):
        errors = validate_regulation(reg, i + 1)
        all_errors.extend(errors)

    print(f"   Total regulations: {len(regulations)}")
    if not all_errors or not regulations:
        print("   [OK] Regulation validation passed")

    print("\n[INFO] Validating audit issues...")
    issues = data.get('audit_issues', [])
    for i, issue in enumerate(issues):
        errors = validate_issue(issue, i + 1)
        all_errors.extend(errors)

    print(f"   Total issues: {len(issues)}")
    if not all_errors or not issues:
        print("   [OK] Issue validation passed")

    print("\n[INFO] Validating audit cases...")
    cases = data.get('audit_cases', [])
    for i, case in enumerate(cases):
        errors = validate_case(case, i + 1)
        all_errors.extend(errors)

    print(f"   Total cases: {len(cases)}")
    if not all_errors or not cases:
        print("   [OK] Case validation passed")

    print("\n[INFO] Validating industry knowledge...")
    industry_knowledge = data.get('industry_knowledge', {})
    if not industry_knowledge:
        all_errors.append("  Industry knowledge is empty")
    else:
        print(f"   Total industries: {len(industry_knowledge)}")
        print("   [OK] Industry knowledge validation passed")

    return len(all_errors) == 0, all_errors

def main():
    print("=" * 60)
    print("KNOWLEDGE INDEX VALIDATION")
    print("=" * 60)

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
        print("[ERROR] knowledge_index.json not found")
        for path in possible_paths:
            print(f"   - {path}")
        sys.exit(1)

    print(f"\n[INFO] Loading file: {index_path}\n")

    data = load_json(index_path)
    if data is None:
        sys.exit(1)

    print("-" * 60)
    is_valid, errors = validate_knowledge_index(data)
    print("-" * 60)

    if is_valid:
        print("\n[SUCCESS] Knowledge index validation passed!")
        sys.exit(0)
    else:
        print(f"\n[ERROR] Found {len(errors)} errors:\n")
        for error in errors:
            print(error)
        sys.exit(1)

if __name__ == '__main__':
    main()