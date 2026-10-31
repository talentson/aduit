# R2 · `app/api/auth.py` 特征化裁判报告（第七刀的前置）

交付物两个：`tests/test_auth_profile_and_mfa.py`（新建，40 个用例函数 / 参数化展开后 47 条）
与本报告。**仓库里没有动过第三个文件**（§3.2 的 `git status` 对账）；变异用的备份与施加脚本都放在
工作树**外**的 `$TEMP/r2_mut/`（§3.3）。
`app/api/auth.py` 全程未改（§3.2），变异三发都从 `cp` 备份施加并**按字节写回 + md5 核对**（§3.3）。

简报里那句"至少 6 条所在的分支今天一条断言都没有"成立（§1 是我自己重跑的现量，不是照抄）。

一句话结论在 §7。

---

## 1. 现量（动手前自己重跑过）

简报给的那条命令：

```
$ cd /d/工作/audit && git -c safe.directory='*' grep -l -- "auth/profile" HEAD -- tests | wc -l
0
```

六个串一起跑（同一个口径，`HEAD` 而不是工作树）：

```
$ cd /d/工作/audit && for s in "auth/profile" "auth/change-password" "mfa/" "用户名或邮箱已存在" "该邮箱已被其他用户占用" "用户不存在或已被禁用"; do printf '%s => ' "$s"; git -c safe.directory='*' grep -l -- "$s" HEAD -- tests | wc -l; done
auth/profile => 0
auth/change-password => 0
mfa/ => 0
用户名或邮箱已存在 => 0
该邮箱已被其他用户占用 => 0
用户不存在或已被禁用 => 0
```

`auth/register` / `login` / `refresh` / `me` 有命中，但**命中路径 ≠ 断到分支**。逐条判定见 §2 的
"HEAD 已有覆盖"列 —— 那四条里只有两支真在 HEAD 被断到（`test_api_smoke.py:149` 的注册重名 409、
`test_chain_failure_trail.py:83` 的用户不存在 401），且两支都**只断了状态码、没断文案**。

另外记一笔工作树事实（不是 HEAD 的）：`tests/test_auth_self_service_faces.py` 是**另一个会话留下的
未入册文件**（`git status` 里是 `??`，HEAD 没有它，所以 §1 的计数才全是 0）。
我没有碰它。顺手跑了一遍它自己绿不绿：

```
$ cd /d/工作/audit && "D:/工作/audit/.venv/Scripts/python.exe" -B -X utf8 -m pytest tests/test_auth_self_service_faces.py -q --no-header 2>&1 | tail -6
[N71 钉库] DATABASE_URL 已钉到一次性目录 C:\Users\admin\AppData\Local\Temp\audit_session_db_0f0qabqb —— `.env` 里那条开发库路径决定不了测试连哪里
[N71 哨兵] CLEAN：D:\工作\audit\data\audit.db 会话首尾指纹一致（md5=e3bc3f69e50025fdcd4ce927bd4cdc18）
=========================== short test summary info ===========================
FAILED tests/test_auth_self_service_faces.py::test_change_password_success_invalidates_the_old_one_and_logs_no_chain_event
FAILED tests/test_auth_self_service_faces.py::test_mfa_verify_rejects_a_bogus_session_token
======================== 2 failed, 12 passed in 55.95s ========================
```

它的 2 条红里有 1 条正是 §6-A 那个 500 bug（它断 401）。也就是说：**同一个缺陷被两条独立路径各撞了一次**，
不是我一条用例的巧合。它与本文件有 8 面左右重叠（profile 两形状 / 忽略字段 / 重交同邮箱 / change-password
三形 / setup 形状 / enable 无 setup / enable 码形状 / disable 密码错），控制者评审时按"留哪一份"决定即可，
本文件是**独立成立**的（不依赖那个文件的任何一条）。

---

## 2. 用例清单（函数名 → 钉住简报表里哪一行的哪一支）

文件：`tests/test_auth_profile_and_mfa.py`。行号是该文件自己的行号。
`40 个函数 → 47 条收集用例`（`test_..._deps_face...` 参数化 6 份、`test_mfa_enable_code_shape...` 参数化 3 份）：

```
$ cd /d/工作/audit && grep -c "^def test_\|^async def test_" tests/test_auth_profile_and_mfa.py
40
$ cd /d/工作/audit && "D:/工作/audit/.venv/Scripts/python.exe" -B -X utf8 -m pytest tests/test_auth_profile_and_mfa.py -q --no-header --collect-only 2>&1 | tail -1
========================= 47 tests collected in 0.59s =========================
```

| # | 用例（:行号） | 钉 auth.py 的哪一行的哪一支 | HEAD 已有覆盖 |
|---|---|---|---|
| 1 | `test_register_conflict_on_email_only_arm_is_409_with_the_shared_message`（:175） | `:162` 的 `\| (User.email == Y)` 为真 → 409 +「用户名或邮箱已存在」 | 用户名那一支的**状态码**已由 `tests/test_api_smoke.py:149`；邮箱那一支 0；文案 0 |
| 2 | `test_login_username_not_in_db_is_401_with_the_unified_message`（:194） | `:227` 查不到 → `:231` → 401 +「用户名或密码错误」 | 状态码已由 `tests/test_chain_failure_trail.py:83`；**文案 0**，本条补文案那半 |
| 3 | `test_refresh_after_the_row_was_deleted_is_401`（:207） | `:372` 的 `not user` → 401 +「用户不存在或已被禁用」 | 0（`test_api_smoke.py:165` 断的是"假 token"，那条查询根本不执行） |
| 4 | `test_refresh_after_account_disabled_is_the_same_401`（:222） | `:372` 的 `not user.is_active` → 同一个 401 同一句 | 0 |
| 5 | `test_refresh_for_a_still_active_user_is_200`（:238） | `:372` 命中 + `:379` 响应键集合 `{access_token, token_type}` | 200 那面已由 `tests/test_api_smoke.py:158-162`；键集合那半没有 |
| 6 | `test_deleted_user_row_hits_the_deps_face_not_the_endpoints_own_404`（:268，×6：me/profile/change-password/mfa-setup/mfa-enable/mfa-disable） | **反证**：`:396 :526 :594 :644 :691 :720` 的「by id 查不到」那一支不可达，外层今天拿到的是 `deps.py:151` 的 401 +「账号不存在或已被删除」 | 0 |
| 7 | `test_disabled_account_token_is_rejected_by_deps_before_profile_queries`（:292） | 同上扇门，另一侧：`is_active=False` → deps 401 +「账号已被禁用，请联系管理员」，`:526` 不执行 | 0 |
| 8 | `test_profile_email_change_returns_the_updated_shape_and_actually_writes_the_row`（:307） | `:526` 命中 + `:535` 无冲突 + `:540` 真的写库 + `:558` 形状 `{id,username,email,role,is_active}` | 0 |
| 9 | `test_profile_email_taken_by_another_user_is_409`（:330） | `:535` 命中 → 409 +「该邮箱已被其他用户占用」，且**两边行都没被改** ｜ **M-b 的靶** | 0 |
| 10 | `test_profile_write_only_touches_the_callers_own_row`（:349） | `:526`/`:540` 按 `user["id"]` 认人：别人的行一个字不动 | 0 |
| 11 | `test_profile_resubmitting_its_own_stored_email_short_circuits_before_the_query`（:364） | `:533` 前门（`body.email != db_user.email`）→ `:549` 带 `message` 的另一套形状 | 0 |
| 12 | `test_profile_only_full_name_and_phone_is_silently_ignored`（:382） | `:544` 静默忽略 + `:549` 形状 | 0 |
| 13 | `test_profile_email_is_normalized_before_the_conflict_query`（:392） | `:507` 的 `strip().lower()` 口径 + `:540` 落库值 | 0 |
| 14 | `test_profile_rejects_a_malformed_email_at_the_schema_layer`（:407） | `:507` → 422（`:526`/`:535` 都不执行） | 0 |
| 15 | `test_profile_local_tld_is_accepted_by_the_lenient_validator`（:416） | `:507` 对 `.local` 放行（与上一条成对，防止"顺手收紧"） | 0 |
| 16 | `test_profile_mixed_case_stored_email_is_not_a_conflict_under_binary_compare`（:422） | `:533` 与 `:535` 的比较语义是**同一套字节比较** ｜ **M-a 的唯一可能的洞** | 0 |
| 17 | `test_profile_is_put_only_so_patch_today_is_405`（:441） | 路由方法是 `@router.put`（`:513`）；PATCH → 405 | 0 |
| 18 | `test_profile_requires_a_body`（:451） | `Body(...)`（`:516`）→ 缺体 422 | 0 |
| 19 | `test_change_password_success_flips_the_hash_and_reports_the_fixed_message`（:458） | `:594` 命中 + `:607` 换哈希（库里前后不同）+ `:610` 形状 `{message}` +「密码修改成功」+ 旧口令 401/新口令 200 | 0 |
| 20 | `test_change_password_wrong_current_is_401_and_leaves_the_password_alone`（:488） | `:600` → 401 +「当前密码错误」，且原口令**还能用** | 0 |
| 21 | `test_change_password_refuses_the_same_password_but_only_after_verifying`（:507） | `:604` → 400 +「新密码不能与当前密码相同」，以及**顺序**（验密在前的另一形状：错的当前密码 → 401） | 0 |
| 22 | `test_change_password_weak_new_password_is_422_before_any_query`（:537） | `:571` 强度校验 → 422（`:594` 不执行） | 0 |
| 23 | `test_mfa_setup_returns_secret_and_otpauth_uri_with_the_same_secret_inside`（:552） | `:644` 命中 + `:672` 形状 `{secret, provisioning_uri, qr_code_url}` + URI 里出现同一个 secret | 0 |
| 24 | `test_mfa_setup_persists_an_encrypted_secret_and_does_not_enable_mfa`（:568） | `:653` 写的是**密文**（库里 ≠ 明文基址）且 `mfa_enabled` 仍 False | 0 |
| 25 | `test_mfa_setup_when_already_enabled_is_400`（:583） | `:649` → 400 +「MFA已启用，如需重新配置请先禁用」 | 0 |
| 26 | `test_mfa_enable_without_setup_is_400`（:594） | `:698` → 400 +「请先调用 /mfa/setup 生成密钥」 | 0 |
| 27 | `test_mfa_enable_code_shape_is_rejected_by_the_schema`（:602，×3） | `:621` 的 `pattern=^\d{6}$` → 422 | 0 |
| 28 | `test_mfa_enable_with_a_wrong_code_is_400_and_stays_disabled`（:610） | `:701` → 400 +「验证码错误」，且库里 `mfa_enabled` 仍 False | 0 |
| 29 | `test_mfa_enable_with_the_hotp_code_of_this_step_turns_mfa_on`（:624） | `:704/:706` → 200 `{message:"MFA已启用", mfa_enabled:true}` + 库里 True | 0 |
| 30 | `test_mfa_enable_is_idempotent_and_skips_the_code_check_when_already_enabled`（:640） | `:696` → 交窗口外的码也 200，响应与成功支**逐字相同** | 0 |
| 31 | `test_mfa_disable_with_wrong_password_is_401_and_keeps_mfa_enabled`（:659） | `:725` → 401 +「当前密码错误」，且 `mfa_enabled` 仍 True、`mfa_secret` 仍在 ｜ **M-c 的靶** | 0 |
| 32 | `test_mfa_disable_with_the_right_password_clears_both_columns`（:680） | `:728/:729` → 200 `{message:"MFA已禁用", mfa_enabled:false}` + 库里两字段都清 | 0 |
| 33 | `test_mfa_disable_on_an_never_enabled_account_still_reports_success`（:698） | `:725` 只看密码不看状态 | 0 |
| 34 | `test_mfa_verify_full_two_step_flow_returns_the_token_pair`（:731） | `:757` 命中 + `:800` 形状；并钉住第一段登录**不发** token（`:279` 的 `{mfa_required, mfa_token, user}`） | 0 |
| 35 | `test_mfa_verify_with_a_wrong_code_is_400`（:751） | `:765` → 400 +「验证码错误」 | 0 |
| 36 | `test_mfa_verify_after_the_mfa_was_turned_off_is_400`（:763） | `:762` → 400 +「该用户未启用MFA」（纯 HTTP 路径：发 token → disable → 用旧 token） | 0 |
| 37 | `test_mfa_verify_after_the_row_was_deleted_is_401`（:779） | `:760` 的 `not db_user` → 401 +「用户不存在或已禁用」 | 0 |
| 38 | `test_mfa_verify_after_the_account_was_disabled_is_the_same_401`（:794） | `:760` 的 `not db_user.is_active` → 同一句 | 0 |
| 39 | `test_mfa_verify_with_a_bogus_session_token_today_is_a_500_not_the_intended_401`（:806） | **反证**：`:748` 的 401 恒不可达，今天这个面是 500（§6-A） | 0 |
| 40 | `test_mfa_verify_ignores_the_authorization_header`（:837） | `verify` 的签名（`:736`）里没有 `get_current_user` —— 这正是 :757 的两支打得通、而另外六条打不通的原因 | 0 |

必做那七条（#5 #6 #7 #8 #9 #10 #11 → `:526 :535 :594 :644 :691 :720 :757`）**全部有断言**，
且除了 §5 列的那六支「查不到」之外，每条查询的**命中支 + 它决定的每个可观察出口**都钉到了文案级别。

---

## 3. 四步验证（原样命令 + 原样输出）

### 3.1 绿（全过）

跑在三发变异**全部还原之后**的交付状态上（同一条命令里先核了 auth.py 的 md5）：

```
$ cd /d/工作/audit && md5sum app/api/auth.py && "D:/工作/audit/.venv/Scripts/python.exe" -B -X utf8 -m pytest tests/test_auth_profile_and_mfa.py -q --no-header 2>&1 | tail -5
31bc2f98d696216425464908345ca9b9 *app/api/auth.py
..........                                                               [100%]

[N71 钉库] DATABASE_URL 已钉到一次性目录 C:\Users\admin\AppData\Local\Temp\audit_session_db_72xy2fo5 —— `.env` 里那条开发库路径决定不了测试连哪里
[N71 哨兵] CLEAN：D:\工作\audit\data\audit.db 会话首尾指纹一致（md5=e3bc3f69e50025fdcd4ce927bd4cdc18）
======================= 47 passed in 185.34s (0:03:05) ========================
```

同一份交付字节上此前还跑绿过一次（§3.3 的 M-a/M-b/M-c 重跑之间，`app/api/auth.py` 均为还原态）：

```
======================= 47 passed in 178.17s (0:02:58) ========================
```

测试文件自 `08:33:55`（最后一次改动是把 §2 那张表补进模块 docstring）之后没再动过，
所以上面两条绿都对应交付的那份字节。

### 3.2 这些用例跑在没被改过的代码上

```
$ cd /d/工作/audit && md5sum app/api/auth.py
31bc2f98d696216425464908345ca9b9 *app/api/auth.py

$ cd /d/工作/audit && git -c safe.directory='*' show HEAD:app/api/auth.py | md5sum
31bc2f98d696216425464908345ca9b9 *-

$ cd /d/工作/audit && git -c safe.directory='*' diff app/api/auth.py | wc -l
0

$ cd /d/工作/audit && git -c safe.directory='*' status --porcelain | grep -c "app/api/auth.py"
0
```

工作树里**别人**的改动一个都没碰到。但这台工作树是共享的，所以"已改文件数"在本票期间自己变过，
如实记下来（不是我动的）：

开工时（本票跑的第一条 `git status`）是 32 个：

```
$ cd /d/工作/audit && git -c safe.directory='*' status --porcelain | grep -c "^ M"
32
```

交付时是 34 个，多出来的两个是 `app/api/report_v2.py` 与 `scripts/fresh_checkout_known_reds.json`
（mtime 分别是 08:57:46、09:17:30，落在本票时间窗内，但本票从头到尾只对
`tests/test_auth_profile_and_mfa.py`、本报告、以及工作树外的 `$TEMP/r2_mut/*` 写过；
另一路会话在同一棵树上动的手）：

```
$ cd /d/工作/audit && git -c safe.directory='*' status --porcelain | grep -c "^ M"
34
$ cd /d/工作/audit && ls -l --time-style=full-iso app/api/report_v2.py scripts/fresh_checkout_known_reds.json tests/test_auth_profile_and_mfa.py
-rw-r--r-- 1 admin 197609 40046 2026-10-31 08:57:46.797365400 +0800 app/api/report_v2.py
-rw-r--r-- 1 admin 197609 14973 2026-10-31 09:17:30.558788000 +0800 scripts/fresh_checkout_known_reds.json
-rw-r--r-- 1 admin 197609 43809 2026-10-31 08:33:55.164969600 +0800 tests/test_auth_profile_and_mfa.py
$ cd /d/工作/audit && git -c safe.directory='*' status --porcelain | grep -E "test_auth_profile_and_mfa|R2_auth_characterization_report"
?? .superpowers/refactor/R2_auth_characterization_report.md
?? tests/test_auth_profile_and_mfa.py
$ cd /d/工作/audit && git -c safe.directory='*' status --porcelain tests/test_auth_self_service_faces.py
?? tests/test_auth_self_service_faces.py
```

（最后一行证明 §1 提到的那个同名主题文件是**未入册**的，不在 HEAD 的计数里。
`app/api/auth.py` 不在任何一个 `^ M` 名单里，`git diff` 0 行 —— 上面 §3.2 第一块那三条命令负责这一点。
另记一句免得控制者被绊：`cp` 回写会把 `app/api/auth.py` 的 mtime 刷成本票最后一次还原的时刻
（09:27:51），**字节与 md5 与 HEAD 一致**，简报要求的正是字节级核对，mtime 在这台机器上不可用。）

跑测试会写 `.pytest_cache/`，它在 `.gitignore:42` 里，不算工作树副作用（不是本票引入的未跟踪文件）：
`git check-ignore -v .pytest_cache` → `.gitignore:42:.pytest_cache/	.pytest_cache`。

### 3.3 变异三发

步骤：备份在工作树**外**（`cp app/api/auth.py /tmp/r2_mut/auth.py.orig`，
即 `C:\Users\admin\AppData\Local\Temp\r2_mut\auth.py.orig`，md5 与源文件同为 `31bc2f98…`），
替换走 `$TEMP/r2_mut/mutate.py`（锚点命中数必须恰好为 1，否则不落盘），
每发跑完立刻 `cp` 按字节写回并核对 md5。全程没有用 `git checkout/restore/stash/clean`。

**M-a** — 去掉 `:535` 那条的 `User.id != user_id`（简报期望"改邮箱成功那支红"）：

```
$ cd /d/工作/audit && "D:/工作/audit/.venv/Scripts/python.exe" -B -X utf8 "$TEMP/r2_mut/mutate.py" a && grep -n "User.email == body.email" app/api/auth.py | sed -n '2p' && "D:/工作/audit/.venv/Scripts/python.exe" -B -X utf8 -m pytest tests/test_auth_profile_and_mfa.py -q --no-header 2>&1 | tail -3
M-a 已应用 | md5 31bc2f98d696216425464908345ca9b9 -> 8e509501a64db8e712386968138be032
536:            select(User).where(User.email == body.email)
[N71 钉库] DATABASE_URL 已钉到一次性目录 C:\Users\admin\AppData\Local\Temp\audit_session_db_h1z4g1q2 —— `.env` 里那条开发库路径决定不了测试连哪里
[N71 哨兵] CLEAN：D:\工作\audit\data\audit.db 会话首尾指纹一致（md5=e3bc3f69e50025fdcd4ce927bd4cdc18）
======================= 47 passed in 178.31s (0:02:58) ========================
$ cp "$TEMP/r2_mut/auth.py.orig" app/api/auth.py && md5sum app/api/auth.py && git -c safe.directory='*' diff app/api/auth.py | wc -l
31bc2f98d696216425464908345ca9b9 *app/api/auth.py
0
```

> **没红。47 条全绿。** 这不是"断言写空了"，是**这个变异本身改不出任何可观察差别**（等价变异）。
> 论证 + 直接证据在 §4 —— 简报说的"改不动的写为什么改不动"走的是这一条。

**M-b** — `:535` 的比对值改成 `body.email + "x"`（等于永远查不到冲突；期望 409 那支红）：

```
$ cd /d/工作/audit && "D:/工作/audit/.venv/Scripts/python.exe" -B -X utf8 "$TEMP/r2_mut/mutate.py" b && md5sum app/api/auth.py && grep -n 'body.email + "x"' app/api/auth.py && "D:/工作/audit/.venv/Scripts/python.exe" -B -X utf8 -m pytest tests/test_auth_profile_and_mfa.py -q --no-header 2>&1 | grep -E "^FAILED|^ERROR    audit.error_boundary|passed|failed"
M-b 已应用 | md5 31bc2f98d696216425464908345ca9b9 -> c6516ba427cc8db11306fa5cda8f62bd
c6516ba427cc8db11306fa5cda8f62bd *app/api/auth.py
536:            select(User).where(User.email == body.email + "x", User.id != user_id)
2026-10-31 09:12:48,999 [ERROR] audit.vector [-]: Vector store init failed → 显式不可用（search/写入返回 503，不再伪装成空结果）: ModuleNotFoundError: No module named 'chromadb' | persist_dir=C:\Users\admin\AppData\Local\Temp\audit_test_4pa1fbky\chroma
ERROR    audit.vector:store.py:447 Vector store init failed → 显式不可用（search/写入返回 503，不再伪装成空结果）: ModuleNotFoundError: No module named 'chromadb' | persist_dir=C:\Users\admin\AppData\Local\Temp\audit_test_4pa1fbky\chroma
2026-10-31 09:12:51,393 [ERROR] audit.error_boundary [d97cb9c9-3dcd-4430-a3c3-601597965e53]: [ERROR] [ErrorBoundary] 未捕获异常: rid=d97cb9c9-3dcd-4430-a3c3-601597965e53 path=/api/v1/auth/profile type=IntegrityError err=(sqlite3.IntegrityError) UNIQUE constraint failed: users.email
ERROR    audit.error_boundary:error_boundary.py:74 [ERROR] [ErrorBoundary] 未捕获异常: rid=d97cb9c9-3dcd-4430-a3c3-601597965e53 path=/api/v1/auth/profile type=IntegrityError err=(sqlite3.IntegrityError) UNIQUE constraint failed: users.email
FAILED tests/test_auth_profile_and_mfa.py::test_profile_email_taken_by_another_user_is_409
================== 1 failed, 46 passed in 185.64s (0:03:05) ===================
$ cd /d/工作/audit && cp "$TEMP/r2_mut/auth.py.orig" app/api/auth.py && md5sum app/api/auth.py
31bc2f98d696216425464908345ca9b9 *app/api/auth.py
```

> 打死的正是 §2 第 9 行那条。失效方式：冲突查询查不到 → 走到 `:540` 赋值 → flush 撞
> `users.email` 的 UNIQUE 约束 → 500，于是"今天该 409"那条断言当场红。

**M-c** — `:720`（mfa/disable）之后把 `if not verify_password(...)` 的取反去掉（期望 401 那支红）：

```
$ cd /d/工作/audit && "D:/工作/audit/.venv/Scripts/python.exe" -B -X utf8 "$TEMP/r2_mut/mutate.py" c && git -c safe.directory='*' diff -- app/api/auth.py | head -12 && "D:/工作/audit/.venv/Scripts/python.exe" -B -X utf8 -m pytest tests/test_auth_profile_and_mfa.py -q --no-header 2>&1 | grep -E "^FAILED|passed in|failed in" && cp "$TEMP/r2_mut/auth.py.orig" app/api/auth.py && md5sum app/api/auth.py && git -c safe.directory='*' diff app/api/auth.py | wc -l
M-c 已应用 | md5 31bc2f98d696216425464908345ca9b9 -> e5c775dc5120e68faf4bb8b9da80f162
diff --git a/app/api/auth.py b/app/api/auth.py
index 1a620dd..285f6a8 100644
--- a/app/api/auth.py
+++ b/app/api/auth.py
@@ -722,7 +722,7 @@ async def mfa_disable(
     )).scalar_one_or_none()
     if not db_user:
         raise HTTPException(404, "用户不存在")
-    if not verify_password(body.current_password, db_user.hashed_password):
+    if verify_password(body.current_password, db_user.hashed_password):
         logger.warning("MFA禁用失败 - 密码错误: user_id=%s", user_id)
         raise HTTPException(401, "当前密码错误")
FAILED tests/test_auth_profile_and_mfa.py::test_mfa_disable_with_wrong_password_is_401_and_keeps_mfa_enabled
FAILED tests/test_auth_profile_and_mfa.py::test_mfa_disable_with_the_right_password_clears_both_columns
FAILED tests/test_auth_profile_and_mfa.py::test_mfa_disable_on_an_never_enabled_account_still_reports_success
FAILED tests/test_auth_profile_and_mfa.py::test_mfa_verify_after_the_mfa_was_turned_off_is_400
================== 4 failed, 43 passed in 180.77s (0:03:00) ===================
31bc2f98d696216425464908345ca9b9 *app/api/auth.py
0
```

> 靶条（§2 第 31 行）红了，另外三条是**同一个门的连带**：取反一去掉，"密码对"也变成 401，
> 所以 32/33/36（都经由 disable 成功那支）一起红。这说明这堵门被断在**四个**位置上，不是只断了一处。

三发汇总（第 4 列是简报要的"被打红的那条用例名"）：

| 变异 | 落盘后 md5 | rc | 被打红的用例 |
|---|---|---|---|
| M-a | `8e509501a64db8e712386968138be032` | 0（47 passed） | **无** —— 等价变异，见 §4 |
| M-b | `c6516ba427cc8db11306fa5cda8f62bd` | 1（1 failed / 46 passed） | `test_profile_email_taken_by_another_user_is_409` |
| M-c | `e5c775dc5120e68faf4bb8b9da80f162` | 1（4 failed / 43 passed） | `test_mfa_disable_with_wrong_password_is_401_and_keeps_mfa_enabled`（+ 3 条连带：`…_with_the_right_password_clears_both_columns`、`…_on_an_never_enabled_account_still_reports_success`、`test_mfa_verify_after_the_mfa_was_turned_off_is_400`） |
| 还原后 | `31bc2f98d696216425464908345ca9b9`（= HEAD） | 0（47 passed） | — |

### 3.4 ruff

```
$ cd /d/工作/audit && "D:/工作/audit/.venv/Scripts/python.exe" -B -X utf8 -m ruff check tests/test_auth_profile_and_mfa.py; echo $?
All checks passed!
0
```

---

## 4. M-a 打不死：为什么（等价变异，不是空断言）

简报期望"去掉 `User.id != user_id` ⇒ 改邮箱成功那支红"。实测 47 全绿。原因是**三条约束叠在一起，
让这个谓词在能走到它的所有输入上恒不改变结果**：

1. `:533` 的前门：`if body.email is not None and body.email != db_user.email:` —— Python 的字节比较。
2. `:535` 的查询：`WHERE email = :email` —— SQLite 对 `TEXT` 默认 **BINARY 排序**，也是字节比较；
   `users.email` 建表时没有 `COLLATE NOCASE`（证据一、证据二）。
3. `UNIQUE (email)`（证据一的建表语句里）—— 同一时刻最多一行能匹配 `email = :email`。

于是进到查询时，"可能匹配 `email = body.email` 的那一行恰好是 `db_user` 自己"要求
`db_user.email == body.email`，而那正好被 ① 排除。前后两个比较**同语义** ⇒ `id != user_id` 无从生效。

证据一：`users` 的建表形状（`create_all` 用的就是这个；测试库是 `isolated_settings` + dev/test 模式的
`Database.init()` → `app/infrastructure/database.py:119 create_all`，不是 alembic）：

```
$ cd /d/工作/audit && "D:/工作/audit/.venv/Scripts/python.exe" -B -X utf8 -c "
from sqlalchemy.dialects import sqlite
from sqlalchemy.schema import CreateTable
from app.infrastructure.models import User
print(CreateTable(User.__table__).compile(dialect=sqlite.dialect()))
"
CREATE TABLE users (
	id VARCHAR(36) NOT NULL,
	username VARCHAR(100) NOT NULL,
	email VARCHAR(255) NOT NULL,
	hashed_password VARCHAR(255) NOT NULL,
	role VARCHAR(20) NOT NULL,
	is_active BOOLEAN NOT NULL,
	mfa_secret VARCHAR(64),
	mfa_enabled BOOLEAN NOT NULL,
	last_login DATETIME,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	UNIQUE (email)
)
```
（没有 `COLLATE NOCASE`；`email` 带 `UNIQUE`。）

证据二：SQLite 的 `=` 就是字节比较（同一条列值，大小写不同就不等）：

```
$ cd /d/工作/audit && "D:/工作/audit/.venv/Scripts/python.exe" -B -X utf8 -c '
import sqlite3
con = sqlite3.connect(":memory:")
con.execute("create table t (id text primary key, email text unique)")
con.execute("insert into t values (?, ?)", ("1", "Foo@Bar.TEST"))
print("stored  = Foo@Bar.TEST")
for probe in ("Foo@Bar.TEST", "foo@bar.test"):
    n = con.execute("select count(*) from t where email = ?", (probe,)).fetchone()[0]
    print("WHERE email =", probe, "->", n, "行")
'
stored  = Foo@Bar.TEST
WHERE email = Foo@Bar.TEST -> 1 行
WHERE email = foo@bar.test -> 0 行
```

唯一可能的洞是"库里存的是大写邮箱、交的是小写形式"（①不等、②若排序不敏感则相等）。
我把这条**写成了用例**（`test_profile_mixed_case_stored_email_is_not_a_conflict_under_binary_compare`，
:422，`_write_user(uid, email="Legacy.Mail@Example.TEST")` 之后交 `legacy.mail@example.test`），
并在 **M-a 仍在位**时单跑它：

```
$ md5sum app/api/auth.py
8e509501a64db8e712386968138be032 *app/api/auth.py        # ← M-a 在位
$ "D:/工作/audit/.venv/Scripts/python.exe" -B -X utf8 -m pytest "tests/test_auth_profile_and_mfa.py::test_profile_mixed_case_stored_email_is_not_a_conflict_under_binary_compare" -q --no-header 2>&1 | tail -2
============================== 1 passed in 5.33s ==============================
```

另一侧（重交自己已有的邮箱）也绿：`:533` 的前门直接把查询跳过去，所以"自撞"根本进不到 `:535`
（用例 :364，随 47 条一起绿）。

**对第七刀的实际意义**（这才是这条发现的用处）：`User.id != user_id` 是**防御性谓词**，
今天的 HTTP 面上没有任何输入能让它改变结果。下沉时可以原样搬过去，也可以就这一条单独问一句
"要不要留" —— 但**别把它当成"移动后行为不变"的证据**：行为不变是三条约束给的，不是这条谓词给的。

---

## 5. 未钉住的分支（行号 → 试过什么路径 → 为什么进不去）

| auth.py 的行 | 那一支是什么 | 试过什么路径（都是真请求，不是推理） | 为什么进不去 |
|---|---|---|---|
| `:400` | `/auth/me` 的 `not db_user` → 401「用户不存在」 | 注册用户→拿 token→SQL 删该行→`GET /auth/me` | 走到的是 `deps.py:151` 的 401「账号不存在或已被删除」。`get_current_user`（`deps.py:144 session.get(User, …)`）在同一请求里**先**查了库，行不在就收尾，端点里那条 `select` 不执行。用例 :268 的 `me` 参数 |
| `:529` | `PUT /auth/profile` 的 404「用户不存在」 | 同上 → `PUT /auth/profile {"email": …}` | 同一扇门 |
| `:597` | `POST /auth/change-password` 的 404 | 同上 → `POST` 带合法强度新密码 | 同一扇门 |
| `:647` | `POST /auth/mfa/setup` 的 404 | 同上 → `POST /auth/mfa/setup` | 同一扇门 |
| `:694` | `POST /auth/mfa/enable` 的 404 | 同上 → `POST /auth/mfa/enable {"code":"123456"}` | 同一扇门 |
| `:723` | `POST /auth/mfa/disable` 的 404 | 同上 → `POST /auth/mfa/disable {"current_password": …}` | 同一扇门 |
| `:748` | `/mfa/verify` 的 401「MFA验证会话已过期，请重新登录」 | `mfa_token` 交 `"not-a-real-mfa-token"`（不是合法 JWT，`decode_token` 抛 `JWTError(JWSError('Not enough segments'))`） | 不是可达面：`except` 里 `:747` 那行日志先抛 `TypeError`，请求以 **500** 收尾（§6-A、用例 :806 钉的就是这个 500）。那行日志的格式串与 token 内容无关，所以进到该 `except` 的**任何**异常都撞同一处 —— 过期 token / 类型不对的 token 没单独试，因为没有一种能绕开这行日志 |
| `:751` | `/mfa/verify` 的 401「无效的MFA验证会话」（payload 没 `sub`） | 只能靠 `create_mfa_temp_token` 之外的方式铸一个"有 `type=mfa_pending` 但没有 `sub`"的 token | 产品自己不会发这种 token（`security.py:228` 恒写 `sub`）。铸它属于"在测试里塞新代码把分支造出来"，简报禁止；而且它落在 `:757` 查询**之前**，与这条查询点无关。不钉 |
| `:755` | `/mfa/verify` 的 401「无效的MFA验证会话」（`to_uuid_str` ValueError） | 同上：要铸一个 `sub` 不是 UUID 的 mfa_pending token | 同上，不钉 |
| `:535` 的 `User.id != user_id` | 谓词本身（M-a 的靶） | 三种形状：重交自己的邮箱（跳不进查询）、库里大写交小写（字节比较不等）、别人占着该邮箱（那一支 `:538` 已钉） | **等价变异**，见 §4。已把唯一可能的洞写成用例 :422 |
| `:233` / `:240` | 假 bcrypt 与 `login_failed` 链上留痕 | —— | 从响应面上不可观察（耗时不是断言）。链上那几行由 `tests/test_chain_failure_trail.py:76-86` 在 HEAD 断着，本文件不重复 |
| `:262` | 登录时 `not user.is_active` → 403「账户已被禁用」 | —— | **HEAD 已覆盖**：`tests/test_chain_failure_trail.py:91` `test_disabled_account_attempt_is_recorded_as_403`。按简报"已经断到的别重复写"，不写 |
| `:246` | 登录时密码错 → 401（同一个查询的命中支） | —— | HEAD 已覆盖状态码：`tests/test_api_smoke.py:54-58`、`tests/test_chain_failure_trail.py:50-57`；文案那半 0 命中，本文件也没补它（不属于要钉的 11 条里的"新支"），列在此处备查 |

需要说明的一点：上面六条「404/401 查不到」我**只**用"删行"这一种构造试过（外加 profile 那条的
`is_active=False` 一种）。剩下的理论可能是"同一请求内 deps 用 `get_db`、端点用 `get_db_transaction`
（两个 session），那行在两次查库之间被**另一个连接**删掉"——那是竞态，单请求打不出来，
也不是下沉前后要保证的行为。所以我把它归到"进不去"，而不是"没试"。

---

## 6. 顺手量出来的两处现状（本票一律**没改**，断言按现状写）

### A. `/auth/mfa/verify` 的"token 无效"那一支今天是 **500**，不是代码里写的 401

链子：`app/api/auth.py:747 logger.warning("MFA验证失败 - 无效临时token: %s", e)`
→ `app/core/logging.py:190 SensitiveDataFilter.filter` 对 `record.msg` **原地**跑
`scrub_sensitive()`，`_VALUE_PATTERN`（`logging.py:154`）把 `token: %s` 里的 `%s` 当"敏感值"替成
`***REDACTED***`，而 `record.args` 还留着那一个参数
→ 渲染时 `msg % args` 抛 `TypeError: not all arguments converted during string formatting`
→ `app/middleware/error_boundary.py` 兜底成 500。

响应与日志原文（本票第一版按 401 断，所以当场红 —— 这就是"跑一遍看，别猜"跑出来的）：

```
E   AssertionError: {"code":500,"message":"服务暂时不可用,请稍后重试","data":null,"request_id":"43c68659-6e72-4b2e-bb5c-8b8d023cf7f2","error_type":"TypeError","timestamp":"2026-10-30T23:42:07.601869+00:00","debug_traceback":"Traceback (most recent call last):\n  File \"D:\\工作\\audit\\.venv\\Lib\\site-packages\\starlette\\middlewar
E   assert 500 == 401
```

```
Message: 'MFA验证失败 - 无效临时token: ***REDACTED***'
Arguments: (JWTError(JWSError('Not enough segments')),)
WARNING  audit.error_boundary:error_boundary.py:69 [WARN] [ErrorBoundary] 已知异常: rid=53a883ba-a563-4dab-95b4-579539b14c5a path=/api/v1/auth/mfa/verify type=TypeError err=not all arguments converted during string formatting
```

独立旁证：另一个会话留下的 `tests/test_auth_self_service_faces.py::test_mfa_verify_rejects_a_bogus_session_token`
（断 401）在同一条 `app/api/auth.py` 上以同一个形状红（那是那次跑的两条红，`grep -E "^E +(assert|AssertionError)"`
把两条都留下了：**前两行**是它的另一条红 —— 链上 `audit_events` 行数从 1 变 3，与本节说的 500 无关；
**后两行**才是同一个 500）：

```
E   AssertionError: 改密写进了链（1 -> 3）：这条断言要改成'链上必须看得见'
E   assert 3 == 1
E   AssertionError: {"code":500,"message":"服务暂时不可用,请稍后重试","data":null,"request_id":"1a6386b2-4576-41c6-8a79-9a5d8684a18c","error_type":"TypeError","timestamp":"2026-10-31T01:05:53.868228+00:00","debug_traceback":"Traceba
E   assert 500 == 401
```

影响面（不在本票范围，另开一票）：`"{敏感词}: %s"` 这个日志形状会把**任何**走到该 `except` 的请求打成 500；
`:748` 那句 401 恒不可达。修法落地后，用例 :806 要连着改成 401 +「MFA验证会话已过期，请重新登录」。

### B. 简报的表写 `PATCH /auth/profile`，代码里是 `PUT`

`app/api/auth.py:513` 是 `@router.put("/profile")`，没有 PATCH 别名（全仓 `grep` 只有这一处 profile 路由；
另一处 `/profile` 在 `app/api/data_collection.py:268`，是 GET、不同前缀）。
今天对 `/api/v1/auth/profile` 发 PATCH 得 **405**（用例 :441 钉住）。
第七刀动这条时，**方法是契约的一部分**：要改方法就是契约变化，得单独一票，不能混在"下沉查询"里。

### C. 记一笔断言里踩到的顺序（不是 bug，是下沉时容易碰的形状）

`:571` 的密码强度校验跑在路由之前，所以"当前密码对不对"根本不参与 ——
交一个不含大写的 `new_password` 得到 422 而不是 401：

```
E   AssertionError: {"code":422,"message":"请求参数验证失败","data":[{"field":"body.new_password","message":"Value error, 密码必须包含至少 1 个大写字母","type":"value_error"}],"request_id":"da1571b3-c24f-4d6d-b706-92a3ddb55e90"}
E   assert 422 == 401
```

用例 :507 因此把第二个请求的口令挑成 `"Definitely-Wrong-1!"`（含大写），让 `:600 → :604` 的**顺序**
真的被走到；422 那一面单独由 :537 钉。

---

## 7. 结论

**够格当第七刀的前置裁判，但带一条明文例外。**

- 必做的七条查询点（`:526 :535 :594 :644 :691 :720 :757`）现在每一条都有**能被打红**的断言：
  命中支、它决定的每个可观察出口、状态码与中文文案、响应键集合、以及"响应说的话库里真落了"的读回，
  全部断到；M-b、M-c 各自当场把靶条打死（一发 1 红、一发 4 红），证明这些断言不是装饰。
- 六条「by id 查不到 → 404/401」在 HTTP 面上**恒不可达**（被 `deps.get_current_user` 的查库挡在前面），
  §5 逐条给了试过的路径与原因，并用 `:268` 的参数化把那六张"外层真实脸"钉住 ——
  下沉时**不许**把这六支当成"行为要保留的分支"去复刻，也不许为了它们塞新代码。
- `:757` 是七条里唯一"查不到"打得通的（它自己验签、不过 deps），所以它的 401 两支都真钉上了。
- 唯一一条例外：`M-a` 是等价变异（§4 给了两条独立证据 + 把唯一的洞写成用例 :422）。
  第七刀下沉 `:535` 时，"移动前后行为一致"这件事**不能**拿 M-a 不红来证明 —— 它本来就不该红。
- 另外两处现状（§6-A 的 500 bug、§6-B 的 PATCH/PUT 口径）本票一律没改代码，
  按简报口径"觉得是 bug 写在注释里、断言按现状写"，改它们要另开一票。
