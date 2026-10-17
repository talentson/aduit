# 仓库卫生规范（REPO_HYGIENE）

> **版本**：2026-06-17（R0+ 重构后） | **维护**：平台组 | **来源**：QW-1 v2

---

## 1. 原则

仓库**只保留可演进、可复现、可分发的资产**。任何**运行时产物、临时输出、调试脚本、IDE 状态**一律不入库。

---

## 2. 强制 .gitignore 项

### 2.1 运行时产物（`data/` 目录）

| 路径 | 类型 | 处置 |
|---|---|---|
| `data/.secret_key` | 持久化密钥 | **必须**由启动器自动生成，绝不入库 |
| `data/.startup_report` | 启动报告 | gitignore |
| `data/audit.db-shm` / `data/audit.db-wal` | SQLite WAL | gitignore（已被 `data/*.db` 覆盖） |
| `data/uvicorn*.err` / `data/uvicorn*.out` | 启动日志 | gitignore |
| `data/uvicorn_r*.out` | R 轮次日志 | gitignore |
| `data/perf_report_*.json` | 性能报告 | gitignore |
| `data/r*_*_output*.txt` | R 轮次输出 | gitignore |
| `data/r*_*_output_v*.txt` | R 轮次多版本输出 | gitignore |
| `data/r*_deliverables.json` | 交付物清单 | gitignore |
| `data/r*_perf_report.json` | R 性能报告 | gitignore |
| `data/r*_stability_report.json` | R 稳定性报告 | gitignore |
| `data/FINAL_150_ROUNDS_REPORT.json` | 总报告 | gitignore |
| `data/ait_dataset/` | AI 训练集 | gitignore |
| `data/audit_rules.json` | 运行时规则 | gitignore |
| `data/compliance_reports/` | 合规报告 | gitignore |
| `data/evolution/` | 演化数据 | gitignore |
| `data/quality_reports/` | 质量报告 | gitignore |
| `data/vector_index/` / `data/vector_index_backup/` | 向量索引 | gitignore |
| `data/graph_exports/` | 图谱导出 | gitignore |
| `data/test_backups/` | 测试备份 | gitignore |
| `data/sft/` | SFT 训练数据 | gitignore（如需保留，迁入 `data/sft/` 但不入版本） |
| `data/lora_dryrun/` | LoRA dryrun 配置 | gitignore |
| `data/frontend_sdk/` | SDK 生成产物 | gitignore |

### 2.2 顶层散落

| 路径 | 处置 |
|---|---|
| `test_out*.txt` / `test_final.txt` / `test_phase1_*.txt` | 删除或迁入 `scripts/verify/` |
| `verify_e2e_output.txt` | 删除 |
| `test_api.py` / `test_analyze.py` | 迁入 `tests/legacy/` |
| `tests_e2e_audit.py` / `tests_e2e_r18_r20.py` | 迁入 `tests/legacy/` |
| `verify_e2e.py` / `verify_integration.py` | 迁入 `scripts/verify/` |
| `diagnose_login.py` | 迁入 `scripts/diag/` |
| `_syntax_check.py` / `_validate_syntax.py` | 迁入 `scripts/verify/` |
| `verify_fixes.ps1` | 迁入 `scripts/` |
| `ANALYSIS_REPORT_check.txt` | 删除 |

### 2.3 IDE 状态

| 路径 | 处置 |
|---|---|
| `.codeartsdoer/` | gitignore（Trae IDE 本地状态） |
| `.arts/` / `.trae/` / `.lingma/` | gitignore（已存在） |

### 2.4 二进制

| 扩展名 | 处置 |
|---|---|
| `*.docx` / `*.pdf` | gitignore（资源已在 `资源收集/`） |
| `*.docx` / `*.pdf` 在 `docs/**/*.md` 与 `资源收集/**/*.md` | 保留（白名单） |

---

## 3. 目录组织

| 类别 | 路径 | 说明 |
|---|---|---|
| 业务测试 | `tests/` | pytest 主测试 |
| 回归/历史测试 | `tests/legacy/` | 顶层散落迁入 |
| 验证脚本 | `scripts/verify/` | 启动验证、语法检查 |
| 诊断脚本 | `scripts/diag/` | 临时问题诊断 |
| 资源库 | `资源收集/` / `knowledge_base/` | 法规/案例/文书/培训/图集 |
| 部署 | `deploy/` / `docker/` / `kubernetes/` | 多环境部署 |
| 文档 | `docs/` / `.planning/` | 架构/计划/状态/ADR |
| 顶层文档 | `README.md` / `ANALYSIS_REPORT.md` / `RUNBOOK.md` / `DEPLOYMENT_CHECKLIST.md` / `CONTRIBUTING.md` | 入门/审计/运维 |

---

## 4. 运行时产物管理

### 4.1 启动期检测

`app/main.py` 或 `app/core/startup.py` 启动时应检测：
- `data/.secret_key` 不存在 → 自动生成（绝不入库）
- `data/uvicorn*.err/out` 存在 → 提示清理（不自动删除）
- `data/r*_*` 存在 → 提示归档（不自动删除）

### 4.2 持久化数据

- **数据库**：`data/audit.db`（dev）/ 外部 PostgreSQL（prod）
- **配置**：`app/core/config.py` Pydantic Settings 集中管理
- **密钥**：`data/.secret_key`（gitignore）+ 环境变量 / KMS 兜底

---

## 5. CI 检查（QW-2 协同）

`.github/workflows/main-ci.yml` 中应加入 `repo-hygiene` job：

```yaml
- name: Block runtime artifacts
  run: |
    STAGED=$(git diff --staged --name-only 2>/dev/null || true)
    echo "$STAGED" | grep -E "^(data/uvicorn|data/r.*_output|test_out.*\.txt|data/\.secret_key|data/\.startup_report|test_api\.py|test_analyze\.py|tests_e2e_audit\.py|diagnose_login\.py)" && {
      echo "::error::Repository hygiene violation: runtime/script files should not be committed";
      exit 1;
    } || echo "Hygiene OK"
```

---

## 6. 验收命令

```bash
# 验证所有运行时产物未被 git 跟踪
# 模式必须与 main-ci.yml 的 repo-hygiene job 一致地"从路径开头锚定"：
# 旧写法 `(uvicorn|\.secret_key|test_api\.py|...)` 未锚定，会把合法文件
# （如 tests/test_api.py，10 条通过的真实用例）也判为 VIOLATION，
# 使这条验收命令常年"红"，从而失去意义。
git ls-files | grep -E "^(data/uvicorn|data/r.*_output|test_out.*\.txt|data/\.secret_key|data/\.startup_report|test_api\.py|test_analyze\.py|tests_e2e_audit\.py|diagnose_login\.py)" \
  && echo "VIOLATION" || echo "Hygiene OK"

# 2026-10-17 复检：上面的命令输出 `Hygiene OK`。此前 data/.secret_key、
# data/uvicorn*.out|err、data/frontend_sdk/、data/test_backups/ 都违反本表
# 第 19/22/23/38/41 行的规定（原因是入库早于 .gitignore 规则，而规则对已跟踪
# 文件无效），现已全部从索引移除（磁盘保留）。详见 docs/KNOWN_GAPS.md N24。

# 验证保留的两个整理目录仍存在
# （tests/legacy 已于 2026-10-17 随一次性脚本清理删除，故从验收项移除）
test -d scripts/verify && test -d scripts/diag && echo "DIRS OK"

# 验证本文档存在
test -f docs/REPO_HYGIENE.md && echo "DOC OK"
```

---

## 7. 演进记录

| 日期 | 变更 | 来源 |
|---|---|---|
| 2026-05-15 | 初版（仅简单规则） | 旧 `docs/REPO_HYGIENE.md` |
| 2026-06-17 | R0+ 重构后大幅扩展 | QW-1 v2 |

---

*维护：平台组 | 最后更新：2026-06-17*
