# D1-C 外部锚点：独立对抗复审 R2（2026-10-30）

复审对象是我本人写的三笔提交（`00d7091` merkle、`ba7e38c` checkpoint、`6fc2128` verify）——
按执行纪律，控制者自己写的东西不能由我自己签核。派了一枚独立评审 agent，
题目是七条**证伪问题**（不是"看看写得怎么样"）。

出处标签我按老规矩分三类写：**评审跑的**（reviewer RAN，我没复现）、**我读的**（我这一趟亲自读代码核对过）、
**未定**（要靠一趟实测才能定）。

## 结论摘要

密码学与叶编码的管线站得住（Q1/Q2/Q4 三条 CONFIRMED-OK）。
**站不住的是"带外"这个词在本机制里的实际强度**，以及一条我在判定里写出来的过度主张。

## 我这一趟亲自核对过的三条（最重要）

1. **判定只核到"锚点前沿"，链尾不核 —— 而结论行照样打「相符」并 rc=0。**
   `app/services/anchor_verify.py:152` 取 `max(size)` 当前沿，`:166` 记下
   `unanchored_tail = db_event_count - frontier.size`，`:167-181` 只对**前缀**重算 root。
   `scripts/verify_chain_anchor.py:114` 会把 `未锚尾: N` 打在上一行，但 `:120-122` 在
   `verdict.ok` 为真时打印「结论 : 相符 —— 已锚定的 root/size/counter/revision 与当前库逐条对得上」
   并返回 `EXIT_OK`，机器读的 `payload["ok"]` 也是 True（`:97-105`）。
   ⇒ 一个只重写链尾、同时删掉最新那个检查点的人（**不需要签名私钥**），
   拿到的是一行"相符"。这是过度主张，不是设计权衡。评审那边给的对应实测是 ATTACK-A。
2. **emitter 的自述与 verify 的行为不一致。**
   `anchor_checkpoint.py:380-382` 的注释说 alembic revision"不参与任何核验判定"，
   但 `anchor_verify.py:188-192` **确实**比了它并会加一条 problem。
   ⇒ 契约与实现二者必改其一。我改文档：这条比的是"形状换过没有"，是**弱信号**
   （能写全库的人也能写 `alembic_version`，两边都读不到时是 `"unknown" == "unknown"` 通过），
   不许把它当安全性质读。
3. **"带外"在代码里只等于"不在 `_REPO_ROOT` 下面"。**
   `anchor_checkpoint.py:91-113` 的 `ensure_outside_repo_tree` 只拒仓库内的路径；
   而同文件/`anchor_merkle.py:6-7` 把威胁模型写成"拿到备份的人 / 任何有文件系统权限的人"。
   同主机、同权限的一个兄弟目录能过全部闸。`_forbidden_derived_seeds`（`:151-174`）
   只枚举了几种字节形状，docstring 自己承认"任意加盐派生不在清单里"。
   ⇒ 代码**不可能**在这台机器上强制"密钥与库不同域"。要改的是主张：
   把"防的是只写得到库的人"和"防不了也拿得到锚目录/私钥的人"写在同一处，并让工具
   在锚目录与库同卷时**自己说出来**（现在它什么都不说）。

## 评审那边跑的（我没有复现，等下一趟修的时候用测试把它钉住）

- `tests/test_anchor_verify.py` → **12 passed**（评审基线）。
- ATTACK-A：删前沿 + 改链尾 ⇒ `ok=True tail=2 problems=[]`；同一篡改保留前沿 ⇒
  `ok=False`，报 `root 与已锚定的 size=5 不符`。
- ATTACK-C：整段回滚后按 size=3 重新锚定 ⇒ `ok=True`。
- 空人口是**诚实**的：没有检查点 ⇒ `load_documents` 抛 `AnchorBlockedError` ⇒ `EXIT_BLOCKED(2)`
  （`verify_chain_anchor.py:39-43`），`verify({})` 置 `blocked=True`（`anchor_verify.py:72-75`），
  不是静默绿。

## 评审判定为站得住的（附我的读码核对）

- **Q1 顺序规则只有一处**：发射与核验都走同一个 `_read_db_state`，按 `AuditEvent.seq.asc()`
  （`anchor_checkpoint.py:383-385`），核验 CLI 复用同一函数（`verify_chain_anchor.py:57-59`）；
  `seq` 在 `LEAF_FIELD_ORDER[0]` 里，连续性由 root 蕴含；`ordered_leaf_digests`
  还会拒重复/非升序（`anchor_merkle.py:157-161`）。我读码确认没有第二套排序规则。
- **Q2 叶覆盖满**：`audit_events` 的 12 个列全在 `LEAF_FIELD_ORDER`（`anchor_merkle.py:66-69`），
  含已存的 `hash`；`seq` 就是 rowid 别名，没有隐藏列。
  残留：全库攻击者可以 `ALTER TABLE ADD COLUMN` 加一列不被叶覆盖 —— 超出 12 列契约，
  但不是密码学上被排除的。这条记为**未定**。
- **Q4 核验不需要私钥**：`anchor_verify.py` 不 import 任何 crypto/secret；
  核验 CLI 只 import `load_anchor_public_key` 与 `resolve_anchor_dir`。信任根是公钥文件，
  既不从库里读也不从锚目录里读（`verify_chain_anchor.py:68`）。
- **Q7 签名参数序正确**：`public_key.verify(self.signature, self.body_bytes)`
  （`anchor_checkpoint.py:307`），并被 `test_tampered_body_byte_breaks_the_signature` 钉着。
  一处死三元：`emit_anchor_checkpoint.py:104` 两个分支一模一样。

## 处置（登记 ≠ 放宽；也 ≠ 顺手全改）

| 处置 | 内容 | 落地 |
|---|---|---|
| 修（下一笔，带测试） | 判定里加 `fully_anchored: bool`；`unanchored_tail > 0` 时结论行改成"前缀相符，链尾 N 条未锚定 —— 这段时间本工具看不见"；新增 `--max-unanchored-tail`（默认不设限，越过界限判红 rc=1），把 ATTACK-A 用测试钉住 | ✅ `8608627`（+9 条；`tail_verdict` 落在纯函数层，退出码仍归脚本） |
| 修（文档一行） | `anchor_checkpoint.py:380-382` 那句"不参与任何核验判定"改成实情：参与，但是弱信号，不许当安全性质读 | ✅ `ce943d2` |
| 修（主张收窄） | 把"带外 = 不在仓库里"与"带外 = 攻击者写不到"的区别写进模块 docstring，并在锚目录与库同卷时打印一行提示 | ✅ `ce943d2`（`anchor_verify.custody_note` + `ensure_outside_repo_tree` 的边界说明） |
| 登记为待测 | Q2 的 `ADD COLUMN` 残留、ATTACK-C 的"整段回滚后重新锚定"（需要多次检查点共存 + 第二份拷贝才能判，见下） | ⏳ 未动，仍是待测 |
| 运维侧（用户决定） | 检查点必须有**第二份异地拷贝**（NAS 已有，见备份计划），否则"删掉最新那个文件"这一招永远无法被发现；锚私钥的托管仍在仓外、由人保管 | ⏳ 等用户确认拷贝节律 |

## 补记（同一晚）：两个锚点 CLI 第一次被真跑

它们**过去一条测试都没有**（`git grep -l "verify_chain_anchor|emit_anchor_checkpoint" -- tests` = 0 个文件）。
本趟端到端走了一遍，正好把第 1 条主张过的那关又演了一次：
scratch 库（`alembic upgrade head` 从零造形状，全程 `python -B`，仓内 `data/` 复核无新增）⇒
`emit --gen-key`（密钥落树外，0600）⇒ `emit --db-identity e2e-smoke`（`checkpoint-000000000000.txt`）⇒
`verify` rc=0「链尾已全部锚定」并打印同卷提示；塞两条 `audit_events` ⇒ `verify` 仍 rc=0，
但结论变成「前缀相符…但链尾 2 条尚未锚定」；再加 `--max-unanchored-tail 1` ⇒ **rc=1**。
纯函数单测只证明映射对；这一趟证明脚本没有把 status 又悄悄映射回绿。
