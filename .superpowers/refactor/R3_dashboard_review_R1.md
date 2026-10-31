# 复审 R1 · 首页假数据（提交 `e594077`）—— 独立证伪报告

评审人：独立评审（非实现者）。姿态：证伪。
仓库：`D:\工作\audit`，评审对象 `e59407782b727f481224befa886775e201a7dd00`（下称 e594077）。
brief：`.superpowers/refactor/R3_dashboard_review_brief.md`。

## 0. 完整性声明（先自证没动手）

我没有修改任何代码。唯一写入的文件是本报告。题 3 要求的临时换文件用 `cp` 完成，已按字节写回并核对 md5：

```
$ cd "D:\工作\audit\frontend\src\modules\dashboard\pages" && md5sum Dashboard.tsx Dashboard.test.tsx && echo "---BYTES---" && wc -c Dashboard.tsx && echo "---CRLF CHECK---" && file Dashboard.tsx
6859b0405ff94673f9a379a6ef4d9d8c *Dashboard.tsx
af05e7031b9870bda7f27a8d7c19314c *Dashboard.test.tsx
---BYTES---
23901 Dashboard.tsx
---CRLF CHECK---
Dashboard.tsx: JavaScript source, Unicode text, UTF-8 text, with CRLF line terminators
```

```
$ cd "D:\工作\audit\frontend\src\modules\dashboard\pages" && cp /tmp/Dashboard.tsx.bak_e594077md Dashboard.tsx && echo "--- restored, md5: ---" && md5sum Dashboard.tsx
6859b0405ff94673f9a379a6ef4d9d8c *Dashboard.tsx
```

```
$ cd "D:\工作\audit\frontend\src\modules\dashboard\pages" && md5sum Dashboard.tsx Dashboard.test.tsx && cd "D:\工作\audit" && git status --porcelain -- frontend && echo "(frontend clean)"
6859b0405ff94673f9a379a6ef4d9d8c *Dashboard.tsx
af05e7031b9870bda7f27a8d7c19314c *Dashboard.test.tsx
(frontend clean)
```

`git status --porcelain -- frontend` 全程无输出 ⇒ 整个评审期间 `frontend/` 相对 HEAD 无改动（换进去又换回来，字节一致）。未使用 `git checkout/restore/stash/add/commit/clean`。未运行任何 Python 测试套件，未碰 `tests/test_auth_profile_and_mfa.py`。

---

## 1. 页面逐数字 / 逐标签清点

口径：`frontend/src/modules/dashboard/pages/Dashboard.tsx`（e594077 后、当前工作树）实际渲染出来的每一个数字与标签，逐个说出它来自哪个字段；判定"标签与来源是不是一回事"。
后端来源逐条给 `文件:行`。

### 1.1 KPI 四张卡（`:120-126` 兜底分支 / `:132-139` 主分支，渲染在 `:362-390`）

| 渲染出的东西 | 取值表达式（行） | 真实来源 | 标签与来源是否一回事 |
|---|---|---|---|
| 「项目总数」+ 数 | `summary.projects?.total`（`:134`） | `app/api/dashboard.py:100-106`（`get_core_counts`/`feed.project_total` = `COUNT(Project.id)`） | ✅ 是 |
| 「进行中项目」+ 数 | `summary.projects?.active`（`:135`） | `app/api/dashboard.py:104` + `dashboard_feed.py:project_active`（`COUNT … WHERE status='in_progress'`） | ✅ 是 |
| 「证据总量」+ 数 | `summary.evidences?.total`（`:136`） | `app/api/dashboard.py:117-123`（`COUNT(Evidence.id)`） | ✅ 是 |
| 「知识库条目」+ 数 | `summary.knowledge?.total`（`:137`） | `app/api/dashboard.py:134` | ✅ 是 |
| **每张卡第三行的 `↑` + `0%` + `较上月`** | 硬编码 `trend: 'up', change: 0`（`:121-124`、`:134-137`），渲染在 `:373-377` | **无来源** | ❌ **谎**（见 1.1a） |
| 兜底分支「待审项目」+ 数 | `stats.pending_reviews`（`:124`） | `app/api/audit.py:449,460` = `COUNT(Evidence.id) WHERE status='pending'` | ❌ **谎（潜伏）**：数的是"证据"，标签写"项目"。只在 `/dashboard/summary` 失败而 `/projects/stats` 成功时露出 |

#### 1.1a 裁定：`trend: 'up'` + `change: 0` **是谎言**

`:373-377` 的 JSX 就是"把这条谎说出来"的地方（`Dashboard.tsx`）：

```
373	                          <div className={`${styles.kpiChange} ${styles[card.trend!]}`}>
374	                            {card.trend === 'up' ? <RiseOutlined /> : <FallOutlined />}
375	                            <span>{Math.abs(card.change ?? 0)}%</span>
376	                            <Text type="secondary" className={styles.kpiChangeText}>较上月</Text>
377	                          </div>
```

`trend` 画出来是一个上升箭头图标，`change: 0` 画出来是字符串 `0%`，后面钉死一句「较上月」。所以每张 KPI 卡的第三行读作 **"较上月 ↑ 0%"**。
实测渲染（题 3 全量 DOM dump 抓取命令见 §3.3；这段 JSX 在 e594077 里没被改动，见 §3.4）。`/tmp/swap_red_full.log` 第 238-250 行原文：

```
$ grep -n "" /tmp/swap_red_full.log | sed -n '238,250p'
238:                              />
239:                            </svg>
240:                          </span>
241:                          <span>
242:                            0
243:                            %
244:                          </span>
245:                          <span
246:                            class="ant-typography ant-typography-secondary css-dev-only-do-not-override-mncuj7"
247:                          >
248:                            较上月
249:                          </span>
250:                        </div>
```

**这是在全家福里最直白的一条**：没有任何一处代码算过"上月"的任何一个数（全仓 `较上月` 只有两处，一处是 i18n 词条，一处就是这句硬编码文本），所以"↑ 0% 较上月"断言了一件从未被测量过的事。`change: 0` 不是"变化为 0"，是"没有变化这个测量"。附带两条事实：`styles[card.trend!]` 取的是 `Dashboard.module.css` 的类名，而该文件是 37 字节的占位（`/* Auto-generated empty CSS module */`），所以连红/绿着色都不存在，谎话只剩文字。

```
$ git grep -n "较上月" -- frontend/src
frontend/src/locales/zh-CN/translation.json:349:    "comparedLastMonth": "较上月",
frontend/src/modules/dashboard/pages/Dashboard.tsx:376:                            <Text type="secondary" className={styles.kpiChangeText}>较上月</Text>
```

```
$ cat frontend/src/modules/dashboard/pages/Dashboard.module.css
/* Auto-generated empty CSS module */
```

### 1.2 「系统健康状态」卡（数据在 `:141-150`，渲染在 `:394-412`）—— 裁定：**是谎言，三行全是**

`:141-150` 的构造：

```
141	        if (summary.uptime_seconds || summary.llm || summary.cache) {
142	          setSystemHealth({
143	            success: true,
144	            components: [
145	              { component: '数据库', status: 'healthy', uptime: `${Math.round(summary.uptime_seconds || 0)}s` },
146	              { component: 'LLM 服务', status: summary.llm?.provider ? 'healthy' : 'warning', uptime: summary.llm?.provider || '未配置' },
147	              { component: '缓存服务', status: 'healthy', uptime: `命中 ${summary.cache?.hits || 0}` },
148	            ],
149	          })
150	        }
```

逐条回答 brief 的追问：

1. **`status: 'healthy'` 是谁判的？** 是展示层自己写的字面量（`:145`、`:147`），没有任何人判断过。`数据库`、`缓存服务` 两行是 `status: 'healthy'` **常量**；全页、全仓没有任何一处对 DB 或 cache 做过探测再喂给这张卡。
2. **是不是"只要 `/dashboard/summary` 返回了就写 healthy"？** 是，而且比这更糟。卡片的显示条件 `if (summary.uptime_seconds || summary.llm || summary.cache)` 恒真：`app/api/schemas.py:475-486` 的 `DashboardSummaryResponse` 把 `llm`/`cache` 声明成 `dict`（`default_factory=dict`），`{}` 在 JS 里是 truthy，`uptime_seconds` 哪怕真是 0 也不影响后两项。
   更要命的是：`/dashboard/summary` 自己就把库错吞成零值 —— `app/api/dashboard.py:110-114`（项目统计失败 → `{"total":0,"active":0,"draft":0}`）、`:129-131`（证据同理）、`:204-206`（缓存 → `{size:0,max_size:0,hits:0,misses:0}`），HTTP 仍是 200。**所以数据库挂了的时候，这张卡照样画绿点 + "运行时间: 0s"。**
3. **`components` 里的名字与值对得上吗？** 模板把第二列一律写成「运行时间: `{item.uptime}`」（`:405`），但三行的 `uptime` 分别是：进程运行秒数（`app/api/dashboard.py:217` → `app/core/health.py:38` `time.time() - _startup_time`，是**本进程**的，不是数据库的）、**LLM provider 的名字**、**缓存命中次数**。实测渲染：

```
$ grep --color=never -n -B2 -A2 "运行时间" /tmp/swap_red_full.log | head -19
564-                                class="ant-typography ant-typography-secondary css-dev-only-do-not-override-mncuj7"
565-                              >
566:                                运行时间:
567-                                950s
568-                              </span>
--
598-                                class="ant-typography ant-typography-secondary css-dev-only-do-not-override-mncuj7"
599-                              >
600:                                运行时间:
601-                                deepseek
602-                              </span>
--
632-                                class="ant-typography ant-typography-secondary css-dev-only-do-not-override-mncuj7"
633-                              >
634:                                运行时间:
635-                                命中 40
636-                              </span>
```

（注意 `运行时间:` 后面带一个空格 —— 那是模板 `运行时间: {item.uptime}` 的字面拼接，第二列一律叫"运行时间"，而三行的值分别是秒数、provider 名、命中次数。）

   同一 dump 里 `较上月` 出现 **28** 次（4 张卡 × 7 次渲染），与上面这段 `0%` 同段；计数命令与逐字输出见 §3.3。
   同一 dump 里三行的状态点全是绿点（`ant-badge-status-success`），逐字行号：

```
$ grep -n "ant-badge-status-dot\|数据库\|缓存服务\|LLM 服务" /tmp/swap_red_full.log | head -12
549:                                      class="ant-badge-status-dot ant-badge-status-success"
559:                                    数据库
583:                                      class="ant-badge-status-dot ant-badge-status-success"
593:                                    LLM 服务
617:                                      class="ant-badge-status-dot ant-badge-status-success"
627:                                    缓存服务
```

4. **「LLM 服务」那行的 `healthy` 算不算来源？** 它是 `summary.llm?.provider` 是否存在 —— 那是"配置里有没有填 provider"（`app/api/dashboard.py:173-178` 读 `mgr.primary.provider_name`），不是"LLM 服务活着"。而且它的 `uptime` 位被塞了 provider 名，标签（运行时间）与值（一个名字）根本不是一回事。
5. **有没有真源可用？有，而且不需要特权。** `app/api/dashboard_v2.py:104-131` 的 `GET /dashboard/v2/health-deep`（挂载见 `app/api/v1/router.py:42`，鉴权只是 `Depends(get_current_user)`）真的做了：`cache.set("__health__","ok")` + `cache.get` 回读、`await db.health()` 并判 `status != "connected"` 就 `degraded`。前端已有同前缀的 `frontend/src/api/dashboard-v2.ts`，加一行就能取。
   ⇒ e594077 的 commit message 用"接不上就删，不留常数"的口径处理了「实时运行指标」那四张卡（理由是 `/system/metrics` 受 `require_metrics_access` 保护、普通用户拿不到），**但同一条理由对这张卡不成立**：这里存在一个普通登录用户可用、且真做过探测的端点，实现却继续写死 `healthy`。这是本页剩下的最像"假仪表"的一处。

### 1.3 「进程运行计数（自启动以来）」三张 MetricCard（`:168-172` 数据，`:415-442` 渲染）—— 裁定：**不是谎言**

| 卡 | 来源 | 判定 |
|---|---|---|
| 在办项目 = `summary.projects?.active` | `dashboard.py:104` | ✅ 标签=来源，标题「自启动以来」也与进程计数器相符 |
| 进程运行时长 = `summary.uptime_seconds`，后缀「秒」 | `dashboard.py:217` / `health.py:38` | ✅ |
| LLM 失败次数 = `summary.llm?.primary_failures` | `dashboard.py:176` `getattr(mgr,"_primary_failures",0)` | ✅ 口径正确；小含糊：`container.has("llm_manager")` 为假时后端把 `primary_failures` 也置 0（`:180`），所以「0 次失败」与"根本没有 LLM 管理器"同脸 |

这是 e594077 真正修好的部分，我复核通过（另见 §3 的换回实验）。

### 1.4 「问题分类分布」饼图（`:152-163` 数据，`:448-474` 渲染）—— 裁定：**是谎言（标签与来源不是一回事）**

数据来自 `summary.rules.by_severity`，而 `app/api/dashboard.py:145-148` 是：

```
145	        by_sev: dict[str, int] = {}
146	        for r in eng._rules:  # noqa: SLF001
147	            by_sev[r.severity.value] = by_sev.get(r.severity.value, 0) + 1
148	        summary["rules"] = {"total": eng.rule_count, "by_severity": by_sev}
```

`r.severity` 是 `app/services/domain_rules.py:26-31` 的 `Severity(HIGH="high"/MEDIUM="medium"/LOW="low")`，**是"规则条目自身的严重度"**，与"审计问题/发现"无关（问题是 `audit_findings`，饼图旁边那张表就是它）。而卡名写「问题分类分布」，扇区名写「高风险/中风险/低风险」。三处错位：① 问题 vs 规则；② 分类 vs 严重度（真正按分类的是 `kind`，就在同一页的表里）；③ 风险 vs 严重度。附带：`percentage` 用 `Math.round`（`:156-158`），三个扇区加起来可以是 99% 或 101%，图上不做任何说明；`by_severity` 为空时退化成「规则总数: 100%」单块饼（`:159-161`）—— 一张标题为"问题分类分布"的饼，画的是一条规则统计。
e594077 没碰这一处（`:152-163` 不在 diff 里，见 §3.4 同一 grep）。

### 1.5 「月度问题趋势」折线（`:189-197` 数据，`:477-501` 渲染）—— 裁定：**是谎言（三处标签错位）**

取数在 `:113`：`dashboardAPI.getTrends({ metric: 'evidences', granularity: 'day', bucket_count: 14 })`。
- 指标是 **evidences**：`app/api/dashboard.py:304-310` 按 `metric` 选 `Evidence/Project/KnowledgeItem` 模型，`feed.created_at_column` 拿的是**证据创建时间**的分桶计数；
- 粒度是 **day**：`:291-293` `label_fn = lambda d: d.strftime("%m-%d")`，所以 X 轴刻度是 `10-30` 这种"月-日"；
- 而卡名叫「**月度**问题趋势」（`:477`），`<XAxis dataKey="month" />`（`:482`），系列名 `name="问题数量"`（`:489`）。
⇒ 标题说"月度"、轴给"日"；标题说"问题"、数是"证据"。三个词全对不上一个来源。
附带：后端返回的 `summary.unplaced`（`dashboard.py:334-343`，归一时区失败、没进任何桶的条数）被前端整个丢掉（`:191-196` 只读 `points`），所以"各桶之和 == 总量"这条后端专门写进 docstring 的不变式，在这张图上不成立且不告知。（注：`app/api/dashboard.py:269-300` 记录 #35/N105 已把"把总量摊派成等差数列"这个假趋势改掉了 —— 真数据来了，标签还是假的。）

### 1.6 「审计问题列表」八列（`:257-326`）

| 列（表头） | 来源 | 裁定 |
|---|---|---|
| 问题ID ← `row.id` | `findings.py:84` | ✅ |
| 问题标题 ← `row.title` | `findings.py:88` | ✅ |
| **分类 ← `row.kind`** | `findings.py:87`（库里是 `collusion`/`compliance`/`detection` 这类英文 token） | ⚠️ **不是说谎，是可读性问题**：值就是那个字段，没有编造；问题是中文表头「分类」配一个英文 token，中文语境里审计负责人读不懂（`:276` 表头筛选与 `:521` 下拉同样直出 token）。**但注意下拉的真实口径**：`categoryOptions`/`severityOptions`（`:248-255`）是从**已经渲染的那 ≤10 行**里取的，所以"筛"的对象是这一批行而不是全库，用户会以为在筛全部问题 —— 这一条属于含糊，与 1.7 的 `total` 同源 |
| 严重程度 ← `SEVERITY_LABELS[row.severity] \|\| row.severity`（`:77`） | `findings.py:89` + `finding_service.normalize_severity` | ✅ 口径对得上：写入口径 `SEVERITY_ALIASES` 把 重大/重要/一般 收成 high/medium/low（`finding_service.py`，`app/services/domain_rules.py:28` 同词表），前端 `high→重大 / medium→重要 / low→一般` 正好是它的逆；翻不出来时原样显示而不是"兜底成 medium"（`:58-62` 注释与实现一致）—— 这一处我复核为**诚实** |
| 状态 ← `row.reviewed ? '已复核' : '待复核'`（`:78`） | `findings.py:92` `bool(row.reviewed)` | ✅ 只有布尔能支持的两种，且 `statusColorMap`（`:68-71`）不再包含旧的 待处理/处理中/已处理/已关闭 |
| 产出模块 ← `row.module` | `findings.py:86` | ✅ |
| 项目/记录 ID ← `row.project_id`，`v \|\| '无归属'`（`:313`） | `findings.py:85` | ✅ 标签诚实（"项目/记录"正对上 N42 的双含义列）。⚠️ `无归属` 分支在生产里不可达：`app/infrastructure/audit_models.py:71` 是 `nullable=False`，`finding_service` 又拒绝空白 project_id，所以永不为 null；而测试 fixture 的 f-2 行写的是 `project_id: null` —— **测试钉住的是后端发不出的形状** |
| **检出日期 ← `row.created_at`（`:82`）** | `findings.py:98` | ❌ **轻度说谎**，两个独立理由见 1.6a |
| （旧）置信度 | —— | ✅ 已删列，且理由正确（后端确实没有任何置信度列：`audit_models.py:57-99` 全列里没有） |
| （旧）被审计单位 | —— | ✅ 已删列并换成项目/记录 ID。补一句：仓库里真有过 `audit_target` 语义，但在**案例库**不在结论表（`app/services/case_library.py:275`、`app/core/sft_builder.py:127`），项目上另有 `audit_object`（`frontend/src/types/index.ts:63`）；结论行 joined 出去才拿得到 —— 所以"删列"而不是"找来源假装补上"是对的处置 |

#### 1.6a 「检出日期」的两条

**(i) 语义**：`audit_findings` 只有 `created_at`（`app/infrastructure/audit_models.py:99`，默认 `_utcnow()` = 写入时刻），**没有"检出时间"这一列**。表头写「检出日期」，值是"这一行进库的那一刻"。对多数由检测运行当场落库的结论两者重合，但那是巧合不是同一件事 —— 任何补录/迁移/重放（`find_findings_by_ref` 这条历史还原路径就在 `finding_service.py` 里）都会让两者分开。
这一条在**同一个提交里自相矛盾**，两句话不可能同时为真：

```
frontend/src/modules/dashboard/pages/Dashboard.tsx:81-82
  // 后端没有"检出时间"这一列，`created_at` 就是这一行进库的那一刻
  detected_date: row.created_at || '',
frontend/src/types/index.ts:474-475
  /** 后端 `created_at` —— 真实检出时间 */
  detected_date: string
```

**(ii) 时区**：`created_at` 落在不带时区的 `DateTime` 列里（`audit_models.py:99`），后端 `isoformat()` 出来的串是 **naive 的 UTC**（`app/api/findings.py:348-351` 与 `audit_models.py:42-46` 两处 docstring 都把"写 tz-aware、读回 naive"当成已知事实）。前端 `formatDate` 用 `new Date(input)`（`frontend/src/utils/helpers.ts:110-121`），ECMAScript 把无偏移的 date-time 串按**本地时区**解释。本机实测（Asia/Shanghai，UTC+8）：

```
$ node -e "
console.log('host timeZone =', Intl.DateTimeFormat().resolvedOptions().timeZone, 'offsetMin =', new Date().getTimezoneOffset());
for (const s of ['2026-03-01T10:00:00','2026-03-01T18:00:00','2026-03-01T20:00:00']) {
  const d = new Date(s);
  console.log('backend created_at string =', s, '| parsed as =', d.toISOString(), '| formatDate renders =', d.toLocaleString('zh-CN', {year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit'}));
}
"
host timeZone = Asia/Shanghai offsetMin = -480
backend created_at string = 2026-03-01T10:00:00 | parsed as = 2026-03-01T02:00:00.000Z | formatDate renders = 2026-03-01 10:00
backend created_at string = 2026-03-01T18:00:00 | parsed as = 2026-03-01T10:00:00.000Z | formatDate renders = 2026-03-01 18:00
backend created_at string = 2026-03-01T20:00:00 | parsed as = 2026-03-01T12:00:00.000Z | formatDate renders = 2026-03-01 20:00
```

⇒ 一个真实发生在 **2026-03-01 18:00 UTC = 北京时间 03-02 02:00** 的入库，页面上显示的「检出日期」是 `2026/03/01 18:00` —— 小时偏 8、**日期跨天**。所以这一列连"入库时间"都没如实给出。

### 1.7 分页控件（`:98` 状态、`:182` 赋值、`:337-341` 配置、`:526-532` 传入 DataTable）

先给 brief 点名的那条一个明确答案：

> 「分页控件因此会不会显示"共 500 条、第 2 页"而第 2 页永远点不出东西？」

**不会，但原因是另一个假，不是这个假。** 后端 `total` 不是全库条数：`app/api/findings.py:152`

```
152	    return api_success(data={"items": items, "total": len(items)}, meta=meta)
```

而 `app/services/finding_service.py:490-503` 里 `list_findings()` 只有 `.limit(_clamp_limit(limit))`，没有任何 count 查询：

```
495	        .limit(_clamp_limit(limit))
```

⇒ `total == len(items) ≤ limit == 10`，永远 ≤ 页宽，所以 antd 只画 1 页，"第 2 页"根本不存在。
**这一处真正的谎是：一个"分页契约"里的 `total` 字段装的不是总数。** 前端 `:182` 直接把它当总数写进 `pagination.total`：

```
182	        setPagination(prev => ({ ...prev, total: typeof found.total === 'number' ? found.total : rows.length }))
```

后果：库里可能有 500 条结论，页面按 `created_at desc` 只取最新 10 条，然后用一个"共 10 条、第 1 页"的分页控件把这件事包装成"就这 10 条，全部在此"。标题还是「审计问题列表」，两个过滤下拉筛的也只是这 10 行。**少报（under-representation）而不是多报，但对审计负责人同样误导，而且它正是被 e594077 换掉的那个假 `total`（原来是 `pendingIssues.length`）的同一位置。**
另有三条同族缺陷（都是我读码定位，且都在 `frontend/src/components/common/DataTable.tsx`）：

1. `Dashboard` 传的 `pagination={current,pageSize,total}` 走的是 `...restProps`（`DataTable.tsx:322`），它在 `pagination={...}`（`:304-316`）**之后**展开 ⇒ 整体覆盖内部对象，于是 `showTotal`（那句「共 N 条」）、`showSizeChanger`、`pageSizeOptions`、`showQuickJumper` 全部丢失。JS 语义实测：

```
$ node -e "
const restProps = { pagination: { current: 1, pageSize: 10, total: 7 }, onChange: 'FROM_PARENT', scroll: {x:1200} };
const internal = { current: 1, pageSize: 10, total: 5, pageSizeOptions: [10,20], showSizeChanger: true, showQuickJumper: true, showTotal: t => '共 ' + t + ' 条' };
const merged = { pagination: internal, onChange: 'INTERNAL', ...restProps };
console.log('pagination seen by antd =', JSON.stringify(merged.pagination));
console.log('onChange seen by antd  =', merged.onChange);
"
pagination seen by antd = {"current":1,"pageSize":10,"total":7}
onChange seen by antd  = FROM_PARENT
```

顺带把登记处的一处措辞纠正一下：`known_gaps_pending_rows.md` 的 N112 行说旧假 `total` 让"表底的『共 N 条』也是造出来的"。按上面的覆盖语义，`showTotal` 从来没进过 antd，所以「共 N 条」这句文案在新旧两版里**都不渲染**；旧代码那个假 `total` 实际驱动的是**页数**（`pendingIssues.length` 最多 10 ⇒ 最多 1 页）。结论不变（那个数仍是造的），但机制不是那句文案。

2. `onChange` 同样被覆盖（`:317` vs restProps）⇒ `DataTable` 内部的 `setPagination/setFilters/setSorter`（`:252-259`）**永远不会被触发表格交互调用**，内部 `pagination.current` 恒为 1、`filters` 恒为 `{}`。也就是说 `Dashboard` 的 `pagination.page` 变了也不会重新切片数据源；今天因为 `total ≤ 10` 撞不出问题，是一个**潜伏**缺陷。后端也没有 offset/page 参数（`findings.py:103-118` 只有 `limit`），所以服务端翻页根本没实现 —— 页面却挂着翻页状态。
3. `buildAntColumns`（`DataTable.tsx:45-164`）只复制 `key/title/dataIndex/width/align/fixed/render/ellipsis`，然后 `if (enableSorting && col.sorter) antCol.sorter = <通用比较器>`（`:65-72`）—— 于是 `Dashboard` 里三处列声明**静默失效**：

```
$ git grep -n "defaultSortOrder\|col.sorter\|col.filters\|col.onFilter" -- frontend/src/components/common/DataTable.tsx
frontend/src/components/common/DataTable.tsx:23:  defaultSortOrder?: 'ascend' | 'descend' | null
frontend/src/components/common/DataTable.tsx:65:    if (enableSorting && col.sorter) {
```

   - 「分类」列的 `filters`/`onFilter`（`:276-277`）到不了 antd ⇒ 表头筛选图标根本不出现（`:118` 那条路径要求 `filterType: 'select'`）；
   - 「严重程度」列的 `SEVERITY_RANK` 排名比较器（`:287`）被换成 `String(...).localeCompare(..., 'zh-CN')` ⇒ 实测排序次序是拼音序：

```
$ node -e "const c=new Intl.Collator('zh-CN').compare; const a=['一般','重要','重大']; console.log('sorted ascending =', JSON.stringify([...a].sort(c)));"
sorted ascending = ["一般","重大","重要"]
```

   点一下"严重程度"升序得到的是 **一般→重大→重要**（声明的意图是一般→重要→重大）。
   - 「检出日期」的 `defaultSortOrder: 'descend'`（`:322`）没被复制 ⇒ 默认排序声明不生效（今天显示顺序恰好是后端的 `created_at desc`，撞对了）；日期比较器也被换成字符串比较。
   这三条都不是 e594077 引入的（`DataTable.tsx` 不在该提交里），但**本提交新增的三处列声明正好全踩在这个坑上**，所以"表头能筛能排"这件事在页面上是假的前提。

### 1.8 「最近活动」卡（`:200-212` 数据，`:535-562` 渲染）

| 渲染 | 来源 | 判定 |
|---|---|---|
| 每行标题 `「action target」` | `dashboardAPI.getAuditLog({limit:10})` → `/dashboard/audit-log/recent` 的 `entry.action`/`entry.target`（`dashboard.py:354-380`） | ✅ |
| `user` ← `entry.actor \|\| '系统'` | 同上 | ⚠️ 兜底会**编造一个行为人**。今天不可达：`app/api/dashboard.py:405` `actor = str(body.get("actor") or user.get("id") or "unknown")`，唯一写入口把空值归一成 `unknown`；`schemas.py:511 actor: str` 必填 |
| `timestamp` ← `entry.timestamp \|\| new Date().toISOString()` | `schemas.py:514 timestamp: str` 必填，`app/workflow/audit_log.py:20` `default_factory=lambda: datetime.now(UTC).isoformat()` | ⚠️ 兜底会**把"现在"当成事件时间写进审计日志列表**。今天同样不可达，但它就是 N112 那一族的插座形状 |
| 右侧 Tag `analysis/import/export/other` | 由 `action` 子串匹配（`:207-210`） | ⚠️ `other` 是"我认不出来"，被渲染成英文标签 |
| 每行左侧 `Badge count={index+1}` | 行号 | ⚠️ 不是事件属性（无害，但与 N112 的"序号当 ID"同形） |
| **被丢掉的字段** | 后端给了 `success: bool` 与 `error: str`（`schemas.py:518-519`） | ❌ ** omission**：失败的操作与成功的操作在这张列表里长得一模一样；这一列的语义（"最近活动"=都算活动）没有说谎，但"只挑好消息渲染"在同族里应当登记 |

### 1.9 其它两处

- `:233-236` `handleRefresh` 不等 `fetchData()` 完成就 `message.success('数据已刷新')`。5 路请求全用 `Promise.allSettled`（`:109-115`），一支 403/网络错都不会弹提示（`message.error` 只在同步抛错时走 `:215`）⇒ **可能一个数都没刷新成功，页面照样告诉你"数据已刷新"**。commit message 自己登记了 403 被吞成空表这一条，但没登记这句假的成功提示。
- `:110` 的 `dashboardAPI.getStats()` 每 30 秒都会打一次 `/projects/stats`，返回的四个数**总是**被 `:132-139` 的 summary 分支覆盖掉（`schemas.py:476-483` 三个 dict 恒 truthy ⇒ 覆盖条件恒真）⇒ 一次无用的四表 COUNT 查询 + 一套永远不显示的 KPI 标签（其中「待审项目」正是 1.1 那条潜伏错标）。

### 1.10 小结（题 1 直接答复）

`e594077` 把两件事真的修好了（表格只渲染 `/api/v1/findings` 的行；三张计数卡每张都说得出计数器），但**同一页上还剩至少 5 处标签与来源不是一回事**：`systemHealth` 三行（含未探测的 `healthy` 与两个"运行时间"装着非时间值）、KPI 的「较上月 ↑ 0%」、饼图「问题分类分布」画的是规则严重度、折线「月度问题趋势」画的是证据按日分桶、分页 `total` 装的是本次返回条数；外加「检出日期」的语义+时区双重错位与「待审项目」=待审证据数。

---

## 2. 删掉 `Issue.confidence` / `Issue.audit_target` 之后还有谁在读？

命令与完整输出：

```
$ git grep -n "confidence\|audit_target" -- frontend/src
frontend/src/api/knowledge.ts:92:      confidence?: number
frontend/src/locales/en-US/translation.json:367:    "confidence": "Confidence",
frontend/src/locales/ja-JP/translation.json:367:    "confidence": "信頼度",
frontend/src/locales/ko-KR/translation.json:367:    "confidence": "신뢰度",
frontend/src/locales/zh-CN/translation.json:367:    "confidence": "置信度",
frontend/src/locales/zh-TW/translation.json:367:    "confidence": "信賴度",
frontend/src/modules/audit/pages/DataCollection.tsx:155:        message.info(`自动检测行业类型：${res.industry_detection.industry_name}（置信度 ${Math.round((res.industry_detection.confidence || 0) * 100)}%）`)
frontend/src/modules/audit/pages/DataCollection.tsx:309:                <Text type="secondary"> 置信度 {Math.round((s.industry.confidence || 0) * 100)}%</Text>
frontend/src/modules/audit/pages/DataCollection.tsx:724:                    avatar={<Tag color="purple" style={{ fontSize: 12 }}>置信度{Math.round((rec.confidence || 0) * 100)}%</Tag>}
frontend/src/modules/audit/pages/Projects.tsx:544:                  {detectedType.confidence > 0 && detectedType.method === 'rule_based'
frontend/src/modules/audit/pages/Projects.tsx:545:                    ? `（可信度 ${(detectedType.confidence * 100).toFixed(0)}%）`
frontend/src/modules/dashboard/pages/Dashboard.test.tsx:8: *    `audit_target` 一律"审计项目"、`confidence` 是 `0.7 + Math.random() * 0.25`。
frontend/src/types/index.ts:80:  confidence: number
frontend/src/types/index.ts:459: * （`app/api/findings.py:_serialize`）—— 以前这里还带一个 `confidence: number`，
frontend/src/types/index.ts:461: * `audit_target` 同理被删：结论行里有 `project_id`，没有"被审计单位"。
```

裁定：**没有任何残留读者。** 剩下的 `confidence` 命中分三类，都与 `Issue` 无关：① `types/index.ts:80` = `AuditTypeClassification.confidence`（`knowledge.ts:92` 同族，`DataCollection.tsx:155/309/724`、`Projects.tsx:544-545` 是它的消费者，后端 `audit_type` 识别确实给这个数）；② i18n 词条；③ 两处注释。`audit_target` 在 `frontend/src` 只剩 2 处注释：

```
$ git grep -c "audit_target" -- frontend/src
frontend/src/modules/dashboard/pages/Dashboard.test.tsx:1
frontend/src/types/index.ts:1
```

后端 `audit_target` 只在案例库语境（`app/services/case_library.py:275`、`app/core/sft_builder.py:127`、`app/core/knowledge_init.py:292`），与结论表无关 —— 删除没有留下悬空契约。

**"只声明不使用的类型有没有变成说谎的插座"—— 有，但形态不同。** `types/index.ts` 里 8 个 `Dashboard*Response`：

```
$ grep -oE "^export interface Dashboard[A-Za-z]*" frontend/src/types/index.ts | sed 's/export interface //' | sort
DashboardExportResponse
DashboardIssuesDistributionResponse
DashboardIssuesTableResponse
DashboardKPICardsResponse
DashboardMonthlyTrendResponse
DashboardRealtimeMetricsResponse
DashboardRecentActivitiesResponse
DashboardSystemHealthResponse
count=8
```

```
$ while read -r t; do n=$(git grep -c "$t" -- frontend/src | grep -v "types/index.ts" | wc -l); echo "$t files_outside_types=$n"; done < /tmp/decl.txt
DashboardExportResponse files_outside_types=0
DashboardIssuesDistributionResponse files_outside_types=0
DashboardIssuesTableResponse files_outside_types=0
DashboardKPICardsResponse files_outside_types=0
DashboardMonthlyTrendResponse files_outside_types=0
DashboardRealtimeMetricsResponse files_outside_types=0
DashboardRecentActivitiesResponse files_outside_types=0
DashboardSystemHealthResponse files_outside_types=1
```

- 7 个是死类型；`DashboardSystemHealthResponse` 是唯一的活用户（`Dashboard.tsx:102`），而它描述的是一个**后端不存在的端点**的响应形状：

```
$ git grep -n "issues-table\|realtime-metrics\|system-health" -- app | head
(无输出)
```

- 这 8 个类型全都带 `success: boolean`，而后端 `api_success` 的包裹是 `{code, message, data[, meta]}`（`app/api/response.py:29`），从不返回 `success`；`Dashboard.tsx:143` 因此把一个 `success: true` 硬写进对象 —— 那个字段今天没有任何读者，但它就是"永远成功"的形状。
- `DashboardRealtimeMetricsResponse` 正是被删掉那四张假卡的插座，`DashboardIssuesTableResponse.pagination?: {total}` 正是假分页的插座。e594077 按自己的口径（"留着就是下一个假数据的插座"）删了 `Issue` 的两个字段，却没删这两个类型 —— **同一把尺子没量到底**。这是纯清理，成本几乎为零。

---

## 3. 那份新测试能不能分辨真假？

### 3.1 换回实验（照 brief：`cp` 备份 + 字节写回 + md5，全程不用 checkout/restore/stash）

```
$ cd "D:\工作\audit\frontend\src\modules\dashboard\pages" && cp Dashboard.tsx /tmp/Dashboard.tsx.bak_e594077md && md5sum /tmp/Dashboard.tsx.bak_e594077md && git -C "D:\工作\audit" show e594077^:frontend/src/modules/dashboard/pages/Dashboard.tsx > /tmp/Dashboard.old.tsx && wc -c /tmp/Dashboard.old.tsx && md5sum /tmp/Dashboard.old.tsx
6859b0405ff94673f9a379a6ef4d9d8c */tmp/Dashboard.tsx.bak_e594077md
22693 /tmp/Dashboard.old.tsx
b64976bd8c413e1e52d30d6d81a4f0a0 */tmp/Dashboard.old.tsx
```

```
$ cd "D:\工作\audit\frontend\src\modules\dashboard\pages" && cp /tmp/Dashboard.old.tsx Dashboard.tsx && md5sum Dashboard.tsx
b64976bd8c413e1e52d30d6d81a4f0a0 *Dashboard.tsx
```

跑测试（同一份测试文件，未改动）：

```
$ cd "D:\工作\audit\frontend" && npx --no-install vitest run src/modules/dashboard/pages/Dashboard.test.tsx > /tmp/swap_red.log 2>&1; echo "RC=$?"; grep -nE "× |FAIL|AssertionError|TestingLibraryElementError|Unable to find|Found multiple" /tmp/swap_red.log | head -60
RC=1
20: FAIL  src/modules/dashboard/pages/Dashboard.test.tsx > 审计问题列表：只渲染后端真的有的行 > 后端一条结论都没有时，即使有 3 条待审证据也不造行
21:TestingLibraryElementError: Found multiple elements with the text: /待审证据/
209: FAIL  src/modules/dashboard/pages/Dashboard.test.tsx > 审计问题列表：只渲染后端真的有的行 > 渲染的每一行都来自 GET /api/v1/findings，严重级与被审计状态按库里那一条走
210:TestingLibraryElementError: Unable to find an element with the text: 三家投标报价梯度异常. ...
480: FAIL  src/modules/dashboard/pages/Dashboard.test.tsx > 审计问题列表：只渲染后端真的有的行 > 不再出现没有来源的"置信度"列，也不把项目 ID 叫成"被审计单位"
481:TestingLibraryElementError: Unable to find an element with the text: 三家投标报价梯度异常. ...
751: FAIL  src/modules/dashboard/pages/Dashboard.test.tsx > 运行指标：每张卡都说得出读数来自哪个计数器 > 硬编码与错口径的四张卡不再出现
752:AssertionError: expected <div class="ant-statistic-title"></div> to be null
774: FAIL  src/modules/dashboard/pages/Dashboard.test.tsx > 运行指标：每张卡都说得出读数来自哪个计数器 > 留下的卡片读的是 summary 里真实的计数器
775:TestingLibraryElementError: Unable to find an element with the text: 在办项目. ...
```

**5 条全红，控制者的说法我复现了。但"红在正确的地方"要打折 —— 逐条裁定：**

| # | 红在哪 | 是否红在该条要证的事上 |
|---|---|---|
| 1 | `Found multiple elements with the text: /待审证据/`（`:99`） | ✅ 正是它要证的"不造行" |
| 2 | `Unable to find ... 三家投标报价梯度异常`（`:104` 的 waitFor） | ✅ "行来自 findings" 这一条 |
| 3 | 同样卡在 `:115` 的 waitFor，**从没跑到** `:116-117` 的 `置信度`/`被审计单位` 断言 | ⚠️ **部分**：它的红是 #2 的原因（真行没渲染），不是它自己点名的"没有置信度列"。它点名的两条其实**确实**能判真假 —— 全量 DOM dump 里旧代码的表头就有这两个词：`置信度` 25 次、`被审计单位` 25 次（见 §3.3）—— 只是断言顺序让前置条件遮蔽了它们。**不是空断言，但裁判逻辑是耦合的**：一旦将来有真行渲染出来，#3 才会开始证它自己那条 |
| 4 | `expected <div class="ant-statistic-title"></div> to be null`，命中 `:125` 的 `平均响应时间` | ✅ 正是硬编码那张卡 |
| 5 | `Unable to find ... 在办项目`（`:135`） | ✅ 新三张卡不存在 |

没有任何一条在两个版本下同绿或同红 ⇒ **没有空断言**（brief 要求点名，答案是没有）。

换回后：

```
$ cd "D:\工作\audit\frontend\src\modules\dashboard\pages" && cp /tmp/Dashboard.tsx.bak_e594077md Dashboard.tsx && md5sum Dashboard.tsx
6859b0405ff94673f9a379a6ef4d9d8c *Dashboard.tsx
```

```
$ cd "D:\工作\audit\frontend" && npx --no-install vitest run src/modules/dashboard/pages/Dashboard.test.tsx 2>&1 | tail -12; echo "RC=${PIPESTATUS[0]}"
 ✓ src/modules/dashboard/pages/Dashboard.test.tsx (5 tests) 11008ms
     ✓ 后端一条结论都没有时，即使有 3 条待审证据也不造行  1983ms
     ✓ 渲染的每一行都来自 GET /api/v1/findings，严重级与被审计状态按库里那一条走  1952ms
     ✓ 不再出现没有来源的"置信度"列，也不把项目 ID 叫成"被审计单位"  2340ms
     ✓ 硬编码与错口径的四张卡不再出现  2390ms
     ✓ 留下的卡片读的是 summary 里真实的计数器  2339ms

 Test Files  1 passed (1)
      Tests  5 passed (5)
   Start at  07:47:21
   Duration  15.54s (transform 346ms, setup 100ms, import 4.08s, tests 11.01s, environment 307ms)
RC=0
```

### 3.2 这份测试**不能**分辨的部分（这才是关键结论）

它只能证明"这一页不再犯 N112/N113 这两个具体毛病"，**不能**当作"这一页不说谎"的证据。§1 列的每一条都在它面前绿着通过：

```
$ for p in "trend: 'up'" "trend: 'down'" "change: 0" "较上月" "status: 'healthy'" "运行时间" "问题分类分布" "月度问题趋势"; do printf "%-22s Dashboard.tsx=%s  Dashboard.test.tsx=%s\n" "$p" "$(grep -c -- "$p" Dashboard.tsx)" "$(grep -c -- "$p" Dashboard.test.tsx)"; done
trend: 'up'            Dashboard.tsx=7  Dashboard.test.tsx=0
trend: 'down'          Dashboard.tsx=1  Dashboard.test.tsx=0
change: 0              Dashboard.tsx=8  Dashboard.test.tsx=0
较上月            Dashboard.tsx=1  Dashboard.test.tsx=0
status: 'healthy'      Dashboard.tsx=2  Dashboard.test.tsx=0
运行时间           Dashboard.tsx=1  Dashboard.test.tsx=0
问题分类分布     Dashboard.tsx=1  Dashboard.test.tsx=0
月度问题趋势     Dashboard.tsx=1  Dashboard.test.tsx=0
```

（`Dashboard.test.tsx=0` = 这 8 组字面串一次都没被断言过。）

三处更细的可挑剔点：

- **#5 的数值断言用的是 `textContent.toContain(...)`**（`:145-147`）。fixture 里 `llm.primary_failures = 2` 与 `projects.total = 2` **同值**：把「LLM 失败次数」的取值错接成 `summary.projects.total`，这条仍然是绿的。它比 `getByText('2')` 强（避免了跨卡通证），但没强到能分辨两个同值计数器。
- fixture 的 `f-2.project_id = null` 是后端发不出的形状（`audit_models.py:71` NOT NULL），而 `无归属` 这条分支没有任何断言覆盖（全量 dump 里 `无归属` 出现 0 次，见 §3.3 的计数）。
- `mockDashboardAPI.getAuditLogStats` 声明了但没有任何调用路径需要它（`getAuditLogStats` mock 只出现在 `:40`），是冗余桩；`getAuditLog` 一律返回 `{items: []}` ⇒ 「最近活动」整张卡（含 `actor || '系统'`、`timestamp || now` 两处插座）从未被执行过。

### 3.3 为拿全量 DOM 证据做的第二次换回（同样 `cp` + md5 写回）

```
$ cd "D:\工作\audit\frontend\src\modules\dashboard\pages" && md5sum Dashboard.tsx && cp /tmp/Dashboard.old.tsx Dashboard.tsx && md5sum Dashboard.tsx && cd "D:\工作\audit\frontend" && DEBUG_PRINT_LIMIT=4000000 npx --no-install vitest run src/modules/dashboard/pages/Dashboard.test.tsx > /tmp/swap_red_full.log 2>&1; echo "RC=$?"; cd "D:\工作\audit\frontend\src\modules\dashboard\pages" && cp /tmp/Dashboard.tsx.bak_e594077md Dashboard.tsx && echo "--- restored, md5: ---" && md5sum Dashboard.tsx
6859b0405ff94673f9a379a6ef4d9d8c *Dashboard.tsx
b64976bd8c413e1e52d30d6d81a4f0a0 *Dashboard.tsx
RC=1
--- restored, md5: ---
6859b0405ff94673f9a379a6ef4d9d8c *Dashboard.tsx
```

```
$ cd "D:\工作\audit" && wc -l /tmp/swap_red_full.log && for s in 较上月 置信度 被审计单位 待审证据 检出日期 无归属; do printf "%-12s %s\n" "$s" "$(grep -c "$s" /tmp/swap_red_full.log)"; done
14344 /tmp/swap_red_full.log
较上月    28
置信度    25
被审计单位 25
待审证据 53
检出日期 21
无归属    0
```

（默认 7000 字符的 dump 被截断，第一次抓取里 `置信度`/`较上月` 一次都没出现 —— 这也是我怀疑 §3.1 的 #3 遮蔽效应时用的判据。）

### 3.4 `tsc --noEmit` 与 `eslint`（各一次，贴 rc）

```
$ cd "D:\工作\audit\frontend" && npx --no-install tsc --noEmit > /tmp/tsc.log 2>&1; echo "tsc RC=$?"; wc -l /tmp/tsc.log; tail -20 /tmp/tsc.log
tsc RC=0
0 /tmp/tsc.log
```

```
$ cd "D:\工作\audit\frontend" && npx --no-install eslint src --ext ts,tsx > /tmp/eslint.log 2>&1; echo "eslint RC=$?"; wc -l /tmp/eslint.log; echo "=== TAIL ==="; tail -15 /tmp/eslint.log
eslint RC=0
325 /tmp/eslint.log
=== TAIL ===
✖ 259 problems (0 errors, 259 warnings)
  0 errors and 1 warning potentially fixable with the `--fix` option.
```

```
$ sed -n '253,262p' /tmp/eslint.log
D:\工作\audit\frontend\src\modules\dashboard\pages\Dashboard.tsx
  119:44  warning  Unexpected any. Specify a different type  @typescript-eslint/no-explicit-any
  130:48  warning  Unexpected any. Specify a different type  @typescript-eslint/no-explicit-any
  190:46  warning  Unexpected any. Specify a different type  @typescript-eslint/no-explicit-any
  193:43  warning  Unexpected any. Specify a different type  @typescript-eslint/no-explicit-any
  194:43  warning  Unexpected any. Specify a different type  @typescript-eslint/no-explicit-any
  201:49  warning  Unexpected any. Specify a different type  @typescript-eslint/no-explicit-any
  203:44  warning  Unexpected any. Specify a different type  @typescript-eslint/no-explicit-any
```

⇒ 控制者"eslint 0 errors、Dashboard.tsx 上 7 条 `no-explicit-any` warning"的说法我独立复现（7 条，行号 119/130/190/193/194/201/203 —— 注意 `:179` 那处 `{items?; total?}` 反而**没有** `any`，是这次新写的类型化 cast）。

另外确认 §1 的"这些谎 e594077 没碰过"，不是我的推断而是 diff 抓取：

```
$ git show e594077 -- frontend/src/modules/dashboard/pages/Dashboard.tsx | grep -E "^[+-]" | grep -vE "^(\+\+\+|---)" | grep -E "healthy|uptime|provider|cache|trend:|change:|较上月|RiseOutlined|kpiCards"
-        const uptime = summary.uptime_seconds || 0
-        const cacheHits = summary.cache?.hits || 0
-        const cacheMisses = summary.cache?.misses || 0
-        const totalRequests = cacheHits + cacheMisses
-          requests_per_minute: uptime > 0 ? Math.round((totalRequests / uptime) * 60) : 0,
+          uptime_seconds: summary.uptime_seconds || 0,
+                          value={runtimeCounters.uptime_seconds || 0}
```

⇒ diff 里**没有** `status: 'healthy'`、没有 `trend:`、没有 `change:`、没有 `较上月` —— 这三族说谎原样穿过这一票。

---

## 4. 后端契约核对（`frontend/src/api/findings.ts` vs `app/api/findings.py:_serialize`）

**逐字段比，不比总数。** 两侧键集：

```
$ cd "D:\工作\audit" && diff <(sed -n '81,101p' app/api/findings.py | grep -oE '^\s+"[a-z_]+"' | tr -d ' " ' | sort) <(sed -n '4,19p' frontend/src/api/findings.ts | grep -oE '^\s+[a-z_]+' | tr -d ' ' | sort) && echo "IDENTICAL KEY SETS (diff rc=0)"
IDENTICAL KEY SETS (diff rc=0)
```

14 个键一一对应：`created_at created_by detail id kind llm_provider module project_id reviewed reviewed_at reviewed_by severity source title`。**没有多余键、没有缺失键、没有改名。**

可空性逐字段（后端列定义 `app/infrastructure/audit_models.py:70-99`，投影 `app/api/findings.py:83-100`）：

| 字段 | 后端列/投影 | 前端声明 | 判定 |
|---|---|---|---|
| `id` `title` `module` `kind` `severity` | NOT NULL（`title`/`module`/`project_id` nullable=False；`kind`/`severity`/`source`/`llm_provider` 有 default，列 NOT NULL） | `string` | ✅ |
| `project_id` | `audit_models.py:71` `nullable=False`，投影直传 | `string \| null` | ⚠️ 前端多声明了 null；后果见 1.6 的 `无归属` 不可达 + 测试 fixture 假形状 |
| `reviewed` | `bool(row.reviewed)` | `boolean` | ✅ |
| `reviewed_by` / `reviewed_at` / `created_by` | 三列 nullable=True | `string \| null` | ✅ |
| `created_at` | 列 NOT NULL，但投影写了 `if row.created_at else None` | `string \| null` | ✅ 与投影一致（保守是对的） |
| `source` / `llm_provider` | 列 NOT NULL（default `rule_engine` / `none`） | `string \| null` | ⚠️ 前端多声明 null，无害；但说明这份声明是按"投影可能给 null"写的，不是按列定义写的 |
| `detail` | `finding_detail()` 恒返回 dict（坏 JSON → `{}` + warning） | `Record<string, unknown>` | ✅ |

`total` 在拦截器下的形状（brief 点名）：
- 后端 `findings.py:152` 返回 `api_success(data={"items":…, "total": len(items)}, meta={envelopes_excluded, excluded_kinds, kind_filter, include_runs})`；`app/api/response.py:29` 组装成 `{code:0, message, data, meta}`。
- 拦截器 `frontend/src/api/client.ts:142-148` 在 `body.meta && body.data && typeof data==='object' && !Array.isArray(data)` 时返回 `{...body.data, ...body.meta, __meta: body.meta}`。
- ⇒ **`total` 取到的是 `body.data.total` = 本次返回的行数（≤10），不是全库总数**；`meta` 被并到顶层，所以返回值上还多了 `envelopes_excluded/excluded_kinds/kind_filter/include_runs/__meta` 五个键，而 `AuditFindingListResult`（`{items,total}`）一个都不声明 —— 后端专门写进 `meta` 的"实际生效口径"（`findings.py:14-19` docstring 明说"不靠调用方猜"）在这一页被无声丢掉了。
- 会不会被 meta 覆盖？今天不会，实测键集无交集：

```
$ sed -n '146,151p' app/api/findings.py | grep -oE '"[a-z_]+"' | tr -d '"' | sort > /tmp/meta_keys.txt; printf "items\ntotal\n" | sort > /tmp/data_keys.txt; comm -12 /tmp/meta_keys.txt /tmp/data_keys.txt; echo "comm rc=$?"; cat /tmp/meta_keys.txt
comm rc=0
envelopes_excluded
excluded_kinds
include_runs
kind_filter
```

（交集为空。但这是个**约定而不是护栏**：后端哪天往 `meta` 里放一个真的 `total`（分页接口最常见的那个名字），拦截器就会让它静默覆盖 `data.total`。）

另外核对 `findings.ts` 自己的注释：`:31` 写"`limit` 上限 500（后端 `Query(100, ge=1, le=500)`），传更大的值会被 422 挡回来"—— 与 `findings.py:116` 一致 ✅；`:43` 的默认 `limit ?? 10` 与后端默认 100 不同，是前端有意收窄，不算错。

---

## 5. 这一票有没有把别处改坏？

**没有。** 三条独立验证：

1. **`Issue` 的消费者只有这一个页面**（`types/index.ts` 改了 `Issue`，删了两个字段）：

```
$ git grep -n "\bIssue\b" -- frontend/src | grep -v "AuditIssue\|Dashboard.test"
frontend/src/locales/en-US/translation.json:307:    "issueTitle": "Issue Title",
…（其余为 i18n 词条）…
frontend/src/modules/dashboard/pages/Dashboard.tsx:41:import type { KPICard, PieChartData, ChartData, Issue, DashboardSystemHealthResponse } from '../../../types'
frontend/src/modules/dashboard/pages/Dashboard.tsx:73:const toIssue = (row: AuditFindingRow): Issue => ({
frontend/src/modules/dashboard/pages/Dashboard.tsx:97:  const [issuesTable, setIssuesTable] = useState<Issue[]>([])
frontend/src/modules/dashboard/pages/Dashboard.tsx:227:  const handleTableChange = …
frontend/src/modules/dashboard/pages/Dashboard.tsx:257:  const issueColumns: DataTableColumn<Issue>[] = useMemo(() => [
frontend/src/modules/dashboard/pages/Dashboard.tsx:526:              <DataTable<Issue>
frontend/src/types/index.ts:463:export interface Issue {
frontend/src/types/index.ts:515:  data: Issue[]
```

   除 `Dashboard.tsx` 与 `types/index.ts:515`（那个死类型 `DashboardIssuesTableResponse`）之外没有别处引用 `Issue` ⇒ 删字段不可能在别处留悬空读取。新增 API 的消费者也只有一个：

```
$ git grep -n "findingsAPI" -- frontend/src
frontend/src/api/findings.ts:33:export const findingsAPI = {
frontend/src/api/index.ts:41:export { findingsAPI } from './findings'
frontend/src/modules/dashboard/pages/Dashboard.test.tsx:48:  findingsAPI: mockFindingsAPI,
frontend/src/modules/dashboard/pages/Dashboard.tsx:39:import { dashboardAPI, findingsAPI } from '../../../api'
frontend/src/modules/dashboard/pages/Dashboard.tsx:112:        findingsAPI.list({ limit: 10 }),
```

2. **整仓 vitest（基线：8 files / 91 passed / 1 skipped）** —— 与基线一致：

```
$ cd "D:\工作\audit\frontend" && npx --no-install vitest run > /tmp/vitest_all.log 2>&1; echo "vitest RC=$?"; grep -E "Test Files|Tests |Duration" /tmp/vitest_all.log | tail -6
vitest RC=0
 Test Files  8 passed (8)
      Tests  91 passed | 1 skipped (92)
   Duration  88.30s (transform 1.63s, setup 1.08s, import 21.65s, tests 116.70s, environment 4.44s)
```

3. **构建**（`package.json`：`build = vite build`，`build:strict = tsc && vite build`；`tsc --noEmit` 已单独 rc=0，见 §3.4，所以 `build:strict` 的两个半边我都量到了）：

```
$ cd "D:\工作\audit\frontend" && npx --no-install vite build > /tmp/vite_build.log 2>&1; echo "build RC=$?"; tail -8 /tmp/vite_build.log
build RC=0
  Why you should do it regularly: https://github.com/browserslist/update-db#readme
PWA v1.3.0
mode      generateSW
precache  30 entries (2354.87 KiB)
files generated
  dist/sw.js
  dist/workbox-5b3f2944.js
```

一条**不属于这一票但影响"页面渲染"这类说法**的环境事实：`frontend/src` 里 19 个 CSS module 有 15 个是 37 字节的占位（含本页的 `Dashboard.module.css`），所以 `styles.container`/`styles.kpiValue`/`styles[card.trend!]` 全部取到 `undefined` —— 首页的布局类名一个都不生效。这不是 e594077 造成的，但任何"页面看起来如何"的结论都得带上这条。

```
$ git grep -l "Auto-generated empty CSS module" -- frontend/src | wc -l; git ls-files "frontend/src/**/*.module.css" | wc -l
15
19
```

---

## 6. 缺陷清单（按严重度排序）+ 归属建议

严重度按"对审计负责人的误导程度"排。S1–S3 与 S6 是同一族（标签≠来源）且**都能只改前端、不需要后端新增能力**。

| # | 缺陷 | 证据位置 | 严重度 | 归属 |
|---|---|---|---|---|
| **S1** | 「系统健康状态」：`数据库`/`缓存服务` 状态是硬编码 `'healthy'`，没有任何探测；`/dashboard/summary` 自己把库错吞成零值仍返回 200，所以 DB 挂了也画绿点；`运行时间:` 三行分别装着进程秒数 / provider 名字 / 缓存命中数。真源 `/api/v1/dashboard/v2/health-deep` 存在且普通登录用户可读 | `Dashboard.tsx:141-150,405`；`app/api/dashboard.py:110-114,204-206,217`；`app/api/schemas.py:476-483`；`app/api/dashboard_v2.py:104-131`；DOM 实测「运行时间: deepseek / 命中 40」 | 🔴 **最高**（假仪表，且与已修的 N113 完全同族、被同一 commit 的双重标准放过了） | **本票**：按本票自己立的口径（"接不上来源的一律删掉"），要么改读 `health-deep` 的 `database.ok/cache.ok`，要么删这张卡；「运行时间」这个词只有第一行配得上 |
| **S2** | 「月度问题趋势」画的是 **evidences 按 day** 的分桶；卡名/系列名/X 轴写"月度""问题数量""month"；后端 `unplaced` 被丢弃 | `Dashboard.tsx:113,189-197,477-501`；`app/api/dashboard.py:291-293,304-310,334-343` | 🔴 高（图上每一个刻度都在说一件没测过的事） | **本票**（纯改标签/传参 `granularity:'month'` 即可；后端 #35/N105 已给真分桶，标签没跟上） |
| **S3** | 饼图「问题分类分布」画的是**规则条目的严重度计数**（`rules.by_severity`），空时退化成「规则总数: 100%」；`percentage` 取整可能不等于 100 | `Dashboard.tsx:152-163,448-474`；`app/api/dashboard.py:145-148`；`app/services/domain_rules.py:26-31` | 🔴 高（同一族） | **本票**（改成「规则严重度分布」，或换成从 `/api/v1/findings` 的 `kind`/`severity` 聚合） |
| **S4** | KPI 四张卡的「较上月 ↑ 0%」：`trend`/`change` 是常量，全仓没有任何月环比计算；`styles[trend]` 因 CSS 占位而无颜色 | `Dashboard.tsx:121-124,134-137,373-377`；`git grep 较上月` 输出（§1.1a） | 🟠 中高（每个 KPI 卡都在断言一件没发生过的事） | **本票**：删 `trend/change` 字段与那一行（或把 `KPICard.trend/change` 一并从 `types` 删掉 —— 与 `Issue.confidence` 同理，留着就是插座） |
| **S5** | 分页 `total` = 本次返回条数（后端 `len(items)`，`limit=10`），既不是总数也不提示截断；`pagination.page` 变化不会重新取数（后端无 offset/page）；`restProps` 覆盖让 `showTotal/showSizeChanger/pageSizeOptions` 全丢；`onChange` 被覆盖让 `DataTable` 内部筛选/排序状态永久失效（潜伏） | `Dashboard.tsx:98,112,182,227-231,337-341`；`app/api/findings.py:103-118,152`；`finding_service.py:495`；`DataTable.tsx:304-322`；node 覆盖语义实测（§1.7） | 🟠 中高（少报而不是多报，但同样误导） | **拆两半**：前端"先别把 `len(items)` 当 total"（改成不显示分页控件或明写「最新 10 条」）放**本票**；真总数/游标分页要后端加 `count`+`offset`（`app/api/pagination.py` 已有基础设施）放**新票** |
| **S6** | 「检出日期」← `created_at`：① 语义是入库时刻（表里没有检出时间列），同一 commit 的两处注释还互相矛盾（`Dashboard.tsx:81-82` vs `types/index.ts:474`）；② naive UTC 串被 `new Date()` 按本地解释，实测偏 8 小时、跨日 | `audit_models.py:99`；`app/api/findings.py:98,348-351`；`helpers.ts:110-121`；node 时区实测（§1.6a） | 🟠 中（一列日期，日期本身可能错一天） | **本票**改标签为「入库日期」并修掉那句矛盾注释；**时区另开新票**（全站 `isoformat()` 给 naive 串，不止这一页） |
| **S7** | 兜底 KPI 分支「待审项目」装的是 `COUNT(Evidence WHERE status='pending')`；该分支的 `/projects/stats` 请求每 30 秒打一次、结果总是被覆盖 | `Dashboard.tsx:110,120-126,132-139`；`app/api/audit.py:449,460`；`app/api/schemas.py:476-483` | 🟡 低（潜伏路径，条件近似恒假） | **本票**（删这条死分支或改名「待审证据」） |
| **S8** | 「分类」列直出英文 token（`collusion`/`compliance`）配中文表头与中文下拉；下拉与表头筛的只是**已渲染的 ≤10 行** | `Dashboard.tsx:76,248-255,272-278,521` | 🟡 低 | **不是谎，是可读性** —— **新票**（i18n 词表；`frontend/src/locales/zh-CN/translation.json` 已有同类词条位置） |
| **S9** | `DataTable` 丢弃列上的 `filters`/`onFilter`/`defaultSortOrder`，并把自定义 `sorter` 换成 `localeCompare` ⇒ 「严重程度」按拼音排（实测 一般→重大→重要）、「分类」表头筛选不出现、「检出日期」默认排序声明失效 | `DataTable.tsx:45-164`（尤其 `:65-72`）；`git grep defaultSortOrder` 输出；node 排序实测 | 🟡 低（共用组件的系统性坑，影响所有页面；本票新增的三处声明正好全踩） | **新票**（`DataTable` 单独一票，附 `DataTable.test.tsx` 里没有一条传过 `pagination`，所以覆盖行为无测试） |
| **S10** | 幽灵类型插座：8 个 `Dashboard*Response` 里 7 个零引用，且都带后端从不返回的 `success: boolean`；`DashboardRealtimeMetricsResponse`（被删掉的假卡）、`DashboardIssuesTableResponse.pagination.total`（假分页）仍在；`KPICard.trend/change` 同理 | `types/index.ts:437-444,498-536`；计数命令与输出见 §2 | 🟡 低（纯清理，但正是本票自己陈述的原则："留着就是下一个假数据的插座"） | **本票**（与本票删除 `Issue.confidence` 完全同性质，成本 5 行） |
| **S11** | `handleRefresh` 不 await 就 `message.success('数据已刷新')`；5 路 `Promise.allSettled` 的失败一律无提示（403 已被 commit 登记为残留，这句假成功提示没被登记）；`最近活动` 丢掉后端的 `success/error`，失败与成功同脸；`actor \|\| '系统'`、`timestamp \|\| new Date()` 两处插座（今天不可达） | `Dashboard.tsx:109-115,200-212,233-236`；`app/api/schemas.py:514,518-519`；`app/api/dashboard.py:405`；`app/workflow/audit_log.py:20` | 🟡 低 | 提示语（`message`）改一行 —— **本票**；`success/error` 渲染 + 插座删除 —— **新票** |
| **S12** | 测试的分辨力边界：#3 的前置条件遮蔽了它自己点名的断言；#5 的 `toContain('2')` 在 `primary_failures` 与 `projects.total` 同为 2 时不敏感；fixture 的 `project_id: null` 是后端发不出的形状；`无归属`/`systemHealth`/`trend`/饼图/折线/分页 0 覆盖 | §3.1–§3.2 全部命令输出 | 🟡 低（测试是裁判，不是产品） | **本票**顺手加断言不现实；建议**新票**"给 S1–S5 各补一条会红的断言"，并在票描述里写明：**本票这 5 条不能当作"首页不再编造数据"的证据** |

**归属汇总**：本票该做的 = S1、S2、S3、S4、S6(标签)、S7、S10、S11(提示语)；新票 = S5 的后端分页、S6 的时区、S8、S9、S11(渲染 success/error)、S12。
另外：`.superpowers/d6/known_gaps_pending_rows.md:52-53` 里 N112/N113 两行在**已提交版本（HEAD）**中仍标 `🔴 未修`：

```
$ git show HEAD:.superpowers/d6/known_gaps_pending_rows.md | awk 'NR==52||NR==53 {n=split($0,a,"|"); print NR": fields="n" last=["a[n-1]"]"}' | cut -c1-120
52: fields=6 last=[ 🔴 未修：编造**定性等级与置信度**比编造数字更重 —— 这个产品的硬约
53: fields=6 last=[ 🔴 未修：要么接真源（Prometheus 那套计数或 `/dashboard/v2` 的 overview/workload
```

而 `docs/KNOWN_GAPS.md`（正式登记处）里 N112/N113 与本页其它同族（`较上月`/`系统健康`/`问题分类分布`/`月度问题趋势`）**0 条登记**：

```
$ git show HEAD:docs/KNOWN_GAPS.md | grep -c "N112\|N113"
0
$ git grep -n "较上月\|系统健康\|问题分类分布\|月度问题趋势\|trend" -- docs/KNOWN_GAPS.md | head -20
(无输出)
```

⇒ S1–S5 目前既没修也没入册，比"未修"更糟的状态是"没人知道它在那儿"。（该 pending 文件正被另一个会话改动，上面两段都取自 `git show HEAD:`，不含工作树内容。）

---

## 7. 我引用的、不是我产生的证据

| 出处 | 内容 | 我的处置 |
|---|---|---|
| brief（`R3_dashboard_review_brief.md`）| 「基线：8 files / 91 passed / 1 skipped」 | 我独立重跑并复现（§5.2），现在两者都成立 |
| e594077 commit message | 「5 条全红，红在正确的地方」「vitest 8 files / 91 passed」「tsc rc=0」「eslint 0 errors（7 条 warning）」「没接 `/system/metrics` 因为受 `require_metrics_access` 保护」 | 全部复现（§3.1、§3.4、§5）。其中"红在正确的地方"我打折：#3 红在 #2 的前置条件上（§3.1）；"普通用户拿不到 metrics"我**没有反驳**，但指出 `health-deep` 普通用户拿得到，故该理由不能豁免 S1（§1.2 第 5 点） |
| e594077 commit message | 「已知残留：403 被 `allSettled` 吞成空表」 | 成立，且不完整：同一处的 `message.success('数据已刷新')` 会把失败说成成功（S11） |
| `app/api/findings.py:348-351`、`app/infrastructure/audit_models.py:42-46` 的 docstring | "写 tz-aware、SQLite 读回 naive" | 我据此推导 S6(ii)，并用 node 量了前端侧的后果（偏移 8h / 跨日），没有重跑后端 |
| 我的环境事实 | Node v22.19.0、`Asia/Shanghai`、`git status` 里 `frontend/` 干净 | 已在 §0 给出命令 |

## 8. 一句话结论

`e594077` 对它点名的两处（N112 假行、N113 三张假卡）修得干净、契约对得上、没改坏别处，测试也确实能分辨这两处；**但同一张页面上还留着 5 处同族的说谎**（`systemHealth` 的 `healthy` 与三行"运行时间"、KPI 的「较上月 ↑ 0%」、饼图「问题分类分布」画规则严重度、折线「月度问题趋势」画证据按日、分页 `total` 装的是本次返回条数），外加「检出日期」的语义与时区双重错位，**其中 S1–S4、S6(标签)、S7、S10 按本票自己已经确立的口径就该在这一票里做掉**，而那份 5 条测试**不能**被当作"首页不再编造数据"的证据。
