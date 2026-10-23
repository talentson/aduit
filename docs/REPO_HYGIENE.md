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

### 2.5 凭据值（不是运行产物，但同一条红线：不许进仓库，也不许进"红的时候会被归档"的地方）

现量于 `f7a73c8`（2026-10-23，Task 9 复审轮之后）。重量方法在最后一行，**别抄这里的数**。

| 面 | 含测试默认 admin 口令**值本身**的位置 | 处置 |
|---|---|---|
| 文档（`README.md`、`docs/*.md`、`*.bat`） | **0 处** | 本轮清出：DEPLOYMENT 的"默认登录"、README:124-125、PRODUCTION_CHECKLIST 那条勾 —— 全部改成给出处不贴值 |
| tracked 工件（`.superpowers/` 下已入库的） | **0 处** | 两处已脱敏（`t8_wi1_red.txt`、`msg_wiK.txt`），只换那一个值、留文件头声明；原值仍在 git 历史（不重写历史、不 amend） |
| tracked 非文档面（`git ls-files` 全量，不估） | **18 个文件 / 24 行**：代码测试 14/20、CI 定义 1/1（`.github/workflows/main-ci.yml`）、启动脚本 3/3（`start*.ps1/.sh`） | 这些值是要真登录的功能常量（含 R-H9 冻结的 `scripts/ci_local.py`）⇒ 收敛它需要 env 化改造，**登记为发现 F-17，不在本轮动** |
| —— 更正 | 本行第一版写的是"**13 个文件 / 19 行**"，那是我只扫 `README/docs/scripts/tests/app/*.bat` 的**选择集**，漏了 `.github/`、`rebuild_graph.py` 与三个 `start*` 脚本 | **同一课又犯一次**：从枚举出来的输入清单算出的数是下界，不是总体（`evidence-grade-report` 检查 11）。总量必须从 `git ls-files` 起算 —— 就是下面那段命令的写法 |
| 本机 gitignored（`.superpowers/sdd/`、`tmp/`） | **116 个文件** | 不入库（`git clean -dx` 或换机器就没了）；里面还有 `.diff` 与 `hermetic_*` 整树快照 —— 这正是那两棵树**必须**保持 ignored 的理由 |

规则三条，都是本轮被逼出来的：

1. **断言消息里不许有整份文件，也不许有值本身。** `assert needle not in text, bat` 在红时把
   `bat` 原样打进报告；而 pytest 的断言重写连 `assert x not in raw, raw` 这种写法也会把
   **左操作数的原值**印出来 ⇒ 泄漏类判据一律"**先算布尔、消息只放类别与摘要**"
   （`tests/test_hush_executor.py` 的 JSON 红线那一段是参考姿势，摘要求 sha256 前 12 位即可）。
2. **一个值的权威副本只有一份。** 开发库 md5 那类"要被钉住的值"只准待在
   `.superpowers/claims/hush.tsv` 的命令里（当前 3 行 + `.expected` 的钉值），
   散文、代码块、复验命令都只指它、用截断形式（如 `e3bc…`）——
   每多一处诚实引用，下一次换值就多一处要同步（2026-10-23 一天内现场成立四次）。
3. **值本身出现在 `docs/` 里，即使是否认句式也算泄漏。** README 从前写
   "因此不存在'默认密码 `<值>`'这种全局固定凭据" —— 一手否认一手印值，读起来还像是有依据。
   改成不引值的说法，出处交给源码行。

重量（复制即用；不打印值，只报各面的命中文件数与行数）：

```bash
.venv/Scripts/python.exe -X utf8 - <<'PY'
import pathlib, subprocess

src = pathlib.Path("tests/conftest.py").read_text(encoding="utf-8")
line = next(l for l in src.splitlines() if 'setdefault("DEFAULT_ADMIN_PASSWORD"' in l)
V = line.split('"DEFAULT_ADMIN_PASSWORD",')[1].strip().rstrip(")").strip('"')
print("值长度 =", len(V), "（不打印值本身）")
files = subprocess.run(["git", "-c", "safe.directory=*", "ls-files"],
                       capture_output=True, text=True, encoding="utf-8").stdout.splitlines()
rows = []
for rel in files:
    p = pathlib.Path(rel)
    if p.is_file() and V in p.read_text(encoding="utf-8", errors="replace"):
        rows.append((rel, p.read_text(encoding="utf-8", errors="replace").count(V)))
for f, n in sorted(rows):
    print(f"  {f} : {n}")
print("tracked 含值文件 =", len(rows), "/ 行 =", sum(n for _, n in rows))
print("文档面 =", sum(1 for f, _ in rows if f.startswith(("docs/", "README")) or f.endswith(".bat")))
PY
```

> 这段在 `f7a73c8` 上跑过：输出 `tracked 含值文件 = 18 / 行 = 24`、`文档面 = 0`，与上面那张表对得上。
> `safe.directory='*'` 只在这台机器需要（D: 盘归另一个 SID，见 `local-windows-exec`）；
> 正常克隆上把它去掉即可。**总体从 `git ls-files` 起算，不要从一份目录清单起算。**
> 第一版这里写的是一段正则（`re.search(...)`），从文档里抄出来会抛 `unterminated character set` ——
> 也就是我自己技能里那条「命令要当场跑一遍再发布」的反例，被我自己犯了一次；已换成不依赖正则的取法。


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
| 2026-10-23 | 新增 §2.5「凭据值」：文档面与 tracked 工件面清到 0 处，代码/测试面 13 文件 19 行登记为 F-17；断言消息与「红的时候会被归档」那条红线写进规则 | Task 9 两路复审（`t9_review_R1_machinery.md` I-5 / `t9_review_R2_claims.md` I-5） |

---

*维护：平台组 | 最后更新：2026-10-23（§2.5 凭据值红线）*
