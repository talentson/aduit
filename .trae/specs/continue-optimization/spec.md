# 审计系统持续优化与升级规格说明

## 1. 项目概述

### 1.1 背景

本项目为智能审计工作平台，已完成部分优化升级。根据 [综合诊断与优化方案_完整版.md](file:///c:/Users/talen/Documents/opencode/audit_system/综合诊断与优化方案_完整版.md) 和 [.trae/specs/comprehensive-upgrade/](file:///c:/Users/talen/Documents/opencode/audit_system/.trae/specs/comprehensive-upgrade/) 中的规格说明，系统已识别 **152 项问题**，其中大部分 P0 阻断性问题已修复。

### 1.2 已完成项

| 类别 | 已完成 | 状态 |
|------|--------|------|
| 前后端端口配置 | ✓ | Vite proxy 已配置 |
| SecretManager | ✓ | 已创建并集成 |
| 向量维度 | ✓ | 已统一为 4096 |
| Dashboard/Audit 接入 API | ✓ | 已完成 |
| 知识库统一 | ✓ | 已整合为 UnifiedKnowledgeBase |
| ML 模型健康检查 | ✓ | 已实现 |
| 异步化改造 | ✓ | OllamaService 并发已优化 |
| Token 黑名单 | ✓ | 已实现 |
| CORS 配置 | ✓ | 可通过环境变量控制 |

### 1.3 仍需优化项

| ID | 问题 | 优先级 | 影响 |
|----|------|--------|------|
| FE-Settings | Settings 页面保存功能不可用 | P1 | 无法持久化设置 |
| FE-Documents | Documents 预览/下载未实现 | P1 | 文档操作不可用 |
| FE-DataCollection | 数据采集页面混用 fetch/axios | P1 | API 调用不一致 |
| FE-WorkingPaper | 工作底稿页面使用 mockData | P1 | 数据不真实 |
| FE-Forensics | 取证单页面有 mockData fallback | P1 | 降级行为不明确 |
| SEC-OWASP | OWASP Top 10 漏洞扫描 | P1 | 安全风险 |
| PERF-API | API 响应时间优化 | P1 | 用户体验 |
| TEST-Unit | 单元测试覆盖率 ≥80% | P2 | 质量保证 |

## 2. 优化目标

### 2.1 功能增强目标

| 指标 | 当前基线 | 目标值 |
|------|---------|--------|
| 前后端数据联通率 | ~85% | 100% |
| Settings 保存成功率 | 0% | ≥95% |
| Documents 操作成功率 | 0% | ≥90% |
| API 调用一致性 | 混用 fetch/axios | 统一使用 api.ts |

### 2.2 安全目标

| 指标 | 当前状态 | 目标值 |
|------|---------|--------|
| OWASP Top 10 高危漏洞 | 待扫描 | 0 |
| 硬编码密钥 | 0 (已修复) | 维持 0 |
| JWT 密钥强度 | 合格 | 维持合格 |

### 2.3 性能目标

| 指标 | 当前基线 | 目标值 |
|------|---------|--------|
| API 平均响应时间 | 2-5 秒 | ≤1 秒 |
| 向量检索延迟 | 待测试 | ≤1 秒 |
| 并发处理能力 | ≥10 个/秒 | ≥15 个/秒 |

## 3. 详细实施方案

### 3.1 前端功能完善

#### 3.1.1 Settings 页面保存功能

**当前问题**：
- Settings 页面保存功能未实现
- 设置无法持久化到后端

**实施方案**：
```typescript
// 1. 定义 Settings API 接口
// frontend/src/services/api.ts
export const settingsAPI = {
  getSettings: () => api.get('/api/v1/settings'),
  updateSettings: (data: Settings) => api.put('/api/v1/settings', data),
}

// 2. 修改 Settings.tsx
const handleSave = async () => {
  try {
    const values = await form.validateFields()
    await settingsAPI.updateSettings(values)
    message.success('设置已保存')
  } catch (error) {
    message.error('保存失败')
  }
}
```

**验收标准**：
- [ ] Settings 页面能够加载当前设置
- [ ] Settings 页面能够保存设置到后端
- [ ] 刷新页面后设置保持不变

#### 3.1.2 Documents 预览/下载功能

**当前问题**：
- Documents 页面预览/下载按钮无实际功能
- 文件操作 API 未对接

**实施方案**：
```typescript
// 1. 定义 Document API
export const documentAPI = {
  getDocuments: () => api.get('/api/v1/documents'),
  getPreview: (id: string) => api.get(`/api/v1/documents/${id}/preview`),
  download: (id: string) => api.get(`/api/v1/documents/${id}/download`),
}

// 2. 预览功能
const handlePreview = async (record: DocumentItem) => {
  try {
    const response = await documentAPI.getPreview(record.id)
    window.open(response.url, '_blank')
  } catch (error) {
    message.error('预览失败')
  }
}

// 3. 下载功能
const handleDownload = async (record: DocumentItem) => {
  try {
    const response = await documentAPI.download(record.id)
    const link = document.createElement('a')
    link.href = response.url
    link.download = record.name
    link.click()
  } catch (error) {
    message.error('下载失败')
  }
}
```

**验收标准**：
- [ ] Documents 列表正常显示
- [ ] 预览功能可查看文档内容
- [ ] 下载功能可保存文档到本地

#### 3.1.3 DataCollection 页面统一 API 调用

**当前问题**：
- DataCollection 页面使用 raw `fetch()` 而非 api.ts
- API 调用不一致

**实施方案**：
```typescript
// 1. 在 api.ts 中添加 dataCollectionAPI
export const dataCollectionAPI = {
  list: () => api.get('/api/v1/data-collection'),
  create: (data: any) => api.post('/api/v1/data-collection', data),
  getStatistics: () => api.get('/api/v1/data-collection/statistics'),
}

// 2. 修改 DataCollection.tsx
import { dataCollectionAPI } from '../services/api'

const fetchData = async () => {
  setLoading(true)
  try {
    const response = await dataCollectionAPI.getStatistics()
    setData(response.data || [])
  } catch (error) {
    message.error('获取数据失败')
  } finally {
    setLoading(false)
  }
}
```

**验收标准**：
- [ ] DataCollection 页面统一使用 api.ts
- [ ] 无 raw `fetch()` 调用
- [ ] 错误处理正确显示

#### 3.1.4 WorkingPaper 页面移除 mockData

**当前问题**：
- WorkingPaper 页面在 API 失败时回退到 mockData
- 数据不真实

**实施方案**：
```typescript
const fetchData = async () => {
  setLoading(true)
  try {
    const response = await workingPaperAPI.list()
    setData(response.data || [])
  } catch (error) {
    message.error('获取工作底稿列表失败')
    setData([]) // 不再回退到 mockData
  } finally {
    setLoading(false)
  }
}
```

**验收标准**：
- [ ] WorkingPaper 页面使用真实 API 数据
- [ ] 无 mockData 回退逻辑
- [ ] API 失败时显示空列表或错误提示

### 3.2 后端 API 实现

#### 3.2.1 Settings API

**接口设计**：
```
GET    /api/v1/settings        - 获取当前设置
PUT    /api/v1/settings        - 更新设置
GET    /api/v1/settings/fields - 获取设置字段定义
```

#### 3.2.2 Documents API

**接口设计**：
```
GET    /api/v1/documents              - 获取文档列表
GET    /api/v1/documents/:id          - 获取文档详情
GET    /api/v1/documents/:id/preview   - 预览文档
GET    /api/v1/documents/:id/download  - 下载文档
POST   /api/v1/documents              - 上传文档
DELETE /api/v1/documents/:id          - 删除文档
```

#### 3.2.3 WorkingPaper API

**接口设计**：
```
GET    /api/v1/working-paper              - 获取工作底稿列表
GET    /api/v1/working-paper/:id          - 获取工作底稿详情
POST   /api/v1/working-paper              - 创建工作底稿
PUT    /api/v1/working-paper/:id          - 更新工作底稿
DELETE /api/v1/working-paper/:id          - 删除工作底稿
GET    /api/v1/working-paper/templates    - 获取模板列表
POST   /api/v1/working-paper/generate     - 从取证单生成
```

### 3.3 安全加固

#### 3.3.1 OWASP Top 10 漏洞扫描

**扫描项目**：
- A01: 失效的访问控制
- A02: 加密失败
- A03: 注入
- A04: 不安全的设计
- A05: 安全配置错误
- A06: 易受攻击和过时的组件
- A07: 身份识别和身份验证失败
- A08: 软件和数据完整性失败
- A09: 安全日志和监控失败
- A10: 服务器端请求伪造 (SSRF)

**修复方案**：
- 对每个漏洞进行评估
- 制定修复计划
- 实施修复措施
- 验证修复效果

### 3.4 性能优化

#### 3.4.1 API 响应时间优化

**优化措施**：
1. 数据库查询优化（添加复合索引）
2. 缓存策略完善
3. 异步处理优化
4. 连接池配置调优

**验收标准**：
- [ ] API 平均响应时间 ≤1 秒
- [ ] P95 响应时间 ≤2 秒
- [ ] 向量检索延迟 ≤1 秒

## 4. 实施计划

### 4.1 第一阶段：前端功能完善（1-2 周）

| 任务 | 工期 | 负责人 |
|------|------|--------|
| Settings 页面保存功能 | 3 天 | 前端 |
| Documents 预览/下载 | 3 天 | 前端+后端 |
| DataCollection API 统一 | 2 天 | 前端 |
| WorkingPaper mockData 移除 | 2 天 | 前端 |

### 4.2 第二阶段：后端 API 完善（1-2 周）

| 任务 | 工期 | 负责人 |
|------|------|--------|
| Settings API 实现 | 2 天 | 后端 |
| Documents API 实现 | 3 天 | 后端 |
| WorkingPaper API 实现 | 2 天 | 后端 |
| DataCollection API 实现 | 2 天 | 后端 |

### 4.3 第三阶段：安全与性能（1 周）

| 任务 | 工期 | 负责人 |
|------|------|--------|
| OWASP 漏洞扫描 | 2 天 | 安全 |
| 性能优化 | 2 天 | 后端 |
| 验收测试 | 1 天 | 测试 |

## 5. 验收标准

### 5.1 功能验收

| 功能 | 验收标准 | 测试方法 |
|------|----------|----------|
| Settings | 保存后刷新页面设置保持 | 手动测试 |
| Documents | 预览和下载功能正常 | 手动测试 |
| DataCollection | API 调用走统一入口 | 代码审查 |
| WorkingPaper | 无 mockData 回退 | 代码审查 |

### 5.2 安全验收

| 指标 | 目标值 | 测试方法 |
|------|--------|----------|
| OWASP 高危漏洞 | 0 | OWASP ZAP 扫描 |
| 中危漏洞 | ≤5 | OWASP ZAP 扫描 |
| 硬编码密钥 | 0 | 代码审计 |

### 5.3 性能验收

| 指标 | 目标值 | 测试方法 |
|------|--------|----------|
| API 平均响应时间 | ≤1 秒 | 100 次请求统计 |
| 向量检索延迟 | ≤1 秒 | 100 次检索统计 |
| 并发处理能力 | ≥15 个/秒 | 压力测试 |

## 6. 影响范围

### 6.1 受影响文件

| 类型 | 文件 |
|------|------|
| 前端页面 | `frontend/src/pages/Settings.tsx` |
| 前端页面 | `frontend/src/pages/Documents.tsx` |
| 前端页面 | `frontend/src/pages/DataCollection.tsx` |
| 前端页面 | `frontend/src/pages/WorkingPaper.tsx` |
| API 服务 | `app/api/` 新增端点 |
| 配置文件 | `.env` (如需) |

### 6.2 依赖关系

```
前端页面 → api.ts → 后端 API → 数据库/缓存
```

## 7. 风险评估

| 风险 | 影响 | 缓解措施 |
|------|------|----------|
| 后端 API 实现延迟 | 进度延期 | 预留缓冲时间 |
| 前端 API 对接问题 | 功能不可用 | 充分测试验证 |
| 性能优化效果不明显 | 目标未达成 | 分阶段评估调整 |