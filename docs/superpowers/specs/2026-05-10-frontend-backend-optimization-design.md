# 审计AI系统 - 前后端全面评估与优化设计方案

> 日期：2026-05-10 | 状态：已确认

## 项目背景

审计AI系统（Audit AI System）是基于深度学习的审计问题检测平台，采用 React + FastAPI 全栈架构。本次优化覆盖所有16个前端功能页面及后端全部服务模块，目标为：前端达到行业标准、后端启动及API响应提速 ≥30%（实际目标 ≥50%）。

---

## 技术栈概览

| 层级 | 技术 |
|------|------|
| 前端 | React 18 + TypeScript + Vite 5 + Ant Design 5 + Zustand + Recharts |
| 后端 | Python FastAPI + uvicorn + SQLAlchemy + Redis + Celery + Ollama(qwen2.5:8b) |
| 部署 | Docker Compose + PowerShell 启动脚本 |
| 已有优化 | 路由懒加载、代码分包(3个vendor)、Terser压缩、DB连接池(20+10)、Redis二级缓存 |

---

## Phase 1：性能基线检测体系

### 1.1 前端性能检测工具链

| 工具 | 用途 | 采集指标 |
|------|------|----------|
| Lighthouse CI | 自动化审计 | FCP、LCP、TBT、CLS、SI、可访问性分数 |
| rollup-plugin-visualizer (已安装) | 构建产物分析 | chunk大小、Tree Shaking率、重复依赖 |
| React Profiler | 组件渲染分析 | 渲染耗时、重渲染次数、commit耗时 |
| Web Vitals 埋点 | RUM监控 | LCP/FID/CLS 真实用户数据 |

### 1.2 后端性能检测工具链

| 工具 | 用途 | 采集指标 |
|------|------|----------|
| cProfile + snakeviz | 启动流程分析 | 模块导入耗时、函数调用栈、热点路径 |
| k6/wrk | API压力测试 | P50/P90/P99延迟、吞吐量、并发数 |
| SQLAlchemy EXPLAIN | 查询分析 | 慢查询、N+1问题、缺失索引 |
| memory_profiler | 内存分析 | 内存峰值、大对象引用 |

### 1.3 基线报告格式

```
模块/页面 | 指标 | 优化前 | 优化后 | 提升比例
```

---

## Phase 2：后端冷启动优化

### 2.1 问题分析

当前启动流程：
```
main.py → .env → import 全部core模块 → initialize_system()
→ 注册25+个API路由模块 → FastAPI app → 中间件挂载
```

所有模块在启动时**同步加载**，AI模型（Ollama qwen2.5:8b）也阻塞启动流程。

### 2.2 延迟导入（LazyAPIRouter）

```python
class LazyAPIRouter:
    """延迟加载路由 - 仅首次HTTP请求时加载对应模块"""
    def __init__(self):
        self._routes: dict[str, tuple[str, dict]] = {}
        self._loaded: dict[str, APIRouter] = {}
    
    def lazy_include(self, path: str, module_path: str, **kwargs):
        self._routes[path] = (module_path, kwargs)
    
    def get_router(self) -> APIRouter:
        router = APIRouter()
        for path, (module_path, kwargs) in self._routes.items():
            @router.api_route(path, methods=["GET","POST","PUT","DELETE"])
            async def handler(request: Request):
                if path not in self._loaded:
                    module = importlib.import_module(module_path)
                    self._loaded[path] = module.router
                sub_router = self._loaded[path]
                return await sub_router.handle(request)
        return router
```

### 2.3 连接池预热

```python
async def warmup_connection_pool():
    engine = get_engine()
    async with engine.connect() as conn:
        await conn.execute(text("SELECT 1"))
    for _ in range(settings.DATABASE_POOL_SIZE // 2):
        pool = engine.pool
        conn = await pool.connect()
        await conn.close()
```

### 2.4 AI模型异步加载

```python
@app.on_event("startup")
async def startup_event():
    asyncio.create_task(preload_ai_models())     # 不阻塞HTTP服务ready
    asyncio.create_task(warmup_connections())     # 并行预热
```

### 2.5 目标指标

| 指标 | 优化前（预估） | 优化后 | 提升 |
|------|--------------|--------|------|
| 模块导入耗时 | 全量同步 | 按需延迟 | > 40% |
| 首次SQL请求延迟 | ~200ms | < 5ms | > 97% |
| 服务ready时间 | 含模型加载 | 不含模型加载 | > 50% |

---

## Phase 3：前端基础架构优化

### 3.1 Vite 构建配置增强

```typescript
// vite.config.ts 核心变更
build: {
  target: 'es2020',
  cssCodeSplit: true,                    // CSS按路由分割
  modulePreload: { polyfill: true },     // 模块预加载
  rollupOptions: {
    output: {
      manualChunks: {
        'vendor-react': ['react', 'react-dom', 'react-router-dom'],
        'vendor-antd': ['antd', '@ant-design/icons', '@ant-design/cssinjs'],
        'vendor-charts': ['recharts'],
        'vendor-utils': ['dayjs', 'axios', 'zustand'],
        'vendor-markdown': ['react-markdown'],
      },
      chunkFileNames: 'js/[name]-[hash:8].js',
      assetFileNames: 'assets/[name]-[hash:8][extname]',
    },
  },
},
```

### 3.2 全局布局响应式重构

使用 Ant Design `Grid.useBreakpoint()` 实现5级断点适配：

| 断点 | 宽度 | 侧边栏 | 内容布局 |
|------|------|--------|----------|
| xs | < 576px | 隐藏(抽屉式触发) | 单列全宽 padding:12px |
| sm | 576-768px | 折叠 80px | 单列 |
| md | 768-992px | 可展开 | 单列 |
| lg | 992-1200px | 展开 240px | 双列 |
| xl | ≥ 1200px | 展开 240px | 多列 |

CSS变量替代硬编码 marginLeft：`--sider-width: 240px; --sider-collapsed-width: 80px;`

### 3.3 主题系统（Design Tokens）

建立完整设计令牌体系：
- 色彩：primary/success/warning/error + bg/text 层级
- 间距：xs(4)/sm(8)/md(16)/lg(24)/xl(32)
- 圆角/阴影分级
- 注入 CSS 变量到 `:root`

### 3.4 路由预加载策略

鼠标悬停侧边栏菜单时后台预加载对应chunk，减少点击后等待时间。

### 3.5 目标指标

| 指标 | 优化前（预估） | 优化后 |
|------|--------------|--------|
| Lighthouse Performance | 65-75 | ≥ 90 |
| FCP | ~2.5s | < 1.5s |
| LCP | ~4s | < 2.5s |
| TBT | ~300ms | < 150ms |
| 构建产物(gzip) | ~2MB | < 1.2MB |

---

## Phase 4：16个前端页面优化

### 4.1 全局通用优化（所有页面）

- 骨架屏：替换全局 Spin 为页面级 Skeleton 布局
- 错误边界：`<ErrorBoundary>` 包裹 + 优雅降级
- 空状态：统一 Empty 组件 + 区分"无数据"和"网络错误"
- 页面标题：动态 `document.title`
- 长页面：`<BackTop>` 悬浮返回顶部按钮
- 动画过渡：fadeIn + 路由切换 CSS 过渡

### 4.2 分4组优化

#### 组A：数据展示型 (Dashboard / BidReports / KnowledgeBase)

- 图表 React.memo + useMemo
- 数字滚动动画
- 数据缓存5分钟 + 手动刷新按钮

#### 组B：表单密集型 (AuditProjects / DataCollection / Documents / Settings / Login)

- 表单 Steps 分步 / Collapse 折叠
- 异步校验 + useDebounce
- 文件上传进度 + 断点续传

#### 组C：AI/分析型 (AIAssistant / Compliance / Collusion / FullReview)

- SSE 流式输出
- Markdown + 语法高亮
- 分析进度阶段动画

#### 组D：流程/工具型 (WorkingPaper / Forensics / SyncStatus / KnowledgeGraph / DataSync / BankFlow)

- Steps 步骤条引导
- Modal.confirm 防误操作
- 大表格虚拟滚动

### 4.3 验收标准（每页）

| 维度 | 标准 |
|------|------|
| 加载速度 | 首屏 < 1.5s、Lighthouse ≥ 85 |
| 响应式 | 4断点布局不错乱、功能完整 |
| 交互体验 | 按钮loading反馈、表单即时校验 |
| 视觉一致 | 遵循 Design Tokens |
| 可访问性 | 键盘导航、ARIA标签、色彩对比度 |

---

## Phase 5：API 响应效率优化

### 5.1 已识别问题

| 问题 | 严重程度 |
|------|----------|
| 全量返回无分页 | 🔴 高 |
| 同步阻塞IO | 🟡 中 |
| 无响应压缩 | 🟡 中 |
| N+1查询风险 | 🟡 中 |
| 缓存策略未充分集成 | 🟡 中 |

### 5.2 分页标准化

```python
class PaginationParams:
    page: int = 1       # ge=1
    page_size: int = 20 # ge=1, le=100
    sort_by: str | None
    sort_order: str     # asc/desc

class PaginatedResponse(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int
    total_pages: int
```

### 5.3 响应压缩

```python
app.add_middleware(GZipMiddleware, minimum_size=1024)
```

### 5.4 数据库查询优化

- selectinload 消除 N+1
- 多级缓存集成到路由
- 列表场景只 SELECT 必要列

### 5.5 批量接口

Dashboard 等页面的多个请求合并为 `/api/batch` 单次请求。

### 5.6 目标指标

| 指标 | 优化前 | 优化后 | 提升 |
|------|--------|--------|------|
| P50延迟 | ~200ms | < 100ms | ≥ 50% |
| P99延迟 | ~2000ms | < 800ms | ≥ 60% |
| 响应体积 | ~50KB | < 15KB(gzip) | ≥ 70% |
| 列表吞吐 | ~50/s | > 200/s | ≥ 4x |

---

## Phase 6：前后端联动优化

### 6.1 请求去重

`dedupRequest()` 函数——相同key的并发请求共享同一个Promise，避免重复请求。

### 6.2 乐观更新

状态切换操作先更新UI，异步确认服务端，失败回滚。

### 6.3 SSE 实时推送

AI分析类接口改用 Server-Sent Events：
- 后端：`StreamingResponse` + `text/event-stream`
- 前端：`useSSE` Hook + 逐chunk更新UI

### 6.4 Axios 统一封装增强

- 自动附加 token + X-Request-ID
- 慢请求日志（>1s 警告）
- 401 自动登出跳转
- 统一错误标准化

### 6.5 请求瀑布流消除

`Promise.all` 并行化独立请求，声明数据依赖图，减少串行等待。

---

## 实施路线图

```
Phase 1 ──── 性能基线检测 ──── 建立量化指标
    │
Phase 2 ──── 后端冷启动优化 ── 启动提速 ≥50%
    │
Phase 3 ──── 前端基础架构 ──── Lighthouse ≥90
    │
Phase 4 ──── 16页面逐模块 ──── 每页Lighthouse ≥85
    │
Phase 5 ──── API响应优化 ──── P50 <100ms
    │
Phase 6 ──── 前后端联动 ──── 端到端体验提升
    │
验证 ─────── 回归测试 + 性能对比报告
```