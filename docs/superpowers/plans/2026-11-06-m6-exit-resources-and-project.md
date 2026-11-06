# M6 退场批（资源入包 + 调用目标翻转 + 真案脱敏副本 + project 切库）Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 让 `auditengine` 成为引擎代码与资源的唯一处，把技能侧旧脚本退役成只读原件，把"真案那一臂"从操作者手工脚本升级成常驻判据，并把 `project` 的写切进库、把 `00_项目信息.md` 归回人工文书。

**Architecture:** 三段承重的东西同时收尾。① 资源入包：`auditengine/resources/` 装 28 份官方表单模板与类别编码表，包内代码不许再出现任何仓库外绝对路径。② 调用目标翻转：技能文档里的 31 处命令改成 `python -m auditengine <sub>`（原写"24 处"是 grep 口径错，更正见 Task 4 抬头），技能侧 9 个脚本原地封存，双路等价装置随之兑现退役闸。③ 库成为真相的最后一块：`project` 表进 `store.SWITCHED`，而卡片文档退回"人写的、引擎只创建不改写、不一致时报 WARN"的位置。

**Tech Stack:** Python 3.12（仓库 venv）、stdlib `sqlite3`、stdlib `unittest`（`tests/engine`）+ `pytest`（`tests/`）、docx/openpyxl/PyYAML 三个第三方依赖、`sha256` 台账与自研迁移器。

**Spec:** `docs/superpowers/specs/2026-11-02-audit-engine-refactor-design.md`（§4 架构、§7.1–§7.5 落地实况、§11.2 那条"M6 不许动"的前置就写在这里）

## 任务编号对照（工具只认 `Task <数字>`，组内代号保留在括号里）

| Task 号 | 代号 | 组 | 一句话 |
|---|---|---|---|
| 1 | A1 | A 资源入包 | 模板与类别编码进包，包内绝对路径判据 |
| 2 | A2 | A | 资源清单逐文件核验 + 体积口径 |
| 3 | A3 | A | 引擎套件进 CI 阻断位（有占用守卫） |
| 4 | B1 | B 命令面翻转与退役 | 文档 31 处翻转 + 命令基准（R8）+ 仓内代证判据 |
| 5 | B2 | B | 退役闸实测后删双路装置、封存 9 脚本 |
| 6 | C1 | C 真案脱敏副本 | 确定性脱敏生成器 + `--check` 幂等 |
| 7 | C2 | C | 副本升成常驻判据（`engine dual-run` over fixture） |
| 8 | D1 | D project 切库 | 卡片回归人工文书 + WARN 码 + stage 取值唯一 |
| 9 | D2 | D | `project` 进 SWITCHED（6→7 张） |
| 10 | D3 | D | spec/账本收尾 + 分组判据读数 |

## Global Constraints

每个任务的隐含要求都包含下面这些；数值是本仓当前实测值，改它们要单独说明。

- 引擎第三方依赖**恰好 3 个**：`python-docx`、`openpyxl`、`PyYAML`。不许引入 SQLAlchemy / alembic / requests。常驻闸：`.superpowers/claims/refactor.tsv` 的 `engine-no-sqlalchemy-or-alembic` 必须为 `0`，`engine-imports-sqlalchemy-control` 必须为 `45`。
- 退出码集合固定 `{0, 2, 3, 4}`（0 成功、2 argparse 用法错、3 业务根不存在、4 被拒绝）。不新增码。
- 成功路径的 stdout **只打 ASCII**（本机控制台是 GBK 代码页，中文会抛 `UnicodeEncodeError`）。中文明细只进仓外文件或 `details` 键。
- 涉密材料不进库：案卷正文、真实单位名、真实地名一律不许进仓库；模板与脱敏副本只留**形状**（列名、编号、值域）。
- 台账写只走 `engine ledger …` / `engine dict …`，禁止手改 CSV；`store` 层的半径是 `enabled()` 上下文，不许做成模块常量。
- 登记值纪律：任何改变收集数的提交，必须同笔把 `scripts/fresh_checkout_known_reds.json` 的 `expected_selected` 改掉，并且**两口径同量**（候选树 `pytest tests/ -m "not slow" --collect-only` 的读数 + 加法算术）。当前值：**2619**（2026-11-06，`6f903d3` 时点）。
- 账本纪律：`.superpowers/claims/refactor.tsv` 每批新行都要逐条先手跑命令再入账本；`--update` 后必须复跑校验到 `DRIFT=0 NEW=0 ERROR=0 EMPTY=0`。当前 **69 行**。
- 提交纪律：**禁止 `--no-verify`**；改写型钩子（`ruff --fix`、`end-of-file-fixer`、`trailing-whitespace`）失败时会中止提交，此时**重新 stage 再新建一次提交**，不改写历史。写文本文件一律显式 `newline=""`（Windows 会把 LF 改成 CRLF，钩子就会改写并中止提交）。
- 判据在跑的时候**什么都别跑**：`scripts/prove_fresh_checkout_tests.py` 的 `TIMEOUT_S=3600`，与它并发跑套件会把它挤到 `BLOCKED rc=2`（本仓已经踩过三次）。
- 本机环境：所有 Python 命令走 `.venv/Scripts/python.exe -B`；Git Bash 里 `/`-开头的参数会被重写，必要时 `MSYS_NO_PATHCONV=1`；不要用 `env -u VAR cmd`（它会让 pytest 静默 0 字节 rc=0）。代理豁免已由 `sanitized_no_proxy()` 处理（N109），不要在别处再关 `trust_env`。
- 并发会话共用同一棵工作树：改任何文件前 `git status --short <路径>` 确认它不在别人手里（`scripts/ci_local.py`、`tests/test_e2e_*.py`、`app/api/*.py` 目前是并发会话的未提交改动）。改完就提交。

---

## Group A — 资源入包（退场 N99）

### Task 1（A1）：`auditengine/resources/` 落地，包内不许再有仓库外绝对路径

**Files:**
- Create: `auditengine/resources/templates/`（28 份 `.docx`，逐字节复制）
- Create: `auditengine/resources/references/类别编码.md`
- Create: `auditengine/resources/MANIFEST.md`（来源路径 + 每文件 sha256 + 大小）
- Modify: `auditengine/bootstrap.py:92-99`（删掉那段"写死技能根"的注释与三行常量）
- Modify: `auditengine/doc_contract.py:15`、`:77`、`:210`
- Test: `tests/engine/test_package_self_containment.py`（已存在，扩两条）

**Interfaces:**
- Consumes: `bootstrap.seed_official_templates(root) -> list[str]`（`auditengine/bootstrap.py:102`，签名不变）、`bootstrap.CATEGORY_CODE_DOC`（现指向包内）
- Produces: 三个名字全部定义在 **`auditengine/__init__.py`**（那里现在只有 docstring，不 import 任何兄弟模块 ⇒ 不会成环）：
  `RESOURCES_DIR = Path(__file__).resolve().parent / "resources"`、
  `OFFICIAL_TEMPLATE_DIR = RESOURCES_DIR / "templates"`、
  `CATEGORY_CODE_DOC = RESOURCES_DIR / "references" / "类别编码.md"`。
  `bootstrap.py` 与 `doc_contract.py` 都从包根取；`from auditengine import OFFICIAL_TEMPLATE_DIR`
  会让 bootstrap 自动获得同名模块属性，因此现有测试里 `bs.OFFICIAL_TEMPLATE_DIR` 的引用点不用改
  （选包根而不是选 bootstrap 的理由见 ledger R1：两个消费方都在包内，且不会引入
  `bootstrap ↔ doc_contract` 的环）。

- [ ] **Step 1：先写失败的判据（"包里没有外面"）**

`tests/engine/test_package_self_containment.py` 是 **unittest** 模块（类名
`PackageSelfContainmentTest`，文件里已有 `PKG = Path(__file__).resolve().parents[2] / "auditengine"`，
`import re` 需要新加），所以新增方法挂在类下面、异常用 `self.assertRaises`，
**不要在 unittest 里混 `pytest.raises`**：

```python
    OUTSIDE_RE = re.compile(r"['\"][A-Za-z]:[\\\\/](?:Users|工作|审计业务)")
    # 点名豁免 = 集合，两项（R3）：doc_contract.SKILLS_DIR（判断层文档在仓库外）、
    # lib.DEFAULT_ROOT（业务盘默认根）。断言的是"命中文件集合 == 这个集合"，
    # 多一项 = 新依赖，少一项 = 豁免过期还挂在名单上，两种都红。
    ABS_PATH_EXEMPT = ("auditengine/doc_contract.py", "auditengine/lib.py")  # == R3 的两项

    def test_no_absolute_path_outside_the_repo_in_engine_sources(self):
        """M6 的收口性质：引擎包不许知道任何仓库外的绝对路径。

        M1 埋的那三行（`bootstrap.py:97-99` 的 SKILL_STANDARDS_DIR、`doc_contract.py:15`
        的 SKILLS_DIR）当时是为了"逐字镜像不破"，退场点本来就写在注释里。留着它们，
        fresh clone 到没有技能目录的机器上，`engine project` 与依赖播种的用例必炸
        （KNOWN_GAPS N99 记的就是这个）。
        """
        bad = []
        for py in sorted(PKG.rglob("*.py")):
            rel = py.relative_to(PKG.parent).as_posix()
            if rel in self.ABS_PATH_EXEMPT:
                continue                      # 唯一的例外：文档契约的靶子按定义在仓库外
            for n, line in enumerate(py.read_text(encoding="utf-8").splitlines(), 1):
                if self.OUTSIDE_RE.search(line):
                    bad.append(f"{rel}:{n}: {line.strip()[:90]}")
        self.assertEqual(bad, [], "引擎包里还有仓库外绝对路径：\n" + "\n".join(bad))

    def test_the_abs_path_exemption_is_exactly_one_line(self):
        """豁免本身要被判据管：例外只允许 `doc_contract.py` 那一行，多一个都不许。

        没有这一条，`ABS_PATH_EXEMPT` 就会慢慢长出第二项、第三项 —— 而豁免名单一旦
        可以被悄悄扩大，上面那条"零命中"就什么都不是了。这里用"数命中文件"的方式钉住：
        整包里含包外绝对路径的文件必须恰好是 1 个，且就是 doc_contract.py。
        """
        hits = sorted(py.relative_to(PKG.parent).as_posix() for py in PKG.rglob("*.py")
                      if any(self.OUTSIDE_RE.search(ln)
                             for ln in py.read_text(encoding="utf-8").splitlines()))
        self.assertEqual(hits, list(self.ABS_PATH_EXEMPT), f"包外绝对路径的分布变了：{hits}")

    def test_the_scanner_itself_sees_a_violation(self):
        """判据的判据：先在合成行上证明正则认得出违例，再信那个"零命中"。

        本文件已经有一族 `ScannerSelfWitnessTest` 干同样的事，理由一样：
        扫描器瞎了的时候，输出与"真的干净"完全相同。
        """
        self.assertTrue(self.OUTSIDE_RE.search(chr(39) + "C:\\Users\\admin\\x" + chr(39)))
        self.assertTrue(self.OUTSIDE_RE.search(chr(34) + "D:\\\\工作\\\\audit" + chr(34)))
        self.assertFalse(self.OUTSIDE_RE.search("Path(__file__).resolve().parent"))

    def test_official_templates_are_seeded_from_inside_the_package(self):
        src = sorted(bs.OFFICIAL_TEMPLATE_DIR.glob("*.docx"))
        self.assertEqual(len(src), 28, f"包内官方模板应是 28 份，实得 {len(src)}")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            seeded = bs.seed_official_templates(root)
            self.assertEqual(len(seeded), 28, seeded[:3])
            for n in seeded:
                self.assertTrue((root / "_系统" / "模板" / n).is_file(), n)
            # 反向也要证：源目录不见了**必须抛**，不许静默返回空表（N99 的原病）
            real = bs.OFFICIAL_TEMPLATE_DIR
            bs.OFFICIAL_TEMPLATE_DIR = root / "并不存在"
            try:
                with self.assertRaises(Exception):
                    bs.seed_official_templates(Path(tempfile.mkdtemp()))
            finally:
                bs.OFFICIAL_TEMPLATE_DIR = real
```

- [ ] **Step 2：跑到它红**

Run: `MSYS_NO_PATHCONV=1 .venv/Scripts/python.exe -B -m unittest tests.engine.test_package_self_containment -v`
Expected: `FAIL: test_no_absolute_path_outside_the_repo_in_engine_sources`。
**基线读数（2026-11-06 实测，判据必须与它一致）**：原稿那个正则只数到 4 行
（`bootstrap.py:97`、`doc_contract.py:15`、`:77`、`lib.py:7`）；换成容忍三种分隔符的版本后是
**5 行 / 4 个文件**（多出 `__init__.py` docstring 一行）。差的那一行正是
`r"C:\\Users\\…"` 这种双反斜杠写法 —— 也就是本判据要抓的真实形态。
**第一稿那条正则是瞎的**：我在 pre-flight 用四条正控制样本量出来它不匹配 `C:\\Users`，
而仓库里全部两条技能根常量都是这个写法（ledger R2）。判据若不带正控制，"零命中"与
"扫描器瞎了"读起来一模一样。

A1 之后代码侧的命中必须**恰好等于**豁免集合 `{auditengine/lib.py, auditengine/doc_contract.py}`：
`lib.DEFAULT_ROOT` 是业务盘默认根（按设计在仓库外，不是 N99 的债）；
`doc_contract.SKILLS_DIR` 是判断层文档的靶子（同上）。`__init__.py` 那行是 M1 的历史叙述散文，
A1 同笔改写它，改完自然退出命中。断言写成集合相等而不是"行数变少了"：
多一项 = 又长出新依赖，少一项 = 过期豁免还在名单上，两种都得红。

- [ ] **Step 3：把资源复制进包，并逐字节核验**

```bash
mkdir -p auditengine/resources/templates auditengine/resources/references
cp "C:/Users/admin/.qoder-cn/skills/audit-standards/templates/"*.docx auditengine/resources/templates/
cp "C:/Users/admin/.qoder-cn/skills/audit-standards/references/data-requests/类别编码.md" auditengine/resources/references/
ls -1 auditengine/resources/templates | grep -c '\.docx$'      # 期望 28
cd auditengine/resources && sha256sum templates/*.docx references/*.md | sed 's|  |	|'
```

Expected: 计数 `28`；把那份 sha256 清单（28+1 行）逐行贴进 `auditengine/resources/MANIFEST.md`，
表头写清"来源 = `C:\Users\admin\.qoder-cn\skills\audit-standards\{templates,references/data-requests}`，
复制日期 2026-11-06，用途：M6 资源入包（N99），原件封存不删"。
**逐字节相等不许靠眼看**：

```bash
for f in auditengine/resources/templates/*.docx; do
  b=$(basename "$f"); cmp -s "$f" "C:/Users/admin/.qoder-cn/skills/audit-standards/templates/$b" || echo "DIFF $b"
done    # 期望：无任何输出
```

- [ ] **Step 4：改包内路径（三个名字一处定义）**

`Step 4` 改三个文件。取值全部来自**包根**（ledger R1：两个消费方都在包内，且 `__init__.py`
不 import 任何兄弟模块 ⇒ 不会成环；`from auditengine import OFFICIAL_TEMPLATE_DIR` 会让
`bootstrap` 自动获得同名模块属性，既有 `bs.OFFICIAL_TEMPLATE_DIR` 引用点因此不用改）：

```python
# ── auditengine/__init__.py：docstring 之后追加三行 ──
RESOURCES_DIR = Path(__file__).resolve().parent / "resources"
OFFICIAL_TEMPLATE_DIR = RESOURCES_DIR / "templates"
CATEGORY_CODE_DOC = RESOURCES_DIR / "references" / "类别编码.md"

# ── auditengine/bootstrap.py：原 :92-99 整段（含注释）删掉，换成 ──
from auditengine import CATEGORY_CODE_DOC, OFFICIAL_TEMPLATE_DIR   # noqa: F401  既有引用点照旧可用
# 播种失败仍然**响亮抛错**、不返回空表：静默空表会被 render 悄悄退回内置兜底版式，
# 出文"成功"而版式已经不是官方件 —— 这正是 N99 记过的那个形状，本次不动它的立场。

# ── auditengine/doc_contract.py：只点名三行，其余一字不动 ──
from auditengine import RESOURCES_DIR            # :15 之后新增
STANDARDS = SKILLS_DIR / "audit-standards"       # :77 保持不变：文档契约的靶子按定义在仓库外
    tpl_dir = RESOURCES_DIR / "templates"        # :210 原为 SKILLS_DIR / "audit-standards" / "templates"
```

`SKILLS_DIR` 那一行**保留**，但把值改成"环境变量优先、缺省才回落到技能目录"，并写明它是
**代证范围**（判断层文档住在仓库外，不是资源的家）：

```python
# 技能文档（SKILL.md / references）是**判断层**，按设计就住在仓库外的技能目录里，
# 所以这一行是"包内不许有仓库外绝对路径"这条判据的**点名例外之一**（另一个是
# `lib.DEFAULT_ROOT`：业务盘默认根）。豁免是集合，不是自觉 —— 判据断言
# "命中文件集合 == ABS_PATH_EXEMPT"，多一项少一项都红。
SKILLS_DIR = Path(os.environ.get("AUDIT_SKILLS_DIR")
                  or r"C:\Users\admin\.qoder-cn\skills")
```

（Step 1 的 `OUTSIDE_RE` 必须是 `['\"][A-Za-z]:(?:\\\\|\\/|\\|/)(?:Users|工作|审计业务)`
这一版 —— 分隔符三种都要认，因为仓库里的真实写法是 `r"C:\\Users\\…"`（双反斜杠）。
四条正控制样本：`r"C:\Users\x"`、`r"C:\\Users\x"`、`r"D:\审计业务"`、`"D:/工作/audit"`
必须全部命中，`Path(__file__).resolve().parent` 必须不命中。
**没有正控制的零命中等于没判**：第一稿那个正则就是这么"绿"的（ledger R2 量出来的）。）

- [ ] **Step 5：跑到绿，并把整套引擎判据过一遍**

Run:
`MSYS_NO_PATHCONV=1 .venv/Scripts/python.exe -B -m unittest tests.engine.test_package_self_containment tests.engine.test_official_forms tests.engine.test_bootstrap -v`
Expected: 全 `ok`。特别看 `test_official_forms`：它原本靠技能目录拿模板，现在必须从包里拿到同样的 28 份。

- [ ] **Step 6：提交（本任务不加测试数，登记值不动）**

```bash
git add auditengine/resources auditengine/bootstrap.py auditengine/doc_contract.py tests/engine/test_package_self_containment.py docs/KNOWN_GAPS.md
git commit -m "feat(重构 M6-A1): 官方模板与类别编码入包；包外绝对路径只剩两个点名例外（lib.DEFAULT_ROOT 业务盘、doc_contract.SKILLS_DIR 判断层），豁免集合本身被集合相等断言钉住（N99 结案）"
```

Expected: 钩子全 Passed。若 `trailing-whitespace` / `end-of-file-fixer` 改写了 `MANIFEST.md`，重新 `git add` 再新建一次提交。

### Task 2（A2）：资源完整性判据 + `git ls-files` 口径的包体积上限

**Files:**
- Modify: `tests/engine/test_package_self_containment.py`
- Create: `scripts/prove_resource_manifest.py`（操作者核验脚本，读 `MANIFEST.md` 与磁盘比对）

**Interfaces:**
- Consumes: `auditengine.RESOURCES_DIR`、`auditengine/resources/MANIFEST.md`
- Produces: `prove_resource_manifest.main(argv) -> int`（0 一致 / 4 不一致；stdout 只 ASCII）

**下面两件事已由 Task 1 的 fix round 1 落地（`a741aa3`），本任务不再重做，只做确认与补齐**：`.gitignore` 的 `!auditengine/resources/templates/*.docx` 反向豁免、`test_the_bundled_templates_are_tracked_in_git`（28 份，用 `-c core.quotepath=off`）、以及 `test_official_forms.py` 取源改指包内。本任务的活剩下：`MANIFEST` 逐文件核验脚本、包内文件类型口径判据、以及对上面两条各写一条**确认性断言**（不是重做）：确认反向豁免真的生效（`git check-ignore` 两个方向）、确认索引数恰好 28。

- **`.gitignore:313` 有一条 `*.docx`**，所以 Task 1 是用 `git add -f` 才把 28 份模板放进去的。
  忽略规则与"资源在包里"这对矛盾必须显式化：给 `.gitignore` 加
  `!auditengine/resources/templates/*.docx`（紧跟在 `*.docx` 之后，注释写明为什么必须反向豁免），
  并新增一条常驻判据：**`git ls-files` 里包内模板必须恰好 28 份**
  （命令要带 `-c core.quotepath=off` —— 中文文件名默认会被转义成 `"…docx"`，
  Task 1 的控制器就是因为漏了这个开关，把 28 数成 0，差点把一次好提交判成丢文件）。
- **`tests/engine/test_official_forms.py:55,61` 仍然从技能目录取模板**：那是"机器上有技能目录才成立"的
  断言，与 A1 的立场相反。把这两处改成读 `auditengine.OFFICIAL_TEMPLATE_DIR`，
  并让它断言"取到的份数 == 28"，这样资源一旦被搬走，这条会红而不是静默换源。

- [ ] **Step 1：写失败的判据**

```python
def test_manifest_covers_every_file_in_resources_and_hashes_match():
    """包内资源必须被清单逐文件描述 —— "搬进来了"不等于"搬对了"。

    复制过程是 cp，源是技能目录；没有清单的话，谁也不知道哪天少一份或改过一份。
    本条判的是集合与摘要，两件事各一半：集合漏了会被 `missing` 抓到，字节漂了会被
    `sha256` 抓到。
    """
    import hashlib
    res = PKG / "resources"
    listed = {}
    for ln in (res / "MANIFEST.md").read_text(encoding="utf-8").splitlines():
        parts = ln.split()
        if len(parts) == 2 and len(parts[0]) == 64:
            listed[parts[1].replace("\\", "/")] = parts[0]
    on_disk = {str(p.relative_to(res)).replace("\\", "/") for p in res.rglob("*")
               if p.is_file() and p.name != "MANIFEST.md"}
    assert on_disk == set(listed), (
        f"清单与磁盘不符：只在清单 {sorted(set(listed) - on_disk)}，"
        f"只在磁盘 {sorted(on_disk - set(listed))}")
    bad = [k for k in on_disk
           if hashlib.sha256((res / k).read_bytes()).hexdigest() != listed[k]]
    assert bad == [], f"清单里的 sha256 与磁盘字节不一致：{bad}"


def test_engine_package_has_no_files_outside_the_allowed_dirs():
    """包体积的口径：`git ls-files auditengine` 只允许 *.py / *.sql / resources/。"""
    import subprocess
    out = subprocess.run(["git", "ls-files", "auditengine"], cwd=str(PKG.parent),
                         capture_output=True, text=True, encoding="utf-8",
                         errors="replace", timeout=60).stdout.splitlines()
    bad = [f for f in out if not (f.endswith((".py", ".sql"))
                                  or f.startswith("auditengine/resources/"))]
    assert bad == [], f"包里出现了没登记过的文件类型/目录：{bad}"
```

- [ ] **Step 2：跑到它红**（清单里若有 sha256 与文件路径分隔符写法不一致就会红；修 `MANIFEST.md` 而不是修判据）

Run: `MSYS_NO_PATHCONV=1 .venv/Scripts/python.exe -B -m unittest tests.engine.test_package_self_containment -v`

- [ ] **Step 3：写操作者核验脚本**

`scripts/prove_resource_manifest.py`：读 `MANIFEST.md` 每行，对包内文件算 sha256 比对；再对技能目录原件（存在时才做）比"两边字节是否仍相同"，打印三行 ASCII 计数：

```python
def main(argv=None) -> int:
    args = _parse(argv)
    rows = _read_manifest()                       # [(rel, sha)]
    pkg_mismatch = [r for r in rows if _sha(RES / r[0]) != r[1]]
    src_mismatch = []
    if args.src.is_dir():                         # 技能目录不在就只报包内侧，不许当成"没有差异"
        for rel, _sha_ in rows:
            twin = args.src / Path(rel).name
            if twin.is_file() and twin.read_bytes() != (RES / rel).read_bytes():
                src_mismatch.append(rel)
    print(f"manifest rows={len(rows)} pkg_mismatch={len(pkg_mismatch)} "
          f"src_checked={'yes' if args.src.is_dir() else 'no'} src_mismatch={len(src_mismatch)}")
    return 0 if not pkg_mismatch else 4
```

Expected 一次实跑读数（写进提交信息）：`manifest rows=29 pkg_mismatch=0 src_checked=yes src_mismatch=0`。

- [ ] **Step 4：跑判据 + 实跑脚本**

Run: `MSYS_NO_PATHCONV=1 .venv/Scripts/python.exe -B -X utf8 scripts/prove_resource_manifest.py`；再跑 Step 1 那两条 unittest。

- [ ] **Step 5：提交**

```bash
git add tests/engine/test_package_self_containment.py scripts/prove_resource_manifest.py
git commit -m "feat(重构 M6-A2): 资源清单逐文件核验（包内 sha256 + 与原件仍相同）"
```

### Task 3（A3）：引擎套件进 CI 阻断位（先确认文件没人占）

**Files:**
- Modify: `scripts/ci_local.py`（`STEPS` 里加一个 `engine-suite` 步骤）
- Test: `tests/engine/test_ci_wiring.py`（新建）

**Interfaces:**
- Consumes: `python -B -m pytest tests/engine -m "not slow" -q`（`tests/engine` 无 `__init__.py`，`pytest` 能收；`unittest discover` 不能 —— 本任务因此选 pytest 形态并写明理由）
- Produces: `STEPS["engine-suite"]`

- [ ] **Step 1：先确认没人占**

Run: `git status --short scripts/ci_local.py`
Expected: **空输出**。若非空（目前是并发会话在改依赖面），本任务整块顺延到该批提交之后 —— 不要在他们上面改。

- [ ] **Step 2：写失败的判据**

```python
import subprocess, sys, unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SRC = (REPO / "scripts" / "ci_local.py").read_text(encoding="utf-8")


class EngineSuiteWiringTest(unittest.TestCase):
    def test_ci_runs_the_engine_suite_as_a_blocking_step(self):
        """N99/N100 之前引擎测试"不入阻断位"的理由是包不自洽；M6 之后理由没了。

        判的是命令面而不是"看起来加了一行"：命令必须是 `-m pytest tests/engine`
        且带 `-m "not slow"`，否则 CI 会把慢臂一起收进来。
        """
        self.assertIn("tests/engine", SRC)
        self.assertIn('"not slow"', SRC)

    def test_the_engine_suite_actually_collects_under_pytest(self):
        p = subprocess.run([sys.executable, "-B", "-X", "utf8", "-m", "pytest",
                            "tests/engine", "-m", "not slow", "--collect-only", "-q",
                            "--no-header"], cwd=str(REPO), capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=900)
        self.assertEqual(p.returncode, 0, p.stdout[-400:] + p.stderr[-400:])
        self.assertRegex(p.stdout, r"\d+ tests? collected", p.stdout[-300:])
```

- [ ] **Step 3：跑到红，再把步骤加进 `STEPS`**（加在与 `code-quality` 同级的位置，注释写明"引擎套件 = 技能层的替代实现，非慢臂"）

- [ ] **Step 4：跑到绿 + 实跑 ci_local 的那一步**

Run: `MSYS_NO_PATHCONV=1 .venv/Scripts/python.exe -B -X utf8 -m unittest tests.engine.test_ci_wiring -v`
Expected: 2 tests ok。

- [ ] **Step 5：提交**（登记值不变：新增 2 条 pytest 收集数 **+2** ⇒ 本笔要把 `expected_selected` 从 2619 改 2621，并按候选树口径实测一次）

---

## Group B — 调用目标翻转与旧脚本退役（退场 N100）

### Task 4（B1）：31 处文档命令翻转 + 命令基准写进文档 + 旧形态分支改成退役闸

> **起点数字更正（2026-11-06 实测，推翻原写的"24 处 / 13-7-3-1"）**
> 原 Step 1 用 `grep -rho "scripts/[a-z_]*\.py" <技能目录>/audit-*` 数起点，那个口径两头都错：
> 它把 `audit-drawing-review` 自己的 7 个 CAD 脚本名、以及脚本源文件 docstring 里自带的
> `python scripts/x.py` 用法行都数进来（虚增），又把文档里的反斜杠形态 `scripts\x.py`
> 与绝对路径形态 `python "C:\…\scripts\x.py"` 数漏（少算）。
> **翻转集必须按判据自己的口径数** —— `documented_commands()` 里 `CMD_RE` 命中的行：
> **31 条命令，分布在 12 份文档**，且脚本名全部落在 `doc_contract.SCRIPTS` 的 9 个之内
> （CAD 那 7 个一条都不命中，因为它们只是反引号里提名字，不是命令形态）。
> 31 条按脚本分布：`dictionary.py 9`、`ledger.py 7`、`find_basis.py 6`、`check_project.py 5`、
> `render_docx.py 2`、`read_docx.py 1`、`bootstrap.py 1`；`audit_lib.py` 与 `check_skill_docs.py`
> 在文档里**没有**命令形态的出现（0 条），所以替换表里那两行是备查，不是待办。
> 31 条按形态分布：**绝对路径形态 20 条**（`python "C:\Users\admin\.qoder-cn\skills\audit-standards\scripts\x.py"`，
> 其中 `audit-projects/SKILL.md:42` 是被缩成 `"...\audit-standards\scripts\check_project.py"` 的那种）、
> **相对形态 11 条**（`python scripts/x.py`）。

**Files:**
- Modify（12 份文档 = 仓库外，逐文件条数是实测值；技能根 `C:\Users\admin\.qoder-cn\skills`）：
  `audit-standards\references\audit-dictionary.md`（8）、`audit-prepare\SKILL.md`（5）、
  `audit-fieldwork\SKILL.md`（4）、`audit-projects\SKILL.md`（4）、
  `audit-standards\references\common-issues-sources.md`（3）、
  `audit-archive\SKILL.md`（1）、`audit-remediation\SKILL.md`（1）、`audit-report\SKILL.md`（1）、
  `audit-standards\references\audit-types\国企.md`（1）、
  `audit-standards\references\audit-types\经责.md`（1）、
  `audit-standards\references\document-format.md`（1）、
  `audit-standards\references\workflow-gates.md`（1）
  （`audit-standards\SKILL.md` 本身 0 条命令，但 :11 那句"规范、值域、脚本都在这里"要随翻转改口径，见 Step 4c）
- Modify: `tests/engine/test_documented_commands.py:119-141`（`_run_one` 的引擎形态那支：
  cwd 换到仓库外的临时目录、`env` 里 `PYTHONPATH=<仓库根>`、`--root` 插在子命令名**之后**）
- Modify: 同文件 `:61-75`（把 `documented_commands()` 里那三行文件枚举抽成模块级 `_doc_files()`，
  新判据共用它，**不许复制第二份路径清单**）
- Test: 同文件新增一个 `DocumentedCommandSurfaceTest` 类（四条判据，见 Step 2）
- Modify: `docs/KNOWN_GAPS.md`（N100 改判 + 一行代证代价，编号续 N110）、
  `.superpowers/claims/refactor.tsv`（+1 行：`doc-engine-form-commands`，钉**终点态** 31。
  账本行的复钉命令必须能重跑，所以"起点 31 处旧形态"只进提交信息，不进账本 —— 翻转后它必然变 0，
  钉进去就是一行永久 DRIFT；"旧形态归 0"由判据自己的下限断言守，不交给账本）
- **不动**：`auditengine/__main__.py`（分发器不在本刀范围内）、`scripts/ci_local.py`（并发会话占着，
  `git status --short` 实测 ` M` ⇒ 属 Task 3 的顺延条件）

**Interfaces:**
- Consumes: `python -m auditengine <sub>` 的分发契约（实测读自 `auditengine/__main__.py:26-46`，
  共 13 条子命令，每项是五元组 `(名字, 模块, 转发目标, 是否接 argv, 来源脚本名)`，
  `argv` 在子命令名之后**原样透传**，退出码就是被转发模块自己的）。本任务只动文档与 harness。
  于是 `--root` 的位置由被转发模块的解析器决定：`dict`（`auditengine/dictionary.py` 的
  "顶层 `--root` + 子动作"形状，见 `tests/engine/test_cutover_dict.py` 开头那段 CLI 形状说明）
  必须把 `--root` 排在子动作**之前**；`check/basis/render/extract/project` 是平铺解析器，位置无关。
  文档里本来就是这个位置（`audit-dictionary.md:104`、`:130` 两行的 `--root` 就写在 `import`/`aux` 之前，
  翻成引擎形态后不动）。harness 按同一规则插参数，两边口径才不会分叉。
- Produces: `ENGINE_CMD_RE` 成为唯一的命令捕获来源；`CMD_RE` 仍在文件里，但**只允许命中
  退役说明那一段**（Step 4 之后技能文档里 0 命中）；新增模块级常量
  `ENGINE_HOME_BASE_LINE`（基准句里**必须逐字存在**的那段）与模块级函数
  `_doc_files()`、`_split_forms()`。

替换表（逐字给，不许自己拼；**两种分隔形态都要换**，绝对路径形态连 `python` 到右引号整段换成新形态）：

| 旧 | 新 |
|---|---|
| `python scripts/check_project.py` / `python "…\scripts\check_project.py"` | `python -m auditengine check` |
| `python scripts/ledger.py` / 绝对形态 | `python -m auditengine ledger` |
| `python scripts/dictionary.py` / 绝对形态 | `python -m auditengine dict` |
| `python scripts/find_basis.py` / 绝对形态 | `python -m auditengine basis` |
| `python scripts/render_docx.py` / 绝对形态 | `python -m auditengine render` |
| `python scripts/read_docx.py` / 绝对形态 | `python -m auditengine extract` |
| `python scripts/bootstrap.py` / 绝对形态 | `python -m auditengine project` |
| `python scripts/audit_lib.py` | （文档里 0 条，无需动手；它是内部库，不进命令面） |
| `python scripts/check_skill_docs.py` | （文档里 0 条，无需动手）`python -m auditengine doc-contract` |

**R8 —— 为什么必须多写一句"命令基准"（这才是这一刀真正的内容，不是附带说明）**

旧形态的 20 条绝对路径命令**在哪都能跑**（代表实测：在 `C:\Users\admin` 下
`python "C:\Users\admin\.qoder-cn\skills\audit-standards\scripts\check_project.py" --root <临时根> --all`
⇒ 正常打出 `gates ERROR=4 WARN=0 scope=1 stage=ALL`；20 条共用"绝对脚本路径"这一个机制），
所以翻成 `python -m auditengine …` 而不补一条运行位置说明，就等于把一个已经可照抄的东西
换成一个只在仓库根可照抄的东西。实测（2026-11-06，本机）：

- 在 `C:\Users\admin` 下 `.venv/Scripts/python.exe -m auditengine --help` ⇒ `No module named auditengine`；
  同一目录下带 `PYTHONPATH=D:/工作/audit` ⇒ rc=0 正常打用法。
- 机制量清楚了，**不是"没装"**：`audit-system 7.1.0` 在本机 venv 里确实是 editable
  （`.venv/Lib/site-packages/__editable__.audit_system-7.1.0.pth` 与 finder 模块都在），但那个 finder 的
  `MAPPING` 实测只有 `{'app': 'D:\\工作\\audit\\app'}`，`auditengine` 不在里面，
  `audit_system-7.1.0.dist-info/RECORD` 里含 `auditengine` 的行数实测 0 —— 它装在 M1 把
  `auditengine*` 加进 `pyproject.toml:128-133` 的 `packages.find` **之前**。
  重跑一次 `pip install -e .` 就能让裸形态在哪都能跑，但那是**环境变更**、不是文档翻转的一部分：
  判据必须在没做这一步的机器上也成立（干净检出就没做），所以基准句照写，而且它两种情况下都真。
  可选加强那一半记进 Step 5 的 KNOWN_GAPS 行。

所以 12 份含引擎命令的文档各加一句（逐字，放在该文件第一条引擎命令之前；跨行折行允许，
判据只查 `ENGINE_HOME_BASE_LINE` 那段子串）：

```
> 引擎命令基准：`python -m auditengine …` 在引擎仓库根下运行；不在该目录时先给解释器设
> `PYTHONPATH=<引擎仓库根>`（本机 `D:\工作\audit`）。
```

`ENGINE_HOME_BASE_LINE = "PYTHONPATH=<引擎仓库根>"` —— 取子串而不是整句，正因为上面那句话在文档里
是折成两行写的；整句相等断言会把排版当缺陷。

同时把 harness 的执行方式改成**与这句话一致**（否则判据在证明一个文档没说的东西）：
引擎形态那支 `subprocess.run(..., cwd=<仓库外的临时目录>, env={**os.environ, "PYTHONPATH": <仓库根>})`。
可行性已经预跑过（探针 `C:\Users\admin\flip_feasibility_probe.py`：31 条全换成引擎形态、
`--root` 插在子命令名之后、cwd 在仓库外）——**OK 29 / SKIP 2 / 用法错 0 / traceback 0 / 无模块 0**。
那 2 条 SKIP 就是 harness 本来就跳的 `--csv`/`--xlsx` 类（`audit-dictionary.md:104`、`:130`），
不是新缺陷。

- [ ] **Step 1：先把起点读数取成判据能复述的形式**

```bash
cd /d/工作/audit && MSYS_NO_PATHCONV=1 .venv/Scripts/python.exe -B -X utf8 -c "import sys;sys.path.insert(0,'tests/engine');import test_documented_commands as m;print('captured=',len(m.documented_commands()))"
```
Expected: `captured= 31`。这个数同时是起点和终点 —— 翻转只换形态、不换条数；
改完还打印 31 而 `_split_forms()[0]` 变空，才是"翻全了"。逐条清单由判据失败信息给出
`文件:行号: 原行`，**不要手抄进任何文件**；账本行记的就是 Step 1 这条命令的读数 31。

- [ ] **Step 2：写四条失败的判据 —— 全部挂在同一个 `unittest.TestCase` 类上**

这个文件是 unittest 风格、结尾是 `unittest.main()`，所以判据**必须是类方法**：
写成模块级 `def test_…` 的话 `pytest` 收得到、`python -m unittest tests.engine.test_documented_commands`
收不到，等于留一条只在一半入口下成立的判据（本仓要的是常驻，不是"看起来常驻"）。
辅助函数 `_doc_files()` / `_split_forms()` 留模块级。

```python
ENGINE_HOME_BASE_LINE = "PYTHONPATH=<引擎仓库根>"


def _doc_files():
    """技能文档清单只有一份：documented_commands() 与下面的判据都用它。"""
    return list(SKILLS.glob("audit-*/SKILL.md")) + sorted((STD / "references").rglob("*.md"))


def _split_forms():
    """按 `_capture` 命中的是哪个正则来分旧/新形态，不按字符串猜。"""
    old, new = [], []
    for p in _doc_files():
        text = re.sub(r"\\\n[ \t]*", " ", p.read_text(encoding="utf-8", errors="replace"))
        for n, ln in enumerate(text.splitlines(), 1):
            regex, _m = _capture(ln)
            if regex is CMD_RE:
                old.append("%s:%s: %s" % (p.relative_to(SKILLS).as_posix(), n, ln.strip()[:90]))
            elif regex is ENGINE_CMD_RE:
                new.append((p, ln.strip()))
    return old, new


class DocumentedCommandSurfaceTest(unittest.TestCase):
    def _need_skills(self):
        if not SKILLS.is_dir():
            self.fail("这台机器没有技能目录 %s：下面两条只能由维护者在有目录的机器上跑"
                      "（CI 由 test_engine_module_resolves_from_foreign_cwd 与 "
                      "test_every_retired_script_name_has_an_engine_subcommand 代证）" % SKILLS)

    def test_no_live_old_form_command_left_in_skill_docs(self):
        self._need_skills()
        old, _new = _split_forms()
        self.assertEqual(old, [], "还有旧形态命令在文档里活着：\n" + "\n".join(old))

    def test_every_file_with_engine_command_states_the_base(self):
        self._need_skills()
        _old, new = _split_forms()
        silent = sorted({p.relative_to(SKILLS).as_posix() for p, _l in new
                         if ENGINE_HOME_BASE_LINE not in p.read_text(encoding="utf-8", errors="replace")})
        self.assertEqual(silent, [], "这些文件印了引擎命令却没写命令基准：%s" % silent)

    def test_engine_module_resolves_from_foreign_cwd(self):
        """只读仓库、CI 里能跑：文档声明的前提（PYTHONPATH=仓库根）在仓库外也确实够用。

        反向不判 —— 一台真做过 `pip install -e .` 的机器在仓库外不设 PYTHONPATH 也能跑，
        那是环境的加强，不是缺陷（已实测本机现状：editable finder 的 MAPPING 只有 app，
        见 KNOWN_GAPS N110）。把"必须失败"写成断言，就是在把过期状态当契约。
        """
        outside = Path(tempfile.mkdtemp())
        env = dict(os.environ, PYTHONPATH=str(REPO_ROOT))
        r = subprocess.run([sys.executable, "-B", "-m", "auditengine", "--help"],
                           capture_output=True, text=True, cwd=str(outside), env=env,
                           encoding="utf-8", errors="replace")
        self.assertEqual(r.returncode, 0, r.stderr[-200:])
        self.assertNotIn("No module named", r.stderr + r.stdout)

    def test_every_retired_script_name_has_an_engine_subcommand(self):
        """旧命令面的脚本名都要有引擎入口；唯一的例外必须点名。"""
        from auditengine import __main__ as entry, doc_contract as dc
        origins = {o for _n, _m, _f, _t, o in entry.SUBCOMMANDS if not o.startswith("(")}
        # 实测读数（2026-11-06）：dc.SCRIPTS 9 个，SUBCOMMANDS 里带来源脚本的 8 个，
        # 差的正好是 audit_lib.py —— 它是内部库，按设计不进命令面（spec §4）。
        # 写成"等于这个集合"而不是"为空"：将来谁给它加了子命令，这条会红着提醒改这里。
        self.assertEqual({s for s in dc.SCRIPTS if s not in origins}, {"audit_lib.py"},
                         "旧脚本名与引擎入口的对不上，且和登记的例外不一致")
```

（`REPO_ROOT` 若文件里还没有，就加 `REPO_ROOT = Path(__file__).resolve().parents[2]`；
`os` / `tempfile` 两个 import 现在也没有，要补。别拿 `s[:-3].replace("_", "-") in x` 那种
模糊匹配糊过去 —— 模糊匹配会让"少了 `doc-contract`"这类真缺陷混过去。）

- [ ] **Step 3：跑到它们红** —— 判据 1 列出全部 31 行；判据 2 此刻 0 条命中所以**也是红的？**
  不：判据 2 在翻转前 `_split_forms()[1]` 为空，`silent` 也为空 ⇒ 它会**假绿**。
  所以判据 2 必须先加一条下限：`self.assertTrue(new, "文档里一条引擎命令都没有，本条就成了空断言")`。
  这一条是本任务里最容易写错的地方，先按上面那句加上再往下走。
  判据 3、4 现在就该绿（它们测引擎侧，不测文档）；如果不绿，先修它们再说文档。

- [ ] **Step 4：逐文件按替换表改 12 份文档**，每改完一个文件跑一次
  `-k "no_live_old_form"`；12 份文件各加那句基准（逐字）。
  **换行符混杂，逐文件保持原状**（实测：`audit-dictionary.md` 135 CRLF/0 LF、
  `audit-prepare/SKILL.md` 137/0、`workflow-gates.md` 235/0，而 `audit-fieldwork/SKILL.md` 0/190、
  `audit-projects/SKILL.md` 0/80）⇒ 读写一律 `open(..., newline="")` 或用
  `Path.read_bytes()`+按行替换，别把一棵 CRLF 文件整体重排成 LF（技能仓的 diff 会变成整文件重写，
  审阅面就废了）。只用精确替换，不许顺手改排版、标点、空行。
  然后改 `_run_one:119-141` 的引擎形态那支（cwd 仓库外 + `PYTHONPATH=<仓库根>` +
  `--root` 插在子命令名之后），并让它对 `.py` 那支保持原样 —— 旧形态那支在本任务之后
  只剩 `test_the_detector_itself_is_not_blind`（:177）和 `setUpClass:95` 两处直接调用在用，
  **这是有意的**（退役闸要留着它证明"原件还能跑"，Task 5 才处理它），
  在 `_run_one` 的 docstring 里写明这句话。

Run: `MSYS_NO_PATHCONV=1 .venv/Scripts/python.exe -B -X utf8 -m pytest tests/engine/test_documented_commands.py -q`
Expected: 全绿；`captured` 仍 31；跳过数打印 2（不是 0）；`ran` 实跑得数应为 29（下限是 15）。
三个数字都写进提交信息。

- [ ] **Step 4c：`audit-standards/SKILL.md:11` 的口径随翻转改掉**（它是权威层的自我介绍，
  翻转后仍说"脚本都在这里"就是在指一排退役原件）。逐字替换：

- 旧：`本技能是审计工作流八份 audit-* 技能中唯一的"权威层"：规范、值域、脚本都在这里。六个阶段技能不各自复述规范，一律引用本目录下的文件与脚本，因此改一处即全链生效。`
- 新：`本技能是审计工作流八份 audit-* 技能中唯一的"权威层"：规范、值域、以及退役留存的脚本原件都在这里。六个阶段技能不各自复述规范，一律引用本目录下的文件、命令面走 python -m auditengine，因此改一处即全链生效。`

（`SKILL.md:11` 里没有 markdown 强调标记，逐字比对以 `python -c` 打 `repr` 为准：
文档用的是 ASCII 直双引号 `"权威层"`，不是中文引号 —— 拼错一个引号这条替换就静默不生效。）

- [ ] **Step 4d：四条都跑到绿**
  `-k "Surface or old_form or base or resolves or retired_script_name"`，再跑整文件与引擎套件：

Run: `MSYS_NO_PATHCONV=1 .venv/Scripts/python.exe -B -X utf8 -m pytest tests/engine -q`
Expected: `569 passed`（当前实测 565，+4 条）。

- [ ] **Step 5：代证代价进 KNOWN_GAPS（N110）+ N100 改判 + 提交**

`docs/KNOWN_GAPS.md` 新增 N110 一行，明写三件事，这条代价不许被暗吞：
① 判据 1、2 依赖技能目录，CI（干净检出）里跑不到 —— CI 那侧由判据 3 + 判据 4 代证，
   它们证的是"引擎入口齐不齐 / 文档声明的前提成不成立"，**不是**"文档翻没翻全"的直接证据；
② 本机 `audit-system` 的 editable finder `MAPPING` 只有 `app`（实测），`RECORD` 里 `auditengine`
   行数 0，所以裸 `python -m auditengine` 在仓库外不起 —— 重跑 `pip install -e .` 是**可选加强**，
   做了它基准句仍然成立（它写的是"或设 PYTHONPATH"），本仓不把它当判据前提；
③ 判据 2 只在"文档里已有引擎命令"时才有内容（Step 3 那条下限就是防它空转）。

提交信息必须带上：起点 31 → 终点 0（`_split_forms()` 的两个读数）、`captured` 前后读数、
`ran`/`skipped` 实跑得数、以及"哪 2 条 SKIP、为什么"。
**评审可见性提醒**（写进提交信息最后一行）：12 份文档在仓库外，`git diff` 看不见它们。
技能目录自己是一个 git 工作树（实测 `git -C C:/Users/admin/.qoder-cn/skills rev-parse
--is-inside-work-tree` = true），所以把文档侧改动导出成判据外的第二个产物交审：

```bash
git -C "C:/Users/admin/.qoder-cn/skills" diff -- audit-standards audit-prepare audit-fieldwork \
  audit-projects audit-archive audit-remediation audit-report > \
  .superpowers/sdd/2026-11-06-m6-exit-resources-and-project/task-4-docs.diff
```

**不在技能仓提交**（不是本次授权范围，那里只当备份与审阅面）。复审者读 `task-4-docs.diff` +
重跑 Step 1 那条命令与 `-k Surface`，不能只读仓库 diff 就判"翻转完整性"。

登记值：新增 4 条用例 ⇒ `expected_selected` 2632 → 2636，两口径同量（候选树 `--collect-only` 读数
+ 加法算术），与改变收集数的这笔记同一笔提交。

### Task 5（B2）：封存技能侧脚本，兑现退役闸

**Files:**
- Create: `C:\Users\admin\.qoder-cn\skills\audit-standards\scripts\README.retired.md`
- Delete: `tests/engine/test_dual_path_equivalence.py`（仓库内唯一一次删除）
- Modify: `docs/KNOWN_GAPS.md`（N100、N104、N105 的纪律句）、`docs/superpowers/specs/…-design.md`（§7.6）

**Interfaces:**
- Consumes: `DualPathDeviceRetirementTest` 的触发条件（`SK_SCRIPTS.is_dir()` 变 False 时它必须红）
- Produces: 双跑等价证明的唯一去处 = `engine dual-run`（M3 装置）

- [ ] **Step 1：先证明退役闸真的会红**（不许直接删了再说）

把技能脚本目录临时改名，跑退役闸：

```bash
mv "C:/Users/admin/.qoder-cn/skills/audit-standards/scripts" "C:/Users/admin/.qoder-cn/skills/audit-standards/_scripts_retiring"
MSYS_NO_PATHCONV=1 .venv/Scripts/python.exe -B -X utf8 -m pytest tests/engine/test_dual_path_equivalence.py -q
```
Expected: `1 failed, <N> skipped`，失败项就是 `test_old_path_still_exists_or_this_file_must_be_retired`，报错文案点名"请删除本文件"。**这一步是本计划唯一允许改技能目录又立刻还原的地方**（下一步还原）。

- [ ] **Step 2：还原目录名并确认判据复绿**

```bash
mv "C:/Users/admin/.qoder-cn/skills/audit-standards/_scripts_retiring" "C:/Users/admin/.qoder-cn/skills/audit-standards/scripts"
MSYS_NO_PATHCONV=1 .venv/Scripts/python.exe -B -X utf8 -m pytest tests/engine/test_dual_path_equivalence.py -q
```
Expected: `24 passed`（2026-11-06 实测该文件 `grep -c '^    def test_'` = 24）。两个读数都对不上时先重新量一次条数，别改期望值去迁就。

- [ ] **Step 3：写封存说明，把旧脚本变成"只读原件"**

`README.retired.md` 内容要点（逐条写全，不许 TBD）：以下 **9** 个脚本（`audit_lib.py`、`bootstrap.py`、`check_project.py`、`check_skill_docs.py`、`dictionary.py`、`find_basis.py`、`ledger.py`、`read_docx.py`、`render_docx.py`；`ls -1 … | grep -c '\.py$'` 实测 = 9，`__pycache__` 不算脚本）自本日起不再是任何命令面的入口；保留原件只为历史对照；唯一实现是 `auditengine/`。`engine events` 没有旧脚本对应物（M4 新增，`__main__.py` 的 SUBCOMMANDS 表里那列写的就是 `(new in M4)`），所以它**不进**退役清单。

- [ ] **Step 4：删除双路等价装置，并把"为什么可以删"写进提交**

```bash
git rm tests/engine/test_dual_path_equivalence.py
```
提交信息必须包含：① Step 1 的退役闸读数（`1 failed + N skipped`，这是"该删而不是该 skip"的证据）；② 该文件当初存在的理由（M2 打破逐字 diff 之后的唯一行为证明）已经由 M3 的 CSV↔库双跑装置接管；③ `ENGINE_LOG_PREFIXES` 那份文案副本随文件一起消失，因此**同步检查** `store.LOAD_LINE` / `store.RENDER_PENDING_LINE` 的其余引用点仍成对：

```bash
grep -rn "LOAD_LINE\|RENDER_PENDING_LINE" --include=*.py auditengine tests
```
Expected: 只剩 `auditengine/store.py` 的定义处与 `tests/engine/test_load_state_sync.py` 的两处引用；`test_cutover_ledger.py` 里那条 `assertIn("已重新装载", …)` 不受影响。

- [ ] **Step 5：改 N105/N107 的纪律句**（旧脚本不再是写者之后，"同一案子同一时刻只准用一种入口"从纪律降级为"仅剩人工编辑器"，N107① 的措辞同步；改完把两段的"在此之前"读一遍，不许留下已经失效的条件）

- [ ] **Step 6：提交 + 登记值同笔**（删一个测试文件 = 收集数减少，必须本笔改 `expected_selected` 并两口径同量；候选树测量与算术都要写）

---

## Group C — 真案脱敏副本（退场 N104，兑现 spec §11.2）

### Task 6（C1）：`scripts/make_desensitized_fixture.py`（确定性脱敏 + 清单）

**Files:**
- Create: `scripts/make_desensitized_fixture.py`
- Create: `tests/engine/fixtures/case_desensitized/…`（生成物，进仓）
- Test: `tests/engine/test_desensitized_fixture.py`（Task C2）

**Interfaces:**
- Consumes: 真实业务根（只读）`D:\审计业务`：`_系统/项目台账.csv`、三案目录的 `事项清单.csv / 问题台账.csv / 证据台账.csv`、`_系统/数据字典/事项字典_本局口径.csv`、`类别登记.csv`、`辅助词表.csv`、`资料类别编码.csv`
- Produces: `make_desensitized_fixture.main(argv) -> int`（0 成功 / 3 源根不存在 / 4 形状不符），stdout 只 ASCII 计数行；输出目录 `tests/engine/fixtures/case_desensitized/`

脱敏规则（**逐列点名**，实现就按这张表写；没点名的列一律原样保留，因为它们是形状而不是身份）：

| 列 | 规则 |
|---|---|
| `项目台账.项目名称` | `【脱敏】<审计类型>样案<序号:02d>` |
| `项目台账.被审计单位`、`问题台账.责任单位`、`问题台账.实施机构` | `脱敏单位<两位序号>` |
| `问题台账.项目名称` | 与所属项目的替换后名称一致 |
| `问题台账.所属区域` | `脱敏区域<两位序号>` |
| `问题台账.问题标题` | `脱敏问题<WT 编号>` |
| `问题台账.事实描述`、`事实描述（初稿）` | 保留**长度与标点形状**：正文换成等长 `×` 串（`len()` 相同） |
| `事项清单.事项名称`、`字典.审计事项`、`字典.事项说明` | 保留长度与括号/顿号形状：字母数字原样，其余汉字一律换成 `字` |
| `证据台账.证据名称`、`证明事项`、`文件路径` | `脱敏证据<ZJ 编号>`；路径列一律 `03_实施/证据/<两位>.pdf` |
| 所有 `*.csv` 表头 | **一字不改**（列名与顺序就是契约本身） |
| 编号列（`项目编号/事项编号/问题编号/证据编号/条目号/类别号/编码`） | **一字不改**（跨项目重号 SX-001/WT-001/ZJ-001 正是要留的性质） |
| 值域列（`lib.ENUMS` 里那些） | **一字不改**（值域分布就是要测的东西） |

- [ ] **Step 1：写失败的判据（放在 C2 文件里先落一半）**

```python
REAL_TOKENS = ("景德镇", "雨污分流", "PPP")     # 真根里出现过、且绝不该出现在仓内的串


def test_fixture_contains_no_real_place_or_unit_names():
    root = FIXTURE
    hits = []
    for f in sorted(root.rglob("*.csv")):
        text = f.read_text(encoding="utf-8-sig")
        for tok in REAL_TOKENS:
            if tok in text:
                hits.append(f"{f.relative_to(root)}: {tok}")
    assert hits == [], "脱敏副本里还留着真案身份信息：" + "；".join(hits)
```

- [ ] **Step 2：跑到红** —— 此时还没有 fixture，判据应当以"目录不存在"红；先让 Step 3 造出来。

- [ ] **Step 3：写生成脚本**，要点（实现必须逐条覆盖，不许省略）：

```python
def desensitize_project_row(row: dict, idx: int) -> dict:
    """一行项目台账的脱敏：只动身份列，编号/审计类型/日期/值域一律原样。

    编号原样是硬要求 —— `2026-100` 这类键连着目录名与外键，改了它们就等于改了
    "跨项目重号"这条要测的性质（副本的全部意义就在形状是真的）。
    """
    out = dict(row)
    out["项目名称"] = f"【脱敏】{row.get('审计类型', '其他')}样案{idx + 1:02d}"
    out["被审计单位"] = f"脱敏单位{idx + 1:02d}"
    return out


def desensitize_issue_row(row: dict, proj: dict, seq_of: dict, area_of: dict) -> dict:
    """问题台账一行。`seq_of` = 问题编号→该案内的序号（按台账行序，确定性的，不用随机数）；
    `area_of` = 原区域→脱敏区域（按去重后排序分配，保证同一原区域在全库映射一致）。

    为什么全部要确定性：副本是"生成一次进仓"的东西，跑两遍必须逐字节相同
    （Task C1 Step 4 的 `--check` 就是判这个）。用 `random`/`time` 会让第二次跑就漂。
    """
    out = dict(row)
    out["项目名称"] = proj["项目名称"]
    out["责任单位"] = proj["被审计单位"]
    out["实施机构"] = f"脱敏机构{seq_of[row.get('问题编号', '')]:02d}"
    out["所属区域"] = area_of.get(row.get("所属区域", ""), "脱敏区域00")
    out["问题标题"] = f"脱敏问题{row.get('问题编号', '')}"
    out["事实描述"] = "×" * len(row.get("事实描述", ""))
    out["事实描述（初稿）"] = "×" * len(row.get("事实描述（初稿）", ""))
    return out
def mask_text(text: str) -> str:
    """保留长度与标点/数字形状：汉字一律换成 `字`，其他字符原样。

    为什么不是删掉：双跑装置要判的是"两边形状是否相同"，长度塌掉会让门禁的字数类
    判据在副本上永远不响 —— 那正是本档要避免的"空差异"。
    """
    return "".join("字" if "\u4e00" <= ch <= "\u9fff" else ch for ch in text)


def main(argv=None) -> int:
    args = _parse(argv)                       # --src（默认 lib.DEFAULT_ROOT） --out（固定 fixtures 目录） --check
    src = Path(args.src)
    if not src.is_dir():
        print("error: business root missing", file=sys.stderr)
        return 3
    if args.check:                            # 已有 fixture 时：重跑一遍必须逐字节相同（幂等性）
        return _check_idempotent(src, args.out)
    n = _build(src, args.out)
    print(f"desensitized files={n} cases={len(_roster(src))} rows={_row_total(args.out)}")
    return 0
```

`_build()` 逐案目录写文件，表头一律来自 `lib.*_HEADER`（不许自己拼列序）。
`_check_idempotent()` 对每个文件重算脱敏结果并比对磁盘，任何差异 ⇒ 4。

- [ ] **Step 4：实跑一次生成，再跑一次 `--check`**

```bash
MSYS_NO_PATHCONV=1 .venv/Scripts/python.exe -B -X utf8 scripts/make_desensitized_fixture.py
MSYS_NO_PATHCONV=1 .venv/Scripts/python.exe -B -X utf8 scripts/make_desensitized_fixture.py --check; echo rc=$?
```
Expected: 第一次打印 `desensitized files=… cases=3 rows=…`（把真实读数记进提交信息）；第二次 `rc=0`。

- [ ] **Step 5：跑到 Step 1 的判据绿**（真名一个都不剩）

- [ ] **Step 6：提交**（fixture 是数据文件，`check-added-large-files` 钩子会看体积；先跑 `du -sk tests/engine/fixtures` 并把体积写进提交信息）

### Task 7（C2）：脱敏副本升成常驻判据（真案臂不再只靠手工）

**Files:**
- Test: `tests/engine/test_desensitized_fixture.py`
- Modify: `docs/KNOWN_GAPS.md`（N104 → ✅）

**Interfaces:**
- Consumes: `auditengine.dualrun.prepare(src_root, work, *, only_case=None)`、`dualrun.main(["--root", …])`
- Produces: `engine dual-run` 在 CI 里跑真案形状的臂

- [ ] **Step 1：写判据**（四件事各自一条，都成对）

```python
def test_fixture_shape_matches_the_contract():
    """表头/列序与 `lib.*_HEADER` 必须严丝合缝，编号必须仍是项目内作用域。"""
def test_fixture_keeps_the_three_hard_shapes():
    """跨项目重号 SX-001/WT-001/ZJ-001、空链接列（`来源事项`/`问题编号` 为 NULL 的那类）、
    金额写成文本（`2.3万`）—— M3 合成案造的四件事，副本里必须至少存在三件，
    否则副本就没在测真案形状（读数从 fixture 里数，不许写死）。"""
def test_dual_run_over_the_fixture_is_clean():
    """`engine dual-run --root <fixture>` 必须 rc=0 且五层全 0 项。

    这是 N104 的收口动作本身：真案形状的对齐证明从此每次提交都跑，
    不再只在"某人某晚记得手工跑一次脚本"时才有。"""
def test_fixture_is_idempotent_against_the_generator():
    """生成器 `--check` 必须 rc=0（副本不会悄悄漂于规则）。"""
```

`test_dual_run_over_the_fixture_is_clean` 的实现要点：把 fixture 复制进 `tempfile` 目录再跑
（判据不许写进 `tests/engine/fixtures/` —— 那会让下一次收集看见脏文件），断言
`rc == 0` 并从 stdout 解析 `layer1=0 … layer5=0 bom=0`；再加一条正控制：
断言 fixture 里确实有跨项目重号（否则"rc=0"可能是空数据白跑）。

- [ ] **Step 2：跑到红**（先让它缺东西：断言 fixture 里没有第 3 件形状时必须红，说明判据不是恒绿）

- [ ] **Step 3：如果缺形状，改生成器规则（补一件），不改判据阈值**

- [ ] **Step 4：跑到绿 + 全套引擎套件过一遍**

Run: `MSYS_NO_PATHCONV=1 .venv/Scripts/python.exe -B -X utf8 -m unittest tests.engine.test_desensitized_fixture tests.engine.test_dual_run -v`

- [ ] **Step 5：N104 改判 + 登记值同笔（新增 4 条判据 = +4；若测试文件在 `tests/engine/`，pytest 收集同样 +4）**

- [ ] **Step 6：提交**

---

## Group D — project 切库与卡片回归人工文书（N108，用户裁定"人工文书"）

### Task 8（D1）：引擎不再改写卡片；阶段不一致报 WARN；门禁 stage 取值改台账优先

**Files:**
- Modify: `auditengine/ledger.py:269-277`（删掉写 `00_项目信息.md` 那 9 行）
- Modify: `auditengine/gates.py:851-859`（`stage` 取值改成台账优先）
- Modify: `auditengine/gates.py`（新增一条 WARN finding，位置放在 `run_stage_gates` 尾部或 `run_all` 内）
- Test: `tests/engine/test_project_card_is_human.py`（新建）

**Interfaces:**
- Consumes: `gates._parse_card(root, code) -> dict[str, str]`、`gates._ledger_row(root, code) -> dict`、`gates.Finding(level, code, message, ref, fix, project=...)`
- Produces: 新 finding 码 `PROJECT_CARD_STAGE_STALE`（WARN）；`update_project` 不再动卡片；`run_all` 的 `stage` 来源唯一

- [ ] **Step 1：写失败的判据**

```python
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from auditengine import bootstrap as bs, gates, ledger, lib  # noqa: E402

CODE = "2026-001"
UNIT = "某某局"
ATYPE = "预算执行审计"


def _fresh_root(tmp_path):
    """每判一条自己造一棵根：`ensure_project` 会写 00_项目信息.md，复用目录会串味。"""
    root = Path(tmp_path)
    (root / "_系统").mkdir(parents=True, exist_ok=True)
    bs.bootstrap_root(root)
    bs.ensure_project(root, CODE, UNIT, ATYPE)
    return root


def _card(root):
    return lib.project_dir(root, CODE) / "00_项目信息.md"


def _set_card_stage(root, stage):
    card = _card(root)
    text = card.read_text(encoding="utf-8")
    card.write_text(text.replace("- 当前阶段：准备", f"- 当前阶段：{stage}"), encoding="utf-8")


def test_update_project_never_touches_the_card(tmp_path):
    """卡片 = 人工文书（2026-11-06 用户裁定）。引擎写台账，但**不许**替人改文书。

    旧形状是：`update_project` 改完 CSV，还要在卡片里把 `- 当前阶段：` 那一行替换掉。
    那等于同一件事有两个人写、两份真相 —— 正是本次重构要消灭的那一类。
    现在只许有一条：台账是机器真相，卡片是人写的，两份不一致由门禁报出来。
    """
    root = _fresh_root(tmp_path)                        # bootstrap_root + ensure_project
    card = _card(root)
    mine = card.read_text(encoding="utf-8") + "- 备注：这是我手工写的一句\n"
    card.write_text(mine, encoding="utf-8")
    ledger.update_project(root, CODE, {"阶段": "实施"})
    assert card.read_text(encoding="utf-8") == mine, "引擎改写了人工文书"
    assert ledger.query_project(root, CODE)[0]["阶段"] == "实施"


def test_gate_reports_the_stage_mismatch_as_warn(tmp_path):
    root = _fresh_root(tmp_path)
    ledger.update_project(root, CODE, {"阶段": "实施"})
    card = _card(root)
    card.write_text(card.read_text(encoding="utf-8").replace(
        "- 当前阶段：准备", "- 当前阶段：归档"), encoding="utf-8")
    codes = {f.code: f.level for f in gates.run_all(root, CODE)}
    assert "PROJECT_CARD_STAGE_STALE" in codes, codes
    assert codes["PROJECT_CARD_STAGE_STALE"] == "WARN", codes


def test_gate_stage_resolution_follows_the_ledger_not_the_card(tmp_path):
    """`run_all` 以前是"卡片优先"：卡片写着归档，门禁就按归档查 —— 人工文书在决定机器判定。

    反证要做实：台账=实施、卡片=归档 时，必须仍按 **实施** 那批门禁跑（用一个只在
    实施阶段响的码当探针，比如 `DG_MISSING`/`ZJ_MISSING`）。
    """
    root = _fresh_root(tmp_path)
    ledger.update_project(root, CODE, {"阶段": "实施"})
    _set_card_stage(root, "归档")
    with_card = {f.code for f in gates.run_all(root, CODE)}
    ledger.update_project(root, CODE, {"阶段": "报告"})
    other = {f.code for f in gates.run_all(root, CODE)}
    assert with_card != other, (
        "两种阶段结论相同 ⇒ 这条判据测不到 stage 取值来源，"
        "先确认有一个码只在某一个阶段响，再回来改判据")


def test_missing_card_does_not_fire_the_new_warn(tmp_path):
    """卡片不存在时不许报：那是"还没写"，不是"写歪了"，误阻断是门禁最坏的一类红。"""
    root = _fresh_root(tmp_path)
    _card(root).unlink()
    codes = {f.code for f in gates.run_all(root, CODE)}
    assert "PROJECT_CARD_STAGE_STALE" not in codes, codes
```

- [ ] **Step 2：跑到红**（`test_update_project_never_touches_the_card` 必须红，红在"引擎改写了人工文书"；后两条可能同批红）

- [ ] **Step 3：改实现**（删 `ledger.py:269-277` 那段卡片写入，原地留一行注释说明"卡片是人工文书，M6 起引擎不写；不一致由 `PROJECT_CARD_STAGE_STALE` 报"。**同笔必须改写 `update_project` 的文档字符串**：它现在明写"同时把项目卡一起改掉，避免卡片与台账出现两个真相"（`ledger.py:252`），那是与本任务裁定**相反**的旧决定 —— 留着它，下一个读者会以为写卡片是设计意图，照着把它加回来。新口径一句话：台账是机器真相，卡片是人工文书，两份不一致由门禁报 WARN，引擎永远不代写。；`gates.py:853-854` 改成 `stage = _ledger_row(root, code).get("阶段") or "准备"`；在 `run_all` 里加：

```python
    card_stage = _parse_card(root, code).get("当前阶段", "")
    if card_stage and ledger_stage and card_stage != ledger_stage:
        findings.append(Finding(
            "WARN", "PROJECT_CARD_STAGE_STALE",
            f"卡片里「当前阶段：{card_stage}」与项目台账里「阶段：{ledger_stage}」不一致",
            "00_项目信息.md",
            "卡片是人工文书，请由人改写它（引擎不代写）；阶段以项目台账为准",
            project=code))
```

- [ ] **Step 4：跑到绿 + 双跑装置过一遍**（这条改了门禁结论，必须证明两路同结论）

Run: `MSYS_NO_PATHCONV=1 .venv/Scripts/python.exe -B -X utf8 -m unittest tests.engine.test_project_card_is_human tests.engine.test_check_project tests.engine.test_prepare_gates tests.engine.test_dual_run -v`
Expected: 全 `ok`。若 `test_check_project` 里有一条依赖"卡片优先"的老断言，**那是行为改变而不是回归**，改判据并把理由写进提交信息（不许默默放宽）。

- [ ] **Step 5：N108 改判 + 提交**（+4 条 ⇒ 登记值同笔，两口径同量）

### Task 9（D2）：`project` 进 `store.SWITCHED`

**Files:**
- Modify: `auditengine/store.py:42-43`（`SWITCHED` 加 `"project"`）
- Modify: `auditengine/ledger.py`（`main()` 的 `tables = [args.kind] …` 那行天然覆盖 project；确认无需再改）
- Test: `tests/engine/test_cutover_project.py`（新建）

**Interfaces:**
- Consumes: `store.upsert_row(root, code, table, row, *, row_no)`（`project` 走 `conflict_cols=[id_col]` 那条分支已存在）、`store.replace_rows`（**不适用**：project 有子表外键，必须走 upsert）
- Produces: `SWITCHED` = 7 张表

- [ ] **Step 1：写失败的判据**（五件事，形状照 `test_cutover_ledger.py`，一条不许省）

形状照 `tests/engine/test_cutover_ledger.py`，靶子换成 `project`。**注意写入口只有一个**：
命令面与签名已在 2026-11-06 逐条实跑核过（未切库状态下）：`ledger.main(["--root", R, "update", "--kind", "project", "--project", "2026-001", "--set", "阶段=实施", "--set", "主审=张三"])` ⇒ `rc=0`、打印 `update ok 2026-001`、盘上那一行变成 `('实施','张三')`；`ledger.update_project(root, code, row_id, fields)` 的四位置参数形状也跑过。当前 `store.SWITCHED` 实测 6 张 `{dict_item, item, issue, evidence, dict_aux, dict_category}`，本任务之后是 7 张。`ledger.add_project` 是故意抛的（"项目行由 bootstrap.py 创建"），所以本任务切的是
`update_project`（`engine ledger update --kind project`），**建行仍然由 bootstrap 写 CSV** ——
那条路靠 0002 的对账吸收，Step 5 专门判它。

```python
import io
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from auditengine import bootstrap as bs, db, gates, ledger, lib, store  # noqa: E402

CODE = "2026-001"
PFILE = "_系统/项目台账.csv"


def _root():
    tmp = tempfile.TemporaryDirectory()
    root = Path(tmp.name)
    (root / "_系统").mkdir(parents=True)
    bs.bootstrap_root(root)
    bs.ensure_project(root, CODE, "某某局", "预算执行审计")
    return root, tmp


def _cli(root, *argv):
    bo, be = io.StringIO(), io.StringIO()
    with redirect_stdout(bo), redirect_stderr(be):
        rc = ledger.main(["--root", str(root), *argv])
    return rc, bo.getvalue() + be.getvalue()


def _csv_bytes(root):
    return {str(p.relative_to(root)).replace("\\", "/"): p.read_bytes()
            for p in sorted(Path(root).rglob("*.csv"))}


def _update(root, **fields):
    pairs = []
    for k, v in fields.items():
        pairs += ["--set", f"{k}={v}"]
    return _cli(root, "update", "--kind", "project", "--project", CODE, *pairs)


class ProjectCutoverTest(unittest.TestCase):
    def setUp(self):
        self.root, self.tmp = _root()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(store.switch_off)
        self.ppath = self.root / PFILE

    def test_project_write_lands_in_db_and_renders_the_ledger(self):
        rc, out = _update(self.root, 阶段="实施", 主审="张三")
        self.assertEqual(rc, 0, out)
        conn = db.connect(self.root)
        db.migrate(conn)
        got = conn.execute('SELECT "阶段", "主审" FROM project WHERE "项目编号"=?',
                           (CODE,)).fetchall()
        conn.close()
        self.assertEqual(got, [("实施", "张三")], got)
        rows = lib.read_csv(self.ppath, lib.PROJECT_HEADER)
        self.assertEqual((rows[0]["阶段"], rows[0]["主审"]), ("实施", "张三"),
                         "库里写了但盘上没渲染出来 ⇒ 门禁与技能读到的还是旧阶段")

    def test_switched_and_unswitched_project_writes_are_byte_identical(self):
        rc, out = _update(self.root, 阶段="报告", 报告日="2026-11-06")
        self.assertEqual(rc, 0, out)
        rb, tb = _root()
        self.addCleanup(tb.cleanup)
        ledger.update_project(rb, CODE, CODE, {"阶段": "报告", "报告日": "2026-11-06"})
        a, b = _csv_bytes(self.root), _csv_bytes(rb)
        self.assertEqual(sorted(a), sorted(b), f"文件集合不同：{set(a) ^ set(b)}")
        diff = [k for k in a if a[k] != b[k]]
        self.assertEqual(diff, [], f"同一次写在两路产出不同字节：{diff}")

    def test_project_update_keeps_row_no(self):
        for i in range(3):
            bs.ensure_project(self.root, f"2026-10{i+1}", f"局{i}", "预算执行审计")
        rc, out = _update(self.root, 阶段="实施")
        self.assertEqual(rc, 0, out)
        conn = db.connect(self.root)
        db.migrate(conn)
        rows = conn.execute('SELECT "项目编号", row_no FROM project ORDER BY row_no').fetchall()
        conn.close()
        self.assertEqual([r[1] for r in rows], list(range(len(rows))), rows)
        self.assertEqual(rows[0][0], CODE, f"更新把行号挪了/把行挪到表尾：{rows}")

    def test_out_of_band_project_ledger_edit_survives_a_switched_write(self):
        """M5-③ 那条性质在 project 上也要有：带外改值（行数不变）之后一次切库写不许把它渲染没。"""
        rc, out = _update(self.root, 阶段="实施")
        self.assertEqual(rc, 0, out)
        rows = lib.read_csv(self.ppath, lib.PROJECT_HEADER)
        rows[0]["审计组长"] = "带外写的组长"
        lib.write_csv(self.ppath, rows, lib.PROJECT_HEADER)
        rc, out = _update(self.root, 进点日="2026-11-10")
        self.assertEqual(rc, 0, out)
        after = lib.read_csv(self.ppath, lib.PROJECT_HEADER)
        self.assertEqual(after[0]["审计组长"], "带外写的组长",
                         "project 没接住 0002 的对账 ⇒ 切这张表就是重新打开覆盖的口子")

    def test_bootstrap_created_row_is_absorbed_not_lost(self):
        """建行仍然由 bootstrap 写 CSV：这条路必须被内容对账吸收（N108 留在 bootstrap 的后果）。"""
        rc, out = _update(self.root, 阶段="实施")
        self.assertEqual(rc, 0, out)
        bs.ensure_project(self.root, "2026-002", "第二局", "经济责任审计")
        rc, out = _cli(self.root, "update", "--kind", "project", "--project", "2026-002",
                       "--set", "阶段=准备")
        self.assertEqual(rc, 0, out)
        conn = db.connect(self.root)
        db.migrate(conn)
        codes = sorted(r[0] for r in conn.execute("SELECT "项目编号" FROM project"))
        conn.close()
        self.assertEqual(codes, [CODE, "2026-002"], codes)

    def test_gate_conclusions_identical_both_ways_after_project_writes(self):
        rc, out = _update(self.root, 阶段="实施")
        self.assertEqual(rc, 0, out)
        switched = sorted(f"{f.code}/{f.level}" for f in gates.run_all(self.root, CODE))
        rb, tb = _root()
        self.addCleanup(tb.cleanup)
        ledger.update_project(rb, CODE, CODE, {"阶段": "实施"})
        control = sorted(f"{f.code}/{f.level}" for f in gates.run_all(rb, CODE))
        self.assertTrue(switched, "门禁一条都不报 ⇒ 两路相等是空相等")
        self.assertEqual(switched, control,
                         f"project 切库改变了门禁结论：只新有 {set(switched) - set(control)}，"
                         f"只旧有 {set(control) - set(switched)}")
```

- [ ] **Step 2：跑到红**（第一条红在"库里没有那一行"）

- [ ] **Step 3：把 `"project"` 加进 `SWITCHED`**，同时确认 `store._scoped_tables()` 不含 project（`_cols_for_write` 因此不加 `project_code` 列）与 `ID_BY_TABLE["project"]="项目编号"` 仍在名册里（它是 `upsert_row` 的准入名单）。

- [ ] **Step 4：跑到绿 + 全套**

Run: `MSYS_NO_PATHCONV=1 .venv/Scripts/python.exe -B -X utf8 -m unittest tests.engine.test_cutover_project tests.engine.test_cutover_ledger tests.engine.test_cutover_dict tests.engine.test_load_state_sync tests.engine.test_csvstore_roundtrip -v`
Expected: 全 `ok`（`test_load_state_sync` 里 `sync_scopes` 的 project 作用域本就已覆盖）。

- [ ] **Step 5：真根双跑臂实跑一次**（只在业务盘挂载时）

```bash
MSYS_NO_PATHCONV=1 .venv/Scripts/python.exe -B -X utf8 scripts/prove_dual_run_on_real_root.py
```
Expected: `verdict rc=0`、五层 + bom 全 0、`source_write=0`、`compared=14`、`cases=3`、`injected=0`。读数逐字进提交信息。

- [ ] **Step 6：N108 结案 + 登记值同笔 + 账本行 `cutover-switched-tables` 复钉（三张 → 七张）**

### Task 10（D3）：spec 与账本的收尾（把 M6 的实况写回设计文档）

**Files:**
- Modify: `docs/superpowers/specs/2026-11-02-audit-engine-refactor-design.md`（新增 §7.6 M6 实况；§7.1 那条"12 条用例"的更正注随退役文件一并改为"本文件已删"）
- Modify: `.superpowers/claims/refactor.tsv` + `.expected`

- [ ] **Step 1：账本复钉**（含新行：`resources-docx-count`=28、`resources-manifest-rows`=29、`engine-abs-path-exemptions`=1、`project-cutover-test-defs`、`fixture-dual-run-test-defs`；每行先手跑再入账本）

```bash
bash "C:/Users/admin/.qoder-cn/skills/evidence-grade-report/scripts/claims-check.sh" --update "D:/工作/audit/.superpowers/claims/refactor.tsv"
bash "C:/Users/admin/.qoder-cn/skills/evidence-grade-report/scripts/claims-check.sh" "D:/工作/audit/.superpowers/claims/refactor.tsv"
```
Expected: `DRIFT=0 NEW=0 ERROR=0 EMPTY=0 ORPHAN=0 MALFORMED=0 STALE=0`（`tests-name-collision-repo-vs-skill` 第一个数会随仓库文件数变化，那是它的用途之一；第三个数必须仍是 `0`）。

- [ ] **Step 2：spec §7.6 写全四件事的"决定 + 读数"**：资源入包后包里唯一允许的一条包外路径及其豁免理由；文档命令翻转的 24→0 与 `captured/ran` 读数；退役闸兑现（`1 failed + N skipped` → 删文件）；脱敏副本的四条判据；`project` 切库 + 卡片=人工文书的后果（`PROJECT_CARD_STAGE_STALE` 与 stage 取值来源改变）。

- [ ] **Step 3：跑一次干净检出判据**（此时**不跑任何其他东西**）

```bash
MSYS_NO_PATHCONV=1 .venv/Scripts/python.exe -B -X utf8 scripts/prove_fresh_checkout_tests.py
```
Expected: `绿：collected <登记值> = 登记值，红 0 条全在名单内，跳过 … 逐点一致，副作用全在名单内，造库陷阱已武装且全程未触发`，`rc=0`。若非 0，按判据的输出处理，不许把它读成"环境又漂了"而不查。

- [ ] **Step 4：evidence 提交**（原始读数存 `.superpowers/refactor/gate_run_<sha>.txt` 并随笔提交；提交信息里"绿"必须与同批非绿读数一起写，本仓规矩）

---

## Self-Review（写完后我自己跑的三张清单）

**1. Spec coverage（spec 里每条要求都能指到任务吗）**

- §4 / 决策 5"资源入包" → A1、A2 ✅（N99 结案）
- §7.1 与 N100"SKILL.md / references 命令翻转 + `test_documented_commands` 改仓内口径" → B1 ✅（新形态分支 M2-③ 已存在，旧形态分支在 B1 转成退役闸，B2 删对照文件）
- N104 / §11.2"真案脱敏副本缺失即 M6 不许动" → C1、C2 ✅（升成常驻判据，操作者脚本仍保留）
- N108"project 切库 + `00_项目信息.md` 口径" → D1、D2 ✅（用户裁定：人工文书 ⇒ 引擎不写卡片 + WARN 码 + stage 取值唯一化）
- 未覆盖而**有意**不覆盖：N106 的"字典读也进库"与 N107② 的"门禁改读库" ⇒ 那是 M7（`spec §7.5` 已写明第 2 条判据到那天要反转）；N109 的 `app/` 出站面 ⇒ 归机器配置，仓库不代决定。

**2. Placeholder scan**：第一稿里有四处不合格的省略，复核时全部填实了 —— A1 Step 1 的代码摘略行（改成"只改这三处，其余一字不动"的点名）、C1 的 `desensitize_project_row(...) -> dict: ...`（补成可跑实现，含"编号为什么原样保留"的理由）、D2 的五条 `...` 判据 stub（补成完整 unittest，另加一条 `bootstrap 建行仍靠对账吸收`，因为 `ledger.add_project` 是故意抛的、project 只有 `update_project` 一个写入口）、以及 D1 里 Finding 的引号嵌套（改成「」，原写法是不可运行的 Python）。全文现在没有 TBD/TODO/"适当处理"；每条判据都可跑；每个读数都写明取法命令。

**3. Type consistency**：`Finding(level, code, message, ref, fix, project=)` 顺序与 `auditengine/gates.py:25-36` 一致；`store.upsert_row(root, code, table, row, *, row_no)` 与 `store.py:213` 一致；`dualrun.prepare(src_root, work, *, only_case=None)` 与 `dualrun.py:89` 一致；`ledger.update_project(root, code, fields)` 与 `ledger.py` 现签名一致；新增的 `auditengine.RESOURCES_DIR` 在 A1 定义、A2/C/D 只引用不再定义。

## Plan 分组可拆性（scope check 的答复）

四组各自能独立交付、独立验收：A 完就自洽（fresh clone 不再依赖技能目录）；B 完就退役（旧脚本封存、文档单一命令面）；C 完就多一条常驻真案臂；D 完就七张表全切。依赖只有两条硬边：B2 删文件前必须完成 B1（否则退役闸没有替代品）；D2 之前必须完成 D1（否则 `project` 切库会把"引擎写卡片"这个第二真相带进库里）。若执行时想拆，按 A→B→C→D 拆成四份计划，顺序不变。
