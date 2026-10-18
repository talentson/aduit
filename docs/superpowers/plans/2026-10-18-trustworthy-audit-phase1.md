# 可信落地 Phase 1 实施计划（审计结论的真实性、可持久性与不可抵赖）

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 让一次审计分析的结果可信、可存、可追责——AI 结论来源不再被伪装、LLM 输出经过结构校验、结论与审计轨迹落入数据库且带哈希链、正式报告必须基于已批准的证据。

**Architecture:** 在现有分层（`api → services → infrastructure`）内做四处收口：LLM 层暴露真实 provider、`ai_service` 用 Pydantic 校验模型输出、新增 `audit_findings` / `audit_events` 两张表由 Repository 写入、`reports` 发布路径增加对批准态的强制检查。所有 schema 变更走 alembic（`0001_baseline_schema` 之后链已可用）。

**Tech Stack:** Python 3.12、FastAPI、SQLAlchemy 2.0 async、Pydantic 2.8、pytest 8（asyncio_mode=auto）、alembic。

**Spec:** `docs/KNOWN_GAPS.md`（本文档所有编号 N1–N36、P0–P3 均指向该文件的实测条目）

---

## Global Constraints

- 解释器与门禁必须始终可跑：`.venv/Scripts/python.exe`（CPython 3.12.15）。基线为
  `ruff check app/ tests/ alembic/` = 0、`mypy app/` = exit 0、
  `pytest tests/ -m "not slow"` = **790 passed / 6 deselected / ~300s**。每个任务结束时三项都必须保持不差于此。
- 依赖不新增。若某任务确实需要，必须在提交说明里写明理由并同步 `pyproject.toml` 与 `requirements.txt`（两处需人工同步，实测目前约束串完全一致）。
- 数据库访问只走 ORM 与 Repository；禁止裸 SQL 字符串拼接。少数例外需 `# nosec B608` 并写原因。
- 新模块必须 `from __future__ import annotations`；新函数必须有完整类型注解。
- 业务错误抛 `AppError` 子类（`app/core/exceptions.py`），由 ErrorBoundary 统一转 JSON；API 层不写 try/except 兜底。
- **禁止静默失败**：`except Exception: pass` 一律不允许新增；降级路径必须写日志且在响应里可见。
- 授权一律走 `app/core/permissions.py` 的 `require_action(Resource.X, Action.Y)`，不要新写 `if role == ...`。
- 迁移必须由 `alembic` 承载，且新模型要在 `alembic/env.py` 里被 import（`app/models/__init__.py` 是空的，只 `import app.models` 注册不上）。
- 提交不得使用 `--no-verify` 除非用户明确同意（本机 pre-commit 因非 ASCII 路径与网络限制无法运行）。
- 行尾：新写入文件用 `newline='\n'`，避免 Windows `write_text` 造成 CRLF 漂移。

---

## 文件结构（本阶段涉及）

**新建**

| 文件 | 职责 |
|---|---|
| `app/infrastructure/audit_models.py` | `AuditFinding`、`AuditEvent` 两个 ORM 模型（与 `app/infrastructure/models.py` 分开，避免那个 700+ 行的文件继续膨胀；同用 `app.infrastructure.database.Base`） |
| `app/services/finding_service.py` | 结论读写与查询的唯一入口（`record_findings`、`list_findings`） |
| `app/services/chain_audit.py` | 防篡改审计链：SHA-256 + `prev_hash` + HMAC 签名，写 `audit_events` 表 |
| `app/api/audit_events.py` | 只读查询 + 链校验端点（admin） |
| `scripts/verify_audit_chain.py` | 离线校验 CLI（合规检查用） |
| `alembic/versions/2026_10_18_audit_trust_tables.py` | 上述两张表的迁移 |
| `tests/test_llm_provenance.py`、`tests/test_llm_output_schema.py`、`tests/test_finding_persistence.py`、`tests/test_audit_chain.py`、`tests/test_report_approval_gate.py` | 各任务测试 |

**修改**

| 文件:行 | 改什么 |
|---|---|
| `app/infrastructure/llm/mock.py:43` | 逐条 issue 的 `"source": "llm"` → 真实来源 |
| `app/infrastructure/llm/manager.py:124-133,295-320,433-441` | 记录并暴露最后一次服务的 provider；生产禁静默降级 |
| `app/core/config.py:246-249` | `llm_auto_fallback_to_mock` 生产默认 False |
| `app/services/ai_service.py:563-620` | LLM 输出 schema 校验、truncated 标志、provider 来源 |
| `app/api/bid_review.py:52-56,706,779,780` | 内存 dict 改为落库（本阶段只迁结论类） |
| `app/core/audit_log.py:115-136` | flush 改为写哈希链表，保留 JSONL 作为可选镜像 |
| `app/api/auth.py:125` 等 | 审计写入不得再被 `except: pass` 吞掉 |
| `app/reports/builder.py` / `app/api/report_v2.py` | 发布前强制"证据已批准" |
| `alembic/env.py` | import 新模型模块 |
| `docs/KNOWN_GAPS.md` | 每完成一项把状态从 ⏳ 改 ✅ 并附实测证据 |

---

## Task 1: LLM 来源真实化，生产禁止静默降级到 mock

**为什么第一**：`mock.py:43` 把正则命中写成 `"source": "llm"`，`ai_service.py:611` 又把整份结果标成 `"llm"/"hybrid"`；而 `config.py:246` 的 `llm_auto_fallback_to_mock` 默认 True，无 key 时自动降到 mock。合起来是：**审计员看到的"AI 发现"可以是一句 canned 文本，且无任何提示**。对政府审计这是不可接受的。

**Files:**
- Modify: `app/infrastructure/llm/manager.py:26-40`（加属性）、`:124-190`（fallback 记录）、`:295-320`（chat）
- Modify: `app/infrastructure/llm/mock.py:31-54`
- Modify: `app/services/ai_service.py:563-620`
- Modify: `app/core/config.py:246-249`
- Test: `tests/test_llm_provenance.py`

**Interfaces:**
- Produces：`LLMManager.last_provider: str`（`"openai" | "ollama" | "mock" | "none"`）；`ai_service` 返回 dict 新增 `provenance: {"llm_provider": str, "used_mock": bool, "truncated": bool}`。Task 2/3 依赖这个字段名。

- [x] **Step 1: 写失败测试**

```python
# tests/test_llm_provenance.py
"""provider 来源必须真实（docs/KNOWN_GAPS.md N16）。"""
from __future__ import annotations

import json

from app.infrastructure.llm.mock import _analyze_audit_text


def test_mock_issues_are_not_labelled_as_llm() -> None:
    payload = json.loads(_analyze_audit_text("该项目存在化整为零、拆分标段行为"))
    issues = payload["issues"]
    assert issues, "正则应命中，否则测试前提不成立"
    assert all(i["source"] == "mock" for i in issues), issues
    assert all(i["source"] != "llm" for i in issues), "mock 结果不得自称 LLM"
```

- [x] **Step 2: 跑测试确认失败**

Run: `.venv/Scripts/python.exe -m pytest tests/test_llm_provenance.py -q -p no:cacheprovider`
Expected: FAIL — `assert 'llm' == 'mock'`

- [x] **Step 3: 修 mock 的自述**

`app/infrastructure/llm/mock.py:43` 改为：

```python
                "description": f"检测到关键词匹配: {pat.pattern}",
                # 这是 MockProvider 内置正则，不是模型推理。标成 "llm" 会让
                # 审计员把 canned 文本当作 AI 结论引用（KNOWN_GAPS N16）。
                "source": "mock",
```

- [x] **Step 4: manager 记录真实 provider**

在 `LLMManager.__init__` 里加 `self.last_provider: str = "none"`；在 `_chat_with_fallback` 每次成功返回前设 `self.last_provider = getattr(provider, "provider_name", "unknown")`；认证失败立即降到 mock 的分支同样记录。然后：

```python
    def provenance(self) -> dict[str, object]:
        """本次分析的实际服务方。用于给上层写 provenance，别让人误以为是模型结论。"""
        return {
            "llm_provider": self.last_provider,
            "used_mock": self.last_provider == "mock",
        }
```

- [x] **Step 5: ai_service 输出真实 source**

`app/services/ai_service.py:606-620` 的合并段改为按 provider 决定标签，并附 provenance：

```python
        provider = getattr(self.llm, "last_provider", "none") if self.llm else "none"
        result["provenance"] = {
            "llm_provider": provider,
            "used_mock": provider == "mock",
            # 注意：形参名叫 text；:549 已有一个名为 truncated 的"截断后文本"变量。
            # 布尔量必须另起名（is_truncated），否则覆盖那个文本变量会让 prompt 变成
            # "True/False"，分析直接失效。
            "truncated": len(text) > 8000,

（`_MAX_LLM_CHARS` 由 Task 2 引入；先做 Task 1 时此处写字面量 8000。）
        }
        if llm_succeeded and provider != "mock" and llm_issues:
            result["issues"] = _merge_issues(llm_issues, rule_issues)
            result["summary"] = llm_summary
            result["source"] = "hybrid" if rule_issues else "llm"
        else:
            # mock 或失败：只能是 rule_engine，绝不能冒充 llm/hybrid
            result["issues"] = rule_issues
            result["summary"] = llm_summary
            result["source"] = "rule_engine"
```

- [x] **Step 6: 生产不再静默降 mock**

`app/core/config.py:246-249` 改为按环境取值，并在 `model_post_init` 加校验：

```python
    llm_auto_fallback_to_mock: bool | None = Field(
        default=None,
        description="None=按环境决定：开发/测试 True，生产 False。显式设置可覆盖。"
        "生产环境静默降级到 mock 会让审计结论变成 canned 文本而无人察觉。",
    )
```

```python
        # 1d. LLM 降级策略：生产默认禁止自动降 mock
        if self.llm_auto_fallback_to_mock is None:
            self.llm_auto_fallback_to_mock = not self.is_production
```

同步 `manager.py:433` 的 `getattr(settings, "llm_auto_fallback_to_mock", True)` → 去掉默认值 True，改为读取已解析好的布尔值。

- [x] **Step 7: 加两条行为测试并跑绿**

```python
def test_production_disables_silent_mock_fallback(monkeypatch) -> None:
    from app.core.config import Settings

    s = Settings(
        env="production", debug=False,
        secret_key="xK7v9Q3mP2nL8sR4tY6wZ1aB5cD0eF2gH4iJ6kM8nP0qS",
        default_admin_password="ChangeMe!ProdPassw0rd123",
        cors_origins=["https://audit.example.gov.cn"],
        llm_provider="openai", deepseek_api_key="",
    )
    assert s.llm_auto_fallback_to_mock is False


def test_dev_keeps_mock_fallback() -> None:
    from app.core.config import Settings

    s = Settings(env="development", debug=True)
    assert s.llm_auto_fallback_to_mock is True
```

Run: `.venv/Scripts/python.exe -m pytest tests/test_llm_provenance.py tests/test_core.py -q -p no:cacheprovider`
Expected: PASS

- [x] **Step 8: 全量门禁 + 提交**

```bash
.venv/Scripts/python.exe -m ruff check app/ tests/ alembic/
.venv/Scripts/python.exe -m mypy app/ --ignore-missing-imports
.venv/Scripts/python.exe -m pytest tests/ -q -p no:cacheprovider -m "not slow"
git add app/ tests/test_llm_provenance.py docs/KNOWN_GAPS.md
git commit -m "fix(llm): 结论来源真实化，生产禁止静默降级到 mock（N16）"
```

Expected: 790+ passed，且 `docs/KNOWN_GAPS.md` 的 N16 状态改为 ✅（部分，剩余在 Task 3）。

---

## Task 2: LLM 输出结构化校验 + 截断可见化

**为什么**：`ai_service.py:591-595` 对模型返回只做 `json.loads` + `.get()`，字段缺失/类型错都照单全收；`:549` 把文档截到 8,000 字却按"已分析完整"呈现。

**Files:**
- Create: `app/services/schemas_ai.py`
- Modify: `app/services/ai_service.py:545-604`
- Test: `tests/test_llm_output_schema.py`

**Interfaces:**
- Consumes: Task 1 的 `LLMManager.last_provider` / `provenance()`
- Produces: `AIAnalysisPayload.model_validate_json(str) -> AIAnalysisPayload`；`payload.issues[i].severity ∈ {high,medium,low}`；`result["truncated"]: bool`

- [x] **Step 1: 写失败测试**

```python
# tests/test_llm_output_schema.py
from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.services.schemas_ai import AIAnalysisPayload


def test_rejects_non_object_json() -> None:
    with pytest.raises(ValidationError):
        AIAnalysisPayload.model_validate_json("[1, 2, 3]")


def test_rejects_unknown_severity() -> None:
    with pytest.raises(ValidationError):
        AIAnalysisPayload.model_validate_json(
            '{"issues": [{"issue": "x", "severity": "catastrophic"}]}'
        )


def test_accepts_minimal_and_normalizes_case() -> None:
    p = AIAnalysisPayload.model_validate_json(
        '{"issues": [{"issue": "白条入账", "severity": "HIGH"}], "summary": "s"}'
    )
    assert p.issues[0].severity == "high"
    assert p.risk_level == "medium"  # 缺省值
```

- [x] **Step 2: 跑测试确认失败**

Run: `.venv/Scripts/python.exe -m pytest tests/test_llm_output_schema.py -q -p no:cacheprovider`
Expected: FAIL — `ModuleNotFoundError: app.services.schemas_ai`

- [x] **Step 3: 定义 schema**

```python
# app/services/schemas_ai.py
"""LLM 分析输出的结构契约。

此前 ai_service 对模型返回只做 json.loads + .get()，字段缺失、severity 拼错、
issues 不是列表都会静默通过，最后被当作审计结论呈现。
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class AIIssue(BaseModel):
    model_config = ConfigDict(extra="ignore")

    issue: str = Field(min_length=2)
    severity: Literal["high", "medium", "low"] = "medium"
    amount: float | None = None
    regulation_basis: str = ""
    category: str = ""
    description: str = ""

    @field_validator("severity", mode="before")
    @classmethod
    def _norm(cls, v: object) -> object:
        return v.lower() if isinstance(v, str) else v


class AIAnalysisPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    issues: list[AIIssue] = Field(default_factory=list)
    summary: str = ""
    risk_level: Literal["high", "medium", "low"] = "medium"

    @field_validator("risk_level", mode="before")
    @classmethod
    def _norm_risk(cls, v: object) -> object:
        return v.lower() if isinstance(v, str) else v
```

- [x] **Step 4: 接入 ai_service 并暴露截断**

`ai_service.py` 解析段替换为：

```python
                from app.services.schemas_ai import AIAnalysisPayload

                parsed = AIAnalysisPayload.model_validate_json(content)
                llm_issues = [i.model_dump() for i in parsed.issues]
                llm_summary = parsed.summary
                llm_risk_level = parsed.risk_level
                llm_succeeded = True
            except (ValidationError, json.JSONDecodeError) as e:
                logger.warning("LLM 返回不符合契约，退回规则引擎: %s", e)
                llm_succeeded = False
```

再改 `app/services/ai_service.py:549`。当前它是：

```python
        truncated = text[:8000] if len(text) > 8000 else text
```

改为引入模块常量与一个不复名变量（`truncated` 继续表示截断后的文本）：

```python
        is_truncated = len(text) > _MAX_LLM_CHARS
        truncated = text[:_MAX_LLM_CHARS] if is_truncated else text
        if is_truncated:
            # 长文档只喂了前 8000 字，结论不能声称"已分析全文"
            logger.info("LLM 输入被截断: %d → %d 字符", len(text), _MAX_LLM_CHARS)
```

并在文件级常量区加 `_MAX_LLM_CHARS = 8000`（放在 `_rule_based_analyze` 定义之前的常量段），
同时把 Task 1 里 `result["provenance"]["truncated"]` 的字面量 `8000` 换成 `_MAX_LLM_CHARS`，
并新增 `result["truncated"] = is_truncated` 供只读旧字段名的调用方使用。

- [x] **Step 5: 加一条端到端断言**

```python
def test_ai_analysis_marks_truncation(client, auth_headers) -> None:
    """长文档必须标记 truncated，否则审计员会以为结论覆盖全文。"""
    long_text = "白条入账" + ("填充" * 6000)
    r = client.post("/api/v1/analysis/document", json={"text": long_text}, headers=auth_headers)
    assert r.status_code == 200, r.text[:200]
    data = r.json()["data"]
    assert data["provenance"]["truncated"] is True
    assert data["source"] in {"rule_engine", "llm", "hybrid"}
```

Run: `.venv/Scripts/python.exe -m pytest tests/test_llm_output_schema.py tests/test_analysis_service.py -q -p no:cacheprovider`
Expected: PASS（若端点名不同，以 `app/api/analysis.py` 实际路径为准，先 `grep -n "@router" app/api/analysis.py`）

- [x] **Step 6: 全量门禁 + 提交**

同 Task 1 Step 8，提交信息 `fix(ai): LLM 输出结构契约与截断可见化`。

---

## Task 3: 审计结论落库（终结"重启即失效"）

**为什么**：`bid_review.py:52-56,706,779,780` 等 11 个模块级 dict 是事实上的结论存储；`workers=1` 只是把它遮住。重启/崩溃后围标结论、取证记录全部消失，而审计证据必须可追溯。

**Files:**
- Create: `app/infrastructure/audit_models.py`、`app/services/finding_service.py`
- Create: `alembic/versions/2026_10_18_audit_trust_tables.py`
- Modify: `alembic/env.py`（import 新模型）、`app/api/bid_review.py`（三类结论改写库）
- Test: `tests/test_finding_persistence.py`

**Interfaces:**
- Produces：表 `audit_findings(id, project_id, module, kind, severity, title, detail_json, source, llm_provider, created_by, created_at)`；
  `record_findings(session, *, project_id, module, kind, items, source_meta, user_id) -> list[str]`、
  `list_findings(session, *, project_id=None, module=None, limit=100) -> list[AuditFinding]`

- [x] **Step 1: 写失败测试**

```python
# tests/test_finding_persistence.py
from __future__ import annotations

from app.core.container import get_container
from app.services.finding_service import list_findings, record_findings


async def test_findings_survive_session_and_are_queryable() -> None:
    project = "11111111-1111-1111-1111-111111111111"
    async with get_container().database().transaction() as session:
        ids = await record_findings(
            session,
            project_id=project,
            module="bid_review",
            kind="collusion",
            items=[{"issue": "围标串标", "severity": "high", "source": "rule_engine"}],
            source_meta={"llm_provider": "none"},
            user_id="00000000-0000-0000-0000-000000000001",
        )
    assert len(ids) == 1

    async with get_container().database().session() as session:
        rows = await list_findings(session, project_id=project, module="bid_review")
    assert [r.title for r in rows] == ["围标串标"]
    assert rows[0].severity == "high"
    assert rows[0].source == "rule_engine"
```

- [x] **Step 2: 跑测试确认失败**

Run: `.venv/Scripts/python.exe -m pytest tests/test_finding_persistence.py -q -p no:cacheprovider`
Expected: FAIL — `ModuleNotFoundError: app.services.finding_service`

- [x] **Step 3: 定义模型**

```python
# app/infrastructure/audit_models.py
"""审计结论与审计轨迹的持久化模型。

与 app/infrastructure/models.py 分文件：那个文件已 700+ 行，且这两张表写多读少、
生命周期独立。注意二者必须共用 app.infrastructure.database.Base，
并在 alembic/env.py 里显式 import 才会进入迁移元数据。
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.database import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _utcnow() -> datetime:
    return datetime.now(UTC)


class AuditFinding(Base):
    __tablename__ = "audit_findings"
    __table_args__ = (
        Index("ix_findings_project_module", "project_id", "module"),
        Index("ix_findings_created_at", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    module: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(40), default="issue")
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    severity: Mapped[str] = mapped_column(String(10), default="medium", index=True)
    detail_json: Mapped[str] = mapped_column(Text, default="{}")
    # 真实来源：rule_engine / llm / hybrid / mock，不允许伪造
    source: Mapped[str] = mapped_column(String(20), default="rule_engine")
    llm_provider: Mapped[str] = mapped_column(String(20), default="none")
    reviewed: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    created_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, index=True)
```

- [x] **Step 4: 写服务层**

```python
# app/services/finding_service.py
from __future__ import annotations

import json
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.audit_models import AuditFinding


async def record_findings(
    session: AsyncSession,
    *,
    project_id: str,
    module: str,
    kind: str,
    items: list[dict[str, Any]],
    source_meta: dict[str, Any] | None = None,
    user_id: str | None = None,
) -> list[str]:
    """把一次分析的结论落库。空 title 的条目直接丢弃，不静默写入垃圾行。"""
    meta = source_meta or {}
    ids: list[str] = []
    for item in items:
        title = str(item.get("issue") or item.get("title") or "").strip()
        if not title:
            continue
        row = AuditFinding(
            project_id=project_id,
            module=module,
            kind=kind,
            title=title[:300],
            severity=str(item.get("severity") or "medium").lower()[:10],
            detail_json=json.dumps(item, ensure_ascii=False),
            source=str(item.get("source") or meta.get("source") or "rule_engine")[:20],
            llm_provider=str(meta.get("llm_provider") or "none")[:20],
            created_by=user_id,
        )
        session.add(row)
        await session.flush()
        ids.append(row.id)
    return ids


async def list_findings(
    session: AsyncSession,
    *,
    project_id: str | None = None,
    module: str | None = None,
    limit: int = 100,
) -> list[AuditFinding]:
    stmt = select(AuditFinding).order_by(AuditFinding.created_at.desc()).limit(min(limit, 500))
    if project_id:
        stmt = stmt.where(AuditFinding.project_id == project_id)
    if module:
        stmt = stmt.where(AuditFinding.module == module)
    return list((await session.scalars(stmt)).all())
```

- [x] **Step 5: 生成并检查迁移**

```bash
DATABASE_URL="sqlite+aiosqlite:///C:/Users/admin/backups/_mig_dev.db" .venv/Scripts/python.exe -X utf8 -m alembic revision --autogenerate -m "audit trust tables"
.venv/Scripts/python.exe -X utf8 -m alembic upgrade head
```
Expected: 生成的迁移含 `op.create_table('audit_findings'...)`；若 autogenerate 看不到新表，先确认 `alembic/env.py` 已 `import app.infrastructure.audit_models  # noqa: F401`。

- [x] **Step 6: 把 bid_review 的三类结论改为写库**

`app/api/bid_review.py` 中 `_collusion_records` / `_compliance_records` / `_detection_results` 的写入点替换为
`await record_findings(session, project_id=..., module="bid_review", kind="collusion|compliance|detection", items=..., source_meta={"source": "rule_engine", "llm_provider": "none"}, user_id=user["id"])`；

先枚举全部写入点，逐点替换（不要凭记忆改）：

```bash
grep -n "_collusion_records\[\|_compliance_records\[\|_detection_results\[" app/api/bid_review.py
```

每个 `_<dict>[rid] = <payload>` 形式对应一次 `record_findings(...)`：`project_id` 取该端点请求体/路径里已有的项目标识，`items` 取 `<payload>` 中的 `issues`/`results` 列表（若该 payload 没有列表字段，就把整个 dict 作为单条 `items=[{"issue": <它的标题字段>, "severity": <它的严重度字段>, ...}]` 传入），`kind` 按字典名映射 `collusion|compliance|detection`。
读取点用 `list_findings`。字典保留为**只读缓存**并在提交说明里注明；一个任务内不要迁完全部 11 个 dict（其余留给 Phase 2）。

- [x] **Step 7: 回归测试**

```python
def test_findings_endpoint_lists_persisted_rows(client, auth_headers) -> None:
    r = client.get("/api/v1/findings?module=bid_review", headers=auth_headers)
    assert r.status_code == 200, r.text[:200]
    assert isinstance(r.json()["data"]["items"], list)
```

Run: `.venv/Scripts/python.exe -m pytest tests/test_finding_persistence.py tests/test_bid_collusion_algorithms.py -q -p no:cacheprovider`
Expected: PASS

- [x] **Step 8: 全量门禁 + 提交**

提交信息 `feat(db): 审计结论落库，取代进程内存存储（P1 内存态风险）`。

---

## Task 4: 防篡改审计链落库 + 校验 CLI

**为什么**：`app/security/audit.py` 有 SHA-256 + `prev_hash` + HMAC 实现但几乎死代码（`AuditLogger.default()` 用 `secret=""`、只有 `InMemorySink`、`verify_hash_chain` 0 调用点）；真正生效的 `app/core/audit_log.py:115-136` 写明文 JSONL，**无任何防篡改**。政府审计场景"日志不可篡改"是合规硬要求。

**Files:**
- Modify: `app/infrastructure/audit_models.py`（加 `AuditEvent`）
- Create: `app/services/chain_audit.py`、`scripts/verify_audit_chain.py`、`app/api/audit_events.py`
- Modify: `app/core/audit_log.py:115-136`、`app/api/auth.py:125` 附近吞异常处
- Test: `tests/test_audit_chain.py`

**Interfaces:**
- Produces：表 `audit_events(seq PK, ts, action, user_id, username, resource, path, method, status_code, payload_json, prev_hash, hash)`；
  `ChainAuditLogger(secret: str | None = None)`、
  `await log.log(session, *, action, user_id=None, username=None, resource="", path="", method="", status_code=200, payload=None) -> int`（返回 seq）、
  `await verify_chain(session, secret: str | None = None) -> ChainReport`（`ok: bool, broken_at: int | None, total: int`，带 `.to_dict()`）

- [x] **Step 1: 写失败测试**

```python
# tests/test_audit_chain.py
from __future__ import annotations

from app.core.container import get_container
from app.services.chain_audit import ChainAuditLogger, verify_chain


@pytest.fixture(autouse=True)
async def _clean_audit_events() -> None:
    """audit_events 是全局表；不清理会让我们对 total 的断言依赖用例执行顺序。"""
    from sqlalchemy import delete

    from app.infrastructure.audit_models import AuditEvent

    async with get_container().database().transaction() as session:
        await session.execute(delete(AuditEvent))


async def test_chain_links_and_verifies() -> None:
    log = ChainAuditLogger(secret="unit-test-secret")
    async with get_container().database().transaction() as session:
        await log.log(session, action="login", user_id="u1", username="t", resource="auth")
        await log.log(session, action="logout", user_id="u1", username="t", resource="auth")

    async with get_container().database().session() as session:
        report = await verify_chain(session, secret="unit-test-secret")
    assert report.ok is True, report
    assert report.total == 2


async def test_tampering_is_detected() -> None:
    log = ChainAuditLogger(secret="unit-test-secret")
    async with get_container().database().transaction() as session:
        await log.log(session, action="login", user_id="u1", username="t", resource="auth")
        await log.log(session, action="mfa_enable", user_id="u1", username="t", resource="auth")

    from sqlalchemy import update
    from app.infrastructure.audit_models import AuditEvent

    async with get_container().database().transaction() as session:
        await session.execute(
            update(AuditEvent).where(AuditEvent.action == "mfa_enable").values(username="attacker")
        )

    async with get_container().database().session() as session:
        report = await verify_chain(session, secret="unit-test-secret")
    assert report.ok is False
    assert report.broken_at is not None
```

- [x] **Step 2: 跑测试确认失败**

Run: `.venv/Scripts/python.exe -m pytest tests/test_audit_chain.py -q -p no:cacheprovider`
Expected: FAIL — `ModuleNotFoundError: app.services.chain_audit`

- [x] **Step 3: 模型与链实现**

`audit_models.py` 追加：

```python
class AuditEvent(Base):
    __tablename__ = "audit_events"

    seq: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, index=True)
    action: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    user_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    username: Mapped[str | None] = mapped_column(String(100), nullable=True)
    resource: Mapped[str] = mapped_column(String(200), default="")
    path: Mapped[str] = mapped_column(String(300), default="")
    method: Mapped[str] = mapped_column(String(10), default="")
    status_code: Mapped[int] = mapped_column(Integer, default=200)
    payload_json: Mapped[str] = mapped_column(Text, default="{}")
    prev_hash: Mapped[str] = mapped_column(String(64), default="")
    hash: Mapped[str] = mapped_column(String(64), nullable=False)
```

注意：`AuditEvent` 用到 `Integer`，要把它补进本文件顶部的 `from sqlalchemy import ...` 一行（Task 3 建文件时还没有）。SQLite 下 `seq` 用 `INTEGER PRIMARY KEY AUTOINCREMENT` 语义由 SQLAlchemy 自动处理。

`app/services/chain_audit.py` 完整实现：

```python
"""防篡改审计链：SHA-256 + prev_hash + HMAC（docs/KNOWN_GAPS.md P1-1）。

app/security/audit.py 早就有同等实现，但它的 AuditLogger.default() 用
secret=""、只挂 InMemorySink、verify_hash_chain 零调用点，等于死代码；
真正在写入路径上的 app/core/audit_log.py 只是明文 JSONL，没有任何完整性保护。
本模块把链式哈希接进实际写入路径并落库。
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
from dataclasses import dataclass
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.infrastructure.audit_models import AuditEvent

# 进程内串行：seq 自增与 prev_hash 依赖"上一条"，并发写会分叉出两条链。
# 当前 main.py:481 固定 workers=1（SQLite），进程锁即足够；若将来放开多进程，
# 必须把这里换成数据库级建议锁（PG 已有 pg_advisory_lock 先例，见 alembic/env.py）。
_LOCK = asyncio.Lock()


def _row_hash(row: AuditEvent, secret: str) -> str:
    body = "|".join([
        str(row.seq), row.ts.isoformat(), row.action, row.user_id or "",
        row.username or "", row.resource, row.path, row.method,
        str(row.status_code), row.payload_json, row.prev_hash,
    ])
    return hmac.new(secret.encode(), body.encode("utf-8"), hashlib.sha256).hexdigest()


@dataclass(frozen=True)
class ChainReport:
    ok: bool
    broken_at: int | None
    total: int

    def to_dict(self) -> dict[str, Any]:
        return {"ok": self.ok, "broken_at": self.broken_at, "total": self.total}


class ChainAuditLogger:
    def __init__(self, secret: str | None = None) -> None:
        self._secret = secret or get_settings().secret_key
        if not self._secret:
            raise ValueError("审计链密钥不能为空，否则 HMAC 形同虚设")

    async def log(
        self,
        session: AsyncSession,
        *,
        action: str,
        user_id: str | None = None,
        username: str | None = None,
        resource: str = "",
        path: str = "",
        method: str = "",
        status_code: int = 200,
        payload: dict[str, Any] | None = None,
    ) -> int:
        async with _LOCK:
            prev = (await session.scalars(
                select(AuditEvent).order_by(AuditEvent.seq.desc()).limit(1)
            )).one_or_none()
            row = AuditEvent(
                action=action, user_id=user_id, username=username,
                resource=resource, path=path, method=method,
                status_code=status_code,
                payload_json=json.dumps(payload or {}, ensure_ascii=False),
                prev_hash=prev.hash if prev else "",
            )
            session.add(row)
            await session.flush()          # 拿到自增 seq 与 ts 默认值
            row.hash = _row_hash(row, self._secret)
            await session.flush()
            return row.seq

    async def purge(self, session: AsyncSession) -> None:  # 仅测试用
        await session.execute(delete(AuditEvent))


async def verify_chain(session: AsyncSession, secret: str | None = None) -> ChainReport:
    """全量重算校验：prev_hash 连续性 + 每行 HMAC。"""
    key = secret or get_settings().secret_key
    rows = list((await session.scalars(
        select(AuditEvent).order_by(AuditEvent.seq.asc())
    )).all())
    expected_prev = ""
    for row in rows:
        if row.prev_hash != expected_prev or _row_hash(row, key) != row.hash:
            return ChainReport(ok=False, broken_at=row.seq, total=len(rows))
        expected_prev = row.hash
    return ChainReport(ok=True, broken_at=None, total=len(rows))
```

密钥来源是 `settings.secret_key`（生产已有 fail-close 长度与弱模式校验），**不再出现 `secret=""`**。测试与 CLI 可显式传 secret，避免依赖环境。

- [x] **Step 4: 把现有写入路径接上，并去掉吞异常**

`app/core/audit_log.py` 的 `flush()` 改为委托 `ChainAuditLogger` 写库，JSONL 变成可选镜像（`settings.audit_log_jsonl_mirror: bool = False`，默认关，避免同一事件两份真相）。`app/api/auth.py` 中 4 处 `except Exception: pass` 的审计写入改为：失败记 `logger.error` 并在响应头加 `X-Audit-Warning: degraded`（不阻断登录，但绝不静默）。

- [x] **Step 5: 查询端点与 CLI**

`app/api/audit_events.py`：`GET /api/v1/audit-events?limit=&action=`（`require_action(Resource.SYSTEM, Action.READ)`）+ `POST /api/v1/audit-events/verify`（admin，返回 `ChainReport`）。在 `app/api/v1/router.py` 的 `_route_modules` 注册（注意注册失败是静默 fail-open，属 N-待修项，本任务顺带把它改成启动失败）。

`scripts/verify_audit_chain.py`：连接 `settings.database_url`，打印 `total/ok/broken_at`，非零退出码表示校验失败——供合规检查与 CI 使用。

- [x] **Step 6: 迁移与端到端验证**

```bash
DATABASE_URL="sqlite+aiosqlite:///C:/Users/admin/backups/_mig_audit.db" .venv/Scripts/python.exe -X utf8 -m alembic revision --autogenerate -m "audit events chain"
DATABASE_URL="sqlite+aiosqlite:///C:/Users/admin/backups/_mig_audit.db" .venv/Scripts/python.exe -X utf8 -m alembic upgrade head
.venv/Scripts/python.exe -X utf8 -m pytest tests/test_audit_chain.py tests/test_security.py -q -p no:cacheprovider
```
Expected: 两条测试全绿；`verify_chain` 对未篡改链返回 ok=True。

- [x] **Step 7: 全量门禁 + 提交**

提交信息 `feat(audit): 防篡改审计哈希链落库并提供离线校验（P1-1）`。

---

## Task 5: 正式报告必须基于已批准证据

**为什么**：底稿有 `draft → in_review → approved` 状态机（`app/api/workpapers.py:412-479`），但报告生成不校验证据/底稿是否已批准——错误结论可以直接印成正式文书。

**Files:**
- Create: `app/services/report_gate.py`
- Modify: `app/reports/builder.py`、`app/api/report_v2.py`
- Test: `tests/test_report_approval_gate.py`

**Interfaces:**
- Consumes: Task 3 的 `AuditFinding.reviewed`、底稿状态
- Produces: `assert_reportable(session, project_id) -> None`（不满足则抛 `AppError` 子类，HTTP 409）

- [x] **Step 1: 写失败测试**

```python
# tests/test_report_approval_gate.py
from __future__ import annotations

import pytest

from app.core.exceptions import AppError
from app.core.container import get_container
from app.services.report_gate import assert_reportable


async def test_report_blocked_until_findings_reviewed() -> None:
    project = "22222222-2222-2222-2222-222222222222"
    from app.services.finding_service import record_findings

    async with get_container().database().transaction() as session:
        await record_findings(
            session, project_id=project, module="audit", kind="issue",
            items=[{"issue": "未批先建", "severity": "high", "source": "rule_engine"}],
        )
    async with get_container().database().session() as session:
        with pytest.raises(AppError) as exc:
            await assert_reportable(session, project_id=project)
    assert exc.value.status_code == 409
```

- [x] **Step 2: 跑测试确认失败**

Run: `.venv/Scripts/python.exe -m pytest tests/test_report_approval_gate.py -q -p no:cacheprovider`
Expected: FAIL — `ModuleNotFoundError: app.services.report_gate`

- [x] **Step 3: 实现门禁**

```python
# app/services/report_gate.py
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import conflict
from app.infrastructure.audit_models import AuditFinding


async def assert_reportable(session: AsyncSession, *, project_id: str) -> None:
    """正式报告前置条件：本项目所有 high 结论必须已被人工复核。

    AI/规则给出的结论不能未经人工确认就进入对外文书。
    """
    total, reviewed = (await session.execute(
        select(
            func.count(),
            func.count().filter(AuditFinding.reviewed.is_(True)),
        ).where(AuditFinding.project_id == project_id, AuditFinding.severity == "high")
    )).one()
    if total and reviewed < total:
        raise conflict(
            f"存在 {total - reviewed} 条高危结论未经复核，不能生成正式报告",
            details={"high_total": total, "high_reviewed": reviewed},
        )
```

（已核对：`conflict()` 工厂在 `app/core/errors.py:42`，返回 `app/core/exceptions.py:68` 的 `ConflictError`，其 `status_code=409`；`AppError` 由 ErrorBoundary 统一转成 `{code,message,data}` 响应。）

- [x] **Step 4: 在生成路径调用**

`app/api/report_v2.py` 生成正式报告端点里，构造文档前 `await assert_reportable(session, project_id=project_id)`。底稿类文书不拦（审计过程中要能出草稿）。

- [x] **Step 5: 加正向用例并跑绿**

```python
async def test_report_allowed_after_review() -> None:
    """把 high 结论标记为已复核后，门禁必须放行。"""
    project = "33333333-3333-3333-3333-333333333333"
    from sqlalchemy import update

    from app.infrastructure.audit_models import AuditFinding
    from app.services.finding_service import record_findings

    async with get_container().database().transaction() as session:
        ids = await record_findings(
            session, project_id=project, module="audit", kind="issue",
            items=[{"issue": "未批先建", "severity": "high", "source": "rule_engine"}],
        )
        await session.execute(
            update(AuditFinding).where(AuditFinding.id == ids[0]).values(reviewed=True)
        )

    async with get_container().database().session() as session:
        await assert_reportable(session, project_id=project)  # 不抛异常即为放行
```

Run: `.venv/Scripts/python.exe -m pytest tests/test_report_approval_gate.py -q -p no:cacheprovider`
Expected: PASS（两条用例）

- [x] **Step 6: 全量门禁 + 提交**

提交信息 `feat(report): 正式报告必须基于已复核的高危结论`。

---

## 后续阶段（本计划不展开，各写一份同规格计划）

**Phase 2 · 可用性**：文档解析走 `asyncio.to_thread` 或独立 worker（P2-1，现在一份 40 页 PDF 冻结全站）；向量索引重建 + embedding/检索失败改显式报错（N15）；`bid_review` 余下 8 个内存 dict 落库；`workers` 依 `settings.is_sqlite` 决定。
验收：并发 20 份文档解析期间 `/readyz` P99 < 200ms；`./data/chroma` 向量数 = 语料条目数；重启后结论可查。

**Phase 3 · 可维护性**：`require_admin` 覆盖率从 13% 按资源归档到 `require_action`；补角色授予（成员管理端点）否则 `auditor` 档形同虚设；`is_owner_or_admin` 落地做数据归属隔离；拆 `data_collector.py`(2,028) / `bid_collusion.py`(2,045)；删 57 个不可达模块（11,090 行）；清 765 处 `R<数字>` 注释。
验收：`mypy` 债务清单从 74 个模块降到 <30；`ruff` 打开 BLE/ANN/C90 后 `app/` 归零。

**Phase 4 · 工程与交付**：`.git/hooks` 重建（需 ASCII 路径或改用绝对 LF 包装脚本）+ `pre-commit run --all-files` 建立 `ruff format` 基线；建私有远端 + CI 首跑（当前 CI 从未真正跑过）；NAS 第三副本；`vitest` 16 红修完并纳入阻断；前端 i18n 接入剩余 43 个组件。
验收：CI 10 个 job 全绿一次；`npm run test` 0 失败。

---

## 完成定义（整个 Phase 1）

1. `pytest tests/ -m "not slow"` 全绿且新增测试 ≥ 25 条（当前基线 790）。
2. `ruff check app/ tests/ alembic/` = 0，`mypy app/` = exit 0。
3. 全新空库执行 `alembic upgrade head` → 表数 ≥ 15（13 + `audit_findings` + `audit_events`），`alembic check` exit 0，`alembic downgrade base` 可用。
4. `python scripts/verify_audit_chain.py` 对正常链 exit 0；人工改一行 `audit_events.username` 后 exit ≠ 0 且指出断裂 seq。
5. 在无 API key 的 `ENV=production` 下启动，`LLM_PROVIDER=openai` 时**拒绝启动并给出可读原因**（不再静默 mock）。
6. 未复核的 high 结论存在时，正式报告端点返回 409；标记复核后返回 200。
7. `docs/KNOWN_GAPS.md` 中 N16、P1-1、内存态存储三项状态更新为 ✅ 并附上述实测证据。

---

## Phase 1 完成状态（2026-10-19 实测）

五个任务全部落地并各自经过一次实现评审 + 一轮以上修复；整枝终审又给出 20 条
MUST-FIX，分两批（批1 F1–F6 / 批2 G1–G7）全部关闭。区间 `f69c4b4..535b158` 共 44 条提交。

控制器本人复核（不是转录 agent 的话）：

| 完成定义 | 结果 | 实测数字 |
|---|---|---|
| 1 全绿且新增 ≥25 条 | 达成 | `pytest -m "not slow"` **1095 passed / 7 deselected / 0 failed**（起点 790 → +305） |
| 2 ruff 0 / mypy exit 0 | 达成 | ruff `All checks passed!`；mypy `no issues in 269 source files` |
| 3 空库 upgrade head ≥15 表 / check 0 / downgrade base 可用 | 达成 | 15 张域表 + `alembic_version`，54 索引；`downgrade base` 回到空库；往返重复一次 |
| 4 CLI 正常 0 / 篡改非 0 并点名 seq | 达成 | 四种状态实测 `0/1/2/3`，`--allow-empty` → 0；新增"链必须从 seq=1 起"，擦库重长不再被读成完整 |
| 5 生产缺 key 拒绝启动 | 达成 | 实测 `python -m uvicorn app.main:app` 在**绑端口之前**退出（非 0），原因点名 `DEEPSEEK_API_KEY`/`LLM_PROVIDER`；空白值与过短值同样拒 |
| 6 未复核高危 409，复核后 200 | 达成 | `from-project` 与 `finalize` 各测；批准走 `POST /api/v1/findings/{id}/review`（`auditor` 403，不许自批，admin 也不例外），并落 `reviewed_by`/`reviewed_at` + 链上一行 |
| 7 KNOWN_GAPS 三项标 ✅ 附证据 | 部分 | N16 ✅、P1-1 ✅ 与实测一致；原计划点名的"内存态存储"这一行当时**根本不存在**（终审查出，现已补：只迁走 3 个 dict，`_compliance_results`/`_full_review_records`/`_reports`/`_bid_documents`/`_batch_results` 仍以内存为准，状态 ⏳ Phase 2） |

本阶段刻意没有做的事，都记在 KNOWN_GAPS：PostgreSQL 全程未实测（本机无实例，链号/截断/
`COUNT(*) FILTER` 在 PG 上的行为是推理）；报告正文仍不引用 `audit_findings`（门禁与文书读两套
事实，N52/N55）；`reviewer` 角色没有授予入口，所以 `(DATA, APPROVE)` 实际只有 admin/superadmin
能用（N51c）；按底稿/证据状态建门禁需要 `reports.work_paper_id` 的写入方，属 Phase 2。
