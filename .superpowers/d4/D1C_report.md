# 任务 #24（D1-C）交付报告：外部锚点

工作目录 `D:\工作\audit`；基线 HEAD `085e81c`，起点 HEAD `afa008b`（简报落地提交）。
本文件按工作项增量追加；变异跑法一律 读字节→改→跑→写回→比 md5，不用 git 还原。
`data/audit.db` 全程只读，会话结束核对 md5=`e3bc3f69e50025fdcd4ce927bd4cdc18`。

## 工作项 1：叶与树（`app/services/anchor_merkle.py` + `tests/test_anchor_merkle.py`）

**结论**：交付 RFC-6962 风格纯函数层：叶输入=整行 12 位规范化字节（`_row_hash` 的 11 位契约 +
已存 `hash` 列本身），域分隔前缀（叶 `0x00`、节点 `0x01`、空树 `0x02‖标签`），
分裂点=小于 n 的最大 2 的幂；空树/1 条/奇数条有显式定义，重复 seq 与非升序一律
`AnchorLeafOrderError` 拒绝。时间戳规范化复用 `chain_audit._hash_field`（R2 的 tz 陷阱与
`None`≠`""`（批 1 F2.1）两条性质都传导到锚点编码，各有一条用例）。14 条用例全绿。

**反例（用什么变异把它跑红）**：
- 变异 1（摘掉域分隔）：`leaf_digest_from_body`/`node_digest` 退回裸 `sha256(…)`，
  `test_domain_separation_blocks_second_preimage` 当场红（伪造叶与真实内部节点同值，
  正是"两叶拼接当一叶"的旧攻击形状）。文件 md5：`cf00eea9…`→变异后 `a077fdef7fe955e27ddb92fb61f7837a`
  →写回后核对 `cf00eea983d7d5a6b422e1909b30fe4c` 一致，重跑 14 passed。
- 变异 2（删重复 seq 拒绝）：`if cur_seq == prev_seq` 分支改成 `pass`，
  `test_duplicate_seq_is_rejected` 红（`Failed: DID NOT RAISE`）。md5 `cf00eea9…`→
  `c8ab978919fea98bee98d4d001648afc`→写回后 `cf00eea9…` 一致，重跑 14 passed。

**非我产生的证据**：简报 §0 的"仓里没有任何 Merkle/签名检查点概念"（grep=0 文件）与控制者预跑的
§7 两条基线（7 passed / 10 passed，RC=0）不是我产生的；`cryptography 44.0.3` 的 Ed25519 可用性
由控制者本机实测过。外部调研（transparency-dev 系列、pymerkle GPL-3.0 否决）标注
EXTERNAL-UNVERIFIED，我未复核日期。

**处置**：本工作项不触碰任何既有文件；`verify_chain` 语义未动（简报 §5）。
基线两组在交付末尾统一重跑对比（我这趟 vs 我这趟的基线）。
补记：pre-commit 的 ruff（B905）要求 `zip(..., strict=False)`，这是仓内钩子的合法改写，
改后 `anchor_merkle.py` 的 md5 从 `cf00eea9…` 变为最终入库值 `1b14823bc96d245be9b990d7f3fb5daf`
（14 passed 重跑确认）；上面两次变异的基线是改写前的 `cf00eea9…`，还原核对一致。

## 工作项 2 收尾（控制者接手，commit `ba7e38c`）

- **结论**：检查点 = `size` + `root` + `audit_seq_counter` + alembic revision + 生成时间 + 库标识，Ed25519 签名，一文件一检查点、文件名按 size 单调；私钥只从 `AUDIT_ANCHOR_KEY_FILE` 读，缺失 = BLOCKED。
- **反例（最硬的一条，不是产品反例，是过程反例）**：接手时 `anchor_checkpoint.py:159` 是
  `master = None  # MUTATION-DISABLE-DERIVED-GUARD` —— 实现者在演示"这条守卫能红"的变异跑到一半时被当日额度打断，
  变异留在了源码里。于是"禁止用本仓派生链密钥签锚点"这条纪律**代码在、docstring 在、21 条用例在，实际一条不守**。
  读数：接手 `34 passed / 1 failed`（`test_derived_chain_key_shapes_are_all_rejected` ⇒ `DID NOT RAISE`）→ 恢复后 `35 passed`。
- **非我产生的证据**：红的那条用例是**实现者自己写的**，它抓住了作者的守卫是空的 —— 这是本仓"判据必须能红"第一次
  在**控制者接手环节**救回一条死守卫（不是我设计的，是它已经在那里且真的红了）。
- **处置**：恢复 `_chain_master_secret()`；`anchor_merkle` 的 Mapping 分支判定为正当特性保留；4 文件单提交。

## 工作项 3+4（控制者本人写，commit `6fc2128`）

- **结论**：核验判定做成纯函数（`app/services/anchor_verify.py`），IO 在 `scripts/verify_chain_anchor.py` /
  `scripts/emit_anchor_checkpoint.py`；退出码三态 `0 相符 / 1 红 / 2 BLOCKED`。root 只来自签名文件，
  永不由被验的库提供期望值。
- **反例四条（都有用例，`tests/test_anchor_verify.py` 12 passed / 0.96s）**：
  ①改内容**并改 hash 列**（链内自洽形状）⇒ `root 与已锚定的 size=3 不符`；②删链尾 ⇒ `链尾被截掉了 1 条`；
  ③同 size 两个 root ⇒ 分叉红、文件名与体内 size 不符 ⇒ 改名重放红、`seq_counter` 回拨红、revision 不符红；
  ④零检查点 ⇒ BLOCKED（`blocked=True` 且不是绿）、错公钥 ⇒ 签名红、坏文件 ⇒ 不静默跳过。
  两条绿对照同批存在（未篡改相符 / 未锚尾只报告）——只有红的判据是恒红装饰品。
- **非我产生的证据**：变异 M1（root 比较自证自）与 M2（摘掉零检查点 BLOCKED）**各打红一条**，
  跑完文件 md5 逐字节回到 `394c6d0b…`；端到端对 `data/audit.db` 的**副本**跑，实得 `0/0/1/1` 与期望逐位相符，
  原件 md5 跑后仍是 `e3bc3f69e50025fdcd4ce927bd4cdc18`。
- **量出来的真实缺口（登记，不粉饰）**：`data/audit.db` 里 `audit_events` **0 行**（副本上 `SELECT COUNT(*)` 实测；
  22 MB 都在别的表）。⇒ 链与锚点在**真实历史数据上没有任何可验对象**，今天所有绿都建立在测试自造的库上。
  这一条要进 KNOWN_GAPS，性质与"9 条 PG 跳过"同类：不是坏了，是没被验过。
- **我自己在这两件事里的三处错**（写下来因为同类在复发）：`load_anchor_private_key(args.key_file)` 传空串顶掉环境变量；
  `size_from_filename(n) or -1` 把合法的 size=0 显示成 -1；`cmd | tail; echo $?` 第三次读到 `tail` 的 0 冒充被检程序的 rc。
