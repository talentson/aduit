# 第七刀的前置裁判：`app/api/auth.py` 那 6 个没被任何用例打过的查询点

## 为什么要这一趟（先读这段再动手）

重构批 2 把"路由层自己拼 SQL"一条条挪进服务层。规则是固定的三步：**①先证明这条查询今天被断到了；
②再下沉；③三件裁判 + 台账只降不升**。第六刀（knowledge bulk 去重）已经按这个走完并落地（`7462291`）。

现量（就是这条命令，自己再跑一遍确认，别照抄）：

```
cd /d/工作/audit && git -c safe.directory='*' grep -l -- "auth/profile" HEAD -- tests | wc -l
```

`auth/profile` = **0**、`auth/change-password` = **0**、`mfa/` = **0**、
`用户名或邮箱已存在` = **0**、`该邮箱已被其他用户占用` = **0**、`用户不存在或已被禁用` = **0**。
`auth/register`/`login`/`refresh`/`me` 有命中，但它们有没有**断到查询本身**由你判断（命中路径 ≠ 断到分支）。

⇒ `app/api/auth.py` 这 11 条 `session.execute` 里，至少 6 条所在的分支今天**一条断言都没有**：

| # | 行 | 查询 | 所在端点 | 这一条今天决定什么 |
|---|-----|------|----------|--------------------|
| 1 | `:162` | `select(User).where((username==X) \| (email==Y))` | `POST /auth/register` | 409「用户名或邮箱已存在」 |
| 2 | `:227` | `select(User).where(username==X)` | `POST /auth/login` | 用户不存在 → 401 + 假 bcrypt + 链上留痕 |
| 3 | `:372` | `select(User).where(id==uid)` | `POST /auth/refresh` | `not user or not is_active` → 401「用户不存在或已被禁用」 |
| 4 | `:396` | 同上 | `GET /auth/me` | 401「用户不存在」 |
| 5 | `:526` | 同上 | `PATCH /auth/profile` | 404「用户不存在」 |
| 6 | `:535` | `select(User).where(email==X, id!=uid)` | `PATCH /auth/profile` | 409「该邮箱已被其他用户占用」 |
| 7 | `:594` | 同上 by id | `POST /auth/change-password` | 404 |
| 8 | `:644` | 同上 | `POST /auth/mfa/setup` | 404 / 已启用 400 |
| 9 | `:691` | 同上 | `POST /auth/mfa/enable` | 404 / 已启用幂等成功 / 未 setup 400 / 码错 400 |
| 10 | `:720` | 同上 | `POST /auth/mfa/disable` | 404 / 密码错 401 |
| 11 | `:757` | 同上 | `POST /auth/mfa/verify` | 401「用户不存在或已禁用」/ 未启用 MFA 400 / 码错 400 |

## 你的任务

**新增一个文件**：`tests/test_auth_profile_and_mfa.py` —— 特征化测试（characterization test）。

特征化测试的定义：**把今天能被观察到的行为原样钉住**，不评判它对不对，不修任何东西。
状态码、`detail`/`message` 的中文原文、响应里有哪些键 —— 今天是什么就断什么，
哪怕你觉得它是 bug（觉得是 bug 就写在注释里，但断言按现状写；确实要改的另开一票）。

覆盖优先级：**#5 #6 #7 #8 #9 #10 #11 这七条（profile/change-password/mfa 全族）是必做**，
因为它们的分支零覆盖；#1–#4 只补"命中了路径但没断到分支"的那些（先读现成的
`tests/test_api.py`、`tests/test_core.py`、`tests/test_security_authorization.py`、`tests/test_api_smoke.py`，
已经断到的**别重复写**，在报告里写"已由 `<文件>:<行>` 覆盖"即可）。

### 硬约束（违反任何一条这票就算废）

1. **只许创建/修改这两个文件**：`tests/test_auth_profile_and_mfa.py` 和
   `.superpowers/refactor/R2_auth_characterization_report.md`。
   工作树里别人的未提交改动很多（`app/api/analysis.py`、`app/api/document.py`、`scripts/ci_local.py`、
   `tests/test_e2e_*.py` 等），**碰一个就前功尽弃**。
2. **不许用任何会动工作树的 git 命令**：`git add` / `git commit` / `git stash` / `git checkout` /
   `git restore` / `git clean` / `git rebase` 全部禁止。提交由我（控制者）做完评审之后来打。
   需要看 HEAD 版本用 `git show HEAD:app/api/auth.py`（只读，可以）。
3. **不许改被测代码**。做变异验证时要先 `cp` 出备份、改完**按字节写回**并核对 md5 ——
   不许用 `git checkout --` 回滚（那会把工作树里别人的东西一起按 HEAD 覆盖掉）。
4. 不许给用例加 `@pytest.mark.slow`（那等于让它不进判据）；不许 skip、不许 xfail。
5. 断言里**不许出现"至少/或者"这种糊话**：`assert resp.status_code in (401, 403)` 是糊话，
   必须钉住今天真实那一个。今天到底是哪个 —— 跑一遍看，别猜。

### 分支可达性：这一票最容易糊过去的地方

`user_id` 来自已通过验签的 JWT，所以「by id 查不到 → 404/401」这一支在 HTTP 面上**默认可能打不到**。
要求：**每一支都先在真实请求上跑出来它到底进不进得去**，再决定写不写断言。

- 进得去（例：注册一个新用户 → 拿到 token → 用 SQL 把那行删掉/把 `is_active` 置 False → 再打端点），
  就断今天真实的码和文案。
- **进不去就不许编**：不许把断言写成它恰好能过的样子，也不许在服务层/测试里塞新代码把它造出来。
  把它列进报告的"未钉住的分支 + 为什么进不去"表里，一句话说明试过的路径。
- 想删行/改行可以用 `sqlalchemy` 直接对**测试那把一次性库**动手（conftest 已把 `DATABASE_URL`
  钉到临时目录，见 `[N71 钉库]` 那行控制台输出）；不许碰 `data/audit.db`。

TOTP 的验证码别瞎猜：`app/core/security.py:204 verify_totp` 是自己实现的（没有 pyotp 依赖），
`/mfa/setup` 的响应里带 provisioning URI，`secret=` 后面就是明文基址；
用 `int(time.time()) // TOTP_PERIOD` 当 step、调同文件的 `_hotp(secret, step)` 生成当步的码，
是从"实现自己的定义"里取值 —— 允许，但要在注释里写清楚这条断言依赖 `_hotp`，
所以它钉的是"HTTP 面认这把码"，不钉算法。

### 写完必须自己跑的验证（缺一不可，逐条附原始输出）

跑测试用这台机器的 venv，别用 PATH 上的 python：

```
cd /d/工作/audit && "D:/工作/audit/.venv/Scripts/python.exe" -B -X utf8 -m pytest tests/test_auth_profile_and_mfa.py -q --no-header
```

1. **绿**（全过）。贴最后 5 行原文。
2. **这些用例在没被我改过的代码上跑绿** —— 现在 `app/api/auth.py` 我没动，所以第 1 步就是；
   如果你手滑动过，用 `git diff app/api/auth.py` 证明是空的（只读命令）。
3. **变异三发**，每发单独跑、单独记录，跑完立刻按字节写回并核对 md5：
   - M-a：`:535` 那条 `User.id != user_id` 去掉（自己占用自己也算冲突）→ 期望：改邮箱成功那支红。
   - M-b：`:535` 的 `where(User.email == body.email, ...)` 改成 `where(User.email == body.email + "x", ...)`
     （等于永远查不到冲突）→ 期望：409 那支红。
   - M-c：`:720`（mfa/disable）之后把 `if not verify_password(...)` 的取反去掉（密码错也放行）
     → 期望：401 那支红。
   任何一发**没红**就说明对应那条断言是空的 —— 空断言要在报告里点名，并把那条断言改成能被打红的形状
   （改到红为止；改不动的写"为什么改不动"）。
4. `ruff check tests/test_auth_profile_and_mfa.py` 干净。

### 交回什么

`R2_auth_characterization_report.md`：
① 用例清单（函数名 → 钉住上表哪一行的哪一支）；
② **未钉住的分支表**（行号 → 试过什么路径 → 为什么进不去）；
③ 四步验证的**原样命令 + 原样输出**（输出的中文别转写、别摘要，直接贴）；
④ 三发变异各自的 rc 与被打红的那条用例名；
⑤ 一句话结论：这批断言够不够格当第七刀的前置裁判。

不要写"我认为/应该"。每个数值都要有你贴出来的命令对它负责。
