# 审计系统全面诊断升级实施规格说明

## 1. 项目概述

### 1.1 项目背景

本项目为个人知识库及智能审计文书生成系统，当前版本 v4.x，系统已开发但尚未实际应用。通过全面诊断分析，识别出 **152 项问题**（48 项严重、64 项中等、40 项轻微），其中最核心的阻断性问题是**前后端数据完全脱节**。

**诊断来源**：
- 代码审查（25+ 路由/90+ 服务）
- 系统架构分析
- 用户体验评估
- AI/ML 组件分析

### 1.2 升级目标

采用 **"三步走"** 策略，总周期 **12 周**：

| 阶段 | 时间 | 目标 |
|------|------|------|
| 第一步 | 第 1-3 周 | 止血固本 — 修复严重阻断性问题和安全漏洞 |
| 第二步 | 第 4-8 周 | 架构重构 — 统一前后端集成，完善核心功能 |
| 第三步 | 第 9-12 周 | 优化验收 — 性能调优、全面测试、交付验收 |

## 2. 问题分类总览

| 问题类别 | 严重 | 中等 | 轻微 | 合计 | 优先级 |
|---------|------|------|------|------|--------|
| **前后端集成** | 12 | 18 | 8 | 38 | P0 |
| **技术架构** | 8 | 16 | 6 | 30 | P0 |
| **安全风险** | 11 | 10 | 6 | 27 | P0 |
| **AI/ML 功能** | 9 | 8 | 10 | 27 | P1 |
| **前端体验** | 5 | 8 | 6 | 19 | P1 |
| **性能瓶颈** | 3 | 4 | 4 | 11 | P1 |
| **总计** | **48** | **64** | **40** | **152** | — |

## 3. 核心阻断性问题（必须优先修复）

### 3.1 前后端数据完全脱节 🔴 最严重

| ID | 问题 | 位置 | 影响 |
|----|------|------|------|
| FE01 | Dashboard 完全使用模拟数据 | `Dashboard.tsx:41-58` | 核心页面无实际功能 |
| FE02 | Audit 页面使用模拟数据 | `Audit.tsx:73-90` | 审计功能不可用 |
| FE03 | Settings 页面无保存功能 | `Settings.tsx` | 设置无法持久化 |
| FE04 | Documents 预览/下载无实现 | `Documents.tsx:131-139` | 文档操作不可用 |
| FE05 | Forensics 页面混用 fetch/axios | `Forensics.tsx:74-78` | API 调用不一致 |
| FE06 | 前端代理端口与后端不匹配 | `vite.config.ts` vs `.env` | 请求无法到达后端 |

### 3.2 向量维度严重不匹配 🔴 致命

| 配置项 | 值 | 问题 |
|--------|-----|------|
| `VECTOR_DIM` | `384` (MiniLM-L6-v2) | Ollama embedding 返回 4096 维 |
| Ollama embedding | 4096 维 (nomic-embed-text/Qwen3) | 与索引维度完全不匹配 |
| FAISS 索引 | 384 维 | 向量无法正确存储和检索 |

**影响**：知识库的向量检索功能完全失效，所有基于向量的相似性搜索都会失败。

### 3.3 安全配置致命漏洞 🔴 致命

| ID | 风险项 | 位置 | 严重程度 |
|---|--------|------|---------|
| SEC01 | JWT 密钥占位符 | `.env` | 🔴 致命 |
| SEC02 | 加密密钥为空 | `.env` | 🔴 致命 |
| SEC03 | DeepSeek API Key 硬编码 | `llm_service.py` | 🔴 致命 |
| SEC04 | SSL 验证禁用 | `llm_service.py:433` | 🟡 高 |
| SEC05 | Token 黑名单未实现 | `auth/router.py:199` | 🟡 中 |

### 3.4 ML 模型 100% 准确率 🔴 致命

| 模型 | 训练/测试准确率 | 问题 |
|------|-----------|------|
| Logistic Regression | 100% / 100% | 过拟合或数据泄露 |
| Random Forest | 100% / 100% | 过拟合或数据泄露 |
| SVM | 100% / 100% | 过拟合或数据泄露 |

**影响**：这些模型在生产环境中毫无实用价值，无法提供可靠的审计问题预测。

## 4. 升级实施方案

### 4.1 第一步：止血固本（第 1-3 周）

#### 4.1.1 前端数据联通 — 最高优先级

**实施方案**：

```typescript
// 步骤1：统一端口配置
// vite.config.ts
export default defineConfig({
  server: {
    port: 3000,
    proxy: {
      '/api': {
        target: 'http://localhost:4080',
        changeOrigin: true,
      }
    }
  }
})

// 步骤2：Dashboard 接入真实 API
const DashboardPage: React.FC = () => {
  const [stats, setStats] = useState<DashboardStats | null>(null)

  useEffect(() => {
    const fetchData = async () => {
      try {
        const [knowledge, audits, issues] = await Promise.all([
          knowledgeAPI.getStats(),
          auditAPI.getStats(),
          auditAPI.getIssueStats(),
        ])
        setStats({ knowledge, audits, issues })
      } catch (error) {
        message.error('加载数据失败，请刷新页面')
      }
    }
    fetchData()
  }, [])
}
```

**验收标准**：
- [ ] Dashboard 显示真实的知识库数量、项目数量、问题数量
- [ ] Audit 页面显示真实的项目列表
- [ ] 所有 API 调用走统一的 `api.ts`，无 raw `fetch()`

#### 4.1.2 安全密钥管理

**实施方案**：

```python
# app/core/secret_manager.py
import secrets
from pathlib import Path

class SecretManager:
    DANGEROUS_VALUES = [
        'your-super-secret-key-change-in-production',
        'GENERATED_SECURE',
        'WILL_BE_HERE',
    ]

    def validate_and_fix(self) -> List[str]:
        warnings = []
        secret_key = os.getenv("SECRET_KEY", "")
        if not secret_key or secret_key in self.DANGEROUS_VALUES:
            new_key = secrets.token_urlsafe(64)
            self._update_env("SECRET_KEY", new_key)
            warnings.append("[安全] SECRET_KEY 已自动生成")
        return warnings
```

**实施步骤**：
1. 创建 `secret_manager.py`
2. 在 `bootstrap.py` 启动流程中调用验证
3. 扫描并移除硬编码 API Key
4. 恢复 SSL 验证（移除 `verify=False`）

#### 4.1.3 向量维度统一

**实施方案**：

```python
# app/services/vector_service.py
class VectorService:
    VECTOR_DIM = 4096  # 统一使用 Ollama embedding 维度

    async def generate_embedding(self, text: str) -> List[float]:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                f"{self.ollama_url}/api/embeddings",
                json={"model": self.embedding_model, "prompt": text}
            )
            embedding = response.json()["embedding"]
            assert len(embedding) == self.VECTOR_DIM
            return embedding
```

### 4.2 第二步：架构重构（第 4-8 周）

#### 4.2.1 API 统一版本管理

**目标结构**：

```
/api/v1/
├── /auth/*              — 认证
├── /knowledge/*         — 知识库管理
├── /audit/*             — 审计分析
├── /document/*          — 文档与文书
├── /bank-flow/*         — 银行流水分析
├── /assistant/*         — AI 助手
├── /stats/*             — 统计仪表盘
└── /system/*            — 系统管理
```

#### 4.2.2 ML 模型重训练

```python
# 交叉验证评估
from sklearn.model_selection import cross_val_score

model = RandomForestClassifier(
    max_depth=10,
    min_samples_split=5,
    n_estimators=100,
    class_weight='balanced'
)
scores = cross_val_score(model, X_train, y_train, cv=5)
# 预期结果：70-85%，而不是 100%
```

#### 4.2.3 知识库实现统一

将 5 套知识库实现统一为 `UnifiedKnowledgeBase`：
- `SimpleKnowledgeBase`
- `AuditKnowledgeBase`
- `UnifiedKnowledgeBase`
- `VectorDatabase`
- `ChromaVectorStore`

### 4.3 第三步：优化验收（第 9-12 周）

| 优化项 | 当前基线 | 目标 |
|--------|---------|------|
| API 响应时间 | 2-5 秒 | ≤1 秒 |
| 文档解析速度 | 10-30 秒 | ≤5 秒 |
| 并发处理能力 | 串行（1 个/秒） | ≥15 个/秒 |
| 冷启动时间 | 25-30 分钟 | ≤5 分钟 |

## 5. 验收标准

### 5.1 功能验收

| 指标 | 当前基线 | 目标值 |
|------|---------|--------|
| 前后端数据联通率 | ❌ 完全脱节 | 100% |
| 文档上传成功率 | 70% | ≥95% |
| 报告生成成功率 | 65% | ≥90% |
| ML 模型准确率 | ❌ 100%（无效） | 60-90% |
| 知识库检索准确率 | ❌ 维度不匹配 | ≥75% |

### 5.2 性能验收

| 指标 | 当前基线 | 目标值 |
|------|---------|--------|
| API 平均响应时间 | 2-5 秒 | ≤1 秒 |
| 向量检索延迟 | ❌ 维度不匹配 | ≤1 秒 |
| 并发处理能力 | 串行（1个/秒） | ≥15个/秒 |
| 冷启动时间 | 25-30 分钟 | ≤5 分钟 |

### 5.3 安全验收

| 指标 | 当前状态 | 目标值 |
|------|---------|--------|
| OWASP Top 10 漏洞 | 5+ | 0 |
| 硬编码密钥数量 | 4+ 处 | 0 |
| JWT 密钥强度 | 弱（占位符） | 强（≥256位随机） |
| SSL 验证 | 禁用 | 启用 |

## 6. 影响范围

### 6.1 受影响的功能模块

| 模块 | 文件/目录 | 问题数 |
|------|----------|--------|
| 前端页面 | `frontend/src/pages/*` | 12+ |
| API 路由 | `app/api/router.py` | 25+ 路由模块 |
| 向量服务 | `app/services/vector_*` | 维度不匹配 |
| LLM 服务 | `app/services/llm_service.py` | 安全漏洞 |
| 知识库 | `app/knowledge/*` | 5 套实现并存 |
| ML 模型 | `audit_models/*` | 100% 准确率 |

### 6.2 受影响的配置文件

| 文件 | 问题 |
|------|------|
| `.env` | JWT 密钥占位符、加密密钥为空 |
| `vite.config.ts` | 代理端口配置错误 |
| `requirements.txt` | 依赖版本可能需要更新 |

## 7. 根因分析

| 问题 ID | 根因分类 | 根因描述 |
|---------|---------|---------|
| FE01-FE12 | 开发模式 | 前后端并行开发但未及时联调 |
| SEC01-SEC11 | 部署流程 | 生产配置使用占位符，密钥管理缺失 |
| AR01 | 技术选型 | 向量维度技术选型错误 |
| AI01 | 数据工程 | 训练数据泄露或严重过拟合 |
| PER02-PER03 | 架构设计 | 早期未采用异步架构 |

## 8. 升级后的架构愿景

```
┌─────────────────────────────────────────────────────────────┐
│                      前端 (React 18)                        │
│  Dashboard · Audit · Knowledge · AI Assistant · Documents  │
└─────────────────────────┬───────────────────────────────────┘
                          │ /api/v1/* (统一版本)
                          ▼
┌─────────────────────────────────────────────────────────────┐
│                    API Gateway (FastAPI)                     │
│  Auth · Stats · Knowledge · Audit · Document · BankFlow    │
└─────────────────────────┬───────────────────────────────────┘
                          │
     ┌────────────────────┼────────────────────┐
     ▼                    ▼                    ▼
┌─────────┐        ┌─────────────┐        ┌─────────┐
│ PostgreSQL│       │  ChromaDB   │        │  Redis  │
│  (主数据) │       │  (向量检索)  │        │  (缓存)  │
└─────────┘        └─────────────┘        └─────────┘
     │                    │                    │
     └────────────────────┼────────────────────┘
                          ▼
┌─────────────────────────────────────────────────────────────┐
│                   AI 服务层 (Ollama)                          │
│  Qwen3 8B (LLM) · nomic-embed-text (Embedding)            │
│  CrossEncoder (Rerank) · BERT (Issue Detection)           │
└─────────────────────────────────────────────────────────────┘
```
