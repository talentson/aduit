#!/usr/bin/env python3
"""
Audit Rule Format Validation Script
Validates audit_rules.json format and content
"""

import json
import sys
from pathlib import Path
from typing import Dict, List, Any

def load_json(file_path: Path) -> Any:
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:
        print(f"[ERROR] File read error: {file_path}")
        print(f"   Error: {e}")
        return None

def validate_code_audit_rule(rule: Dict, index: int) -> List[str]:
    """Validate code audit rule (has different fields than knowledge issues)"""
    errors = []

    # For code audit rules, check these fields
    required_fields = ['id', 'category', 'severity']
    optional_fields = ['keywords', 'patterns', 'regulations', 'suggestion', 'name', 'description']

    for field in required_fields:
        if field not in rule:
            errors.append(f"  Rule [{index}] missing required field: {field}")

    valid_severities = ['critical', 'high', 'medium', 'low', 'info', '重大', '重要', '一般']
    if 'severity' in rule:
        if rule['severity'].lower() not in [s.lower() for s in valid_severities]:
            errors.append(
                f"  Rule [{index}] invalid severity: {rule['severity']}"
            )

    # Validate keywords/patterns if present
    if 'keywords' in rule and not isinstance(rule['keywords'], list):
        errors.append(f"  Rule [{index}] keywords should be a list")

    if 'patterns' in rule and not isinstance(rule['patterns'], list):
        errors.append(f"  Rule [{index}] patterns should be a list")

    return errors

def validate_audit_rules(data: Any) -> tuple:
    errors = []
    warnings = []

    # Handle both array and object formats
    if isinstance(data, list):
        rules = data
        print(f"[INFO] Detected array format with {len(rules)} audit rules")
    elif isinstance(data, dict):
        rules = data.get('rules', [])
        print(f"[INFO] Detected object format with {len(rules)} audit rules")
    else:
        errors.append("Root data type should be array or object")
        return errors, warnings

    if not rules:
        errors.append("No rules found in file")
        return errors, warnings

    print(f"[INFO] Found {len(rules)} audit rules")

    seen_ids = set()
    for i, rule in enumerate(rules):
        if not isinstance(rule, dict):
            errors.append(f"  Rule [{i + 1}] should be an object")
            continue
        rule_errors = validate_code_audit_rule(rule, i + 1)
        errors.extend(rule_errors)

        rule_id = rule.get('id')
        if rule_id:
            if rule_id in seen_ids:
                errors.append(f"  Rule [{i + 1}] duplicate ID: {rule_id}")
            seen_ids.add(rule_id)

    # Try to extract metadata if available
    if isinstance(data, dict) and 'metadata' in data:
        metadata = data['metadata']
        print(f"\n[INFO] Rule metadata:")
        print(f"   Version: {metadata.get('version', 'N/A')}")
        print(f"   Last updated: {metadata.get('last_updated', 'N/A')}")
        print(f"   Total count: {metadata.get('total_count', len(rules))}")

    return errors, warnings

def main():
    print("=" * 60)
    print("AUDIT RULES FORMAT VALIDATION")
    print("=" * 60)

    possible_paths = [
        Path('app/data/audit_rules.json'),
        Path('data/audit_rules.json'),
        Path('audit_rules_full.json'),
    ]

    rules_path = None
    for path in possible_paths:
        if path.exists() and path.is_file():
            rules_path = path
            break

    if not rules_path:
        print("[ERROR] audit_rules.json not found")
        sys.exit(1)

    print(f"\n[INFO] Loading file: {rules_path}\n")

    data = load_json(rules_path)
    if data is None:
        sys.exit(1)

    print("-" * 60)
    errors, warnings = validate_audit_rules(data)
    print("-" * 60)

    if warnings:
        print("\n[WARNING]:")
        for warn in warnings:
            print(warn)

    if errors:
        print(f"\n[ERROR] Found {len(errors)} errors:")
        for error in errors:
            print(error)
        sys.exit(1)
    else:
        print("\n[SUCCESS] Audit rules validation passed!")
        sys.exit(0)

if __name__ == '__main__':
    main()