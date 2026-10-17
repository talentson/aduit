# 审计技能智能融合Agent - 设计文档

**日期**: 2026-07-09
**版本**: 1.0
**状态**: 已批准

## 1. 概述

### 1.1 目标
构建审计技能智能融合Agent（AuditSkillAgent），实现全场景自动触发、深度协同嵌套调用、智能结果融合，将现有34个审计技能库彻底整合为统一的智能审计助手。

### 1.2 核心需求
- **全场景覆盖**: 对话问答、文档上传分析、项目全生命周期、API调用等场景自动触发
- **深度协同**: 技能间可互相调用嵌套，支持复杂任务分解
- **混合决策**: 规则引擎快速路径 + LLM复杂规划，兼顾速度与灵活性
- **智能专家视角**: 根据问题类型自动选择最合适的专家视角（时现/尹平/郑石桥/顾问团）
- **向后兼容**: 保留现有SkillManager/SkillOrchestrator API

### 1.3 成功标准
1. 用户上传审计文档时，自动触发文档分析→风险评估→法规引用→问题定性全链路
2. 用户提问审计问题时，智能选择主技能+辅助技能+专家视角组合
3. 审计项目各阶段（创建→资料→分析→底稿→报告→整改）自动推荐和触发对应技能
4. 技能可嵌套调用（最大深度5层），支持子任务分解
5. 完整执行追踪和可观测性

## 2. 架构设计

### 2.1 总体架构

```
┌─────────────────────────────────────────────────────────┐
│                  触发层 (Trigger Layer)                  │
│  对话触发 │ 文档上传触发 │ 项目事件触发 │ 工作流触发    │
└──────────────────────┬──────────────────────────────────┘
                       ▼
┌─────────────────────────────────────────────────────────┐
│              AuditSkillAgent (中枢控制器)                │
│  ┌─────────────────────────────────────────────────┐   │
│  │  Plan: 意图识别→场景判断→制定执行计划            │   │
│  │  Execute: 技能调度→嵌套调用→超时控制→状态管理    │   │
│  │  Reflect: 结果评估→补充技能→冲突检测→质量校验    │   │
│  └─────────────────────────────────────────────────┘   │
│  ┌────────────┐  ┌────────────┐  ┌────────────────┐   │
│  │ 混合路由器 │  │ 执行上下文  │  │  结果融合器     │   │
│  └────────────┘  └────────────┘  └────────────────┘   │
└──────────────────────┬──────────────────────────────────┘
                       ▼
┌─────────────────────────────────────────────────────────┐
│                  技能层 (Skill Layer)                    │
│  增强型BaseSkill + 现有34个技能(元数据增强)              │
│  支持技能间互相调用、子任务请求、输入输出契约            │
└──────────────────────┬──────────────────────────────────┘
                       ▼
┌─────────────────────────────────────────────────────────┐
│                 服务层 (Service Layer)                   │
│  知识服务 │ 法规服务 │ OCR │ 分析服务 │ 报告服务         │
└─────────────────────────────────────────────────────────┘
```

### 2.2 核心组件

#### 2.2.1 AuditSkillAgent
中枢控制器，实现Plan-Execute-Reflect循环：
- `plan()`: 分析输入，识别意图，选择执行策略
- `execute()`: 调度技能执行，管理调用栈
- `reflect()`: 评估结果质量，决定是否补充技能
- `run()`: 完整的Plan-Execute-Reflect循环入口

#### 2.2.2 SkillRouter（混合路由器）
- **规则快速路径**: 关键词/正则匹配，处理80%常见场景（<10ms响应）
- **LLM规划路径**: 复杂场景使用LLM动态规划技能组合和调用顺序
- **置信度阈值**: 规则匹配置信度>0.7走规则路径，否则走LLM路径
- **降级策略**: LLM不可用时全走规则路径

#### 2.2.3 ExecutionContext（增强执行上下文）
继承现有SkillContext，新增：
- `call_stack`: 调用栈（防止循环和过深嵌套）
- `execution_trace`: 完整执行追踪记录
- `requested_skills`: 子技能请求队列
- `collected_results`: 已收集的中间结果
- `agent`: Agent引用（供技能调用其他技能）

#### 2.2.4 ResultMerger（结果融合器）
- 合并多技能结果，去重
- 检测结果冲突并标记
- 选择置信度最高的结论
- 整合专家视角意见
- 生成最终自然语言回答

#### 2.2.5 增强型BaseSkill
在现有BaseSkill基础上新增元数据：
- `input_schema`: 输入契约（需要什么数据）
- `output_schema`: 输出契约（产生什么数据）
- `capabilities`: 能力标签列表（如["document_analysis", "risk_assessment", "ppp_audit"]）
- `expert_perspective`: 专家视角标记（如"shixian"、"yinping"）
- `triggers`: 自动触发模式声明
- `request_sub_skills()`: 请求调用子技能的方法

#### 2.2.6 TriggerManager（触发器管理器）
支持多种触发源：
- **对话触发器**: 用户消息时触发
- **文档触发器**: 文档上传/分析完成时触发
- **项目事件触发器**: 审计项目状态变更时触发（创建→资料收集→分析→报告→整改）
- **工作流触发器**: 工作流节点进入时触发
- **定时触发器**: 可配置定时巡检（非核心，后续迭代）

### 2.3 触发场景定义

| 场景 | 触发时机 | 默认技能组合 | 专家视角选择 |
|------|---------|-------------|-------------|
| 审计问答 | 用户发送问题 | audit_chat + 相关专业技能 | 根据问题领域选择 |
| 文档上传分析 | 文档上传完成 | document_analysis → regulation_query → risk_assessment → audit_law_reference | 建设工程用时现，财务用陈奕蔚，通用时顾问团 |
| 问题定性 | 识别出问题后 | audit_methodology → audit_law_reference → governance_audit | 通用/责任问题用郑石桥 |
| 报告生成 | 用户请求生成报告 | audit_report_writing + 对应专业报告技能 + audit_document_standard | 根据报告类型选择 |
| PPP项目审计 | 检测到PPP关键词 | ppp_special_audit + shixian_perspective + financial_audit + performance_audit | 时现视角 |
| 经济责任审计 | 检测到经济责任关键词 | economy_responsibility_report + zhengshiqiao_perspective + governance_audit + audit_law_reference | 郑石桥视角 |
| 大数据审计 | 用户上传数据/请求分析 | big_data_audit + financial_audit + cross_validation + anomaly_detector | 通用顾问团 |
| 项目创建 | 新建审计项目 | 根据项目类型推荐审计方案、知识库检索、方法论指导 | 时现视角（项目全流程） |
| 整改跟踪 | 进入整改阶段 | institution_audit + zhengshiqiao_perspective + risk_management | 郑石桥视角 |

## 3. 核心流程

### 3.1 Agent执行主循环

```python
async def run(self, context: ExecutionContext) -> SkillResult:
    # 1. Plan: 规划阶段
    plan = await self.plan(context)
    
    while not plan.is_complete():
        # 2. Execute: 执行下一个技能
        skill_result = await self.execute_next(plan, context)
        
        # 3. 收集结果，检查子技能请求
        context.collected_results.append(skill_result)
        sub_skills = skill_result.data.get("requested_sub_skills", [])
        if sub_skills:
            plan.add_sub_tasks(sub_skills)
        
        # 4. Reflect: 反思评估
        reflection = await self.reflect(skill_result, context)
        if reflection.needs_more_skills:
            plan.add_tasks(reflection.suggested_skills)
    
    # 5. Merge: 融合最终结果
    final_result = self.result_merger.merge(context.collected_results)
    return final_result
```

### 3.2 混合路由决策流程

```
用户输入
   │
   ▼
规则引擎快速匹配
   │
   ├─ 置信度 >= 0.7 ──→ 使用规则匹配的技能组合
   │
   └─ 置信度 < 0.7 ──┬→ LLM可用？──┬→ 是 ──→ LLM动态规划
                      │              │
                      │              └→ 否 ──→ 使用Top-N规则匹配
                      │
                      └→ LLM规划失败/超时 ──→ 降级到规则路径
```

### 3.3 嵌套调用防护
- 最大嵌套深度：5层
- 循环检测：相同skill_id在调用栈中出现2次即中止
- 单技能超时：可配置，默认30秒
- 总执行超时：可配置，默认120秒
- 技能执行次数限制：单轮执行同一技能不超过2次

## 4. 文件结构

新增/修改文件：

```
app/skills/
├── __init__.py (修改 - 导出新组件)
├── base.py (修改 - 增强BaseSkill元数据)
├── agent.py (新增 - AuditSkillAgent核心)
├── router.py (新增 - SkillRouter混合路由器)
├── execution_context.py (新增 - ExecutionContext)
├── result_merger.py (新增 - ResultMerger)
├── trigger_manager.py (新增 - TriggerManager)
├── skills_metadata.py (新增 - 技能增强元数据配置)
├── manager.py (修改 - 适配新架构，保持兼容)
└── orchestrator.py (修改 - 集成Agent，保持兼容)

app/api/v1/
└── skills.py (新增 - Agent对外API)

app/core/
└── container.py (修改 - 注册新服务)
```

## 5. API设计

### 5.1 统一Agent执行API

```
POST /api/v1/skills/agent/execute

Request:
{
  "query": "请分析这份合同并识别审计风险",
  "documents": [...],
  "project_id": "xxx",
  "context": {
    "scene": "chat" | "document_upload" | "project_event" | "workflow",
    "event_type": "document_uploaded" | "project_created" | ...,
    "auto_trigger": true,
    "max_depth": 5
  }
}

Response:
{
  "code": 0,
  "data": {
    "response": "自然语言回答...",
    "skills_used": ["document_analysis", "regulation_query", "audit_law_reference"],
    "expert_perspective": "shixian",
    "confidence": 0.85,
    "execution_trace": [...],
    "issues": [...],
    "suggestions": [...],
    "auto_enhancements": [...]
  }
}
```

### 5.2 技能管理API（增强现有）
- `GET /api/v1/skills/` - 列出所有技能（含增强元数据）
- `GET /api/v1/skills/pipelines` - 列出预设流水线
- `GET /api/v1/skills/execution/{trace_id}` - 获取执行追踪详情

## 6. 向后兼容策略

1. 现有`SkillManager.execute_best_skill()`内部委托给Agent执行
2. 现有`SkillOrchestrator.execute_pipeline()`保持不变
3. 旧API返回格式保持一致，新增字段放在data中
4. 现有技能无需重写，通过`skills_metadata.py`补充元数据即可增强能力

## 7. 错误处理

1. 单个技能失败不中断整个流程，记录错误并继续其他技能
2. LLM调用超时/失败：自动降级到规则引擎路径
3. 嵌套深度超限：停止嵌套，返回当前已获取结果
4. 总超时：返回已收集的部分结果，标记为"不完整"
5. 所有错误记录到execution_trace，便于排查

## 8. 测试策略

1. 单元测试：各组件独立测试（Router/Agent/ResultMerger）
2. 集成测试：各场景自动触发流程测试
3. 兼容性测试：旧API调用正常工作
4. 降级测试：LLM不可用时系统正常运行
5. 边界测试：循环检测、深度限制、超时控制

## 9. 实施阶段

### 阶段1: 核心框架
- 增强BaseSkill和ExecutionContext
- 实现SkillRouter（混合路由）
- 实现AuditSkillAgent核心循环
- 实现ResultMerger基础功能

### 阶段2: 触发器和场景配置
- 实现TriggerManager
- 配置所有场景触发规则和技能组合
- 增强所有现有技能的元数据
- 集成专家视角自动选择

### 阶段3: API和集成
- Agent API端点
- 修改container.py注册新服务
- 与现有对话/文档/项目模块集成
- 向后兼容适配

### 阶段4: 测试和优化
- 全面测试各场景
- 性能优化
- 执行追踪和可观测性完善
- 文档更新
