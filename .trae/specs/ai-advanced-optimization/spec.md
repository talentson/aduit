# 审计系统AI能力进阶优化规格说明

## Why

当前审计系统已完成基于AuditWen论文的基础AI能力建设，包括审计NER、关系分类、法律推荐、问题摘要和报告生成等核心模块。为进一步提升系统智能化水平，需要进行深度优化，包括API集成、模型微调和高级训练能力。

## What Changes

### 阶段划分与时间节点

| 阶段 | 预计完成时间 | 总工期 | 主要目标 |
|------|--------------|--------|----------|
| **短期 (Short-term)** | 2026-04-13 | 2周 | 集成测试、API接口开发 |
| **中期 (Medium-term)** | 2026-05-30 | 2个月 | 基于Qwen-7B的AuditWen风格微调 |
| **长期 (Long-term)** | 2026-09-30 | 6个月 | RLHF训练、多模态扩展 |

### 短期优化清单

**目标**: 完成所有规划API接口的设计与开发工作，遵循RESTful规范，确保接口功能完整、参数校验严格、错误处理完善。提供详细的API文档，包括接口说明、请求参数、响应格式及示例。

- [ ] 新建 `app/api/ai/` 目录，包含以下API端点
  - [ ] `POST /api/v1/ai/ner/recognize` - 审计实体识别
  - [ ] `POST /api/v1/ai/ner/batch` - 批量实体识别
  - [ ] `POST /api/v1/ai/relation/classify` - 关系分类
  - [ ] `POST /api/v1/ai/legal/recommend` - 法律推荐
  - [ ] `POST /api/v1/ai/issue/summarize` - 问题摘要
  - [ ] `POST /api/v1/ai/report/generate` - 报告生成
  - [ ] `GET /api/v1/ai/benchmark/tasks` - 获取评估任务列表
  - [ ] `POST /api/v1/ai/benchmark/run` - 执行基准测试
- [ ] 创建集成测试用例覆盖所有AI模块
- [ ] 编写API使用文档

### 中期优化清单

**目标**: 基于Qwen3-8B模型进行AuditWen风格微调：收集并整理AuditWen风格的高质量语料数据，进行数据清洗与预处理；设计合理的微调方案，包括超参数设置、训练策略等；完成模型微调训练，评估微调后模型在AuditWen风格任务上的表现，确保输出风格符合预期，**准确率提升至少15%**。

- [ ] 准备AuditWen风格指令数据集（参照论文Section 4.2）
  - [ ] 收集30k+审计领域原始文本
  - [ ] 构建15个审计任务的指令模板
  - [ ] 使用Template(1)和Template(2)格式化数据
- [ ] LoRA微调Qwen-7B-Chat模型
  - [ ] LoRA配置: rank=64, alpha=16, dropout=0.05
  - [ ] 训练配置: AdamW, 15 epochs, batch_size=8
  - [ ] 最大输入长度: 2048 tokens
- [ ] 模型评估
  - [ ] 使用5k指令评估基准
  - [ ] 报告BERTScore、BARTScore、ROUGE指标
  - [ ] **确保准确率提升至少15%**

### 长期优化清单

**目标**:
1. RLHF（基于人类反馈的强化学习）训练：构建高质量的人类反馈数据集，设计合适的奖励模型；实现RLHF训练流程，优化模型性能，提升模型在复杂任务上的决策能力和用户满意度。
2. 多模态扩展：扩展模型支持文本、图像等多模态输入输出能力，开发相应的多模态数据处理模块和接口，确保多模态信息的有效融合与理解，**完成至少2种模态的集成与测试**。

- [ ] RLHF强化学习训练
  - [ ] 构建奖励模型
  - [ ] 人类反馈数据收集
  - [ ] PPO训练实施
- [ ] 多模态扩展
  - [ ] 表格理解能力
  - [ ] 图像OCR+审计识别
  - [ ] 文档结构化解析

## Impact

### Affected Specs
- `audit_system_optimization` - 基础AI模块已实现
- `continue-optimization` - 前端功能已部分覆盖

### Affected Code

| 文件 | 说明 |
|------|------|
| `app/ai/audit_ner.py` | 已完成，需API封装 |
| `app/ai/relation_classifier.py` | 已完成，需API封装 |
| `app/ai/legal_recommender.py` | 已完成，需API封装 |
| `app/ai/issue_summarizer.py` | 已完成，需API封装 |
| `app/ai/report_generator.py` | 已完成，需API封装 |
| `app/api/ai/` | **新建** - AI能力API端点 |
| `tests/test_ai_*.py` | **新建** - AI模块测试 |
| `app/data/training_data/` | **新建** - 微调数据集 |
| `app/data/benchmark/` | **新建** - 评估基准数据 |

## ADDED Requirements

### Requirement: AI模块统一API接口

系统 SHALL 提供统一的REST API接口，使前端和其他服务能够调用所有AI能力。

#### Scenario: 调用实体识别API
- **WHEN** 前端发送POST请求到 `/api/v1/ai/ner/recognize` 且包含审计文本
- **THEN** 返回识别出的实体列表，包含text、type、start_pos、end_pos、confidence字段
- **AND** 响应时间不超过2秒

#### Scenario: 调用批量识别API
- **WHEN** 前端发送POST请求到 `/api/v1/ai/ner/batch` 且包含最多100条文本
- **THEN** 返回每条文本对应的实体列表
- **AND** 支持异步处理

### Requirement: 集成测试

系统 SHALL 设计并执行全面的集成测试方案，覆盖系统各模块间的交互功能，确保模块集成后的稳定性和数据流转正确性。

#### Scenario: 执行集成测试
- **WHEN** 测试套件执行
- **THEN** 测试包含正常流程、边界条件和异常场景
- **AND** **测试覆盖率不低于80%**

### Requirement: 基准测试接口

系统 SHALL 提供基准测试接口，支持模型性能评估。

#### Scenario: 执行基准测试
- **WHEN** 管理员发送POST请求到 `/api/v1/ai/benchmark/run` 且指定任务类型
- **THEN** 系统执行指定任务的评估
- **AND** 返回Accuracy、F1、ROUGE等指标结果

### Requirement: 模型微调能力

系统 SHALL 支持基于AuditWen论文方法论的模型微调。

#### Scenario: 触发模型微调
- **WHEN** 管理员调用微调接口且提供有效训练数据集
- **THEN** 系统启动LoRA微调流程
- **AND** 生成新的领域适配模型
- **AND** **准确率提升至少15%**

### Requirement: RLHF训练

系统 SHALL 实现基于人类反馈的强化学习训练流程。

#### Scenario: 执行RLHF训练
- **WHEN** 管理员启动RLHF训练流程
- **THEN** 系统收集人类反馈数据
- **AND** 训练奖励模型
- **AND** 执行PPO强化学习训练
- **AND** **用户满意度提升至少20%**

### Requirement: 多模态扩展

系统 SHALL 支持文本、图像等多模态输入输出能力。

#### Scenario: 多模态输入处理
- **WHEN** 用户提交包含文本和图像的审计文档
- **THEN** 系统解析并融合多模态信息
- **AND** **完成至少2种模态的集成与测试**

## MODIFIED Requirements

### Requirement: 现有AI模块集成

**原要求**: AI模块作为独立类实现
**新要求**: AI模块需同时支持直接调用和API调用两种模式

## REMOVED Requirements

无

## Technical Notes

### API响应格式

```json
{
  "success": true,
  "data": { ... },
  "error": null,
  "timestamp": "2026-03-29T12:00:00Z"
}
```

### 错误响应格式

```json
{
  "success": false,
  "data": null,
  "error": {
    "code": "NER_001",
    "message": "文本输入为空"
  },
  "timestamp": "2026-03-29T12:00:00Z"
}
```

### LoRA微调配置（参照论文）

```python
lora_config = {
    "r": 64,
    "lora_alpha": 16,
    "lora_dropout": 0.05,
    "target_modules": ["q_proj", "v_proj"],
    "bias": "none",
    "task_type": "CAUSAL_LM"
}

training_config = {
    "per_device_train_batch_size": 8,
    "num_train_epochs": 15,
    "learning_rate": 3e-4,
    "warmup_steps": 0.01 * total_steps,
    "lr_scheduler_type": "cosine",
    "optim": "adamw"
}
```

### 验收指标

| 阶段 | 指标 | 目标值 |
|------|------|--------|
| 短期 | 测试覆盖率 | ≥ 80% |
| 短期 | API文档覆盖率 | 100% |
| 中期 | 数据集规模 | ≥ 30k 样本 |
| 中期 | 准确率提升 | ≥ 15% |
| 长期 | 用户满意度提升 | ≥ 20% |
| 长期 | 多模态模态集成 | ≥ 2 种 |
