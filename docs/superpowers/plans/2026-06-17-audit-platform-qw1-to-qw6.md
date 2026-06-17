# 审计平台 Quick Win 1-6 实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在 1-2 周内落地 6 个 Quick Win，使 `e:\audit` 在仓库卫生、CI 一致性、数据库演进、流式 AI 协议、DB 驱动管理、API 域文档化上达到工程化基线。

**Architecture:** 渐进式重构 + TDD 先行 + 小步提交。每个 QW 独立可验证、可回滚。

**Tech Stack:** Python 3.11+, FastAPI, SQLAlchemy 2.0 async, Alembic 1.13+, pytest 8, GitHub Actions, Markdown 文档生成。

---

## 全局前置（Pre-Task）

- [ ] **G-0：创建 worktree 隔离工作区**

```bash
cd e:\audit
git worktree add ../audit-qw-workspace -b feature/audit-qw-1-to-6
cd ../audit-qw-workspace
```

- [ ] **G-1：确认基线测试通过**

```bash
pytest tests/ -q --tb=no
```
预期：所有现存测试通过；记录通过数 `N` 用于后续对比。

- [ ] **G-2：建立 TodoWrite 跟踪**

创建 6 个 QW 各为独立 todo 项。

---

## QW-1：仓库卫生清理

**Files:**
- Modify: `e:\audit\.gitignore`
- Create: `e:\audit\docs\REPO_HYGIENE.md`
- Remove: 详见 §11.5 仓库卫生清理清单

### Task 1.1：扩展 .gitignore

**Files:**
- Modify: `e:\audit\.gitignore`

- [ ] **Step 1：在 .gitignore 追加运行时产物规则**

在 `e:\audit\.gitignore` 末尾追加：

```gitignore
# Runtime & ephemeral artifacts (QW-1)
data/.secret_key
data/.startup_report
data/audit.db-shm
data/audit.db-wal
data/uvicorn*.err
data/uvicorn*.out
data/uvicorn_r*.out
data/perf_report_*.json
data/r*_*_output*.txt
data/r*_*_output_v*.txt
data/r*_deliverables.json
data/r*_perf_report.json
data/r*_stability_report.json
data/frontend_sdk/
data/lora_dryrun/
!data/sft/.gitkeep
!data/lora_dryrun/.gitkeep

# Scattered root scripts
test_out*.txt
test_final.txt
test_phase1_*.txt
verify_e2e_output.txt
```

- [ ] **Step 2：从 git 索引移除已入库文件（保留工作区文件由开发者清理）**

```bash
cd e:\audit
git rm --cached -r data/uvicorn*.err data/uvicorn*.out data/uvicorn_r*.out data/perf_report_*.json data/r*_*_output*.txt data/r*_deliverables.json data/r*_perf_report.json data/r*_stability_report.json 2>/dev/null || true
git rm --cached data/.secret_key data/.startup_report data/audit.db-shm data/audit.db-wal 2>/dev/null || true
```

- [ ] **Step 3：提交**

```bash
git add .gitignore
git commit -m "chore(repo): ignore runtime artifacts and scattered test outputs (QW-1)"
```

### Task 1.2：迁移散落测试与诊断脚本

**Files:**
- Move: `e:\audit\test_*.py` → `e:\audit\tests\legacy\`
- Move: `e:\audit\verify_*.py` → `e:\audit\scripts\verify\`
- Move: `e:\audit\diagnose_login.py` → `e:\audit\scripts\diag\diagnose_login.py`
- Delete: `e:\audit\_syntax_check.py`, `e:\audit\_validate_syntax.py`, `e:\audit\test_out*.txt`, `e:\audit\test_final.txt`, `e:\audit\test_phase1_*.txt`

- [ ] **Step 1：建立目标目录**

```bash
mkdir -p tests/legacy scripts/verify scripts/diag
```

- [ ] **Step 2：移动文件**

```bash
cd e:\audit
git mv test_api.py tests/legacy/test_api_root.py 2>/dev/null || true
git mv test_analyze.py tests/legacy/test_analyze_root.py 2>/dev/null || true
git mv tests_e2e_audit.py tests/legacy/test_e2e_audit_root.py 2>/dev/null || true
git mv tests_e2e_r18_r20.py tests/legacy/test_e2e_r18_r20_root.py 2>/dev/null || true
git mv verify_e2e.py scripts/verify/verify_e2e.py 2>/dev/null || true
git mv verify_integration.py scripts/verify/verify_integration.py 2>/dev/null || true
git mv diagnose_login.py scripts/diag/diagnose_login.py 2>/dev/null || true
git rm _syntax_check.py _validate_syntax.py 2>/dev/null || true
git rm test_out*.txt test_final.txt test_phase1_clean.txt test_phase1_output.txt 2>/dev/null || true
```

- [ ] **Step 3：建立 `tests/legacy/__init__.py` 空文件**

```bash
touch tests/legacy/__init__.py
```

- [ ] **Step 4：提交**

```bash
git add -A
git commit -m "chore(repo): relocate scattered tests and diagnostic scripts (QW-1.2)"
```

### Task 1.3：编写 REPO_HYGIENE.md

**Files:**
- Create: `e:\audit\docs\REPO_HYGIENE.md`

- [ ] **Step 1：写入文档**

```markdown
# 仓库卫生规范（REPO_HYGIENE）

> 版本：2026-06-17 | 维护：平台组 | 来源：QW-1

## 原则

仓库只保留**可演进、可复现、可分发**的资产。任何运行时产物、临时输出、调试脚本不入库。

## 强制 gitignore 项

- `data/` 下所有运行产物（DB WAL、uvicorn 日志、性能报告、临时输出）
- 顶层散落的 `test_out*.txt` / `test_final.txt` / `test_phase1_*.txt`
- 顶层散落的诊断/验证脚本（已迁入 `scripts/diag/` 与 `scripts/verify/`）

## 测试组织

- **业务测试**：`tests/`
- **回归/历史测试**：`tests/legacy/`
- **验证脚本**：`scripts/verify/`
- **诊断脚本**：`scripts/diag/`

## 资源库

- 法规/案例/方法：保留在 `资源收集/`
- 生成的 TypeScript SDK：`.gitignore`（CI 再生成）

## CI 检查

- 任何 `data/uvicorn*.err` / `data/r*_output*.txt` / 顶层散落脚本被 `git add` 时，CI 应阻断（建议在 `main-ci.yml` 增加 `git diff --staged --name-only | grep -E '(data/uvicorn|data/r.*_output|test_out.*\.txt)'` 步骤）。
```

- [ ] **Step 2：提交**

```bash
git add docs/REPO_HYGIENE.md
git commit -m "docs: add REPO_HYGIENE.md (QW-1.3)"
```

### QW-1 验证

- [ ] **V-1**：`git status` 干净；`git log --oneline -3` 含上述 3 个 commit
- [ ] **V-2**：`pytest tests/ -q --tb=no` 通过数 = 基线 `N`
- [ ] **V-3**：`data/.secret_key` 不在 `git ls-files` 中

```bash
git ls-files | grep -E "(uvicorn|\.secret_key|test_out.*\.txt)" || echo "CLEAN"
```

预期输出：`CLEAN`

---

## QW-2：CI 入口收敛

**Files:**
- Modify: `e:\audit\.github\workflows\ci.yml`
- Modify: `e:\audit\.github\workflows\test.yml`
- Modify: `e:\audit\.github\workflows\main-ci.yml`

### Task 2.1：统一 trigger 规则

- [ ] **Step 1：删除 ci.yml 的冗余 trigger**

读取 `e:\audit\.github\workflows\ci.yml`，将 `on:` 部分统一为：

```yaml
on:
  push:
    branches: [main, develop]
  pull_request:
    branches: [main, develop]
```

- [ ] **Step 2：删除 test.yml 与 ci.yml 的功能重叠（保留 ci.yml，删除 test.yml）**

```bash
cd e:\audit
git rm .github/workflows/test.yml
```

> 评估：若 test.yml 含独有步骤，需先合并到 ci.yml 再删除。

- [ ] **Step 3：提交**

```bash
git add .github/workflows/ci.yml .github/workflows/main-ci.yml
git rm .github/workflows/test.yml 2>/dev/null
git commit -m "ci: consolidate workflow triggers; remove overlapping test.yml (QW-2)"
```

### Task 2.2：CI 阻断仓库卫生违例

**Files:**
- Modify: `e:\audit\.github\workflows\ci.yml`

- [ ] **Step 1：在 ci.yml 的 lint job 之后新增 hygiene job**

```yaml
  repo-hygiene:
    name: Repository Hygiene
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0
      - name: Block runtime artifacts in staged changes
        run: |
          STAGED=$(git diff --staged --name-only 2>/dev/null || true)
          echo "$STAGED" | grep -E "^(data/uvicorn|data/r.*_output|test_out.*\.txt|verify_.*\.py$|_syntax_check|_validate_syntax)" && {
            echo "::error::Repository hygiene violation: runtime/script files should not be committed"
            exit 1
          } || echo "Hygiene OK"
```

- [ ] **Step 2：提交**

```bash
git add .github/workflows/ci.yml
git commit -m "ci: add repo-hygiene guard (QW-2.2)"
```

### QW-2 验证

- [ ] **V-1**：`.github/workflows/` 下仅 `ci.yml` 与 `main-ci.yml`
- [ ] **V-2**：本地模拟：`git add` 一个 `test_out9.txt` 后 `git diff --staged --name-only | grep test_out` 有输出

---

## QW-3：alembic 基础迁移补齐

**Files:**
- Create: `e:\audit\alembic\versions\0001_initial_schema.py`
- Modify: `e:\audit\alembic\env.py`（按需调整 target_metadata）

### Task 3.1：基线快照当前 schema

- [ ] **Step 1：执行基线 dump（dev 数据库）**

```bash
cd e:\audit
alembic current 2>&1 | tee /tmp/alembic_current.txt
```

- [ ] **Step 2：使用 SQLAlchemy autogenerate 生成 initial migration**

```bash
alembic revision --autogenerate -m "0001_initial_schema"
```

> 注意：autogenerate 会把 `init_db.py` 已建的所有表纳入新迁移。生成的迁移 ID 可能非 `0001`，重命名为 `0001_initial_schema.py` 即可。

- [ ] **Step 3：审阅生成的迁移**

打开生成的 `.py` 文件，**逐表核对**列、约束、索引是否与 `app/infrastructure/models.py` 一致。重点检查：
- `users` / `projects` / `evidences` / `work_papers` / `reports` / `rules` / `knowledge_items` / `system_settings` / `outbox_messages` 共 9 张
- 外键约束
- 复合索引

- [ ] **Step 4：本地升级与降级双向测试**

```bash
alembic upgrade head
pytest tests/ -q --tb=no
alembic downgrade base
pytest tests/ -q --tb=no  # 二次确认
```

预期：升级/降级后测试通过数 = 基线 `N`。

- [ ] **Step 5：删除现有 `2026_06_08_r171_postgres_perf` 并合并到 0001 之后**

```bash
ls alembic/versions/
```

若有 Postgres 性能索引迁移，需重排 `down_revision` 让 `0001` 是 base，`0002` 是 perf。

- [ ] **Step 6：提交**

```bash
git add alembic/versions/0001_initial_schema.py
git commit -m "feat(db): alembic initial schema baseline (QW-3)"
```

### QW-3 验证

- [ ] **V-1**：`alembic history` 显示完整链路
- [ ] **V-2**：升级与降级均通过测试套件
- [ ] **V-3**：CI 中 `alembic upgrade head` 步骤顺利执行

---

## QW-4：流式 AI 三通道协议对齐

**Files:**
- Create: `e:\audit\app\realtime\__init__.py`
- Create: `e:\audit\app\realtime\stream_protocol.py`
- Create: `e:\audit\app\realtime\progress.py`
- Create: `e:\audit\app\realtime\__init__.py` 测试
- Modify: `e:\audit\app\api\realtime.py`（改用统一协议）
- Modify: `e:\audit\frontend\src\hooks\useStreamProgress.ts`

### Task 4.1：定义协议枚举与事件 schema

**Files:**
- Create: `e:\audit\app\realtime\stream_protocol.py`

- [ ] **Step 1：写测试**

`e:\audit\tests\test_stream_protocol.py`：

```python
from app.realtime.stream_protocol import StreamChannel, StreamEvent, StreamEventType

def test_stream_event_progress():
    e = StreamEvent(type=StreamEventType.PROGRESS, channel=StreamChannel.AI, progress=0.5, payload={"delta": "x"})
    assert e.type == StreamEventType.PROGRESS
    assert e.progress == 0.5

def test_stream_event_done_carries_final_payload():
    e = StreamEvent(type=StreamEventType.DONE, channel=StreamChannel.AI, payload={"text": "final"})
    assert e.type == StreamEventType.DONE

def test_stream_event_error_has_code():
    e = StreamEvent(type=StreamEventType.ERROR, channel=StreamChannel.AI, error_code="E_TIMEOUT", error_message="timeout")
    assert e.error_code == "E_TIMEOUT"
```

- [ ] **Step 2：实现协议**

`e:\audit\app\realtime\stream_protocol.py`：

```python
"""统一流式事件协议（QW-4）

三通道：progress / done / error。借鉴 audit-manage-platform `*:stream:*` 设计。
"""
from __future__ import annotations
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional


class StreamChannel(str, Enum):
    AI = "ai"
    EXPORT = "export"
    IMPORT = "import"
    WORKFLOW = "workflow"


class StreamEventType(str, Enum):
    PROGRESS = "progress"
    DONE = "done"
    ERROR = "error"


@dataclass
class StreamEvent:
    type: StreamEventType
    channel: StreamChannel
    progress: Optional[float] = None  # 0.0 - 1.0
    payload: dict[str, Any] = field(default_factory=dict)
    error_code: Optional[str] = None
    error_message: Optional[str] = None
    request_id: Optional[str] = None
```

- [ ] **Step 3：运行测试**

```bash
pytest tests/test_stream_protocol.py -v
```
预期：3 passed。

- [ ] **Step 4：提交**

```bash
git add app/realtime/stream_protocol.py tests/test_stream_protocol.py
git commit -m "feat(realtime): unified stream event protocol (QW-4.1)"
```

### Task 4.2：实现进度管理器

**Files:**
- Create: `e:\audit\app\realtime\progress.py`

- [ ] **Step 1：写测试**

`e:\audit\tests\test_stream_progress.py`：

```python
import asyncio
from app.realtime.progress import StreamProgressManager, StreamTimeoutError
from app.realtime.stream_protocol import StreamChannel


async def test_emit_progress_and_done():
    mgr = StreamProgressManager(channel=StreamChannel.AI, timeout_s=5)
    events = []
    async def collect():
        async for e in mgr.subscribe():
            events.append(e)
            if e.type.value == "done":
                break
    task = asyncio.create_task(collect())
    await mgr.emit_progress(0.5, {"delta": "x"})
    await mgr.emit_done({"text": "final"})
    await asyncio.wait_for(task, timeout=2)
    assert len(events) == 2
    assert events[0].type.value == "progress"
    assert events[1].type.value == "done"


async def test_timeout_raises_error():
    mgr = StreamProgressManager(channel=StreamChannel.AI, timeout_s=0.1)
    async for e in mgr.subscribe():
        assert e.type.value == "error"
        assert e.error_code == "E_TIMEOUT"
        break
```

- [ ] **Step 2：实现管理器**

`e:\audit\app\realtime\progress.py`：

```python
"""流式进度管理器（QW-4.2）"""
from __future__ import annotations
import asyncio
import time
from typing import AsyncIterator, Optional
from .stream_protocol import StreamChannel, StreamEvent, StreamEventType


class StreamProgressManager:
    def __init__(self, channel: StreamChannel, timeout_s: float = 120.0, request_id: Optional[str] = None):
        self.channel = channel
        self.timeout_s = timeout_s
        self.request_id = request_id
        self._queue: asyncio.Queue[StreamEvent] = asyncio.Queue()
        self._closed = False

    async def subscribe(self) -> AsyncIterator[StreamEvent]:
        deadline = time.monotonic() + self.timeout_s
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                yield StreamEvent(
                    type=StreamEventType.ERROR,
                    channel=self.channel,
                    error_code="E_TIMEOUT",
                    error_message=f"stream timeout after {self.timeout_s}s",
                    request_id=self.request_id,
                )
                return
            try:
                evt = await asyncio.wait_for(self._queue.get(), timeout=remaining)
            except asyncio.TimeoutError:
                yield StreamEvent(
                    type=StreamEventType.ERROR,
                    channel=self.channel,
                    error_code="E_TIMEOUT",
                    error_message=f"stream timeout after {self.timeout_s}s",
                    request_id=self.request_id,
                )
                return
            yield evt
            if evt.type in (StreamEventType.DONE, StreamEventType.ERROR):
                return

    async def emit_progress(self, progress: float, payload: dict | None = None):
        await self._queue.put(StreamEvent(
            type=StreamEventType.PROGRESS,
            channel=self.channel,
            progress=progress,
            payload=payload or {},
            request_id=self.request_id,
        ))

    async def emit_done(self, payload: dict | None = None):
        await self._queue.put(StreamEvent(
            type=StreamEventType.DONE,
            channel=self.channel,
            payload=payload or {},
            request_id=self.request_id,
        ))

    async def emit_error(self, code: str, message: str):
        await self._queue.put(StreamEvent(
            type=StreamEventType.ERROR,
            channel=self.channel,
            error_code=code,
            error_message=message,
            request_id=self.request_id,
        ))
```

- [ ] **Step 3：运行测试**

```bash
pytest tests/test_stream_progress.py -v
```
预期：2 passed。

- [ ] **Step 4：提交**

```bash
git add app/realtime/progress.py tests/test_stream_progress.py app/realtime/__init__.py
git commit -m "feat(realtime): stream progress manager with timeout (QW-4.2)"
```

### Task 4.3：前端 useStreamProgress hook

**Files:**
- Create: `e:\audit\frontend\src\hooks\useStreamProgress.ts`
- Create: `e:\audit\frontend\src\hooks\useStreamProgress.test.ts`

- [ ] **Step 1：写测试**

`e:\audit\frontend\src\hooks\useStreamProgress.test.ts`：

```typescript
import { renderHook, act } from '@testing-library/react';
import { describe, it, expect, vi } from 'vitest';
import { useStreamProgress } from './useStreamProgress';

describe('useStreamProgress', () => {
  it('handles progress, done, error events', async () => {
    const events = [
      { type: 'progress', channel: 'ai', progress: 0.3, payload: { delta: 'a' } },
      { type: 'progress', channel: 'ai', progress: 0.6, payload: { delta: 'b' } },
      { type: 'done', channel: 'ai', payload: { text: 'final' } },
    ];
    const source = (async function* () { for (const e of events) yield e; })();
    const { result } = renderHook(() => useStreamProgress(source));
    await act(async () => { /* run through async iterator */ });
    expect(result.current.lastEvent?.type).toBe('done');
    expect(result.current.completed).toBe(true);
  });

  it('captures error events', async () => {
    const events = [
      { type: 'error', channel: 'ai', error_code: 'E_TIMEOUT', error_message: 'timeout' },
    ];
    const source = (async function* () { for (const e of events) yield e; })();
    const { result } = renderHook(() => useStreamProgress(source));
    expect(result.current.error).toBeTruthy();
  });
});
```

- [ ] **Step 2：实现 hook**

`e:\audit\frontend\src\hooks\useStreamProgress.ts`：

```typescript
import { useEffect, useState, useRef } from 'react';

export interface StreamEvent<T = unknown> {
  type: 'progress' | 'done' | 'error';
  channel: string;
  progress?: number;
  payload?: T;
  error_code?: string;
  error_message?: string;
  request_id?: string;
}

export interface UseStreamProgress<T = unknown> {
  lastEvent: StreamEvent<T> | null;
  completed: boolean;
  error: { code: string; message: string } | null;
  cancel: () => void;
}

export function useStreamProgress<T = unknown>(source?: AsyncIterable<StreamEvent<T>>): UseStreamProgress<T> {
  const [lastEvent, setLastEvent] = useState<StreamEvent<T> | null>(null);
  const [completed, setCompleted] = useState(false);
  const [error, setError] = useState<{ code: string; message: string } | null>(null);
  const cancelled = useRef(false);

  useEffect(() => {
    if (!source) return;
    cancelled.current = false;
    (async () => {
      try {
        for await (const e of source) {
          if (cancelled.current) return;
          setLastEvent(e);
          if (e.type === 'error') {
            setError({ code: e.error_code || 'E_UNKNOWN', message: e.error_message || 'unknown' });
            setCompleted(true);
            return;
          }
          if (e.type === 'done') setCompleted(true);
        }
      } catch (e: any) {
        setError({ code: 'E_SOURCE', message: e?.message || String(e) });
        setCompleted(true);
      }
    })();
    return () => { cancelled.current = true; };
  }, [source]);

  return { lastEvent, completed, error, cancel: () => { cancelled.current = true; } };
}
```

- [ ] **Step 3：运行前端测试**

```bash
cd e:\audit\frontend
npx vitest run src/hooks/useStreamProgress.test.ts
```
预期：2 passed。

- [ ] **Step 4：提交**

```bash
git add frontend/src/hooks/useStreamProgress.ts frontend/src/hooks/useStreamProgress.test.ts
git commit -m "feat(frontend): useStreamProgress hook for unified stream protocol (QW-4.3)"
```

### QW-4 验证

- [ ] **V-1**：后端 `pytest tests/test_stream_protocol.py tests/test_stream_progress.py -v` 全通过
- [ ] **V-2**：前端 `npx vitest run src/hooks/useStreamProgress.test.ts` 全通过
- [ ] **V-3**：`docs/streaming_protocol.md` 后续文档化（Q4 任务，**不**在本 QW 内）

---

## QW-5：多 DB 驱动管理器（后端骨架）

**Files:**
- Create: `e:\audit\app\infrastructure\dbconn\__init__.py`
- Create: `e:\audit\app\infrastructure\dbconn\models.py`
- Create: `e:\audit\app\infrastructure\dbconn\manager.py`
- Create: `e:\audit\app\infrastructure\dbconn\drivers\__init__.py`
- Create: `e:\audit\app\infrastructure\dbconn\drivers\mysql.py`
- Create: `e:\audit\app\infrastructure\dbconn\drivers\postgres.py`
- Create: `e:\audit\app\infrastructure\dbconn\drivers\sqlserver.py`
- Create: `e:\audit\app\infrastructure\dbconn\drivers\oracle.py`
- Create: `e:\audit\app\api\dbconn.py`
- Modify: `e:\audit\app\api\v1\router.py`
- Create: `e:\audit\tests\test_dbconn_manager.py`

### Task 5.1：DB 连接配置模型

**Files:**
- Create: `e:\audit\app\infrastructure\dbconn\models.py`

- [ ] **Step 1：写测试**

`e:\audit\tests\test_dbconn_models.py`：

```python
import pytest
from pydantic import ValidationError
from app.infrastructure.dbconn.models import DBConnection, DBType


def test_db_connection_mysql():
    c = DBConnection(name="local-mysql", type=DBType.MYSQL, host="127.0.0.1", port=3306, username="root", password="x", database="audit")
    assert c.type == DBType.MYSQL
    assert c.port == 3306


def test_db_connection_password_required():
    with pytest.raises(ValidationError):
        DBConnection(name="bad", type=DBType.MYSQL, host="127.0.0.1", port=3306, username="root", password="", database="audit")


def test_db_connection_default_ports():
    cases = {
        DBType.MYSQL: 3306,
        DBType.POSTGRES: 5432,
        DBType.SQLSERVER: 1433,
        DBType.ORACLE: 1521,
    }
    for t, p in cases.items():
        c = DBConnection(name=f"t-{t.value}", type=t, host="x", username="u", password="p", database="d")
        assert c.port == p
```

- [ ] **Step 2：实现模型**

`e:\audit\app\infrastructure\dbconn\models.py`：

```python
"""DB 连接配置模型（QW-5.1）"""
from __future__ import annotations
from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field


class DBType(str, Enum):
    MYSQL = "mysql"
    POSTGRES = "postgres"
    SQLSERVER = "sqlserver"
    ORACLE = "oracle"


DEFAULT_PORTS: dict[DBType, int] = {
    DBType.MYSQL: 3306,
    DBType.POSTGRES: 5432,
    DBType.SQLSERVER: 1433,
    DBType.ORACLE: 1521,
}


class DBConnection(BaseModel):
    name: str = Field(..., min_length=1, max_length=64)
    type: DBType
    host: str
    port: Optional[int] = None
    username: str
    password: str = Field(..., min_length=1)
    database: str

    def with_default_port(self) -> "DBConnection":
        if self.port is None:
            return self.model_copy(update={"port": DEFAULT_PORTS[self.type]})
        return self
```

- [ ] **Step 3：运行测试**

```bash
pytest tests/test_dbconn_models.py -v
```
预期：3 passed。

- [ ] **Step 4：提交**

```bash
git add app/infrastructure/dbconn/ tests/test_dbconn_models.py
git commit -m "feat(dbconn): DB connection config model with default ports (QW-5.1)"
```

### Task 5.2：驱动抽象与 4 类实现

**Files:**
- Create: `e:\audit\app\infrastructure\dbconn\drivers\mysql.py`
- Create: `e:\audit\app\infrastructure\dbconn\drivers\postgres.py`
- Create: `e:\audit\app\infrastructure\dbconn\drivers\sqlserver.py`
- Create: `e:\audit\app\infrastructure\dbconn\drivers\oracle.py`
- Create: `e:\audit\app\infrastructure\dbconn\drivers\base.py`
- Create: `e:\audit\app\infrastructure\dbconn\drivers\__init__.py`

- [ ] **Step 1：定义驱动抽象**

`e:\audit\app\infrastructure\dbconn\drivers\base.py`：

```python
"""DB 驱动抽象（QW-5.2）"""
from __future__ import annotations
from abc import ABC, abstractmethod
from typing import Any
from ..models import DBConnection


class DBDriver(ABC):
    def __init__(self, conn: DBConnection):
        self.conn = conn.with_default_port()

    @abstractmethod
    async def test(self) -> tuple[bool, str]: ...

    @abstractmethod
    async def execute(self, sql: str, params: dict | None = None, limit: int = 1000) -> list[dict[str, Any]]: ...
```

- [ ] **Step 2：MySQL 实现**

`e:\audit\app\infrastructure\dbconn\drivers\mysql.py`：

```python
"""MySQL 驱动（QW-5.2）"""
from __future__ import annotations
from typing import Any
from .base import DBDriver


class MySQLDriver(DBDriver):
    async def test(self) -> tuple[bool, str]:
        try:
            import aiomysql
        except ImportError:
            return (False, "aiomysql not installed; pip install aiomysql")
        try:
            conn = await aiomysql.connect(
                host=self.conn.host, port=self.conn.port,
                user=self.conn.username, password=self.conn.password,
                db=self.conn.database, connect_timeout=5,
            )
            await conn.ensure_closed()
            return (True, "ok")
        except Exception as e:
            return (False, f"{type(e).__name__}: {e}")

    async def execute(self, sql: str, params: dict | None = None, limit: int = 1000) -> list[dict[str, Any]]:
        import aiomysql
        conn = await aiomysql.connect(
            host=self.conn.host, port=self.conn.port,
            user=self.conn.username, password=self.conn.password,
            db=self.conn.database, connect_timeout=5,
        )
        try:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                await cur.execute(sql, params or {})
                rows = await cur.fetchmany(limit)
                return list(rows)
        finally:
            await conn.ensure_closed()
```

- [ ] **Step 3：PostgreSQL 实现**

`e:\audit\app\infrastructure\dbconn\drivers\postgres.py`：

```python
"""PostgreSQL 驱动（QW-5.2）"""
from __future__ import annotations
from typing import Any
from .base import DBDriver


class PostgresDriver(DBDriver):
    async def test(self) -> tuple[bool, str]:
        try:
            import asyncpg
        except ImportError:
            return (False, "asyncpg not installed; pip install asyncpg")
        try:
            conn = await asyncpg.connect(
                host=self.conn.host, port=self.conn.port,
                user=self.conn.username, password=self.conn.password,
                database=self.conn.database, timeout=5,
            )
            await conn.close()
            return (True, "ok")
        except Exception as e:
            return (False, f"{type(e).__name__}: {e}")

    async def execute(self, sql: str, params: dict | None = None, limit: int = 1000) -> list[dict[str, Any]]:
        import asyncpg
        conn = await asyncpg.connect(
            host=self.conn.host, port=self.conn.port,
            user=self.conn.username, password=self.conn.password,
            database=self.conn.database, timeout=5,
        )
        try:
            rows = await conn.fetch(sql, *(params or {}).values() if params else [])
            return [dict(r) for r in rows[:limit]]
        finally:
            await conn.close()
```

- [ ] **Step 4：SQL Server 实现**

`e:\audit\app\infrastructure\dbconn\drivers\sqlserver.py`：

```python
"""SQL Server 驱动（QW-5.2）"""
from __future__ import annotations
from typing import Any
from .base import DBDriver


class SqlServerDriver(DBDriver):
    async def test(self) -> tuple[bool, str]:
        try:
            import aioodbc
        except ImportError:
            return (False, "aioodbc not installed; pip install aioodbc")
        try:
            dsn = f"DRIVER={{ODBC Driver 17 for SQL Server}};SERVER={self.conn.host},{self.conn.port};DATABASE={self.conn.database};UID={self.conn.username};PWD={self.conn.password}"
            conn = await aioodbc.connect(dsn=dsn, timeout=5)
            await conn.close()
            return (True, "ok")
        except Exception as e:
            return (False, f"{type(e).__name__}: {e}")

    async def execute(self, sql: str, params: dict | None = None, limit: int = 1000) -> list[dict[str, Any]]:
        import aioodbc
        dsn = f"DRIVER={{ODBC Driver 17 for SQL Server}};SERVER={self.conn.host},{self.conn.port};DATABASE={self.conn.database};UID={self.conn.username};PWD={self.conn.password}"
        conn = await aioodbc.connect(dsn=dsn, timeout=5)
        try:
            cur = await conn.cursor()
            await cur.execute(sql, list((params or {}).values()))
            cols = [c[0] for c in cur.description] if cur.description else []
            rows = await cur.fetchmany(limit)
            return [dict(zip(cols, r)) for r in rows]
        finally:
            await conn.close()
```

- [ ] **Step 5：Oracle 实现**

`e:\audit\app\infrastructure\dbconn\drivers\oracle.py`：

```python
"""Oracle 驱动（QW-5.2）

注：python-oracledb 是同步驱动，此处用 run_in_executor 包装为 async。
"""
from __future__ import annotations
import asyncio
from typing import Any
from .base import DBDriver


class OracleDriver(DBDriver):
    async def test(self) -> tuple[bool, str]:
        try:
            import oracledb
        except ImportError:
            return (False, "oracledb not installed; pip install oracledb")
        try:
            loop = asyncio.get_event_loop()
            def _test():
                dsn = oracledb.makedsn(self.conn.host, self.conn.port, service_name=self.conn.database)
                conn = oracledb.connect(user=self.conn.username, password=self.conn.password, dsn=dsn)
                conn.close()
            await asyncio.wait_for(loop.run_in_executor(None, _test), timeout=5)
            return (True, "ok")
        except Exception as e:
            return (False, f"{type(e).__name__}: {e}")

    async def execute(self, sql: str, params: dict | None = None, limit: int = 1000) -> list[dict[str, Any]]:
        import oracledb
        loop = asyncio.get_event_loop()
        def _exec():
            dsn = oracledb.makedsn(self.conn.host, self.conn.port, service_name=self.conn.database)
            conn = oracledb.connect(user=self.conn.username, password=self.conn.password, dsn=dsn)
            try:
                cur = conn.cursor()
                cur.execute(sql, params or {})
                cols = [c[0] for c in cur.description] if cur.description else []
                rows = cur.fetchmany(limit)
                return [dict(zip(cols, r)) for r in rows]
            finally:
                conn.close()
        return await asyncio.wait_for(loop.run_in_executor(None, _exec), timeout=30)
```

- [ ] **Step 6：驱动注册表**

`e:\audit\app\infrastructure\dbconn\drivers\__init__.py`：

```python
"""驱动注册表（QW-5.2）"""
from ..models import DBConnection, DBType
from .base import DBDriver
from .mysql import MySQLDriver
from .postgres import PostgresDriver
from .sqlserver import SqlServerDriver
from .oracle import OracleDriver


_REGISTRY: dict[DBType, type[DBDriver]] = {
    DBType.MYSQL: MySQLDriver,
    DBType.POSTGRES: PostgresDriver,
    DBType.SQLSERVER: SqlServerDriver,
    DBType.ORACLE: OracleDriver,
}


def get_driver(conn: DBConnection) -> DBDriver:
    return _REGISTRY[conn.type](conn)
```

- [ ] **Step 7：写驱动测试（无真实连接）**

`e:\audit\tests\test_dbconn_drivers.py`：

```python
import pytest
from app.infrastructure.dbconn.models import DBConnection, DBType
from app.infrastructure.dbconn.drivers import get_driver


@pytest.mark.parametrize("db_type", [DBType.MYSQL, DBType.POSTGRES, DBType.SQLSERVER, DBType.ORACLE])
async def test_test_connection_when_driver_missing_returns_clear_error(db_type, monkeypatch):
    """当驱动未安装时，应返回清晰错误信息而非抛异常。"""
    conn = DBConnection(name=f"t-{db_type.value}", type=db_type, host="x", username="u", password="p", database="d")
    driver = get_driver(conn)
    ok, msg = await driver.test()
    if db_type == DBType.MYSQL and not _has("aiomysql"):
        assert ok is False and "aiomysql" in msg
    elif db_type == DBType.POSTGRES and not _has("asyncpg"):
        assert ok is False and "asyncpg" in msg
    elif db_type == DBType.SQLSERVER and not _has("aioodbc"):
        assert ok is False and "aioodbc" in msg
    elif db_type == DBType.ORACLE and not _has("oracledb"):
        assert ok is False and "oracledb" in msg


def _has(name: str) -> bool:
    try:
        __import__(name); return True
    except ImportError:
        return False
```

- [ ] **Step 8：运行测试**

```bash
pytest tests/test_dbconn_drivers.py -v
```
预期：4 passed（即便驱动缺失也能优雅返回）。

- [ ] **Step 9：提交**

```bash
git add app/infrastructure/dbconn/drivers/ tests/test_dbconn_drivers.py
git commit -m "feat(dbconn): 4 DB drivers (mysql/postgres/sqlserver/oracle) with test+execute (QW-5.2)"
```

### Task 5.3：连接管理 API

**Files:**
- Create: `e:\audit\app\infrastructure\dbconn\manager.py`
- Create: `e:\audit\app\api\dbconn.py`
- Modify: `e:\audit\app\api\v1\router.py`

- [ ] **Step 1：写 manager 测试**

`e:\audit\tests\test_dbconn_manager.py`：

```python
import pytest
from app.infrastructure.dbconn.manager import InMemoryConnectionStore


async def test_create_list_get_delete():
    store = InMemoryConnectionStore()
    payload = {"name": "c1", "type": "mysql", "host": "127.0.0.1", "username": "u", "password": "p", "database": "d"}
    await store.create(payload)
    items = await store.list()
    assert len(items) == 1
    got = await store.get(items[0]["id"])
    assert got["name"] == "c1"
    await store.delete(items[0]["id"])
    assert await store.list() == []


async def test_duplicate_name_rejected():
    store = InMemoryConnectionStore()
    payload = {"name": "c1", "type": "mysql", "host": "127.0.0.1", "username": "u", "password": "p", "database": "d"}
    await store.create(payload)
    with pytest.raises(ValueError):
        await store.create(payload)
```

- [ ] **Step 2：实现内存存储（接口隔离，未来可换持久化）**

`e:\audit\app\infrastructure\dbconn\manager.py`：

```python
"""DB 连接管理器（QW-5.3）

接口设计：未来可换为 SQLAlchemy 持久化实现；当前为内存版（适合 dev/单机）。
"""
from __future__ import annotations
import uuid
from typing import Any, Protocol


class ConnectionStore(Protocol):
    async def create(self, payload: dict[str, Any]) -> dict[str, Any]: ...
    async def list(self) -> list[dict[str, Any]]: ...
    async def get(self, conn_id: str) -> dict[str, Any] | None: ...
    async def delete(self, conn_id: str) -> bool: ...


class InMemoryConnectionStore:
    def __init__(self):
        self._items: dict[str, dict[str, Any]] = {}

    async def create(self, payload: dict[str, Any]) -> dict[str, Any]:
        name = payload.get("name")
        if any(v.get("name") == name for v in self._items.values()):
            raise ValueError(f"connection name '{name}' already exists")
        conn_id = str(uuid.uuid4())
        item = {**payload, "id": conn_id, "created_at": _now_iso()}
        self._items[conn_id] = item
        # 不返回 password 给后续读路径
        return {k: v for k, v in item.items() if k != "password"}

    async def list(self) -> list[dict[str, Any]]:
        return [{k: v for k, v in v.items() if k != "password"} for v in self._items.values()]

    async def get(self, conn_id: str) -> dict[str, Any] | None:
        item = self._items.get(conn_id)
        if not item:
            return None
        return {k: v for k, v in item.items() if k != "password"}

    async def delete(self, conn_id: str) -> bool:
        return self._items.pop(conn_id, None) is not None

    def _internal_get_with_password(self, conn_id: str) -> dict[str, Any] | None:
        return self._items.get(conn_id)


def _now_iso() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat()
```

- [ ] **Step 3：实现 API 路由**

`e:\audit\app\api\dbconn.py`：

```python
"""DB 连接管理 API（QW-5.3）"""
from __future__ import annotations
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from typing import Any
from app.infrastructure.dbconn.manager import InMemoryConnectionStore
from app.infrastructure.dbconn.models import DBConnection
from app.infrastructure.dbconn.drivers import get_driver


router = APIRouter(prefix="/api/v1/dbconn", tags=["dbconn"])
_store = InMemoryConnectionStore()


class CreateBody(BaseModel):
    name: str
    type: str
    host: str
    port: int | None = None
    username: str
    password: str
    database: str


@router.get("/")
async def list_connections():
    return await _store.list()


@router.post("/")
async def create_connection(body: CreateBody):
    try:
        return await _store.create(body.model_dump())
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/{conn_id}")
async def get_connection(conn_id: str):
    item = await _store.get(conn_id)
    if not item:
        raise HTTPException(status_code=404, detail="not found")
    return item


@router.delete("/{conn_id}")
async def delete_connection(conn_id: str):
    ok = await _store.delete(conn_id)
    if not ok:
        raise HTTPException(status_code=404, detail="not found")
    return {"deleted": True}


@router.post("/{conn_id}/test")
async def test_connection(conn_id: str):
    item = _store._internal_get_with_password(conn_id)
    if not item:
        raise HTTPException(status_code=404, detail="not found")
    db_conn = DBConnection(**{k: v for k, v in item.items() if k in DBConnection.model_fields})
    driver = get_driver(db_conn)
    ok, msg = await driver.test()
    return {"ok": ok, "message": msg}


@router.post("/{conn_id}/execute")
async def execute_sql(conn_id: str, body: dict[str, Any]):
    item = _store._internal_get_with_password(conn_id)
    if not item:
        raise HTTPException(status_code=404, detail="not found")
    db_conn = DBConnection(**{k: v for k, v in item.items() if k in DBConnection.model_fields})
    driver = get_driver(db_conn)
    try:
        rows = await driver.execute(body.get("sql", ""), body.get("params"), body.get("limit", 1000))
        return {"rows": rows, "count": len(rows)}
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"{type(e).__name__}: {e}")
```

- [ ] **Step 4：挂载到 v1 路由**

修改 `e:\audit\app\api\v1\router.py`：

```python
# 在适当位置追加：
try:
    from app.api.dbconn import router as dbconn_router
    _ROUTERS.append(("dbconn", dbconn_router))
except ImportError:
    pass
```

> 实际以 `app/api/v1/router.py` 现有的 `_ROUTERS` 列表插入方式为准，确保 try/except 安全。

- [ ] **Step 5：运行测试**

```bash
pytest tests/test_dbconn_manager.py tests/test_dbconn_models.py tests/test_dbconn_drivers.py -v
```
预期：所有测试通过。

- [ ] **Step 6：本地启动 API 烟测**

```bash
cd e:\audit
uvicorn app.main:app --reload --port 8001 &
sleep 3
curl -s -X POST http://127.0.0.1:8001/api/v1/dbconn/ -H "Content-Type: application/json" -d '{"name":"t1","type":"mysql","host":"127.0.0.1","username":"u","password":"p","database":"d"}'
curl -s http://127.0.0.1:8001/api/v1/dbconn/
```
预期：第二条返回包含 `t1` 的数组。

- [ ] **Step 7：提交**

```bash
git add app/infrastructure/dbconn/manager.py app/api/dbconn.py app/api/v1/router.py tests/test_dbconn_manager.py
git commit -m "feat(dbconn): connection manager API with CRUD+test+execute (QW-5.3)"
```

### QW-5 验证

- [ ] **V-1**：4 类 DB 驱动的导入/测试用例全部通过
- [ ] **V-2**：API 端点 `/api/v1/dbconn/` 列表/创建/测试/执行均能响应
- [ ] **V-3**：API 文档（`/docs`）含 `dbconn` 标签

---

## QW-6：按业务域 API 域清单

**Files:**
- Create: `e:\audit\docs\API_DOMAINS.md`
- Create: `e:\audit\scripts\gen_api_domains.py`

### Task 6.1：自动生成 API 域清单

**Files:**
- Create: `e:\audit\scripts\gen_api_domains.py`

- [ ] **Step 1：实现生成脚本**

```python
"""API 域清单生成器（QW-6）

扫描 app/api/ 下的 FastAPI router，按 prefix 聚合，输出 Markdown 表格。
"""
from __future__ import annotations
import ast
import os
from pathlib import Path
from collections import defaultdict


def scan_api_dir(api_dir: Path) -> dict[str, list[tuple[str, str]]]:
    """返回 {domain: [(method, path), ...]}"""
    out: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for py in api_dir.rglob("*.py"):
        if py.name == "__init__.py":
            continue
        try:
            tree = ast.parse(py.read_text(encoding="utf-8"))
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef):
                for dec in node.decorator_list:
                    if isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute):
                        if dec.func.attr in ("get", "post", "put", "delete", "patch"):
                            method = dec.func.attr.upper()
                            path = ""
                            if dec.args and isinstance(dec.args[0], ast.Constant):
                                path = dec.args[0].value
                            domain = py.stem
                            out[domain].append((method, path or "/", node.name))
    return out


def render_markdown(groups: dict[str, list[tuple[str, str]]]) -> str:
    lines = ["# API 域清单\n", "> 自动生成：执行 `python scripts/gen_api_domains.py`\n"]
    for domain in sorted(groups):
        items = groups[domain]
        lines.append(f"\n## {domain}\n")
        lines.append("| Method | Path | Handler |")
        lines.append("|---|---|---|")
        for method, path, handler in sorted(items, key=lambda x: (x[1], x[0])):
            lines.append(f"| {method} | `{path}` | `{handler}` |")
    lines.append(f"\n---\n总计：{sum(len(v) for v in groups.values())} 个端点，{len(groups)} 个域。\n")
    return "\n".join(lines)


def main():
    api_dir = Path(__file__).resolve().parents[1] / "app" / "api"
    out = scan_api_dir(api_dir)
    md = render_markdown(out)
    target = Path(__file__).resolve().parents[1] / "docs" / "API_DOMAINS.md"
    target.write_text(md, encoding="utf-8")
    print(f"wrote {target}")


if __name__ == "__main__":
    main()
```

- [ ] **Step 2：执行并生成**

```bash
cd e:\audit
python scripts/gen_api_domains.py
```

- [ ] **Step 3：审阅生成结果**

打开 `e:\audit\docs\API_DOMAINS.md`，确认：
- 列出所有 API 域（admin / aggregate / analysis / audit / auth / cases / dashboard / dashboard_v2 / dbconn / document / graph / health / knowledge / knowledge_bulk / pagination / rate_limits / realtime / release / report_v2 / response / rules / system / v1 / workpapers 等）
- 端点数与实际 routes 一致
- 路径、handler 名称可读

- [ ] **Step 4：提交**

```bash
git add scripts/gen_api_domains.py docs/API_DOMAINS.md
git commit -m "docs(api): auto-generated API domain catalog (QW-6)"
```

### QW-6 验证

- [ ] **V-1**：`docs/API_DOMAINS.md` 存在且格式正确
- [ ] **V-2**：域数 = `app/api/*.py` 文件数（不含 `__init__.py`）
- [ ] **V-3**：CI 中可加入 `python scripts/gen_api_domains.py --check`（实现留作后续），当前仅生成

---

## 提交收尾

### Task F-1：同步 .planning/STATE.md

**Files:**
- Modify: `e:\audit\.planning\STATE.md`

- [ ] **Step 1：在 STATE.md 标记 6 个 QW 完成**

追加段落：

```markdown
## 2026-06-17 Quick Win Batch (QW-1 ~ QW-6)

- ✅ QW-1 仓库卫生清理：扩展 .gitignore、迁移散落脚本、REPO_HYGIENE.md
- ✅ QW-2 CI 入口收敛：合并 workflow、新增 repo-hygiene guard
- ✅ QW-3 alembic 基础迁移：0001_initial_schema baseline
- ✅ QW-4 流式 AI 三通道协议：后端 manager + 前端 hook
- ✅ QW-5 多 DB 驱动管理器：4 类驱动 + CRUD/test/execute API
- ✅ QW-6 API 域清单：自动生成器 + docs/API_DOMAINS.md
```

- [ ] **Step 2：提交**

```bash
git add .planning/STATE.md
git commit -m "docs(planning): mark QW-1 to QW-6 complete in STATE.md"
```

### Task F-2：合并回主分支

- [ ] **Step 1：在 worktree 中推送分支并开 PR**

```bash
cd ../audit-qw-workspace  # 仍在 worktree 中
git push -u origin feature/audit-qw-1-to-6
```

- [ ] **Step 2：合入 main**

按团队流程（PR review → squash merge → delete branch）。

---

## 验收总览

| QW | 关键验证命令 | 预期 |
|---|---|---|
| QW-1 | `git ls-files \| grep -E "(uvicorn\|secret_key\|test_out)"` | `CLEAN` |
| QW-2 | `ls .github/workflows/` | `ci.yml  main-ci.yml` |
| QW-3 | `alembic history` | 显示完整链路；`upgrade head` 后 `pytest` 通过数 ≥ 基线 |
| QW-4 | `pytest tests/test_stream_protocol.py tests/test_stream_progress.py` + `npx vitest run src/hooks/useStreamProgress.test.ts` | 全通过 |
| QW-5 | `pytest tests/test_dbconn_*.py` + `curl /api/v1/dbconn/` | 全通过；返回 `[]` |
| QW-6 | `python scripts/gen_api_domains.py` | 生成 `docs/API_DOMAINS.md` 无错误 |
| 总体 | `pytest tests/ -q --tb=no` | 通过数 ≥ 基线 `N` |

---

## 下一步（非本计划）

- 中期 MT-1 ~ MT-5（crossref / 抽样工具 / 备份 UI / 脱敏 UI / STATE 同步）
- 长期 LT-1 / LT-2（桌面化打包评估 / i18n 真正落地）
- 评估 MT-1（crossref）是否纳入下一批次 Quick Win
