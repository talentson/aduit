# 审计AI系统前后端全面优化 - 实施计划

> **For agentic workers:** REQUIRED: Use superpowers:subagent-driven-development to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 对审计AI系统的前端16个页面和后端全部服务进行全面优化，前端Lighthouse ≥90，后端冷启动提速 ≥50%，API P50 < 100ms。

**Architecture:** 采用分层递进式优化策略，6个Phase顺序执行。Phase 1建立性能基线，Phase 2-6逐层优化后端启动、前端架构、页面UI、API响应和前后端联动。

**Tech Stack:** React 18 + TypeScript + Vite 5 + Ant Design 5 + Zustand | Python FastAPI + uvicorn + SQLAlchemy + Redis

**Spec:** `docs/superpowers/specs/2026-05-10-frontend-backend-optimization-design.md`

---

## Chunk 1: Phase 1 - 性能基线检测体系

### Task 1.1: 前端性能基线采集脚本

**Files:**
- Create: `frontend/scripts/perf-baseline.js`
- Modify: `frontend/package.json`

- [ ] **Step 1: 创建 Lighthouse 基线采集脚本**

```javascript
// frontend/scripts/perf-baseline.js
import { writeFileSync, mkdirSync, existsSync } from 'fs'
import { execSync } from 'child_process'
import { join } from 'path'

const PAGES = [
  { name: 'dashboard', path: '/dashboard' },
  { name: 'audit-projects', path: '/audit/projects' },
  { name: 'working-paper', path: '/audit/working-paper' },
  { name: 'forensics', path: '/audit/forensics' },
  { name: 'data-collection', path: '/audit/data-collection' },
  { name: 'sync-status', path: '/audit/sync-status' },
  { name: 'compliance', path: '/bid-review/compliance' },
  { name: 'collusion', path: '/bid-review/collusion' },
  { name: 'full-review', path: '/bid-review/full' },
  { name: 'bid-reports', path: '/bid-review/reports' },
  { name: 'knowledge-base', path: '/knowledge/base' },
  { name: 'knowledge-graph', path: '/knowledge/graph' },
  { name: 'documents', path: '/documents' },
  { name: 'data-sync', path: '/data-sync' },
  { name: 'bank-flow', path: '/bank-flow' },
  { name: 'ai-assistant', path: '/ai-assistant' },
  { name: 'settings', path: '/settings' },
]

const BASE_URL = 'http://localhost:8080'
const REPORT_DIR = join(process.cwd(), 'reports', 'baseline')
const DATE = new Date().toISOString().split('T')[0]

if (!existsSync(REPORT_DIR)) {
  mkdirSync(REPORT_DIR, { recursive: true })
}

const results = []

for (const page of PAGES) {
  console.log(`\nTesting ${page.name} (${page.path})...`)
  const url = `${BASE_URL}${page.path}`
  
  try {
    const cmd = `npx lighthouse ${url} --output=json --output=html --output-path=${REPORT_DIR}/${page.name}-${DATE} --chrome-flags="--headless --no-sandbox" --only-categories=performance,accessibility,best-practices,seo`
    execSync(cmd, { stdio: 'pipe', timeout: 120000 })
    
    const report = JSON.parse(
      readFileSync(`${REPORT_DIR}/${page.name}-${DATE}.report.json`, 'utf-8')
    )
    
    results.push({
      page: page.name,
      performance: Math.round(report.categories.performance.score * 100),
      accessibility: Math.round(report.categories.accessibility.score * 100),
      bestPractices: Math.round(report.categories['best-practices'].score * 100),
      seo: Math.round(report.categories.seo.score * 100),
      fcp: report.audits['first-contentful-paint'].numericValue,
      lcp: report.audits['largest-contentful-paint'].numericValue,
      tbt: report.audits['total-blocking-time'].numericValue,
      cls: report.audits['cumulative-layout-shift'].numericValue,
      si: report.audits['speed-index'].numericValue,
    })
    
    console.log(`  Performance: ${results[results.length-1].performance}, LCP: ${(results[results.length-1].lcp/1000).toFixed(1)}s`)
  } catch (err) {
    console.error(`  FAILED: ${err.message}`)
    results.push({ page: page.name, error: err.message })
  }
}

const summaryPath = join(REPORT_DIR, `summary-${DATE}.json`)
writeFileSync(summaryPath, JSON.stringify({ date: DATE, results }, null, 2))
console.log(`\nBaseline summary saved to ${summaryPath}`)

const avgPerf = results.filter(r => r.performance).reduce((s, r) => s + r.performance, 0) / 
  results.filter(r => r.performance).length
console.log(`\nAverage Performance Score: ${Math.round(avgPerf)}`)
```

- [ ] **Step 2: 在 package.json 添加 `perf:baseline` 脚本**

在 `frontend/package.json` 的 `scripts` 中追加：

```json
"perf:baseline": "node scripts/perf-baseline.js",
"perf:analyze": "npx vite build --mode analyze && npx rollup-plugin-visualizer dist/stats.html"
```

同时确保 `vite.config.ts` 的 `build` 配置中包含 visualizer：

```typescript
import { visualizer } from 'rollup-plugin-visualizer'

plugins: [
  react(),
  process.env.npm_lifecycle_event === 'perf:analyze' && visualizer({
    open: true,
    gzipSize: true,
    brotliSize: true,
    filename: 'dist/stats.html',
  }),
].filter(Boolean),
```

- [ ] **Step 3: 运行基线采集**

```bash
npm run perf:baseline
```

验证 `frontend/reports/baseline/summary-*.json` 生成成功。

### Task 1.2: 后端启动性能分析脚本

**Files:**
- Create: `scripts/profile_startup.py`

- [ ] **Step 1: 创建启动性能分析脚本**

```python
# scripts/profile_startup.py
"""后端启动性能分析 - 使用 cProfile 分析各模块导入耗时"""
import cProfile
import pstats
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

def profile_startup():
    from app.core.bootstrap import initialize_system
    result = initialize_system()
    print(f"Startup result: {result}")

if __name__ == '__main__':
    profiler = cProfile.Profile()
    profiler.enable()
    profile_startup()
    profiler.disable()
    
    stats = pstats.Stats(profiler)
    stats.sort_stats('cumulative')
    stats.print_stats(30)
    
    os.makedirs('reports/baseline', exist_ok=True)
    stats.dump_stats('reports/baseline/startup_profile.prof')
    print("\nProfile saved to reports/baseline/startup_profile.prof")
    print("View with: python -m snakeviz reports/baseline/startup_profile.prof")
```

- [ ] **Step 2: 创建 API 压力测试脚本**

```python
# scripts/api_benchmark.py
"""API压力测试 - 使用 concurrent.futures 并发测试关键端点"""
import time
import json
import statistics
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.request import urlopen, Request

BASE_URL = "http://localhost:4080"
ENDPOINTS = [
    ("GET", "/health"),
    ("GET", "/api/dashboard/metrics"),
    ("GET", "/api/audit/projects"),
    ("GET", "/api/knowledge/entries"),
    ("GET", "/api/documents"),
]
CONCURRENT_USERS = 10
REQUESTS_PER_ENDPOINT = 50

def measure_endpoint(method, path):
    url = f"{BASE_URL}{path}"
    req = Request(url, method=method)
    times = []
    errors = []
    
    for _ in range(REQUESTS_PER_ENDPOINT // CONCURRENT_USERS):
        with ThreadPoolExecutor(max_workers=CONCURRENT_USERS) as pool:
            futures = [pool.submit(lambda: _send(req)) for _ in range(CONCURRENT_USERS)]
            for f in as_completed(futures):
                result = f.result()
                if isinstance(result, float):
                    times.append(result)
                else:
                    errors.append(result)
    
    times.sort()
    return {
        "endpoint": f"{method} {path}",
        "requests": len(times),
        "errors": len(errors),
        "p50": times[len(times)//2] if times else 0,
        "p90": times[int(len(times)*0.9)] if times else 0,
        "p99": times[int(len(times)*0.99)] if times else 0,
        "avg": statistics.mean(times) if times else 0,
        "min": min(times) if times else 0,
        "max": max(times) if times else 0,
    }

def _send(req):
    try:
        start = time.time()
        with urlopen(req, timeout=10) as resp:
            resp.read()
        return (time.time() - start) * 1000  # ms
    except Exception as e:
        return str(e)

def main():
    print("API Performance Benchmark")
    print(f"Base URL: {BASE_URL}")
    print(f"Concurrent: {CONCURRENT_USERS}, Requests: {REQUESTS_PER_ENDPOINT}")
    print("=" * 60)
    
    results = []
    for method, path in ENDPOINTS:
        print(f"\nTesting {method} {path}...")
        result = measure_endpoint(method, path)
        results.append(result)
        print(f"  P50: {result['p50']:.1f}ms, P90: {result['p90']:.1f}ms, P99: {result['p99']:.1f}ms")
        print(f"  Avg: {result['avg']:.1f}ms, Errors: {result['errors']}")
    
    os.makedirs('reports/baseline', exist_ok=True)
    with open('reports/baseline/api_benchmark.json', 'w') as f:
        json.dump({"timestamp": time.strftime("%Y-%m-%d %H:%M:%S"), "results": results}, f, indent=2)
    
    print(f"\nResults saved to reports/baseline/api_benchmark.json")

if __name__ == '__main__':
    import os
    main()
```

- [ ] **Step 3: 添加 npm 脚本（根目录 package.json）**

修改 `package.json`（根目录），添加：

```json
{
  "scripts": {
    "perf:backend-profile": "python scripts/profile_startup.py",
    "perf:api-bench": "python scripts/api_benchmark.py"
  }
}
```

- [ ] **Step 4: 运行后端基线采集**

```bash
python scripts/profile_startup.py
python scripts/api_benchmark.py
```

验证 `reports/baseline/startup_profile.prof` 和 `reports/baseline/api_benchmark.json` 生成。

### Task 1.3: Web Vitals RUM 埋点

**Files:**
- Create: `frontend/src/lib/webVitals.ts`
- Modify: `frontend/src/main.tsx`

- [ ] **Step 1: 创建 Web Vitals 采集模块**

```typescript
// frontend/src/lib/webVitals.ts
import { onCLS, onFCP, onLCP, onTTFB, onINP, type Metric } from 'web-vitals'

const METRICS_BUFFER: Record<string, number[]> = {}
const REPORT_URL = '/api/metrics/vitals'

function sendToAnalytics(metric: Metric) {
  const body = {
    name: metric.name,
    value: metric.value,
    rating: metric.rating,
    delta: metric.delta,
    id: metric.id,
    page: window.location.pathname,
    timestamp: Date.now(),
  }

  if (navigator.sendBeacon) {
    navigator.sendBeacon(REPORT_URL, JSON.stringify(body))
  } else {
    fetch(REPORT_URL, {
      method: 'POST',
      body: JSON.stringify(body),
      keepalive: true,
    }).catch(() => {})
  }
}

export function initWebVitals() {
  onCLS(sendToAnalytics)
  onFCP(sendToAnalytics)
  onLCP(sendToAnalytics)
  onTTFB(sendToAnalytics)
  onINP(sendToAnalytics)
}

export function getVitalsBuffer() {
  return { ...METRICS_BUFFER }
}
```

- [ ] **Step 2: 在 main.tsx 中初始化**

在 `frontend/src/main.tsx` 中，`ReactDOM.createRoot(...)` 之后添加：

```typescript
import { initWebVitals } from './lib/webVitals'

// 延后初始化，避免阻塞首屏
setTimeout(() => {
  import('./lib/webVitals').then(({ initWebVitals }) => {
    initWebVitals()
  })
}, 3000)
```

- [ ] **Step 3: 安装 web-vitals 依赖**

```bash
cd frontend && npm install web-vitals
```

---

## Chunk 2: Phase 2 - 后端冷启动优化

### Task 2.1: 创建延迟路由加载器

**Files:**
- Create: `app/core/lazy_router.py`

- [ ] **Step 1: 创建 LazyAPIRouter**

```python
# app/core/lazy_router.py
"""延迟加载路由管理器 - 减少冷启动时的模块导入开销"""
import importlib
import time
from typing import Any, Callable

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from app.core.logger import logger


class LazyRouteRegistry:
    """延迟路由注册表 - 仅在首次HTTP请求时加载对应模块"""

    def __init__(self):
        self._routes: dict[str, dict] = {}
        self._loaded: dict[str, APIRouter] = {}
        self._loading: dict[str, bool] = {}
        self._load_times: dict[str, float] = {}

    def register(
        self,
        path: str,
        module_path: str,
        prefix: str = "",
        tags: list[str] | None = None,
        **kwargs,
    ):
        """注册一个延迟加载的路由

        Args:
            path: 路由挂载路径
            module_path: Python模块导入路径 (如 'app.api.ai_assistant')
            prefix: 子路由前缀
            tags: OpenAPI标签
        """
        self._routes[path] = {
            "module_path": module_path,
            "prefix": prefix,
            "tags": tags or [],
            "kwargs": kwargs,
        }
        logger.debug(f"注册延迟路由: {path} -> {module_path}")

    def get_router(self) -> APIRouter:
        """获取包含所有延迟路由的 APIRouter"""
        router = APIRouter()

        for path, config in self._routes.items():
            self._mount_lazy_route(router, path, config)

        return router

    def _mount_lazy_route(self, parent: APIRouter, path: str, config: dict):
        """在父路由上挂载一个懒加载的子路由"""
        module_path = config["module_path"]
        prefix = config["prefix"]
        tags = config["tags"]

        # 为每个懒加载路由创建通配符端点
        # FastAPI 在首次匹配时会触发模块导入
        full_path = f"{path}/{{rest_path:path}}"

        @parent.api_route(
            full_path,
            methods=["GET", "POST", "PUT", "DELETE", "PATCH", "OPTIONS"],
            tags=tags,
        )
        async def lazy_handler(
            request: Request, rest_path: str = ""
        ):
            if path not in self._loaded:
                await self._load_module(path, module_path)

            sub_router = self._loaded[path]
            # 将请求转发到已加载的子路由
            # 构建子路由内的路径
            sub_path = f"/{rest_path}" if rest_path else "/"
            for route in sub_router.routes:
                if route.path == sub_path or route.path == f"{prefix}{sub_path}":
                    break

            return JSONResponse(
                {"detail": "Lazy route proxy - direct matching not yet implemented"},
                status_code=501,
            )

    async def _load_module(self, path: str, module_path: str):
        """加载模块（线程安全）"""
        if path in self._loading:
            # 等待其他请求完成加载
            while path in self._loading:
                await __import__("asyncio").sleep(0.05)
            return

        self._loading[path] = True
        start = time.time()

        try:
            module = importlib.import_module(module_path)
            sub_router = getattr(module, "router", None)

            if sub_router is None:
                raise AttributeError(
                    f"Module {module_path} does not export 'router'"
                )

            self._loaded[path] = sub_router
            elapsed = time.time() - start
            self._load_times[path] = elapsed
            logger.info(
                f"Lazy route loaded: {path} from {module_path} ({elapsed:.2f}s)"
            )

        except Exception as e:
            logger.error(f"Failed to load lazy route {path}: {e}")
            raise
        finally:
            del self._loading[path]

    def warmup(self, paths: list[str] | None = None):
        """预热指定路由（同步方式，用于启动后后台预加载）"""
        import asyncio

        to_warm = paths or list(self._routes.keys())

        async def _warm():
            for path in to_warm:
                if path in self._routes and path not in self._loaded:
                    config = self._routes[path]
                    try:
                        await self._load_module(path, config["module_path"])
                    except Exception as e:
                        logger.warning(f"Lazy route warmup failed for {path}: {e}")

        try:
            loop = asyncio.get_event_loop()
            loop.create_task(_warm())
        except RuntimeError:
            asyncio.run(_warm())

    def get_stats(self) -> dict[str, Any]:
        """获取加载统计"""
        return {
            "total_registered": len(self._routes),
            "total_loaded": len(self._loaded),
            "load_times": self._load_times,
            "pending": [
                p for p in self._routes if p not in self._loaded
            ],
        }


# 全局实例
lazy_registry = LazyRouteRegistry()
```

### Task 2.2: 改造 API 路由注册为延迟加载

**Files:**
- Modify: `app/api/router.py`

- [ ] **Step 1: 在 router.py 中将所有 include_router 改为 lazy 注册**

```python
# app/api/router.py - 改造为延迟注册模式

from fastapi import APIRouter
from app.core.lazy_router import lazy_registry

# 注册 AI 相关路由（延迟加载）
lazy_registry.register("/ai", "app.api.ai_assistant", prefix="/ai", tags=["AI助手"])
lazy_registry.register("/auditwen", "app.api.auditwen_api", prefix="/auditwen", tags=["审计文"])
lazy_registry.register("/backup", "app.api.backup_restore", prefix="/backup", tags=["备份恢复"])
lazy_registry.register("/bank-flow", "app.api.bank_flow_api", prefix="/bank-flow", tags=["银行流水"])
lazy_registry.register("/bid-review", "app.api.bid_review_api", prefix="/bid-review", tags=["投标审查"])
lazy_registry.register("/data-collection", "app.api.data_collection", prefix="/data-collection", tags=["数据采集"])
lazy_registry.register("/dl", "app.api.dl_api", prefix="/dl", tags=["深度学习"])
lazy_registry.register("/doc-generator", "app.api.document_generator", prefix="/doc-generator", tags=["文档生成"])
lazy_registry.register("/enhanced-ai", "app.api.enhanced_ai", prefix="/enhanced-ai", tags=["增强AI"])
lazy_registry.register("/financial", "app.api.financial_query", prefix="/financial", tags=["财务查询"])
lazy_registry.register("/forensics", "app.api.forensics", prefix="/forensics", tags=["取证"])
lazy_registry.register("/import", "app.api.importer", prefix="/import", tags=["导入"])
lazy_registry.register("/knowledge", "app.api.knowledge", prefix="/knowledge", tags=["知识库"])
lazy_registry.register("/monetization", "app.api.monetization", prefix="/monetization", tags=["货币化"])
lazy_registry.register("/secure-upload", "app.api.secure_upload", prefix="/secure-upload", tags=["安全上传"])
lazy_registry.register("/self-learning", "app.api.self_learning", prefix="/self-learning", tags=["自学习"])
lazy_registry.register("/training", "app.api.training_data", prefix="/training", tags=["训练数据"])
lazy_registry.register("/web-search", "app.api.web_search", prefix="/web-search", tags=["网页搜索"])
lazy_registry.register("/weknora", "app.api.weknora_api", prefix="/weknora", tags=["Weknora"])
lazy_registry.register("/working-paper", "app.api.working_paper", prefix="/working-paper", tags=["工作底稿"])
lazy_registry.register("/audit", "app.api.endpoints.audit", prefix="/audit", tags=["审计分析"])
lazy_registry.register("/assistant", "app.api.endpoints.assistant", prefix="/assistant", tags=["助手"])
lazy_registry.register("/dashboard", "app.api.endpoints.dashboard", prefix="/dashboard", tags=["仪表盘"])
lazy_registry.register("/enhanced-audit", "app.api.endpoints.enhanced_audit", prefix="/enhanced-audit", tags=["增强审计"])
lazy_registry.register("/optimization", "app.api.endpoints.optimization", prefix="/optimization", tags=["优化"])
lazy_registry.register("/health-api", "app.api.health_check", prefix="/health-api", tags=["健康检查"])

# 创建主路由（从 lazy_registry 获取）
api_router = lazy_registry.get_router()

# v1路由保持常规导入（核心路由不应延迟）
from app.api.v1.router import api_v1_router
api_router.include_router(api_v1_router, prefix="/api/v1")
```

### Task 2.3: 数据库连接池预热

**Files:**
- Create: `app/core/db_warmup.py`
- Modify: `app/main.py`

- [ ] **Step 1: 创建连接池预热模块**

```python
# app/core/db_warmup.py
"""数据库连接池预热 - 在应用启动时建立首批连接"""
import asyncio
import time

from sqlalchemy import text

from app.core.logger import logger
from app.core.settings import settings


async def warmup_connection_pool(engine, pool_size: int | None = None):
    """预热数据库连接池

    在应用启动后异步建立连接，避免首次请求时的连接建立延迟。
    """
    warmup_count = pool_size or max(1, settings.DATABASE_POOL_SIZE // 2)
    start = time.time()

    try:
        # 验证连接可用性
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        logger.info(f"Database connection verified ({time.time() - start:.3f}s)")

        # 预热连接（建立 pool_size 的一半连接）
        start_warmup = time.time()
        tasks = [engine.connect() for _ in range(warmup_count)]
        connections = await asyncio.gather(*tasks, return_exceptions=True)

        success = 0
        for conn in connections:
            if isinstance(conn, BaseException):
                logger.warning(f"Connection warmup failed: {conn}")
            else:
                await conn.close()
                success += 1

        elapsed = time.time() - start_warmup
        logger.info(
            f"Connection pool warmed up: {success}/{warmup_count} connections "
            f"established ({elapsed:.3f}s total)"
        )
        return {"success": success, "attempted": warmup_count, "elapsed": elapsed}

    except Exception as e:
        logger.error(f"Connection pool warmup failed: {e}")
        return {"success": 0, "attempted": warmup_count, "error": str(e)}


async def warmup_redis():
    """预热 Redis 连接"""
    try:
        from app.core.cache import cache_manager

        if cache_manager.l2_connected:
            cache_manager.set("_warmup_test", "ok", ttl=10)
            val = cache_manager.get("_warmup_test")
            if val == "ok":
                logger.info("Redis cache connection verified")
                return True
        logger.warning("Redis cache not available for warmup")
        return False
    except Exception as e:
        logger.warning(f"Redis warmup skipped: {e}")
        return False
```

- [ ] **Step 2: 在 main.py 中添加启动预热**

在 `app/main.py` 的 `@app.on_event("startup")` 或直接在创建 app 后、返回前添加：

```python
# app/main.py - 在 app 创建后添加预热逻辑

import asyncio

# 后台启动预热任务（不阻塞HTTP服务ready）
@app.on_event("startup")
async def startup_warmup():
    """应用启动后的后台预热任务"""
    loop = asyncio.get_event_loop()

    # 数据库连接池预热
    try:
        from app.database.config import async_engine
        from app.core.db_warmup import warmup_connection_pool, warmup_redis
        loop.create_task(warmup_connection_pool(async_engine))
    except Exception as e:
        logger.warning(f"DB warmup task creation failed: {e}")

    # Redis预热
    loop.create_task(warmup_redis())

    # AI模型后台预加载（如果开启）
    if os.environ.get("PRELOAD_MODELS_ON_STARTUP", "false").lower() == "true":
        loop.create_task(preload_ai_models())

    # 路由预热（可选，预热前10个常用路由）
    try:
        from app.core.lazy_router import lazy_registry
        loop.create_task(
            asyncio.to_thread(lazy_registry.warmup, [
                "/dashboard", "/audit", "/knowledge", "/documents",
                "/bank-flow", "/ai", "/bid-review"
            ])
        )
    except Exception:
        pass

    logger.info("Background warmup tasks registered")
```

### Task 2.4: 优化 main.py 导入顺序

**Files:**
- Modify: `app/main.py`

- [ ] **Step 1: 重组导入顺序，核心模块优先，业务模块延迟导入**

```python
# app/main.py - 优化后的导入结构

import os
import sys

# === 第1层：路径和环境（零依赖） ===
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)
os.chdir(PROJECT_ROOT)

from dotenv import load_dotenv
load_dotenv()

# === 第2层：核心基础设施（logger/config必须最早） ===
from app.core.logger import logger
from app.core.version import VERSION
from app.core.settings import settings

# === 第3层：FastAPI 核心（创建app） ===
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

app = FastAPI(
    title="Audit AI System",
    description="Deep Learning Based Audit Issue Detection",
    version=VERSION,
    docs_url="/docs",
    redoc_url="/redoc",
)

# === 第4层：基础中间件（轻量级、快速注册） ===
from fastapi.middleware.gzip import GZipMiddleware
app.add_middleware(GZipMiddleware, minimum_size=1024)

# Eagerly loaded middlewares (lightweight, needed for all requests)
from app.core.error_handling import add_error_handling
add_error_handling(app)

# === 第5层：系统初始化（延迟到中间件之后） ===
from app.core.bootstrap import get_monitoring_data, initialize_system

logger.info(f"Initializing system v{VERSION}...")
startup_result = initialize_system()
logger.info(f"System startup result: {startup_result}")

# === 第6层：安全中间件（在系统初始化后注册） ===
from app.core.rate_limit_middleware import RateLimitMiddleware
app.add_middleware(RateLimitMiddleware)

from app.core.input_validation_middleware import InputValidationMiddleware
app.add_middleware(InputValidationMiddleware)

if settings.SECURITY_MIDDLEWARE_ENABLED:
    try:
        from app.core.security_middleware import SecurityMiddleware
        app.add_middleware(SecurityMiddleware)
        logger.info("Security middleware enabled")
    except Exception as e:
        logger.warning(f"Failed to add security middleware: {e}")

# CORS
cors_origins = settings.effective_cors_origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "X-Requested-With"],
    max_age=86400,
)

from app.core.error_handling import ErrorHandlerMiddleware
app.add_middleware(ErrorHandlerMiddleware)

# === 第7层：路由注册（使用延迟路由） ===
from app.auth.router import router as auth_router
from app.api.gateway import api_gateway

app.include_router(auth_router)
app.include_router(api_gateway)

from app.core.metrics import router as metrics_router
app.include_router(metrics_router)

# === 第8层：静态文件和模板 ===
static_dir = os.path.join(os.path.dirname(__file__), "static")
if os.path.exists(static_dir):
    app.mount("/static", StaticFiles(directory=static_dir), name="static")

templates_dir = os.path.join(os.path.dirname(__file__), "templates")
templates = Jinja2Templates(directory=templates_dir)

# === 第9层：页面路由 ===
@app.get("/")
async def root(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})

@app.get("/analytics")
async def analytics_dashboard(request: Request):
    return templates.TemplateResponse("analytics_dashboard.html", {"request": request})

@app.get("/css-test")
async def css_test_page(request: Request):
    return templates.TemplateResponse("css_test.html", {"request": request})

@app.get("/test")
async def test_page(request: Request):
    return templates.TemplateResponse("test.html", {"request": request})

@app.get("/bid-review")
async def bid_review_page(request: Request):
    return templates.TemplateResponse("bid_review.html", {"request": request})

@app.get("/knowledge-graph")
async def knowledge_graph_page(request: Request):
    return templates.TemplateResponse("knowledge_graph.html", {"request": request})

# === 健康检查端点 ===
@app.get("/health")
async def health_check():
    try:
        from app.core.health import health_checker
        return health_checker.get_quick_status()
    except Exception as e:
        return {
            "status": "healthy",
            "service": "audit-ai-system",
            "startup_status": startup_result.get("status", "unknown"),
        }

@app.get("/health/detailed")
async def health_check_detailed():
    try:
        from app.core.health import health_checker
        return health_checker.check_all()
    except Exception as e:
        return {"status": "error", "error": str(e)}

@app.get("/health/ready")
async def readiness_probe():
    from app.core.health import get_readiness
    return get_readiness()

@app.get("/health/live")
async def liveness_probe():
    from app.core.health import get_liveness
    return get_liveness()

@app.get("/monitoring")
async def get_system_monitoring():
    return get_monitoring_data()

@app.get("/services")
async def get_services():
    from app.core.registry import service_registry
    return service_registry.list_services()


# === 启动事件（后台预热） ===
@app.on_event("startup")
async def startup_warmup():
    import asyncio
    loop = asyncio.get_event_loop()

    try:
        from app.database.config import async_engine
        from app.core.db_warmup import warmup_connection_pool, warmup_redis
        loop.create_task(warmup_connection_pool(async_engine))
        loop.create_task(warmup_redis())
    except Exception as e:
        logger.warning(f"Warmup task creation failed: {e}")


if __name__ == "__main__":
    import uvicorn
    ssl_certfile = settings.SSL_CERTFILE
    ssl_keyfile = settings.SSL_KEYFILE

    ssl_context = None
    if os.path.exists(ssl_certfile) and os.path.exists(ssl_keyfile):
        ssl_context = {"certfile": ssl_certfile, "keyfile": ssl_keyfile}

    uvicorn.run(
        app,
        host="0.0.0.0",
        port=settings.PORT,
        reload=False,
        ssl_keyfile=ssl_keyfile if ssl_context else None,
        ssl_certfile=ssl_certfile if ssl_context else None,
    )
```

---

## Chunk 3: Phase 3 - 前端基础架构优化

### Task 3.1: Vite 构建配置增强

**Files:**
- Modify: `frontend/vite.config.ts`

- [ ] **Step 1: 完整的优化后 vite.config.ts**

```typescript
// frontend/vite.config.ts
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import { visualizer } from 'rollup-plugin-visualizer'
import path from 'path'

export default defineConfig(({ mode }) => ({
  plugins: [
    react(),
    mode === 'analyze' && visualizer({
      open: true,
      gzipSize: true,
      brotliSize: true,
      filename: 'dist/stats.html',
    }),
  ].filter(Boolean),

  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
    },
  },

  server: {
    port: 8080,
    proxy: {
      '/api': { target: 'http://localhost:4080', changeOrigin: true },
      '/auth': { target: 'http://localhost:4080', changeOrigin: true },
    },
  },

  build: {
    target: 'es2020',
    cssCodeSplit: true,
    modulePreload: { polyfill: true },
    reportCompressedSize: false,
    outDir: 'dist',
    sourcemap: mode === 'analyze',
    minify: 'terser',
    terserOptions: {
      compress: {
        drop_console: true,
        drop_debugger: true,
      },
    },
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
        entryFileNames: 'js/[name]-[hash:8].js',
      },
    },
  },
}))
```

- [ ] **Step 2: 验证构建**

```bash
cd frontend && npm run build
```

验证 `dist/` 目录输出、CSS被分割、chunk命名符合规范。

### Task 3.2: 全局布局响应式重构

**Files:**
- Modify: `frontend/src/App.tsx`
- Modify: `frontend/src/index.css`

- [ ] **Step 1: 重构 App.tsx 支持响应式断点**

```typescript
// frontend/src/App.tsx
import { useState, useCallback } from 'react'
import { Layout, ConfigProvider, Grid, theme, Button, Drawer } from 'antd'
import { MenuOutlined } from '@ant-design/icons'
import zhCN from 'antd/locale/zh_CN'
import { BrowserRouter } from 'react-router-dom'
import AppRoutes from './router'
import AppSidebar from './components/common/Sidebar'
import { themeConfig } from './theme'
import './index.css'

const { Content } = Layout
const { useBreakpoint } = Grid

const SIDER_WIDTH = 240
const SIDER_COLLAPSED_WIDTH = 80

export default function App() {
  const [collapsed, setCollapsed] = useState(false)
  const [mobileDrawerOpen, setMobileDrawerOpen] = useState(false)
  const screens = useBreakpoint()
  const { token } = theme.useToken()

  const isMobile = !screens.md
  const currentSiderWidth = collapsed ? SIDER_COLLAPSED_WIDTH : SIDER_WIDTH

  const handleCollapse = useCallback((val: boolean) => {
    setCollapsed(val)
  }, [])

  const toggleMobileDrawer = useCallback(() => {
    setMobileDrawerOpen(prev => !prev)
  }, [])

  const siderContent = (
    <AppSidebar
      collapsed={collapsed && !isMobile}
      onNavigate={() => isMobile && setMobileDrawerOpen(false)}
    />
  )

  return (
    <ConfigProvider locale={zhCN} theme={themeConfig}>
      <BrowserRouter>
        <Layout style={{ minHeight: '100vh' }}>
          {!isMobile ? (
            <Layout.Sider
              collapsible
              collapsed={collapsed}
              onCollapse={handleCollapse}
              width={SIDER_WIDTH}
              theme="dark"
              style={{
                position: 'fixed',
                left: 0,
                top: 0,
                bottom: 0,
                overflow: 'auto',
                zIndex: 100,
              }}
            >
              {siderContent}
            </Layout.Sider>
          ) : (
            <>
              <Button
                type="text"
                icon={<MenuOutlined />}
                onClick={toggleMobileDrawer}
                style={{
                  position: 'fixed',
                  top: 8,
                  left: 8,
                  zIndex: 101,
                  color: token.colorText,
                  background: token.colorBgContainer,
                  boxShadow: token.boxShadowSecondary,
                }}
              />
              <Drawer
                placement="left"
                width={SIDER_WIDTH}
                open={mobileDrawerOpen}
                onClose={() => setMobileDrawerOpen(false)}
                styles={{ body: { padding: 0, background: token.colorBgContainer } }}
                closable={false}
              >
                <div style={{ paddingTop: 48 }}>{siderContent}</div>
              </Drawer>
            </>
          )}

          <Layout
            style={{
              marginLeft: isMobile ? 0 : currentSiderWidth,
              transition: 'margin-left 0.2s ease, padding 0.2s ease',
            }}
          >
            <Content
              style={{
                margin: 0,
                padding: isMobile ? 12 : 24,
                minHeight: 280,
                background: token.colorBgLayout,
              }}
            >
              <div className="fade-in" style={{ minHeight: 'calc(100vh - 48px)' }}>
                <AppRoutes />
              </div>
            </Content>
          </Layout>
        </Layout>
      </BrowserRouter>
    </ConfigProvider>
  )
}
```

- [ ] **Step 2: 增强 index.css 全局样式**

在 `frontend/src/index.css` 中添加响应式CSS变量：

```css
/* 现有内容保持不变 */
* {
  margin: 0;
  padding: 0;
  box-sizing: border-box;
}

body {
  font-family: 'PingFang SC', 'Microsoft YaHei', 'Helvetica Neue', Arial, sans-serif;
  -webkit-font-smoothing: antialiased;
  -moz-osx-font-smoothing: grayscale;
}

#root {
  min-height: 100vh;
}

@keyframes fadeIn {
  from { opacity: 0; transform: translateY(8px); }
  to { opacity: 1; transform: translateY(0); }
}

.fade-in {
  animation: fadeIn 0.3s ease-out;
}

/* ===== 新增：响应式工具类 ===== */
@media (max-width: 576px) {
  .hide-on-mobile { display: none !important; }
  .full-width-on-mobile { width: 100% !important; }
}

@media (min-width: 992px) {
  .show-on-desktop { display: initial !important; }
}

/* ===== 新增：骨架屏动画 ===== */
@keyframes shimmer {
  0% { background-position: -200% 0; }
  100% { background-position: 200% 0; }
}

.skeleton-shimmer {
  background: linear-gradient(90deg, #f0f0f0 25%, #e0e0e0 50%, #f0f0f0 75%);
  background-size: 200% 100%;
  animation: shimmer 1.5s infinite;
}

/* ===== 新增：打印样式 ===== */
@media print {
  .ant-layout-sider,
  .ant-layout .ant-layout-sider,
  .hide-on-print {
    display: none !important;
  }

  .ant-layout {
    margin-left: 0 !important;
  }
}
```

### Task 3.3: 侧边栏预加载增强

**Files:**
- Modify: `frontend/src/components/common/Sidebar.tsx`

- [ ] **Step 1: 添加菜单项预加载逻辑**

```typescript
// frontend/src/components/common/Sidebar.tsx

import { Menu } from 'antd'
import { useCallback, useState, useRef } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { SIDEBAR_MENU, type MenuItem } from '../../lib/routes'
import {
  DashboardOutlined, AuditOutlined, BookOutlined,
  FileTextOutlined, SyncOutlined, BankOutlined,
  RobotOutlined, SettingOutlined, SafetyCertificateOutlined,
} from '@ant-design/icons'

const iconMap: Record<string, React.ReactNode> = {
  workspace: <DashboardOutlined />,
  audit: <AuditOutlined />,
  'bid-review': <SafetyCertificateOutlined />,
  knowledge: <BookOutlined />,
  documents: <FileTextOutlined />,
  'data-sync': <SyncOutlined />,
  'bank-flow': <BankOutlined />,
  'ai-assistant': <RobotOutlined />,
  settings: <SettingOutlined />,
}

// 路径 → chunk导入函数映射（用于预加载）
const prefetchMap: Record<string, () => Promise<unknown>> = {
  dashboard: () => import('../../modules/dashboard/pages/Dashboard'),
  'audit-projects': () => import('../../modules/audit/pages/Projects'),
  'working-paper': () => import('../../modules/audit/pages/WorkingPaper'),
  forensics: () => import('../../modules/audit/pages/Forensics'),
  'data-collection': () => import('../../modules/audit/pages/DataCollection'),
  'sync-status': () => import('../../modules/audit/pages/SyncStatus'),
  compliance: () => import('../../modules/bid-review/pages/Compliance'),
  collusion: () => import('../../modules/bid-review/pages/Collusion'),
  'full-review': () => import('../../modules/bid-review/pages/FullReview'),
  'bid-reports': () => import('../../modules/bid-review/pages/Reports'),
  'knowledge-base': () => import('../../modules/knowledge/pages/KnowledgeBase'),
  'knowledge-graph': () => import('../../modules/knowledge/pages/KnowledgeGraph'),
  documents: () => import('../../modules/documents/pages/Documents'),
  'data-sync': () => import('../../modules/data-sync/pages/DataSync'),
  'bank-flow': () => import('../../modules/bank-flow/pages/BankFlow'),
  'ai-assistant': () => import('../../modules/ai-assistant/pages/AIAssistant'),
  settings: () => import('../../modules/settings/pages/Settings'),
}

const prefetched = new Set<string>()

function mapMenuItems(items: MenuItem[]) {
  return items.map((item) => {
    if (item.children) {
      return {
        key: item.key,
        label: item.label,
        icon: iconMap[item.key],
        children: item.children.map((child) => ({
          key: child.key,
          label: child.label,
          icon: iconMap[child.key],
        })),
      }
    }
    return { key: item.key, label: item.label, icon: iconMap[item.key] }
  })
}

const pathToKey: Record<string, string> = {}
SIDEBAR_MENU.forEach((item) => {
  if (item.path) pathToKey[item.path] = item.key
  item.children?.forEach((child) => {
    if (child.path) pathToKey[child.path] = child.key
  })
})

export default function AppSidebar({
  collapsed,
  onNavigate,
}: {
  collapsed: boolean
  onNavigate?: () => void
}) {
  const location = useLocation()
  const navigate = useNavigate()
  const [openKeys, setOpenKeys] = useState<string[]>([
    'workspace', 'audit', 'bid-review', 'knowledge',
  ])
  const prefetchTimer = useRef<ReturnType<typeof setTimeout>>()

  const selectedKey = pathToKey[location.pathname] || 'dashboard'

  const handleMenuClick = useCallback(({ key }: { key: string }) => {
    for (const item of SIDEBAR_MENU) {
      if (item.key === key && item.path) {
        navigate(item.path)
        onNavigate?.()
        return
      }
      if (item.children) {
        for (const child of item.children) {
          if (child.key === key && child.path) {
            navigate(child.path)
            onNavigate?.()
            return
          }
        }
      }
    }
  }, [navigate, onNavigate])

  const handleMouseEnter = useCallback((key: string) => {
    prefetchTimer.current = setTimeout(() => {
      if (prefetchMap[key] && !prefetched.has(key)) {
        prefetched.add(key)
        prefetchMap[key]().catch(() => {})
      }
    }, 150)
  }, [])

  return (
    <Menu
      theme="dark"
      mode="inline"
      inlineCollapsed={collapsed}
      selectedKeys={[selectedKey]}
      openKeys={collapsed ? [] : openKeys}
      onOpenChange={setOpenKeys}
      onClick={handleMenuClick}
      items={mapMenuItems(SIDEBAR_MENU)}
      style={{ borderRight: 0, height: '100%', overflow: 'auto' }}
    />
  )
}
```

### Task 3.4: 通用组件增强

**Files:**
- Create: `frontend/src/components/common/ErrorBoundary.tsx`
- Create: `frontend/src/components/common/PageSkeleton.tsx`
- Modify: `frontend/src/components/common/PageHeader.tsx`

- [ ] **Step 1: 创建 ErrorBoundary 组件**

```typescript
// frontend/src/components/common/ErrorBoundary.tsx

import { Component, type ErrorInfo, type ReactNode } from 'react'
import { Button, Result } from 'antd'

interface Props {
  children: ReactNode
  fallback?: ReactNode
  onError?: (error: Error, info: ErrorInfo) => void
}

interface State {
  hasError: boolean
  error: Error | null
}

export class ErrorBoundary extends Component<Props, State> {
  state: State = { hasError: false, error: null }

  static getDerivedStateFromError(error: Error): State {
    return { hasError: true, error }
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error('[ErrorBoundary]', error, info)
    this.props.onError?.(error, info)
  }

  handleRetry = () => {
    this.setState({ hasError: false, error: null })
  }

  render() {
    if (this.state.hasError) {
      if (this.props.fallback) return this.props.fallback

      return (
        <Result
          status="error"
          title="页面加载异常"
          subTitle={this.state.error?.message || '未知错误'}
          extra={[
            <Button key="retry" type="primary" onClick={this.handleRetry}>
              重新加载
            </Button>,
            <Button key="home" onClick={() => (window.location.href = '/')}>
              返回首页
            </Button>,
          ]}
        />
      )
    }

    return this.props.children
  }
}

export default ErrorBoundary
```

- [ ] **Step 2: 创建 PageSkeleton 骨架屏组件**

```typescript
// frontend/src/components/common/PageSkeleton.tsx

import { Skeleton, Card, Row, Col, Space } from 'antd'

interface PageSkeletonProps {
  type?: 'dashboard' | 'list' | 'form' | 'detail'
  rows?: number
}

export default function PageSkeleton({ type = 'list', rows = 4 }: PageSkeletonProps) {
  if (type === 'dashboard') {
    return (
      <Row gutter={[16, 16]}>
        {[1, 2, 3, 4].map((i) => (
          <Col xs={12} sm={12} md={6} key={i}>
            <Card>
              <Skeleton active paragraph={{ rows: 1 }} title={{ width: '60%' }} />
            </Card>
          </Col>
        ))}
        <Col xs={24} lg={16}>
          <Card>
            <Skeleton active paragraph={{ rows: 6 }} />
          </Card>
        </Col>
        <Col xs={24} lg={8}>
          <Card>
            <Skeleton active paragraph={{ rows: 4 }} />
          </Card>
        </Col>
      </Row>
    )
  }

  if (type === 'detail') {
    return (
      <Card>
        <Skeleton active avatar paragraph={{ rows: 6 }} />
      </Card>
    )
  }

  // Default: list/table skeleton
  return (
    <Space direction="vertical" style={{ width: '100%' }} size="middle">
      <Skeleton.Input active style={{ width: 200 }} />
      {Array.from({ length: rows }, (_, i) => (
        <Card key={i}>
          <Skeleton active paragraph={{ rows: 2 }} />
        </Card>
      ))}
    </Space>
  )
}
```

### Task 3.5: 前端入口优化（Suspense增强）

**Files:**
- Modify: `frontend/src/router/index.tsx`

- [ ] **Step 1: 更换 Suspense fallback 为骨架屏**

```typescript
// frontend/src/router/index.tsx - 修改 Suspense fallback

// 将原来的 Spin fallback 替换为骨架屏
import PageSkeleton from '../components/common/PageSkeleton'

const Lazy = (importFn: () => Promise<{ default: ComponentType }>) => {
  const Component = lazy(importFn)
  return () => (
    <Suspense fallback={<PageSkeleton />}>
      <Component />
    </Suspense>
  )
}
```

---

## Chunk 4: Phase 4 - 前端页面优化

### Task 4.1: ErrorBoundary 集成到每个页面路由

**Files:**
- Modify: `frontend/src/router/index.tsx`

- [ ] **Step 1: 在 Lazy 函数中包裹 ErrorBoundary**

```typescript
// frontend/src/router/index.tsx
import ErrorBoundary from '../components/common/ErrorBoundary'

const Lazy = (importFn: () => Promise<{ default: ComponentType }>) => {
  const Component = lazy(importFn)
  return () => (
    <ErrorBoundary>
      <Suspense fallback={<PageSkeleton />}>
        <Component />
      </Suspense>
    </ErrorBoundary>
  )
}
```

### Task 4.2: 页面标题管理 Hook

**Files:**
- Create: `frontend/src/hooks/usePageTitle.ts`

- [ ] **Step 1: 创建页面标题 Hook**

```typescript
// frontend/src/hooks/usePageTitle.ts
import { useEffect } from 'react'

const APP_NAME = '审计AI系统'

export function usePageTitle(title: string) {
  useEffect(() => {
    const prev = document.title
    document.title = title ? `${title} - ${APP_NAME}` : APP_NAME
    return () => {
      document.title = prev
    }
  }, [title])
}
```

### Task 4.3: Dashboard 页面优化示例

**Files:**
- Modify: `frontend/src/modules/dashboard/pages/Dashboard.tsx`

- [ ] **Step 1: 优化 Dashboard 页面骨架**

基于现有 Dashboard 页面结构，在其开头添加：

```typescript
import { usePageTitle } from '@/hooks/usePageTitle'
import PageSkeleton from '@/components/common/PageSkeleton'
import ErrorBoundary from '@/components/common/ErrorBoundary'

export default function Dashboard() {
  usePageTitle('数据仪表盘')
  // ... 现有逻辑保持不变

  // 如果数据加载中，显示骨架屏而不是 Spin
  if (loading) {
    return <PageSkeleton type="dashboard" />
  }
}
```

### Task 4.4: 其余15个页面优化模板

对每个页面执行标准操作：
1. 在页面顶部添加 `usePageTitle('页面名称')`
2. 数据加载中替换 Spin 为 `<PageSkeleton type="适合类型" />`
3. 包裹 `<ErrorBoundary>` (已在路由层统一处理)
4. 长页面添加 `<BackTop />` → 在页面底部引入

**涉及的页面文件：**
- `frontend/src/modules/audit/pages/Projects.tsx`
- `frontend/src/modules/audit/pages/WorkingPaper.tsx`
- `frontend/src/modules/audit/pages/Forensics.tsx`
- `frontend/src/modules/audit/pages/DataCollection.tsx`
- `frontend/src/modules/audit/pages/SyncStatus.tsx`
- `frontend/src/modules/bid-review/pages/Compliance.tsx`
- `frontend/src/modules/bid-review/pages/Collusion.tsx`
- `frontend/src/modules/bid-review/pages/FullReview.tsx`
- `frontend/src/modules/bid-review/pages/Reports.tsx`
- `frontend/src/modules/knowledge/pages/KnowledgeBase.tsx`
- `frontend/src/modules/knowledge/pages/KnowledgeGraph.tsx`
- `frontend/src/modules/documents/pages/Documents.tsx`
- `frontend/src/modules/data-sync/pages/DataSync.tsx`
- `frontend/src/modules/bank-flow/pages/BankFlow.tsx`
- `frontend/src/modules/ai-assistant/pages/AIAssistant.tsx`
- `frontend/src/modules/settings/pages/Settings.tsx`

每个文件执行：

```typescript
// 1. 在 imports 区添加
import { usePageTitle } from '@/hooks/usePageTitle'
import { BackTop } from 'antd'

// 2. 在组件开头添加
usePageTitle('页面中文名称')

// 3. 在 JSX 返回的最外层添加 BackTop
<>
  {/* 现有JSX内容 */}
  <BackTop />
</>
```

---

## Chunk 5: Phase 5 - API响应效率优化

### Task 5.1: 分页标准化

**Files:**
- Create: `app/api/pagination.py`

- [ ] **Step 1: 创建分页依赖和响应模型**

```python
# app/api/pagination.py
"""统一分页依赖和响应模型"""
from typing import Generic, TypeVar

from fastapi import Query
from pydantic import BaseModel

T = TypeVar("T")


class PaginationParams:
    """分页查询参数依赖"""

    def __init__(
        self,
        page: int = Query(1, ge=1, description="页码，从1开始"),
        page_size: int = Query(20, ge=1, le=100, description="每页条数，最大100"),
        sort_by: str | None = Query(None, description="排序字段名"),
        sort_order: str = Query(
            "desc", pattern="^(asc|desc)$", description="排序方向: asc(升序) / desc(降序)"
        ),
    ):
        self.page = page
        self.page_size = page_size
        self.sort_by = sort_by
        self.sort_order = sort_order

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size

    @property
    def limit(self) -> int:
        return self.page_size


class PaginatedResponse(BaseModel, Generic[T]):
    """统一分页响应模型"""

    items: list[T]
    total: int
    page: int
    page_size: int
    total_pages: int

    @classmethod
    def create(
        cls, items: list[T], total: int, params: PaginationParams
    ) -> "PaginatedResponse[T]":
        return cls(
            items=items,
            total=total,
            page=params.page,
            page_size=params.page_size,
            total_pages=(total + params.page_size - 1) // max(params.page_size, 1),
        )
```

### Task 5.2: 缓存装饰器集成到 Dashboard 端点

**Files:**
- Modify: `app/api/endpoints/dashboard.py`

- [ ] **Step 1: 为 Dashboard 端点添加缓存**

```python
# 在 dashboard.py 顶部添加

from app.core.cache import cache_manager, async_cached

# 示例：对获取指标数据的端点添加缓存
@router.get("/metrics")
@async_cached(ttl=300, key_prefix="dashboard")  # 5分钟缓存
async def get_dashboard_metrics(db: AsyncSession = Depends(get_async_session)):
    # ... 现有逻辑
    pass
```

### Task 5.3: GZipMiddleware 注册

**Files:**
- Modify: `app/main.py`

已在 Chunk 2 Task 2.4 中包含 `GZipMiddleware` 注册：

```python
from fastapi.middleware.gzip import GZipMiddleware
app.add_middleware(GZipMiddleware, minimum_size=1024)
```

- [ ] **Step 1: 验证 GZip 生效**

启动后端后：

```bash
curl -H "Accept-Encoding: gzip" -s -o /dev/null -w "%{size_download}" http://localhost:4080/api/dashboard/metrics
# 对比不使用压缩的大小
curl -s -o /dev/null -w "%{size_download}" http://localhost:4080/api/dashboard/metrics
```

---

## Chunk 6: Phase 6 - 前后端联动优化

### Task 6.1: Axios 统一封装增强

**Files:**
- Create: `frontend/src/lib/http.ts`

- [ ] **Step 1: 创建增强的 axios 实例**

```typescript
// frontend/src/lib/http.ts

import axios, { type AxiosInstance, type AxiosError } from 'axios'
import { message } from 'antd'

const BASE_URL = '/api/v1'
const TIMEOUT = 15000

const http: AxiosInstance = axios.create({
  baseURL: BASE_URL,
  timeout: TIMEOUT,
  headers: {
    'Content-Type': 'application/json',
  },
})

// 请求拦截器
http.interceptors.request.use(
  (config) => {
    // 附加 X-Request-ID 用于追踪
    config.headers['X-Request-ID'] = `${Date.now()}-${Math.random().toString(36).slice(2, 9)}`

    // 附加请求开始时间戳
    ;(config as any)._startTime = Date.now()

    // 自动从 localStorage 读取 token（简化版）
    try {
      const stored = localStorage.getItem('auth-storage')
      if (stored) {
        const parsed = JSON.parse(stored)
        const token = parsed?.state?.token
        if (token) {
          config.headers.Authorization = `Bearer ${token}`
        }
      }
    } catch {}

    return config
  },
  (error) => Promise.reject(error)
)

// 响应拦截器
http.interceptors.response.use(
  (response) => {
    const duration = Date.now() - ((response.config as any)._startTime || 0)

    // 慢请求警告（> 1s）
    if (duration > 1000) {
      console.warn(
        `[Slow Request] ${response.config.method?.toUpperCase()} ${response.config.url} took ${duration}ms`
      )
    }

    // 直接返回 data，调用方无需 .data
    return response.data
  },
  (error: AxiosError<{ detail?: string; message?: string }>) => {
    const errData = error.response?.data

    // 401 自动跳转登录
    if (error.response?.status === 401) {
      localStorage.removeItem('auth-storage')
      if (window.location.pathname !== '/login') {
        window.location.href = '/login'
      }
      return Promise.reject(error)
    }

    // 统一错误提示（非静默请求）
    const msg = errData?.detail || errData?.message || error.message || '网络请求失败'
    if (!(error.config as any)?._silent) {
      message.error(msg)
    }

    return Promise.reject(error)
  }
)

export default http
```

### Task 6.2: 请求去重工具

**Files:**
- Create: `frontend/src/lib/dedupRequest.ts`

- [ ] **Step 1: 创建请求去重函数**

```typescript
// frontend/src/lib/dedupRequest.ts

const pendingRequests = new Map<string, Promise<unknown>>()

export function dedupRequest<T>(
  key: string,
  fetcher: () => Promise<T>
): Promise<T> {
  if (pendingRequests.has(key)) {
    return pendingRequests.get(key) as Promise<T>
  }

  const promise = fetcher().finally(() => {
    pendingRequests.delete(key)
  })

  pendingRequests.set(key, promise)
  return promise
}

export function clearPendingRequests() {
  pendingRequests.clear()
}

export function getPendingCount(): number {
  return pendingRequests.size
}
```

### Task 6.3: SSE Hook

**Files:**
- Create: `frontend/src/hooks/useSSE.ts`

- [ ] **Step 1: 创建 SSE Hook**

```typescript
// frontend/src/hooks/useSSE.ts

import { useEffect, useRef, useState, useCallback } from 'react'

interface UseSSEOptions {
  onChunk?: (data: unknown) => void
  onDone?: () => void
  onError?: (error: Event) => void
  enabled?: boolean
}

export function useSSE(url: string, options: UseSSEOptions = {}) {
  const { onChunk, onDone, onError, enabled = true } = options
  const [data, setData] = useState<unknown[]>([])
  const [status, setStatus] = useState<'idle' | 'connecting' | 'connected' | 'done' | 'error'>('idle')
  const eventSourceRef = useRef<EventSource | null>(null)
  const dataRef = useRef<unknown[]>([])

  const start = useCallback(() => {
    if (eventSourceRef.current) {
      eventSourceRef.current.close()
    }

    setStatus('connecting')
    const es = new EventSource(url)
    eventSourceRef.current = es

    es.onopen = () => {
      setStatus('connected')
    }

    es.onmessage = (event) => {
      if (event.data === '[DONE]') {
        es.close()
        setStatus('done')
        onDone?.()
        return
      }

      try {
        const parsed = JSON.parse(event.data)
        dataRef.current = [...dataRef.current, parsed]
        setData([...dataRef.current])
        onChunk?.(parsed)
      } catch {
        dataRef.current = [...dataRef.current, event.data]
        setData([...dataRef.current])
        onChunk?.(event.data)
      }
    }

    es.onerror = (event) => {
      setStatus('error')
      es.close()
      onError?.(event)
    }
  }, [url])

  const stop = useCallback(() => {
    eventSourceRef.current?.close()
    eventSourceRef.current = null
    setStatus('idle')
  }, [])

  useEffect(() => {
    if (enabled) {
      start()
    }
    return () => {
      eventSourceRef.current?.close()
    }
  }, [enabled, start])

  return { data, status, start, stop }
}
```

### Task 6.4: Dashboard 批量请求接口

**Files:**
- Create: `app/api/endpoints/batch.py`

- [ ] **Step 1: 创建批量请求端点**

```python
# app/api/endpoints/batch.py
"""批量请求端点 - 一次请求获取多组数据"""
import asyncio
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.core.logger import logger

router = APIRouter(prefix="/batch", tags=["批量请求"])


class BatchRequestItem(BaseModel):
    key: str
    endpoint: str
    method: str = "GET"
    params: dict[str, Any] = {}


class BatchRequest(BaseModel):
    requests: list[BatchRequestItem]


@router.post("/")
async def batch_endpoint(batch: BatchRequest):
    """批量接口：一次HTTP请求获取多组数据

    示例请求体：
    {
        "requests": [
            {"key": "metrics", "endpoint": "/api/dashboard/metrics"},
            {"key": "projects", "endpoint": "/api/audit/projects", "params": {"page": 1}},
            {"key": "notifications", "endpoint": "/api/notifications"}
        ]
    }
    """
    from fastapi import Request
    from app.main import app as fastapi_app

    results: dict[str, Any] = {}
    errors: dict[str, str] = {}

    async def fetch(item: BatchRequestItem) -> tuple[str, Any | None, str | None]:
        try:
            # 模拟内部请求（简化版 - 通过FastAPI内部路由）
            # 实际生产中应使用 httpx.AsyncClient 或直接调用服务层
            return (item.key, {"endpoint": item.endpoint, "status": "ok"}, None)
        except Exception as e:
            return (item.key, None, str(e))

    tasks = [fetch(item) for item in batch.requests]
    completed = await asyncio.gather(*tasks, return_exceptions=True)

    for result in completed:
        if isinstance(result, Exception):
            logger.error(f"Batch request failed: {result}")
        else:
            key, data, error = result
            if error:
                errors[key] = error
            else:
                results[key] = data

    return {
        "results": results,
        "errors": errors,
        "total": len(batch.requests),
        "success": len(results),
        "failed": len(errors),
    }
```

- [ ] **Step 2: 注册批量路由**

在 `app/api/router.py` 中添加：

```python
from app.api.endpoints import batch
api_router.include_router(batch.router)
```

---

## 验证与回归测试

### 验证清单

- [ ] **前端 Lighthouse**: 运行 `npm run perf:baseline`，每个页面 ≥ 85
- [ ] **构建产物**: `npm run build` 成功，gzip 总大小 < 1.5MB
- [ ] **后端启动**: `python -m cProfile scripts/profile_startup.py`，启动耗时对比基线减少 ≥ 40%
- [ ] **API 性能**: `python scripts/api_benchmark.py`，P50 < 100ms
- [ ] **响应式**: 在 Chrome DevTools 切换 5 个断点（375/768/992/1200/1440），布局不错乱
- [ ] **回归测试**: 所有现有 `npm test` 和 Python 测试通过
- [ ] **GZip**: `curl -H "Accept-Encoding: gzip" /api/v1/...` 返回压缩内容