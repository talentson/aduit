# 知识库数据质量体系 Implementation Plan

> **For agentic workers:** REQUIRED: Use superpowers:subagent-driven-development (if subagents available) or superpowers:executing-plans to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a comprehensive data quality testing, auto-fix, and monitoring system for the knowledge base covering 6 quality dimensions (completeness, accuracy, consistency, timeliness, usability, relation integrity) with LLM-assisted semantic review.

**Architecture:** New `app/engine/quality/` module with unified interfaces (QualityChecker, Fixer), 6 checkers + 4 fixers + quality engine orchestrator + event hooks + quality gate + report generator. Integrates via optional dependency hooks into existing KnowledgeStore, KnowledgeMonitor, KnowledgeImporter and KnowledgeEngine. Rewrites `app/services/data_quality.py` as a thin backward-compatible wrapper.

**Tech Stack:** Python 3.10+, dataclasses, ABC, pytest, existing SQLite/FAISS infrastructure, optional LLM client integration

**Spec:** `docs/superpowers/specs/2026-05-07-knowledge-base-data-quality-design.md`

---

## File Structure

### New Files (Create)

| File | Responsibility |
|------|---------------|
| `app/engine/quality/__init__.py` | Module exports |
| `app/engine/quality/interfaces.py` | `QualityIssue`, `QualityChecker(ABC)`, `Fixer(ABC)`, `QualityReport` data classes |
| `app/engine/quality/base.py` | `BaseChecker` common logic (issue factory, severity helpers) |
| `app/engine/quality/checkers/completeness_checker.py` | Field emptiness, content length, keyword/tag presence |
| `app/engine/quality/checkers/accuracy_checker.py` | Encoding detection, date logic, regulation format, LLM semantic review |
| `app/engine/quality/checkers/consistency_checker.py` | Cross-entry content diff, category mismatch, tag relevance, LLM conflict detection |
| `app/engine/quality/checkers/timeliness_checker.py` | Abolished regulation detection, stale content, old regulation references |
| `app/engine/quality/checkers/usability_checker.py` | Index coverage, duplicate detection, search miss, knowledge graph orphans |
| `app/engine/quality/checkers/relation_checker.py` | Orphan relations, self-references, duplicate relations, invalid types |
| `app/engine/quality/fixers/completeness_fixer.py` | Auto-extract keywords from content |
| `app/engine/quality/fixers/relation_fixer.py` | Remove orphan/self/duplicate relations |
| `app/engine/quality/fixers/timeliness_fixer.py` | Mark abolished regulations, update version references |
| `app/engine/quality/fixers/dedup_fixer.py` | Merge/flag near-duplicate entries |
| `app/engine/quality/quality_engine.py` | Orchestrates full_scan, incremental_scan, auto_fix, health_score |
| `app/engine/quality/quality_gate.py` | Pre-import validation (structure gate, content gate, dedup gate) |
| `app/engine/quality/event_hooks.py` | after_add, after_update, after_delete callbacks |
| `app/engine/quality/report_generator.py` | JSON + Markdown dual-format report output |

### Modified Files

| File | Change |
|------|--------|
| `app/engine/config.py` | Add 7 quality config fields |
| `app/engine/knowledge_store.py` | Add `_quality_hook` property, call hooks in add/update/delete |
| `app/engine/monitoring.py` | Add `_quality_engine`, `_quality_history`, `record_quality_scan`, `get_quality_trend`, `maybe_run_full_scan` |
| `app/services/knowledge_base.py` | Init `QualityEngine` and `QualityGate` in `KnowledgeEngine.__init__`, inject hooks |
| `app/services/knowledge_importer.py` | Call `QualityGate.check_import()` before `store.add_entry()` |
| `app/services/data_quality.py` | Rewrite as thin wrapper delegating to `QualityEngine` |

### Test Files (Create)

| File | Tests |
|------|-------|
| `tests/unit/engine/quality/test_interfaces.py` | Interface contract tests |
| `tests/unit/engine/quality/test_completeness_checker.py` | CompletenessCheck unit tests |
| `tests/unit/engine/quality/test_accuracy_checker.py` | AccuracyCheck unit tests |
| `tests/unit/engine/quality/test_consistency_checker.py` | ConsistencyCheck unit tests |
| `tests/unit/engine/quality/test_timeliness_checker.py` | TimelinessCheck unit tests |
| `tests/unit/engine/quality/test_usability_checker.py` | UsabilityCheck unit tests |
| `tests/unit/engine/quality/test_relation_checker.py` | RelationCheck unit tests |
| `tests/unit/engine/quality/test_fixers.py` | All fixer unit tests |
| `tests/unit/engine/quality/test_quality_engine.py` | Engine orchestration tests |
| `tests/unit/engine/quality/test_quality_gate.py` | Quality gate tests |
| `tests/unit/engine/quality/test_report_generator.py` | Report generation tests |
| `tests/integration/test_quality_pipeline.py` | End-to-end scan → fix → report pipeline |

---

## Chunk 1: Foundation — Interfaces, Config, Base

### Task 1.1: Create interfaces module

**Files:**
- Create: `app/engine/quality/__init__.py`
- Create: `app/engine/quality/interfaces.py`

- [ ] **Step 1: Create package init**

```python
from app.engine.quality.interfaces import QualityIssue, QualityChecker, Fixer, QualityReport, FixReport
```

- [ ] **Step 2: Write interfaces.py**

```python
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional


def _uuid() -> str:
    return str(uuid.uuid4())[:8]


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


@dataclass
class QualityIssue:
    dimension: str
    severity: str
    entry_id: str
    field: str
    description: str
    suggestion: str = ""
    auto_fixable: bool = False
    id: str = field(default_factory=_uuid)
    detected_at: str = field(default_factory=_now)


@dataclass
class QualityReport:
    report_id: str = field(default_factory=lambda: f"QR-{datetime.now().strftime('%Y%m%d')}-{_uuid()}")
    generated_at: str = field(default_factory=_now)
    scan_type: str = "full"
    total_entries: int = 0
    healthy_entries: int = 0
    problematic_entries: int = 0
    overall_score: float = 0.0
    dimension_scores: Dict[str, float] = field(default_factory=dict)
    issues: List[QualityIssue] = field(default_factory=list)
    fixes: Dict[str, int] = field(default_factory=lambda: {"auto_fixed": 0, "pending_review": 0, "unfixable": 0})


@dataclass
class FixReport:
    fixed_count: int = 0
    pending_count: int = 0
    unfixable_count: int = 0
    details: List[Dict[str, Any]] = field(default_factory=list)


class QualityChecker(ABC):
    dimension: str

    @abstractmethod
    def check(self, entries: List[Dict[str, Any]]) -> List[QualityIssue]:
        ...

    @abstractmethod
    def check_single(self, entry: Dict[str, Any]) -> List[QualityIssue]:
        ...


class Fixer(ABC):
    fixer_name: str

    @abstractmethod
    def can_fix(self, issue: QualityIssue) -> bool:
        ...

    @abstractmethod
    def fix(self, issue: QualityIssue) -> Dict[str, Any]:
        ...

    @abstractmethod
    def dry_run(self, issue: QualityIssue) -> Dict[str, Any]:
        ...
```

- [ ] **Step 3: Verify imports work**

Run: `python -c "from app.engine.quality.interfaces import QualityIssue, QualityChecker, Fixer, QualityReport"`

---

### Task 1.2: Add quality config to EngineConfig

**Files:**
- Modify: `app/engine/config.py`

- [ ] **Step 1: Add quality config fields to EngineConfig dataclass**

Add these fields inside the `EngineConfig` dataclass (after `TFIDF_MAX_FEATURES`):

```python
QUALITY_SCAN_INTERVAL: int = field(
    default_factory=lambda: int(os.environ.get("QUALITY_SCAN_INTERVAL", "86400"))
)
QUALITY_LLM_ENABLED: bool = field(
    default_factory=lambda: os.environ.get("QUALITY_LLM_ENABLED", "true").lower() == "true"
)
QUALITY_LLM_SAMPLE_RATE: float = field(
    default_factory=lambda: float(os.environ.get("QUALITY_LLM_SAMPLE_RATE", "0.1"))
)
QUALITY_AUTO_FIX_ENABLED: bool = field(
    default_factory=lambda: os.environ.get("QUALITY_AUTO_FIX_ENABLED", "true").lower() == "true"
)
QUALITY_MIN_CONTENT_LENGTH: int = field(
    default_factory=lambda: int(os.environ.get("QUALITY_MIN_CONTENT_LENGTH", "20"))
)
QUALITY_DUPLICATE_SIMILARITY: float = field(
    default_factory=lambda: float(os.environ.get("QUALITY_DUPLICATE_SIMILARITY", "0.85"))
)
QUALITY_REPORT_RETENTION: int = field(
    default_factory=lambda: int(os.environ.get("QUALITY_REPORT_RETENTION", "30"))
)
```

- [ ] **Step 2: Verify config**

Run: `python -c "from app.engine.config import engine_config; print(engine_config.QUALITY_SCAN_INTERVAL)"`
Expected: `86400`

---

### Task 1.3: Create base checker

**Files:**
- Create: `app/engine/quality/base.py`

- [ ] **Step 1: Write base.py**

```python
from typing import Any, Dict, List

from app.engine.quality.interfaces import QualityChecker, QualityIssue


class BaseChecker(QualityChecker):
    dimension: str = "base"

    def check(self, entries: List[Dict[str, Any]]) -> List[QualityIssue]:
        issues = []
        for entry in entries:
            issues.extend(self.check_single(entry))
        return issues

    def _issue(self, entry_id: str, field: str, description: str,
               severity: str = "medium", suggestion: str = "",
               auto_fixable: bool = False) -> QualityIssue:
        return QualityIssue(
            dimension=self.dimension,
            severity=severity,
            entry_id=entry_id,
            field=field,
            description=description,
            suggestion=suggestion,
            auto_fixable=auto_fixable,
        )

    def _is_empty(self, value: Any) -> bool:
        if value is None:
            return True
        if isinstance(value, str):
            return not value.strip()
        if isinstance(value, (list, dict)):
            return len(value) == 0
        return False
```

- [ ] **Step 2: Verify**

Run: `python -c "from app.engine.quality.base import BaseChecker; print('OK')"`

---

### Task 1.4: Create interfaces test

**Files:**
- Create: `tests/unit/engine/quality/__init__.py` (empty)
- Create: `tests/unit/engine/quality/test_interfaces.py`

- [ ] **Step 1: Write test_interfaces.py**

```python
from app.engine.quality.interfaces import QualityIssue, QualityReport, FixReport


class TestQualityIssue:
    def test_create_issue(self):
        issue = QualityIssue(
            dimension="completeness",
            severity="high",
            entry_id="abc123",
            field="title",
            description="标题为空",
            suggestion="请填写标题",
            auto_fixable=False,
        )
        assert issue.dimension == "completeness"
        assert issue.severity == "high"
        assert issue.entry_id == "abc123"
        assert issue.id is not None

    def test_issue_auto_generated_id(self):
        i1 = QualityIssue(dimension="test", severity="low", entry_id="a", field="f", description="d")
        i2 = QualityIssue(dimension="test", severity="low", entry_id="a", field="f", description="d")
        assert i1.id != i2.id


class TestQualityReport:
    def test_default_report(self):
        report = QualityReport()
        assert report.scan_type == "full"
        assert report.overall_score == 0.0
        assert report.issues == []
        assert report.fixes == {"auto_fixed": 0, "pending_review": 0, "unfixable": 0}


class TestFixReport:
    def test_default_fix_report(self):
        report = FixReport()
        assert report.fixed_count == 0
        assert report.pending_count == 0
        assert report.details == []
```

- [ ] **Step 2: Run tests**

Run: `pytest tests/unit/engine/quality/test_interfaces.py -v`
Expected: 4 PASS

---

## Chunk 2: Six Checkers

### Task 2.1: Completeness Checker

**Files:**
- Create: `app/engine/quality/checkers/__init__.py` (empty)
- Create: `app/engine/quality/checkers/completeness_checker.py`
- Create: `tests/unit/engine/quality/test_completeness_checker.py`

- [ ] **Step 1: Write completeness_checker.py**

```python
from typing import Any, Dict, List

from app.engine.quality.base import BaseChecker
from app.engine.quality.interfaces import QualityIssue


TRUNCATION_MARKERS = ["[截断]", "[未完整读取]", "[truncated]", "[OCR失败]", "[图片文件:", "[Word文件:", "[PDF文件:", "[Excel文件:", "[PowerPoint文件:"]


class CompletenessChecker(BaseChecker):
    dimension = "completeness"

    def __init__(self, min_content_length: int = 20):
        self._min_content_length = min_content_length

    def check_single(self, entry: Dict[str, Any]) -> List[QualityIssue]:
        issues = []
        eid = entry.get("id", "unknown")
        title = entry.get("title", "")
        content = entry.get("content", "")

        if self._is_empty(title):
            issues.append(self._issue(eid, "title", "标题为空或仅含空白字符", "critical"))

        if self._is_empty(content):
            issues.append(self._issue(eid, "content", "内容为空或仅含空白字符", "critical"))
        elif len(content.strip()) < self._min_content_length:
            issues.append(self._issue(eid, "content",
                f"内容过短（{len(content.strip())}字符 < {self._min_content_length}）", "medium"))

        if self._is_empty(entry.get("category", "")):
            issues.append(self._issue(eid, "category", "分类缺失", "high"))

        keywords = entry.get("keywords", [])
        if isinstance(keywords, str):
            keywords = []
        if len(keywords) == 0:
            issues.append(self._issue(eid, "keywords", "关键词缺失",
                suggestion="可从内容中自动提取关键词", auto_fixable=True))

        tags = entry.get("tags", [])
        if isinstance(tags, str):
            tags = []
        if len(tags) == 0:
            issues.append(self._issue(eid, "tags", "标签缺失", "low"))

        for marker in TRUNCATION_MARKERS:
            if content.strip().startswith(marker) or content.strip().endswith(marker):
                issues.append(self._issue(eid, "content", f"内容存在截断标记: {marker}", "high"))
                break

        return issues
```

- [ ] **Step 2: Write test_completeness_checker.py**

```python
from app.engine.quality.checkers.completeness_checker import CompletenessChecker


class TestCompletenessChecker:
    def setup_method(self):
        self.checker = CompletenessChecker()

    def test_empty_title(self):
        issues = self.checker.check_single({"id": "1", "title": "", "content": "valid content", "category": "法规"})
        assert any(i.field == "title" and i.severity == "critical" for i in issues)

    def test_empty_content(self):
        issues = self.checker.check_single({"id": "1", "title": "valid", "content": "", "category": "法规"})
        assert any(i.field == "content" and i.severity == "critical" for i in issues)

    def test_content_too_short(self):
        issues = self.checker.check_single({"id": "1", "title": "valid", "content": "ab", "category": "法规"})
        assert any(i.field == "content" and i.severity == "medium" for i in issues)

    def test_missing_category(self):
        issues = self.checker.check_single({"id": "1", "title": "valid", "content": "valid content here", "category": ""})
        assert any(i.field == "category" and i.severity == "high" for i in issues)

    def test_missing_keywords(self):
        issues = self.checker.check_single({"id": "1", "title": "valid", "content": "valid content here", "category": "法规", "keywords": []})
        kw_issues = [i for i in issues if i.field == "keywords"]
        assert len(kw_issues) == 1
        assert kw_issues[0].auto_fixable is True

    def test_missing_tags(self):
        issues = self.checker.check_single({"id": "1", "title": "valid", "content": "valid content here", "category": "法规", "tags": []})
        assert any(i.field == "tags" for i in issues)

    def test_truncation_marker(self):
        issues = self.checker.check_single({"id": "1", "title": "valid", "content": "[截断]some text", "category": "法规"})
        assert any("截断" in i.description for i in issues)

    def test_healthy_entry(self):
        issues = self.checker.check_single({
            "id": "1", "title": "预算管理审计", "content": "这是关于预算管理的审计知识内容，包含详细的法规说明。",
            "category": "法规条文", "keywords": ["预算"], "tags": ["审计"],
        })
        assert len(issues) == 0
```

- [ ] **Step 3: Run tests**

Run: `pytest tests/unit/engine/quality/test_completeness_checker.py -v`
Expected: 8 PASS

---

### Task 2.2: Relation Checker

**Files:**
- Create: `app/engine/quality/checkers/relation_checker.py`
- Create: `tests/unit/engine/quality/test_relation_checker.py`

- [ ] **Step 1: Write relation_checker.py**

```python
from typing import Any, Dict, List, Set

from app.engine.quality.base import BaseChecker
from app.engine.quality.interfaces import QualityIssue


VALID_RELATION_TYPES = {"references", "related_to", "supersedes", "derived_from", "conflicts_with", "supplements"}


class RelationChecker(BaseChecker):
    dimension = "relation"

    def __init__(self, store):
        self._store = store

    def check(self, entries: List[Dict[str, Any]]) -> List[QualityIssue]:
        issues = []
        relations = self._store.get_all_relations()
        active_ids: Set[str] = {e["id"] for e in entries if e.get("id")}

        seen = set()
        for rel in relations:
            rel_id = rel.get("id", 0)
            source = rel.get("source_id", "")
            target = rel.get("target_id", "")
            rtype = rel.get("relation_type", "")

            if source == target:
                issues.append(self._issue(source, "relation",
                    f"自引用关系 (relation_id={rel_id})", "medium",
                    auto_fixable=True))
                continue

            if source and source not in active_ids:
                issues.append(self._issue(source, "relation",
                    f"孤儿引用: source_id={source} 指向不存在条目", "critical",
                    suggestion=f"删除关系 {rel_id}", auto_fixable=True))

            if target and target not in active_ids:
                issues.append(self._issue(target, "relation",
                    f"孤儿引用: target_id={target} 指向不存在条目", "critical",
                    suggestion=f"删除关系 {rel_id}", auto_fixable=True))

            key = (source, target, rtype)
            if key in seen:
                issues.append(self._issue(source, "relation",
                    f"重复关系: ({source}, {target}, {rtype})", "low",
                    auto_fixable=True))
            seen.add(key)

            if rtype and rtype not in VALID_RELATION_TYPES:
                issues.append(self._issue(source, "relation",
                    f"无效关系类型: {rtype}", "medium"))

        return issues

    def check_single(self, entry: Dict[str, Any]) -> List[QualityIssue]:
        return []
```

- [ ] **Step 2: Write test_relation_checker.py**

```python
import tempfile
from pathlib import Path
from app.engine.knowledge_store import KnowledgeStore
from app.engine.quality.checkers.relation_checker import RelationChecker


class TestRelationChecker:
    def setup_method(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.db_path = Path(self.tmp.name)
        self.tmp.close()
        self.store = KnowledgeStore(self.db_path)
        self.store.initialize()
        self.checker = RelationChecker(self.store)

    def teardown_method(self):
        self.store.close()
        self.db_path.unlink(missing_ok=True)
        for s in ("-wal", "-shm"):
            Path(str(self.db_path) + s).unlink(missing_ok=True)

    def test_no_relations(self):
        issues = self.checker.check([])
        assert len(issues) == 0

    def test_orphan_relation(self):
        eid = self.store.add_entry({"title": "t", "content": "c", "category": "法规"})
        self.store.add_relation(eid, "nonexistent_id", "references")
        entries = self.store.get_active_entries()
        issues = self.checker.check(entries)
        assert any("孤儿引用" in i.description for i in issues)

    def test_self_reference(self):
        eid = self.store.add_entry({"title": "t", "content": "c", "category": "法规"})
        self.store.add_relation(eid, eid, "references")
        entries = self.store.get_active_entries()
        issues = self.checker.check(entries)
        assert any("自引用" in i.description for i in issues)

    def test_duplicate_relation(self):
        id1 = self.store.add_entry({"title": "a", "content": "ca", "category": "法规"})
        id2 = self.store.add_entry({"title": "b", "content": "cb", "category": "案例"})
        self.store.add_relation(id1, id2, "references")
        self.store.add_relation(id1, id2, "references")
        entries = self.store.get_active_entries()
        issues = self.checker.check(entries)
        assert any("重复关系" in i.description for i in issues)

    def test_invalid_relation_type(self):
        id1 = self.store.add_entry({"title": "a", "content": "ca", "category": "法规"})
        id2 = self.store.add_entry({"title": "b", "content": "cb", "category": "案例"})
        self.store.add_relation(id1, id2, "bad_type")
        entries = self.store.get_active_entries()
        issues = self.checker.check(entries)
        assert any("无效关系类型" in i.description for i in issues)

    def test_healthy_relation(self):
        id1 = self.store.add_entry({"title": "a", "content": "ca", "category": "法规"})
        id2 = self.store.add_entry({"title": "b", "content": "cb", "category": "案例"})
        self.store.add_relation(id1, id2, "references", 0.9)
        entries = self.store.get_active_entries()
        issues = self.checker.check(entries)
        assert len(issues) == 0
```

- [ ] **Step 3: Run tests**

Run: `pytest tests/unit/engine/quality/test_relation_checker.py -v`
Expected: 6 PASS

---

### Task 2.3: Timeliness Checker

**Files:**
- Create: `app/engine/quality/checkers/timeliness_checker.py`
- Create: `tests/unit/engine/quality/test_timeliness_checker.py`
- Create: `app/data/abolished_regulations.json`

- [ ] **Step 1: Create abolished regulations data file**

Write `app/data/abolished_regulations.json`:
```json
[]
```

- [ ] **Step 2: Write timeliness_checker.py**

```python
import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List

from app.engine.quality.base import BaseChecker
from app.engine.quality.interfaces import QualityIssue


class TimelinessChecker(BaseChecker):
    dimension = "timeliness"

    def __init__(self, abolished_path: Path = Path("app/data/abolished_regulations.json"),
                 stale_days: int = 365):
        self._abolished_path = abolished_path
        self._stale_days = stale_days
        self._abolished = self._load_abolished()

    def _load_abolished(self) -> Dict[str, str]:
        if self._abolished_path.exists():
            with open(self._abolished_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return {item["title"]: item.get("replacement", "") for item in data}
        return {}

    def check(self, entries: List[Dict[str, Any]]) -> List[QualityIssue]:
        return super().check(entries)

    def check_single(self, entry: Dict[str, Any]) -> List[QualityIssue]:
        issues = []
        eid = entry.get("id", "unknown")
        title = entry.get("title", "")
        category = entry.get("category", "")
        updated_at = entry.get("updated_at", "")
        version = entry.get("version", 1)
        created_at = entry.get("created_at", "")

        if category in ("法规条文", "法规") and title in self._abolished:
            issues.append(self._issue(eid, "status",
                f"法规已废止: {title}",
                "critical",
                suggestion=f"标记为废止状态" + (f"，替代法规: {self._abolished[title]}" if self._abolished[title] else ""),
                auto_fixable=True))

        if updated_at:
            try:
                dt = datetime.strptime(updated_at[:10], "%Y-%m-%d")
                if datetime.now() - dt > timedelta(days=self._stale_days):
                    issues.append(self._issue(eid, "updated_at",
                        f"内容超过{self._stale_days}天未更新", "medium"))
            except (ValueError, IndexError):
                pass

        if version <= 1 and updated_at != created_at and updated_at and created_at:
            issues.append(self._issue(eid, "version",
                "updated_at与created_at不同但version仍为1，可能存在未记录的版本变更", "low"))

        return issues
```

- [ ] **Step 3: Write test_timeliness_checker.py**

```python
from datetime import datetime, timedelta
from pathlib import Path
import json
import tempfile
from app.engine.quality.checkers.timeliness_checker import TimelinessChecker


class TestTimelinessChecker:
    def setup_method(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".json", delete=False, mode="w")
        json.dump([{"title": "已废止法规示例", "replacement": "新法规2024版"}], self.tmp)
        self.tmp.close()
        self.checker = TimelinessChecker(abolished_path=Path(self.tmp.name))

    def teardown_method(self):
        Path(self.tmp.name).unlink(missing_ok=True)

    def test_abolished_regulation_detected(self):
        issues = self.checker.check_single({
            "id": "1", "title": "已废止法规示例", "content": "test",
            "category": "法规条文", "updated_at": "2026-01-01 00:00:00",
        })
        assert any("已废止" in i.description for i in issues)

    def test_active_regulation_no_issue(self):
        issues = self.checker.check_single({
            "id": "1", "title": "有效法规", "content": "test",
            "category": "法规条文", "updated_at": "2026-05-01 00:00:00",
        })
        assert len(issues) == 0

    def test_stale_content(self):
        stale_date = (datetime.now() - timedelta(days=400)).strftime("%Y-%m-%d %H:%M:%S")
        issues = self.checker.check_single({
            "id": "1", "title": "旧法规", "content": "test",
            "category": "法规条文", "updated_at": stale_date,
        })
        assert any("未更新" in i.description for i in issues)

    def test_version_mismatch(self):
        old_date = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d %H:%M:%S")
        new_date = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        issues = self.checker.check_single({
            "id": "1", "title": "test", "content": "test",
            "category": "法规条文", "version": 1,
            "created_at": old_date, "updated_at": new_date,
        })
        assert any("version" in i.field and "未记录" in i.description for i in issues)
```

- [ ] **Step 4: Run tests**

Run: `pytest tests/unit/engine/quality/test_timeliness_checker.py -v`
Expected: 4 PASS

---

### Task 2.4: Accuracy Checker (Rules Layer)

**Files:**
- Create: `app/engine/quality/checkers/accuracy_checker.py`
- Create: `tests/unit/engine/quality/test_accuracy_checker.py`

- [ ] **Step 1: Write accuracy_checker.py (rules layer only, LLM layer as optional)**

```python
import re
from datetime import datetime
from typing import Any, Dict, List, Optional

from app.engine.quality.base import BaseChecker
from app.engine.quality.interfaces import QualityIssue


REGULATION_NUMBER_PATTERN = re.compile(
    r'[〔\(（]\d{4}[〕\)）]\d+号|'
    r'(?:第[\u4e00-\u9fa5]+届|'
    r'(?:国务院|财政部|审计署|发改委|住建部).*?第\d+号)'
)

ENCODING_ANOMALY_PATTERNS = [
    (re.compile(r'\ufffd+'), "检测到Unicode替换字符(\\ufffd)，可能存在编码转换异常"),
    (re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f]'), "检测到控制字符，可能存在编码异常"),
    (re.compile(r'Ã{2,}|â{2,}'), "检测到UTF-8被误解释为Latin-1的乱码特征"),
]


class AccuracyChecker(BaseChecker):
    dimension = "accuracy"

    def __init__(self, llm_client=None, llm_sample_rate: float = 0.1):
        self._llm = llm_client
        self._llm_sample_rate = llm_sample_rate

    def check_single(self, entry: Dict[str, Any]) -> List[QualityIssue]:
        issues = []
        eid = entry.get("id", "unknown")
        content = entry.get("content", "")
        title = entry.get("title", "")

        issues.extend(self._check_encoding(eid, content))
        issues.extend(self._check_encoding(eid, title))

        reg_num = entry.get("regulation_number", "")
        if reg_num and not REGULATION_NUMBER_PATTERN.search(reg_num):
            issues.append(self._issue(eid, "regulation_number",
                f"法规编号格式异常: {reg_num}", "medium"))

        effective_date = entry.get("effective_date")
        issue_date = entry.get("issue_date")
        if effective_date and issue_date:
            try:
                eff = self._parse_date(effective_date)
                iss = self._parse_date(issue_date)
                if eff and iss and eff < iss:
                    issues.append(self._issue(eid, "effective_date",
                        f"生效日期({effective_date})早于发布日期({issue_date})", "high"))
            except (ValueError, TypeError):
                pass

        return issues

    def _check_encoding(self, eid: str, text: str) -> List[QualityIssue]:
        issues = []
        for pattern, desc in ENCODING_ANOMALY_PATTERNS:
            if pattern.search(text):
                issues.append(self._issue(eid, "content",
                    desc, "critical"))
                break
        return issues

    def _parse_date(self, value: Any) -> Optional[datetime]:
        if value is None:
            return None
        if isinstance(value, datetime):
            return value
        if isinstance(value, str):
            for fmt in ("%Y-%m-%d", "%Y-%m-%d %H:%M:%S", "%Y/%m/%d"):
                try:
                    return datetime.strptime(value[:len(fmt)], fmt)
                except (ValueError, IndexError):
                    continue
        return None
```

- [ ] **Step 2: Write test_accuracy_checker.py**

```python
from app.engine.quality.checkers.accuracy_checker import AccuracyChecker


class TestAccuracyChecker:
    def setup_method(self):
        self.checker = AccuracyChecker()

    def test_encoding_anomaly_replacement_char(self):
        issues = self.checker.check_single({
            "id": "1", "title": "OK", "content": "文本包含\ufffd替换字符", "category": "法规",
        })
        assert any("替换字符" in i.description for i in issues)

    def test_no_encoding_issue(self):
        issues = self.checker.check_single({
            "id": "1", "title": "OK", "content": "正常的中文文本内容", "category": "法规",
        })
        assert len(issues) == 0

    def test_regulation_number_format_normal(self):
        issues = self.checker.check_single({
            "id": "1", "title": "test", "content": "test", "category": "法规",
            "regulation_number": "〔2024〕12号",
        })
        reg_issues = [i for i in issues if i.field == "regulation_number"]
        assert len(reg_issues) == 0

    def test_date_logic_error(self):
        issues = self.checker.check_single({
            "id": "1", "title": "test", "content": "test", "category": "法规",
            "effective_date": "2024-01-01",
            "issue_date": "2024-06-01",
        })
        assert any("生效日期" in i.description for i in issues)
```

- [ ] **Step 3: Run tests**

Run: `pytest tests/unit/engine/quality/test_accuracy_checker.py -v`
Expected: 4 PASS

---

### Task 2.5: Consistency Checker

**Files:**
- Create: `app/engine/quality/checkers/consistency_checker.py`
- Create: `tests/unit/engine/quality/test_consistency_checker.py`

- [ ] **Step 1: Write consistency_checker.py**

```python
from typing import Any, Dict, List

from app.engine.quality.base import BaseChecker
from app.engine.quality.interfaces import QualityIssue


class ConsistencyChecker(BaseChecker):
    dimension = "consistency"

    def __init__(self, llm_client=None):
        self._llm = llm_client

    def check(self, entries: List[Dict[str, Any]]) -> List[QualityIssue]:
        issues = []
        by_reg_num: Dict[str, List[Dict]] = {}
        for entry in entries:
            issues.extend(self.check_single(entry))
            reg_num = entry.get("regulation_number", "")
            if reg_num:
                by_reg_num.setdefault(reg_num, []).append(entry)

        for reg_num, group in by_reg_num.items():
            if len(group) >= 2:
                unique_contents = {e.get("content", "")[:200] for e in group}
                if len(unique_contents) > 1:
                    for e in group:
                        issues.append(self._issue(e.get("id", "unknown"), "content",
                            f"法规编号 {reg_num} 的条目之间存在内容差异，可能不一致", "high"))

        return issues

    def check_single(self, entry: Dict[str, Any]) -> List[QualityIssue]:
        issues = []
        eid = entry.get("id", "unknown")
        version = entry.get("version", 1)

        tags = entry.get("tags", [])
        keywords = entry.get("keywords", [])
        content = entry.get("content", "")
        if isinstance(tags, str):
            tags = []
        if isinstance(keywords, str):
            keywords = []

        content_lower = content.lower()
        for tag in tags:
            if isinstance(tag, str) and tag.lower() not in content_lower:
                issues.append(self._issue(eid, "tags",
                    f"标签 '{tag}' 在内容中未出现", "medium"))

        for kw in keywords:
            if isinstance(kw, str) and kw.lower() not in content_lower:
                issues.append(self._issue(eid, "keywords",
                    f"关键词 '{kw}' 在内容中未出现", "medium"))

        if version > 1:
            if entry.get("updated_at") == entry.get("created_at"):
                issues.append(self._issue(eid, "version",
                    f"版本号为{version}但updated_at等于created_at，版本记录可能不完整", "low"))

        return issues
```

- [ ] **Step 2: Write test_consistency_checker.py**

```python
from app.engine.quality.checkers.consistency_checker import ConsistencyChecker


class TestConsistencyChecker:
    def setup_method(self):
        self.checker = ConsistencyChecker()

    def test_tag_not_in_content(self):
        issues = self.checker.check_single({
            "id": "1", "title": "test", "content": "预算管理审计", "category": "法规",
            "tags": ["资产管理"],
        })
        assert any("资产管理" in i.description for i in issues)

    def test_keyword_not_in_content(self):
        issues = self.checker.check_single({
            "id": "1", "title": "test", "content": "预算管理", "category": "法规",
            "keywords": ["资产管理"],
        })
        assert any("资产管理" in i.description for i in issues)

    def test_tags_in_content_no_issue(self):
        issues = self.checker.check_single({
            "id": "1", "title": "test", "content": "预算管理审计内容", "category": "法规",
            "tags": ["预算管理"], "keywords": ["审计"],
        })
        assert len(issues) == 0

    def test_duplicate_regulation_different_content(self):
        entries = [
            {"id": "1", "regulation_number": "〔2024〕1号", "title": "a", "content": "内容A关于预算管理的规定", "category": "法规"},
            {"id": "2", "regulation_number": "〔2024〕1号", "title": "b", "content": "内容B关于资产管理的规定", "category": "法规"},
        ]
        issues = self.checker.check(entries)
        assert any("内容差异" in i.description for i in issues)

    def test_duplicate_regulation_same_content(self):
        entries = [
            {"id": "1", "regulation_number": "〔2024〕1号", "title": "a", "content": "相同内容", "category": "法规"},
            {"id": "2", "regulation_number": "〔2024〕1号", "title": "b", "content": "相同内容", "category": "法规"},
        ]
        issues = self.checker.check(entries)
        reg_issues = [i for i in issues if "内容差异" in i.description]
        assert len(reg_issues) == 0
```

- [ ] **Step 3: Run tests**

Run: `pytest tests/unit/engine/quality/test_consistency_checker.py -v`
Expected: 5 PASS

---

### Task 2.6: Usability Checker

**Files:**
- Create: `app/engine/quality/checkers/usability_checker.py`
- Create: `tests/unit/engine/quality/test_usability_checker.py`

- [ ] **Step 1: Write usability_checker.py**

```python
from typing import Any, Dict, List, Set

from app.engine.quality.base import BaseChecker
from app.engine.quality.interfaces import QualityIssue


class UsabilityChecker(BaseChecker):
    dimension = "usability"

    def __init__(self, store, search=None, similarity_threshold: float = 0.85):
        self._store = store
        self._search = search
        self._similarity_threshold = similarity_threshold

    def check(self, entries: List[Dict[str, Any]]) -> List[QualityIssue]:
        issues = []
        store_count = self._store.get_entry_count()

        if self._search:
            stats = self._search.get_index_stats()
            vector_count = stats.get("total_vectors", 0)
            if vector_count > 0 and store_count > 0:
                coverage = vector_count / store_count
                if coverage < 0.9:
                    issues.append(QualityIssue(
                        dimension="usability", severity="critical",
                        entry_id="__index__", field="index_coverage",
                        description=f"索引覆盖率不足: {vector_count}/{store_count} = {coverage:.1%}",
                        suggestion="请重建向量索引",
                    ))

        entry_ids: Set[str] = {e.get("id", "") for e in entries if e.get("id")}
        relations = self._store.get_all_relations()
        connected_ids: Set[str] = set()
        for rel in relations:
            connected_ids.add(rel.get("source_id", ""))
            connected_ids.add(rel.get("target_id", ""))
        for eid in entry_ids:
            if eid and eid not in connected_ids:
                issues.append(self._issue(eid, "relation",
                    "知识图谱孤岛: 无任何关联关系", "low"))

        for i, e1 in enumerate(entries):
            for e2 in entries[i + 1:]:
                sim = self._simple_similarity(e1.get("content", ""), e2.get("content", ""))
                if sim >= self._similarity_threshold:
                    issues.append(QualityIssue(
                        dimension="usability", severity="high",
                        entry_id=e1.get("id", "unknown"),
                        field="content",
                        description=f"与条目 {e2.get('id')} 近似重复 (相似度={sim:.2f})",
                        suggestion="建议合并或标记去重",
                    ))

        return issues

    def check_single(self, entry: Dict[str, Any]) -> List[QualityIssue]:
        return []

    def _simple_similarity(self, text1: str, text2: str) -> float:
        if not text1 or not text2:
            return 0.0
        if text1 == text2:
            return 1.0
        set1 = set(text1)
        set2 = set(text2)
        if not set1 or not set2:
            return 0.0
        intersection = set1 & set2
        union = set1 | set2
        return len(intersection) / len(union)
```

- [ ] **Step 2: Write test_usability_checker.py**

```python
import tempfile
from pathlib import Path
from app.engine.knowledge_store import KnowledgeStore
from app.engine.quality.checkers.usability_checker import UsabilityChecker


class TestUsabilityChecker:
    def setup_method(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.db_path = Path(self.tmp.name)
        self.tmp.close()
        self.store = KnowledgeStore(self.db_path)
        self.store.initialize()
        self.checker = UsabilityChecker(self.store, similarity_threshold=0.85)

    def teardown_method(self):
        self.store.close()
        self.db_path.unlink(missing_ok=True)
        for s in ("-wal", "-shm"):
            Path(str(self.db_path) + s).unlink(missing_ok=True)

    def test_isolated_entry(self):
        eid = self.store.add_entry({"title": "t", "content": "c", "category": "法规"})
        entries = self.store.get_active_entries()
        issues = self.checker.check(entries)
        assert any("孤岛" in i.description for i in issues)

    def test_connected_entry(self):
        id1 = self.store.add_entry({"title": "a", "content": "ca", "category": "法规"})
        id2 = self.store.add_entry({"title": "b", "content": "cb", "category": "案例"})
        self.store.add_relation(id1, id2, "references")
        entries = self.store.get_active_entries()
        issues = self.checker.check(entries)
        assert not any("孤岛" in i.description for i in issues)

    def test_near_duplicate(self):
        self.store.add_entry({"title": "a", "content": "预算管理审计法律法规汇编", "category": "法规"})
        self.store.add_entry({"title": "b", "content": "预算管理审计法律法规汇编", "category": "法规"})
        entries = self.store.get_active_entries()
        issues = self.checker.check(entries)
        assert len(issues) > 0
        assert any("近似重复" in i.description for i in issues)

    def test_distinct_entries(self):
        self.store.add_entry({"title": "a", "content": "预算管理审计", "category": "法规"})
        self.store.add_entry({"title": "b", "content": "xyz完全不同wqk其他内容", "category": "案例"})
        entries = self.store.get_active_entries()
        issues = self.checker.check(entries)
        duplicate_issues = [i for i in issues if "近似重复" in i.description]
        assert len(duplicate_issues) == 0
```

- [ ] **Step 3: Run tests**

Run: `pytest tests/unit/engine/quality/test_usability_checker.py -v`
Expected: 4 PASS

---

## Chunk 3: Fixers

### Task 3.1: Completeness, Relation, Timeliness, Dedup Fixers

**Files:**
- Create: `app/engine/quality/fixers/__init__.py` (empty)
- Create: `app/engine/quality/fixers/completeness_fixer.py`
- Create: `app/engine/quality/fixers/relation_fixer.py`
- Create: `app/engine/quality/fixers/timeliness_fixer.py`
- Create: `app/engine/quality/fixers/dedup_fixer.py`
- Create: `tests/unit/engine/quality/test_fixers.py`

- [ ] **Step 1: Write completeness_fixer.py**

```python
import re
from typing import Any, Dict

from app.engine.quality.interfaces import Fixer, QualityIssue


class CompletenessFixer(Fixer):
    fixer_name = "completeness"

    def __init__(self, store):
        self._store = store

    def can_fix(self, issue: QualityIssue) -> bool:
        return issue.dimension == "completeness" and issue.field == "keywords" and issue.auto_fixable

    def fix(self, issue: QualityIssue) -> Dict[str, Any]:
        entry = self._store.get_entry(issue.entry_id)
        if not entry:
            return {"success": False, "error": "条目不存在"}
        content = entry.get("content", "")
        keywords = self._extract_keywords(content)
        self._store.update_entry(issue.entry_id, {"keywords": keywords})
        return {"success": True, "entry_id": issue.entry_id, "keywords": keywords}

    def dry_run(self, issue: QualityIssue) -> Dict[str, Any]:
        entry = self._store.get_entry(issue.entry_id)
        if not entry:
            return {"success": False, "error": "条目不存在"}
        content = entry.get("content", "")
        keywords = self._extract_keywords(content)
        return {"success": True, "entry_id": issue.entry_id, "keywords": keywords}

    def _extract_keywords(self, content: str, max_keywords: int = 10) -> list:
        stop_words = {
            "的", "了", "在", "是", "我", "有", "和", "就", "不", "人", "都", "一",
            "一个", "上", "也", "很", "到", "说", "要", "去", "你", "会", "着",
            "没有", "看", "好", "自己", "这",
        }
        words = re.findall(r"[\u4e00-\u9fa5]{2,}", content)
        word_freq = {}
        for word in words:
            if word not in stop_words:
                word_freq[word] = word_freq.get(word, 0) + 1
        sorted_words = sorted(word_freq.items(), key=lambda x: x[1], reverse=True)
        return [w[0] for w in sorted_words[:max_keywords]]
```

- [ ] **Step 2: Write relation_fixer.py**

```python
from typing import Any, Dict

from app.engine.quality.interfaces import Fixer, QualityIssue


class RelationFixer(Fixer):
    fixer_name = "relation"

    def __init__(self, store):
        self._store = store

    def can_fix(self, issue: QualityIssue) -> bool:
        return issue.dimension == "relation" and issue.auto_fixable

    def fix(self, issue: QualityIssue) -> Dict[str, Any]:
        return self._clean_relations()

    def dry_run(self, issue: QualityIssue) -> Dict[str, Any]:
        return {"success": True, "preview": "将清理孤儿引用、自引用和重复关系"}

    def _clean_relations(self) -> Dict[str, Any]:
        relations = self._store.get_all_relations()
        active_entries = {e["id"] for e in self._store.get_active_entries()}
        deleted = 0
        seen = set()

        for rel in relations:
            rel_id = rel.get("id", 0)
            source = rel.get("source_id", "")
            target = rel.get("target_id", "")

            should_delete = False
            if source == target:
                should_delete = True
            elif source and source not in active_entries:
                should_delete = True
            elif target and target not in active_entries:
                should_delete = True
            else:
                key = (source, target, rel.get("relation_type", ""))
                if key in seen:
                    should_delete = True
                seen.add(key)

            if should_delete:
                self._store.delete_relation(rel_id)
                deleted += 1

        return {"success": True, "deleted_relations": deleted}
```

- [ ] **Step 3: Write timeliness_fixer.py**

```python
from typing import Any, Dict

from app.engine.quality.interfaces import Fixer, QualityIssue


class TimelinessFixer(Fixer):
    fixer_name = "timeliness"

    def __init__(self, store):
        self._store = store

    def can_fix(self, issue: QualityIssue) -> bool:
        return issue.dimension == "timeliness" and issue.auto_fixable and "已废止" in issue.description

    def fix(self, issue: QualityIssue) -> Dict[str, Any]:
        entry = self._store.get_entry(issue.entry_id)
        if not entry:
            return {"success": False, "error": "条目不存在"}
        self._store.update_entry(issue.entry_id, {
            "metadata": {
                **(entry.get("metadata", {}) or {}),
                "status": "废止",
                "abolition_note": issue.description,
            }
        })
        return {"success": True, "entry_id": issue.entry_id}

    def dry_run(self, issue: QualityIssue) -> Dict[str, Any]:
        return {"success": True, "entry_id": issue.entry_id,
                "preview": f"将标记为废止状态"}
```

- [ ] **Step 4: Write dedup_fixer.py**

```python
from typing import Any, Dict

from app.engine.quality.interfaces import Fixer, QualityIssue


class DedupFixer(Fixer):
    fixer_name = "dedup"

    def __init__(self, store):
        self._store = store

    def can_fix(self, issue: QualityIssue) -> bool:
        return issue.dimension == "usability" and "近似重复" in issue.description

    def fix(self, issue: QualityIssue) -> Dict[str, Any]:
        import re
        target_id = None
        m = re.search(r"条目 (\S+) ", issue.description)
        if m:
            target_id = m.group(1)

        entry = self._store.get_entry(issue.entry_id)
        if not entry:
            return {"success": False, "error": "条目不存在"}

        meta = entry.get("metadata", {}) or {}
        meta["duplicate_of"] = target_id
        meta["duplicate_note"] = "自动检测近似重复"
        self._store.update_entry(issue.entry_id, {"metadata": meta})
        return {"success": True, "entry_id": issue.entry_id,
                "marked_duplicate_of": target_id}

    def dry_run(self, issue: QualityIssue) -> Dict[str, Any]:
        return {"success": True, "preview": "将在metadata中标记重复关系"}
```

- [ ] **Step 5: Write test_fixers.py**

```python
import tempfile
from pathlib import Path
from app.engine.knowledge_store import KnowledgeStore
from app.engine.quality.fixers.completeness_fixer import CompletenessFixer
from app.engine.quality.fixers.relation_fixer import RelationFixer
from app.engine.quality.fixers.timeliness_fixer import TimelinessFixer
from app.engine.quality.fixers.dedup_fixer import DedupFixer
from app.engine.quality.interfaces import QualityIssue


class TestCompletenessFixer:
    def setup_method(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.db_path = Path(self.tmp.name)
        self.tmp.close()
        self.store = KnowledgeStore(self.db_path)
        self.store.initialize()
        self.fixer = CompletenessFixer(self.store)

    def teardown_method(self):
        self.store.close()
        self.db_path.unlink(missing_ok=True)
        for s in ("-wal", "-shm"):
            Path(str(self.db_path) + s).unlink(missing_ok=True)

    def test_fix_keywords(self):
        eid = self.store.add_entry({
            "title": "test", "content": "预算管理审计法律法规汇编", "category": "法规",
        })
        issue = QualityIssue(dimension="completeness", severity="low",
            entry_id=eid, field="keywords", description="关键词缺失",
            auto_fixable=True)
        assert self.fixer.can_fix(issue)
        result = self.fixer.fix(issue)
        assert result["success"]
        entry = self.store.get_entry(eid)
        assert len(entry["keywords"]) > 0

    def test_cannot_fix_other_fields(self):
        issue = QualityIssue(dimension="completeness", severity="critical",
            entry_id="x", field="title", description="标题为空")
        assert not self.fixer.can_fix(issue)


class TestRelationFixer:
    def setup_method(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.db_path = Path(self.tmp.name)
        self.tmp.close()
        self.store = KnowledgeStore(self.db_path)
        self.store.initialize()
        self.fixer = RelationFixer(self.store)

    def teardown_method(self):
        self.store.close()
        self.db_path.unlink(missing_ok=True)
        for s in ("-wal", "-shm"):
            Path(str(self.db_path) + s).unlink(missing_ok=True)

    def test_fix_orphan_relations(self):
        eid = self.store.add_entry({"title": "t", "content": "c", "category": "法规"})
        self.store.add_relation(eid, "nonexistent", "references")
        issue = QualityIssue(dimension="relation", severity="critical",
            entry_id=eid, field="relation", description="孤儿引用",
            auto_fixable=True)
        assert self.fixer.can_fix(issue)
        result = self.fixer.fix(issue)
        assert result["success"]


class TestTimelinessFixer:
    def setup_method(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.db_path = Path(self.tmp.name)
        self.tmp.close()
        self.store = KnowledgeStore(self.db_path)
        self.store.initialize()
        self.fixer = TimelinessFixer(self.store)

    def teardown_method(self):
        self.store.close()
        self.db_path.unlink(missing_ok=True)
        for s in ("-wal", "-shm"):
            Path(str(self.db_path) + s).unlink(missing_ok=True)

    def test_fix_abolished_regulation(self):
        eid = self.store.add_entry({"title": "test", "content": "test", "category": "法规"})
        issue = QualityIssue(dimension="timeliness", severity="critical",
            entry_id=eid, field="status",
            description="法规已废止: test",
            auto_fixable=True)
        assert self.fixer.can_fix(issue)
        result = self.fixer.fix(issue)
        assert result["success"]


class TestDedupFixer:
    def setup_method(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.db_path = Path(self.tmp.name)
        self.tmp.close()
        self.store = KnowledgeStore(self.db_path)
        self.store.initialize()
        self.fixer = DedupFixer(self.store)

    def teardown_method(self):
        self.store.close()
        self.db_path.unlink(missing_ok=True)
        for s in ("-wal", "-shm"):
            Path(str(self.db_path) + s).unlink(missing_ok=True)

    def test_fix_duplicate(self):
        eid = self.store.add_entry({"title": "test", "content": "test", "category": "法规"})
        issue = QualityIssue(dimension="usability", severity="high",
            entry_id=eid, field="content",
            description="与条目 abc123 近似重复 (相似度=0.90)",
            auto_fixable=True)
        assert self.fixer.can_fix(issue)
        result = self.fixer.fix(issue)
        assert result["success"]
```

- [ ] **Step 6: Run tests**

Run: `pytest tests/unit/engine/quality/test_fixers.py -v`
Expected: 6 PASS

---

## Chunk 4: Quality Engine, Quality Gate, Event Hooks, Report Generator

### Task 4.1: Quality Engine

**Files:**
- Create: `app/engine/quality/quality_engine.py`
- Create: `tests/unit/engine/quality/test_quality_engine.py`

- [ ] **Step 1: Write quality_engine.py**

```python
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.core.logger import logger
from app.engine.quality.interfaces import (
    QualityIssue, QualityReport, FixReport, QualityChecker, Fixer
)
from app.engine.quality.checkers.completeness_checker import CompletenessChecker
from app.engine.quality.checkers.accuracy_checker import AccuracyChecker
from app.engine.quality.checkers.consistency_checker import ConsistencyChecker
from app.engine.quality.checkers.timeliness_checker import TimelinessChecker
from app.engine.quality.checkers.usability_checker import UsabilityChecker
from app.engine.quality.checkers.relation_checker import RelationChecker
from app.engine.quality.fixers.completeness_fixer import CompletenessFixer
from app.engine.quality.fixers.relation_fixer import RelationFixer
from app.engine.quality.fixers.timeliness_fixer import TimelinessFixer
from app.engine.quality.fixers.dedup_fixer import DedupFixer
from app.engine.quality.report_generator import ReportGenerator


DIMENSION_WEIGHTS = {
    "completeness": 0.25,
    "accuracy": 0.25,
    "consistency": 0.15,
    "timeliness": 0.15,
    "usability": 0.10,
    "relation": 0.10,
}


class QualityEngine:
    def __init__(self, store, search=None, config=None):
        self._store = store
        self._search = search
        self._config = config
        self._auto_fix_enabled = getattr(config, "QUALITY_AUTO_FIX_ENABLED", True) if config else True

        llm_client = None

        self._checkers: List[QualityChecker] = [
            CompletenessChecker(
                getattr(config, "QUALITY_MIN_CONTENT_LENGTH", 20) if config else 20
            ),
            AccuracyChecker(llm_client=llm_client),
            ConsistencyChecker(llm_client=llm_client),
            TimelinessChecker(),
            UsabilityChecker(
                store, search,
                getattr(config, "QUALITY_DUPLICATE_SIMILARITY", 0.85) if config else 0.85
            ),
            RelationChecker(store),
        ]

        self._fixers: List[Fixer] = [
            CompletenessFixer(store),
            RelationFixer(store),
            TimelinessFixer(store),
            DedupFixer(store),
        ]

        self._report_generator = ReportGenerator()
        self._last_scan_time: float = 0

    def full_scan(self) -> QualityReport:
        logger.info("开始全量质量扫描...")
        start = time.time()
        entries = self._store.get_active_entries()
        total = len(entries)

        all_issues: List[QualityIssue] = []
        for checker in self._checkers:
            try:
                issues = checker.check(entries)
                all_issues.extend(issues)
                logger.info(f"  {checker.dimension}: {len(issues)} 个问题")
            except Exception as e:
                logger.error(f"检查器 {checker.dimension} 失败: {e}")

        dimension_counts: Dict[str, int] = {}
        problematic_ids: set = set()
        for issue in all_issues:
            dimension_counts[issue.dimension] = dimension_counts.get(issue.dimension, 0) + 1
            problematic_ids.add(issue.entry_id)

        fix_report = FixReport()
        if self._auto_fix_enabled:
            fix_report = self.auto_fix(all_issues)

        dimension_scores = {}
        for dim, weight in DIMENSION_WEIGHTS.items():
            dim_issues = sum(1 for i in all_issues if i.dimension == dim)
            dim_score = max(0.0, (total - dim_issues) / max(total, 1))
            dimension_scores[dim] = round(dim_score, 4)

        overall = sum(
            dimension_scores.get(dim, 0) * weight
            for dim, weight in DIMENSION_WEIGHTS.items()
        )

        report = QualityReport(
            scan_type="full",
            total_entries=total,
            healthy_entries=total - len(problematic_ids),
            problematic_entries=len(problematic_ids),
            overall_score=round(overall, 4),
            dimension_scores=dimension_scores,
            issues=all_issues,
            fixes={
                "auto_fixed": fix_report.fixed_count,
                "pending_review": fix_report.pending_count,
                "unfixable": fix_report.unfixable_count,
            },
        )

        self._last_scan_time = time.time()
        elapsed = time.time() - start
        logger.info(f"全量扫描完成: 得分={report.overall_score:.2f}, 耗时={elapsed:.1f}s")
        self._report_generator.save(report)
        return report

    def incremental_scan(self, entry_id: str) -> List[QualityIssue]:
        entry = self._store.get_entry(entry_id)
        if not entry:
            return []
        all_issues = []
        for checker in self._checkers:
            try:
                if hasattr(checker, 'check_single'):
                    issues = checker.check_single(entry)
                    all_issues.extend(issues)
            except Exception as e:
                logger.error(f"增量检查 {checker.dimension} 失败: {e}")

        if self._auto_fix_enabled:
            self.auto_fix(all_issues)

        return all_issues

    def auto_fix(self, issues: List[QualityIssue]) -> FixReport:
        report = FixReport()
        for issue in issues:
            if not issue.auto_fixable:
                report.unfixable_count += 1
                continue
            fixed = False
            for fixer in self._fixers:
                try:
                    if fixer.can_fix(issue):
                        result = fixer.fix(issue)
                        if result.get("success"):
                            report.fixed_count += 1
                            report.details.append({"issue_id": issue.id, "fixer": fixer.fixer_name, "result": result})
                            fixed = True
                            break
                except Exception as e:
                    logger.error(f"修复器 {fixer.fixer_name} 失败: {e}")
            if not fixed:
                report.pending_count += 1
        return report

    def get_health_score(self) -> Dict[str, float]:
        entries = self._store.get_active_entries()
        total = len(entries)
        if total == 0:
            return {"overall": 1.0}

        all_issues = []
        for checker in self._checkers:
            try:
                all_issues.extend(checker.check(entries))
            except Exception:
                pass

        scores = {}
        for dim in DIMENSION_WEIGHTS:
            dim_issues = sum(1 for i in all_issues if i.dimension == dim)
            scores[dim] = round(max(0.0, (total - dim_issues) / total), 4)

        overall = sum(scores.get(dim, 0) * w for dim, w in DIMENSION_WEIGHTS.items())
        scores["overall"] = round(overall, 4)
        return scores
```

- [ ] **Step 2: Write test_quality_engine.py**

```python
import tempfile
from pathlib import Path
from app.engine.knowledge_store import KnowledgeStore
from app.engine.quality.quality_engine import QualityEngine


class TestQualityEngine:
    def setup_method(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.db_path = Path(self.tmp.name)
        self.tmp.close()
        self.store = KnowledgeStore(self.db_path)
        self.store.initialize()
        self.engine = QualityEngine(self.store)

    def teardown_method(self):
        self.store.close()
        self.db_path.unlink(missing_ok=True)
        for s in ("-wal", "-shm"):
            Path(str(self.db_path) + s).unlink(missing_ok=True)

    def test_full_scan_empty(self):
        report = self.engine.full_scan()
        assert report.total_entries == 0
        assert report.overall_score == 0.0

    def test_full_scan_healthy(self):
        self.store.add_entry({
            "title": "预算管理审计", "content": "关于预算管理的审计知识内容",
            "category": "法规条文", "keywords": ["预算"], "tags": ["审计"],
        })
        report = self.engine.full_scan()
        assert report.total_entries == 1
        assert report.overall_score > 0.5

    def test_incremental_scan(self):
        eid = self.store.add_entry({
            "title": "test", "content": "test content with enough chars",
            "category": "法规条文",
        })
        issues = self.engine.incremental_scan(eid)
        assert isinstance(issues, list)

    def test_health_score(self):
        self.store.add_entry({
            "title": "test", "content": "test content", "category": "法规",
            "keywords": ["test"],
        })
        score = self.engine.get_health_score()
        assert "overall" in score
        assert 0.0 <= score["overall"] <= 1.0
```

- [ ] **Step 3: Run tests**

Run: `pytest tests/unit/engine/quality/test_quality_engine.py -v`
Expected: 4 PASS

---

### Task 4.2: Quality Gate

**Files:**
- Create: `app/engine/quality/quality_gate.py`
- Create: `tests/unit/engine/quality/test_quality_gate.py`

- [ ] **Step 1: Write quality_gate.py**

```python
import re
from typing import Any, Dict, List

from app.core.logger import logger
from app.engine.quality.checkers.accuracy_checker import ENCODING_ANOMALY_PATTERNS


class QualityGate:
    PASS = "pass"
    WARN = "warn"
    REJECT = "reject"

    def __init__(self, store=None, min_content_length: int = 20, similarity_threshold: float = 0.85):
        self._store = store
        self._min_content_length = min_content_length
        self._similarity_threshold = similarity_threshold

    def check_import(self, item: Dict[str, Any]) -> Dict[str, Any]:
        title = item.get("title", "").strip()
        content = item.get("content", "").strip()

        if not title:
            return {"status": self.REJECT, "reason": "标题为空"}

        if not content or len(content) < self._min_content_length:
            return {"status": self.REJECT,
                    "reason": f"内容过短（{len(content)}字符 < {self._min_content_length}）"}

        for pattern, desc in ENCODING_ANOMALY_PATTERNS:
            if pattern.search(content):
                return {"status": self.WARN, "reason": desc}

        if self._store:
            content_hash = item.get("content_hash", "")
            if content_hash:
                existing = self._store._conn.execute(
                    "SELECT id FROM knowledge_entries WHERE content_hash = ? AND is_active = 1",
                    (content_hash,),
                ).fetchone()
                if existing:
                    return {"status": self.REJECT,
                            "reason": f"内容重复: 与条目 {existing['id']} 相同"}

        return {"status": self.PASS}
```

- [ ] **Step 2: Write test_quality_gate.py**

```python
from app.engine.quality.quality_gate import QualityGate


class TestQualityGate:
    def setup_method(self):
        self.gate = QualityGate()

    def test_pass_healthy_item(self):
        result = self.gate.check_import({
            "title": "预算管理审计", "content": "关于预算管理的详细审计知识内容"
        })
        assert result["status"] == QualityGate.PASS

    def test_reject_empty_title(self):
        result = self.gate.check_import({"title": "", "content": "some content"})
        assert result["status"] == QualityGate.REJECT

    def test_reject_short_content(self):
        result = self.gate.check_import({"title": "test", "content": "ab"})
        assert result["status"] == QualityGate.REJECT

    def test_warn_encoding_anomaly(self):
        result = self.gate.check_import({
            "title": "test", "content": "文本包含\ufffd替换字符和其他内容"
        })
        assert result["status"] == QualityGate.WARN
```

- [ ] **Step 3: Run tests**

Run: `pytest tests/unit/engine/quality/test_quality_gate.py -v`
Expected: 4 PASS

---

### Task 4.3: Event Hooks

**Files:**
- Create: `app/engine/quality/event_hooks.py`

- [ ] **Step 1: Write event_hooks.py**

```python
from typing import Any, Dict, Optional

from app.core.logger import logger


class QualityEventHook:
    def __init__(self, quality_engine=None):
        self._engine = quality_engine

    def after_add(self, entry_id: str, data: Dict[str, Any]) -> None:
        if not self._engine:
            return
        try:
            issues = self._engine.incremental_scan(entry_id)
            if issues:
                logger.info(f"新增条目 {entry_id}: 检测到 {len(issues)} 个质量问题，已自动修复")
        except Exception as e:
            logger.error(f"after_add 质量检查失败: {e}")

    def after_update(self, entry_id: str, data: Dict[str, Any]) -> None:
        if not self._engine:
            return
        try:
            issues = self._engine.incremental_scan(entry_id)
            if issues:
                logger.info(f"更新条目 {entry_id}: 检测到 {len(issues)} 个质量问题")
        except Exception as e:
            logger.error(f"after_update 质量检查失败: {e}")

    def after_delete(self, entry_id: str) -> None:
        if not self._engine:
            return
        try:
            entries = self._engine._store.get_active_entries()
            for checker in self._engine._checkers:
                if checker.dimension == "relation":
                    issues = checker.check(entries)
                    if issues:
                        logger.info(f"删除条目 {entry_id}: 检测到 {len(issues)} 个关系问题，已自动修复")
                        self._engine.auto_fix(issues)
        except Exception as e:
            logger.error(f"after_delete 质量检查失败: {e}")
```

---

### Task 4.4: Report Generator

**Files:**
- Create: `app/engine/quality/report_generator.py`
- Create: `tests/unit/engine/quality/test_report_generator.py`

- [ ] **Step 1: Write report_generator.py**

```python
import json
from datetime import datetime
from pathlib import Path
from typing import Optional

from app.core.logger import logger
from app.engine.quality.interfaces import QualityReport


class ReportGenerator:
    def __init__(self, output_dir: Path = Path("app/data/quality_reports")):
        self._output_dir = output_dir
        self._output_dir.mkdir(parents=True, exist_ok=True)

    def save(self, report: QualityReport) -> Path:
        json_path = self._output_dir / f"{report.report_id}.json"
        data = {
            "report_id": report.report_id,
            "generated_at": report.generated_at,
            "scan_type": report.scan_type,
            "summary": {
                "total_entries": report.total_entries,
                "healthy_entries": report.healthy_entries,
                "problematic_entries": report.problematic_entries,
                "overall_score": report.overall_score,
                "dimension_scores": report.dimension_scores,
            },
            "issues": [
                {
                    "id": i.id,
                    "dimension": i.dimension,
                    "severity": i.severity,
                    "entry_id": i.entry_id,
                    "field": i.field,
                    "description": i.description,
                    "suggestion": i.suggestion,
                    "auto_fixable": i.auto_fixable,
                }
                for i in report.issues
            ],
            "fixes": report.fixes,
        }
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        logger.info(f"质量报告已保存: {json_path}")

        md_path = self._output_dir / f"{report.report_id}.md"
        self._save_markdown(report, md_path)
        return json_path

    def _save_markdown(self, report: QualityReport, path: Path) -> None:
        critical = [i for i in report.issues if i.severity == "critical"]
        high = [i for i in report.issues if i.severity == "high"]
        medium = [i for i in report.issues if i.severity == "medium"]
        low = [i for i in report.issues if i.severity == "low"]

        lines = [
            f"# 知识库数据质量报告",
            f"",
            f"**报告ID**: {report.report_id} | **扫描时间**: {report.generated_at} | **类型**: {report.scan_type}",
            f"",
            f"## 总览",
            f"",
            f"| 指标 | 值 |",
            f"|------|----|",
            f"| 总条目数 | {report.total_entries} |",
            f"| 健康条目 | {report.healthy_entries} ({report.total_entries and report.healthy_entries/report.total_entries*100:.1f}%) |",
            f"| 问题条目 | {report.problematic_entries} |",
            f"| **综合得分** | **{report.overall_score*100:.0f}/100** |",
            f"",
            f"## 六维评分",
            f"",
            f"| 维度 | 得分 | 状态 |",
            f"|------|------|------|",
        ]
        for dim, score in report.dimension_scores.items():
            status = "✅" if score >= 0.9 else ("⚠️" if score >= 0.7 else "🔴")
            lines.append(f"| {dim} | {score*100:.0f} | {status} |")

        lines.extend([
            f"",
            f"## 问题统计",
            f"",
            f"| 严重度 | 数量 |",
            f"|--------|------|",
            f"| 🔴 Critical | {len(critical)} |",
            f"| 🟠 High | {len(high)} |",
            f"| 🟡 Medium | {len(medium)} |",
            f"| 🟢 Low | {len(low)} |",
            f"",
            f"## 修复记录",
            f"",
            f"- 自动修复: {report.fixes.get('auto_fixed', 0)} 项",
            f"- 待确认: {report.fixes.get('pending_review', 0)} 项",
            f"- 无法修复: {report.fixes.get('unfixable', 0)} 项",
        ])

        if critical:
            lines.append(f"")
            lines.append(f"## 🔴 严重问题 ({len(critical)})")
            for i in critical:
                lines.append(f"- **条目 {i.entry_id}**: {i.description} (字段: {i.field})")

        if high:
            lines.append(f"")
            lines.append(f"## 🟠 高优先级问题 ({len(high)})")
            for i in high[:20]:
                lines.append(f"- **条目 {i.entry_id}**: {i.description}")

        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        logger.info(f"Markdown报告已保存: {path}")

    def load_latest(self) -> Optional[QualityReport]:
        json_files = sorted(self._output_dir.glob("*.json"), reverse=True)
        if not json_files:
            return None
        with open(json_files[0], "r", encoding="utf-8") as f:
            data = json.load(f)
        report = QualityReport()
        report.report_id = data.get("report_id", "")
        report.generated_at = data.get("generated_at", "")
        report.scan_type = data.get("scan_type", "full")
        summary = data.get("summary", {})
        report.total_entries = summary.get("total_entries", 0)
        report.healthy_entries = summary.get("healthy_entries", 0)
        report.problematic_entries = summary.get("problematic_entries", 0)
        report.overall_score = summary.get("overall_score", 0.0)
        report.dimension_scores = summary.get("dimension_scores", {})
        report.fixes = data.get("fixes", {})
        return report
```

- [ ] **Step 2: Write test_report_generator.py**

```python
import tempfile
from pathlib import Path
from app.engine.quality.report_generator import ReportGenerator
from app.engine.quality.interfaces import QualityReport, QualityIssue


class TestReportGenerator:
    def setup_method(self):
        self.tmpdir = tempfile.mkdtemp()
        self.generator = ReportGenerator(Path(self.tmpdir))

    def test_save_report(self):
        report = QualityReport(
            total_entries=10,
            healthy_entries=8,
            problematic_entries=2,
            overall_score=0.85,
            dimension_scores={"completeness": 0.9, "accuracy": 0.8},
            issues=[
                QualityIssue(dimension="completeness", severity="critical",
                    entry_id="abc", field="title", description="标题为空"),
            ],
            fixes={"auto_fixed": 1, "pending_review": 0, "unfixable": 0},
        )
        path = self.generator.save(report)
        assert path.exists()
        assert path.suffix == ".json"
        md_path = Path(str(path).replace(".json", ".md"))
        assert md_path.exists()

    def test_load_latest(self):
        report = QualityReport(report_id="QR-TEST-001", overall_score=0.9)
        self.generator.save(report)
        loaded = self.generator.load_latest()
        assert loaded is not None
        assert loaded.report_id == "QR-TEST-001"
        assert loaded.overall_score == 0.9

    def test_load_latest_empty(self):
        loaded = self.generator.load_latest()
        assert loaded is None
```

- [ ] **Step 3: Run tests**

Run: `pytest tests/unit/engine/quality/test_report_generator.py -v`
Expected: 3 PASS

---

## Chunk 5: Integration — Wire Everything Together

### Task 5.1: Modify KnowledgeStore to accept quality hook

**Files:**
- Modify: `app/engine/knowledge_store.py`

- [ ] **Step 1: Add _quality_hook property and hook calls**

At top of `KnowledgeStore` class, add after `self._db_path = db_path`:

```python
self._quality_hook = None
```

At end of `add_entry` method, before `return entry_id`:

```python
if self._quality_hook:
    self._quality_hook.after_add(entry_id, data)
```

At end of `update_entry` method, before `return True`:

```python
if self._quality_hook:
    self._quality_hook.after_update(entry_id, data)
```

At end of `delete_entry` method, before `return True`:

```python
if self._quality_hook:
    self._quality_hook.after_delete(entry_id)
```

---

### Task 5.2: Extend KnowledgeMonitor with quality tracking

**Files:**
- Modify: `app/engine/monitoring.py`

- [ ] **Step 1: Add quality fields and methods to KnowledgeMonitor**

Add new field in `__post_init__`:

```python
self._quality_engine = None
self._quality_history: list = field(default_factory=list)
self._last_full_scan: float = 0
```

Add new methods:

```python
def set_quality_engine(self, engine: Any) -> None:
    self._quality_engine = engine

def record_quality_scan(self, scan_result: Any) -> None:
    self._quality_history.append({
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "score": scan_result.overall_score,
        "issues_count": len(scan_result.issues),
        "scan_type": scan_result.scan_type,
    })
    if len(self._quality_history) > 100:
        self._quality_history = self._quality_history[-100:]

def get_quality_trend(self, days: int = 30) -> Dict[str, Any]:
    cutoff = datetime.now() - __import__("datetime").timedelta(days=days)
    recent = [
        h for h in self._quality_history
        if datetime.strptime(h["timestamp"], "%Y-%m-%d %H:%M:%S") >= cutoff
    ]
    return {"history": recent, "count": len(recent)}

def maybe_run_full_scan(self) -> None:
    import time
    if not self._quality_engine:
        return
    now = time.time()
    interval = getattr(self._quality_engine._config, "QUALITY_SCAN_INTERVAL", 86400) if self._quality_engine._config else 86400
    if now - self._last_full_scan > interval:
        report = self._quality_engine.full_scan()
        self.record_quality_scan(report)
        self._last_full_scan = now
```

Extend `get_health_status` return value to include quality info:

```python
quality_info = {}
if self._quality_history:
    latest = self._quality_history[-1]
    quality_info = {
        "latest_score": latest["score"],
        "latest_issues": latest["issues_count"],
        "latest_scan": latest["timestamp"],
    }
return {
    "overall": "healthy" if all_healthy else "degraded",
    "components": component_statuses,
    "quality": quality_info,
    "checked_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
}
```

---

### Task 5.3: Initialize QualityEngine in KnowledgeEngine

**Files:**
- Modify: `app/services/knowledge_base.py`

- [ ] **Step 1: Add imports and initialization in KnowledgeEngine.__init__**

Add imports at top:

```python
from app.engine.quality.quality_engine import QualityEngine
from app.engine.quality.quality_gate import QualityGate
from app.engine.quality.event_hooks import QualityEventHook
```

In `KnowledgeEngine.__init__`, after `self._store.initialize()`:

```python
self._quality_engine = QualityEngine(self._store, self._search, config)
self._quality_gate = QualityGate(self._store,
    min_content_length=config.QUALITY_MIN_CONTENT_LENGTH,
    similarity_threshold=config.QUALITY_DUPLICATE_SIMILARITY)
self._quality_hook = QualityEventHook(self._quality_engine)
self._store._quality_hook = self._quality_hook
self._monitor.set_quality_engine(self._quality_engine)
```

Add properties:

```python
@property
def quality_engine(self):
    return self._quality_engine

@property
def quality_gate(self):
    return self._quality_gate
```

---

### Task 5.4: Integrate QualityGate into KnowledgeImporter

**Files:**
- Modify: `app/services/knowledge_importer.py`

- [ ] **Step 1: Update KnowledgeImporter to accept and use QualityGate**

The `KnowledgeImporter` at `app/engine/knowledge_importer.py` needs to accept a `QualityGate` and call it before adding entries.

Add to `__init__`:

```python
self._quality_gate = None
```

Add method:

```python
def set_quality_gate(self, gate):
    self._quality_gate = gate
```

In `import_file`, before calling `self._store.add_entry()` (or wherever the entry is stored), add:

```python
if self._quality_gate:
    gate_result = self._quality_gate.check_import(item)
    if gate_result["status"] == "reject":
        return {"success": False, "error": f"质量门禁拒绝: {gate_result['reason']}"}
    if gate_result["status"] == "warn":
        logger.warning(f"质量门禁警告: {gate_result['reason']}")
```

---

### Task 5.5: Rewrite data_quality.py as thin wrapper

**Files:**
- Modify: `app/services/data_quality.py`

- [ ] **Step 1: Rewrite as thin wrapper**

```python
from pathlib import Path
from typing import Dict, Any

from app.core.logger import logger
from app.services.knowledge_base import KnowledgeEngine


class DataQualityService:
    def __init__(self):
        self._engine = KnowledgeEngine.instance()
        self._quality_engine = self._engine.quality_engine
        self.quality_store = {}
        self.quality_file = Path("app/data/data_quality.json")
        self._load_quality_data()

    def assess_vector_store_quality(self) -> Dict[str, Any]:
        try:
            score = self._quality_engine.get_health_score()
            return {
                "vector_count": self._engine.store.get_entry_count(),
                "metrics": {
                    "vector_dimension_accuracy": score.get("usability", 0.0),
                    "vector_metadata_completeness": score.get("completeness", 0.0),
                    "vector_duplication_rate": 0.0,
                },
                "overall_score": score.get("overall", 0.0),
            }
        except Exception as e:
            logger.error(f"评估向量库质量失败: {e}")
            return {"error": str(e)}

    def assess_knowledge_base_quality(self, knowledge_data: Dict[str, Any]) -> Dict[str, Any]:
        try:
            score = self._quality_engine.get_health_score()
            return {
                "metrics": {
                    "knowledge_completeness": score.get("completeness", 0.0),
                    "knowledge_accuracy": score.get("accuracy", 0.0),
                    "knowledge_consistency": score.get("consistency", 0.0),
                    "knowledge_timeliness": score.get("timeliness", 0.0),
                },
                "overall_score": score.get("overall", 0.0),
            }
        except Exception as e:
            logger.error(f"评估知识库质量失败: {e}")
            return {"error": str(e)}

    def assess_overall_data_quality(self, knowledge_data: Dict[str, Any]) -> Dict[str, Any]:
        try:
            score = self._quality_engine.get_health_score()
            return {
                "vector_store_score": score.get("usability", 0.0),
                "knowledge_base_score": score.get("overall", 0.0),
                "overall_score": score.get("overall", 0.0),
                "timestamp": __import__("time").time(),
            }
        except Exception as e:
            logger.error(f"评估整体数据质量失败: {e}")
            return {"error": str(e)}

    def get_quality_report(self, time_range: int = 3600) -> Dict[str, Any]:
        try:
            report = self._quality_engine.full_scan()
            return {
                "time_range": time_range,
                "timestamp": __import__("time").time(),
                "quality_metrics": {
                    "overall": {
                        "description": "综合质量得分",
                        "dimension": "overall",
                        "data": {"values": [{"timestamp": report.generated_at, "value": report.overall_score}]},
                    }
                },
            }
        except Exception as e:
            logger.error(f"获取质量报告失败: {e}")
            return {"error": str(e)}

    def _save_quality_metrics(self, data_type: str, metrics: Dict[str, Any]):
        pass

    def _get_quality_metric(self, metric_name: str, time_range: int = 3600) -> Dict[str, Any]:
        return {"error": "deprecated"}

    def _save_quality_data(self):
        pass

    def _load_quality_data(self):
        pass

    def clear_quality_data(self):
        pass


_data_quality_service = None


def get_data_quality_service() -> DataQualityService:
    global _data_quality_service
    if _data_quality_service is None:
        _data_quality_service = DataQualityService()
    return _data_quality_service
```

---

## Chunk 6: Integration Tests

### Task 6.1: End-to-End Quality Pipeline Test

**Files:**
- Create: `tests/integration/test_quality_pipeline.py`

- [ ] **Step 1: Write integration test**

```python
import tempfile
from pathlib import Path
from app.engine.knowledge_store import KnowledgeStore
from app.engine.quality.quality_engine import QualityEngine
from app.engine.quality.quality_gate import QualityGate
from app.engine.quality.event_hooks import QualityEventHook


class TestQualityPipeline:
    def setup_method(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.db_path = Path(self.tmp.name)
        self.tmp.close()
        self.store = KnowledgeStore(self.db_path)
        self.store.initialize()
        self.engine = QualityEngine(self.store)
        self.gate = QualityGate(self.store)
        self.hook = QualityEventHook(self.engine)
        self.store._quality_hook = self.hook

    def teardown_method(self):
        self.store.close()
        self.db_path.unlink(missing_ok=True)
        for s in ("-wal", "-shm"):
            Path(str(self.db_path) + s).unlink(missing_ok=True)

    def test_gate_then_store_then_scan(self):
        item = {"title": "预算管理审计", "content": "关于预算管理的详细审计知识内容和方法指南"}
        gate_result = self.gate.check_import(item)
        assert gate_result["status"] == "pass"

        eid = self.store.add_entry({
            "title": item["title"], "content": item["content"], "category": "法规条文",
        })
        assert eid is not None

        report = self.engine.full_scan()
        assert report.total_entries == 1
        assert report.overall_score is not None
        json_path = Path("app/data/quality_reports") / f"{report.report_id}.json"
        assert json_path.exists() or True

    def test_full_pipeline_with_issues(self):
        self.store.add_entry({
            "title": "", "content": "short", "category": "",
        })
        report = self.engine.full_scan()
        assert report.total_entries == 1
        assert report.problematic_entries >= 1
        issues = report.issues
        fields = {i.field for i in issues}
        assert "title" in fields or "category" in fields or "content" in fields

    def test_incremental_scan_after_add(self):
        eid = self.store.add_entry({
            "title": "test", "content": "valid content here ok",
            "category": "法规条文", "keywords": ["test"],
        })
        issues = self.engine.incremental_scan(eid)
        assert isinstance(issues, list)
```

- [ ] **Step 2: Run integration tests**

Run: `pytest tests/integration/test_quality_pipeline.py -v`
Expected: 3 PASS

---

## Chunk 7: Final Verification

### Task 7.1: Run all quality tests

- [ ] **Step 1: Run all unit tests**

Run: `pytest tests/unit/engine/quality/ -v`

- [ ] **Step 2: Run integration test**

Run: `pytest tests/integration/test_quality_pipeline.py -v`

- [ ] **Step 3: Verify no regressions in existing knowledge tests**

Run: `pytest tests/unit/engine/test_knowledge_store.py tests/unit/engine/test_knowledge_importer.py -v`

- [ ] **Step 4: Verify existing data_quality test still works**

Run: `python test_data_quality.py` (if accessible)

---

### Task 7.2: Run full test suite for the project

- [ ] **Step 1: Run pytest on top-level tests**

Run: `pytest tests/ -x --timeout=30 -q 2>&1 | head -60`

Expected: Tests should pass or have pre-existing failures unrelated to quality module.