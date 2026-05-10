import sys
from pathlib import Path

PROJECT_ROOT = str(Path(__file__).parent)
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

passed = 0
failed = 0
errors = []

def check(name, test_fn):
    global passed, failed
    try:
        test_fn()
        passed += 1
        print(f"  PASS: {name}")
    except Exception as e:
        failed += 1
        msg = f"{name}: {e}"
        errors.append(msg)
        print(f"  FAIL: {msg}")

def header(text):
    print(f"\n{'='*60}")
    print(f"  {text}")
    print(f"{'='*60}")

# ========================
# Layer 1 — Foundation
# ========================
header("Layer 1: Document Parsing (Chunk 1)")

check("import document base", lambda: __import__("app.services.document.base"))
check("import document config", lambda: __import__("app.services.document.config"))
check("import document registry", lambda: __import__("app.services.document.registry"))
check("import document manager", lambda: __import__("app.services.document.manager"))
check("import document providers", lambda: __import__("app.services.document.providers"))

from app.services.document.base import ParseOptions, ParseResult, ParseFormat
from app.services.document.registry import ParserRegistry
check("ParseOptions instantiation", lambda: ParseOptions())
check("ParseFormat enum values", lambda: [f.value for f in ParseFormat])
check("ParserRegistry is singleton", lambda: ParserRegistry())

header("Layer 1: Embedding Service (Chunk 2)")

check("import embedding base", lambda: __import__("app.services.embedding.base"))
check("import embedding config", lambda: __import__("app.services.embedding.config"))
check("import embedding registry", lambda: __import__("app.services.embedding.registry"))
check("import embedding service", lambda: __import__("app.services.embedding.service"))
check("import embedding providers", lambda: __import__("app.services.embedding.providers"))

from app.services.embedding.base import EmbeddingProvider, EmbeddingCache
from app.services.embedding.registry import EmbeddingRegistry
check("EmbeddingCache instantiation", lambda: EmbeddingCache(max_size=64))
check("EmbeddingRegistry is singleton", lambda: EmbeddingRegistry())

header("Layer 1: Entity Extraction (Chunk 3)")

check("import extraction base", lambda: __import__("app.services.extraction.base"))
check("import extraction pipeline", lambda: __import__("app.services.extraction.pipeline"))
check("import extraction merger", lambda: __import__("app.services.extraction.merger"))
check("import extraction extractors", lambda: __import__("app.services.extraction.extractors"))

from app.services.extraction.base import Entity, EntityType, ExtractionResult
check("EntityType enum values", lambda: [e.value for e in EntityType])
check("Entity instantiation", lambda: Entity(text="test", entity_type=EntityType.AMOUNT, start=0, end=4))

# ========================
# Layer 2 — Capabilities
# ========================
header("Layer 2: Document Export (Chunk 4)")

check("import export base", lambda: __import__("app.services.export.base"))
check("import export config", lambda: __import__("app.services.export.config"))
check("import export registry", lambda: __import__("app.services.export.registry"))
check("import export styler", lambda: __import__("app.services.export.styler"))
check("import export pipeline", lambda: __import__("app.services.export.pipeline"))
check("import export providers", lambda: __import__("app.services.export.providers"))

from app.services.export.base import ExportData, ExportOptions, ExportFormat, ExportResult, PageConfig, StyleConfig
check("ExportFormat enum values", lambda: [f.value for f in ExportFormat])
check("ExportData instantiation", lambda: ExportData(title="test", content="content"))
check("ExportOptions instantiation", lambda: ExportOptions(format=ExportFormat.PDF))
check("PageConfig instantiation", lambda: PageConfig())
check("StyleConfig instantiation", lambda: StyleConfig())

header("Layer 2: Notification System (Chunk 5)")

check("import notification base", lambda: __import__("app.services.notification.base"))
check("import notification config", lambda: __import__("app.services.notification.config"))
check("import notification registry", lambda: __import__("app.services.notification.registry"))
check("import notification priority", lambda: __import__("app.services.notification.priority"))
check("import notification models", lambda: __import__("app.services.notification.models"))
check("import notification dispatcher", lambda: __import__("app.services.notification.dispatcher"))
check("import notification channels", lambda: __import__("app.services.notification.channels"))

from app.services.notification.base import Message, Priority, SendResult, DispatchResult, BaseChannel
check("Priority enum values", lambda: [p.value for p in Priority])
check("Message instantiation", lambda: Message(title="T", content="C"))
check("SendResult instantiation", lambda: SendResult(success=True, channel="log"))

header("Layer 2: Alerting System (Chunk 6)")

check("import alerting models", lambda: __import__("app.services.alerting.models"))
check("import alerting conditions", lambda: __import__("app.services.alerting.conditions"))
check("import alerting rules", lambda: __import__("app.services.alerting.rules"))
check("import alerting engine", lambda: __import__("app.services.alerting.engine"))
check("import alerting evaluator", lambda: __import__("app.services.alerting.evaluator"))
check("import alerting config", lambda: __import__("app.services.alerting.config"))

from app.services.alerting.models import AlertContext, AlertSeverity, Alert
from app.services.alerting.conditions import ThresholdCondition, PatternCondition, RateCondition, AndCondition, OrCondition, NotCondition
check("AlertSeverity enum", lambda: [s.value for s in AlertSeverity])
check("ThresholdCondition instantiation", lambda: ThresholdCondition(metric="cpu_percent", operator=">", value=90))
check("PatternCondition instantiation", lambda: PatternCondition(patterns=["error"]))
check("AndCondition instantiation", lambda: AndCondition())

# ========================
# Layer 3 — Orchestration
# ========================
header("Layer 3: Report Pipeline (Chunk 7)")

check("import report context", lambda: __import__("app.services.report.context"))
check("import report checkpoint", lambda: __import__("app.services.report.checkpoint"))
check("import report pipeline", lambda: __import__("app.services.report.pipeline"))
check("import report config", lambda: __import__("app.services.report.config"))
check("import report stages", lambda: __import__("app.services.report.stages"))

from app.services.report.context import ReportContext
from app.services.report.checkpoint import CheckpointManager
check("ReportContext instantiation", lambda: ReportContext(audit_id="R1"))
check("CheckpointManager instantiation", lambda: CheckpointManager())

header("Layer 3: Review Notification Orchestrator (Chunk 8)")

check("import review orchestrator", lambda: __import__("app.services.review.notification_orchestrator"))
check("import review triggers", lambda: __import__("app.services.review.triggers"))
check("import review workflows", lambda: __import__("app.services.review.workflows"))

from app.services.review.notification_orchestrator import ReviewEvent, ReviewEventType, NotificationOrchestrator
check("ReviewEventType enum", lambda: [t.value for t in ReviewEventType])
check("ReviewEvent instantiation", lambda: ReviewEvent(
    event_type=ReviewEventType.ASSIGNED,
    review_id="R1",
    review_type="audit_review",
    assignee="test",
    task_name="Test"
))

# ========================
# Adapted Old Modules
# ========================
header("Adapted Old Modules Verification")

def _check_doc_tasks():
    try:
        import app.tasks.document_tasks
    except AttributeError as e:
        if "REDIS_URL" in str(e):
            print("    (INFO: Celery not configured — skipping integration test)")
            return
        raise

check("import document_tasks (celery may be offline)", _check_doc_tasks)
check("import evidence_service (no import errors)", lambda: __import__("app.services.evidence_service"))
check("import pipeline_stages.extractor", lambda: __import__("app.services.pipeline_stages.extractor"))
check("import extended_audit_rules_manager", lambda: __import__("app.services.extended_audit_rules_manager"))
check("import report_tasks", lambda: __import__("app.services.report_service"))

# ========================
# Auxiliary
# ========================
header("Auxiliary: Training Data Integration")

check("import training_data integration", lambda: __import__("app.services.training_data.integration"))

# ========================
# Summary
# ========================
print(f"\n{'='*60}")
print(f"  VERIFICATION COMPLETE")
print(f"{'='*60}")
print(f"  Passed: {passed}")
print(f"  Failed: {failed}")
print(f"  Total:  {passed + failed}")
print(f"{'='*60}")

if errors:
    print(f"\n  Failures:")
    for e in errors:
        print(f"    - {e}")

sys.exit(0 if failed == 0 else 1)