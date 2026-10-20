# 运维操作手册 (R138)

## 1. 启动与停止

### 本地开发

```bash
# 启动
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000

# 或使用脚本
python scripts/quick_start.py
```

### Docker

```bash
# 启动
docker-compose up -d

# 查看日志
docker-compose logs -f api

# 停止
docker-compose down

# 重启
docker-compose restart api
```

## 2. 健康检查

| 端点 | 用途 |
| --- | --- |
| `GET /api/_health_ping` | 轻量探针(无依赖) |
| `GET /api/v1/health/live` | 存活探针 |
| `GET /api/v1/health/ready` | 就绪探针(综合检查) |
| `GET /api/v1/health/detailed` | 详细健康(含依赖) |
| `GET /api/v1/system/metrics` | Prometheus 指标 |

## 3. 日志

### 查看实时日志

```bash
# Docker
docker-compose logs -f --tail=100 api

# 本地
tail -f logs/audit.log
```

### 日志结构

```json
{
  "timestamp": "2026-06-08T13:14:56.123Z",
  "level": "INFO",
  "logger": "audit.api",
  "message": "...",
  "request_id": "uuid",
  "user_id": "uuid",
  "duration_ms": 45.2
}
```

## 4. 常见问题(故障排查)

### Q1: 启动报 SECRET_KEY 错误

**解决:** 设置 `SECRET_KEY` 环境变量,或留空让系统自动生成并持久化到 `data/.secret_key`。

### Q2: 数据库表不存在

**解决:** 运行 `python -m app.scripts.bootstrap` 或重启服务(自动建表)。

### Q3: 端口被占用

服务会自动 +1 尝试(最多 10 次)。若仍冲突:
```bash
lsof -i :8000  # 查看占用
kill -9 <pid>  # 释放
```

### Q4: Chroma 损坏

```bash
# 自动修复(开发模式)
python scripts/rebuild_vector_index.py

# 手动清理
rm -rf data/chroma/*
python scripts/import_seed_knowledge.py
```

### Q5: 限流太严

- 调整 `RATE_LIMIT_REQUESTS`(默认 60/分钟)
- 加白名单:在 `app/middleware/__init__.py` 中扩展

### Q6: 慢请求

- 查看 `audit_api_request_duration_ms` 指标
- `SLOW_REQUEST_THRESHOLD_MS=1000` 触发慢请求日志
- 检查 DB 慢查询: `audit_db_slow_queries_total`

## 5. 性能调优

### 5.1 数据库

- SQLite: 适合小规模(< 1000 并发)
- Postgres: 调大连接池 `pool_size=20, max_overflow=40`

### 5.2 缓存

- 启用 Redis:`REDIS_URL=redis://...`
- 调整 TTL:`CACHE_TTL_SECONDS=600`

### 5.3 Worker 数

- 经验值:`workers = 2 * CPU_cores + 1`
- 监控:CPU < 70% + QPS 满足即可

## 6. 安全

### 6.1 密钥轮换

```bash
# 1. 生成新密钥
python -c "import secrets; print(secrets.token_urlsafe(43))"

# 2. 更新环境变量并重启
# 3. 旧 JWT 全部失效,用户需重新登录
```

### 6.2 审计日志

- 留痕落在数据库表 `audit_events`，每行带 HMAC-SHA256 链（`prev_hash` 指向
  `seq-1` 的 hash），密钥来自 `SECRET_KEY`；空密钥直接拒绝构造（Phase 1 Task 4）。
- 离线校验：`python scripts/verify_audit_chain.py`
  - 退出码 `0` = 链连续且逐行 HMAC 对得上
  - 退出码 `1` = 有行被改过/删过，输出点名断裂的 `seq`（含 `seq` 空洞 = 尾部被删后重写）
  - 退出码 `2` = **验不了**（`EXIT_CANNOT_VERIFY`：连不上库、表不存在等）。这一态和
    `1` 的区别是"结论没取到"而不是"链坏了"，运维读数时千万别把它并到"链是好的"里
  - 退出码 `3` = 表是空的。**没有轨迹不等于合规**；确认是全新部署才用 `--allow-empty`
  - 全部行 HMAC 失败而链号连续时，输出提示"可能是密钥轮换"（`reason=suspected_key_change`），
    但这只是推断：逐行改写全部内容也会是这个形状（KNOWN_GAPS.md N49）
  - 与 `scripts/prove_pg_readiness.py` 的退出码**不是同一套**（那个没有 2，连不上 PG 走 1），
    两张表并排写在 8.4，别记串。
- ⚠️ 本段过去写作"自动哈希链校验(R116 已验证)"：那条指的是 `app/security/audit.py`
  里的实现，而它的 `AuditLogger.default()` 用 `secret=""`、`verify_hash_chain`
  在全仓 0 调用点 —— 等于从未生效（KNOWN_GAPS.md N45）。上面这条才是现在真的在跑的路径。
- `logs/audit.log.jsonl` 自 Phase 1 Task 4 起默认**停写**（`AUDIT_LOG_JSONL_MIRROR=false`）。
  需要文件镜像临时打开；依赖该文件的采集/ELK 管道需要改读库表。
  打开后覆盖的事件集合与内部写路径无关（批 2b G7）：`flush()` 与 `log_in_transaction()`
  （登录/MFA 走后者）都写同一份镜像，且都**在碰数据库之前**写 —— 这份文件的用途正是
  "库不可用时还剩什么"。代价如实说：镜像记的是"尝试记录的全集"，因此里面可能出现最终
  没落库的行（留痕在调用方事务的 SAVEPOINT 里，请求回滚它就一起没了）；两个方向都不要
  被读成"链"。权威记录始终是 `audit_events`。
- 导出:`GET /api/v1/audit/export`；查询：`GET /api/v1/audit-events`、
  `POST /api/v1/audit-events/verify`（均需 `Resource.SYSTEM` 权限，即 admin/superadmin）

#### 6.2b 链号计数器 `audit_seq_counter`：它坏了是什么形状、怎么安全补回水位

链号不再由库端自增发（PG 侧的 SERIAL 已由迁移 `2026_10_20_audit_seq_allocation` 摘掉），
而是由 `audit_seq_counter`（`name='audit_events'` 一行）在同一事务里 `UPDATE … RETURNING` 发。
两个运维事实都要记着：

- **`DELETE FROM audit_events` 拨不回号**。计数器是链状态的一部分，删行不碰它，
  所以删空重长的链首行不是 1，`verify_chain` 会报 `chain_head_not_first`
  （用例：`tests/test_chain_concurrency.py::test_wiping_rows_but_keeping_the_counter_is_a_reportable_chain_head_on_pg`）。
- **计数器那一行本身丢了，是响亮失败，不是静默补号**。链上已有 `[1, 2]` 时把那行删掉，
  `next_event_seq()` 会补一行 `value=0` 并发出 **1** 号，紧接着的审计写直接撞主键
  （`IntegrityError: duplicate key`），已有行一字不动、链仍验得过。
  注意这条与迁移的播种**口径不同**：迁移是按 `COALESCE(MAX(seq), 0)` 接水位，
  而分配器补行是按 0 —— 所以恢复时不许"让它自己补"，要显式补回水位。
  用例：`test_losing_the_counter_row_on_a_populated_chain_is_a_loud_failure_on_sqlite` / `…_on_pg`。

安全补回水位只有两条路，都在**没有并发写链**的窗口里做（`workers>1` 时先停写）：

```sql
-- 1) 行还在、只是被 UPDATE 到低于 MAX(seq)：抬回水位（幂等，绝不把号发回到已用过的区间）
UPDATE audit_seq_counter
   SET value = (SELECT COALESCE(MAX(seq), 0) FROM audit_events)
 WHERE name = 'audit_events'
   AND value < (SELECT COALESCE(MAX(seq), 0) FROM audit_events);
```

```bash
# 2) 行没了：重跑那一步迁移，让播种语句按 MAX(seq) 接回去（迁移本身幂等，实测两引擎 exit 0）
DATABASE_URL="<一次性/受控库>" .venv/Scripts/python.exe -X utf8 -m alembic downgrade -1
DATABASE_URL="<同一个库>"   .venv/Scripts/python.exe -X utf8 -m alembic upgrade head
```

补完必须当场核对，两个数都对才算恢复：

```bash
DATABASE_URL="<同一个库>" .venv/Scripts/python.exe -X utf8 scripts/verify_audit_chain.py   # 期望 exit 0
# 且 select value from audit_seq_counter where name='audit_events' >= select max(seq) from audit_events
```

**绝对不要**手填一个比 `MAX(seq)` 小的值：那等于把上面用例里那次 `duplicate key` 搬到生产上，
而且第一次冲突之前会先把链写成 `prev_hash` 断头的形状（N46 那一族，不可恢复）。
`downgrade base → upgrade head` 也不要用在有声名库里 —— 它 drop 的是整个 schema。

## 7. 灾难恢复

### RPO / RTO

| 场景 | RPO | RTO |
| --- | --- | --- |
| 单实例 | 0(本地持久化) | < 1min(重启) |
| Postgres | 5min(WAL 归档) | 30min(冷备恢复) |

### 流程

1. 启动备用实例
2. 恢复数据库(从备份)
3. 启动 API
4. 验证健康检查
5. 切流量

---

## 8. 开发机上的临时 PostgreSQL 实例（PG 侧实测用，Phase 2 Task 6A）

这一节存在的理由：**"PG 上应该没问题"在本仓长期只是推理**。Phase 1 全程在 SQLite 上验证，
`docker-compose.prod.yml` 与 `.github/workflows/main-ci.yml` 里都写了 `postgres:16-alpine`，
但从未真跑过。本机第一次有 PG 就抓到三条静默失败（`alembic upgrade head` 逐条打印、exit 0、
整个 schema 被回滚 —— `run_async_migrations()` 没 commit；trigram GIN 建在
`CREATE EXTENSION pg_trgm` 之前；`try/except Exception: pass` 把第一条真错误打成
一堆 `current transaction is aborted`）。所以规矩是：**任何 PG 结论都要带命令与真实输出**，
跑不了就写 BLOCKED 并说清缺什么，不许用推理代替实测。

### 8.1 先探可达性，再谈安装

```bash
curl -sI https://get.enterprisedb.com/postgresql/ | head -3
```
拿不到 200 就**停在这里**（PG 侧结论直接标 BLOCKED），后续步骤不许用推测补。
可达时选**不动系统**的路径：EDB 便携 zip 解压即用 —— 不装服务、不注册开机启动、
不改 PATH、不动注册表、不提权。本机实测包：`postgresql-17.11-1-windows-x64-binaries.zip`
（340,719,294 字节；解压前 `zipfile.ZipFile(p).testzip()` 应为 `None`，21903 个条目）。

### 8.2 架起来（initdb → pg_ctl → createdb）

```bash
PGHOME=/c/Users/admin/backups/pg17      # 示例：工作区之外，git 看不见；口令文件也放这里
mkdir -p "$PGHOME" && cd "$PGHOME"      # 二进制解压在 $PGHOME/pgsql，集群数据用 $PGHOME/data

# 口令现场生成、不落档：不进命令行参数、报告、提交或任何仓库文件。
# cwd 必须还是 $PGHOME（下面那条 open 写的是相对路径 pgpass），解释器给绝对路径：
PYBIN="<仓库根>/.venv/Scripts/python.exe"    # 例：/d/工作/audit/.venv/Scripts/python.exe
"$PYBIN" -c "import secrets;open('pgpass','w',newline='\n').write(secrets.token_urlsafe(24)+chr(10))"
chmod 600 pgpass

./pgsql/bin/initdb.exe -D data -U audit_test -A scram-sha-256 --pwfile=pgpass -E UTF8 --locale=C
```

起服务 —— **运维坑 1：`pg_ctl` 的 stdout 不能被管道**。`pg_ctl … | tail` 永不返回
（它拉起来的子进程占着那条管道），本仓的控制者第一次就这么挂过一回；顺手 `< /dev/null`
关掉 stdin：

```bash
./pgsql/bin/pg_ctl.exe -D data -o "-p 5433 -c listen_addresses=127.0.0.1" -l pg.log -w -t 30 start < /dev/null
./pgsql/bin/pg_ctl.exe -D data -o "-p 5433 -c listen_addresses=127.0.0.1" -l pg.log -w -t 30 status < /dev/null
```

**运维坑 2：postmaster 是"启动它的那条命令"的子进程**。在工具/CI 里把那条后台任务杀掉，
数据库就跟着死；要停就走 8.5 的 `pg_ctl stop`。

```bash
export PGPASSWORD="$(tr -d '\r\n' < pgpass)"      # 只走环境变量，不进命令行
./pgsql/bin/createdb.exe -w -h 127.0.0.1 -p 5433 -U audit_test audit_probe1 < /dev/null
./pgsql/bin/psql.exe -w -h 127.0.0.1 -p 5433 -U audit_test -d audit_probe1 -c "select version();" < /dev/null
# 实测返回：PostgreSQL 17.11 on x86_64-windows, compiled by msvc-19.44.35228, 64-bit
```

`psql` / `createdb` / `dropdb` 一律 `-w`（不弹交互提示）且 `< /dev/null`。
只绑 `127.0.0.1:5433`，不对局域网开放。

### 8.3 用它跑迁移验证（前缀只认两种）

`app/core/config.py` 的校验只接受 `sqlite+aiosqlite:///` 与 `postgresql+asyncpg://`，
写成 `postgresql://` 会当场被拒（CI 在 `main-ci.yml:301-302` 已经踩过）；asyncpg 0.32.0
已在 `.venv` 里，不需要装东西。

```bash
cd <仓库根>
export PROVE_PG_DATABASE_URL="postgresql+asyncpg://audit_test:$(tr -d '\r\n' < "$PGHOME/pgpass")@127.0.0.1:5433/audit_probe1"
.venv/Scripts/python.exe -X utf8 scripts/prove_pg_readiness.py --allow-destructive
```

`--allow-destructive` 那条会跑 `upgrade head → downgrade base → upgrade head → check`，
**会 drop 目标库的 schema**，所以 `audit_probe1` 必须是刚 `createdb` 出来的一次性库。
脚本没有任何默认库：不给环境变量退 4，指 SQLite 也退 4（在 SQLite 上报"全绿"等于什么都没证明），
`data/audit.db` 任何时候都不许指 —— 见 8.6 的 md5 判据。

### 8.4 一次真实输出（一次性库 `audit_prove2`，从零 `createdb`）

```
目标库 : postgresql+asyncpg://audit_test:REDACTED@127.0.0.1:5433/audit_prove2  (取自环境变量 PROVE_PG_DATABASE_URL)
[PASS   ] alembic_upgrade_head#1                      exit=0 :: …Running upgrade … -> 2026_10_20_bid_review_artifacts…
[PASS   ] alembic_downgrade_base                      exit=0 :: …Running downgrade 0001_baseline_schema -> …
[PASS   ] alembic_upgrade_head#2                      exit=0 :: …
[PASS   ] alembic_check(N72)                          exit=0 :: INFO  [alembic.ddl.postgresql] Detected sequence named 'audit_events_seq_seq' as owned by integer column 'audit_events(seq)', assuming SERIAL and omitting
[PASS   ] pg_reachable                                PostgreSQL 17.11 on x86_64-windows …
[PASS   ] domain_table_count                          public 下域表 17 张（下限 15）
[PASS   ] pg_index:ix_knowledge_title_trgm            在 pg_indexes 里
[PASS   ] pg_index:ix_knowledge_search_vector         在 pg_indexes 里
[PASS   ] pg_index:ix_query_stats_created             在 pg_indexes 里
[PASS   ] pg_extension:pg_trgm                        pg_extension = ['pg_trgm', 'plpgsql', 'unaccent']
[PASS   ] pg_extension:unaccent                       同上
[PASS   ] fk_constraint_count                         全库 FK 约束 7 条（期望 7）
[PASS   ] fk:audit_findings_has_no_constraint(N42)    audit_findings 上 0 条 FK —— 这一列不受数据库保护
[PASS   ] fk:reports_rejects_bogus_project_id         sqlalchemy.exc.IntegrityError: (…ForeignKeyViolationError)
                                                        violates foreign key constraint "reports_project_id_fkey"
[PASS   ] fk:audit_findings_accepts_bogus_project_id  PG 也接受了（该列无 FK 保护）
[BLOCKED] chain_rollback_leaves_no_seq_gap(N46)       6B 未交付：next_event_seq 事务内分配尚未交付
[BLOCKED] chain_concurrent_writes_verify_ok           6B 未交付：pg_advisory_xact_lock 与 8 路并发用例尚未交付
小计: PASS=15 FAIL=0 BLOCKED=2
结论: 没有 FAIL，但有 BLOCKED —— 缺的东西已逐条写明，这不是绿灯。
```

退出码：`0` 全 PASS / `1` 有 FAIL / `3` 有 BLOCKED（**不是绿灯**）/ `4` 没有目标库或不是 PG。
**本脚本没有 2 这一态**："连不上 PG"走 FAIL=1（实测：端口写成没人听的 5439 → `pg_reachable` FAIL、
exit 1，见下面那段），**不是**静默跳过。别和 `scripts/verify_audit_chain.py` 的口径混读，
那个脚本的 `2` 是 `EXIT_CANNOT_VERIFY`（连不上库 / 表不存在），两边的数字不是同一套：

| 命令 | 0 | 1 | 2 | 3 | 4 |
|------|---|---|---|---|---|
| `scripts/prove_pg_readiness.py` | 全 PASS | 有 FAIL（含连不上 PG） | ——（没有这一态） | 有 BLOCKED、无 FAIL | 没给库地址 / 给的不是 PG |
| `scripts/verify_audit_chain.py` | 链完整 | 链断/被改（点名 seq） | 验不了（连不上、表不存在） | 表是空的，无轨迹可验 | ——（没有这一态） |

Task 6A 交出去时注定是 `3`：F 组（链的空洞与并发）归 6B。读法上有一处取样口径要知道：
每条 alembic 项的 detail 只取合并输出的**最后一行**（脚本里的 `_tail(proc, 1)`），
所以 `alembic_check(N72)` 显示的是最后那条 INFO 而不是 `No new upgrade operations detected.` ——
后者在同一次子进程输出里，退出码 0 才是判据，detail 只是给人看的摘要。

连不上 PG 时的形态（把端口写成没人听的 5439 实测）：

```
[FAIL   ] pg_reachable    builtins.ConnectionRefusedError: [WinError 1225] 远程计算机拒绝网络连接。
           缺什么   : 一个能连上的 PostgreSQL。按本节 8.2 的 initdb/pg_ctl/createdb 三步起实例。
小计: PASS=0 FAIL=1 BLOCKED=6     退出码 1
```

### 8.4b Task 6B 之后：F 组已经变成实测，还多了一个环境变量（2026-10-20）

上面 8.4 那份是 **6A 的历史快照**，两处数字今天已经不一样，别照抄：

* `alembic check` 的日志不再出现 `audit_events_seq_seq`（迁移 `2026_10_20_audit_seq_allocation`
  把 `audit_events.seq` 的 SERIAL 默认值与序列摘掉了 —— 实测 psql：
  `column_default` 为空、`pg_get_serial_sequence('audit_events','seq')` 返回 NULL、
  `information_schema.sequences` 里 `audit_events%` 剩 0 条），只剩 `query_stats_id_seq`；
* `domain_table_count` 从 17 → **18**（新增 `audit_seq_counter`）—— 修复轮 1 起这一项已经
  **改名并换判据**：`domain_table_count`（`>= 15`）→ `domain_table_set`（与
  `Base.metadata` ∪ `alembic/migration_only.py` 登记表**集合相等**）。理由：15 这个下限在
  实测 18 张的库上有余量，"链上某张表整体失踪"照样能绿。真实对照（一次性库 `fix6a_prove`，
  手工 drop 掉 `audit_seq_counter` 与 `query_stats` 之后）：
  `alembic_version_at_head` 仍 PASS、`domain_table_set` FAIL 并点名
  `失踪 ['audit_seq_counter', 'query_stats']`（库里 16 张 ≥ 旧下限 15，旧判据会绿）。
  0 张必红的静默回滚探针保留。
* 新增 `alembic_version_at_head`：docstring 从 6A 起就承诺的"`alembic_version` 等于
  `alembic heads`"那一条，修复轮 1 才真的实现（不实现的承诺已删掉，现在是断言）。
* 原先两条 BLOCKED（`chain_rollback_leaves_no_seq_gap(N46)`、
  `chain_concurrent_writes_verify_ok`）现在是真跑真判的 PASS，全量小计
  `PASS=17 FAIL=0 BLOCKED=0`、**exit 0**（改前是 `PASS=15 FAIL=0 BLOCKED=2`、exit 3）；
  修复轮 1 把 C 组那两项换/加进去之后实测 **`PASS=18 FAIL=0 BLOCKED=0` / exit 0**
  （17 张受管模型表 + 迁移专属的 `query_stats`，`domain_table_count` 是被 `domain_table_set`
  **替换**而不是新增，所以总数从 17 只 +1）。
  F1 无残迹（外层事务回滚，实测库内行数 `8 → 8`），F2 要 8 个事务真并发提交，
  所以与 B 组一样受 `--allow-destructive` 管；不给旗标时 F2 仍是 BLOCKED（不是 skip）。
* 读法：从修复轮 1 起**每一行都跟着打命令/来源**（旧版只在非 PASS 时打），
  所以读输出不需要再猜某一项是怎么来的。

链本身在 PG 上的并发/回滚行为还有一批 pytest 用例（`tests/test_chain_concurrency.py`），
它们靠第三个变量找目标库，**同样只许指向一次性库**：

```bash
cd <仓库根>
./pgsql/bin/createdb.exe -w -h 127.0.0.1 -p 5433 -U audit_test fix6a_chain < /dev/null
export TEST_PG_DATABASE_URL="postgresql+asyncpg://audit_test:$(tr -d '\r\n' < "$PGHOME/pgpass")@127.0.0.1:5433/fix6a_chain"
.venv/Scripts/python.exe -X utf8 -m pytest tests/test_chain_concurrency.py -q -p no:cacheprovider
# → 16 passed：9 条 PG-only（打到 TEST_PG_DATABASE_URL），7 条各自在 tmp 里新建 SQLite
```

**修复轮 1 之后不用再手工先跑 `alembic upgrade head`**：本模块的 autouse fixture
`_pg_target_at_head` 自己跑那一步并检查退出码，再把 `alembic_version` 与 `alembic heads`
比对，对不上直接 **fail**（不是 skip）。这就是评审 Important #2 的落点 —— 在那之前，
指着一张**从没跑过迁移**的库（`_pg_database()` 用 `env="test"`，`Database.init()` 直接
`create_all`，而模型侧 `autoincrement=False` 本来就渲染不出 SERIAL）也能 `10 passed`，
于是迁移里的 `ALTER COLUMN seq DROP DEFAULT` 与 `DROP SEQUENCE IF EXISTS` 两句
**没有任何一条用例能红**。2026-10-20 在同一张"create_all 出来、没 stamp"的库上实测两次：
**改前 10 passed → 改后 16 errors**，报错文案点名"这条用例证明的是迁移的结果，不是模型的结果"。
守卫自己也有两条能红的用例（SQLite 上造 create_all 形状、PG 上临时 drop `alembic_version`
再 `stamp head` 复位），见 `test_migration_head_guard_rejects_*`。

`TEST_PG_DATABASE_URL` 取不到时那九条**跳过**（reason 里点名 SQLite 侧已被哪几条用例覆盖）。
那七条 SQLite 对照用例**自带临时库**，所以它们在 CI 的 PG job（`DATABASE_URL=postgresql+…`）上
同样成立 —— 这一点是实测过的，不是推出来的。脚本与用例都绝不把 `data/audit.db` 当目标库。

### 8.5 收尾（这台机器上留下的东西必须能清干净，见 KNOWN_GAPS N73）

```bash
cd "$PGHOME" && export PGPASSWORD="$(tr -d '\r\n' < pgpass)"
./pgsql/bin/psql.exe -w -h 127.0.0.1 -p 5433 -U audit_test -d postgres \
  -c "drop database if exists audit_probe1" -c "drop database if exists audit_prove2" < /dev/null
./pgsql/bin/pg_ctl.exe -D data -m fast stop < /dev/null
```
然后 `rm -rf /c/Users/admin/backups/pg17`（zip、集群 `data/`、口令文件 `pgpass` 一起没了）。
注意 `$PGHOME/data` 是 PG 集群目录，**与本仓的 `data/` 无关**，别删错。

### 8.6 跑 PG 作业前后各查一遍的判据

```bash
cd <仓库根> && md5sum data/audit.db
# 期望（N71 第二笔击穿后的好值，2026-10-20 13:00:45 起）：34f932625de00348c203cf15c5c78369
```

旧值 `25e0e101406d7990b02df2c1ca9f88bd`（第一次击穿前）与 `77b52d1ab956dcaec4e54e3b452918e2`
（第二次击穿前，形状是"缺 `audit_seq_counter`"）都已作废，别再挂着当绿灯。
值变了就说明有人把迁移或测试指到了开发库上（N71 记的正是这两次破口）。

**这条判据今天不再靠人肉**：`tests/conftest.py` 里的 session autouse 哨兵 `guard_dev_database`
会在每次跑套件时于会话首尾各取一次 `(size, mtime_ns, md5, -wal)` 指纹并比对，
漂移直接 raise（详见 `docs/KNOWN_GAPS.md` N71 与 `tests/test_dev_db_sentinel.py`）。
要把期望值钉死（例如 CI 或验收轮）就显式设 `AUDIT_DB_EXPECTED_MD5=<md5>` ——
不设时哨兵按"运行前读到的值"作基线，也就是说它保证的是"这一趟套件没写开发库"，
而不是"这台机器的开发库就是那个好形状"。

另外两条：`alembic check` 必须在 PG 与 SQLite 上**同时** exit 0
（N72，`prove_pg_readiness.py` 的 `alembic_check(N72)` 一项）；FK 那三例的结论见
`docs/KNOWN_GAPS.md` N54 与 `tests/test_fk_reality.py`。

### 8.7 第三个坑：MSYS 的 `env` + 相对路径 python 会"假装跑过"

```
$ env -u DATABASE_URL .venv/Scripts/python.exe -c "print('hi')"   → 无输出，exit 0（实测两次）
$ .venv/Scripts/python.exe -c "print('hi')"                      → hi
```
在这台机器的 bash 上，`env` 配**相对路径**的 Windows 可执行文件会什么都不跑还回 0 ——
"命令成功了"而实际什么都没执行，正是本任务要消灭的形状。临时改环境请用行内形式
`VAR=value .venv/Scripts/python.exe …`，或者写绝对路径。

---

## 9. CI 的本机镜像：`scripts/ci_local.py`（Phase 3 Task 2）

`.github/workflows/main-ci.yml` 608 行、10 个 job，**从来没有 runner 跑过**（本仓无远端、本机无
docker）。这一节回答的是"CI 会跑什么、在这台机器上跑出来是什么结论"，一条命令即可复核。

### 9.1 怎么用

```bash
.venv/Scripts/python.exe -X utf8 scripts/ci_local.py --list           # 看清单（不执行任何东西）
.venv/Scripts/python.exe -X utf8 scripts/ci_local.py --list --json     # 同一份清单的机器可读形状
.venv/Scripts/python.exe -X utf8 scripts/ci_local.py --job code-quality
.venv/Scripts/python.exe -X utf8 scripts/ci_local.py --job security-scan   # 今天 exit 1（真红）
```

`--job` 的名字只能是 YAML 里的 10 个 job 名之一；**YAML 那边每个 job 的检查类 run 步骤现在就是
一行 `python -X utf8 scripts/ci_local.py --job <name>`**，所以 CI 与本机会得出同一结论。

### 9.2 退出码口径（与 `prove_pg_readiness.py` / `prove_migration_paths.py` 一致）

| 码 | 含义 | 注意 |
|---|---|---|
| 0 | 没有阻断性 FAIL、也没有 BLOCKED | 只有 `blocking=False` 的步骤失败时也返回 0（镜像 YAML 的 `continue-on-error`），输出里会写 `FAIL(非阻断)` 并进小计 |
| 1 | 至少一条**阻断性** FAIL | 这就是 CI 会红的地方 |
| 3 | 没有 FAIL，但有 BLOCKED | **不是绿灯**：缺什么已逐条写在输出里 |
| 2 | 用法错误（job 名不在清单里） | |

### 9.3 本机今天的实测结论（2026-10-20）

| job | 本机结论 | 原因 |
|---|---|---|
| `code-quality` | ruff / mypy / check_type_debt 三条 PASS；`ruff format --check` 非阻断 FAIL（403/413 文件待重排）；install 镜像 BLOCKED → **exit 3**（见 KNOWN_GAPS N82） | 格式化基线未建立 |
| `frontend-checks` | eslint PASS（0 errors / 259 warnings）、tsc PASS、`npx vitest run` **FAIL** → **exit 1** | vitest 是 Phase 3 Task 2 **新增**的检查，红归 Task 4 |
| `security-scan` | pip-audit **FAIL**（`Found 149 known vulnerabilities in 8 packages`）、bandit **FAIL**（2 处 HIGH B324）、safety BLOCKED（没装）、install 镜像 BLOCKED → **exit 1** | N79 / N81 |
| `unit-tests` | 4 条全 BLOCKED → **exit 3**，pytest 一条都没跑 | 它的 PostgreSQL 是 `localhost:5432` 的 service 容器，本机没有（R4 / N80） |
| `integration-tests` | schema gate / 两条 pytest / 起服务 = BLOCKED；新增的 `prove_migration_paths.py` 实跑后按子脚本的三态映射成 BLOCKED → **exit 3** | 同上；PG 停着 |
| `repo-hygiene` | PASS → **exit 0** | `git diff --staged --name-only` + `main-ci.yml` 那份黑名单正则 |
| `docker-build` / `deploy-staging` / `deploy-production` / `generate-changelog` | 全部 BLOCKED → **exit 3**，且**从不执行任何命令**（`argv=None`） | 本机无 docker、无 AWS 凭据、无 release 事件；本地绝不跑部署/公网（契约测试钉住这条） |

### 9.4 两个必须知道的开关

* **PG 复测开关**：`CI_LOCAL_PG_URL=postgresql+asyncpg://audit_test:…@127.0.0.1:5433/…`
  会让 `unit-tests` / `integration-tests` 的可达性探针与注入的 `DATABASE_URL` 一起改指本机
  临时实例（8.2 起法）。不设时默认指 CI 那套 `localhost:5432`，本机就是 BLOCKED。
  **本脚本永远不自己去起 PostgreSQL，也永远不降回 SQLite 报 PASS。**
* **git 的 `safe.directory`**：`_job_env()` 给每个子进程注入
  `GIT_CONFIG_COUNT=1 / GIT_CONFIG_KEY_0=safe.directory / GIT_CONFIG_VALUE_0=*`。
  这不是形式主义：同一台机器、同一个 `git.EXE`，实测去掉这三个变量后
  `git diff --staged --name-only` 返回 **rc=129**（`error: unknown option 'staged'` —— 因为
  仓库根本没能被认下来），注入后 **rc=0**。也就是说没有这句注入，`repo-hygiene` 在本机就是
  一条假红。脚本**从不写全局 git 配置**，也从不把 git 调用失败记成 PASS。

### 9.5 跑完会留下什么

`bandit -o bandit-report.json`（`main-ci.yml` 的 artifact 路径，同名保留）与
`type-annotation-debt.md`（原来是 `… | tee`，本机由脚本落盘）会写在仓库根，
**两者都不在 `.gitignore` 里**：提交前确认 `git status` 里没有它们。
`integration-tests` 会调 `scripts/prove_migration_paths.py`，它只在
`C:/Users/admin/backups/` 下建一次性库，`data/audit.db` 全程只读（脚本自己打印首尾 md5 对比）。

### 9.6 改哪一边

改 CI 会跑什么 = 改 `scripts/ci_local.py` 的 `STEPS`。YAML 里不该再出现测试命令本体；
`tests/test_ci_local_contract.py` 钉住两件事：两边的 job 键集合相等、部署类 job 的每条 step
`argv is None`。step 名里的 `(:NN)` 是**改造前**的 YAML 行号，只当溯源用，行号漂了不会变红。

