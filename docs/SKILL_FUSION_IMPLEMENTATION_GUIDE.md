# 技能融合系统实施指南

> **文档版本**: 1.0.0  
> **创建日期**: 2026-03-11  
> **适用项目**: audit_system (审计AI辅助系统)

---

## 📋 目录

1. [快速开始](#快速开始)
2. [系统架构概览](#系统架构概览)
3. [核心组件说明](#核心组件说明)
4. [技能开发指南](#技能开发指南)
5. [系统集成](#系统集成)
6. [测试验证](#测试验证)
7. [部署运维](#部署运维)
8. [故障排查](#故障排查)

---

## 快速开始

### 1. 环境准备

```bash
# 创建虚拟环境
python -m venv venv
source venv/bin/activate  # Linux/Mac
# 或
venv\Scripts\activate  # Windows

# 安装依赖
pip install -r requirements.txt
```

### 2. 依赖安装

```bash
# 核心依赖
pip install pytorch>=2.0.0
pip install transformers>=4.30.0
pip install peft>=0.5.0
pip install redis>=5.0.0
pip install asyncio>=3.4.3

# 可选依赖（用于特定技能）
pip install neo4j>=5.0.0  # 知识图谱
pip install mlflow>=2.0.0   # 模型管理
pip install opencv-python   # 多模态处理
```

### 3. 配置文件

创建 `config/skills/config.yaml`:

```yaml
# 技能融合系统配置
skill_manager:
  max_workers: 10
  timeout_default: 300
  
orchestrator:
  stop_on_error: true
  max_parallel_tasks: 5
  
message_bus:
  backend: memory  # 或 redis
  redis_url: redis://localhost:6379/0
  
skills:
  domain_adaptation:
    enabled: true
    lora_config:
      r: 8
      lora_alpha: 32
      lora_dropout: 0.05
      
  continual_learning:
    enabled: true
    ewc_importance: 1000
    replay_buffer_size: 10000
```

### 4. 基础使用示例

```python
from app.skills.manager import SkillManager
from app.skills.orchestrator import SkillOrchestrator, ExecutionType
import asyncio

async def main():
    # 1. 初始化系统
    skill_manager = SkillManager()
    orchestrator = SkillOrchestrator(skill_manager)
    
    # 2. 注册技能
    from app.skills.p0.domain_adaptation import DomainAdaptationSkill
    skill = DomainAdaptationSkill({
        "skill_id": "DA-001",
        "name": "迁移学习与领域自适应",
        "version": "1.0.0"
    })
    skill_manager.register_skill(skill)
    
    # 3. 创建流水线
    steps = [{
        "skill_id": "DA-001",
        "input_mapping": {},
        "timeout": 3600
    }]
    
    orchestrator.create_pipeline(
        "audit_learning_pipeline",
        steps,
        ExecutionType.SEQUENTIAL
    )
    
    # 4. 执行流水线
    result = await orchestrator.execute_pipeline(
        "audit_learning_pipeline",
        {
            "base_model": "hfl/chinese-roberta-wwm-ext-large",
            "audit_data": [
                {"text": "审计发现...", "label": 1}
            ]
        }
    )
    
    print(f"执行结果: {result}")

if __name__ == "__main__":
    asyncio.run(main())
```

---

## 系统架构概览

### 架构图

```
┌─────────────────────────────────────────────────────────────┐
│                     应用层 Application                      │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐     │
│  │  API 接口     │  │  Web UI      │  │  CLI 工具    │     │
│  └──────────────┘  └──────────────┘  └──────────────┘     │
└─────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────┐
│                技能管理层 Skill Management                  │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐     │
│  │ 技能注册表     │  │ 技能调度器    │  │ 技能编排器    │     │
│  └──────────────┘  └──────────────┘  └──────────────┘     │
└─────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────┐
│                  核心技能层 Core Skills                     │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐       │
│  │  P0 核心技能  │  │  P1 增强技能  │  │  P2 扩展技能  │       │
│  └─────────────┘  └─────────────┘  └─────────────┘       │
└─────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────┐
│               基础设施层 Infrastructure                      │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐     │
│  │  消息队列     │  │  向量数据库    │  │  监控告警     │     │
│  └──────────────┘  └──────────────┘  └──────────────┘     │
└─────────────────────────────────────────────────────────────┘
```

### 核心组件

| 组件 | 文件路径 | 职责 |
|------|---------|------|
| 技能基类 | `app/skills/base.py` | 定义技能抽象类和接口 |
| 技能管理器 | `app/skills/manager.py` | 管理技能注册、执行 |
| 技能编排器 | `app/skills/orchestrator.py` | 管理技能执行流程 |
| 消息总线 | `app/skills/message_bus.py` | 实现技能间通信 |
| P0技能 | `app/skills/p0/` | 核心技能实现 |
| 测试用例 | `tests/skills/` | 单元测试和集成测试 |

---

## 核心组件说明

### 1. 技能基类 (BaseSkill)

所有技能必须继承自 `BaseSkill` 并实现以下方法：

```python
from app.skills.base import BaseSkill, SkillInput, SkillOutput

class MySkill(BaseSkill):
    """自定义技能"""
    
    @property
    def skill_metadata(self) -> Dict[str, Any]:
        """返回技能元数据"""
        return {
            "skill_id": "MY-001",
            "name": "我的技能",
            "category": "Custom",
            "priority": "P0",
            "version": "1.0.0",
            "description": "技能描述",
            "dependencies": [],
            "input_schema": {...},
            "output_schema": {...}
        }
    
    def execute(self, input_data: Dict, context: Optional[Dict] = None) -> Dict:
        """执行技能核心逻辑"""
        # 实现业务逻辑
        return {
            "success": True,
            "result": {...},
            "metrics": {...}
        }
    
    def validate_input(self, input_data: Dict) -> bool:
        """验证输入数据"""
        # 验证逻辑
        return True
```

### 2. 技能管理器 (SkillManager)

```python
from app.skills.manager import SkillManager

# 创建管理器
skill_manager = SkillManager(max_workers=10)

# 注册技能
skill_manager.register_skill(my_skill)

# 执行技能
result = await skill_manager.execute_skill(
    "MY-001",
    {"input_data": "value"},
    timeout=60
)

# 批量执行
results = await skill_manager.execute_skills_batch([
    {"skill_id": "MY-001", "input_data": {...}},
    {"skill_id": "MY-002", "input_data": {...}}
])

# 获取指标
metrics = skill_manager.get_global_metrics()
```

### 3. 技能编排器 (SkillOrchestrator)

```python
from app.skills.orchestrator import SkillOrchestrator, ExecutionType

orchestrator = SkillOrchestrator(skill_manager)

# 创建流水线
steps = [
    {
        "skill_id": "DA-001",
        "input_mapping": {"data": "input"},
        "output_mapping": {"result": "output"}
    },
    {
        "skill_id": "CL-001",
        "input_mapping": {"model_state": "output"},
        "condition": "data.get('execute', False)"
    }
]

orchestrator.create_pipeline(
    "my_pipeline",
    steps,
    ExecutionType.PIPELINE
)

# 执行流水线
result = await orchestrator.execute_pipeline(
    "my_pipeline",
    {"input": "initial_data"}
)
```

---

## 技能开发指南

### 开发新技能

1. **创建技能文件**

```bash
# 在 app/skills/p0/ 创建新技能文件
touch app/skills/p0/my_new_skill.py
```

2. **实现技能类**

```python
from app.skills.base import BaseSkill, SkillStatus
from typing import Dict, Any, Optional
import logging

logger = logging.getLogger(__name__)

class MyNewSkill(BaseSkill):
    """新技能"""
    
    def __init__(self, config: Dict[str, Any]):
        super().__init__(config)
        # 初始化配置
        self.my_param = config.get("my_param", "default")
    
    @property
    def skill_metadata(self) -> Dict[str, Any]:
        return {
            "skill_id": "MY-001",
            "name": "我的新技能",
            "category": "Custom",
            "priority": "P1",
            "version": "1.0.0",
            "description": "技能描述",
            "dependencies": [
                "pytorch>=2.0.0"
            ],
            "input_schema": {
                "type": "object",
                "required": ["required_field"],
                "properties": {
                    "required_field": {"type": "string"}
                }
            },
            "output_schema": {
                "type": "object",
                "properties": {
                    "result": {"type": "string"}
                }
            }
        }
    
    def execute(self, input_data: Dict, context: Optional[Dict] = None) -> Dict:
        """执行技能"""
        import time
        start_time = time.time()
        
        try:
            logger.info(f"执行技能: {self.skill_id}")
            
            # 1. 验证输入（已经在 validate_input 中验证）
            
            # 2. 处理数据
            result = self._process_data(input_data)
            
            # 3. 计算指标
            execution_time = time.time() - start_time
            
            return {
                "success": True,
                "result": result,
                "metrics": {
                    "execution_time": execution_time,
                    "processed_items": len(input_data.get("items", []))
                }
            }
            
        except Exception as e:
            logger.error(f"技能执行失败: {e}")
            raise
    
    def validate_input(self, input_data: Dict) -> bool:
        """验证输入"""
        required = ["required_field"]
        
        for field in required:
            if field not in input_data:
                raise ValueError(f"缺少必需字段: {field}")
        
        return True
    
    def _process_data(self, input_data: Dict) -> Dict:
        """处理数据"""
        # 实现数据处理逻辑
        return {
            "output": f"Processed: {input_data['required_field']}"
        }
```

3. **注册技能**

```python
from app.skills.manager import SkillManager
from app.skills.p0.my_new_skill import MyNewSkill

skill_manager = SkillManager()
skill = MyNewSkill({
    "skill_id": "MY-001",
    "name": "我的新技能",
    "version": "1.0.0",
    "my_param": "value"
})

skill_manager.register_skill(skill)
```

### 测试技能

```python
import pytest
from app.skills.p0.my_new_skill import MyNewSkill

def test_skill_execution():
    """测试技能执行"""
    skill = MyNewSkill({
        "skill_id": "MY-001",
        "name": "Test Skill",
        "version": "1.0.0"
    })
    
    # 测试输入验证
    assert skill.validate_input({"required_field": "value"}) == True
    
    # 测试执行
    result = skill.execute({"required_field": "test"})
    
    assert result["success"] == True
    assert "result" in result

def test_skill_invalid_input():
    """测试无效输入"""
    skill = MyNewSkill({...})
    
    with pytest.raises(ValueError):
        skill.validate_input({})
```

---

## 系统集成

### 1. 集成到 FastAPI 应用

```python
# app/api/skills.py
from fastapi import APIRouter, Depends
from app.skills.manager import SkillManager
from app.skills.orchestrator import SkillOrchestrator

router = APIRouter(prefix="/api/skills", tags=["skills"])

# 全局实例
skill_manager = SkillManager()
orchestrator = SkillOrchestrator(skill_manager)

@router.get("/list")
async def list_skills():
    """列出所有技能"""
    skills = skill_manager.list_skills()
    return {"skills": skills}

@router.post("/execute/{skill_id}")
async def execute_skill(skill_id: str, input_data: dict):
    """执行技能"""
    result = await skill_manager.execute_skill(skill_id, input_data)
    return result

@router.post("/pipeline/create")
async def create_pipeline(pipeline_id: str, steps: list, execution_type: str):
    """创建流水线"""
    from app.skills.base import ExecutionType
    success = orchestrator.create_pipeline(
        pipeline_id,
        steps,
        ExecutionType(execution_type)
    )
    return {"success": success}

@router.post("/pipeline/execute/{pipeline_id}")
async def execute_pipeline(pipeline_id: str, input_data: dict):
    """执行流水线"""
    result = await orchestrator.execute_pipeline(pipeline_id, input_data)
    return result

@router.get("/metrics")
async def get_metrics():
    """获取全局指标"""
    metrics = skill_manager.get_global_metrics()
    return metrics
```

### 2. 注册技能到主应用

```python
# app/main.py
from fastapi import FastAPI
from app.api.skills import router as skills_router

app = FastAPI()

# 注册路由
app.include_router(skills_router)

# 启动时注册技能
@app.on_event("startup")
async def startup_event():
    from app.skills.p0.domain_adaptation import DomainAdaptationSkill
    from app.skills.p0.continual_learning import ContinualLearningSkill
    
    # 注册P0技能
    skill_manager.register_skill(DomainAdaptationSkill({
        "skill_id": "DA-001",
        "name": "迁移学习与领域自适应",
        "version": "1.0.0"
    }))
    
    skill_manager.register_skill(ContinualLearningSkill({
        "skill_id": "CL-001",
        "name": "持续学习与灾难性遗忘处理",
        "version": "1.0.0"
    }))
```

---

## 测试验证

### 运行测试

```bash
# 运行所有测试
pytest tests/skills/ -v

# 运行特定测试
pytest tests/skills/test_skill_fusion.py::TestSkillManager -v

# 运行性能测试
pytest tests/skills/test_skill_fusion.py::TestSkillFusionPerformance -v -m slow

# 生成覆盖率报告
pytest tests/skills/ --cov=app/skills --cov-report=html
```

### 验证指标

| 指标 | 目标值 | 测量方法 |
|------|--------|---------|
| 技能接口覆盖率 | 100% | 代码审查 |
| 单元测试覆盖率 | >80% | pytest-cov |
| 集成测试通过率 | 100% | pytest |
| 技能执行延迟 | <2s | 性能测试 |
| 并发处理能力 | 10+ QPS | 负载测试 |
| 系统可用性 | >99% | 健康检查 |

---

## 部署运维

### Docker 部署

```dockerfile
# Dockerfile
FROM python:3.10-slim

WORKDIR /app

# 安装依赖
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 复制代码
COPY app/ ./app/
COPY config/ ./config/

# 暴露端口
EXPOSE 8000

# 启动应用
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

### Docker Compose

```yaml
# docker-compose.skills.yml
version: '3.8'

services:
  app:
    build: .
    ports:
      - "8000:8000"
    environment:
      - REDIS_URL=redis://redis:6379/0
    depends_on:
      - redis
    volumes:
      - ./data:/app/data
      - ./logs:/app/logs
  
  redis:
    image: redis:7-alpine
    ports:
      - "6379:6379"
    volumes:
      - redis_data:/data
  
  neo4j:
    image: neo4j:5.0
    ports:
      - "7474:7474"
      - "7687:7687"
    environment:
      - NEO4J_AUTH=neo4j/password
    volumes:
      - neo4j_data:/data

volumes:
  redis_data:
  neo4j_data:
```

### 监控配置

```python
# app/skills/monitoring.py
from prometheus_client import Counter, Histogram, start_http_server

# 定义指标
skill_executions = Counter('skill_executions_total', 'Total skill executions', ['skill_id', 'status'])
skill_duration = Histogram('skill_duration_seconds', 'Skill execution duration', ['skill_id'])

# 使用指标
def track_execution(skill_id: str, status: str, duration: float):
    skill_executions.labels(skill_id=skill_id, status=status).inc()
    skill_duration.labels(skill_id=skill_id).observe(duration)

# 启动监控服务器
start_http_server(9090)
```

---

## 故障排查

### 常见问题

**1. 技能执行超时**

```python
# 问题：技能执行超过超时时间
# 解决方案：增加超时时间或优化技能执行
result = await skill_manager.execute_skill(
    "MY-001",
    input_data,
    timeout=600  # 增加超时到10分钟
)
```

**2. 技能找不到**

```python
# 问题：SkillNotFoundError: 技能 MY-001 不存在
# 解决方案：确保技能已注册
skill = MyNewSkill({...})
skill_manager.register_skill(skill)
```

**3. 内存不足**

```python
# 问题：训练时内存溢出
# 解决方案：减小批量大小或使用梯度累积
training_args = TrainingArguments(
    per_device_train_batch_size=8,  # 减小批量大小
    gradient_accumulation_steps=4  # 使用梯度累积
)
```

### 日志调试

```python
# 启用详细日志
import logging
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

# 查看技能执行日志
logger = logging.getLogger("app.skills")
logger.setLevel(logging.DEBUG)
```

---

## 总结

本实施指南提供了技能融合系统的完整使用方法，包括：

- ✅ 环境准备和依赖安装
- ✅ 系统架构和核心组件说明
- ✅ 技能开发指南
- ✅ 系统集成方法
- ✅ 测试验证流程
- ✅ 部署运维方案
- ✅ 故障排查指南

您可以参考本指南，将技能融合系统集成到审计系统中，实现多种AI技能的无缝融合和高效协作。
