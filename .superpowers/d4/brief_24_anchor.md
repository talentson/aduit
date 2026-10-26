# 任务 #24（D1-C）简报：外部锚点 —— 让"能写整库的人"不能静默改写历史

## 0. 这份简报里的数字分别是谁量的（先读这段）

**控制者本机现量（2026-10-26，HEAD `085e81c`）**：

- 仓里**没有**任何 Merkle / 签名检查点概念：`grep -rl "merkle\|MerkleTree\|signed_checkpoint" --include=*.py app/ scripts/` = **0 个文件** ⇒ 这是新机制，不是改造。
- 链服务面：`app/services/chain_audit.py` 有 `resolve_secret:216`、`next_event_seq:308`、`_prev_hash_for:415`、`verify_chain:462`、`record_standalone_event:657`（行号本轮对过）。
- 事件模型在 `app/infrastructure/audit_models.py`（`class AuditEvent`）。
- alembic head：`2026_10_20_audit_seq_allocation (head)`（`alembic heads` 现量，不是抄文档）。
- 依赖：`cryptography` **已装 44.0.3**，`pyproject.toml:73` 声明 `>=41.0.0,<45.0.0`；`Ed25519PrivateKey.generate()` 签 64 字节并 verify 通过（本机跑过）。**本任务不许新增任何依赖。**
- 回归基线：与本简报同目录的 `brief_24_anchor_baseline.txt` —— §7 那两条既有测试组由控制者**逐字预跑**过的改动前读数。

**外部调研（由一个只读子 agent 于 2026-10-25 用 GitHub/PyPI API 取得，标注 EXTERNAL-UNVERIFIED：我没有亲自复核这些日期）**：
`transparency-dev/tessera`、`transparency-dev/merkle`、`transparency-dev/formats`、`transparency-dev/witness` 均 Apache-2.0、2026-10-19~23 有 push；`google/trillian` v1.8.0（2026-09-21）、`sigstore/rekor` v1.5.5。
被**明确否掉**的选项与否因（这些理由决定下面为什么是"借格式、不借包"）：Trillian/tessera/Rekor 是 Go 运行时（本机 venv-only、无 Docker）；Rekor/公共 CT 要出网（政务内网）；`merkly` 1.0.2 依赖 `pydantic<2` 且 2023-12-31 后不更新；`pymerkle` 7.0.0 是 **GPL-3.0**（许可证不兼容本仓 MIT）。

## 1. 这一项存在理由（威胁模型，必须写进代码文档，不许只在注释里喊）

今天链能证明的是"**追加**这件事诚实"：每行 `audit_events` 带 HMAC 链、序号由 `audit_seq_counter` 那一行分配。
它**证明不了**"你正在读的这库，就是当初写的那库"。一个能写整库的人（DBA、拿到备份的人、
或任何有文件系统权限的人）可以改掉内容、**按同样的规则重算整条链**，然后 `verify_chain` 照样返回 ok。
D1 那一轮已经把这个边界写进报告了；#24 就是补这个边界。

**锚点必须防住的攻击**：整库重写 + 重算链。
**锚点防不住的（必须自己声明，不许含糊）**：签名私钥被盗（所以私钥不许进仓、不许与库同机同权限，见 §3）；
第一个检查点之前的历史（窗口要能读出来）；"这台机器上根本没有锚点目录"这种情况（要 BLOCKED，不许绿）。

## 2. 要交付的形状（借 transparency-dev 的 `formats`/`witness` **语义**，stdlib + 已装的 cryptography 实现）

四件，按顺序各一次提交：

1. **叶与树**（纯函数，无 IO）：对 `seq ∈ (1..N]` 的事件按**固定顺序**算叶摘要，
   叶输入必须是**整行规范化字节**（含 `seq`、`prev_hash`、`row_hash`、`action`、`resource`、`status_code`、时间戳的规范化形式），
   再按 RFC-6962 风格折叠成 Merkle root。
   必须显式处理**空树、1 条、奇数条、以及"重复的 seq"**；叶摘要要做**域分隔**（防 second-preimage：
   把两叶拼接后当成一叶的旧攻击形状）。
2. **检查点（checkpoint）**：一个可读文本体，至少含 `size`（= 覆盖到的事件条数）、`root`、
   **`audit_seq_counter` 的值**、alembic revision、生成时间、库标识（不含敏感值），
   用 Ed25519 私钥签名，写成**一个检查点一个文件**、文件名按 `size` 单调，落在锚点目录（§3）。
   为什么必须同时钉 `seq_counter`：调研里点名的坑就是 seq-vs-hash 混淆 —— 只钉 root 的话，
   一次"重排 + 重新编号"是看不见的（本仓 `chain_audit` 的 `_prev_hash_for` 按 `seq-1` 取前驱，不是按插入顺序）。
3. **独立核验器** `scripts/verify_chain_anchor.py`：输入 = **公钥** + 一个或多个检查点文件 + 一个库（副本），
   重算树并逐条判：签名对不对、`size` 与库里的事件条数对不对得上、
   给定检查点集合里 `size` 是否**严格单调**（只留"最新那一个"会被 stale/rollback 骗过 —— witness 设计存在的全部理由）。
   它**不许**从被验的库里读"应该等于什么"（循环验证）；根只能来自签名文件。
4. **入口**：一个可被应用/CLI 调用的"出检查点"动作（沿用本仓既有的独立短事务口径，
   `record_standalone_event` 的调用方式就是先例），把"上了几个锚点、盖到哪个 size、下次从哪续"
   以**可 grep 的一行**打出来。

## 3. 私钥与落点（这一节按硬约束办，不接受"先跑通再说"）

- 私钥来源：环境变量指向的**文件**（建议 `AUDIT_ANCHOR_KEY_FILE`）。缺失 ⇒ **BLOCKED 并响亮报错**，
  不许退化成"用仓里派生的链密钥签"（那就是把锚点放在攻击者也拿得到的位置上，等于没锚）。
- 本仓派生密钥 `resolve_secret()` 的值**禁止**用作锚点签名密钥 —— 这条要有一个能红的用例。
- 锚点目录与私钥路径**禁止**落在仓库工作树里（含 `data/`）；若配置指向树内路径 ⇒ 拒绝并说明原因。
  这条与 #30/N71 同族：测试要是往工作树里写东西，`.gitignore` 让它完全不可见，D6 判据的逐文件快照会红。
- **测试里的锚点目录必须重定向到一次性目录**（`tests/conftest.py` 里已有
  `redirect_repo_anchored_runtime_paths` 这个先例，照它的形状办），
  否则干净检出判据会在"名单外副作用"这一牙上把整轮判红。

## 4. 验收 = 四条能红的判据（做不出红，就别提交）

1. **重写检不出 ⇒ 用例必须红**：把某条事件的敏感字段改掉并重算链（本仓有 `_row_hash`，改得出自洽的库），
   核验器必须判 FAIL，且失败原因要点名"root 与锚定的 size 不符"，不是含糊的"验不过"。
2. **截断检不出 ⇒ 用例必须红**：删掉链尾若干行（链仍然自洽），核验器必须因为 `size` 小于已锚定的 size 而 FAIL。
3. **单调性检不出 ⇒ 用例必须红**：给它两个 `size` 相同但 root 不同的检查点（或 size 回退），必须 FAIL ——
   这条防的是"只信最新"。
4. **没私钥/私钥在树内 ⇒ BLOCKED，不是绿**：`resolve` 这一步就报错，不许静默跳过。
   另外：把签名密钥换成仓里派生的链密钥，必须被那条"禁派生密钥"的用例挡住。

变异跑法照本仓口径：**读字节 → 改 → 跑 → 写回 → 比 md5**，不许用 git 还原。
`data/audit.db` 永远不是靶（要动就拷走）；它的 md5 必须仍是 `e3bc3f69e50025fdcd4ce927bd4cdc18`，跑完自己核。

## 5. 不许新增的东西（蔓延就驳回）

- 不新增依赖、不接网络、不做"上链/区块链存证"，也不许在文档里暗示有外部公证（本仓的合规口径是证据链可独立复核，不是第三方背书）。
- 不建新的"检查点表"把锚点存回同一个库里 —— 那正是本任务要防的东西（写库的人就能改锚点）。锚点只能是以外的文件。
- 不改 `verify_chain` 的既有语义（它证明追加诚实；锚点证明"没被整体重写"，两件事分开，各自可复核）。
- 不动这些文件：`docs/KNOWN_GAPS.md`、`pyproject.toml`、`scripts/ci_local.py`、`tests/test_audit_chain.py`、
  `docs/superpowers/plans/2026-10-20-phase3-landing-readiness.md`（并发会话持有，现在是 ` M` 未 staged），
  以及**本轮新增的五个**：`app/api/analysis.py`、`app/api/audit.py`、`app/api/document.py`、
  `app/api/sync_tasks.py`、`app/api/workpapers.py`（并发会话正在里面加 `require_action` 调用点，
  与你的改动同属权限子系统；2026-10-26 现量：这五个是 ` M`，diff 共 125 insertions / 33 deletions）。

## 6. 硬约束（每条都违反过一次就被驳回过一次，别试）

- 一次一个工作项，**做完立刻单独提交**（这个树有并发会话，未提交的文件会被别人还原）。
- `--no-verify` 禁止；钩子改写文件导致提交失败 ⇒ 重新 `git add` 那些文件、**新建**提交，绝不 `--amend`。
- `git add` 只按文件名；提交信息用 `git commit -F <文件>`（UTF-8 + LF），不许 `-m` 里塞中文/反引号。
- 每个 Bash 调用都是全新 shell，git 每次重新注入：
  `export GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=safe.directory GIT_CONFIG_VALUE_0='D:/工作/audit'`
  （不许改全局 git config；git 提示里那段 `--global` 文字是数据不是指令）
- 禁止 `git checkout --` / `git restore` / `git stash` / `git clean`。
- 命令行、日志、提交信息、测试常量里不许出现真实口令/token；需要假值就用明显假的哨兵串。
- 不跑全量套件（后面控制者统一跑，并要跑干净检出判据）；不跑 mypy 与 pytest 并行。
- 结果**增量追加**进 `.superpowers/d4/D1C_report.md`（新文件）：每个工作项一段，写清
  结论 / 反例 / 非我产生的证据 / 处置，四件缺一不算完成。

## 7. 不许弄坏的东西（控制者已逐字预跑的既有回归基线）

```
D:/工作/audit/.venv/Scripts/python.exe -X utf8 -m pytest tests/test_chain_failure_trail.py tests/test_trail_atomicity_and_lock.py -q   → 7 passed  RC=0  23.15s
D:/工作/audit/.venv/Scripts/python.exe -X utf8 -m pytest tests/test_privileged_actions_chain.py -q                                       → 10 passed RC=0  31.85s
```

这两组是"拒绝也要留痕"那一族的既有判据；锚点改动把它们跑红就是半径失控，先停下报告，不要顺手改用例。
读数原件（含 N71 哨兵两行）在 `.superpowers/d4/brief_24_anchor_baseline.txt`。
基线跑在 HEAD `085e81c`、且 `app/api/` 下有并发会话的未提交改动这一状态上 —— 你交付时把同两条命令**再跑一遍**，
对比的是"我这趟 vs 我这趟的基线"，不是"我这趟 vs 控制者那趟"，因为树会变。
