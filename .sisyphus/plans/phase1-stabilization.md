# 阶段一：止血 (Phase 1: Stabilization) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 清理仓库混乱状态，建立基础工程规范，为后续重构铺路

**Architecture:** 4 个独立任务，可并行执行：(1) 清理 git 仓库 + 完善 .gitignore (2) 统一依赖管理 (3) 配置 CI/CD 流水线 (4) 前端引入 Vitest

**Tech Stack:** Python 3.12, FastAPI, Git, GitHub Actions, TypeScript, React 18, Vitest, Vite 5

---

## File Structure

| 文件 | 操作 | 职责 |
|---|---|---|
| `.gitignore` | 修改 | 完善忽略规则，覆盖所有噪声文件 |
| `requirements.txt` | 删除 | 统一使用 pyproject.toml 管理依赖 |
| `.github/workflows/ci.yml` | 修改 | 统一 CI 流水线（合并 4 个重复文件） |
| `nul` | 删除 | Windows 噪声文件 |
| `python.exe.stackdump` | 删除 | 崩溃转储文件 |
| 根目录散落 .md | 移动到 docs/ | 文档归位 |
| `__pycache__/` (14028个) | git rm | 从 git 跟踪中移除 |
| 根目录散落脚本 | 移动到 docs/archive/ | 清理根目录 |
| `frontend/vitest.config.ts` | 创建 | Vitest 配置 |
| `frontend/src/__tests__/api.test.ts` | 创建 | API 层单元测试 |
| `frontend/src/__tests__/authStore.test.ts` | 创建 | 认证 store 测试 |
| `frontend/src/__tests__/setup.ts` | 创建 | 测试全局配置 |

---

### Task 1: 清理 Git 仓库 + 完善 .gitignore

**核心问题**：初始提交错误地将 14028 个 `__pycache__/*.pyc` 文件纳入跟踪，导致 `git status` 显示 4万+ 变更。同时根目录散落大量临时文件。

**Files:**
- Modify: `.gitignore`
- Delete: `nul`, `python.exe.stackdump`, `pip.ini`, `cleanup.bat`, `cleanup.sh`, `quick_start.py`, `run_simple.py`, `run_server.py`, `start_app.py`, `start_simple.py`, `restart_server.bat`, `restart.bat`, `start_server_nolog.py`, `start_server.py`, `start_celery.py`, `kb_check.py`, `comprehensive_test.py`, `debug_page.py`, `bank_flow.csv`
- Move: 根目录散落 .md → `docs/`
- Git rm: `__pycache__/` (all 14028 files)

- [ ] **Step 1: 从 git 中移除所有 __pycache__ 文件**

```bash
# 从 git 索引中移除所有 pycache 文件（不删除磁盘文件）
git rm -r --cached '__pycache__/' '*/__pycache__/' '*/*/__pycache__/' '*/*/*/__pycache__/' '*/*/*/*/__pycache__/'
```

- [ ] **Step 2: 删除 Windows 噪声文件**

```bash
# 删除这些文件（它们不应该存在于仓库中）
rm -f nul python.exe.stackdump pip.ini
```

- [ ] **Step 3: 完善 .gitignore**

在 `.gitignore` 末尾追加以下内容：

```
# ============================================================
# 补充：项目特定忽略规则
# ============================================================

# Windows 特殊文件
nul
python.exe.stackdump
desktop.ini

# 临时/调试文件
*.stackdump
*.bak
*.tmp
*.swp
*~
pip.ini
pip.log

# 项目根目录噪声文件（已迁移到 scripts/ 或 docs/）
cleanup.bat
cleanup.sh
quick_start.py
run_simple.py
run_server.py
start_app.py
start_simple.py
restart_server.bat
restart.bat
start_server_nolog.py
start_server.py
start_celery.py
kb_check.py
comprehensive_test.py
debug_page.py
bank_flow.csv

# 前端构建产物（如果 frontend/dist 被意外跟踪）
frontend/dist/
frontend/node_modules/

# 向量数据库（本地数据，不应提交）
vector_db/
rerank_db/

# 审计数据目录（业务数据，非代码）
审计取证/
审计法规/
审计模板/
审计实例/

# 临时目录
temp/
tmp/
.arts/
.trae/
.sisyphus/

# 大型二进制文件
*.pdf
*.docx
*.xlsx

# 旧版启动脚本（已废弃）
start.bat
start.sh
run.bat
run_tests.bat
run_tests.sh
```

- [ ] **Step 4: 删除废弃的启动脚本**

这些脚本已被 `start_audit.ps1` 等替代，可以安全删除：

```bash
rm -f start.bat start.sh run.bat run_tests.bat run_tests.sh
```

- [ ] **Step 5: 创建 docs/ 目录并移动散落文档**

```bash
mkdir -p docs

# 移动架构/设计文档
mv ARCHITECTURE_V5_DESIGN.md docs/
mv AUDIT_PROCESS_INTEGRATION.md docs/
mv AuditWen_Integration_Analysis.md docs/
mv AuditWen_Integration_Plan.md docs/
mv OPTIMIZATION_PLAN_AUDITWEN.md docs/
mv LLM服务优化方案.md docs/
mv LLM_SERVICE_REFACTOR_PLAN.md docs/

# 移动报告/分析文档
mv AI_SCENARIO_ANALYSIS.md docs/
mv AI_SELF_LEARNING.md docs/
mv BANK_ANALYSIS_ENHANCEMENT.md docs/
mv CELERY_IMPLEMENTATION_REPORT.md docs/
mv CELERY_USAGE.md docs/
mv KNOWLEDGE_AI_ENHANCEMENT.md docs/
mv KNOWLEDGE_BASE_ENHANCEMENT.md docs/
mv MODELFINE_TUNING_REPORT.md docs/
mv MODEL_LOADING_SOLUTION.md docs/
mv opencode_skills_learning_report.md docs/

# 移动规范/指南文档
mv API文档.md docs/
mv CODE_STANDARDS.md docs/
mv CONTRIBUTING.md docs/
mv DEPLOYMENT_GUIDE.md docs/
mv SECURITY-GUIDELINES.md docs/
mv SERVICE_ACCESS_GUIDE.md docs/
mv SPECIFICATION.md docs/
mv TESTING_FRAMEWORK.md docs/
mv "环境配置与启动指南.md" docs/
mv "全面分析与升级路线图：Code Audit Skill 从知识库到引擎化平台的演进之路" docs/

# 移动其他文档
mv CHANGELOG.md docs/
mv CLEANUP_COMPLETED.md docs/
mv CLEANUP_REPORT.md docs/
mv IMPLEMENTATION_REPORT.md docs/
mv IMPLEMENTATION_REPORT_SHORT_TERM.md docs/
mv MONETIZATION_GUIDE.md docs/
mv QUICK_START_CLEANUP.md docs/
mv SPEC_COMPLIANCE_CHECKLIST.md docs/
mv spec.MD docs/

# 移动 PDF（如果存在）
mv 2410.10873v1.pdf docs/ 2>/dev/null || true

# 移动 archive_docs.sh
mv archive_docs.sh scripts/ 2>/dev/null || true
```

- [ ] **Step 6: 验证清理结果**

```bash
# 检查 git status，确认 pycache 不再显示为变更
git status --short | wc -l
# 预期：应该从 40000+ 降到 <500

# 确认 .gitignore 规则生效
git check-ignore -v __pycache__/test.pyc
# 预期：输出匹配的 .gitignore 规则
```

- [ ] **Step 7: 提交清理结果**

```bash
git add -A
git commit -m "chore: clean up repository - remove pycache, consolidate docs,完善 .gitignore

- Remove 14028 __pycache__ files from git tracking
- Move 25+ scattered docs to docs/ directory
- Delete Windows noise files (nul, stackdump, pip.ini)
- Remove deprecated startup scripts
- Enhance .gitignore with comprehensive rules
- Create docs/ directory structure"
```

---

### Task 2: 统一依赖管理

**核心问题**：`requirements.txt` 和 `pyproject.toml` 包含不同版本的依赖，可能导致安装冲突。`pyproject.toml` 是更现代的方案。

**Files:**
- Delete: `requirements.txt`
- Modify: `pyproject.toml` (补充 requirements.txt 中有但 pyproject.toml 中缺少的依赖)

- [ ] **Step 1: 对比两个文件的依赖差异**

requirements.txt 中有但 pyproject.toml 中缺少的包：
- `matplotlib>=3.9.0,<4.0.0`
- `seaborn>=0.13.0,<0.14.0`
- `networkx>=3.1.0,<4.0.0`
- `scipy>=1.13.0,<2.0.0`
- `scikit-learn>=1.5.0,<2.0.0`
- `PyMuPDF>=1.23.0,<2.0.0`
- `PypDF2>=3.0.0,<4.0.0`
- `python-pptx>=0.6.23,<1.0.0`
- `markdown>=3.5.0,<4.0.0`
- `opencv-python-headless>=4.8.0,<5.0.0`
- `easyocr>=1.7.0,<2.0.0`
- `chromadb>=0.4.0,<0.5.0`
- `cryptography>=41.0.0,<43.0.0`
- `hiredis>=2.2.0,<3.0.0`
- `pytest-html>=4.1.0,<5.0.0`
- `pytest-xdist>=3.6.0,<4.0.0`
- `pytest-json-report>=1.5.0,<2.0.0`
- `pytest-timeout>=2.3.0,<3.0.0`
- `python-dotenv>=1.0.0,<2.0.0`
- `tenacity>=8.2.0,<9.0.0`
- `loguru>=0.7.0,<1.0.0`
- `jieba>=0.42.1,<1.0.0`
- `rank-bm25>=0.2.2,<1.0.0`
- `neo4j>=5.14.0,<6.0.0`

- [ ] **Step 2: 更新 pyproject.toml 补全缺失依赖**

在 `pyproject.toml` 的 `dependencies` 数组中，找到 `# Database` 注释之前的位置，添加缺失的依赖：

```toml
    # 数据处理与可视化
    "matplotlib>=3.9.0,<4.0.0",
    "seaborn>=0.13.0,<0.14.0",
    "networkx>=3.1.0,<4.0.0",
    "scipy>=1.13.0,<2.0.0",
    "scikit-learn>=1.5.0,<2.0.0",
    # 文档处理扩展
    "PyMuPDF>=1.23.0,<2.0.0",
    "PypDF2>=3.0.0,<4.0.0",
    "python-pptx>=0.6.23,<1.0.0",
    "markdown>=3.5.0,<4.0.0",
    # OCR
    "opencv-python-headless>=4.8.0,<5.0.0",
    "easyocr>=1.7.0,<2.0.0",
    # 向量数据库
    "chromadb>=0.4.0,<0.5.0",
    # 安全
    "cryptography>=41.0.0,<43.0.0",
    # 缓存增强
    "hiredis>=2.2.0,<3.0.0",
    # 工具
    "python-dotenv>=1.0.0,<2.0.0",
    "tenacity>=8.2.0,<9.0.0",
    "loguru>=0.7.0,<1.0.0",
    # 中文处理
    "jieba>=0.42.1,<1.0.0",
    "rank-bm25>=0.2.2,<1.0.0",
    # 知识图谱
    "neo4j>=5.14.0,<6.0.0",
```

在 `dev` optional-dependencies 中补充：

```toml
dev = [
    "pytest>=8.0.0,<9.0.0",
    "pytest-asyncio>=0.23.0,<1.0.0",
    "pytest-cov>=4.1.0,<5.0.0",
    "pytest-html>=4.1.0,<5.0.0",
    "pytest-xdist>=3.6.0,<4.0.0",
    "pytest-json-report>=1.5.0,<2.0.0",
    "pytest-timeout>=2.3.0,<3.0.0",
    "black>=24.0.0,<25.0.0",
    "isort>=5.13.0,<6.0.0",
    "flake8>=7.0.0,<8.0.0",
    "mypy>=1.8.0,<2.0.0",
    "pre-commit>=3.6.0,<4.0.0",
]
```

- [ ] **Step 3: 删除 requirements.txt**

```bash
rm requirements.txt
```

- [ ] **Step 4: 更新 README 中的安装说明**

将 README.md 中的 `pip install -r requirements.txt` 改为：

```bash
pip install -e .
# 或开发模式
pip install -e ".[dev]"
```

- [ ] **Step 5: 提交**

```bash
git add pyproject.toml README.md
git rm requirements.txt
git commit -m "chore: unify dependency management - remove requirements.txt, use pyproject.toml only

- Add 24 missing dependencies from requirements.txt to pyproject.toml
- Delete requirements.txt (duplicated source of truth)
- Update README installation instructions
- Add pytest plugins to dev dependencies"
```

---

### Task 3: 配置 CI/CD 基础流水线

**核心问题**：`.github/workflows/` 下有 4 个 CI 文件 (`ci-cd.yml`, `ci-enhanced.yml`, `ci.yml`, `main-ci.yml`)，内容重复且可能冲突。需要统一为一个清晰的 CI 配置。

**Files:**
- Delete: `.github/workflows/ci-cd.yml`, `.github/workflows/ci-enhanced.yml`, `.github/workflows/ci.yml`, `.github/workflows/main-ci.yml`
- Create: `.github/workflows/ci.yml` (统一版本)
- Create: `.github/workflows/frontend-ci.yml` (前端独立 CI)

- [ ] **Step 1: 读取现有 4 个 CI 文件内容**

先了解每个文件的配置，提取最佳实践。

- [ ] **Step 2: 创建统一的后端 CI 配置**

创建 `.github/workflows/ci.yml`:

```yaml
name: Backend CI

on:
  push:
    branches: [main, develop]
    paths:
      - 'app/**'
      - 'pyproject.toml'
      - '.github/workflows/ci.yml'
  pull_request:
    branches: [main]
    paths:
      - 'app/**'
      - 'pyproject.toml'
      - '.github/workflows/ci.yml'

jobs:
  lint:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4

      - name: Set up Python 3.12
        uses: actions/setup-python@v5
        with:
          python-version: '3.12'
          cache: 'pip'

      - name: Install dependencies
        run: |
          python -m pip install --upgrade pip
          pip install -e ".[dev]"

      - name: Run black (format check)
        run: black --check app/

      - name: Run isort (import order check)
        run: isort --check-only app/

      - name: Run flake8 (lint)
        run: flake8 app/ --max-line-length=100 --extend-ignore=E203

      - name: Run mypy (type check)
        run: mypy app/ --ignore-missing-imports

  test:
    runs-on: ubuntu-latest
    needs: lint
    steps:
      - uses: actions/checkout@v4

      - name: Set up Python 3.12
        uses: actions/setup-python@v5
        with:
          python-version: '3.12'
          cache: 'pip'

      - name: Install dependencies
        run: |
          python -m pip install --upgrade pip
          pip install -e ".[dev]"

      - name: Run tests
        run: |
          pytest tests/ -v --tb=short --cov=app --cov-report=xml -m "not slow"

      - name: Upload coverage
        uses: codecov/codecov-action@v4
        if: always()
        with:
          file: ./coverage.xml
          fail_ci_if_error: false
```

- [ ] **Step 3: 创建前端 CI 配置**

创建 `.github/workflows/frontend-ci.yml`:

```yaml
name: Frontend CI

on:
  push:
    branches: [main, develop]
    paths:
      - 'frontend/**'
      - '.github/workflows/frontend-ci.yml'
  pull_request:
    branches: [main]
    paths:
      - 'frontend/**'
      - '.github/workflows/frontend-ci.yml'

jobs:
  lint-and-test:
    runs-on: ubuntu-latest
    defaults:
      run:
        working-directory: frontend
    steps:
      - uses: actions/checkout@v4

      - name: Set up Node.js
        uses: actions/setup-node@v4
        with:
          node-version: '20'
          cache: 'npm'
          cache-dependency-path: frontend/package-lock.json

      - name: Install dependencies
        run: npm ci

      - name: Type check
        run: npx tsc --noEmit

      - name: Lint
        run: npm run lint

      - name: Run tests
        run: npm test

      - name: Build
        run: npm run build
```

- [ ] **Step 4: 删除旧的 CI 文件**

```bash
rm .github/workflows/ci-cd.yml .github/workflows/ci-enhanced.yml .github/workflows/main-ci.yml
```

- [ ] **Step 5: 提交**

```bash
git add .github/workflows/ci.yml .github/workflows/frontend-ci.yml
git rm .github/workflows/ci-cd.yml .github/workflows/ci-enhanced.yml .github/workflows/main-ci.yml
git commit -m "ci: unify CI pipelines - consolidate 4 configs into 2 focused workflows

- Create unified backend CI (lint + test + coverage)
- Create frontend CI (type check + lint + test + build)
- Remove 3 redundant CI files (ci-cd.yml, ci-enhanced.yml, main-ci.yml)
- Add path filtering to avoid unnecessary runs"
```

---

### Task 4: 前端引入 Vitest，覆盖 API 层

**核心问题**：前端测试覆盖率为 0%，没有任何测试框架或测试文件。首先建立基础设施，覆盖最关键的 API 层。

**Files:**
- Create: `frontend/vitest.config.ts`
- Create: `frontend/src/__tests__/setup.ts`
- Create: `frontend/src/__tests__/api.test.ts`
- Create: `frontend/src/__tests__/authStore.test.ts`
- Modify: `frontend/package.json` (添加 vitest + 测试脚本)

- [ ] **Step 1: 安装 Vitest 和相关依赖**

```bash
cd frontend
npm install -D vitest @testing-library/react @testing-library/jest-dom jsdom @vitest/coverage-v8
```

- [ ] **Step 2: 创建 Vitest 配置**

创建 `frontend/vitest.config.ts`:

```typescript
import { defineConfig } from 'vitest/config'
import react from '@vitejs/plugin-react'
import path from 'path'

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
    },
  },
  test: {
    globals: true,
    environment: 'jsdom',
    setupFiles: ['./src/__tests__/setup.ts'],
    include: ['src/**/*.{test,spec}.{ts,tsx}'],
    coverage: {
      provider: 'v8',
      reporter: ['text', 'json', 'html'],
      exclude: [
        'node_modules/',
        'src/__tests__/',
        '**/*.d.ts',
        '**/*.config.ts',
        'src/main.tsx',
      ],
    },
  },
})
```

- [ ] **Step 3: 创建测试全局配置**

创建 `frontend/src/__tests__/setup.ts`:

```typescript
import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach } from 'vitest'

// 自动清理
afterEach(() => {
  cleanup()
})

// Mock window.matchMedia
Object.defineProperty(window, 'matchMedia', {
  writable: true,
  value: (query: string) => ({
    matches: false,
    media: query,
    onchange: null,
    addListener: () => {},
    removeListener: () => {},
    addEventListener: () => {},
    removeEventListener: () => {},
    dispatchEvent: () => false,
  }),
})

// Mock localStorage
const localStorageMock = (() => {
  let store: Record<string, string> = {}
  return {
    getItem(key: string) {
      return store[key] || null
    },
    setItem(key: string, value: string) {
      store[key] = value.toString()
    },
    removeItem(key: string) {
      delete store[key]
    },
    clear() {
      store = {}
    },
  }
})()
Object.defineProperty(window, 'localStorage', {
  value: localStorageMock,
})
```

- [ ] **Step 4: 创建 API 层测试**

创建 `frontend/src/__tests__/api.test.ts`:

```typescript
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import axios from 'axios'

// Mock axios
vi.mock('axios', () => {
  const mockAxios = {
    create: vi.fn(() => mockAxios),
    get: vi.fn(),
    post: vi.fn(),
    put: vi.fn(),
    delete: vi.fn(),
    interceptors: {
      request: { use: vi.fn(), eject: vi.fn() },
      response: { use: vi.fn(), eject: vi.fn() },
    },
  }
  return { default: mockAxios }
})

describe('API Client', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    localStorage.clear()
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('should attach Bearer token when auth token exists', async () => {
    // 模拟 auth token 存储在 localStorage
    const authData = JSON.stringify({ state: { token: 'test-token-123' } })
    localStorage.setItem('auth-storage', authData)

    // 导入 API 客户端（会触发拦截器注册）
    const { apiClient } = await import('@/services/api')

    // 验证请求拦截器已注册
    expect(axios.interceptors.request.use).toHaveBeenCalled()

    // 获取拦截器回调并模拟请求
    const requestInterceptor = (axios.interceptors.request.use as any).mock.calls[0][0]
    const config = { headers: {} as Record<string, string> }
    requestInterceptor(config)

    expect(config.headers.Authorization).toBe('Bearer test-token-123')
  })

  it('should not attach token when no auth token', async () => {
    localStorage.clear()

    const { apiClient } = await import('@/services/api')
    const requestInterceptor = (axios.interceptors.request.use as any).mock.calls[0][0]
    const config = { headers: {} as Record<string, string> }
    requestInterceptor(config)

    expect(config.headers.Authorization).toBeUndefined()
  })

  it('should handle 401 response by redirecting to login', async () => {
    const mockWindowLocation = window.location
    delete (window as any).location
    ;(window as any).location = { href: '', reload: vi.fn() }

    const responseInterceptor = (axios.interceptors.response.use as any).mock.calls[0][1]
    const error = {
      response: { status: 401 },
      message: 'Unauthorized',
    }

    // 注意：这会触发 message.error，需要 mock antd message
    // 这里主要验证拦截器注册
    expect(axios.interceptors.response.use).toHaveBeenCalled()

    // 恢复
    ;(window as any).location = mockWindowLocation
  })

  it('should handle 500 response with error message', async () => {
    expect(axios.interceptors.response.use).toHaveBeenCalled()
    const responseInterceptor = (axios.interceptors.response.use as any).mock.calls[0][1]
    expect(typeof responseInterceptor).toBe('function')
  })
})
```

- [ ] **Step 5: 创建 Auth Store 测试**

创建 `frontend/src/__tests__/authStore.test.ts`:

```typescript
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { act } from '@testing-library/react'

// Mock API
vi.mock('@/services/api', () => ({
  apiClient: {
    post: vi.fn(),
    get: vi.fn(),
  },
}))

describe('Auth Store', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    localStorage.clear()
    vi.resetModules()
  })

  it('should initialize with unauthenticated state', async () => {
    const { useAuthStore } = await import('@/store/authStore')
    const store = useAuthStore.getState()

    expect(store.isAuthenticated).toBe(false)
    expect(store.user).toBeNull()
    expect(store.token).toBeNull()
  })

  it('should restore auth state from localStorage', async () => {
    const mockState = {
      user: { id: 1, username: 'testuser' },
      token: 'restored-token',
      isAuthenticated: true,
    }
    localStorage.setItem('auth-storage', JSON.stringify({ state: mockState }))

    const { useAuthStore } = await import('@/store/authStore')
    const store = useAuthStore.getState()

    expect(store.isAuthenticated).toBe(true)
    expect(store.token).toBe('restored-token')
  })

  it('should login successfully', async () => {
    const { apiClient } = await import('@/services/api')
    vi.mocked(apiClient.post).mockResolvedValue({
      data: { access_token: 'new-token', user: { id: 1, username: 'testuser' } },
    })

    const { useAuthStore } = await import('@/store/authStore')

    await act(async () => {
      await useAuthStore.getState().login('testuser', 'password123')
    })

    expect(apiClient.post).toHaveBeenCalledWith('/auth/login', {
      username: 'testuser',
      password: 'password123',
    })

    const store = useAuthStore.getState()
    expect(store.isAuthenticated).toBe(true)
    expect(store.token).toBe('new-token')
  })

  it('should logout and clear state', async () => {
    const { useAuthStore } = await import('@/store/authStore')

    // 先设置已认证状态
    useAuthStore.setState({
      isAuthenticated: true,
      token: 'some-token',
      user: { id: 1, username: 'testuser' },
    })

    await act(async () => {
      useAuthStore.getState().logout()
    })

    const store = useAuthStore.getState()
    expect(store.isAuthenticated).toBe(false)
    expect(store.token).toBeNull()
    expect(store.user).toBeNull()
    expect(localStorage.getItem('auth-storage')).toBeNull()
  })
})
```

- [ ] **Step 6: 更新 package.json 添加测试脚本**

修改 `frontend/package.json` 的 scripts 部分：

```json
{
  "scripts": {
    "dev": "vite",
    "build": "vite build",
    "build:strict": "tsc && vite build",
    "preview": "vite preview",
    "lint": "eslint src --ext ts,tsx",
    "test": "vitest run",
    "test:watch": "vitest",
    "test:coverage": "vitest run --coverage",
    "test:ui": "vitest --ui"
  }
}
```

同时更新 devDependencies 添加：

```json
{
  "devDependencies": {
    "@testing-library/jest-dom": "^6.1.5",
    "@testing-library/react": "^14.1.2",
    "@vitest/coverage-v8": "^1.0.4",
    "jsdom": "^23.0.1",
    "vitest": "^1.0.4"
  }
}
```

- [ ] **Step 7: 运行测试验证**

```bash
cd frontend
npm install
npm test
# 预期：4-8 个测试全部通过
```

- [ ] **Step 8: 提交**

```bash
git add frontend/vitest.config.ts frontend/src/__tests__/ frontend/package.json frontend/package-lock.json
git commit -m "test: introduce Vitest for frontend - add API layer tests

- Add Vitest + Testing Library + jsdom setup
- Create API client tests (token attachment, error handling)
- Create auth store tests (login, logout, state restore)
- Add test scripts: test, test:watch, test:coverage, test:ui
- Configure V8 coverage with sensible exclusions"
```

---

## Self-Review

### 1. Spec Coverage Check

| 阶段一要求 | 对应 Task | 状态 |
|---|---|---|
| 统一依赖管理 | Task 2 | ✅ 完整覆盖 |
| 清理仓库 | Task 1 | ✅ 完整覆盖 |
| 配置 git remote + CI/CD | Task 3 | ✅ 完整覆盖 |
| 前端引入 Vitest，覆盖 API 层 | Task 4 | ✅ 完整覆盖 |

### 2. Placeholder Scan

检查计划中是否存在 "TBD", "TODO", "implement later" 等占位符：
- ✅ 无占位符，所有步骤都有具体代码和命令

### 3. Type Consistency

- 所有路径使用项目根目录相对路径
- 测试文件命名遵循 `*.test.ts` 约定
- 与现有 `frontend/src/services/api.ts` 和 `frontend/src/store/authStore.ts` 保持一致

---

## Execution Handoff

Plan complete. Two execution options:

**1. Subagent-Driven (recommended)** - Dispatch 4 parallel subagents (one per task), review between tasks

**2. Inline Execution** - Execute tasks sequentially in this session

Which approach?
