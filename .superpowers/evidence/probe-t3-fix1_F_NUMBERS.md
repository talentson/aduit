# HUSH Task 3 修复轮 1 / WI-5 —— 发现编号迁移表（R-H10：本轮新占的号迁到 20 段）

方向由控制器裁定（`progress.md` 的 R-H10）：**本轮新占的号迁到 20 段（F-20 起），不动计划预登记的号**
（它们的原主还在后面的任务里）。本表是可 grep 的对照表，同一份内容也抄进
`.superpowers/sdd/2026-10-21-human-use-simulation/task-3-report.md` 的「修复轮 1 / WI-5」一节。

grep 姿势（自检命令；**注意 `UTF-8` 会假命中 `F-8`，所以要带左边界**）：

```
grep -rnE "(^|[^T])\bF-(5|6|8|9)\b" scripts/run_human_journey.py scripts/hush_client.py \
    scripts/hush_server.py tests/test_human_journey_findings.py tests/test_hush_executor.py \
    tests/test_hush_server.py tests/test_scripts_importable.py
```

brief 给的原始自检命令是 `grep -rn "F-5\b\|F-6\b\|F-8\b\|F-9\b" scripts/ tests/`；它有两个已知噪声：
(1) `UTF-8` 里含 `F-8`；(2) 全仓 `tests/` 里 `F-5` 还属于**别的计划**的历史评审号
（`tests/test_bid_review_artifact_endpoints.py`、`tests/test_parse_offload.py` 的 `F-5.x`），
都不是本轮的发现、也不在本轮改动面上。上面的命令把这两类排掉。

## 迁移表（旧号 → 新号 → 引用它的位置）

| 旧 | 新 | 这条发现是什么 | 引用点（改后） |
| --- | --- | --- | --- |
| F-5 | **F-20** | `GET /api/v1/documents/` 列表项的 `project_id` 是硬编码空串（`app/api/document.py:701`），而前端 `documents.ts:75` 按它过滤 → 真人上传后在项目页看不见自己的文件；同一号也用于"池里根本没有这份文档"那一支 | `scripts/run_human_journey.py:536`（注释）、`:618`、`:621`（台账原文两行）；`tests/test_human_journey_findings.py:330`（`_FakeApp` 形状注释）、`:558`、`:603`、`:604`、`:611`（参数化 `expect` 串）、`:1090`（I-3 判据里引用那条假发现原文） |
| F-6 | **F-21** | `GET /documents/project/{id}` 把**整个 upload_dir** 列为兜底搜索目录（`app/api/document.py:1177-1180`）→ 一个不存在的项目 id 也看得见同一份文档，"按项目隔离"是装饰 | `scripts/run_human_journey.py:536`、`:558`、`:562`（对照组 docstring）、`:609`（台账原文）；`tests/test_human_journey_findings.py:558`、`:570`、`:602`（参数化 `expect`）、`:611`、`:768`、`:776`、`:788`（WI-4 三条判据） |
| F-8（角色那一支） | **F-22** | "同一份 token 换个人名读回同一角色"是 j1 断"两个人"的理由（本轮实测**不成立**，j1 绿；这个号留着是给"哪天它成立了"开单的把手） | `scripts/run_human_journey.py:398`（j1 docstring） |
| F-8（空心判据那一支） | **F-23** | `tests/test_scripts_importable.py` 的在役清单**恒真断言**（旧写法把 `EXPECTED` 从 `IN_SERVICE` 现推，摘掉一项不会红），本轮修成手抄字面量 | `tests/test_scripts_importable.py:67` |
| F-9 | **F-24** | "HTTP 200 ≠ 业务成功"那一族信封（`{code:-1}` / 不是 JSON / `data` 形状认不出来），由 `unwrap()` 顶成 `EnvelopeError` | `tests/test_human_journey_findings.py:1016`（分组标题） |

### F-8 为什么拆成两个号

旧提交在**同一份改动面**里把 `F-8` 用了两次指两件不同的事（评审 I-6 的实测：
`run_human_journey.py` 的"同一 token 换人读回是 F-8 级的病" vs
`test_scripts_importable.py` 的"F-8（HUSH Task 3 发现的空心判据，本轮修）"）。
迁到 20 段时**不能**仍然共用一个号，否则 KNOWN_GAPS 入册后一行对应两件事，
计划里 F-8 的原主（Task 6"无鉴权却 2xx 的域"）更找不到自己的号。故 角色 → F-22、空心判据 → F-23。

## 不迁的号，以及为什么不迁

| 号 | 归属 | 为什么留在原位 |
| --- | --- | --- |
| F-1 | 计划**指定给 Task 3**（`plan:846/911/1096/1134/1767`），= N62 缺省口令轮转 | 不是"本轮新占"，是计划自己分的号；迁它反而与计划正文失联 |
| F-2 | Task 2 复审结转的 N-2（日志尾部脱敏表少一次性 `SECRET_KEY`），本轮修 | 计划里**没有** F-2 这个预登记号（`grep` 计划全文 F 号 = 1/3/4/5/6/7/8/9），无冲突；且它不是产品缺陷、不入 KNOWN_GAPS（报告 §6 已写明）。用例名 `test_f2_*` 一并留着，改它零收益、 churn 大 |
| F-3 | 计划**指定给 Task 3**（`plan:1004`），演示账号口令是源码字面量 | 同 F-1 |
| F-4 | 计划**指定给 Task 3**（`plan:1073`，原假设".txt 不在白名单"已被实测否证并换成实测形状） | 同 F-1；注意换形状之后它指的是"上传端点没有 `project_id` 形参" |
| F-5 / F-6 / F-7 / F-8 / F-9 | **计划预登记给 Task 4 / Task 5 / Task 6 / Task 8**（`plan:1145/1153/1196/1209`、`:1328/1335`、`:1482`、`:1732`） | 本轮**不许动**它们的原意。本轮原先占用它们的那 5 处引用已全部迁到 20 段，所以这四个号现在在 HUSH 的 Task 3 改动面上**无人引用**，后面四个任务可以照计划认领 |
| F-10 | `progress.md` 预检表里"证据改由 F-10 提供" | 不是本轮的号，未触碰 |

## 与 `docs/KNOWN_GAPS.md` 的关系（R-H9）

本轮**没有**动 `docs/KNOWN_GAPS.md`（那台文件正被另一个会话改，R-H9）。要入册的四行草稿在
`task-3-report.md` §6，本轮已按本表把号改好，收尾闸抄的时候请用新号。
