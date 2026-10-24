# D6 独立复审 R1（复审者：另一会话，2026-10-25 06:2x–06:5x）

复审起点：`HEAD = df4f755020967b6b0706a9c60bc2324f9fabc3f1`（**不是**被测读数所在的那一棵）。
派发稿的范围表已过期：它写"未提交 `app/services/report_gate.py::assert_reportable_traced` + 两个新用例"，
而那半已经在 `df4f755` 落库；`bc6c6ac` 也在 `1fe4975` 之后。我全部读数都取自 `df4f755` 的检出，
除特别说明外**不等于** `1fe4975`/`bc6c6ac` 的那两趟。

开发库全程未动（收尾复核）：`data/audit.db` = `e3bc3f69e50025fdcd4ce927bd4cdc18`，size 22040576，
mtime 2026-10-23 10:29:46.432240400 —— 与我开工时同值。我没有 commit、没有 push、没有改那五件冻结文件、
没有 checkout/restore/stash/clean。我的临时 worktree（`D:/工作/d6r1_review_wt`）与两条临时用例已全部删除，
`git worktree list` 里已无我的条目。

工具调用计数：41/50（未触顶）。

---

## 1. 结论（逐条对 Q1–Q6）

### Q1 陷阱在"唯一需要它的那棵树"上响过吗 —— **响过，我复现了；但三句话被证伪**

我自己建 `git worktree add --detach D:/工作/d6r1_review_wt HEAD`，放一条故意写 `data/audit.db` 的临时用例
（跑完删除，见 §2 反例 A）。结果：**当场点名那条用例**，两个造库者各自现形，残渣被删掉。
这一半我没能证伪，主张成立。

但同一次运行里我量到三件派发稿没写的事：

1. **`raise` 打在 `pytest_runtest_teardown` 上会打断 pytest 的 setupstate**：紧跟造库者之后的那条**无辜用例**
   在 setup 阶段红（`AssertionError: previous item was not torn down properly`，`_pytest/runner.py:505`）。
   我那趟 3 条用例造 2 次库 ⇒ 报出 `2 passed, 3 errors`。E6 那趟（外部插件每条 teardown 造库）
   ⇒ 陷阱点名 7 条**全部无辜**的用例，判据同时报 `13 条名单外的失败/错误`。
   "点名是谁"因此是**近似**：它点的是"文件在本次 teardown 之前已经存在"的那条用例，不是造它的那条。
2. **删除动作确实会删掉不是本趟造的库**（派发稿问我构造不构造得出来 —— **构造得出来**，见 §2 反例 C）：
   `data/audit.db` 由 pytest 会话**之外**的进程写入（我是一条 bash `printf`，51 字节，内容打了
   `DO-NOT-DELETE` 标记），陷阱在 `test_ext_04` 的 teardown 上把它**当成该用例的残渣删了**，
   并宣布"这条用例把真实路径当成了靶"。conftest 的 docstring（`tests/conftest.py:207-211（关键句在 209）`）与
   `944a4a4` 提交信息里那句"删掉的永远是本趟套件自己造出来的残渣"作为**代码性质陈述是假的**：
   可达条件是"武装 ∧ 此刻文件存在"，与"谁造的"无关。本机上有并发会话与 6 个 uvicorn，这不是假想敌。
3. **窗口外的造库它看不见**（§2 反例 D）：文件在**最后一条 teardown 之后**出现 ⇒ 本趟一声不响，
   而 terminal summary 照样打印"已武装，本趟未触发（**干净检出没被写过**）"。那句括号在我这一趟里是假话。
   异步尾巴/晚到的 checkpoint/被占句柄之后落盘都在这个窗口里 —— 恰是 `944a4a4` 自己登记待查的
   "aiosqlite 连接活过事件循环"那一族。

### Q2 `setdefault` 治本有没有藏破坏 —— (a) 没找到被喂假的用例；(b) 我认为它现在不算防线；(c) 有，量在下面

**(a)** 我没能构造出"今天靠 `.env` 那个 sqlite 开发库才绿、钉住之后绿得更假"的用例。搜索范围：
`grep -rn "data/audit\.db|DEV_DB|copy2|read_bytes" tests/ scripts/hush_server.py`；比对
`d5_suite_round1.txt`（collected 1827/selected 1819）与 `d6_pinned_full_main.txt`（1837/1829）的
passed+skipped 分项（两边 skipped 都是 9、无新红 ⇒ 没有任何用例从红变绿、也没有从"读真数据"变成"读空库"）。
最接近的那条就是被归因的 `tests/test_api.py:39-41` `test_login_missing_fields`：它断的是 `422`，
**在钉前钉后都一行数据库代码都没走到** —— 它不是"钉完变得更假"，它**本来就什么都没测**，只是它的
`setup_method`（`tests/test_api.py:33-37`，不请求任何 fixture）会造库。
方向性风险留给未来：钉住后那批 fixture-free 类连的是**空 schema**，今后谁在 `TestAuthAPI`/`TestProjectAPI`
里写一条"列出既有记录"式断言，会绿在空气上。这条我**没证伪主张本身**，但它说明"钉住 ≠ 隔离"。

**(b)** "永远不会红的探测器"这句我要拆开答。在这棵工作树里：
- 造库陷阱**结构上不可能响**（`tests/conftest.py:142` 只在开局文件缺失时武装）；开发库就在树里 ⇒ 永不武装。
- 整轮守卫（`guard_dev_database`）能响（首尾指纹漂移），但**默认不带基线**：`AUDIT_DB_EXPECTED_MD5` 不设
  就以"会话开始那一刻读到的值"为好值（`tests/conftest.py:159-170`）。我在 §2 反例 E 里让一个
  42 字节的垃圾文件在 `pytest_configure` 阶段出现在 `data/audit.db`，会话打出
  **`[N71 哨兵] CLEAN：… 会话首尾指纹一致（md5=2dc41ab0bd82ff91d7d1bb4ab4f186c2）`** ——
  探测器给一个从未存在过、且根本不是数据库的文件发了健康证明。所以"在这棵树永远 CLEAN"不是它的运气，
  是它的构造缺陷：**基线在会话内取，而不是从仓库取**。
  替代方案：默认值取仓库里登记的好 md5（现只有 `tests/test_hush_server.py:180` 断言 `hush.DEV_DB_EXPECTED_MD5`
  这个常量本身，没有任何地方把它接到哨兵上），漂移即红；`isolated_settings` 改 autouse（N71(iii)）才是 prevention。

**(c)** 有，量给你（§2 反例 F）：在**我的干净检出**里跑完套件后，检出目录内新增
`data/.secret_key`（43 B，06:32）、`data/.startup_report`（833 B，06:40）、`data/chroma/`（06:32，目录）。
`git status --porcelain` 一律**看不见**它们（分别被 `.gitignore:241`、`:243`、`:136` 覆盖 —— 我用
`git check-ignore -v` 逐条对过），而判据的"这棵树干净"检查（`scripts/prove_fresh_checkout_tests.py:90-97`）
只在**跑之前**做一次、且不带 `--ignored`。钉 `DATABASE_URL` 只钉了数据库这一条门，`DEFAULT_ADMIN_PASSWORD`
的 setdefault（`tests/conftest.py:27`，值不贴：一个 11 字节的字面量）与 secret_key/bootstrap 报告这些副作用
仍然写在检出目录里。

### Q3 `max_skipped: 16` —— **16 是对的**，我用我自己的方法数出来也是 16；"红改跳"不是放弃主张，但上限的口径选错了

我的方法（不复用你的正则）：`-rA` 输出里 `^SKIPPED [N] file:line` 是**分组**行，
于是我对 `[N]` 求和并与 pytest 汇总行交叉校验：

```
awk '/^SKIPPED \[[0-9]+\]/{n=$2; gsub(/[\[\]]/,"",n); s+=n; c++} END{print "group_lines="c, "sum_N="s}'
→ group_lines=16 sum_N=16        （同趟汇总行：40 passed, 16 skipped in 24.54s，RC=0）
```

组成与我这棵 `df4f755` 树里逐条对上：9 条 `test_chain_concurrency.py:357/411/447/534/558/614/703/799/871`
（缺 `TEST_PG_DATABASE_URL`）+ 4 条 `test_migration_idempotent_replay.py:171/177/223/252` +
3 条 `test_hush_server.py:513/557/577`。顺带验证了派发稿的警告：同一棵树在我把 `data/audit.db` 污染成
垃圾文件的那趟，`grep -c '^SKIPPED'` 给我 **9**（真实数 16 里的另外 7 条转成了 3 failed + 4 errors）。
**你没数错，但那个数只在这三件文件的顺序与"库里有没有那个文件"都不变时才对。**

"三条红改可见跳过"在审计系统语境里算不算放弃主张：**不算放弃，但也不算兑现**。
仓库口径确实允许（`tests/test_migration_idempotent_replay.py:85-86` 早就这么跳，理由写"未验证，不等于通过"），
而这 3 条的跳过理由逐条带同一句话，且 `max_skipped` 逼后人评审 —— 这是**把静默红换成登记过的未验证**，
方向正确。问题在判据的口径：`max_skipped` 守的是**基数**不是**身份**（见 Q4 反例 G：
被跳过的可以是任意 16 条，甚至可以让那 7 条真形状用例**根本没被收集**，判据照样绿）。

### Q4 判据的牙 —— 11 个输入里 9 个真红、2 类**静默通过**；我找到的"你没预料到的"是后面那两类

真红（逐条我在本机跑出来的，全部不改脚本本体）：坏 JSON⇒2、缺 reason⇒1、名单 5 条⇒1、
缺 `max_skipped`⇒2、负 `max_skipped`⇒2、顶层是数组⇒2、`known_reds` 是数组⇒2、
登记过的红其实绿⇒1（转绿，逐字见 §2 反例 H）、会话中途出现残渣⇒1（陷阱响 + 13 条名单外红）、
**陷阱没武装⇒1（这条是我新造的红法，见反例 I）**。

静默通过（"一条从没红过的判据不是判据"的反面：一条**总是绿**的检查也不是判据）：

- **没有任何下界**：判据不比对 `collected N items`，也不要求 `passed` 的数量级。
  我用环境变量（`PYTEST_ADDOPTS` + 一个 `-p` 插件）让整趟只跑 18 条（`{'passed': 14, 'skipped': 4,
  'deselected': 1822}`），脚本原话打出 **"绿：观测红 0 条且全在名单内，跳过 4 ≤ 上限 16，造库陷阱已武装且全程未触发"**
  （`SCRIPT_RC=0`）。1840 条里 1822 条没跑 = 绿。任何人改坏 `-k`/`-m`、addopts、或让收集半路崩，
  判据都会**高高兴兴地宣布干净检出跑绿**。
- **"这棵树干净"与"这棵树已经有开发库"两条检查是死代码**：worktree 由脚本自己 `git worktree add` 出来，
  `git status --porcelain`（不带 `--ignored`）在 `:make_worktree` 之后必然为空，`dev_db.exists()` 必然为假
  （`data/*.db` 是 untracked+ignored，`git ls-files data/audit.db` 空）。我在真实判据上无法让它们红；
  但我在**自己的检出**里给出了等价的有害形状（反例 B/E）：一棵已经有 32 字节垃圾 `data/audit.db` 的树，
  套件里 7 条用例从"可见跳过"变成 3 failed + 4 errors（`sqlite3.DatabaseError: file is not a database`），
  而且 `real_dev_db` 前提**只判 `exists()`**（`tests/test_hush_server.py:123-125`），
  外来文件照样放行 —— 前提不验形状，判据的"干净"也不验形状。

### Q5 有没有在"跑过"上撒谎 —— 数字都闭合，**没抓到编造**；抓到 8 句措辞超出证据（见 §5 第 1–8 条）

- `+10` 闭合，而且是**收集数**闭合：`d5_suite_round1.txt:11` collected 1827 → `d6_pinned_full_main.txt:7` collected 1837（+10）；
  `tests/test_dev_db_sentinel.py` 的用例数逐提交 `git show` 数过：`96209df`=4 → `e7d705b`=12（+8）→ `944a4a4`=14（+2）。
  分项也对：1810+9=1819=selected；1820+9=1829=selected。
- `+1` 也闭合：`d6_pinned_full_main2.txt:7` collected 1838（+1），1821+9=1830；`4df1116` 只改了
  `tests/test_finding_creator_required.py` 的既有断言（净 +0 条），所以那 1 条确实是 hush 的前提用例。
- 干净树 1814+16=1830 = 工作树 1821+9=1830，**两棵树的用例分母我独立重算过，对得上**。
- `run1` 那趟"4 条红"：`d6_fresh_checkout_run1_excerpt.txt:10` 说 4 条，下面 `:11-13` 只列了 **3** 条"新增"，
  第 4 条只在同件 `:70` 的 FAILED 原始dump里。数字对得上、清单不完整（摘录件的问题，不是读数的谎）。
- **"连打开都没打开开发库"这句不成立**（§5 第 2 条），mtime/指纹**不能**支撑"没被打开过"：读不改 mtime；
  本机 NTFS 的 last-access 时间戳默认关闭，要拿"没被打开"的正证得靠 ProcMon/ETW/handle.exe
  （未安装，ETW 要管理员）—— **本机拿不到**。可达的最强证据就是你已经做的 md5+size+`-wal` 指纹（它证"没有已提交的写"），
  加上"会话内没有任何路径解析到 `./data/audit.db`"的静态断言（`tests/test_dev_db_sentinel.py:249` 已有形似的一条）。
  而同一个提交里**确有**读原件的用例：`tests/test_migration_idempotent_replay.py:88` `shutil.copy2(DEV_DB, dest)`、
  `scripts/hush_server.py:308` `make_scratch_db` 拷原件、`tests/test_hush_server.py:197` `dest.read_bytes() == dev.read_bytes()`、
  `tests/test_hush_server.py:78` 在 import 时就读一次指纹。这些在**工作树**里每天真的打开那个 22 MB 文件。

### Q6 第三种解释 —— 部分成立：干净树 0 failed 里，有 7 条不是"被治好"而是"不跑了"

1830 = 1821 passed + 9 skipped = 1814 passed + 16 skipped。两棵树**数量**同一，
但**身份**不同：工作树里绿的 7 条（4 条 migration 真形状 + 3 条 hush 真形状）在干净树里是跳过。
其中 3 条在 `944a4a4` 那趟实测是红（`d6_fresh_checkout_run1_excerpt.txt:69-71`），
4 条 migration 从未在干净树里跑过（一直是跳过）。
所以"钉库治好了它们"这句是**过度归因**：钉库治好的是"有人造库"这一件事；
0 failed 的另一半来自"这些用例换了靶/干脆没靶"。我**没有**发现任何"因为 `data/audit.db` 缺失而提前 return
从而把本该红的用例喂绿"的第三种机制（搜索范围：`grep -rn "pytest.skip(|skipif(|mark.skip" tests/` 全部 13 处
逐一看过；`test_state_api.py` 那 4 处读 `.planning/STATE.md`（跟踪中，干净树里也存在）；
`test_e2e_audit.py` 整文件 `pytestmark = [integration, slow]` ⇒ 两棵树都在 8 条 deselected 里）。

一句必须记下的口径差：判据跑的是 `-m "not slow"`，**8 条 slow 两棵树都没跑**；
而 `.github/workflows/main-ci.yml:223-233` 注释里 CI 的 `unit-tests` 判据是
`pytest tests/ -v --cov=app …`（没有 `-m`）。`scripts/ci_local.py` 今日被并发会话改动中（冻结件），
我只读了注释、没逐字核 argv ⇒ 这条我标为"未证"，但它决定"CI 会绿"这句能不能推。

---

## 2. 反例（命令 + 原样输出片段）

约定：`WT=D:/工作/d6r1_review_wt`（我的 detached worktree，跑完已删）、
`PY=D:/工作/audit/.venv/Scripts/python.exe`、`S=D:/工作/audit/.superpowers/d6/verify/scratch`。

我的原始读数都落盘在 `S/` 下（`r1_probe.txt` 56 行、`r1_external2.txt` 49 行、`r3b_skips.txt` 176 行、
`e1_notarmed.txt` 6 行、`e3_suite_raw.txt` 80 行、`e6_raw.txt` 222 行），注入用的插件是
`S/d6r1_plugin.py`（只经 `PYTEST_ADDOPTS`/`PYTHONPATH` 加载，**没有改动 `scripts/prove_fresh_checkout_tests.py`
一个字**，也没有改动仓库树里的名单文件——反例 H 用的是我 worktree 里的副本，跑完还原）。
我扫过这些件里的键形状：无凭据值。临时用例 `tests/test_zz_d6r1_probe.py`、
`tests/test_zz_d6r1_external.py` 已从两棵树里删除；我的 worktree 已从 `git worktree list` 移除。

**A｜正面控制：陷阱在干净检出里点名造库者（Q1 成立的一半）**
临时用例 `tests/test_zz_d6r1_probe.py`（两条各自写 `data/audit.db`，中间夹一条 noop；跑完删除）：

```
$ cd "$WT" && "$PY" -X utf8 -m pytest tests/test_zz_d6r1_probe.py -q -p no:cacheprovider
PYTEST_RC=1
E   RuntimeError: N71 造库陷阱：D:\工作\d6r1_review_wt\data\audit.db 在本会话开始时**不存在**，
    却在用例 `tests/test_zz_d6r1_probe.py::test_probe_first_creates_db` 之后出现了。
E   … 却在用例 `tests/test_zz_d6r1_probe.py::test_probe_second_creates_db` 之后出现了。
[N71 造库陷阱] 抓到 2 个造库动作：…test_probe_first_creates_db、…test_probe_second_creates_db
ERROR …::test_probe_first_creates_db - RuntimeError...
ERROR …::test_probe_noop_between - AssertionError: ...        ← 无辜的那条（反例 A2）
ERROR …::test_probe_second_creates_db - RuntimeError...
========================= 2 passed, 3 errors in 0.77s =========================
=== residue check: === ls: cannot access '…/data/audit.db': No such file or directory
```

**A2｜teardown 里 raise 的连带伤害**（原样）：`_pytest/runner.py:505: in setup` ⇒
`AssertionError: previous item was not torn down properly`，报在**下一条**用例的 setup 上。

**C｜删除动作删掉"不是本趟造的库"（Q1 的构造成功）**

```
$ ( cd "$WT" && "$PY" -X utf8 -m pytest tests/test_zz_d6r1_external.py -q -p no:cacheprovider … ) &
$ sleep 5; printf 'EXTERNAL-PROCESS-DB-with-real-content-DO-NOT-DELETE' > "$WT/data/audit.db"   # 会话外写入
external file created size=51
—— 会话输出 ——
ERROR at teardown of test_ext_04
E   RuntimeError: N71 造库陷阱：… 却在用例 `tests/test_zz_d6r1_external.py::test_ext_04` 之后出现了。
ERROR at setup of test_ext_05  → AssertionError: previous item was not torn down properly
[N71 造库陷阱] 抓到 1 个造库动作：tests/test_zz_d6r1_external.py::test_ext_04
========================= 7 passed, 2 errors in 4.94s =========================
=== 我那个 51 字节的外部文件 === No such file or directory      ← 被本会话当残渣删除
```

**D｜窗口外造库：陷阱漏，且摘要那句话变成假话**（同一条命令，把外部写入挪到最后一条 teardown 之后）

```
tests\test_zz_d6r1_external.py ........        [100%]
[N71 哨兵] SKIPPED：…data\audit.db 不存在（…）—— 本会话无事可盯，但已武装造库陷阱…
[N71 造库陷阱] 已武装，本趟未触发（干净检出没被写过）
============================== 8 passed in 5.32s ==============================   RC=0
=== 外部文件仍在：-rw-r--r-- 1 admin 32 … data/audit.db
```

**E｜外来 `data/audit.db` 在 `pytest_configure` 出现 ⇒ 哨兵给垃圾发健康证明；判据抓得到**
插件（`-p d6r1_plugin`，只经环境变量注入，不改脚本、不改任何被审文件）：

```
$ cd "$WT" && PYTHONPATH="$S" D6R1_PLUGIN_MODE=importtime_create \
    PYTEST_ADDOPTS="-p d6r1_plugin -k test_dev_db_sentinel" "$PY" -X utf8 -m pytest tests/ -m "not slow" -q
[N71 钉库] DATABASE_URL 已钉到一次性目录 C:\Users\admin\AppData\Local\Temp\audit_session_db_09jtge1t …
[N71 哨兵] CLEAN：D:\工作\d6r1_review_wt\data\audit.db 会话首尾指纹一致（md5=2dc41ab0bd82ff91d7d1bb4ab4f186c2）
===================== 14 passed, 1837 deselected in 7.19s =====================
```

同一输入喂给真判据（在我的 worktree 里跑，脚本本体逐字未改）：

```
I｜读数: {'passed': 14, 'deselected': 1826}  pytest rc=0
   判据红：输出里既没有「[N71 造库陷阱] 抓到」也没有「已武装，本趟未触发」——
   陷阱没武装 ⇒ 这棵树不是我以为的那棵树，读数不可信
   SCRIPT_RC=1
```

**F｜Q2(c) 的量化**：在干净检出里跑完套件后，`ls -la "$WT/data/"` 里出现
`.secret_key`（43 B，06:32）、`.startup_report`（833 B，06:40）、`chroma/`（目录，06:32）——
三者都比 worktree 的检出时刻（06:31）晚，即由我这几趟跑出来；
同一时刻 `git status --porcelain` 只有我自己的两条 `?? tests/test_zz_*`（已删）。

**G｜上限守的是基数不是身份（静默通过）**：把套件缩到 18 条、并让其中任意几条被强制跳过：

```
$ PYTHONPATH="$S" D6R1_PLUGIN_MODE=force_skip D6R1_FORCE_SKIP=16 D6R1_SKIP_PATTERN="test_" \
    PYTEST_ADDOPTS='-p d6r1_plugin -k "TestAuthAPI or TestProjectAPI or test_dev_db_sentinel"' \
    "$PY" -X utf8 scripts/prove_fresh_checkout_tests.py
读数: {'passed': 14, 'skipped': 4, 'deselected': 1822}  pytest rc=0
绿：观测红 0 条且全在名单内，跳过 4 ≤ 上限 16，造库陷阱已武装且全程未触发
E3_RC=0
```

（这 4 条跳过与"真实形状"那 7 条无关；那 7 条本次**连收集都没进来**。同型命令 `FORCE_SKIP=17` 也一样绿，
因为我的插件在 `-k` 过滤之前只标了收集序前 20 条，命中的只有 4 条 —— **这本身就说明 16 这个数
对"是谁跳过"毫无约束**。）

**H｜登记过的红转绿 ⇒ 真红**：在我的 worktree 的名单副本里登记一条（仓库树里的名单文件一个字节没动，跑完还原，
`git diff --stat` 空）：

```
名单: 1 条已知红，跳过上限 16
读数: {'passed': 14, 'deselected': 1826}  pytest rc=0
判据红：1 条登记过的已知红**变绿了**（放宽用例的典型形状）
  转绿  tests/test_dev_db_sentinel.py::  ← 名单写的是：reviewer E7: registered as known-red but it passes
E7_RC=1
```

注意我用的是一个**拼错/不存在**的 nodeid（我那条抽取命令没抓到名字，留了空串）：判据**不校验登记的 nodeid 是否真实存在**，
它每次跑都会红在"转绿"上 ——  fail-safe，但和"有人放宽了用例"共用同一句话，排障时会误导。

**J｜残渣出现在会话中途 ⇒ 判据红（陷阱这条牙是真的）**：插件在每条 teardown 造库（造库者不是我点名的那些用例）：

```
读数: {'passed': 8, 'deselected': 1826, 'error': 13}  pytest rc=1
判据红：13 条名单外的失败/错误
  新增  tests/test_dev_db_sentinel.py::test_a_real_write_shows_up_in_the_diff
  … （13 条，全是无辜用例）
判据红：造库陷阱响了 —— 还有用例在干净检出里把真实路径当靶
  [N71 造库陷阱] 抓到 7 个造库动作：… （7 条同样无辜）
E6_RC=1
```

（13 > 7：连带 A2 的 setup 崩溃；`MAX_KNOWN_REDS = 4` 装不下一场级联 —— 见 §4-D。）

**K｜名单合法性那 7 个输入逐条实测**（全部在 `load_known_reds()` 里返回，还没建 worktree）：

```
broken-JSON          → BLOCKED：…不是合法 JSON：Expecting property name…      SCRIPT_RC=2
missing-reason       → 判据红：名单里 tests/test_x.py::test_y 没有 reason      SCRIPT_RC=1
five-entries         → 判据红：名单有 5 条，超过上限 4                          SCRIPT_RC=1
no-max_skipped       → BLOCKED：…必须有非负整数 max_skipped                     SCRIPT_RC=2
negative-max_skipped → BLOCKED：同上                                            SCRIPT_RC=2
top-level-list       → BLOCKED：顶层必须是对象（拿到的是 list）                 SCRIPT_RC=2
known_reds-not-object→ BLOCKED：必须有一个对象形的 known_reds（拿到的是 list）   SCRIPT_RC=2
```

**未找到反例的搜索范围（如实登记）**：Q2(a) 的"钉住后绿得更假"的用例 —— 我搜了 `tests/` 全目录里
`DEV_DB`/`data/audit.db`/`copy2`/`read_bytes` 的读者、比对了钉前钉后的 collected/passed/skipped 三项、
并逐条读了 `TestAuthAPI`/`TestProjectAPI` 的 `setup_method` 族；**未找到**。

---

## 3. 非我产生的证据（只有这一趟能给的读数）

| 读数 | 为什么你这辈子那几趟给不出 |
|---|---|
| 陷阱点名 + **删除外部造的文件** + 无辜邻居 `previous item was not torn down properly` | 需要"会话外写手"这个对手；你的仪器里没有外部进程 |
| 外部文件在最后一条 teardown 之后出现 ⇒ `8 passed, RC=0` + "本趟未触发（干净检出没被写过）" | 需要**故意错过采样窗口** |
| `[N71 哨兵] CLEAN（md5=2dc41ab0…）` 给 42 字节垃圾文件发证 | 需要在 `pytest_configure` 阶段造库（早于会话 fixture 武装） |
| 判据对 `{'passed': 14, 'skipped': 4, 'deselected': 1822}` 打"绿" | 需要你不动 `PYTEST_ADDOPTS`；这是纯环境注入 |
| 16 的**身份**不受约束（真形状 7 条根本没被收集仍绿） | 同上 |
| 干净检出里 `data/.secret_key`、`data/.startup_report`、`chroma/` 实测增长 | 需要在**自己的**检出里跑完再看目录；你的两趟都只看了 tracked |
| `df4f755` 的三文件子集：`40 passed, 16 skipped, RC=0`（24.54s） | HEAD 前移后的复算，bc6c6ac 的读数在 `1fe4975` |
| 外来垃圾库让那 7 条从跳过变 3 failed + 4 errors（`sqlite3.DatabaseError: file is not a database`） | `real_dev_db` 前提只判 `exists()`，需要往那个位置塞一个**非数据库** |
| `git show <sha>:tests/test_dev_db_sentinel.py` 用例数 4/12/14/14/14 | 用 collected 差独立坐实你的 `+10` |

---

## 4. 处置建议

排序按"性价比 × 假绿的形状"。每条给：改哪里 / 代价 / 不动会留下什么形状的假绿。

- **A. 别在 `pytest_runtest_teardown` 里 raise**（`tests/conftest.py:253-264`）。改成记账 + 在
  `pytest_runtest_makereport`(when="call") 把**那一条**判失败，或在会话末统一 raise。
  代价：~25 行 + `tests/test_dev_db_sentinel.py` 14 条里"接线"那几条要重写。
  不动留下的假绿：**一条造库动作产出两条红**（真凶 + 无辜邻居），名单上限 `MAX_KNOWN_REDS = 4` 会被一场级联
  直接撑爆（我实测 13 条），于是"把红登记进名单"这件事在物理上不可能做到 —— 人们下一步就会去关陷阱。
- **B. 删除要设前提**（`_remove_created_db`，`tests/conftest.py:244-250`）：只删 `st_ctime > 武装时刻` 的文件，
  或者干脆**不删**（改成"记录全部出现点 + 会话末一次性报告"），删的动作交给人在确认后做。
  代价：~10 行 + 1 条常驻用例（"外来文件不许被删"）。
  不动留下的假绿：反过来 —— 是**真数据损失**：并发会话/子进程在那个目录落的库会被本会话当残渣删掉（我实测删除成功）。
  这个装置目前对"别人的库"是破坏性的，而它给出的名字还是错的。
- **C. 把武装时机从会话 fixture 提到模块 import**（`tests/conftest.py:27-44` 那一段旁边，早于收集）。
  代价：3 行搬运 + 1 条用例。
  不动留下的假绿：反例 E 那一族 —— 任何在收集期/`pytest_configure` 期出现的 `data/audit.db`
  会成为"会话首尾一致"的**新基线**，哨兵打 CLEAN。判据目前能兜住（因为"没武装"也红），
  但判据不是唯一入口：本地/CI 直接跑 `pytest` 时**没有任何东西**红。
- **D. 给判据加"这趟真的跑了那批用例"的下界**（`scripts/prove_fresh_checkout_tests.py`）：
  从同一份输出里解析 `collected N items / X deselected`，要求 `N == 登记值` 且
  `passed + skipped + failed + error + exit == N - deselected`；把跳过从"基数上限"改成
  **nodeid 白名单**（`max_skipped` 保留作双保险）。
  代价：~30 行 + 名单文件加一节。
  不动留下的假绿：反例 G —— 一条 `-k`/`-m`/addopts 的失误、或把"真形状"3 条换成别家 3 条跳过，
  都读成"同一份提交在干净检出里跑绿"。**这是本轮最贵的一条**：它把你的核心主张（"判据有牙"）
  在"用例集缩水"这个方向上变成橡皮图章。
- **E. 判据跑完再看一次那棵树**：`git status --porcelain --ignored` 限定 `data/`、`logs/`，
  新增文件 ⇒ 红（现在只在跑前查一次，而且是死代码，见 Q4）。
  代价：~10 行。不动留下：反例 F 那一族副作用永远不可见。
- **F. 把 `e3bc3f69…` 接成哨兵默认基线**（`AUDIT_DB_EXPECTED_MD5`，`tests/conftest.py:159-170`），
  换值必须改文件并写理由（和 `max_skipped` 同一口径）。
  代价：1 行 + 文档；但 `pyproject.toml`/`scripts/ci_local.py` 今日冻结（R-H9），要等并发会话让路。
  不动留下：从"已经坏掉的库"起跑的会话**永远绿**，而它报的是"CLEAN：会话首尾指纹一致"。
- **G. 让"真实形状"那 7 条在干净检出里也能跑**：用一个由 alembic 从零造出的形状库（N74 的正解），
  而不是拷 `data/audit.db`。代价：中（这就是 N74 本身）。
  不动留下：`max_skipped: 16` 变成一件**装饰** —— 它只保证"没再多跳过"，
  而产品侧"迁移幂等/HUSH 服务生命周期"在干净检出上**零覆盖**，且 `real_dev_db` 只判 `exists()`
  （`tests/test_hush_server.py:123-125`）→ 塞一个非数据库文件还能把它们推到"红在错误的地方"（实测 3 failed + 4 errors）。
- **H. 口径写清**：判据是 `-m "not slow"`，CI 的 `unit-tests` 是全量 + PG。
  要么判据里加一趟 `pytest tests/ -m slow`（哪怕只在 nightly），要么把"CI 会绿"这句话从报告里删掉。
  代价：文档 1 段（bc6c6ac 已经自己写了"CI 一次都没跑过"，这句是对的，保持）。
  不动留下：8 条 slow 在两棵树里都没被看过一眼，却被"跑绿"这个词覆盖。

---

## 5. 我拒绝接受的说法（措辞超出证据）

1. **"开发库 `data/audit.db` 从此不可能被测试会话碰到"**（派发稿 thesis 的第二半）。
   拒绝。三处反证：(i) 陷阱在**有那个文件的那棵树**里结构上不会武装（`tests/conftest.py:142`）；
   (ii) `setdefault` 让**任何**预置 `DATABASE_URL` 的会话原样生效（`tests/conftest.py:43-44`），
   谁export一个指向 `./data/audit.db` 的值，这套东西就直冲开发库去，而且 `[N71 钉库]` 那行会写"原样尊重"把它读成正常；
   (iii) 用例可以根本不理会 URL 直接写那个路径 —— 我的探针就是，而它只在"开局没有该文件"的树里才被抓住。
   能站住的版本：**"本趟会话没让它漂移；在没有它的树里，谁造谁红（采样精度与删除策略见 §2）"**。
2. **"这趟套件连打开都没打开开发库"**（`944a4a4` 提交信息）。
   拒绝，且**可证伪**：`tests/test_migration_idempotent_replay.py:88`、`scripts/hush_server.py:308`、
   `tests/test_hush_server.py:78/197` 每天在工作树里**读**那个 22 MB 文件（copy2 / read_bytes / import 期指纹）。
   成立的是"没写"。
3. **"mtime 仍是 10-23 10:29:46 ⇒ 没被打开过"**。拒绝：读不改 mtime；本机 NTFS 的 last-access 默认关闭，
   要正证"未被打开"需要 ProcMon/ETW/handle（未安装/需管理员）—— **这台机器拿不到**，
   你现有的 md5+size+`-wal` 指纹已经是可得证据的上限，它证的是"没有已提交的写"。
4. **"钉前 1810 / 钉后 1820 … skipped 没涨 ⇒ 钉库没把任何用例喂成跳过"**（`944a4a4`）。
   拒绝这个因果读法：那两次不是同一棵树（baseline 件 collected=1827、钉后 1837，差 10 条新用例）。
   `+10` 的算术我独立坐实了，**但它是新用例的算术，不是钉库的效果**；钉库对 skip 的影响在这对读数里不可辨认。
   （同一句里 warnings 7→12 你主动写了"可能是我加的"，那半我不拒绝。）
5. **"同一份提交现在在一棵干净检出里跑绿"作为现在时**。
   部分拒绝：跑绿的那棵是 `1fe4975`（`bc6c6ac` 登记）；HEAD 现在是 `df4f755`，中间隔了一个
   `df4f755`（门禁 409 进链 + 新用例），**这一棵我没跑全量，你也没跑**（我的 3 文件子集不算全量）。
   判据的价值恰恰在"每次 HEAD 变了要重跑" —— 请把它写成"截至 `<sha>` 实测"，不要写成"现在"。
6. **"判据是四件事，缺任何一件都不算绿"**（`scripts/prove_fresh_checkout_tests.py:7-20` docstring）。
   拒绝为"完整"：四件事里没有"这趟跑了多少条"。反例 G 里 1822 条 deselected 打的是**绿**。
   第五件事（收集数/跳过身份）目前不存在。
7. **"抓到之后把残渣删掉……删掉的永远是本趟套件自己造出来的残渣"**（`tests/conftest.py:207-211（关键句在 209）` + `944a4a4`）。
   拒绝：作为代码性质陈述为假，反例 C 实测删除了会话外的文件，并把无辜用例写进"抓到的造库动作"。
8. **"这条我动不了的常驻判据读出来的"**（thesis 第一半）。
   有条件拒绝：判据文件本体确实"动不了"（`MAX_KNOWN_REDS`、名单要评审），但**判据的输入是环境**，
   我不动它一个字节就让它对 18/1840 的运行打"绿"（反例 G），也让它对我造的窗口漏报点头称是。
   "动不了"的是常量，不是结论。
9. 不拒绝、并记你一功的：`max_skipped` 必须由人抬、缺 `reason` 即红、坏 JSON 只能 BLOCKED（2）不能"判据红"、
   "没武装也算红" —— 这七条我逐条实测**都按你说的方向红/挡**（§2-K、§2-I、§2-H）。
   `+10/+1` 的算术、16 的数、1830 的分母、以及"CI 一次都没跑过/没有第二台机器"的自我限制，也都站得住。

---

## 6. 没跑成的（到预算前主动停下的部分）

1. **`df4f755` 的干净检出全量读数**：我没跑（单次 1370s 级 + 判据建树，超出我剩余额度；
   且开工时机器上有 06:30 起的 2 个 python 进程，我只在它们退出后才跑）。
   所以"当前 HEAD 在干净检出里是否仍 0 failed"这句话，**你我都没有读数**。我跑的是 3 文件子集（Q3 用）
   与 `-k` 缩小的判据趟（Q4 用），二者都不支持"跑绿"。
2. **Q6 的完整分母交叉**：`passed/skipped/deselected` 我从四个证据件独立加过并闭合；
   但我没有逐条比对两棵树的**用例 nodeid 集合**（要 `--co -q` 两趟 + 求差，未做）。
   我只证明了总数与"7 条 pass→skip"的算术一致。
3. **ci_local.py 的 `STEPS["unit-tests"]` argv 逐字**：文件今日被并发会话改动（R-H9 冻结件，只读也得排队），
   我只引用了 workflow 注释（`.github/workflows/main-ci.yml:223-233`）。"CI 口径不同"这条标记为**未证**。
4. **`real_dev_db` 前提误判的完整形状**：我用"塞一个非数据库文件"证明了它只判 `exists()`（实测 3 failed + 4 errors），
   但没去验"塞一个**合法但不同形状**的库"会怎样（那需要造一份真库副本，代价高，且我不想在任何检出目录里造 db）。
5. **Windows 句柄共享那一支**：`_remove_created_db` 在"文件被别的进程打开"时是否真的失败并置 `stuck`
   （代码走的是 `except OSError: pass` + 之后 `exists()` 复查），我只从代码推理，未构造被占句柄的场景。
6. **`git worktree list` 里有一条不是我造的残留**：`C:/Users/admin/_scratch_cleanwt` 仍挂在 `e7d705b`
   （`d6_tripwire_clean_hunt_x1.txt` 那趟的手工树）。我没删它 —— 不是我的树。
   另：`.worktrees/phase4-maintainability-deps`（并发会话，`82bb5ce`）我全程未碰。
   `bc6c6ac` 说判据"自己建 worktree、自己拆"对脚本路径成立，但你**手工**那棵还留在盘上、且 `git worktree prune` 不会带走它。
