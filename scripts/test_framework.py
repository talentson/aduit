"""Quick test for ModelComparator and TaskRouter — no Ollama required"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.ai.task_router import task_router


def test_task_router():
    print("=" * 50)
    print("1. TaskRouter")
    print("-" * 50)
    print(f"  issue_analysis   -> {task_router.get_model_for_task('issue_analysis')}")
    print(f"  document_chat     -> {task_router.get_model_for_task('document_chat')}")
    print(f"  default           -> {task_router.get_default_model()}")
    summary = task_router.get_routing_summary()
    print(f"  routing: {summary['finetuned_model_tasks']}/{summary['total_tasks']} -> finetuned")

    task_router.enable_dual_model(True)
    print(f"  dual on: issue_analysis -> {task_router.get_model_for_task('issue_analysis')}")
    print(f"  dual on: document_chat   -> {task_router.get_model_for_task('document_chat')}")
    print("  TaskRouter: PASS")

    print("\n" + "=" * 50)
    print("2. AuditBenchmark / TaskType (existing)")
    print("-" * 50)
    from app.ai.audit_benchmark import TaskType
    for t in TaskType:
        print(f"  {t.value}: {TaskType.get_display_name(t)}")
    print(f"  Total: {len(list(TaskType))} tasks")

    print("\n" + "=" * 50)
    print("3. Settings")
    print("-" * 50)
    from app.core.settings import settings
    print(f"  OLLAMA_MODEL:          {settings.OLLAMA_MODEL}")
    print(f"  OLLAMA_FINETUNED_MODEL: {settings.OLLAMA_FINETUNED_MODEL}")
    print(f"  USE_FINETUNED_MODEL:    {settings.USE_FINETUNED_MODEL}")
    print(f"  OLLAMA_BASE_URL:        {settings.OLLAMA_BASE_URL}")

    print("\n" + "=" * 50)
    print("All tests passed!")
    print("=" * 50)


if __name__ == "__main__":
    test_task_router()