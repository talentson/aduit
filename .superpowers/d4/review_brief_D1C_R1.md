# D1-C 任务评审的全球约束块（控制者从简报逐字摘出，供评审员当注意力透镜用）

评审员：这些是本任务**绑定的**要求，逐字来自 `.superpowers/d4/brief_24_anchor.md`。
判断按这些条，不按你自己对"好设计"的印象；报告里每条 finding 都要指到 file:line。

## A. 威胁模型（这一节决定"什么算没做到"）

- 锚点必须防住的是：**能写整库并重算链的人静默改写历史**。
- 锚点防不住的必须**自己声明**，不许含糊：私钥被盗；第一个检查点之前的历史窗口；
  "锚点目录不存在"这种情况必须是 **BLOCKED 而不是绿**。

## B. 形状（简报 §2 四件，缺一就是 Missing）

1. 叶/树纯函数：叶输入是**整行规范化字节**（含 `seq`、`prev_hash`、`row_hash`、`action`、
   `resource`、`status_code`、时间戳规范化形式），RFC-6962 风格折叠；必须显式处理
   空树 / 1 条 / 奇数条 / **重复 seq**；叶摘要必须**域分隔**（second-preimage）。
2. 检查点体至少含：`size`、`root`、**`audit_seq_counter` 的值**、alembic revision、生成时间、库标识；
   Ed25519 签名；**一个检查点一个文件**，文件名按 `size` 单调。
3. 核验器 `scripts/verify_chain_anchor.py`：只吃**公钥 + 检查点文件 + 一个库**；
   判签名、判 `size` 与库内事件条数、判给定检查点集合 `size` **严格单调**；
   **不许**从被验的库里读"应该等于什么"（循环验证）。
4. 出检查点的入口要打出**可 grep 的一行**（盖到哪个 size、下次从哪续）。

## C. 私钥与落点（违反任一条 = Critical）

- 私钥来自环境变量指向的文件；缺失 ⇒ **BLOCKED 并响亮报错**。
- `resolve_secret()` 的派生值**禁止**用作锚点签名密钥，且这条要有**能红的用例**。
- 锚点目录与私钥路径**禁止落在仓库工作树内**（含 `data/`）；配置指向树内 ⇒ 拒绝并说明原因。
- 测试里的锚点目录必须**重定向到一次性目录**（先例：`tests/conftest.py` 的
  `redirect_repo_anchored_runtime_paths`），否则干净检出判据会在"名单外副作用"上判红。

## D. 四条验收（每条都要看到"什么变异把它跑红"，否则是装饰品）

1. 改掉某事件字段并**重算链**（自洽库）⇒ 核验器 FAIL，且原因点名"root 与锚定的 size 不符"。
2. 删掉链尾若干行（链仍自洽）⇒ 因 `size` 小于已锚定值而 FAIL。
3. 两个 `size` 相同 root 不同（或 size 回退）⇒ FAIL（防"只信最新"）。
4. 无私钥 / 私钥在树内 ⇒ BLOCKED 而不是绿；把签名密钥换成派生链密钥 ⇒ 被那条禁用用例挡住。

## E. 不许有的东西（出现即 Extra）

- 新依赖（`cryptography` 44.0.3 已装、Ed25519 本机实测可用；Merkle 用 stdlib `hashlib`）。
- 网络调用；"上链/区块链存证"；文档暗示有第三方公证。
- **新的检查点表把锚点存回同一个库**（写库的人就能改锚点，正是要防的事）——锚点只能在库外文件。
- 改动 `verify_chain` 的既有语义（链证明"追加诚实"，锚点证明"没被整体重写"，两件事分开）。
- 碰这些文件：`docs/KNOWN_GAPS.md`、`pyproject.toml`、`scripts/ci_local.py`、`tests/test_audit_chain.py`、
  `docs/superpowers/plans/2026-10-20-phase3-landing-readiness.md`，
  以及并发会话在改的 `app/api/analysis.py`、`app/api/audit.py`、`app/api/document.py`、
  `app/api/sync_tasks.py`、`app/api/workpapers.py`。

## F. 控制者要额外让评审打的三刀（我自己在简报里没写死的）

1. **seq 集合 vs 条数**：检查点若只钉 `size`（条数），一次"插入/删除造成 seq 集合变化但条数不变"
   （PG 上 `SERIAL` 不回收号，缺口是真实存在的）能不能照样复现出锚定的 root？
   要求给出判别用例；若覆盖范围实际由 `seq` **区间**决定，代码与文档必须一致地这么说。
2. **叶顺序的真来源**：树是按 `seq` 排序算的还是按查询返回顺序算的？若某处依赖默认顺序，
   一次 `ORDER BY` 改动就会让同一份库产生不同的 root —— 要求指出排序发生在哪一行。
3. **alembic revision 入体的意义**：若 revision 只是被签进体里却没有任何判据读它，
   那它就是装饰；要求要么有判据（迁移漂移 ⇒ 拒绝核验），要么删掉并说明。
