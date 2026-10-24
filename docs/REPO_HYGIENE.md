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


### 2.6 取证工件的可见性（引用一个打不开的路径，等于把断言外包给这台机器）

现量于本文件写入时。人群是**量出来的**，不是估的：tracked 文件里出现
`.superpowers/(tmp|sdd)/` 的共 **92 行**，其中指向**某个具体工件**的 **60 行**
（剩下的是「这个目录本身是 gitignored」「读者照抄的命令写到这里」这类运行期说法）。
命令与人群口径在 `.superpowers/claims/hush.tsv` 的两行判据里，别在这里复述数。

判据只有一条：**tracked 的代码与测试引用取证工件时，那个工件必须 `git ls-files` 认得出。**
理由不是整洁 —— 是 fresh clone 上，一句「实测（探针 X）」如果指向一个不存在的文件，
它提供的确定性和我没写过这句话是一样的，但它读起来像有依据。

三类处置，分类是人工做的、落盘是批量的：

| 类 | 判据 | 处置 |
|---|---|---|
| REPOINT | 工件是**读数本身**（探针输出、变异日志、DOM 留档、旅程日志） | 按字节相同复制进 `.superpowers/evidence/`（逐条 md5 比过），引用改指过去 |
| RELABEL | 引用的是**一次性探针脚本**或过程报告（`sdd/**` 下的任务报告） | 不入库；句子改成「未入库」并把读数抄在原地，不留一个读者打不开的路径 |
| RUNTIME | `.superpowers/tmp/` 作为运行期 scratch 目录本身 | 一行不碰 —— 它是正确的，执行器真的往那儿写 |

四条边界要说实话（判据看不见什么，比它看见什么更容易被误当成完备）：

1. 行 A 排除了执行器自己的运行期输出（`hush-*`、`hush-full.json`），因为那些路径是
   **运行时产出**、不是被引的证据；不排除时它数到 3。排除项写在命令里，所以这条不是空判据。
2. 行 B 按 `.superpowers/evidence/` 前缀匹配，**裸文件名**（同一段注释里第二个文件只写
   `t7_ctl_projects.json`）在它视野外。这次的处置是把那两处裸名字补成全路径，
   而不是把判据放宽到「差不多就行」。
3. `docs/` 面没有强制：`.superpowers/sdd/**` 被该目录自己的 `.gitignore`（内容 `*`）整树挡住，
   而 `docs/OPERATIONS.md` 文件头与 `docs/KNOWN_GAPS.md` 已声明那棵树是本机过程目录。
   声明是**散文**，所以它只在读文档的人先读第 3 行时生效 —— 这一点我没有仪器。
4. 「按字节相同」现在**连提交之后也成立**，但这是被两件事逼出来的，不是一开始就有的：
   - `.gitattributes` 的 `* text=auto eol=lf` 会把 CRLF 归一，实测 `probe_t5.txt` 盘上
     `194919fb4f1d`、加规则前的索引里 `8e0bb9939290`（原文件 158 个 CR）⇒ 已给本目录加
     `.superpowers/evidence/** -text`；
   - `trailing-whitespace` 与 `end-of-file-fixer` 会**就地改工件字节**：2026-10-24 一次失败的提交里
     它们把 `t7_ctl_login.json` 从 `9284ad4b…` 改成 `a61f2659…`、`t8_mut_1.txt` 从 `27a1f25f…` 改成
     `8f17d31a…`（`probe_t5.txt` 恰好没被碰到）⇒ 已在 `.pre-commit-config.yaml` 里只对本目录豁免这两个
     钩子，其余文件照旧被修。
   现在的实测：12/12 与 `tmp/` 原件 md5 相同（工作树那一层），12/12 与 `git show :<文件>` 的
   blob md5 相同（索引那一层，逐个比过，不是抽样）。
   代价要说清：仓库里因此留着 CRLF 的取证文本，别指望 `git diff` 在这一目录里干净。

复验（复制即用）：

```bash
bash ~/.qoder-cn/skills/evidence-grade-report/scripts/claims-check.sh \
  .superpowers/claims/hush.tsv | grep -E "t9-code-(cites|cited)"
```

> 期望两行都是 `PASS`，钉值都是 0。它的可红性当场演示过：12 个工件复制完、
> 还没 `git add` 的那一会儿，行 B 实测 **10** —— 也就是"文件在盘上、读得到、从没入库"
> 这个第四种状态被它抓住了，不是我后来补的一句声明。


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
| 2026-10-24 | 新增 §2.6「取证工件的可见性」：tracked 代码/测试引用具体工件的人群 60 行全部处置（REPOINT/RELABEL/RUNTIME 三类），两条台账判据入册，判据在复制未 add 的窗口里实测到 10 | 收尾轮：引用可见性清扫 |
| 2026-10-23 | 新增 §2.5「凭据值」：文档面与 tracked 工件面清到 0 处，代码/测试面 13 文件 19 行登记为 F-17；断言消息与「红的时候会被归档」那条红线写进规则 | Task 9 两路复审（`t9_review_R1_machinery.md` I-5 / `t9_review_R2_claims.md` I-5） |

---

*维护：平台组 | 最后更新：2026-10-23（§2.5 凭据值红线）*
