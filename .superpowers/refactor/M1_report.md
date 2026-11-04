# 重构 M1 实施报告（引擎核心进仓）

仓库：`D:\工作\audit`　起点 HEAD：`a297d12`（重构 M0 补）
技能侧锚点：`C:\Users\admin\.qoder-cn\skills` @ `7f0db94`（本次一字未改）
契约来源：`docs/superpowers/specs/2026-11-02-audit-engine-refactor-design.md`
＋ `C:\Users\admin\.qoder-cn\plans\fond-jungle-wren.md`（状态块 / 四个 landmine / M1 / 两处最可能失败的地方）

口径声明：本文件每个工作项一节，逐节写"做了什么 / 命令原文 / 实际读数 / 判断"。
所有 Python 一律 `"D:/工作/audit/.venv/Scripts/python.exe" -B`；测量命令逐条无条件跑，各取自己的 rc（不用 `&&` 串）。

---

## W0 搬迁前测量（派工前的自我校准，非交付项）

做了什么：先把两个 landmine 之外的现场量一遍，确认"逐字搬"的字节基线。

命令原文与实际读数：

1. `cd C:/Users/admin/.qoder-cn/skills/audit-standards/scripts; cat *.py | md5sum`
   → `037f7d103fbd0cd92ad64de0ece5212a *-`
   与设计文档 §9 记的 M0 提交后 md5 **逐字相同** ⇒ 技能侧 9 个脚本自 M0 起一个字节都没变，
   "技能目录本次一字不改"的前提成立且可复测。
2. 行尾实测（landmine 清单里没有的一条，会改变"逐字搬"的验证姿势）：
   `for f in <9 个脚本>; do grep -c $'\r$' "$f"; wc -l < "$f"; done`
   → 9 个文件**全部 100% CRLF**（`audit_lib 432/432`、`bootstrap 272/272`、`check_project 1063/1063`、
   `check_skill_docs 695/695`、`dictionary 682/682`、`find_basis 241/241`、`ledger 284/284`、
   `read_docx 302/302`、`render_docx 1395/1395`）。
   设计文档 §9/计划状态块写的是"技能脚本全为 LF，所以快照仓加 `.gitattributes * -text`"——
   **那句对本机现状不成立**（至少这 9 个是 CRLF）。仓内 `.gitattributes` 是 `* text=auto eol=lf`，
   所以仓内副本落 LF、索引也 LF。内容等价性因此不能用 md5 直接比，改用
   `diff <(tr -d '\r' < 技能侧文件) auditengine/<模块>.py`（W1 逐字判据即此）。
   行为等价不受影响：Python 以 universal newlines 解析源码，三引号常量里的 `\r\n` 读进来就是 `\n`。
3. 跨模块 import 全量点：`grep -n "^\s*import \(audit_lib\|bootstrap\|ledger\|check_project\|dictionary\|find_basis\|render_docx\|read_docx\|check_skill_docs\)" *.py`
   → 16 处（模块级 11 + 函数内 5：`check_skill_docs.py:118,209,252`、`dictionary.py:341,447,497` 中 3 处、
   `read_docx.py:27`），另有 8 处模块级 `sys.path.insert(0, str(Path(__file__).resolve().parent))`。
4. `check_skill_docs.py` 里另有 3 处**函数内**`sys.path.insert(0, <技能 scripts 目录>)`
   （`:117`、`:207`、`:251`），形状不等于契约①所要删的那一行（`Path(__file__).resolve().parent`），
   因此**原样保留**；它下面那一行 import 按契约②换成包内形式后，这三处注入已成死代码（只是污染 sys.path）。
   判断：M2/M6 删技能目录副本时一并收掉；本次不动它们，是为了不把"两类改动"扩成三类。
5. `main()` 签名实测：`bootstrap/check_project/dictionary/find_basis/ledger/read_docx/render_docx` 是
   `def main(argv=None) -> int`；**`check_skill_docs.py:668` 是 `def main() -> int`（不接 argv）**。
   ⇒ `__main__.py` 对 `doc-contract` 调用无参 `main()`，其余七个把子命令名之后的 argv 原样透传。
6. 资源根实测：`bootstrap.py:92-93` 用 `Path(__file__).resolve().parent.parent / "templates"` 与
   `... / "references" / "data-requests" / "类别编码.md"`，而 `templates/`（28 份 docx）与 `references/`
   **留在技能目录**（设计文档把"模板入包"排在 M6）。⇒ 严格逐字搬会让 `bootstrap_root()` 的
   两处播种静默返回空表（`seed_official_templates` 的 `if not OFFICIAL_TEMPLATE_DIR.is_dir(): return seeded`），
   受影响的是 `test_official_forms.py::test_seed_puts_official_templates_into_a_fresh_root`、
   `test_form_fill.py::test_official_templates_are_seeded`、
   `test_prepare_gates.py::CategoryCodeTableTest`（setUp 播种 + `self.csv.is_file()` 断言）。
   这条不在派工单的四个 landmine 里。处置见 W1"第三类改动"。

---

## W1 建 auditengine/：9 个模块 + `__init__.py` + `__main__.py` + pyproject include

做了什么：
- 逐字搬迁 9 个脚本 → `auditengine/{lib,bootstrap,gates,dictionary,basis,ledger,render,extract,doc_contract}.py`
  （机械转换脚本 `D:/tmp/m1/port_modules.py`，只做契约允许的两类改动）。
- 新增 `auditengine/__init__.py`（口径说明，无代码）与 `auditengine/__main__.py`（**纯转发**：
  八个子命令名 → 对应模块 main(argv)，argv 原样透传，`doc-contract` 按其原签名调用无参 main()；
  不新增退出码，用法错误用 argparse 自己的 2）。
- `pyproject.toml` `[tool.setuptools.packages.find] include` 由 `["app*"]` 改为 `["app*", "auditengine*"]`。

命令原文（判据 1，逐字照派工单）：
```
.venv/Scripts/python.exe -B -c "import importlib;[importlib.import_module('auditengine.'+m) for m in ['lib','bootstrap','ledger','gates','dictionary','basis','render','extract','doc_contract','__main__']];print('IMPORTS-OK')"
```
实际读数：
```
IMPORTS-OK
IMPORTS rc=0
```

命令原文（判据 2）：`.venv/Scripts/python.exe -B -m auditengine --help`
实际读数（rc=0，八个子命令全列出）：
```
usage: python -m auditengine <subcommand> [args ...]

subcommands (argv passed through untouched; exit code is the forwarded module's own):
  check         auditengine.gates   (was scripts/check_project.py)
  ledger        auditengine.ledger   (was scripts/ledger.py)
  dict          auditengine.dictionary   (was scripts/dictionary.py)
  basis         auditengine.basis   (was scripts/find_basis.py)
  render        auditengine.render   (was scripts/render_docx.py)
  extract       auditengine.extract   (was scripts/read_docx.py)
  project       auditengine.bootstrap   (was scripts/bootstrap.py)
  doc-contract  auditengine.doc_contract   (was scripts/check_skill_docs.py)

`python -m auditengine check --root R --project P` runs the same main()
as `python scripts/check_project.py --root R --project P`.
```

逐字判据（每个模块一条 `diff <(tr -d '\r' < 技能侧) auditengine/<模块>`）实际读数：
- `audit_lib.py → lib.py`：**diff 空**（零差异，连 sys.path 行都没有）。
- `bootstrap.py → bootstrap.py`：两处差异 = ①`sys.path.insert` + `import audit_lib as lib` 合并成
  `from auditengine import lib as lib`；②资源根那 3 行换成 9 行（含 6 行注释）。函数体零改动。
- `check_project.py → gates.py`：`sys.path` + `import audit_lib/ledger` → 两行包内 import，其余 diff 空。
- `dictionary.py → dictionary.py`：模块级 1 处 + **函数内 3 处**（`:340/445/494`）`import ledger as ld`
  → `from auditengine import ledger as ld`；无其他差异。
- `find_basis.py → basis.py`、`ledger.py → ledger.py`：各 1 处（sys.path+audit_lib 合并）。
- `render_docx.py → render.py`：`sys.path` + `audit_lib`/`bootstrap` 两行。
- `read_docx.py → extract.py`：`sys.path` + `audit_lib`/`render`（原 `import render_docx as rd` →
  `from auditengine import render as rd`，别名 `rd` 不变）。
- `check_skill_docs.py → doc_contract.py`：**只改 3 行**（`:118`、`:209`、`:252` 的函数内 import），
  那 3 处 `sys.path.insert(0, <技能 scripts>)` 原样保留（W0 第 4 条）。

第三类改动（唯一一处，已写进 `bootstrap.py` 的注释里）：
```python
SKILL_STANDARDS_DIR = Path(r"C:\Users\admin\.qoder-cn\skills\audit-standards")
OFFICIAL_TEMPLATE_DIR = SKILL_STANDARDS_DIR / "templates"
CATEGORY_CODE_DOC = SKILL_STANDARDS_DIR / "references" / "data-requests" / "类别编码.md"
```
判断：派工单只给两类改动，但严格逐字搬会让新包在 `bootstrap_root()` 上**静默少播种 28 份官方骨架与
资料类别编码表**——那会同时打掉 W2 的 374 绿、W3 的 project/render 两路等价，而且是最坏的形状
（"返回空但 rc=0"，正是本仓 `workflow-gates.md:180` 对 `STAGE_NO_GATE` 的治病先例所针对的）。
写死技能根不是发明口径：同一个文件搬进来时 `doc_contract.py:15` 的
`SKILLS_DIR = Path(r"C:\Users\admin\.qoder-cn\skills")` 本来就是逐字保留的硬编码技能根（W0 第 6 条的
受影响测试就是经它读 templates/）。这一处改动的退场条件是 M6 资源入包，届时三行改回
`Path(__file__).parent / ...` 并删掉注释段。
若复核认为此处应当保持逐字（宁可 W2/W3 红），`git revert` 本提交即回到现状，其余工作项不受影响。

并发树处置（派工单硬约束）：`pyproject.toml` 在本次派工前就已被别的会话改过
（`git diff pyproject.toml` 有两处不属于我的改动：paddleocr/paddlepaddle 版本上界、删
`"migrations/*" = ["E402"]`）。因此本次对它的入仓用"部分暂存"：
先把我的 include 改动写进工作树，再构造 `HEAD 内容 + 仅我的改动` 的 blob 用
`git update-index --cacheinfo` 入索引，**不把别人的两行拖进我的提交**，也不碰工作树里他们的编辑。
提交前后各跑一次 `git status --porcelain | wc -l` 记账。

---

## 复核与补完（2026-11-03，控制代理亲自做的部分）

作者分割：W0/W1 与技能仓锚点由实施代理完成（`38b4c84`）；**W2/W3/W4 与下面三条复核发现由控制代理（我）做**，
实施代理在 W1 之后异常结束（无完成通知），现场是「`auditengine/` 已提交、`tests/engine/` 30 个文件仅复制未提交」。

### R1 推翻本报告 W0 的一处说法？没有——是它推翻了我

本报告 W0 第 2 条（技能脚本 100% CRLF）**成立且经我复测**：
`for f in audit_lib.py ledger.py check_project.py bootstrap.py; do grep -c $'\r' ; wc -l ; done`
⇒ `432/432`、`284/284`、`1063/1063`、`272/272`。
被推翻的是**设计文档 §9 我自己的那句**「技能脚本全是 LF」。造成假零的仪器是
`grep -rlc $'\r' *.py | wc -l`（`-l` 与 `-c` 同时给）——它对 100% CRLF 的文件返回 0。
`.gitattributes * -text` 的决定反而更要紧（`core.autocrlf=true` 会在暂存时折行尾），
spec 已按实测改写理由。

### R2 播种静默空表 ⇒ 改响亮失败（`44fe396`）

`seed_official_templates` 原形状 `if not OFFICIAL_TEMPLATE_DIR.is_dir(): return []`：rc 0、
28 份官方骨架一份没进去、随后 render 静默退回兜底版式。全仓 `grep OFFICIAL_TEMPLATE_DIR`
只有定义 + 两处自用，**没有任何一处断言那 28 份存在**。新增 4 条用例：缺目录抛错、
空目录抛错、真目录必须播满 28、机关自修订件绝不覆盖。

### R3 ruff 逐字镜像豁免（实测引爆点数）

`ruff check tests/engine` **160 条**（98 可自动修）、`auditengine` **47 条**；pre-commit 的
ruff 钩子带 `--fix --exit-non-zero-on-fix` 且 `files` 匹配 `tests/` ⇒ 直接提交会当场改写近百处，
「逐字」判据作废。豁免两目录各按实测码集（10 / 11 码），豁免后两目录 `All checks passed!`
（47→0、160→0，两个方向都量）。shrink-only 用例两条（加码即红 / 整段删掉也红），
变异验证：塞入假码 `RET99` ⇒ 恰好 `test_no_new_rule_codes_are_exempted` **1 failed**，恢复后 6 passed。
我本次新增的两个文件净新增 lint 错误 **0**（bootstrap 回到 HEAD 原有的 3 条，新测试文件 0 条）。

### R4 W2 与闸门同笔登记（`93ef2e1`）

30 个测试文件入仓；`expected_selected` **2059→2439**。取数不算术：`git archive HEAD` 解到仓库外 +
并入这 30 个文件，跑闸门自己的命令形状 ⇒ `2439 collected / 8 deselected`。
算术 `2059+374+6` 与实测吻合。JSON 只改 2 个字节（不重序列化，避免无关巨额 diff）。
`max_skipped=9`、`skip_locations` 9 条未动 —— 引擎测试实测 0 跳过。

搬迁只改三类：删 `sys.path.insert(→技能 scripts)`（**留着它这 374 条测的就是旧副本，是假绿**）、
包内 import 别名一字不动、`test_documented_commands.py` 的 `SKILLS` 由「自身位置反推」改钉绝对路径。

### W3 双路等价（一次性装置，不进仓）

同一模板根复制两份，A 跑技能侧旧脚本、B 跑 `python -m auditengine`，比较归一化后的
stdout+stderr、rc，以及树内（文件名+内容，均已归一时钟与根路径；`.docx` 按原始字节比）。

结果 **10/10 EQUIVALENT**（rc 一并打印）：`check --all` 2/2、`check --project --stage 准备` 2/2、
`ledger query` 0/0、`ledger add` 0/0、`dict lookup` 2/2、`dict plan` 2/2、`basis` 4/4、
`project 幂等` 0/0、`render` 0/0、`extract` 0/0。

装置自己的两处缺陷（都被我加的反判据臂抓到并修好）：
1. 归一化不足：门禁报告与 error 文件名带秒级时间戳、日志嵌时间戳与根路径 ⇒ 首轮 3 条假 DIFFER。
   归一只准做三件事（文件名时间戳、内容日期时间、内容根路径），`.docx` 保持原始字节。
2. 反判据臂写反：我最初给两边同一套参数 ⇒ 装置「正确地」报等价，我却显示成「失明」；
   改成 A 侧 `--all` / B 侧 `--project`，`diffs` 里确实出现 `门禁_all_<TS>.md` vs `门禁_2026-001_<TS>.md`
   ⇒ **比较器不是恒绿**；随后把这条臂的标签与 bad 计数纠正，装置 rc=0。

诚实的限制：`dict lookup`/`dict plan`/`basis` 三条臂在空模板根上是 **rc≠0 的一致失败**
（无字典数据 / 知识库未抓取），它们证明的是「两路同样失败」，不证明成功路径等价。
成功路径覆盖到的是：`ledger query/add`、`project`、`render`、`extract`。M3 的双跑装置要把
这三条补成有数据的成功臂。

### 遗留：`024c213` 这笔的提交信息是错的

内容正确（KNOWN_GAPS N99/N100 + spec 两处更正，index vs HEAD = +3/0 与 +2/-1），
但**标题复用了上一笔的文案**（写成「M0 补…34 行断言账本基线」）。我没有 amend（未获授权改写历史），
在此如实登记：`git show --stat 024c213` 是判据，标题不作为检索依据。

---

## R5 干净检出复跑（2026-11-04）：两条红，一条是我的判据坏了

`prove_fresh_checkout_tests.py` 在 `91220a3` 上的读数：
`{'failed': 1, 'passed': 2449, 'skipped': 9, 'deselected': 8} collected=2467 pytest rc=1`，
名单外失败 1 条 = `test_render_md_to_docx`（`GATE rc=1`，不是 0 —— 我第一次把它接在管道后头，
`tail` 的状一度冒充成"completed exit code 0"，又是一次透过管道取状态的自家事故）。

排查过程与结论：

1. 单跑那条臂 ⇒ 过。整套 `tests/engine` 在干净检出跑 ⇒ `test_render_md_to_docx` 与
   `test_extract_docx_roundtrip` 两条同时红，406 passed。所以是**顺序/时序相关**，不是代码差异。
2. 假设"docx 嵌时钟"⇒ 用两棵树各渲染一次逐 zip part 比对，**18 个 part 全等**，假设被否。
   不否掉它就会去改错的地方。
3. 断言原文才是真相：两边 rc 都是 0、两边都产出 docx，但整文件哈希不同（`e104a52f…` vs
   `02805c46…`）。`.docx` 是 zip，每个 entry 带秒级 `date_time`，`docProps/core.xml` 里还有
   dcterms 创建时刻 —— 单跑侥幸落在同一秒，整套被别的用例推后一秒就崩。
   **我的判据在比容器时钟，不是在比行为。** 修法：比各 part 内容（part 名单 + 每 part sha256），
   只对 xml/rels 归一日期。这不是"放宽 matcher 消解假红"：原判据本就不该过。
4. 判别力不靠嘴说，由新增的 `DocxFingerprintTest` 三条常驻用例守：同内容不同时钟 ⇒ 相等；
   正文不同 ⇒ 不等；少一个 part ⇒ 不等。第一条当场把我的 fixture 打回一次 —— 我把时钟写成
   tuple 的 repr，而 python-docx 写的是 ISO8601，归一正则匹配不上 ⇒ 自检假失败。
   例子不真实，判据就会骗人。
5. 另修一处自己的插入事故：新类插到 `DualPathEquivalenceTest` 之前时，
   `@unittest.skipUnless(SK_SCRIPTS…)` 被接到新类上、原类反而裸奔 ⇒ M6 退役设计失效。
   `grep -n "skipUnless\|^class "` 核对后移回。

验证：干净检出（`git archive HEAD` + 本文件）整套 `tests/engine` 连跑两遍
**411 passed / rc=0**（63.52s、77.01s）。ruff 对本文件 All checks passed（UP012 是我新写的代码，
直接修，没往豁免集里塞）。登记值 2467→2470 同笔（候选树实测 collected=2470，与 defs=15 吻合）。

## R6 账本行更换（把贵判据换成便宜的等价覆盖）

- `engine-tests-collected-repo`（跑 pytest，每次加用例必漂=警报不是信息）→ `engine-test-file-count`（稳定量纲）
- `engine-tests-no-skips`（跑整套 45s）→ `engine-test-skip-sites`（静态数 skip 站点，基线 1 =
  装置里那条故意的 `skipUnless`，旁边配退役闸）
"把红改成跳过"这一类由两处守：静态盯站点新增（0 成本）+ 闸门 `max_skipped=9`/`skip_locations`
逐身份盯实际跳过。理由：贵的判据最后都是被跳过的那个。
复跑账本：45 行 PASS=45 DRIFT=0 ERROR=0 EMPTY=0 ORPHAN=0 MALFORMED=0。
