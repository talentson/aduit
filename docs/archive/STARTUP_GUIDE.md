# 审计系统启动指南

## 🎉 系统已成功启动!

### 📊 服务信息

- **服务地址**: http://localhost:8080
- **API文档**: http://localhost:8080/docs
- **健康检查**: http://localhost:8080/health
- **版本**: v4.5.0

### ✅ 启动状态

系统已成功启动并运行在后台。以下是启动日志摘要:

```
✓ FastAPI应用创建成功
✓ 审计规则数据库加载完成: 60条规则
✓ 审计数据收集器初始化完成
✓ 审计规则管理器初始化完成
✓ 服务监听: http://0.0.0.0:8080
```

### 🌐 访问方式

#### 1. API文档 (Swagger UI)
已在浏览器中自动打开: http://localhost:8080/docs

您可以在此界面中:
- 查看所有API接口
- 测试API功能
- 查看请求/响应格式

#### 2. ReDoc文档
访问: http://localhost:8080/redoc

提供更美观的API文档界面。

#### 3. 健康检查
访问: http://localhost:8080/health

检查系统各组件状态。

### 📝 主要功能

#### 核心API端点

1. **认证相关**
   - POST `/api/auth/login` - 用户登录
   - POST `/api/auth/register` - 用户注册
   - POST `/api/auth/refresh` - 刷新令牌

2. **项目管理**
   - GET `/api/projects` - 获取项目列表
   - POST `/api/projects` - 创建新项目
   - GET `/api/projects/{id}` - 获取项目详情

3. **文档管理**
   - POST `/api/documents/upload` - 上传文档
   - GET `/api/documents` - 获取文档列表
   - POST `/api/documents/parse` - 解析文档

4. **AI分析**
   - POST `/api/analysis/analyze` - AI分析文档
   - GET `/api/analysis/results/{id}` - 获取分析结果

5. **报告生成**
   - POST `/api/reports/generate` - 生成审计报告
   - GET `/api/reports/{id}` - 获取报告

#### 新增优化功能API

1. **缓存管理**
   - GET `/api/v1/cache/stats` - 缓存统计
   - DELETE `/api/v1/cache/keys/{...}` - 清除缓存
   - POST `/api/v1/cache/warmup` - 缓存预热

2. **OCR识别**
   - POST `/api/v1/ocr/recognize` - 文字识别
   - POST `/api/v1/ocr/recognize-table` - 表格识别

3. **证据链**
   - POST `/api/v1/evidences` - 创建证据
   - GET `/api/v1/evidences/{id}/chain` - 获取证据链
   - GET `/api/v1/evidences/{id}/visualize` - 可视化证据链

4. **任务检查点**
   - POST `/api/v1/checkpoints` - 保存检查点
   - GET `/api/v1/checkpoints/{task_id}` - 加载检查点
   - GET `/api/v1/checkpoints/running` - 运行任务列表

### 🔧 管理命令

#### 停止服务
在终端按 `Ctrl+C` 停止服务

#### 重启服务
```bash
python quick_start.py
```

#### 查看日志
日志文件位置: `./app/logs/`

### 📦 依赖服务

当前使用SQLite数据库(开发模式)。如需使用完整功能,请启动:

1. **PostgreSQL** (生产环境推荐)
   ```bash
   # 修改.env文件
   DATABASE_URL=postgresql://user:pass@localhost:5432/audit_db
   ```

2. **Redis** (缓存服务)
   ```bash
   redis-server
   # 修改.env文件
   REDIS_USE=true
   ```

3. **Ollama** (本地AI模型)
   ```bash
   ollama serve
   ollama pull qwen3:8b
   ```

### 🎯 快速测试

#### 1. 健康检查
```bash
curl http://localhost:8080/health
```

#### 2. 用户注册
```bash
curl -X POST http://localhost:8080/api/auth/register \
  -H "Content-Type: application/json" \
  -d '{"username":"test","email":"test@example.com","password":"test123"}'
```

#### 3. 用户登录
```bash
curl -X POST http://localhost:8080/api/auth/login \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -d "username=test&password=test123"
```

### 📚 更多信息

- 完整文档: `.codeartsdoer/specs/audit_opt/FINAL_REPORT.md`
- 部署指南: `.codeartsdoer/specs/audit_opt/FINAL_REPORT.md#部署指南`
- API文档: http://localhost:8080/docs

### ⚠️ 注意事项

1. **开发模式**: 当前使用SQLite数据库和随机SECRET_KEY,仅用于开发测试
2. **生产部署**: 请修改.env文件中的配置,使用PostgreSQL和强密钥
3. **模型下载**: 首次使用AI功能需要下载模型,可能需要较长时间

### 🎊 开始使用

系统已准备就绪!您现在可以:

1. 在浏览器中访问 http://localhost:8080/docs 查看和测试API
2. 使用前端应用连接后端服务
3. 开始审计项目的创建和分析

祝您使用愉快! 🚀
