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
