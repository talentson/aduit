# 派发稿：D6 这一段（2026-10-25 03:30–06:00）的独立复审

角色：你是**复审者**，不是实现者。不写代码、不提交、不改任何被审文件。
你的产出只有一份报告文件（路径见最后一节），以及**你自己的读数**。

## 被审的是什么（只看这一段，别把整条分支重新评一遍）

工作目录 `D:/工作/audit`（git 需要 `-c safe.directory='D:/工作/audit'`，或
`export GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=safe.directory GIT_CONFIG_VALUE_0='D:/工作/audit'`；
**绝不要改全局 git 配置**，也**绝不要用 `--no-verify`**）。

四个提交 + 一处未提交：

| 提交 | 内容 |
|---|---|
| `e7d705b` | N71 造库陷阱（会话级：干净检出里谁把 `data/audit.db` 造出来谁当场红）+ 8 条常驻用例 |
| `944a4a4` | 归因（`tests/test_api.py::TestAuthAPI::test_login_missing_fields`）+ 在任何 `app.*` import 之前把进程级 `DATABASE_URL` `setdefault` 到一次性目录 |
| `1fe4975` | 判据真跑第一趟：4 条名单外红，其中 1 条是仪器自己红在机器前提上；HUSH 三条改成可见跳过 + 名单加 `max_skipped` 上限 |
| `4df1116` | （D5 那半，本轮**不在你的范围**）|
| 未提交 | `app/services/report_gate.py::assert_reportable_traced`（门禁 409 留痕）+ 四个调用点 + `tests/test_privileged_actions_chain.py` 两条新用例 |

主张（thesis，请把它当**待驳的命题**而不是背景）：
**"同一份提交现在在一棵干净检出里跑绿，而且这件事是一条我动不了的常驻判据读出来的；
开发库 `data/audit.db` 从此不可能被测试会话碰到。"**

## 你的任务：逐条试图把它证伪（每条都要给出你跑的命令和原样输出）

Q1 **陷阱真的在"唯一需要它的那棵树"上响过吗？** 你自己造一棵 detached worktree
（`git worktree add --detach <仓库外路径> HEAD`），在里面放一条**故意**写 `data/audit.db` 的
临时用例（跑完自己删掉，不许留在任何一棵树里），看它是否点名那条用例。
- 如果它**不响**：具体是哪一步没成立（没武装？路径不对？钩子顺序？）
- 特别注意：`pytest_runtest_teardown` 抓完之后会**删掉残渣**以便抓第二个 ——
  这个删除动作有没有可能删掉一个**不是**本趟造的库？构造一个能让它误删的场景，
  构造不出来就说构造不出来，并说清你的推理。

Q2 **`setdefault` 这条治本，是不是把某种真实的破坏藏起来了？** 逐个回答：
(a) CI 的 `unit-tests` job 显式导出 PG 的 `DATABASE_URL` —— 我的 setdefault 不覆盖它，
于是那批用例连的是 PG。有没有**哪条用例**今天靠"连的是 `.env` 里那个 sqlite 开发库"才绿，
钉住之后它变绿得**更假**了（例如它其实什么都没测）？给出文件:行号。
(b) `tests/conftest.py` 的会话哨兵现在在这棵工作树里永远是 CLEAN ——
一个"永远不会红的探测器"算不算防线？如果你认为不算，你的替代方案是什么？
(c) `DEFAULT_ADMIN_PASSWORD` / `data/.secret_key` 这类**仍然长在仓库目录**里的副作用，
有没有因为只钉了 `DATABASE_URL` 而继续写进检出目录？量给我看（跑一趟，然后 `git status`
+ `ls data/`）。

Q3 **`max_skipped: 16` 是我自己钉的数。** 重新用**你自己的**方法数一遍那 16 条
（不要复用我的正则：`grep -c '^SKIPPED'` 会被 `SKIPPED [N]` 的分组方式骗）。
如果我数错了，正确值是多少、我错在哪一步。
再判一句：**把三条红改成跳过**这件事，在"审计系统"这个产品语境里是不是放弃主张？
（注意仓库自己的口径：`tests/test_migration_idempotent_replay.py:85-86` 早就这么跳。）

Q4 **判据的牙。** 逐条构造**能让 `scripts/prove_fresh_checkout_tests.py` 红**的输入，
并且不许改脚本本身：名单内一条红转绿、跳过涨过上限、陷阱没武装、`known_reds` 缺 reason、
JSON 故意写坏、那棵树不干净。哪些真的红、哪些其实静默通过？
（这一条是核心：**一条从没红过的判据不是判据**。我已经在 05:01 那趟见过它红，
但那 4 条红都是我自己的东西 —— 请找一个**我没预料到**的红法。）

Q5 **我是不是在"跑过"这件事上撒了谎？** 报告与提交信息里每一句"实测/已跑"，
去对应的 `.superpowers/evidence/` 文件里找原样输出。找不到就读不到，逐条列出：
措辞与证据**不匹配**的句子（包括数字对不上、口径混了 `-m "not slow"` 与全量、
引用了不存在的行号）。我特别怀疑的两处，请你**独立复核**而不是接受我的说法：
- `1820 passed`（`944a4a4`）与 `1821 passed`（`1fe4975`）的"+1/+10"算术闭合是否真闭合；
- "开发库连打开都没打开"（我只给了 mtime 不变）—— mtime 不变能不能等于"没被打开过"？
  如果不能，需要什么证据才算，本机拿得到吗？

Q6 **有没有第三种解释我没考虑？** 比如：干净树 0 failed 会不会**部分**是因为
`data/audit.db` 缺失让某些用例提前 skip/提前返回，而不是因为钉库治好了它们？
（两边总数我算的是 1830 对 1830；请自己重算一遍分母。）

## 你不能做的事（本机硬约束，违反会毁掉并发会话的工作）

- 不改 `docs/KNOWN_GAPS.md`、`pyproject.toml`、`scripts/ci_local.py`、`tests/test_audit_chain.py`、
  `docs/superpowers/plans/2026-10-20-phase3-landing-readiness.md`（这五件此刻有并发会话的未提交改动，R-H9）。
- 不动 `D:/工作/audit/data/audit.db`（md5 钉在 `e3bc3f69…`，**任何**写入都会让别人的会话红）；
  要造库就在**你自己**的 worktree 或临时目录里造。
- 不 `git checkout --` / `git restore` / `git stash` / `git clean`（工作树里有别人的未提交改动）。
- 不提交、不 push、不装软件、不起 PostgreSQL、不杀任何进程（机器上有 6 个 10/19 起的 uvicorn，按约定不动）。
- 凭据一律不许出现在命令行之外/日志/你的报告里（报告只引用**文件:行号/键的形状**，
  不贴值）。你的报告入库前我会先扫一遍再落盘。

## 可以跑的仪器（这些是你的，随便复跑）

```
bash /c/Users/admin/.qoder-cn/skills/local-windows-exec/scripts/gitd.sh 'D:/工作/audit' -- <git args>
bash /c/Users/admin/.qoder-cn/skills/local-windows-exec/scripts/capture.sh -n 0 -o <文件> -- <命令>
D:/工作/audit/.venv/Scripts/python.exe -X utf8 -m pytest <目标> -q
D:/工作/audit/.venv/Scripts/python.exe -X utf8 scripts/prove_fresh_checkout_tests.py --out <文件>
```

**时机约束**：主控此刻可能正有一趟全量在跑。在你启动任何 pytest 之前，先
`powershell -NoProfile -Command "Get-Process python* | Format-Table Id,StartTime -AutoSize"`，
若今天的 python 进程数 > 6（那六个 10/19 的是基线），等 60 秒再看，连三次都忙就把
"没跑成"如实写进报告，**不要**在抢 CPU 的时候读计时类用例的结果。

## 产出

写到一个新文件：`D:/工作/audit/.superpowers/d6/verify/D6_review_R1.md`（目录不存在就建）。
结构固定：
1. **结论**（逐条对 Q1–Q6：证伪了什么 / 没证伪什么 / 没跑成什么）；
2. **反例**（能复跑的命令 + 原样输出片段；没有反例就写"未找到"并给出搜索范围）；
3. **非我产生的证据**（哪些读数只有你这一趟能给出）；
4. **处置建议**（每条给：改哪里、代价、以及"这条如果不动会留下什么形状的假绿"）；
5. **你拒绝接受的说法**（我哪句话措辞超出了证据 —— 这一节对我最有用，请写实）。

预算：你的工具调用**不超过 50 次**。到数就停笔，把没做完的列在最后一节，
不要为了做完而降低判断标准。
