#!/usr/bin/env python3
"""
验证审计规则数据库优化效果
"""

import json
import sys
import time

sys.path.insert(0, ".")
from app.services.optimized_audit_rules_db import optimized_audit_rules_database as db


def test_basic_operations():
    """测试基本操作"""
    print("=" * 60)
    print("测试1: 基本操作")
    print("=" * 60)

    print(f"规则总数: {len(db.rules)}")
    print(f"分类数: {len(db.get_all_categories())}")
    print(f"关键词数: {len(db.keyword_index)}")
    print()

    categories = db.get_all_categories()
    print(f"所有分类: {categories}")
    print()
    return True


def test_rule_matching():
    """测试规则匹配"""
    print("=" * 60)
    print("测试2: 规则匹配")
    print("=" * 60)

    test_texts = [
        "某单位虚列支出套取资金30万元，用于发放职工福利。",
        "该项目未进行招标，直接委托给关联公司实施。",
        "发现违规举债行为，涉及政府性债务风险。",
        "截留财政收入200万元，私设小金库。",
        "骗取社保基金的行为应依法追究。",
    ]

    for text in test_texts:
        print(f"\n文本: {text[:50]}...")
        results = db.match_rules(text, top_k=3)
        print(f"匹配结果数: {len(results)}")
        for r in results[:3]:
            print(f"  - [{r.rule.severity}] {r.rule.name} (分数: {r.match_score:.2f})")
            print(f"    关键词: {r.matched_keywords}")
    return True


def test_cache_performance():
    """测试缓存性能"""
    print("\n" + "=" * 60)
    print("测试3: 缓存性能")
    print("=" * 60)

    test_text = "某单位虚列支出套取资金30万元，用于发放职工福利。"

    print("第一次匹配 (缓存未命中):")
    start = time.time()
    results1 = db.match_rules(test_text, use_cache=False)
    time1 = (time.time() - start) * 1000
    print(f"  耗时: {time1:.2f}ms, 结果数: {len(results1)}")

    print("第二次匹配 (缓存命中):")
    start = time.time()
    results2 = db.match_rules(test_text, use_cache=True)
    time2 = (time.time() - start) * 1000
    print(f"  耗时: {time2:.2f}ms, 结果数: {len(results2)}")

    if time2 < time1:
        print(f"  缓存加速: {time1/time2:.2f}x")
    return True


def test_stats():
    """测试统计信息"""
    print("\n" + "=" * 60)
    print("测试4: 统计信息")
    print("=" * 60)

    stats = db.get_stats()
    print(f"规则总数: {stats['total_rules']}")
    print(f"活跃规则: {stats['active_rules']}")
    print(f"分类数: {stats['categories']}")
    print(f"缓存大小: {stats['cache_size']}")
    print(f"版本: {stats['version']}")

    print("\n严重程度分布:")
    for sev, count in stats['severity_distribution'].items():
        print(f"  {sev}: {count}")

    print("\n分类分布:")
    for cat, count in stats['category_distribution'].items():
        print(f"  {cat}: {count}")
    return True


def test_conflict_detection():
    """测试冲突检测"""
    print("\n" + "=" * 60)
    print("测试5: 规则冲突检测")
    print("=" * 60)

    conflicts = db.detect_conflicts()
    print(f"发现冲突数: {len(conflicts)}")
    for c in conflicts[:5]:
        print(f"  {c[0]} <-> {c[1]}: {c[2]}")
    return True


def test_search():
    """测试搜索功能"""
    print("\n" + "=" * 60)
    print("测试6: 搜索功能")
    print("=" * 60)

    results = db.search_rules(keyword="招标", limit=5)
    print(f"关键词'招标'搜索结果: {len(results)}")
    for r in results:
        print(f"  - [{r.severity}] {r.name}")

    results = db.search_rules(category="budget_execution", limit=5)
    print(f"\n预算执行分类结果: {len(results)}")
    for r in results:
        print(f"  - [{r.severity}] {r.name}")
    return True


def main():
    """主函数"""
    print("\n" + "=" * 60)
    print("审计规则数据库优化验证")
    print("=" * 60 + "\n")

    all_passed = True

    try:
        all_passed &= test_basic_operations()
    except Exception as e:
        print(f"测试1失败: {e}")
        all_passed = False

    try:
        all_passed &= test_rule_matching()
    except Exception as e:
        print(f"测试2失败: {e}")
        all_passed = False

    try:
        all_passed &= test_cache_performance()
    except Exception as e:
        print(f"测试3失败: {e}")
        all_passed = False

    try:
        all_passed &= test_stats()
    except Exception as e:
        print(f"测试4失败: {e}")
        all_passed = False

    try:
        all_passed &= test_conflict_detection()
    except Exception as e:
        print(f"测试5失败: {e}")
        all_passed = False

    try:
        all_passed &= test_search()
    except Exception as e:
        print(f"测试6失败: {e}")
        all_passed = False

    print("\n" + "=" * 60)
    if all_passed:
        print("所有测试通过!")
    else:
        print("部分测试失败!")
    print("=" * 60)

    return all_passed


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
