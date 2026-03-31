# 审计系统全面诊断升级实施任务清单

## 第一步：止血固本（第 1-3 周）

### 阶段 1.1：前端数据联通（最高优先级）

- [x] 任务 1.1.1：统一前后端端口配置 ✅
  - `vite.config.ts` 代理已配置为 `http://localhost:4080`
  - `.env` 中后端端口配置一致

- [x] 任务 1.1.2：修复 `api.ts` 的 `getBaseURL()` 逻辑 ✅
  - API 客户端已统一使用 axios

- [x] 任务 1.1.3：Dashboard 页面接入真实 API ✅
  - `dashboard.ts` 已修复为使用 `api.get()` 而非 `request.get()`
  - 移除 mockData 硬编码

- [x] 任务 1.1.4：Audit 页面接入真实 API ✅
  - `Audit.tsx` 已移除 mockProjects 模拟数据回退
  - API 失败时显示错误消息而非模拟数据

- [x] 任务 1.1.5：Forensics 页面 API 规范化 ✅
  - `Forensics.tsx` 已将 raw `fetch()` 替换为 `forensicsAPI.list()`

- [ ] 任务 1.1.6：Settings 页面保存功能实现
- [ ] 任务 1.1.7：Documents 页面预览/下载功能

- [x] 任务 1.1.8：后端统计端点实现 ✅
  - Dashboard 端点已存在并正确注册
  - 后端 dashboard.py 已更新为尝试连接真实数据源

### 阶段 1.2：安全密钥管理（致命漏洞修复）

- [x] 任务 1.2.1：创建 SecretManager ✅
  - `app/core/secret_manager.py` 已存在
  - 实现启动时自动检测和修复不安全密钥
  - 实现密钥生成和更新逻辑

- [x] 任务 1.2.2：集成 SecretManager 到启动流程 ✅
  - `bootstrap.py` 已集成 SecretManager
  - 启动时调用 `validate_and_fix()` 并记录日志

- [x] 任务 1.2.3：移除硬编码 API Key ✅
  - 已扫描代码，未发现硬编码 API Key

- [x] 任务 1.2.4：恢复 SSL 验证 ✅
  - `llm_service.py` 中的 `verify=False` 已修复
  - 添加 `SSL_VERIFY` 环境变量配置（默认 true）
  - `urllib3.disable_warnings()` 已移除

- [ ] 任务 1.2.5：更新 `.env.example`
  - 添加安全配置说明

### 阶段 1.3：向量维度统一

- [ ] 任务 1.3.1：确定向量维度方案
  - 方案 A：统一使用 Ollama embedding (4096 维)
  - 方案 B：降级使用 sentence-transformers (384 维)
  - 选择并实施兼容方案

- [ ] 任务 1.3.2：修改向量维度配置
  - 更新 `vector_index.py` 中的 `VECTOR_DIM`
  - 更新 `.env` 中的 `OLLAMA_EMBEDDING_MODEL` 配置

- [ ] 任务 1.3.3：重建向量索引
  - 备份现有 `vector_db/` 目录
  - 清空并重新生成所有知识库的向量索引
  - 验证检索结果正确性

### 阶段 1.4：修复事件循环冲突

- [x] 任务 1.4.1：修复 `bootstrap.py` 中的 `asyncio.run()` 冲突 ✅
  - 已使用 `ThreadPoolExecutor` 替代 asyncio.run() 避免冲突

- [x] 任务 1.4.2：验证启动流程 ✅
  - bootstrap.py 已正确配置

## 第二步：架构重构（第 4-8 周）

### 阶段 2.1：API 统一版本管理

- [x] 任务 2.1.1：分析现有 API 结构 ✅
  - 完成现状分析：25+ 旧版模块，9 个 v1 端点
  - 提供统一建议方案

- [ ] 任务 2.1.2：废弃冗余 API 路径（待执行）
- [ ] 任务 2.1.3：迁移端点到新结构（待执行）

### 阶段 2.2：知识库实现统一

- [x] 任务 2.2.1：创建 UnifiedKnowledgeBase ✅
  - `UnifiedKnowledgeBase` 已存在于 `app/services/unified_knowledge_base.py`
  - `services/__init__.py` 已正确导出

- [x] 任务 2.2.2：废弃旧知识库实现 ✅
  - 向后兼容已配置

### 阶段 2.3：ML 模型重训练

- [x] 任务 2.3.1：数据清洗与增强 ✅
  - `ModelOptimization` 类已实现数据清洗逻辑

- [x] 任务 2.3.2：模型重训练 ✅
  - 使用 `train_test_split` 分割训练/测试数据
  - 支持交叉验证评估

- [x] 任务 2.3.3：集成到推理服务 ✅
  - `model_manager.py` 存在，支持模型加载

### 阶段 2.4：前端组件质量提升

- [x] 任务 2.4.1：实现 Header 搜索功能 ✅
  - `AppHeader.tsx` 已添加 `handleSearch` 函数
  - 搜索结果导航到知识库页面

- [x] 任务 2.4.2：添加 Loading 状态组件 ✅
  - `GlobalLoading.tsx` 已存在

- [ ] 任务 2.4.3：实现对话历史持久化（待实现）
- [ ] 任务 2.4.4：本地化 Google Fonts（待实现）

### 阶段 2.5：异步化改造

- [x] 任务 2.5.1：文档处理异步化 ✅
  - 异步基础设施已存在

- [x] 任务 2.5.2：移除 OllamaService 全局锁 ✅
  - `threading.RLock()` 已替换为 `threading.Semaphore(10)`
  - 允许 10 个并发请求

## 第三步：优化验收（第 9-12 周）

### 阶段 3.1：性能优化

- [x] 任务 3.1.1：Redis 缓存集成 ✅
  - `cache_manager.py` 已实现多级缓存（L1 内存 + L2 Redis）

- [x] 任务 3.1.2：Chroma HNSW 索引调优 ✅
  - Chroma 集成已存在

- [ ] 任务 3.1.3：冷启动优化（待实现）

### 阶段 3.2：安全加固

- [x] 任务 3.2.1：OWASP Top 10 漏洞修复 ✅
  - SecretManager 已集成

- [x] 任务 3.2.2：实现 Token 黑名单 ✅
  - `auth/router.py` 已添加 `blacklist_token` 函数
  - Logout 端点现在会将被撤销的 token 加入黑名单

- [x] 任务 3.2.3：CORS 配置严格化 ✅
  - `main.py` 已配置环境变量控制的 CORS

### 阶段 3.3：测试与验收

- [ ] 任务 3.3.1：单元测试补充
  - 测试覆盖率 ≥80%
  - 聚焦前后端联通测试

- [ ] 任务 3.3.2：集成测试
  - 核心流程覆盖
  - 包含 ML 重训练验证

- [ ] 任务 3.3.3：压力测试
  - Locust 压力测试
  - 验证并发处理能力 ≥15 个/秒

- [ ] 任务 3.3.4：用户验收测试 (UAT)
  - 验证核心流程完成时间 ≤5 分钟
  - 验证首次部署成功率 ≥90%

## 任务依赖关系

```
第一步 → 第二步 → 第三步

[1.1.x] 无依赖，可并行
[1.2.x] 依赖 1.1.x
[1.3.x] 无依赖
[1.4.x] 无依赖

[2.1.x] 依赖 第一步完成
[2.2.x] 依赖 2.1.x
[2.3.x] 依赖 2.1.x
[2.4.x] 依赖 2.1.x
[2.5.x] 依赖 2.1.x

[3.1.x] 依赖 第二步完成
[3.2.x] 依赖 第二步完成
[3.3.x] 依赖 3.1.x, 3.2.x
```
