# 审计系统部署指南 (R139)

## 部署架构 (Docker / Compose / K8s)

```
┌──────────┐     ┌──────────┐     ┌──────────┐
│ Browser  │ ──→ │  Nginx   │ ──→ │   API    │
└──────────┘     │(可选)    │     │ (FastAPI)│
                 └──────────┘     └────┬─────┘
                                      │
                    ┌─────────────────┼─────────────────┐
                    ↓                 ↓                 ↓
              ┌──────────┐     ┌──────────┐     ┌──────────┐
              │Postgres  │     │  Redis   │     │ Chroma   │
              │(主数据)  │     │ (缓存)   │     │ (向量)   │
              └──────────┘     └──────────┘     └──────────┘
```

## 快速开始 (开发)

```bash
# 1. 克隆代码
git clone <repo> && cd audit-system

# 2. 配置环境
cp .env.example .env
# 编辑 .env 设置 SECRET_KEY 等关键变量

# 3. 启动服务
docker-compose up -d

# 4. 验证
curl http://localhost:8000/api/_health_ping
# 应返回: {"status":"ok"}

# 5. 默认登录
# 用户名: admin
# 口令：**本手册不贴值**（`docs/` 是入库的，凭证不落任何会被归档的地方）。给出处：
#   - 开发态：`data/.generated_admin_password` —— F-1/N62 修后它是开发态权威口令（OPERATIONS §6.1b）
#   - 测试态：`tests/conftest.py` 里 `os.environ.setdefault("DEFAULT_ADMIN_PASSWORD", …)` 那一行
#   - 生产态：必须由环境变量 `DEFAULT_ADMIN_PASSWORD` 给出，否则 `app/core/config.py` 拒绝启动
# 上一版这一行印着口令值，还说"启动日志会显示" —— 两句都是假的：
# 值不该进文档（HUSH 在 `start.bat` 里刚删掉同一句话，发现 F-1），而 F-1 之后生成一次即持久复用，
# 启动日志只说"已在 … 生成开发态 admin 口令并持久复用"，**不印值**（`README` 甚至否认存在默认口令，
# 与那句互相打脸 —— 独立复审 R2 I-5）。
```

## 生产部署

### 1. 准备

```bash
# 创建部署目录
mkdir -p /opt/audit-system
cd /opt/audit-system

# 复制 docker-compose.yml 和 .env
cp /path/to/docker-compose.yml .
cp /path/to/.env .

# 生成强密钥
python -c "import secrets; print('SECRET_KEY=' + secrets.token_urlsafe(43))" >> .env
```

### 2. 启动(完整栈)

```bash
# 启动 API + Redis + Postgres + Nginx
docker-compose --profile postgres --profile nginx up -d

# 查看状态
docker-compose ps
docker-compose logs -f api
```

容器起来不等于库升到了 head：`docker-entrypoint.sh:14` 跑的是裸 `alembic upgrade head`，
**迁移失败即启动失败**（这是设计如此）。如果日志里看到
`table audit_findings already exists`，这个库是被开发模式的 `create_all` 塑形过的存量库，
见下面「存量库（曾被开发模式起过服务）如何修复」。

### 3. 数据迁移

```bash
# ① 建表 / 升 schema —— 这一步是 alembic 的职责，别的脚本都替代不了
docker-compose exec api alembic upgrade head

# ② 一条命令给出四条路径的证据（全新 SQLite / 本仓开发库形状的副本 / 运维目标库 / PG）
#    要求：没有 FAIL；BLOCKED 只允许是"这台机器确实没有的东西"（例如 PG 没起）
docker-compose exec api python scripts/prove_migration_paths.py --allow-destructive

# 导入知识库
docker-compose exec api python scripts/import_seed_knowledge.py
```

> 上面 ② 这一条**在本机（Windows、无 docker）没有实跑过容器版本**，所以 KNOWN_GAPS N74 记 🔶
> 而不是 ✅。脚本本身在修复轮 R10 里改成了在容器里也能跑的形状：解释器取
> `sys.executable`（镜像里是 `/usr/local/bin/python`，`Dockerfile:35/:88` 把依赖装在
> `/usr/local`，镜像里**没有 `.venv`** —— 上一轮脚本写死 `.venv/Scripts/python.exe`，
> 照本节命令执行必然 exit 4），scratch 目录取 `PROVE_MIG_SCRATCH_DIR`，没给就落
> `tempfile.gettempdir()`（POSIX 上是 `/tmp`，上一轮的默认值 `C:/Users/admin/backups`
> 在容器里不是绝对路径，同样一进门就 exit 4）。
> **本机实跑的是等价命令**（见下面「存量库如何修复」小节贴的真实输出）。
> 容器里第一次真跑之后请把小计行贴回本节，N74/N74(ii) 才升 ✅。
>
> **2026-10-21 更新（收口动作，N84 的 PG 半在此结案）**：`--allow-destructive` 已经在本机的 5433 实例上
> **真跑过**（不是容器）—— `prove_migration_paths.py` = `小计: PASS=24 FAIL=0 BLOCKED=0` / exit 0，
> `prove_pg_readiness.py --allow-destructive` = `PASS=22 FAIL=0 BLOCKED=0` / exit 0，命令序列、
> 一次性库的建与删，以及撞到的三个坑（`pg_ctl` 的 stdout 不许接管道；`--target-url` 必须是存在的
> 带盘符绝对路径；`psql` 不在 PATH 上时 P 组如实 exit 4）都记在 `docs/OPERATIONS.md` 8.4c。
> **这不等于容器版验过了**：`docker-compose exec api …` 这条仍未跑（本机 `command -v docker` 为空），
> 所以 N74/N74(ii) 保持 🔶，容器第一次真跑后仍要把小计行贴回来。

> **建表由 alembic 负责；`app.scripts.bootstrap` 只建默认管理员与演示数据。**
> `app/scripts/bootstrap.py:141` 只调 `db.init()`，而 production 分支的 `db.init()` 只
> `SELECT 1` 探连通性，**实测不建任何表**（KNOWN_GAPS N74(ii)）。所以旧文档里
> 「初始化数据库 = 跑 bootstrap」那一步照做之后库里一张表都没有 —— 现在已改成上面 ① ②。

#### 存量库（曾被开发模式起过服务）如何修复

现象有两层，别只修第一层：

1. **起不来**：`alembic upgrade head` 报
   `sqlite3.OperationalError: table audit_findings already exists`（或 `audit_events` /
   `bid_review_artifacts` / `audit_seq_counter` 之一），exit 1，容器随之起不来
   （`docker-entrypoint.sh:14` 是裸跑，迁移失败即启动失败）。
2. **起来了也 500**：库里那张表是 `create_all` 按当时的模型建的，之后就地改写进修订的列
   （`audit_findings.reviewed_by` / `reviewed_at`）不会被补上，`create_all(checkfirst=True)`
   也救不了（表已存在）。本仓 `data/audit.db` 就是这个形状：14 列里只有 12 列。

成因：开发模式用 SQLAlchemy `create_all` 直接建表，schema 的形状来自模型而不是迁移，
而 `alembic_version` 停在旧修订上。

判据 —— **对你的库**跑这一条（`--target-url` 就是给这个用的；X 组测的是本仓开发库的
**形状副本**，不能替你回答"我的库好了吗"）：

```bash
.venv/Scripts/python.exe -X utf8 scripts/prove_migration_paths.py \
  --target-url "sqlite+aiosqlite:///D:/绝对路径/一次性副本.db"
```

本机实跑输出（2026-10-20 修复轮，原件 `data/audit.db` 全程只读、md5 未变）：

```
[PASS   ] target:upgrade_head(N74)                          exit 0
[PASS   ] target:full_columns_select(R8)                    目标库升到 head 后，4 个尾部修订声明的全列逐表 SELECT 全部查得动
小计: PASS=17 FAIL=0 BLOCKED=7      结论: 没有 FAIL，但有 BLOCKED（PG 实例今天故意停着 + X 组之外的项没轮到）
```

副本修完之后 `PRAGMA table_info(audit_findings)` 是 **14 列**，
`select id, reviewed_by, reviewed_at from audit_findings` 查得动 —— 这两句就是
"从起不来变成跑得动"的分界，也是常驻判据
`tests/test_migration_idempotent_replay.py::test_shaped_replay_leaves_every_column_the_revisions_declare`
今天红着逼出来的那一条。

尾部 4 个修订（`2026_10_18_audit_trust_tables` → `2026_10_18_audit_events_chain` →
`2026_10_20_bid_review_artifacts` → `2026_10_20_audit_seq_allocation`）现在的形状：
表/索引已在就跳过建、**缺的列与缺的索引按本修订自己的定义补上**（`ensure_columns()` →
`op.add_column`，列定义只有 `_table_columns()` 这一份，补列与建表不可能说成两样）；
补完仍缺就抛 `RuntimeError: … 缺列 […]`。列与索引的**定义文字一个字没改**。

⚠ 两条边界：
- 修的是**你指给它的那个库**。`data/audit.db` 是 N74 的形状样本，md5 被
  `tests/conftest.py` 的会话哨兵钉住（2026-10-23 决策 A 起重钉的好值 `e3bc3f69e50025fdcd4ce927bd4cdc18`，
  换值原因与账见 `docs/OPERATIONS.md` §0.7），
  脚本与常驻判据都只在它的**副本**上动手。若你确实把某个库当开发库用并就地补了列，
  它的 md5 会变，要按哨兵提示更新 `AUDIT_DB_EXPECTED_MD5`，否则下一条测试会话就红。
- 补列路径只对**可空列**或空表安全。库里已有行又缺 NOT NULL 列时，
  `ALTER TABLE ADD COLUMN` 会直接报错 —— 那是有意的响亮失败（没人有权凭空缺造默认值），
  需要一条带 backfill 的独立修订。

注意：修好的库能启动、能升到 head，但 `alembic check` 仍可能报一批
**create_all 时代留下的**漂移（本仓开发库副本重放到 head 后实测 **21 处**提议，
口径是 alembic autogenerate 的 `Detected …` 行数；全是 `projects`/`users`/
`knowledge_items`/`outbox_messages` 等**别的表**上"模型有 `index=True` 而库里没有"的索引，
加 `users.mfa_enabled` 一列）。`audit_findings` 那两列已经不在清单里了 —— 就是本轮
`add_column` 补掉的（补之前 23 处，补之后 21 处）。剩下的属于另一族，
需要一条独立的 `add_index` 修订来清，不属于"能不能启动"这一族。

### 4. 反向代理 (Nginx)

部署目录 `deploy/nginx.conf`:

```nginx
events { worker_connections 4096; }
http {
  upstream api { server api:8000; }
  server {
    listen 80;
    server_name audit.example.com;
    client_max_body_size 100M;

    location / {
      proxy_pass http://api;
      proxy_set_header Host $host;
      proxy_set_header X-Real-IP $remote_addr;
      proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
      proxy_set_header X-Forwarded-Proto $scheme;
    }
  }
}
```

## 扩缩容

> ⚠️ **先读这一段：用 SQLite 作为数据库时，本系统今天只能跑单进程。**
> `app/main.py` 的 console 入口硬编码 `workers=1  # 单 worker 避免 SQLite 锁`，
> 而 `audit_events` 防篡改哈希链的正确性就建立在这个单写者假设上
> （`app/services/chain_audit.py`：`prev_hash` 按"`seq-1` 那一行"定位，
> 进程内的写锁 `_write_lock()` **按事件循环分桶、跨进程无效**）。
> 多进程写同一条链会分配出交错不了的 seq 与 `prev_hash=""`，把链**永久写坏且不可恢复**
> （这笔账记在 `docs/KNOWN_GAPS.md` **N46**，与它同源的还有 N47(a) 的残余局限）。
>
> 因此下面这些"多副本/多 worker"的写法**在 SQLite 部署上不适用**，
> 本节只在使用 PostgreSQL 时才成立。多 worker 的前置条件（两者都要满足）：
>
> 1. 数据库换成 PostgreSQL（`DATABASE_URL=postgresql+asyncpg://…`）；
> 2. 链的写入侧改成数据库级串行化（`pg_advisory_lock` 或 `SELECT … FOR UPDATE`
>    锁住前驱行，见 N46 —— 本仓库 `alembic/env.py:79` 已有 advisory lock 的先例）。
>
> 在那之前，`docker-entrypoint.sh` 虽然按 `--workers "${WORKERS:-1}"` 读环境变量，
> **不要设置 `WORKERS`**（默认 1 是当前唯一被测试过的取值），也不要上多副本。
> 需要更多吞吐时，先把上面两笔账还掉，再回来调这里。

### 水平扩展（仅 PostgreSQL，且 N46 已解决）

```yaml
# docker-compose.yml 中
services:
  api:
    deploy:
      replicas: 4
    # 或
  api:
    command: ["python", "-m", "uvicorn", "app.main:app", "--workers", "4"]
```

### 垂直扩展

SQLite 部署下**不要**这样做（本节以前写的 `WORKERS=8 docker-compose up -d` 与链的
单写者前提直接冲突，属于文档错误，2026-10-19 撤掉）：

```bash
# ✗ 错误示范：SQLite + 多 worker = 审计链可被写坏（N46），不要执行
# WORKERS=8 docker-compose up -d
```

单进程内的容量调整（加 CPU/内存、加大连接池与 `busy_timeout`）不需要改 `WORKERS`。
真要横向扩展，按本节开头的前置条件走 PostgreSQL + advisory lock，并补一次
`python scripts/verify_audit_chain.py` 作为上线校验。

## 备份与恢复

```bash
# 备份
docker-compose exec postgres pg_dump -U audit audit | gzip > backup_$(date +%Y%m%d).sql.gz
tar czf chroma_$(date +%Y%m%d).tgz /var/lib/docker/volumes/audit-system_audit_chroma

# 恢复
gunzip -c backup_*.sql.gz | docker-compose exec -T postgres psql -U audit audit
```

## 监控

```bash
# Prometheus 指标
curl http://localhost:8000/api/v1/system/metrics

# 健康检查
curl http://localhost:8000/api/v1/health/detailed

# 关键指标
- audit_api_requests_total
- audit_api_request_duration_ms
- audit_db_slow_queries_total
- audit_cache_hits_total / audit_cache_misses_total
```

## 故障排查

详见 `docs/OPERATIONS.md`。
