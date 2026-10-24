# 新手上手指南 (R276-R285)

## 5 分钟快速启动

### Windows
```bash
git clone <repo>
cd audit
start.bat
```

### Linux / macOS
```bash
git clone <repo>
cd audit
./start-all.sh          # 本仓的脚本名是 start-all.sh（没有 start.sh）；
                        # 常用开关：--no-browser / --skip-deps / --port <port>
```

启动后:
- 前端: http://localhost:5173
- 后端: http://localhost:8000
- API 文档: http://localhost:8000/api/docs

## 默认账号

| 角色 | 用户名 | 口令从哪来（本手册不贴值） |
|------|--------|------|
| 管理员 | `admin` | 设了 `DEFAULT_ADMIN_PASSWORD` 就用它；没设时首次启动**随机生成**并写入 `data/.generated_admin_password`，`cat` 一下就有 |
| 审计员（演示账号） | `auditor` | **只在 `env` 为 development/test 或 `debug=True` 时创建**（条件在 `app/scripts/bootstrap.py:98`）—— 开着 debug 的生产部署也会拿到它。它的口令今天是 `app/scripts/bootstrap.py` 里的一处源码字面量，不是可用的生产凭据 —— D4 已把"改成随机生成 + 单独落文件"登记为待办（改动会波及 7 处拿这个常量当准绳的测试） |
| 观察者 | —— | **本产品今天不创建这个账号**。本表从前在这里写过它的用户名与口令，全新安装之后那个登录必然 401（D4 实测读数）；要一个只读角色请自己建用户，并按 `app/core/permissions.py` 的矩阵授权 |

> **首次登录后请立即修改密码！** 文档里出现的那个"默认口令"从来不是可以拿去生产的东西：
> 一个写在入库文件里的口令，等于给所有照这份文档部署的系统发了同一把钥匙。

## 核心概念

### 1. 项目 (Project)
一次完整的审计任务,包含:
- 项目信息(名称、期间、被审计单位)
- 审计证据(Evidence)
- 审计问题(Issues)
- 工作底稿(Workpaper)
- 报告(Report)

### 2. 知识库 (Knowledge Base)
- **法规库**: 审计相关的法律法规
- **问题库**: 历史审计发现的问题及处理建议
- **案例库**: 同行业审计案例参考

### 3. 工作底稿 (Workpaper)
审计过程的"草稿纸",记录:
- 抽样数据
- 计算过程
- 分析结论
- 索引到证据

### 4. 报告 (Report)
最终交付物,基于以上材料自动生成 Markdown/HTML/JSON 格式。

## 常见任务

### 创建项目并生成报告
1. 进入"项目" → 新建项目
2. 上传文档 / 添加证据
3. 系统自动抽取审计问题
4. 进入"报告" → 选择项目 → 一键生成
5. 检查并定稿

### 使用知识库辅助
1. 进入"知识库"
2. 搜索相关法规 / 案例
3. 一键引用到工作底稿

### 高级功能
- **API 集成**: 见 `docs/adr/` 与 `/api/docs`
- **Webhooks**: 在管理后台订阅事件
- **API Keys**: 在管理后台创建外部系统凭证

## 故障排查

| 现象 | 解决方案 |
|------|----------|
| 启动后 8000 端口占用 | `netstat -ano \| findstr :8000` 然后 `taskkill /PID <pid> /F` |
| 前端白屏 | 检查 `.env.development` 的 `VITE_API_BASE_URL` |
| 数据库锁定 | 等待 30s(已设 busy_timeout) |
| AI 调用失败 | 检查 `LLM_API_KEY` 与 `LLM_BASE_URL` |

## 联系

- 问题反馈: 提交 GitHub Issue
- 安全问题: security@example.com
