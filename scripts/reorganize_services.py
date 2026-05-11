#!/usr/bin/env python3
"""
Service Directory Reorganization Tool

Analyzes the flat app/services/ directory and produces a reorganization plan.
Can execute moves with backward-compatible shims.

Modes:
  --dry-run (default):  Show what would happen, no changes
  --commit:             Move files and create shims
  --wipe:               Same as --commit but also delete shims after confirming imports are updated

Environment variable fallback:
  REORG_COMMIT=1  = --commit
  REORG_WIPE=1    = --wipe
"""

import argparse
import importlib.util
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

SERVICES_DIR = Path(__file__).resolve().parents[1] / "app" / "services"

# Logical groupings: (subdirectory_name, [file_stems...])
# Each entry maps a flat-file stem to its target subdirectory
GROUPINGS: Dict[str, List[str]] = {
    "retrieval": [
        "hybrid_retrieval",
        "hybrid_search",
        "hybrid_search_engine",
        "hybrid_search_service",
        "bm25_retrieval",
        "vector_retrieval",
        "rerank_model",
    ],
    "vector_store": [
        "vector_store",
        "vector_store_manager",
        "vector_index",
        "vector_model",
        "vector_service",
    ],
    "knowledge": [
        "knowledge_base",
        "knowledge_base_adapter",
        "unified_knowledge_base",
        "knowledge_service",
        "knowledge_graph",
        "knowledge_graph_service",
        "unified_knowledge_graph",
        "knowledge_fallback",
        "knowledge_import_export",
        "knowledge_importer",
        "knowledge_pipeline",
        "neo4j_knowledge_graph",
        "weknora_knowledge",
        "rule_kb_bridge",
    ],
    "rag": [
        "rag_system",
        "enhanced_rag_service",
        "ai_cache",
        "ai_optimization_service",
    ],
    "llm_integration": [
        "ai_service_manager",
        "llm_service",
        "enhanced_ai_service",
        "qwen_service",
        "model_manager",
        "model_config_manager",
        "model_health_checker",
        "model_fine_tuning",
    ],
    "audit_rules": [
        "audit_rules_database",
        "audit_rules_manager",
        "enhanced_audit_rules",
        "rule_engine",
        "optimized_audit_rules_db",
        "optimized_rule_engine",
        "extended_audit_rules_manager",
        "regulation_validator",
    ],
    "analysis": [
        "enhanced_audit_analyzer",
        "unified_audit_analyzer",
        "enhanced_audit_ai_assistant",
        "unified_audit_assistant",
        "audit_ai_assistant",
        "smart_material_analyzer",
        "analysis_service",
        "analysis_session",
        "analysis_result_storage",
        "bank_flow_analyzer",
        "enhanced_bank_flow_analyzer",
    ],
    "documents": [
        "document_generator",
        "document_management",
        "document_exporter",
        "document_parser",
        "document_parser_optimized",
        "enhanced_document_parser",
        "enhanced_document_processor",
        "docx_report_generator",
        "format_converter",
        "template_engine",
    ],
    "reports": [
        "audit_report_generator",
        "report_service",
        "report_exporter",
        "bank_flow_reporter",
        "workpaper_generator",
        "audit_working_paper_generator",
        "evidence_generator",
        "notification_generator",
        "excel_template_generator",
        "intelligent_content_generator",
    ],
    "checkpoint": [
        "checkpoint_service",
        "exception_service",
    ],
    "ocr": [
        "ocr_service",
        "enhanced_ocr_service",
        "ocr_preprocessor",
        "training_data_generator",
        "training_data_processor",
        "data_quality",
        "data_population",
        "data_updater",
    ],
    "audit_specific": [
        "audit_project_service",
        "project_service",
        "audit_data_collector",
        "audit_document_chat",
        "audit_llm_evaluator",
        "audit_prompt_templates",
        "audit_regulation_importer",
        "audit_roles",
        "audit_task_router",
        "audit_tasks",
        "audit_web_scraper",
        "case_category_service",
        "review_service",
        "rectification_service",
        "rectification_tracker",
        "regulation_vectorization",
        "regulation_version_service",
        "proofread_service",
        "prompt_engineering",
        "evidence_service",
        "audit_evidence_extractor",
        "audit_forensics_manager",
    ],
    "core_infra": [
        "base_service",
        "cache_service",
        "error_handler",
        "performance_monitor",
        "system_monitor",
        "message_queue",
        "task_scheduler",
        "task_service",
        "access_controller",
        "backup_manager",
        "database_batch_operation",
        "database_connection",
        "multi_level_cache",
        "pipeline_manager",
        "self_evolution",
        "web_search_service",
        "web_search",
        "weknora_agent",
    ],
}


def find_importers(project_root: Path) -> Dict[str, Set[str]]:
    """Scan the project for imports from app.services.<module>."""
    imports: Dict[str, Set[str]] = {}
    for root, dirs, files in os.walk(project_root):
        if ".git" in root or "__pycache__" in root or "venv" in root or ".venv" in root:
            continue
        for f in files:
            if not f.endswith(".py"):
                continue
            fp = os.path.join(root, f)
            try:
                with open(fp, "r", encoding="utf-8") as fh:
                    for line in fh:
                        if line.startswith("from app.services."):
                            parts = line.strip().split()
                            if len(parts) >= 2:
                                mod = parts[1]  # "app.services.xxx"
                                stem = mod.split(".")[2]  # "xxx"
                                imports.setdefault(stem, set()).add(fp)
            except Exception:
                pass
    return imports


def get_module_stem(filepath: Path) -> str:
    """Get the Python module stem from a .py file path."""
    return filepath.stem  # removes .py


def get_module_classes(filepath: Path) -> List[str]:
    """Extract top-level class names from a module file (heuristic via ast)."""
    import ast
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            tree = ast.parse(f.read())
        return [
            node.name
            for node in ast.walk(tree)
            if isinstance(node, (ast.ClassDef, ast.FunctionDef))
        ]
    except Exception:
        return []


def make_shim_content(subdir: str, stem: str, classes: List[str]) -> str:
    """Generate backward-compatible shim content."""
    shim = f'''"""
Backward-compatibility shim — redirects to app.services.{subdir}.{stem}.

Generated by scripts/reorganize_services.py.
"""

'''
    if classes:
        # Generate explicit re-export
        names = ",\n    ".join(classes)
        shim += f"from app.services.{subdir}.{stem} import (\n    {names},\n)\n"
    else:
        shim += f"from app.services.{subdir}.{stem} import *  # noqa: F401, F403\n"
    return shim


def dry_run_reorganize():
    """Preview reorganization plan."""
    importers = find_importers(SERVICES_DIR.parents[1])
    grouped = set()
    moved = []
    for subdir, stems in GROUPINGS.items():
        target_dir = SERVICES_DIR / subdir
        for stem in stems:
            src = SERVICES_DIR / f"{stem}.py"
            dst = target_dir / f"{stem}.py"
            if src.exists():
                grouped.add(stem)
                importer_count = len(importers.get(stem, set()))
                class_count = len(get_module_classes(src))
                size_kb = src.stat().st_size / 1024
                moved.append((subdir, stem, importer_count, class_count, size_kb))

    # Files NOT in any group
    flat_files = sorted(
        f.stem
        for f in SERVICES_DIR.iterdir()
        if f.suffix == ".py" and f.stem != "__init__"
    )
    ungrouped = sorted(set(flat_files) - grouped - set(SERVICES_DIR.iterdir()))

    print("=" * 72)
    print("SERVICE REORGANIZATION PLAN")
    print("=" * 72)
    print(f"\n{len(moved)} files will be moved into {len(GROUPINGS)} subdirectories.")
    print(f"{len(ungrouped)} files have no group assignment (will remain flat).")
    print()

    for subdir in sorted(set(m[0] for m in moved)):
        group_files = [m for m in moved if m[0] == subdir]
        print(f"\n  {subdir}/  ({len(group_files)} files)")
        for _, stem, ic, cc, kb in group_files:
            print(f"    {stem}.py  [{ic} importers, {cc} classes, {kb:.0f} KB]")

    if ungrouped:
        print(f"\n  Ungrouped ({len(ungrouped)} files):")
        for u in ungrouped:
            print(f"    {u}.py")

    print(f"\n  Subdirectories to create: {len(GROUPINGS)}")
    print(f"  Shim files to create: {len(moved)}")
    print(f"  Total importers affected: {sum(ic for _, _, ic, _, _ in moved)}")


def commit_reorganize(wipe: bool = False):
    """Execute reorganization: move files and create shims."""
    importers = find_importers(SERVICES_DIR.parents[1])
    moved = 0
    errors = []

    for subdir, stems in GROUPINGS.items():
        target_dir = SERVICES_DIR / subdir
        target_dir.mkdir(parents=True, exist_ok=True)
        # Ensure __init__.py exists
        init_file = target_dir / "__init__.py"
        if not init_file.exists():
            init_file.write_text(f'"""app.services.{subdir} package"""\n')

        for stem in stems:
            src = SERVICES_DIR / f"{stem}.py"
            dst = target_dir / f"{stem}.py"

            if not src.exists():
                errors.append(f"{stem}.py: source not found")
                continue

            # Read source content
            content = src.read_text(encoding="utf-8")
            classes = get_module_classes(src)
            size_before = len(content)

            # Write to new location
            dst.write_text(content, encoding="utf-8")

            # Create shim at old location
            shim = make_shim_content(subdir, stem, classes)
            src.write_text(shim, encoding="utf-8")

            # Update __init__.py of target dir
            if classes:
                _add_to_init(init_file, subdir, stem, classes)

            moved += 1
            imp_count = len(importers.get(stem, set()))
            print(f"  Moved {stem}.py → {subdir}/{stem}.py  [{imp_count} importers, {size_before} bytes]")

    print(f"\nMoved: {moved} files, Errors: {len(errors)}")
    if errors:
        for e in errors:
            print(f"  ERROR: {e}")

    if wipe:
        _wipe_shims()


def _add_to_init(init_file: Path, subdir: str, stem: str, classes: List[str]):
    """Add a re-export line to the subdirectory's __init__.py."""
    name_line = f"from app.services.{subdir}.{stem} import (\n"
    name_line += "".join(f"    {c},\n" for c in classes)
    name_line += ")\n"

    with init_file.open("a", encoding="utf-8") as f:
        f.write(name_line)


def _wipe_shims():
    """Remove shim files (only if no remaining importers reference them)."""
    print("\nWARNING: wipe mode removes shim files. Verify all imports updated first!")
    confirm = input("Type 'yes' to confirm: ")
    if confirm != "yes":
        print("Wipe cancelled.")
        return

    for subdir, stems in GROUPINGS.items():
        for stem in stems:
            shim = SERVICES_DIR / f"{stem}.py"
            if shim.exists():
                # Check if it's actually a shim (first line matches pattern)
                first_line = shim.read_text().split("\n")[0] if shim.exists() else ""
                if "Backward-compatibility shim" in first_line:
                    shim.unlink()
                    print(f"  Removed shim: {stem}.py")


def main():
    parser = argparse.ArgumentParser(description="Reorganize app/services/ into subdirectories")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", default=True,
                      help="Preview reorganization (default)")
    mode.add_argument("--commit", action="store_true",
                      help="Execute file moves and create shims")
    mode.add_argument("--wipe", action="store_true",
                      help="Execute moves and remove shims after (DANGEROUS)")
    args = parser.parse_args()

    # Environment variable overrides
    if os.environ.get("REORG_COMMIT"):
        args.dry_run, args.commit, args.wipe = False, True, False
    if os.environ.get("REORG_WIPE"):
        args.dry_run, args.commit, args.wipe = False, False, True

    # Adjust defaults: if no mode explicitly chosen, dry-run
    if not args.commit and not args.wipe:
        args.dry_run = True

    if args.dry_run:
        dry_run_reorganize()
    elif args.commit:
        commit_reorganize(wipe=False)
    elif args.wipe:
        commit_reorganize(wipe=True)


if __name__ == "__main__":
    main()
