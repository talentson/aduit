"""
AI模块基础功能验证脚本
不依赖ML模型下载
"""

import sys
import os
os.environ['TRANSFORMERS_OFFLINE'] = '1'
os.environ['HF_HUB_OFFLINE'] = '1'

import io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

sys.path.insert(0, '.')


def test_ner_engine():
    print("Testing NER Engine...")
    from app.ai.audit_ner import AuditNEREngine, EntityType

    engine = AuditNEREngine(use_ml_enhanced=False)

    text = "某公司存在套取资金问题，违反了《中华人民共和国审计法》的规定。"
    entities = engine.recognize(text)

    print(f"  Input: {text}")
    print(f"  Found {len(entities)} entities")
    for e in entities:
        print(f"    - {e.text[:30]}... ({e.entity_type.value})")

    assert len(entities) > 0
    print("  [PASS]")
    return True


def test_relation_classifier():
    print("\nTesting Relation Classifier...")
    from app.ai.relation_classifier import RelationClassifier, AuditEntity, RelationType

    classifier = RelationClassifier(use_ml_model=False)

    entities = [
        AuditEntity(text="某公司", entity_type="audit-organization", start_pos=0, end_pos=3),
        AuditEntity(text="套取资金", entity_type="audit-issue", start_pos=5, end_pos=9),
        AuditEntity(text="审计法", entity_type="audit-basis", start_pos=15, end_pos=18)
    ]
    context = "某公司套取资金，违反了审计法。"

    relations = classifier.classify_between_entities(entities, context)

    print(f"  Found {len(relations)} relations")
    for r in relations:
        print(f"    - {r.subject.text} --[{r.predicate.value}]--> {r.object.text}")

    print("  [PASS]")
    return True


def test_legal_recommender():
    print("\nTesting Legal Recommender...")
    from app.ai.legal_recommender import LegalRecommender, AuditIssue

    recommender = LegalRecommender()

    issue = AuditIssue(
        description="某公司存在套取专项资金的财务问题",
        issue_type="财务问题",
        severity="重要"
    )

    result = recommender.recommend(issue, top_k=3)

    print(f"  Issue: {issue.description}")
    print(f"  Recommended {len(result['recommended_laws'])} laws")

    print("  [PASS]")
    return True


def test_issue_summarizer():
    print("\nTesting Issue Summarizer...")
    from app.ai.issue_summarizer import IssueSummarizer

    summarizer = IssueSummarizer(use_llm=False)

    text = "审计发现某公司在2023年度存在套取专项资金的问题，涉及金额约500万元。"
    summary = summarizer.summarize(text)

    print(f"  Input: {text[:40]}...")
    print(f"  Issue Type: {summary.issue_type}")
    print(f"  Severity: {summary.severity}")

    assert summary.issue_type is not None
    print("  [PASS]")
    return True


def test_report_generator():
    print("\nTesting Report Generator...")
    from app.ai.report_generator import AuditReportGenerator

    generator = AuditReportGenerator(use_llm=False)

    workpaper = {
        "project_name": "2023年度财务审计",
        "audit_target": "某公司",
        "audit_period": "2023年1-12月",
        "findings": [{"description": "套取专项资金", "severity": "重大", "category": "财务问题"}]
    }

    report = generator.generate(workpaper, "financial")

    print(f"  Report Type: {report.report_type}")
    print(f"  Title: {report.title}")
    print(f"  Sections: {len(report.sections)}")

    assert report.report_type == "financial"
    print("  [PASS]")
    return True


def test_api_routes():
    print("\nTesting API Routes...")
    from app.api.ai.router import router as ai_router
    print(f"  AI router prefix: {ai_router.prefix}")
    print(f"  AI router routes: {len(ai_router.routes)}")
    print("  [PASS]")
    return True


def main():
    print("=" * 60)
    print("AI Modules Basic Functionality Test")
    print("=" * 60)

    try:
        test_ner_engine()
        test_relation_classifier()
        test_legal_recommender()
        test_issue_summarizer()
        test_report_generator()
        test_api_routes()

        print("\n" + "=" * 60)
        print("All tests passed!")
        print("=" * 60)
        return True
    except Exception as e:
        print(f"\nTest failed: {e}")
        import traceback
        traceback.print_exc()
        return False


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)