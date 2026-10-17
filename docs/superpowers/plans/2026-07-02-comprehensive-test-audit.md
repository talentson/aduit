# 审计系统全面测试评估与修复 - 实施计划

**Goal:** 修复全面测试中发现的关键bug，确保前后端稳定运行

**Architecture:** 前端React重渲染优化 + 后端异步化 + 路由顺序修正

**Tech Stack:** React 18, TypeScript, FastAPI, Python asyncio

---

## Task 1: 修复App.tsx重复useGlobalSearchHotkey调用

**Files:** Modify `frontend/src/App.tsx`

- [ ] 删除第3行 `import { useGlobalSearchHotkey } from './components/common/GlobalSearch'`
- [ ] 删除第16行 `useGlobalSearchHotkey()`
- [ ] 运行 `npx tsc --noEmit` 验证无类型错误

## Task 2: 修复GlobalSearch返回值引用不稳定和事件泄漏

**Files:** Modify `frontend/src/components/common/GlobalSearch.tsx`

- [ ] 添加useMemo导入
- [ ] 添加模块级单例标志防止重复注册keydown
- [ ] 用useMemo包装返回值 `{ open: isOpen, close, openSearch: open }`

## Task 3: 修复Dashboard派生值未缓存

**Files:** Modify `frontend/src/modules/dashboard/pages/Dashboard.tsx`

- [ ] 添加useMemo导入
- [ ] 用useMemo缓存filteredIssues，依赖[issuesTable, severityFilter, categoryFilter]
- [ ] 用useMemo缓存issueColumns，空依赖
- [ ] 用useMemo缓存chartData，依赖[monthlyTrend]
- [ ] 用useMemo缓存pagination配置，依赖[pagination]
- [ ] 用useMemo缓存PageHeader extra，依赖[handleRefresh]

## Task 4: 修复ProtectedRoute useEffect依赖

**Files:** Modify `frontend/src/components/auth/ProtectedRoute.tsx`

- [ ] 将useHydrated effect的依赖从[hydrated]改为[]

## Task 5: 修复后端lifespan同步阻塞

**Files:** Modify `app/main.py`

- [ ] 确保import asyncio
- [ ] 将_init_llm_manager包装为await asyncio.to_thread(_init_llm_manager, container, settings)
- [ ] 将_load_knowledge_graph包装为await asyncio.to_thread(_load_knowledge_graph)
- [ ] 将_init_case_library包装为await asyncio.to_thread(_init_case_library)

## Task 6: 修复backup.py路由顺序

**Files:** Modify `app/api/backup.py`

- [ ] 将/status路由移到/{backup_id}之前

## Task 7: 验证修复

- [ ] 运行 `npx tsc --noEmit`（前端）
- [ ] 运行 `python -c "from app.main import app; print('OK')"`（后端导入）
- [ ] 重启前后端服务
- [ ] 浏览器验证Dashboard不无限请求
