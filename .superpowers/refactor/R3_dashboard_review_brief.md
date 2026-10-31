# 复审 R1：首页假数据的修复（提交 `e594077`）够不够，以及**同一页上还留着几个同族的说谎**

你是独立评审，不是来确认的。控制者（我）自己写的实现，所以要你用**证伪**的姿态读。
仓库 `D:\工作\audit`，Windows，前端在 `frontend/`。

## 背景一句话

`frontend/src/modules/dashboard/pages/Dashboard.tsx` 以前在展示层造数据：
「审计问题列表」用 `summary.evidences.pending` 现造假行（`severity` 按行号、`confidence` 用
`Math.random()`），「实时运行指标」四张卡里三张读数没有来源（平均响应时间=常数 0.15）。
`e594077` 声称把这两处改成只渲染 `GET /api/v1/findings` 的真实行 + 三张有来源的计数卡，
并新增 `frontend/src/modules/dashboard/pages/Dashboard.test.tsx`（5 条）当裁判。

## 必须回答的五个问题（逐条给证据，不接受"看起来没问题"）

1. **把这张页面上渲染出来的每一个数字/标签列一遍，逐个说出它来自哪个字段。**
   凡是说不出来源、或者来源与标签不是一回事的，就是这次没修掉的同族说谎。
   特别检查这几处（不许跳过，逐条给出"是/不是谎言 + 证据"）：
   - `systemHealth` 那张卡的三行 —— `status: 'healthy'` 是**谁**判的？`components` 里的
     「数据库」「缓存服务」有没有真的被探测过，还是只要 `/dashboard/summary` 返回了就写 healthy？
   - KPI 四张卡的 `trend: 'up'` 与 `change: 0` —— `trend` 这个字段在组件里画出来是什么？
     一条恒为"up"、change 恒为 0 的趋势是不是在说一件没发生过的事？
   - `pagination` 的 `total`：现在写的是后端给的 `total`，而这一页只取 `limit=10`
     （`app/api/findings.py:103` 的 `list` 是 `limit` 而不是 offset/page）——
     分页控件因此会不会显示"共 500 条、第 2 页"而第 2 页永远点不出东西？
   - `detected_date` ← `created_at`：列名"检出日期"与"入库时间"是不是同一件事？
   - `category` ← `kind`（英文 token，如 `collusion`）直接进表，表头写「分类」，
     中文语境下这是不是可读性问题（不是说谎，说清区别即可）。
2. **删掉 `Issue.confidence` / `Issue.audit_target` 之后，还有谁在读这两个字段？**
   `git grep -n "confidence\|audit_target" -- frontend/src` 自己跑；`DashboardIssuesTableResponse`
   这类只声明不使用的类型有没有变成说谎的插座。
3. **那份新测试能不能分辨真假？** 自己重跑控制者做过的那一步：
   把 `Dashboard.tsx` 临时换回 `git show e594077^:frontend/src/modules/dashboard/pages/Dashboard.tsx`
   （**用 `cp` 备份 + 按字节写回 + 核对 md5，禁止 `git checkout/restore/stash`** ——
   工作树里有另一个会话的未提交改动），5 条应当全红且**红在正确的地方**；
   换回后再跑一遍应当全绿。如果你发现某一条在两个版本下都绿（或都红），点名它是空断言。
   另外：`npm run test` 之外，`tsc --noEmit` 与 `eslint` 也要各跑一次并贴 rc。
4. **后端契约核对**：新 `frontend/src/api/findings.ts` 声明的字段与
   `app/api/findings.py:_serialize` 的投影是否一一对得上（逐字段比，别比总数）。
   `total` 这个字段在 `{...body.data, ...body.meta}` 的拦截器形状下取到的是什么
   （`frontend/src/api/client.ts:126-156`）。
5. **这一票有没有把别处改坏**：`frontend/src/types/index.ts` 改了 `Issue`，
   整仓 `vitest run`（基线：8 files / 91 passed / 1 skipped）与 `npm run build`
   （或 `build:strict`）各自结果贴出来。

## 交付

`.superpowers/refactor/R3_dashboard_review_R1.md`：五个问题逐条"结论 / 反例 / 非你产生的证据 / 处置建议"。
每条数值后面跟着你跑过的命令与原样输出（中文输出别转写）。
发现要修的按严重度排序，并说明**这一票该现在修**还是**另开一票**。
不要改任何代码。
