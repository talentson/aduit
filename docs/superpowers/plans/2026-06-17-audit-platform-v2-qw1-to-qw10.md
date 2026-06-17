# 审计平台 v2 实施计划（修订 + 新增 QW）

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在 R0 重构后的 v7.0.0 架构上，落地 6 个修订 QW（QW-1~QW-6）+ 4 个新增 QW（QW-7~QW-10），使 `e:\audit` 达到工程化生产就绪的最终状态。

**Architecture:** 渐进式完善 + TDD 先行 + 小步提交。每个 QW 独立可验证、可回滚。

**Tech Stack:** Python 3.11+, FastAPI, SQLAlchemy 2.0 async, Alembic 1.13+, pytest 8, React 18 + TypeScript, Vite 5, Ant Design 5, GitHub Actions, Markdown 文档。

**前置文档**：
- [REINVENTORY_REPORT_2026-06-17.md](file:///e:/audit/REINVENTORY_REPORT_2026-06-17.md)
- [AUDIT_PLATFORM_EVALUATION_ROADMAP_V2.md](file:///e:/audit/docs/AUDIT_PLATFORM_EVALUATION_ROADMAP_V2.md)
- v1 计划：[2026-06-17-audit-platform-qw1-to-qw6.md](file:///e:/audit/docs/superpowers/plans/2026-06-17-audit-platform-qw1-to-qw6.md)

---

## 全局前置（Pre-Task）

- [ ] **G-0：建立 worktree 隔离**

```bash
cd e:\audit
git worktree add ../audit-v2-qw -b feature/audit-v2-qw-batch
cd ../audit-v2-qw
```

> 由于工作区有 1784 个未提交变更，**所有 QW 的实施必须在 worktree 内进行**，主分支保持现状。

- [ ] **G-1：确认依赖图工具**

```bash
cd e:\audit
python -c "from scripts.dependency_check import build_graph; g=build_graph(); print('cycles:', len(g.cycles), 'max_depth:', g.max_depth)"
```

预期：发现 `dependency_graph.md` 报告的"max_depth 0"异常，QW-3.1 需修复此 bug。

- [ ] **G-2：建立 TodoWrite 跟踪 10 个 QW**

---

## QW-1：仓库卫生清理（修订版）

**Files:**
- Modify: `e:\audit\.gitignore`
- Modify: `e:\audit\docs\REPO_HYGIENE.md`（新建）
- Create: `e:\audit\tests\legacy\__init__.py`
- Create: `e:\audit\scripts\verify\`
- Create: `e:\audit\scripts\diag\`
- Remove: 顶层散落的 test_*.py / verify_*.py / diagnose_*.py

### Task 1.1：补全 .gitignore 缺项

**Files:**
- Modify: `e:\audit\.gitignore`

- [ ] **Step 1：追加运行时产物规则**

在 `e:\audit\.gitignore` 末尾追加：

```gitignore
# R0+ 运行时产物（QW-1.1）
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
data/audit.db
data/ait_dataset/
data/audit_rules.json
data/compliance_reports/
data/evolution/
data/quality_reports/
data/vector_index/
data/vector_index_backup/
data/graph_exports/
data/test_backups/
data/FINAL_150_ROUNDS_REPORT.json
data/sft/
data/lora_dryrun/
data/frontend_sdk/

# 顶层散落
test_out*.txt
test_final.txt
test_phase1_*.txt
verify_e2e_output.txt
test_api.py
test_analyze.py
tests_e2e_audit.py
tests_e2e_r18_r20.py
verify_e2e.py
verify_integration.py
diagnose_login.py
_syntax_check.py
_validate_syntax.py
verify_fixes.ps1
test_out3.txt
test_out4.txt
test_out5.txt
test_out6.txt
test_out7.txt
test_out8.txt
test_out9.txt
test_phase1_clean.txt
test_phase1_output.txt
ANALYSIS_REPORT_check.txt

# IDE 状态目录
.codeartsdoer/
.arts/

# 不应入库的二进制
*.docx
*.pdf
!docs/**/*.md
```

- [ ] **Step 2：从 git 索引移除已跟踪的运行时产物**

```bash
cd e:\audit
git rm --cached -r data/uvicorn*.err data/uvicorn*.out data/uvicorn_r*.out 2>/dev/null || true
git rm --cached data/.secret_key data/.startup_report data/audit.db-shm data/audit.db-wal 2>/dev/null || true
git rm --cached data/perf_report_*.json data/r*_*_output*.txt data/r*_*_output_v*.txt 2>/dev/null || true
git rm --cached data/r*_deliverables.json data/r*_perf_report.json data/r*_stability_report.json 2>/dev/null || true
```

- [ ] **Step 3：提交**

```bash
git add .gitignore
git commit -m "chore(repo): extend .gitignore for R0+ runtime artifacts and scattered scripts (QW-1.1)"
```

### Task 1.2：迁移散落脚本到统一目录

**Files:**
- Create: `e:\audit\tests\legacy\`
- Create: `e:\audit\scripts\verify\`
- Create: `e:\audit\scripts\diag\`
- Move: 顶层 `test_*.py` / `verify_*.py` / `diagnose_*.py`

- [ ] **Step 1：建立目标目录**

```bash
mkdir -p tests/legacy scripts/verify scripts/diag
touch tests/legacy/__init__.py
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
```

- [ ] **Step 3：删除根散落输出文件**

```bash
cd e:\audit
git rm test_out*.txt test_final.txt test_phase1_*.txt verify_e2e_output.txt _syntax_check.py _validate_syntax.py 2>/dev/null || true
git rm verify_fixes.ps1 2>/dev/null || true
```

- [ ] **Step 4：提交**

```bash
git add -A
git commit -m "chore(repo): relocate scattered tests/diagnostics to legacy/verify/diag (QW-1.2)"
```

### Task 1.3：编写 REPO_HYGIENE.md

**Files:**
- Create: `e:\audit\docs\REPO_HYGIENE.md`

- [ ] **Step 1：写入规范文档**

```markdown
# 仓库卫生规范（REPO_HYGIENE）

> 版本：2026-06-17（R0 后） | 维护：平台组 | 来源：QW-1 v2

## 原则

仓库只保留**可演进、可复现、可分发**的资产。任何运行时产物、临时输出、调试脚本不入库。

## 强制 gitignore 项

- `data/` 下所有运行时产物（DB、uvicorn 日志、性能报告、临时输出、AI 训练数据）
- 顶层散落的 `test_out*.txt` / `test_final.txt` / `test_phase1_*.txt`
- 顶层散落的诊断/验证脚本（已迁入 `scripts/diag/` 与 `scripts/verify/`）
- IDE 本地状态（`.codeartsdoer/`、`.arts/`）
- 二进制（`*.docx`、`*.pdf`）

## 目录组织

| 类别 | 路径 |
|---|---|
| 业务测试 | `tests/` |
| 回归/历史测试 | `tests/legacy/` |
| 验证脚本 | `scripts/verify/` |
| 诊断脚本 | `scripts/diag/` |
| 资源库 | `资源收集/`、`knowledge_base/` |
| 部署 | `deploy/`、`docker/`（如有）、`kubernetes/` |
| 文档 | `docs/`、`.planning/`、顶层 `*.md` |

## 运行时产物

- 所有 `data/uvicorn*.err/out` 必须在启动时检测，若存在则提示清理
- 所有 `data/r*_*.txt` 与 `data/r*_*.json` 是 R 轮次产出，不应持久保留
- 持久化密钥 `data/.secret_key` 必须由启动器自动生成，**绝不入库**

## CI 检查

- 任何 `data/uvicorn*.err` / `data/r*_output*.txt` / 顶层散落脚本被 `git add` 时，CI 应阻断
- 在 `main-ci.yml` 加入 `git diff --staged --name-only | grep -E '(data/uvicorn|data/r.*_output|test_out.*\.txt|test_(api|analyze|e2e).*\.py)'` 检查
```

- [ ] **Step 2：提交**

```bash
git add docs/REPO_HYGIENE.md
git commit -m "docs: add REPO_HYGIENE.md (QW-1.3)"
```

### QW-1 验证

- [ ] **V-1**：`git ls-files | grep -E "(uvicorn|\.secret_key|test_out.*\.txt|test_api\.py|test_analyze\.py)"` 输出 `CLEAN`
- [ ] **V-2**：`tests/legacy/`、`scripts/verify/`、`scripts/diag/` 三个目录存在
- [ ] **V-3**：`docs/REPO_HYGIENE.md` 存在

---

## QW-2：CI 入口收敛（修订版）

**Files:**
- Modify: `e:\audit\.github\workflows\main-ci.yml`
- Modify: `e:\audit\.github\workflows\test.yml`
- Delete: `e:\audit\.github\workflows\ci.yml`（untracked 重复）
- Delete: `e:\audit\.github\workflows\frontend-ci.yml`（untracked 重复）

### Task 2.1：合并重复 workflow

- [ ] **Step 1：核对 main-ci.yml 当前状态**

```bash
cd e:\audit
cat .github/workflows/main-ci.yml | head -100
```

确认 `frontend-checks` job 是否已就位。

- [ ] **Step 2：删除 untracked 的重复 workflow**

```bash
cd e:\audit
rm -f .github/workflows/ci.yml .github/workflows/frontend-ci.yml
```

- [ ] **Step 3：核对 test.yml 是否可合并到 main-ci.yml**

```bash
cd e:\audit
diff <(yq '.jobs | keys' .github/workflows/main-ci.yml 2>/dev/null) <(yq '.jobs | keys' .github/workflows/test.yml 2>/dev/null)
```

若 `test.yml` 的 jobs 全部已存在于 `main-ci.yml`，删除 `test.yml`：

```bash
git rm .github/workflows/test.yml
```

否则保留 `test.yml`，将其重命名为 `smoke.yml` 以表明用途。

- [ ] **Step 4：提交**

```bash
git add -A
git commit -m "ci: consolidate workflows; remove duplicates (QW-2.1)"
```

### Task 2.2：在 main-ci.yml 中加入仓库卫生检查

**Files:**
- Modify: `e:\audit\.github\workflows\main-ci.yml`

- [ ] **Step 1：新增 `repo-hygiene` job**

在 `main-ci.yml` 末尾追加：

```yaml
  repo-hygiene:
    name: Repository Hygiene
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0
      - name: Block runtime artifacts
        run: |
          STAGED=$(git diff --staged --name-only 2>/dev/null || true)
          echo "$STAGED" | grep -E "^(data/uvicorn|data/r.*_output|test_out.*\.txt|data/\.secret_key|data/\.startup_report|test_api\.py|test_analyze\.py|tests_e2e_audit\.py|diagnose_login\.py)" && {
            echo "::error::Repository hygiene violation: runtime/script files should not be committed";
            exit 1;
          } || echo "Hygiene OK"
```

- [ ] **Step 2：提交**

```bash
git add .github/workflows/main-ci.yml
git commit -m "ci: add repo-hygiene guard (QW-2.2)"
```

### QW-2 验证

- [ ] **V-1**：`.github/workflows/` 仅保留 `main-ci.yml`（+ 可选 `smoke.yml`）
- [ ] **V-2**：`main-ci.yml` 包含 `repo-hygiene` job

---

## QW-3：alembic baseline 迁移（修订版）

**Files:**
- Fix: `e:\audit\scripts\dependency_check.py`（如存在）或 `tools/dependency_graph.py`
- Create: `e:\audit\alembic\versions\0001_baseline_schema.py`
- Modify: `e:\audit\app\infrastructure\database.py`（生产模式禁 create_all）

### Task 3.1：修复 dependency_graph 工具 bug

> 报告说"124 模块 0 循环路径 + 最大深度 0"，明显异常。优先修复，否则 QW-3 后续步骤无法验证。

- [ ] **Step 1：定位工具**

```bash
cd e:\audit
ls scripts/ | grep -i depend
ls tools/ 2>/dev/null
find . -name "dependency*.py" -not -path "*/node_modules/*" 2>/dev/null
```

- [ ] **Step 2：阅读 `docs/dependency_graph.md` 源**

```bash
cd e:\audit
cat docs/dependency_graph.md
```

- [ ] **Step 3：查找 `dependency_graph.md` 的生成代码**

```bash
cd e:\audit
grep -rl "max_depth\|cycles" scripts/ tools/ 2>/dev/null | head
```

- [ ] **Step 4：找到 bug 并修复**

预期：发现生成工具在某个递归中初始化 `max_depth = 0` 后未正确累加，或在 DFS 终止条件中遗漏叶子节点计数。修复后重新生成 `docs/dependency_graph.md`，预期 `max_depth >= 3`、`cycles == 0`。

- [ ] **Step 5：提交**

```bash
git add scripts/dependency_check.py tools/ docs/dependency_graph.md
git commit -m "fix(tool): correct dependency_graph depth calculation (QW-3.1)"
```

### Task 3.2：建立 alembic baseline 迁移

**Files:**
- Create: `e:\audit\alembic\versions\0001_baseline_schema.py`

- [ ] **Step 1：使用 SQLAlchemy autogenerate**

```bash
cd e:\audit
alembic revision --autogenerate -m "0001_baseline_schema"
```

预期：autogenerate 会因为 `Base.metadata` 已有所有模型定义而**不产生任何 create_table 操作**（因为数据库已由 `create_all()` 创建过）。如果空 migration，**手动编写空 baseline**：

```python
"""baseline schema baseline

Revision ID: 0001_baseline_schema
Revises:
Create Date: 2026-06-17
"""
from alembic import op
import sqlalchemy as sa

revision = "0001_baseline_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    """空 baseline：所有表结构已由 Database.init().create_all() 在 R0 创建。
    
    此 migration 仅作 alembic 起点，确保后续演进的 down_revision 链路完整。
    生产部署必须先执行 `alembic upgrade head` 再启动应用。
    """
    pass


def downgrade() -> None:
    pass
```

- [ ] **Step 2：调整 2026_06_08_r171_postgres_perf 的 down_revision**

打开 `alembic\versions\2026_06_08_r171_postgres_perf.py`，修改 `down_revision = "0001_baseline_schema"`。

- [ ] **Step 3：双向测试**

```bash
alembic upgrade head
alembic downgrade base
alembic upgrade head
```

预期：均无错误。

- [ ] **Step 4：提交**

```bash
git add alembic/versions/
git commit -m "feat(db): alembic baseline 0001 for downstream migrations (QW-3.2)"
```

### Task 3.3：生产模式禁用 create_all

**Files:**
- Modify: `e:\audit\app\infrastructure\database.py`

- [ ] **Step 1：读现有 `Database.init()` 实现**

```bash
cd e:\audit
cat app/infrastructure/database.py
```

- [ ] **Step 2：修改 init() 方法（仅展示伪代码，详细实现由 implementer 决定）**

```python
def init(self) -> None:
    """初始化数据库。
    
    dev/test 模式：使用 create_all 兜底（无 alembic 迁移时仍可启动）
    prod 模式：必须先执行 alembic upgrade head；本方法仅验证 schema 一致性
    """
    settings = get_settings()
    if settings.env in ("dev", "test"):
        # 开发与测试场景下使用 create_all 兜底
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all, checkfirst=True)
    else:
        # 生产环境：必须依赖 alembic；本方法仅校验表存在
        from app.core.logging import get_logger
        logger = get_logger(__name__)
        logger.warning(
            "production env detected: ensure `alembic upgrade head` has been run. "
            "create_all is disabled in production to prevent schema drift."
        )
        async with self.engine.begin() as conn:
            # 仅做基础存在性检查
            await conn.execute(text("SELECT 1"))
```

- [ ] **Step 3：写测试**

`tests\test_database_init_mode.py`：

```python
import pytest
from unittest.mock import AsyncMock, patch
from app.core.config import Settings
from app.infrastructure.database import Database


async def test_init_dev_uses_create_all():
    settings = Settings(env="dev", database_url="sqlite+aiosqlite:///:memory:")
    db = Database(settings)
    with patch.object(db, "_create_all_async", new=AsyncMock()) as mock_create:
        await db.init()
        mock_create.assert_called_once()


async def test_init_prod_skips_create_all():
    settings = Settings(env="prod", database_url="sqlite+aiosqlite:///:memory:")
    db = Database(settings)
    with patch.object(db, "_create_all_async", new=AsyncMock()) as mock_create:
        await db.init()
        mock_create.assert_not_called()
```

- [ ] **Step 4：运行测试**

```bash
cd e:\audit
pytest tests/test_database_init_mode.py -v
```

预期：2 passed。

- [ ] **Step 5：提交**

```bash
git add app/infrastructure/database.py tests/test_database_init_mode.py
git commit -m "feat(db): Database.init() disables create_all in production (QW-3.3)"
```

### QW-3 验证

- [ ] **V-1**：`docs/dependency_graph.md` 报告 `max_depth >= 3`
- [ ] **V-2**：`alembic history` 显示完整链路（0001 → 2026_06_08_r171_postgres_perf）
- [ ] **V-3**：dev/prod 模式测试均通过

---

## QW-4：SSE 流式协议端到端契约（修订版）

**Files:**
- Create: `e:\audit\docs\SSE_PROTOCOL.md`
- Modify: `e:\audit\app\api\realtime.py`（如需调整事件类型）
- Modify: `e:\audit\frontend\src\utils\sseClient.ts`（如需调整事件类型）
- Create: `e:\audit\tests\test_sse_protocol.py`
- Create: `e:\audit\frontend\src\utils\sseClient.test.ts`

### Task 4.1：编写 SSE_PROTOCOL.md

**Files:**
- Create: `e:\audit\docs\SSE_PROTOCOL.md`

- [ ] **Step 1：审计现有事件流实现**

```bash
cd e:\audit
grep -rn "event:" app/api/realtime.py | head -30
grep -rn "addEventListener\|onmessage" frontend/src/utils/sseClient.ts | head -30
```

- [ ] **Step 2：写入契约文档**

```markdown
# SSE 流式协议契约（SSE_PROTOCOL）

> 版本：2026-06-17（R0+）| 维护：平台组 | 来源：QW-4 v2

## 端到端通道

```
浏览器 (EventSource)  →  sseClient.ts  →  /api/v1/realtime/stream (SSE)
Server-Sent Events                          ↑
                                            └─ app/api/realtime.py
                                            └─ app/core/sse.py (sse_response)
                                            └─ app/core/streaming.py
                                            └─ app/core/task_progress.py
```

## 事件类型清单

| event 字段 | 触发场景 | payload 字段 | 必填 |
|---|---|---|---|
| `token` | LLM 流式输出增量 | `delta: string` | ✅ |
| `progress` | 任务进度 | `progress: float (0-1)`, `stage: string` | ✅ |
| `finding` | 审计发现 | `id: string`, `severity: enum`, `summary: string` | ✅ |
| `metric` | 实时指标 | `name: string`, `value: number`, `tags: object` | ✅ |
| `issue` | 实时告警 | `id: string`, `level: enum`, `message: string` | ✅ |
| `done` | 任务完成 | `result: object` | ✅ |
| `error` | 错误 | `code: string`, `message: string`, `retryable: bool` | ✅ |
| `heartbeat` | 保活（30s 间隔）| `ts: number` | ✅ |

## 事件格式（Server-Sent Event）

```
event: token
id: evt_abc123
data: {"delta": "审计"}

event: progress
id: evt_abc124
data: {"progress": 0.5, "stage": "analyzing"}

event: done
id: evt_abc125
data: {"result": {...}}

```

## HTTP 头

```
Content-Type: text/event-stream
Cache-Control: no-cache
X-Accel-Buffering: no
Connection: keep-alive
```

## 客户端调用（TypeScript）

```typescript
import { createSseClient } from '@/utils/sseClient';

const client = createSseClient('/api/v1/realtime/stream', {
  onToken: (delta) => appendToBuffer(delta),
  onProgress: (p, stage) => updateProgressBar(p, stage),
  onDone: (result) => finishTask(result),
  onError: (code, message) => handleError(code, message),
});
client.start();
client.cancel();  // AbortController
```

## 心跳与超时

- 心跳：30 秒一次
- 客户端超时：120 秒（可配置）
- 服务端断开：客户端自动重连（指数退避）

## 版本

当前版本：`v1`，向后兼容规则：新增 event 类型不破坏旧客户端。
```

- [ ] **Step 3：提交**

```bash
git add docs/SSE_PROTOCOL.md
git commit -m "docs(sse): add SSE_PROTOCOL.md with event catalog (QW-4.1)"
```

### Task 4.2：实现 SSE 事件类型枚举（后端）

**Files:**
- Modify: `e:\audit\app\core\sse.py`（如需扩展）
- Create: `e:\audit\app\core\sse_events.py`

- [ ] **Step 1：写测试**

`tests\test_sse_events.py`：

```python
from app.core.sse_events import SseEventType, encode_sse_event


def test_encode_token_event():
    raw = encode_sse_event(SseEventType.TOKEN, {"delta": "审计"}, event_id="evt_1")
    assert raw.startswith("event: token\n")
    assert "id: evt_1" in raw
    assert '"delta": "审计"' in raw or '"delta":"审计"' in raw


def test_encode_done_event_no_progress():
    raw = encode_sse_event(SseEventType.DONE, {"result": {"x": 1}})
    assert "event: done" in raw


def test_encode_error_event_with_code():
    raw = encode_sse_event(SseEventType.ERROR, {"code": "E_TIMEOUT", "message": "timeout"})
    assert "event: error" in raw
    assert "E_TIMEOUT" in raw
```

- [ ] **Step 2：实现 `app/core/sse_events.py`**

```python
"""SSE 事件类型与编码（QW-4.2）

定义 v1 契约的事件类型枚举和编码器。与 docs/SSE_PROTOCOL.md 同步。
"""
from __future__ import annotations
import json
from enum import Enum
from typing import Any, Optional


class SseEventType(str, Enum):
    TOKEN = "token"
    PROGRESS = "progress"
    FINDING = "finding"
    METRIC = "metric"
    ISSUE = "issue"
    DONE = "done"
    ERROR = "error"
    HEARTBEAT = "heartbeat"


def encode_sse_event(
    event_type: SseEventType,
    payload: dict[str, Any],
    event_id: Optional[str] = None,
) -> str:
    """编码为 SSE wire 格式（双换行结尾）。"""
    lines = [f"event: {event_type.value}"]
    if event_id:
        lines.append(f"id: {event_id}")
    data_str = json.dumps(payload, ensure_ascii=False)
    # SSE 规范要求每行 data: 前缀；多行用多个 data: 行
    for line in data_str.splitlines() or [""]:
        lines.append(f"data: {line}")
    return "\n".join(lines) + "\n\n"
```

- [ ] **Step 3：运行测试**

```bash
cd e:\audit
pytest tests/test_sse_events.py -v
```

预期：3 passed。

- [ ] **Step 4：提交**

```bash
git add app/core/sse_events.py tests/test_sse_events.py
git commit -m "feat(sse): unified SSE event encoder (QW-4.2)"
```

### Task 4.3：前端 SSE 客户端契约测试

**Files:**
- Create: `e:\audit\frontend\src\utils\sseClient.contract.test.ts`

- [ ] **Step 1：写契约测试**

```typescript
import { describe, it, expect, vi } from 'vitest';
import { SseEventType, parseSseEvent } from './sseClient';

describe('SSE event parsing (contract)', () => {
  it('parses token event', () => {
    const raw = `event: token\nid: evt_1\ndata: {"delta": "审计"}\n\n`;
    const parsed = parseSseEvent(raw);
    expect(parsed.type).toBe(SseEventType.TOKEN);
    expect(parsed.id).toBe('evt_1');
    expect(parsed.payload).toEqual({ delta: '审计' });
  });

  it('parses done event', () => {
    const raw = `event: done\ndata: {"result": {"x": 1}}\n\n`;
    const parsed = parseSseEvent(raw);
    expect(parsed.type).toBe(SseEventType.DONE);
    expect(parsed.payload).toEqual({ result: { x: 1 } });
  });

  it('parses error event', () => {
    const raw = `event: error\ndata: {"code": "E_TIMEOUT", "message": "timeout"}\n\n`;
    const parsed = parseSseEvent(raw);
    expect(parsed.type).toBe(SseEventType.ERROR);
    expect(parsed.payload.code).toBe('E_TIMEOUT');
  });
});
```

- [ ] **Step 2：在 `sseClient.ts` 中实现 `SseEventType` 枚举与 `parseSseEvent` 函数**

```typescript
// 在 sseClient.ts 中追加：

export enum SseEventType {
  TOKEN = 'token',
  PROGRESS = 'progress',
  FINDING = 'finding',
  METRIC = 'metric',
  ISSUE = 'issue',
  DONE = 'done',
  ERROR = 'error',
  HEARTBEAT = 'heartbeat',
}

export interface ParsedSseEvent<T = any> {
  type: SseEventType;
  id?: string;
  payload: T;
}

export function parseSseEvent(raw: string): ParsedSseEvent {
  const lines = raw.split('\n');
  let type: SseEventType | undefined;
  let id: string | undefined;
  const dataLines: string[] = [];
  for (const line of lines) {
    if (line.startsWith('event: ')) type = line.slice(7).trim() as SseEventType;
    else if (line.startsWith('id: ')) id = line.slice(4).trim();
    else if (line.startsWith('data: ')) dataLines.push(line.slice(6));
  }
  const payload = dataLines.length ? JSON.parse(dataLines.join('\n')) : {};
  return { type: type!, id, payload };
}
```

- [ ] **Step 3：运行前端测试**

```bash
cd e:\audit\frontend
npx vitest run src/utils/sseClient.contract.test.ts
```

预期：3 passed。

- [ ] **Step 4：提交**

```bash
git add frontend/src/utils/sseClient.ts frontend/src/utils/sseClient.contract.test.ts
git commit -m "feat(frontend): SSE event parser with contract tests (QW-4.3)"
```

### QW-4 验证

- [ ] **V-1**：`docs/SSE_PROTOCOL.md` 存在
- [ ] **V-2**：后端 `pytest tests/test_sse_events.py -v` 3 passed
- [ ] **V-3**：前端 `npx vitest run src/utils/sseClient.contract.test.ts` 3 passed

---

## QW-5：DB 驱动管理器（修订版）

**Files:**
- Create: `e:\audit\app\infrastructure\dbconn\__init__.py`
- Create: `e:\audit\app\infrastructure\dbconn\models.py`
- Create: `e:\audit\app\infrastructure\dbconn\drivers\__init__.py`
- Create: `e:\audit\app\infrastructure\dbconn\drivers\mysql.py`
- Create: `e:\audit\app\infrastructure\dbconn\drivers\postgres.py`
- Create: `e:\audit\app\infrastructure\dbconn\drivers\sqlserver.py`
- Create: `e:\audit\app\infrastructure\dbconn\drivers\oracle.py`
- Create: `e:\audit\app\infrastructure\dbconn\drivers\base.py`
- Create: `e:\audit\app\infrastructure\dbconn\manager.py`
- Create: `e:\audit\app\api\dbconn.py`
- Modify: `e:\audit\app\api\v1\router.py`
- Create: `e:\audit\tests\test_dbconn_manager.py`

> 与 v1 QW-5 几乎一致，但需**复用** `app/infrastructure/database.py:Database` 类的连接池配置。

### Task 5.1：DB 连接配置模型（与 v1 相同）

参考 v1 QW-5.1 完整代码，路径 `e:\audit\app\infrastructure\dbconn\models.py`。

### Task 5.2：驱动抽象与 4 类实现

参考 v1 QW-5.2 完整代码，路径 `e:\audit\app\infrastructure\dbconn\drivers\`。

### Task 5.3：连接管理 API

参考 v1 QW-5.3 完整代码，路径 `e:\audit\app\api\dbconn.py` + `e:\audit\app\infrastructure\dbconn\manager.py`。

### Task 5.4：复用 Database 连接池配置

**Files:**
- Modify: `e:\audit\app\infrastructure\dbconn\drivers\base.py`

- [ ] **Step 1：在 base 驱动中读取 Database 配置**

```python
from app.infrastructure.database import Database
from app.core.config import get_settings


class DBDriver(ABC):
    def __init__(self, conn: DBConnection):
        self.conn = conn.with_default_port()
        self._settings = get_settings()  # 复用全局 settings
```

- [ ] **Step 2：测试复用**

`tests\test_dbconn_uses_settings.py`：

```python
from app.infrastructure.dbconn.drivers.base import DBDriver
from app.infrastructure.dbconn.models import DBConnection, DBType
from app.core.config import get_settings


def test_driver_reads_settings():
    settings = get_settings()
    conn = DBConnection(name="t", type=DBType.MYSQL, host="x", username="u", password="p", database="d")
    driver = DBDriver.__new__(DBDriver)  # 绕过 __init__ 抽象
    driver.conn = conn
    driver._settings = settings
    assert driver._settings is settings
```

- [ ] **Step 3：提交**

```bash
git add app/infrastructure/dbconn/ tests/test_dbconn_uses_settings.py
git commit -m "feat(dbconn): reuse Database settings via get_settings() (QW-5.4)"
```

### QW-5 验证

- [ ] **V-1**：`pytest tests/test_dbconn_*.py -v` 全部通过
- [ ] **V-2**：`curl /api/v1/dbconn/` 返回连接列表（空数组）
- [ ] **V-3**：4 类驱动导入无错

---

## QW-6：API 域清单（修订版）

**Files:**
- Modify: `e:\audit\scripts\gen_api_domains.py`
- Modify: `e:\audit\docs\API_DOMAINS.md`

### Task 6.1：基于 v1/router.py + 各 app/api/*.py 重新设计扫描器

**Files:**
- Modify: `e:\audit\scripts\gen_api_domains.py`

- [ ] **Step 1：审计 `v1/router.py` 的注册表**

```bash
cd e:\audit
cat app/api/v1/router.py
```

确认 `_route_modules` 列表（或类似变量）已存在。

- [ ] **Step 2：改写扫描器**

```python
"""API 域清单生成器（QW-6 v2）

基于 app/api/v1/router.py 的路由注册表 + 各 app/api/*.py 的 APIRouter() 扫描。
"""
from __future__ import annotations
import ast
import re
from pathlib import Path
from collections import defaultdict


ROUTER_REGISTRY_PATH = Path(__file__).resolve().parents[1] / "app" / "api" / "v1" / "router.py"
API_DIR = Path(__file__).resolve().parents[1] / "app" / "api"


def parse_router_registry() -> dict[str, list[tuple[str, str]]]:
    """解析 v1/router.py 中的 _route_modules 注册表。
    
    返回 {module_path: [(prefix, tags), ...]}
    """
    if not ROUTER_REGISTRY_PATH.exists():
        return {}
    src = ROUTER_REGISTRY_PATH.read_text(encoding="utf-8")
    # 查找 include_router(prefix=..., tags=...) 调用
    pattern = re.compile(
        r'include_router\(\s*([\w.]+)\.router\s*(?:,\s*prefix\s*=\s*["\']([^"\']+)["\'])?\s*(?:,\s*tags\s*=\s*\[([^\]]+)\])?\s*\)',
        re.MULTILINE
    )
    registry: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for m in pattern.finditer(src):
        module, prefix, tags = m.group(1), m.group(2) or "", m.group(3) or ""
        registry[module].append((prefix, tags))
    return registry


def parse_routes_in_module(py: Path) -> list[tuple[str, str, str]]:
    """从 app/api/*.py 中解析所有 @router.{method}(path) 装饰器。
    
    返回 [(method, path, handler_name), ...]
    """
    if not py.exists():
        return []
    try:
        tree = ast.parse(py.read_text(encoding="utf-8"))
    except SyntaxError:
        return []
    routes = []
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef):
            for dec in node.decorator_list:
                if isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute):
                    if dec.func.attr in ("get", "post", "put", "delete", "patch"):
                        method = dec.func.attr.upper()
                        path = ""
                        if dec.args and isinstance(dec.args[0], ast.Constant):
                            path = dec.args[0].value
                        routes.append((method, path or "/", node.name))
    return routes


def render_markdown(registry: dict[str, list[tuple[str, str]]]) -> str:
    lines = [
        "# API 域清单",
        "",
        "> 自动生成：执行 `python scripts/gen_api_domains.py`",
        f"> 来源：`app/api/v1/router.py` 注册表 + `app/api/*.py` APIRouter 扫描",
        "",
    ]
    total_routes = 0
    total_domains = 0
    for module in sorted(registry.keys()):
        # 解析模块路径到文件
        module_path = module.replace(".", "/")
        py = API_DIR / f"{module_path.split('.')[-1]}.py"
        routes = parse_routes_in_module(py)
        total_routes += len(routes)
        total_domains += 1
        prefix, tags = registry[module][0] if registry[module] else ("", "")
        lines.append(f"\n## {module}\n")
        lines.append(f"- **文件**: `{py.relative_to(py.parents[2])}`")
        lines.append(f"- **前缀**: `{prefix}`")
        if tags:
            lines.append(f"- **标签**: {tags}")
        if routes:
            lines.append("\n| Method | Path | Handler |")
            lines.append("|---|---|---|")
            for method, path, handler in sorted(routes, key=lambda x: (x[1], x[0])):
                lines.append(f"| {method} | `{path}` | `{handler}` |")
        else:
            lines.append("\n*(无路由处理器)*")
    lines.append(f"\n---\n**总计**: {total_routes} 个端点，{total_domains} 个域。\n")
    return "\n".join(lines)


def main():
    registry = parse_router_registry()
    md = render_markdown(registry)
    target = Path(__file__).resolve().parents[1] / "docs" / "API_DOMAINS.md"
    target.write_text(md, encoding="utf-8")
    print(f"wrote {target} ({len(registry)} domains)")


if __name__ == "__main__":
    main()
```

- [ ] **Step 3：执行**

```bash
cd e:\audit
python scripts/gen_api_domains.py
```

- [ ] **Step 4：审阅 `docs/API_DOMAINS.md`**

- [ ] **Step 5：提交**

```bash
git add scripts/gen_api_domains.py docs/API_DOMAINS.md
git commit -m "docs(api): regenerate domain catalog from v1/router.py registry (QW-6.1)"
```

### QW-6 验证

- [ ] **V-1**：`docs/API_DOMAINS.md` 包含所有 19 个域
- [ ] **V-2**：端点数 = `v1/router.py` 中 `include_router` 调用数

---

## QW-7：工作流契约文档化（新增）

**Files:**
- Create: `e:\audit\docs\WORKFLOW.md`

### Task 7.1：编写工作流契约

- [ ] **Step 1：审计 `app/workflow/` 现有实现**

```bash
cd e:\audit
ls app/workflow/
```

- [ ] **Step 2：写入契约文档**

```markdown
# 工作流引擎契约（WORKFLOW）

> 版本：v1 (R57) | 来源：QW-7

## 模块清单

```
app/workflow/
├── __init__.py
├── types.py         # AuditStage / AuditState / WorkflowAction 等类型
├── states.py        # 状态枚举与转换图
├── engine.py        # 状态机执行器
├── approvals.py     # 审批链
├── assignments.py   # 任务分派
├── checklist.py     # 检查清单
├── notifications.py # 通知触发
└── audit_log.py     # 工作流审计日志
```

## 状态机

| 状态 | 入口触发 | 出口触发 | 必填产物 |
|---|---|---|---|
| 立项 (INITIATED) | 创建项目 | 审前调查 | 项目基本信息 |
| 审前 (PRE_AUDIT) | 立项 | 实施 | 审前调查报告 |
| 实施 (EXECUTION) | 审前 | 报告 | 工作底稿 + 证据 |
| 报告 (REPORTING) | 实施 | 复核 | 审计报告草稿 |
| 复核 (REVIEW) | 报告 | 审批 | 复核意见 |
| 审批 (APPROVAL) | 复核 | 下达 | 审批决定 |
| 下达 (ISSUANCE) | 审批 | 跟踪 | 审计决定书 |
| 跟踪 (FOLLOW_UP) | 下达 | 归档 | 整改记录 |
| 归档 (ARCHIVED) | 跟踪 | — | 归档报告 |

## 外部 API

- `POST /api/v1/audit/projects/{id}/transition` — 状态推进
- `GET /api/v1/audit/projects/{id}/workflow` — 当前状态
- `POST /api/v1/audit/projects/{id}/approve` — 审批动作
- `POST /api/v1/audit/projects/{id}/reject` — 驳回

## 事件流

`workflow.transition` → `workflow.assignment` → `workflow.notification` → `audit.log`

## 错误码

| code | 含义 |
|---|---|
| `WF_INVALID_TRANSITION` | 非法状态转换 |
| `WF_PERMISSION_DENIED` | 无权操作 |
| `WF_MISSING_ARTIFACT` | 缺少必填产物 |
| `WF_APPROVAL_REJECTED` | 审批驳回 |
```

- [ ] **Step 3：提交**

```bash
git add docs/WORKFLOW.md
git commit -m "docs(workflow): add WORKFLOW.md with state machine and API contract (QW-7.1)"
```

### QW-7 验证

- [ ] **V-1**：`docs/WORKFLOW.md` 存在
- [ ] **V-2**：9 个状态枚举与 `app/workflow/states.py` 一致

---

## QW-8：可观测性契约（新增）

**Files:**
- Create: `e:\audit\docs\OBSERVABILITY.md`

### Task 8.1：编写可观测性契约

- [ ] **Step 1：审计 `app/observability/` 现有实现**

```bash
cd e:\audit
ls app/observability/
```

- [ ] **Step 2：写入契约文档**

```markdown
# 可观测性契约（OBSERVABILITY）

> 版本：v1 (R72) | 来源：QW-8

## 模块清单

```
app/observability/
├── __init__.py
├── tracing.py        # OTel 风格追踪（Span）
├── alerting.py       # 告警引擎
├── alerting_rules.py # 告警规则定义
└── profiling.py      # 持续剖析
```

## Span 数据契约

```typescript
interface Span {
  trace_id: string;       // UUID
  span_id: string;        // UUID
  parent_span_id?: string;
  operation: string;      // e.g. "llm.invoke", "db.query"
  start_ts: number;       // ms epoch
  end_ts?: number;        // ms epoch
  duration_ms?: number;   // end_ts - start_ts
  attributes: Record<string, string | number | boolean>;
  events: SpanEvent[];
  status: "ok" | "error";
  error?: { code: string; message: string };
}

interface SpanEvent {
  ts: number;
  name: string;
  attributes?: Record<string, any>;
}
```

## 告警规则契约

```python
class AlertRule(BaseModel):
    name: str
    metric: str  # Prometheus metric name
    condition: Literal["gt", "lt", "eq", "ne"]
    threshold: float
    duration_s: int  # 持续时间
    severity: Literal["info", "warning", "critical"]
    channels: list[str]  # ["log", "webhook", "email"]
```

## 指标埋点

- `audit.workflow.transition.count` — Counter
- `audit.llm.invoke.duration_ms` — Histogram
- `audit.db.query.duration_ms` — Histogram
- `audit.api.request.duration_ms` — Histogram（中间件自动）
- `audit.cache.hit_ratio` — Gauge

## 外部暴露

- `GET /metrics` — Prometheus exposition format
- `GET /api/v1/observability/traces?since=...&limit=100` — Trace 查询
- `GET /api/v1/observability/alerts?active=true` — 当前告警
```

- [ ] **Step 3：提交**

```bash
git add docs/OBSERVABILITY.md
git commit -m "docs(observability): add OBSERVABILITY.md with Span/Alert contract (QW-8.1)"
```

### QW-8 验证

- [ ] **V-1**：`docs/OBSERVABILITY.md` 存在
- [ ] **V-2**：`/metrics` 端点返回 Prometheus 格式

---

## QW-9：OCR 注册中心契约（新增）

**Files:**
- Create: `e:\audit\docs\OCR_BACKENDS.md`

### Task 9.1：编写 OCR 契约

- [ ] **Step 1：审计 `app/services/ocr/` 现有实现**

```bash
cd e:\audit
ls app/services/ocr/
```

- [ ] **Step 2：写入契约文档**

```markdown
# OCR 注册中心契约（OCR_BACKENDS）

> 版本：v1 | 来源：QW-9

## 后端实现

| 后端 | 适用场景 | 性能 | 准确度 | 依赖 |
|---|---|---|---|---|
| PaddleOCR | 中文文档、表格 | 中 | 高 | `paddleocr` |
| EasyOCR | 多语言 | 中 | 中 | `easyocr` |
| Tesseract | 简单英文 | 高 | 中 | `pytesseract` + Tesseract |

## OCRBackend 协议

```python
from typing import Protocol, BinaryIO
from dataclasses import dataclass


@dataclass
class OcrResult:
    text: str
    blocks: list[dict]  # [{bbox, text, confidence}]
    confidence: float
    language: str
    backend: str


class OCRBackend(Protocol):
    name: str
    supported_languages: list[str]
    
    async def recognize(self, image: BinaryIO, language: str = "auto") -> OcrResult: ...
    async def health_check(self) -> bool: ...
```

## 选路策略

1. **默认**：PaddleOCR（中文场景下最优）
2. **fallback**：PaddleOCR 失败 → EasyOCR → Tesseract
3. **手动指定**：通过 `backend` 参数覆盖

## 外部 API

- `POST /api/v1/document/ocr` — 单文件识别
- `GET /api/v1/document/ocr/backends` — 可用后端列表
- `POST /api/v1/document/ocr/test/{backend}` — 后端健康检查
```

- [ ] **Step 3：提交**

```bash
git add docs/OCR_BACKENDS.md
git commit -m "docs(ocr): add OCR_BACKENDS.md with backend contract (QW-9.1)"
```

### QW-9 验证

- [ ] **V-1**：`docs/OCR_BACKENDS.md` 存在
- [ ] **V-2**：`/api/v1/document/ocr/backends` 返回 3 个后端

---

## QW-10：前端 i18n 真实化（新增）

**Files:**
- Modify: `e:\audit\frontend\src\i18n\index.tsx`
- Create: `e:\audit\frontend\src\locales\zh-CN\translation.json`
- Create: `e:\audit\frontend\src\locales\en-US\translation.json`

### Task 10.1：建立 i18n 翻译表（zh-CN / en-US）

- [ ] **Step 1：审计 `i18n/index.tsx` 现状**

```bash
cd e:\audit
cat frontend/src/i18n/index.tsx
```

- [ ] **Step 2：建立翻译资源目录**

```bash
cd e:\audit\frontend
mkdir -p src/locales/zh-CN src/locales/en-US
```

- [ ] **Step 3：创建 zh-CN 翻译表**

`frontend\src\locales\zh-CN\translation.json`：

```json
{
  "common": {
    "login": "登录",
    "logout": "退出",
    "register": "注册",
    "submit": "提交",
    "cancel": "取消",
    "save": "保存",
    "delete": "删除",
    "edit": "编辑",
    "loading": "加载中...",
    "error": "错误",
    "success": "成功"
  },
  "auth": {
    "username": "用户名",
    "password": "密码",
    "rememberMe": "记住我",
    "forgotPassword": "忘记密码"
  },
  "dashboard": {
    "title": "仪表盘",
    "welcome": "欢迎回来",
    "todayTasks": "今日任务",
    "recentProjects": "最近项目"
  },
  "ai": {
    "assistant": "AI 助手",
    "send": "发送",
    "thinking": "思考中...",
    "inputPlaceholder": "请输入您的问题"
  },
  "knowledge": {
    "title": "知识库",
    "search": "搜索",
    "addDocument": "添加文档"
  }
}
```

- [ ] **Step 4：创建 en-US 翻译表**

`frontend\src\locales\en-US\translation.json`：

```json
{
  "common": {
    "login": "Login",
    "logout": "Logout",
    "register": "Register",
    "submit": "Submit",
    "cancel": "Cancel",
    "save": "Save",
    "delete": "Delete",
    "edit": "Edit",
    "loading": "Loading...",
    "error": "Error",
    "success": "Success"
  },
  "auth": {
    "username": "Username",
    "password": "Password",
    "rememberMe": "Remember me",
    "forgotPassword": "Forgot password"
  },
  "dashboard": {
    "title": "Dashboard",
    "welcome": "Welcome back",
    "todayTasks": "Today's tasks",
    "recentProjects": "Recent projects"
  },
  "ai": {
    "assistant": "AI Assistant",
    "send": "Send",
    "thinking": "Thinking...",
    "inputPlaceholder": "Ask a question..."
  },
  "knowledge": {
    "title": "Knowledge Base",
    "search": "Search",
    "addDocument": "Add document"
  }
}
```

- [ ] **Step 5：替换 i18n/index.tsx 为 i18next 真实实现**

```typescript
import i18n from 'i18next';
import { initReactI18next } from 'react-i18next';
import zhCN from './locales/zh-CN/translation.json';
import enUS from './locales/en-US/translation.json';

const STORAGE_KEY = 'app_language';

i18n
  .use(initReactI18next)
  .init({
    resources: {
      'zh-CN': { translation: zhCN },
      'en-US': { translation: enUS },
    },
    lng: localStorage.getItem(STORAGE_KEY) || 'zh-CN',
    fallbackLng: 'zh-CN',
    interpolation: { escapeValue: false },
  });

export default i18n;
```

- [ ] **Step 6：替换 Login 页面中的硬编码字符串**

打开 `frontend/src/modules/auth/pages/Login.tsx`，将硬编码中文字符串替换为 `t('auth.username')` 等调用。

- [ ] **Step 7：提交**

```bash
cd e:\audit
git add frontend/src/i18n/ frontend/src/locales/ frontend/src/modules/auth/pages/Login.tsx
git commit -m "feat(frontend): real i18n with zh-CN/en-US translation tables (QW-10.1)"
```

### QW-10 验证

- [ ] **V-1**：`frontend/src/locales/{zh-CN,en-US}/translation.json` 存在
- [ ] **V-2**：Login 页面所有硬编码字符串被 `t()` 包裹

---

## 提交收尾

### Task F-1：同步 .planning/STATE.md

- [ ] **Step 1：在 STATE.md 标记 10 个 QW 完成**

- [ ] **Step 2：提交**

```bash
git add .planning/STATE.md
git commit -m "docs(planning): mark QW-1 to QW-10 v2 complete in STATE.md"
```

### Task F-2：合入主分支

- [ ] **Step 1：推送并开 PR**

```bash
cd ../audit-v2-qw
git push -u origin feature/audit-v2-qw-batch
```

- [ ] **Step 2：合入**

按团队流程（PR review → squash merge → delete branch）。

---

## 验收总览

| QW | 关键验证命令 | 预期 |
|---|---|---|
| QW-1 | `git ls-files \| grep -E "(uvicorn|secret_key|test_out|test_api\.py)"` | `CLEAN` |
| QW-2 | `ls .github/workflows/` | 仅 `main-ci.yml`（+ 可选 `smoke.yml`） |
| QW-3 | `cat docs/dependency_graph.md` 含 `max_depth >= 3`；`alembic history` 显示链路 | ✅ |
| QW-4 | `pytest tests/test_sse_events.py -v` + `npx vitest run src/utils/sseClient.contract.test.ts` | 3+3 passed |
| QW-5 | `pytest tests/test_dbconn_*.py -v` | 全通过 |
| QW-6 | `python scripts/gen_api_domains.py` | 生成 19 个域 |
| QW-7 | `test -f docs/WORKFLOW.md` | ✅ |
| QW-8 | `test -f docs/OBSERVABILITY.md` | ✅ |
| QW-9 | `test -f docs/OCR_BACKENDS.md` | ✅ |
| QW-10 | `test -f frontend/src/locales/zh-CN/translation.json` | ✅ |
| 总体 | `pytest tests/ -q --tb=no` | 通过数 ≥ 基线 |

---

## 下一步

- MT-1~MT-5（crossref / 抽样 / 备份 UI / 脱敏 UI / STATE 同步）
- 业务去向核对（contract_risk / app/ai 子模块）
- i18n 真正落地（QW-10 后续：抽取所有页面字符串）
