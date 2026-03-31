# 审计系统持续优化与升级检查清单

## 第一阶段：前端功能完善

### Settings 页面
- [ ] api.ts 中已添加 settingsAPI
- [ ] Settings.tsx 使用真实 API 加载设置
- [ ] Settings.tsx 使用真实 API 保存设置
- [ ] 错误处理正确显示
- [ ] 刷新页面后设置保持不变

### Documents 页面
- [ ] api.ts 中已添加 documentsAPI
- [ ] 文档列表使用真实 API 数据
- [ ] 预览功能可正常查看文档
- [ ] 下载功能可正常保存文档
- [ ] 错误处理正确显示

### DataCollection 页面
- [ ] api.ts 中已添加 dataCollectionAPI
- [ ] DataCollection.tsx 无 raw fetch 调用
- [ ] 统一使用 api.ts 中的 axios 调用
- [ ] 数据采集功能正常工作

### WorkingPaper 页面
- [ ] WorkingPaper.tsx 无 mockData 回退逻辑
- [ ] 使用真实 API 加载数据
- [ ] API 失败时显示空列表或错误

## 第二阶段：后端 API 完善

### Settings API
- [ ] GET /api/v1/settings 端点已实现
- [ ] PUT /api/v1/settings 端点已实现
- [ ] 返回正确的 JSON 格式
- [ ] 错误处理正确

### Documents API
- [ ] GET /api/v1/documents 端点已实现
- [ ] GET /api/v1/documents/:id 端点已实现
- [ ] GET /api/v1/documents/:id/preview 端点已实现
- [ ] GET /api/v1/documents/:id/download 端点已实现
- [ ] POST /api/v1/documents 端点已实现
- [ ] DELETE /api/v1/documents/:id 端点已实现
- [ ] 文件上传功能正常

### WorkingPaper API
- [ ] GET /api/v1/working-paper 端点已实现
- [ ] GET /api/v1/working-paper/:id 端点已实现
- [ ] POST /api/v1/working-paper 端点已实现
- [ ] PUT /api/v1/working-paper/:id 端点已实现
- [ ] DELETE /api/v1/working-paper/:id 端点已实现
- [ ] GET /api/v1/working-paper/templates 端点已实现
- [ ] POST /api/v1/working-paper/generate 端点已实现

### DataCollection API
- [ ] GET /api/v1/data-collection 端点已实现
- [ ] POST /api/v1/data-collection 端点已实现
- [ ] GET /api/v1/data-collection/statistics 端点已实现

## 第三阶段：安全与性能

### 安全检查
- [ ] OWASP A01 (失效的访问控制) 无高危漏洞
- [ ] OWASP A02 (加密失败) 无高危漏洞
- [ ] OWASP A03 (注入) 无高危漏洞
- [ ] OWASP A04 (不安全的设计) 无高危漏洞
- [ ] OWASP A05 (安全配置错误) 无高危漏洞
- [ ] OWASP A06 (易受攻击的组件) 无高危漏洞
- [ ] OWASP A07 (身份验证失败) 无高危漏洞
- [ ] OWASP A08 (软件完整性失败) 无高危漏洞
- [ ] OWASP A09 (安全日志失败) 无高危漏洞
- [ ] OWASP A10 (服务器端请求伪造) 无高危漏洞
- [ ] 硬编码密钥数量为 0

### 性能检查
- [ ] API 平均响应时间 ≤1 秒
- [ ] API P95 响应时间 ≤2 秒
- [ ] 向量检索延迟 ≤1 秒
- [ ] 并发处理能力 ≥15 个/秒

### 验收测试
- [ ] 所有功能测试通过
- [ ] 所有安全测试通过
- [ ] 所有性能测试通过
- [ ] 文档已更新