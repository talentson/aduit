# 智能审计文书生成项目 - 快速实施指南

## 一、立即行动项(第1周)

### 1.1 启动优化(立即实施)

#### 步骤1: 优化启动脚本

```python
# app/smart_launcher.py (新建)
import os
import sys
import subprocess
import time
from pathlib import Path
from typing import Dict, List, Tuple

class SmartLauncher:
    """智能启动器 - 优化后的启动流程"""

    def __init__(self):
        self.checklist = [
            ("Python版本", self._check_python),
            ("环境配置", self._check_env),
            ("依赖包", self._check_deps),
            ("数据库", self._check_database),
            ("AI服务", self._check_ai_service),
        ]
        self.results = {}

    def run(self):
        """执行启动检查"""
        print("=" * 60)
        print("审计系统智能启动器 v4.1")
        print("=" * 60)

        # 1. 执行检查
        for name, check_func in self.checklist:
            result = check_func()
            self.results[name] = result
            status = "✓" if result.success else "⚠"
            print(f"  {status} {name}: {result.message}")

        # 2. 显示诊断报告
        self._show_diagnosis()

        # 3. 尝试自动修复
        if self._can_auto_fix():
            print("\n尝试自动修复...")
            self._auto_fix()

        # 4. 启动服务
        print("\n启动服务...")
        self._start_service()

    def _check_python(self) -> Tuple[bool, str]:
        """检查Python版本"""
        version = sys.version_info
        if version.major == 3 and version.minor >= 12:
            return (True, f"Python {version.major}.{version.minor}.{version.micro}")
        else:
            return (False, f"需要Python 3.12+,当前 {version.major}.{version.minor}")

    def _check_env(self) -> Tuple[bool, str]:
        """检查环境配置"""
        env_file = Path(".env")
        if not env_file.exists():
            # 自动创建
            from shutil import copy
            copy(".env.example", ".env")
            return (True, "已自动创建.env文件")
        return (True, ".env文件存在")

    def _check_deps(self) -> Tuple[bool, str]:
        """检查依赖包"""
        try:
            import fastapi
            import uvicorn
            return (True, "核心依赖已安装")
        except ImportError:
            print("  正在安装依赖包...")
            subprocess.run([sys.executable, "-m", "pip", "install", "-r", "requirements.txt"])
            return (True, "依赖包安装完成")

    def _check_database(self) -> Tuple[bool, str]:
        """检查数据库"""
        db_file = Path("audit_system.db")
        if not db_file.exists() or db_file.stat().st_size < 1000:
            print("  正在初始化数据库...")
            subprocess.run([sys.executable, "init_database.py"])
            return (True, "数据库初始化完成")
        return (True, "数据库已就绪")

    def _check_ai_service(self) -> Tuple[bool, str]:
        """检查AI服务 - 支持降级"""
        import requests

        # 1. 尝试本地Ollama
        try:
            response = requests.get("http://localhost:11434/api/tags", timeout=2)
            if response.status_code == 200:
                return (True, "本地Ollama服务可用")
        except:
            pass

        # 2. 尝试云端API
        if os.getenv("OPENAI_API_KEY") or os.getenv("DEEPSEEK_API_KEY"):
            return (True, "使用云端API服务")

        # 3. 降级模式
        return (False, "无AI服务,将使用规则引擎(功能受限)")

    def _start_service(self):
        """启动服务"""
        port = self._find_available_port()
        print(f"\n服务地址: http://127.0.0.1:{port}")
        print(f"API文档:  http://127.0.0.1:{port}/docs")

        # 启动
        subprocess.run([sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port)])

    def _find_available_port(self) -> int:
        """查找可用端口"""
        import socket
        for port in range(8080, 8180):
            try:
                with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                    s.bind(("127.0.0.1", port))
                return port
            except:
                continue
        return 8080

if __name__ == "__main__":
    launcher = SmartLauncher()
    launcher.run()
```

#### 步骤2: 强化安全配置

```python
# app/core/security_validator.py (新建)
import os
import secrets
from pathlib import Path

def validate_security_config():
    """验证安全配置"""

    issues = []

    # 1. 检查默认密钥
    secret_key = os.getenv("SECRET_KEY", "")
    if secret_key == "your-super-secret-key-change-in-production":
        issues.append("SECURITY_RISK: 使用了默认SECRET_KEY")

    # 2. 检查DEBUG模式
    debug_mode = os.getenv("DEBUG_MODE", "false").lower() == "true"
    if debug_mode and os.getenv("ENVIRONMENT") == "production":
        issues.append("SECURITY_RISK: 生产环境开启了DEBUG_MODE")

    # 3. 检查CORS配置
    cors_origins = os.getenv("CORS_ORIGINS", "")
    if "*" in cors_origins and not debug_mode:
        issues.append("SECURITY_RISK: CORS配置了通配符")

    # 4. 生成安全报告
    if issues:
        print("⚠ 安全配置问题:")
        for issue in issues:
            print(f"  - {issue}")
        return False
    else:
        print("✓ 安全配置验证通过")
        return True

def generate_secure_keys():
    """生成安全密钥"""

    print("生成安全密钥...")

    # 生成SECRET_KEY
    secret_key = secrets.token_urlsafe(32)
    print(f"SECRET_KEY={secret_key}")

    # 生成FERNET_KEY
    from cryptography.fernet import Fernet
    fernet_key = Fernet.generate_key().decode()
    print(f"FERNET_KEY={fernet_key}")

    # 生成AES_ENCRYPTION_KEY
    import base64
    aes_key = base64.b64encode(os.urandom(32)).decode()
    print(f"AES_ENCRYPTION_KEY={aes_key}")

    print("\n请将以上密钥添加到.env文件中")

if __name__ == "__main__":
    # 第一次运行时生成密钥
    generate_secure_keys()
    print("\n" + "="*60)
    validate_security_config()
```

#### 步骤3: 添加进度反馈

```javascript
// app/static/js/progress-feedback.js (新建)

class ProgressFeedback {
    /** 进度反馈组件 */

    constructor() {
        this.progressBars = {};
    }

    createProgress(elementId, options = {}) {
        const {
            total = 100,
            current = 0,
            showPercentage = true,
            showETA = true,
        } = options;

        const container = document.getElementById(elementId);
        if (!container) return;

        container.innerHTML = `
            <div class="progress-container">
                <div class="progress-bar">
                    <div class="progress-fill" style="width: ${current}%"></div>
                </div>
                <div class="progress-info">
                    ${showPercentage ? `<span class="progress-percentage">${current}%</span>` : ''}
                    ${showETA ? `<span class="progress-eta">预计剩余时间: 计算中...</span>` : ''}
                </div>
            </div>
        `;

        this.progressBars[elementId] = {
            total,
            current,
            startTime: Date.now(),
        };

        return this;
    }

    updateProgress(elementId, current) {
        const bar = this.progressBars[elementId];
        if (!bar) return;

        bar.current = current;
        const percentage = Math.min((current / bar.total) * 100, 100);

        const fill = document.querySelector(`#${elementId} .progress-fill`);
        const percentageEl = document.querySelector(`#${elementId} .progress-percentage`);
        const etaEl = document.querySelector(`#${elementId} .progress-eta`);

        if (fill) fill.style.width = `${percentage}%`;
        if (percentageEl) percentageEl.textContent = `${Math.round(percentage)}%`;

        // 计算预计剩余时间
        if (bar.current > 0) {
            const elapsed = (Date.now() - bar.startTime) / 1000; // 秒
            const rate = bar.current / elapsed; // 每秒处理量
            const remaining = (bar.total - bar.current) / rate;
            const eta = this.formatTime(remaining);

            if (etaEl) etaEl.textContent = `预计剩余: ${eta}`;
        }
    }

    formatTime(seconds) {
        if (seconds < 60) return `${Math.round(seconds)}秒`;
        if (seconds < 3600) return `${Math.round(seconds / 60)}分钟`;
        return `${Math.round(seconds / 3600)}小时`;
    }
}

// 使用示例
const progress = new ProgressFeedback();

// 文档上传进度
progress.createProgress('upload-progress', { total: file.size });

// 模拟上传进度
let uploaded = 0;
const uploadInterval = setInterval(() => {
    uploaded += chunkSize;
    progress.updateProgress('upload-progress', uploaded);

    if (uploaded >= file.size) {
        clearInterval(uploadInterval);
        console.log('上传完成');
    }
}, 100);
```

### 1.2 性能优化(第1-2周)

#### 优化1: 异步化文档解析

```python
# app/services/async_document_parser.py (新建)
import asyncio
from typing import List, Optional
from pathlib import Path

class AsyncDocumentParser:
    """异步文档解析器"""

    async def parse_document_async(self, file_path: Path) -> dict:
        """异步解析单个文档"""

        # 使用asyncio.to_thread执行阻塞操作
        result = await asyncio.to_thread(
            self._parse_blocking,
            file_path
        )

        return result

    async def parse_batch_async(self, file_paths: List[Path]) -> List[dict]:
        """异步批量解析文档"""

        tasks = [
            self.parse_document_async(fp)
            for fp in file_paths
        ]

        results = await asyncio.gather(*tasks, return_exceptions=True)

        return [r for r in results if not isinstance(r, Exception)]

    def _parse_blocking(self, file_path: Path) -> dict:
        """阻塞式解析(在线程池中执行)"""
        # 原有的同步解析逻辑
        # ...
        pass

# 使用示例
parser = AsyncDocumentParser()

async def main():
    files = [Path("doc1.pdf"), Path("doc2.docx"), Path("doc3.xlsx")]
    results = await parser.parse_batch_async(files)
    print(f"解析完成,共{len(results)}个文档")

asyncio.run(main())
```

#### 优化2: 缓存热门向量

```python
# app/services/vector_cache.py (新建)
from typing import Dict, List
from functools import lru_cache
from datetime import datetime, timedelta

class VectorCache:
    """向量缓存管理器"""

    def __init__(self, ttl_seconds=3600):
        self.cache: Dict[str, dict] = {}
        self.ttl = ttl_seconds

    def get(self, key: str) -> Optional[List[float]]:
        """获取缓存向量"""
        if key in self.cache:
            entry = self.cache[key]
            if datetime.now() - entry['timestamp'] < timedelta(seconds=self.ttl):
                return entry['vector']
            else:
                del self.cache[key]
        return None

    def set(self, key: str, vector: List[float]):
        """设置缓存向量"""
        self.cache[key] = {
            'vector': vector,
            'timestamp': datetime.now()
        }

    @lru_cache(maxsize=1000)
    def get_popular_vector(self, doc_id: str) -> List[float]:
        """获取热门文档向量(带LRU缓存)"""
        # 实际从向量数据库加载
        pass

# 使用示例
vector_cache = VectorCache(ttl_seconds=3600)

# 先查缓存
cached_vector = vector_cache.get(doc_id)
if cached_vector:
    return cached_vector

# 缓存未命中,从数据库加载
vector = load_from_vector_db(doc_id)
vector_cache.set(doc_id, vector)
return vector
```

### 1.3 前端优化(第2周)

#### 优化1: 添加加载状态

```html
<!-- app/templates/index.html 修改 -->
<div id="app">
    <!-- 加载状态 -->
    <div id="loading-overlay" class="loading-overlay" style="display: none;">
        <div class="loading-spinner"></div>
        <div class="loading-text">处理中,请稍候...</div>
        <div class="loading-progress">
            <div class="loading-progress-bar">
                <div class="loading-progress-fill" id="progress-fill"></div>
            </div>
            <div class="loading-progress-text" id="progress-text">0%</div>
        </div>
    </div>

    <!-- 主内容 -->
    <main>
        <!-- ... -->
    </main>
</div>

<style>
.loading-overlay {
    position: fixed;
    top: 0;
    left: 0;
    right: 0;
    bottom: 0;
    background: rgba(0, 0, 0, 0.7);
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    z-index: 9999;
    color: white;
}

.loading-spinner {
    width: 50px;
    height: 50px;
    border: 4px solid rgba(255, 255, 255, 0.3);
    border-top-color: white;
    border-radius: 50%;
    animation: spin 1s linear infinite;
}

@keyframes spin {
    to { transform: rotate(360deg); }
}

.loading-text {
    margin-top: 20px;
    font-size: 18px;
}

.loading-progress {
    margin-top: 20px;
    width: 300px;
}

.loading-progress-bar {
    height: 8px;
    background: rgba(255, 255, 255, 0.2);
    border-radius: 4px;
    overflow: hidden;
}

.loading-progress-fill {
    height: 100%;
    background: #4CAF50;
    transition: width 0.3s ease;
}

.loading-progress-text {
    margin-top: 8px;
    text-align: center;
}
</style>

<script>
function showLoading(text = "处理中...") {
    document.querySelector('.loading-text').textContent = text;
    document.getElementById('loading-overlay').style.display = 'flex';
    document.getElementById('progress-fill').style.width = '0%';
    document.getElementById('progress-text').textContent = '0%';
}

function hideLoading() {
    document.getElementById('loading-overlay').style.display = 'none';
}

function updateProgress(percent) {
    document.getElementById('progress-fill').style.width = percent + '%';
    document.getElementById('progress-text').textContent = Math.round(percent) + '%';
}

// 使用示例
async function uploadDocuments(files) {
    showLoading('正在上传文档...');

    try {
        for (let i = 0; i < files.length; i++) {
            await uploadFile(files[i]);
            const percent = ((i + 1) / files.length) * 100;
            updateProgress(percent);
        }

        showLoading('正在分析文档...');
        // ... 分析逻辑

        hideLoading();
    } catch (error) {
        hideLoading();
        alert('上传失败: ' + error.message);
    }
}
</script>
```

#### 优化2: 改进错误提示

```javascript
// app/static/js/error-handler.js (新建)

class ErrorHandler {
    /** 错误处理器 */

    constructor() {
        this.errorMessages = {
            'FILE_TOO_LARGE': {
                title: '文件过大',
                message: '上传的文件超过了10MB限制,请压缩后重试',
                solution: '尝试使用PDF压缩工具或分多个文件上传'
            },
            'INVALID_FORMAT': {
                title: '格式不支持',
                message: '不支持的文件格式,仅支持PDF、DOCX、XLSX',
                solution: '请转换为支持的格式后再上传'
            },
            'AI_SERVICE_UNAVAILABLE': {
                title: 'AI服务不可用',
                message: 'AI分析服务暂时不可用,您可以稍后重试',
                solution: '系统将使用规则引擎进行基础分析'
            },
            'NETWORK_ERROR': {
                title: '网络错误',
                message: '网络连接失败,请检查网络设置',
                solution: '检查网络连接或联系技术支持'
            }
        };
    }

    showError(error) {
        const errorInfo = this.getErrorInfo(error);

        // 创建错误弹窗
        const modal = document.createElement('div');
        modal.className = 'error-modal';
        modal.innerHTML = `
            <div class="error-modal-content">
                <div class="error-header">
                    <h3>${errorInfo.title}</h3>
                    <button class="error-close">&times;</button>
                </div>
                <div class="error-body">
                    <p class="error-message">${errorInfo.message}</p>
                    ${errorInfo.solution ? `<p class="error-solution"><strong>解决方案:</strong> ${errorInfo.solution}</p>` : ''}
                </div>
                <div class="error-footer">
                    <button class="error-btn error-btn-primary">确定</button>
                    <button class="error-btn error-btn-secondary">联系支持</button>
                </div>
            </div>
        `;

        document.body.appendChild(modal);

        // 绑定事件
        modal.querySelector('.error-close').onclick = () => modal.remove();
        modal.querySelector('.error-btn-primary').onclick = () => modal.remove();
        modal.querySelector('.error-btn-secondary').onclick = () => {
            window.open('mailto:support@example.com');
            modal.remove();
        };
    }

    getErrorInfo(error) {
        const errorCode = error.code || 'UNKNOWN_ERROR';

        return this.errorMessages[errorCode] || {
            title: '发生错误',
            message: error.message || '未知错误',
            solution: '请刷新页面重试或联系技术支持'
        };
    }
}

// 全局使用
const errorHandler = new ErrorHandler();

// 在fetch错误时
fetch('/api/document/upload', options)
    .then(response => response.json())
    .catch(error => errorHandler.showError(error));
```

## 二、中期优化项(第3-4周)

### 2.1 数据库优化

```sql
-- 添加查询索引
CREATE INDEX idx_documents_created_at ON documents(created_at);
CREATE INDEX idx_issues_severity ON issues(severity);
CREATE INDEX idx_issues_category ON issues(category);
CREATE INDEX idx_audit_sessions_user_id ON audit_sessions(user_id);
CREATE INDEX idx_audit_sessions_status ON audit_sessions(status);

-- 优化查询语句
-- 原始查询(N+1问题)
SELECT * FROM issues WHERE document_id = 1;
SELECT * FROM issues WHERE document_id = 2;
SELECT * FROM issues WHERE document_id = 3;

-- 优化后(IN查询)
SELECT * FROM issues WHERE document_id IN (1, 2, 3);
```

### 2.2 API响应优化

```python
# app/api/optimized_responses.py (新建)
from fastapi import Response
from fastapi.responses import JSONResponse
import json

class OptimizedJSONResponse(JSONResponse):
    """优化的JSON响应"""

    def render(self, content) -> bytes:
        # 使用orjson加速序列化
        try:
            import orjson
            return orjson.dumps(content)
        except ImportError:
            return json.dumps(content).encode('utf-8')

# 使用示例
@app.get("/api/documents")
async def get_documents():
    documents = await get_all_documents()
    return OptimizedJSONResponse({
        "success": True,
        "data": documents
    })
```

## 三、验收检查清单

### 3.1 启动验收

- [ ] 冷启动时间 ≤5分钟
- [ ] 启动流程无需人工干预
- [ ] 生成启动诊断报告
- [ ] 所有组件自动初始化
- [ ] 错误自动修复功能正常

### 3.2 功能验收

- [ ] 文档上传成功率 ≥95%
- [ ] 问题识别准确率 ≥80%
- [ ] 报告生成成功率 ≥90%
- [ ] 知识库检索准确率 ≥75%

### 3.3 性能验收

- [ ] 单文档解析时间 ≤5秒(小文档)
- [ ] 报告生成时间 ≤20秒
- [ ] 20并发成功率 ≥95%
- [ ] API响应时间 ≤1秒

### 3.4 安全验收

- [ ] 无默认密钥
- [ ] 通过OWASP Top 10检查
- [ ] 输入验证完整
- [ ] 文件上传安全

### 3.5 体验验收

- [ ] 新手完成率 ≥90%
- [ ] 任务完成时间 ≤5分钟
- [ ] 用户满意度 ≥4/5分
- [ ] 错误提示清晰

## 四、快速部署脚本

```bash
#!/bin/bash
# quick_deploy.sh - 快速部署脚本

echo "=========================================="
echo "智能审计系统 - 快速部署"
echo "=========================================="

# 1. 检查Python版本
python_version=$(python3 --version 2>&1 | awk '{print $2}')
echo "✓ Python版本: $python_version"

# 2. 创建虚拟环境
if [ ! -d "venv" ]; then
    echo "创建虚拟环境..."
    python3 -m venv venv
fi

# 3. 激活虚拟环境
source venv/bin/activate

# 4. 安装依赖
echo "安装依赖包..."
pip install -r requirements.txt -q

# 5. 初始化数据库
echo "初始化数据库..."
python init_database.py

# 6. 生成安全密钥
echo "生成安全密钥..."
python app/core/security_validator.py

# 7. 启动服务
echo "启动服务..."
python app/smart_launcher.py
```

## 五、监控与日志

```python
# app/core/monitoring.py (新建)
import time
from functools import wraps
from loguru import logger

def monitor_performance(func):
    """性能监控装饰器"""

    @wraps(func)
    async def async_wrapper(*args, **kwargs):
        start_time = time.time()

        try:
            result = await func(*args, **kwargs)
            elapsed = time.time() - start_time

            logger.info(f"{func.__name__} 执行成功,耗时: {elapsed:.2f}秒")
            return result

        except Exception as e:
            elapsed = time.time() - start_time
            logger.error(f"{func.__name__} 执行失败,耗时: {elapsed:.2f}秒,错误: {e}")
            raise

    return async_wrapper

# 使用示例
@monitor_performance
async def analyze_document(document_id: str):
    # 分析逻辑
    pass
```

## 六、FAQ快速参考

### Q1: 启动失败怎么办?
**A:** 运行 `python app/smart_launcher.py`,会自动诊断和修复问题。

### Q2: Ollama未启动能否使用?
**A:** 可以,系统会自动降级到规则引擎或云端API。

### Q3: 文档解析太慢?
**A:** 检查是否启用了异步优化,确认没有占用大量CPU。

### Q4: 如何提升识别准确率?
**A:** 定期更新知识库,添加更多标注数据进行训练。

### Q5: 生产环境部署注意事项?
**A:** 必须修改默认密钥,关闭DEBUG模式,使用HTTPS。

---

**文档版本:** v1.0
**最后更新:** 2026-03-18
