# 审计系统全面测试评估与修复 - 设计文档

## 概述

对审计系统（FastAPI后端 + React/Vite前端）进行全面测试评估，发现并修复关键问题，确保系统稳定运行。

## 问题清单（按优先级排序）

### P0 - 必须修复（影响核心功能）

#### 1. Dashboard无限重渲染（前端）
- **根因**: 
  - `useGlobalSearchHotkey` 在App.tsx和ProtectedLayout中重复实例化，造成事件监听器泄漏和状态冲突
  - GlobalSearch返回值引用不稳定（每次渲染新建对象）
  - Dashboard中派生值（filteredIssues, issueColumns, chartData等）未缓存，每次渲染新建引用
  - ProtectedRoute中useHydrated effect依赖错误
- **影响**: Dashboard页面API被无限循环调用，性能严重下降，可能触发API速率限制
- **修复文件**: 
  - `frontend/src/App.tsx` - 删除重复的useGlobalSearchHotkey调用
  - `frontend/src/components/common/GlobalSearch.tsx` - useMemo稳定返回值，单例保护
  - `frontend/src/modules/dashboard/pages/Dashboard.tsx` - useMemo缓存派生值
  - `frontend/src/components/auth/ProtectedRoute.tsx` - 修复useEffect依赖

#### 2. 后端lifespan同步阻塞（后端）
- **根因**: lifespan中`_init_llm_manager`、`_load_knowledge_graph`、`_init_case_library`是同步阻塞调用，直接在async事件循环中运行，阻塞TestClient和pytest
- **影响**: pytest用TestClient时超时（8.7秒导入+同步阻塞），开发环境启动慢
- **修复文件**: `app/main.py` - 用asyncio.to_thread包装同步调用

### P1 - 应该修复（影响特定功能）

#### 3. backup.py路由顺序错误
- **根因**: `/{backup_id}`参数路由定义在`/status`固定路由之前，导致/status被拦截
- **影响**: GET /api/v1/backup/status 返回404或错误数据
- **修复文件**: `app/api/backup.py` - 调整路由顺序

#### 4. GlobalSearch事件监听器泄漏
- **根因**: 重复实例化导致keydown监听器被注册多次且未正确清理
- **修复文件**: `frontend/src/components/common/GlobalSearch.tsx` - 添加单例模式

### P2 - 可选优化

#### 5. deps.py不必要的async声明
- 9个依赖函数声明为async但无await，改为普通def可减少性能开销

## 修复策略

1. 按优先级顺序修复：P0 → P1 → P2
2. 每个修复后进行TypeScript类型检查和Python语法检查
3. 所有修复完成后重启前后端服务进行验证
4. 浏览器验证Dashboard不再无限循环调用API

## 验证标准

- TypeScript编译0错误（`npx tsc --noEmit`）
- 后端Python导入<3秒（`python -c "from app.main import app"`）
- Dashboard页面API请求不超过1次初始加载 + 30秒间隔刷新
- 所有核心API端点返回200
- backup/status端点可正常访问
