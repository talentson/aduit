# R0｜工作树归因表（重构批次 0 的交付物）

生成：2026-10-26 16:5x，HEAD `ba7e38c`。方法：`git status --porcelain` + 逐文件 `git diff` +
每组一条定向验证跑。**没有用任何 git 还原**（本仓硬约束），需要"暂时不看某组"时一律只读 diff。

| 组 | 涉及文件 | 作者归属 | 判据读数 | 处置 |
|---|---|---|---|---|
| **A｜D1-C 外部锚点** | `app/services/anchor_merkle.py`(M) · `app/services/anchor_checkpoint.py`(新) · `tests/test_anchor_checkpoint.py`(新) · `tests/conftest.py`(M) | 实现子 agent 写，**当日额度打断**（110min / 80 次工具调用）；控制者接手归因 | 接手时 **34 passed / 1 failed**（`test_derived_chain_key_shapes_are_all_rejected` ⇒ `DID NOT RAISE`）；恢复守卫后 **35 passed / rc=0**；回归 4 文件 **34 passed / rc=0** | **已入仓 `ba7e38c`**（786 insertions），含守卫抢救与 ruff 导入整理 |
| **B｜权限矩阵接线** | `app/api/{analysis,audit,document,sync_tasks,workpapers}.py` · `app/services/path_guards.py`(新) · `tests/test_path_guards.py`(新) | **并发会话**（`audit.py` 的 hunk 把 `Depends(get_current_user)` 换成 `Depends(require_action(Resource.SYSTEM, Action.EXECUTE))`） | 现量 `require_action(` 调用点：HEAD **28** / 工作树 **38**（+10，文件 10→13） | **不动、不 stage**。这是 #26-1 被按住的原因（同一条调用链两个作者） |
| **C｜OCR 与依赖** | `app/services/ocr/paddle_ocr.py` · `docs/OCR_BACKENDS.md` · `requirements.txt` | 并发会话 | 未验证（不是我的改动，不替它跑判据） | **不动**。批次 3（依赖单一来源）必须等它落定 |
| **D｜并发会话的疑似手工备份 / "plus" 变体** | `app/services/_backup_20261027_122901.py`(新) · `app/services/bid_collusion_plus.py`(新) | 并发会话 | 文件名时间戳是 **2026-10-27 12:29:01**，比当前时钟（10-26 16:5x）**超前约 20 小时** —— 我没有解释它，只记录 | **不删**（我没有删除别人文件的授权）；已列为重构待裁决项：`bid_collusion_plus.py` 挨着 2,045 行的 `bid_collusion.py`，正是"分层重构"最该防的复制式生长 |
| **E｜R-H9 冻结五件** | `docs/KNOWN_GAPS.md` · `pyproject.toml` · `scripts/ci_local.py` · `tests/test_audit_chain.py` · `plans/2026-10-20-phase3-landing-readiness.md` | 并发会话（全程 ` M` 未 staged，已逐次提交后复查） | 每次我的提交之后复查：仍是 ` M`，未被夹带 | 不碰 |
| **F｜控制者记录** | `.superpowers/d4/review_brief_D1C_R1.md` · `.superpowers/d6/known_gaps_pending_rows.md` · `.superpowers/t7/*` | 我 | n/a | 随下一次记录提交 |

## 这一组里最该被记住的一条（不是进度，是教训）

A 组的守卫在接手时是**空的**：`app/services/anchor_checkpoint.py:159` 写着
`master = None  # MUTATION-DISABLE-DERIVED-GUARD` —— 实现者是在**演示"这条守卫能红"的变异跑到一半**
时被额度打断的，变异留在了文件里。后果是 `_forbidden_derived_seeds()` 恒返回 `{}`：
代码在、docstring 在、21 条用例在，而"禁止用本仓派生链密钥签锚点"这条纪律**一条都不守**。

- 如果按"交回什么就提交什么"，这个死守卫会进仓；而且它会被读成"实现者还没写完"，
  而不是"守卫是空的" —— 后者才是需要人处理的形状。
- **接手别人（尤其是被打断的 agent）的在途代码时，先跑它自己的用例，再 grep 变异标记。**
  红的那一条恰好是安全判据，不是运气：`test_derived_chain_key_shapes_are_all_rejected`
  就是为这个形状写的，它真的把这个守卫的缺失抓出来了。
- 附带收益：这次接手自带一组真实的"改前红 / 改后绿"对照（`1 failed DID NOT RAISE` → `35 passed`），
  所以"这条守卫能红"不必再演示第二次。

## 我自己在这个批次里犯的两处（照实记）

1. 把 `grep -c` 放进 `&&` 链尾之后，用它当"暂存面干净"的闸门 —— 计数为 0 时 `grep -c` 退出码是 1，
   于是链断在**验证之后、提交之前**，读起来像"提交失败了"。今天同一形状犯了两次（本仓台账纪律里
   早就写了"`&&` 能伪造 rc"）。改成：主命令无条件跑，判断在内部做。
2. 提交信息里那句"与既有基线 7 + 10 + 17 一致"要按实情拆开看：**10 与 17 是本次输出里数出来的**
   （tail 显示 `test_privileged_actions_chain.py` 10 个点、`test_dev_db_sentinel.py` 17 个点），
   而 **7 是昨天的基线**（今天那两个文件的点在滚动输出里被截掉了）。
   闭合成立（7+10+17=34 与汇总行相符），但它是**部分观测 + 部分旧读数**，不是四条都现测。
   写"与基线一致"的时候，必须说清哪几个数是这一趟亲眼看到的 —— 否则旧读数会冒充本次验证。
