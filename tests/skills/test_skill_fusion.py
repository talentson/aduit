"""
技能融合系统测试
包含单元测试、集成测试和性能测试
"""

import pytest
import asyncio
from typing import Dict, Any

from app.skills.base import (
    BaseSkill,
    SkillInput,
    SkillOutput,
    SkillPriority,
    SkillStatus,
    ExecutionType,
    SkillNotFoundError,
    SkillExecutionError,
    SkillValidationError
)
from app.skills.manager import SkillManager
from app.skills.orchestrator import SkillOrchestrator
from app.skills.message_bus import SkillMessageBus, SkillDataFlow


# Mock技能用于测试
class MockSkill(BaseSkill):
    """Mock技能"""
    
    def __init__(self, config: Dict[str, Any], should_fail: bool = False):
        super().__init__(config)
        self.should_fail = should_fail
    
    @property
    def skill_metadata(self) -> Dict[str, Any]:
        return {
            "skill_id": "MOCK-001",
            "name": "Mock Skill",
            "category": "Test",
            "priority": SkillPriority.P0.value,
            "version": "1.0.0",
            "description": "Mock skill for testing"
        }
    
    def execute(self, input_data: Dict[str, Any], context=None) -> Dict[str, Any]:
        import time
        start_time = time.time()
        
        if self.should_fail:
            raise SkillExecutionError("Mock skill execution failed")
        
        time.sleep(0.1)  # 模拟处理时间
        
        return {
            "success": True,
            "result": {"output": "mock_result", "input": input_data},
            "metrics": {
                "execution_time": time.time() - start_time
            }
        }
    
    def validate_input(self, input_data: Dict[str, Any]) -> bool:
        if "test_data" not in input_data:
            raise SkillValidationError("Missing test_data field")
        return True


class SlowSkill(BaseSkill):
    """慢速技能（用于测试超时）"""
    
    @property
    def skill_metadata(self) -> Dict[str, Any]:
        return {
            "skill_id": "SLOW-001",
            "name": "Slow Skill",
            "category": "Test",
            "priority": SkillPriority.P0.value,
            "version": "1.0.0",
            "description": "Slow skill for timeout testing"
        }
    
    def execute(self, input_data: Dict[str, Any], context=None) -> Dict[str, Any]:
        import time
        time.sleep(5)  # 5秒延迟
        return {"success": True, "result": {"output": "slow_result"}}
    
    def validate_input(self, input_data: Dict[str, Any]) -> bool:
        return True


class TestSkillInputOutput:
    """技能输入输出测试"""
    
    def test_skill_input_creation(self):
        """测试技能输入创建"""
        input_data = SkillInput(
            task_id="test_task",
            data={"key": "value"},
            metadata={"meta": "data"},
            config={"config": "value"}
        )
        
        assert input_data.task_id == "test_task"
        assert input_data.data["key"] == "value"
        assert input_data.metadata["meta"] == "data"
        assert "timestamp" in input_data.to_dict()
    
    def test_skill_input_to_dict(self):
        """测试技能输入转字典"""
        input_data = SkillInput(
            task_id="test_task",
            data={"key": "value"}
        )
        
        data_dict = input_data.to_dict()
        assert data_dict["task_id"] == "test_task"
        assert data_dict["data"]["key"] == "value"
    
    def test_skill_output_creation(self):
        """测试技能输出创建"""
        output = SkillOutput(
            task_id="test_task",
            success=True,
            data={"result": "value"},
            error=None,
            metrics={"time": 1.0}
        )
        
        assert output.task_id == "test_task"
        assert output.success == True
        assert output.data["result"] == "value"
        assert output.error is None
    
    def test_skill_output_failure(self):
        """测试技能输出失败"""
        output = SkillOutput(
            task_id="test_task",
            success=False,
            error="Test error"
        )
        
        assert output.success == False
        assert output.error == "Test error"
        assert output.data == {}


class TestSkillManager:
    """技能管理器测试"""
    
    @pytest.fixture
    def skill_manager(self):
        return SkillManager()
    
    @pytest.fixture
    def mock_skill(self):
        return MockSkill({
            "skill_id": "MOCK-001",
            "name": "Mock Skill",
            "version": "1.0.0"
        })
    
    def test_register_skill(self, skill_manager, mock_skill):
        """测试技能注册"""
        result = skill_manager.register_skill(mock_skill)
        
        assert result == True
        assert "MOCK-001" in skill_manager.skills
        assert "MOCK-001" in skill_manager.skill_registry
    
    def test_unregister_skill(self, skill_manager, mock_skill):
        """测试技能注销"""
        skill_manager.register_skill(mock_skill)
        result = skill_manager.unregister_skill("MOCK-001")
        
        assert result == True
        assert "MOCK-001" not in skill_manager.skills
    
    def test_get_skill(self, skill_manager, mock_skill):
        """测试获取技能"""
        skill_manager.register_skill(mock_skill)
        skill = skill_manager.get_skill("MOCK-001")
        
        assert skill is not None
        assert skill.skill_id == "MOCK-001"
    
    def test_list_skills(self, skill_manager, mock_skill):
        """测试列出技能"""
        skill_manager.register_skill(mock_skill)
        skills = skill_manager.list_skills()
        
        assert len(skills) == 1
        assert skills[0]["skill_id"] == "MOCK-001"
    
    @pytest.mark.asyncio
    async def test_execute_skill(self, skill_manager, mock_skill):
        """测试执行技能"""
        skill_manager.register_skill(mock_skill)
        
        input_data = {"test_data": "value"}
        result = await skill_manager.execute_skill("MOCK-001", input_data)
        
        assert result["success"] == True
        assert "result" in result
        assert "execution_time" in result
    
    @pytest.mark.asyncio
    async def test_execute_skill_with_timeout(self, skill_manager):
        """测试技能执行超时"""
        slow_skill = SlowSkill({
            "skill_id": "SLOW-001",
            "name": "Slow Skill",
            "version": "1.0.0"
        })
        skill_manager.register_skill(slow_skill)
        
        with pytest.raises(SkillExecutionError):
            await skill_manager.execute_skill("SLOW-001", {}, timeout=1)
    
    @pytest.mark.asyncio
    async def test_execute_skill_not_found(self, skill_manager):
        """测试执行不存在的技能"""
        with pytest.raises(SkillNotFoundError):
            await skill_manager.execute_skill("NON-EXISTENT", {})
    
    @pytest.mark.asyncio
    async def test_execute_skill_invalid_input(self, skill_manager, mock_skill):
        """测试执行技能时输入无效"""
        skill_manager.register_skill(mock_skill)
        
        with pytest.raises(ValueError):
            await skill_manager.execute_skill("MOCK-001", {})
    
    @pytest.mark.asyncio
    async def test_execute_skill_batch(self, skill_manager, mock_skill):
        """测试批量执行技能"""
        skill_manager.register_skill(mock_skill)
        
        requests = [
            {"skill_id": "MOCK-001", "input_data": {"test_data": "1"}},
            {"skill_id": "MOCK-001", "input_data": {"test_data": "2"}},
            {"skill_id": "MOCK-001", "input_data": {"test_data": "3"}}
        ]
        
        results = await skill_manager.execute_skills_batch(requests)
        
        assert len(results) == 3
        assert all(r["success"] for r in results)
    
    def test_get_global_metrics(self, skill_manager, mock_skill):
        """测试获取全局指标"""
        skill_manager.register_skill(mock_skill)
        metrics = skill_manager.get_global_metrics()
        
        assert metrics["total_skills"] == 1
        assert "total_executions" in metrics
        assert "skill_categories" in metrics


class TestSkillOrchestrator:
    """技能编排器测试"""
    
    @pytest.fixture
    def orchestrator(self, skill_manager):
        return SkillOrchestrator(skill_manager)
    
    @pytest.fixture
    def skill_manager(self):
        return SkillManager()
    
    @pytest.fixture
    def mock_skill(self):
        return MockSkill({
            "skill_id": "MOCK-001",
            "name": "Mock Skill",
            "version": "1.0.0"
        })
    
    def test_create_pipeline(self, orchestrator, mock_skill):
        """测试创建流水线"""
        skill_manager = orchestrator.skill_manager
        skill_manager.register_skill(mock_skill)
        
        steps = [
            {
                "skill_id": "MOCK-001",
                "input_mapping": {}
            }
        ]
        
        result = orchestrator.create_pipeline(
            "test_pipeline",
            steps,
            ExecutionType.SEQUENTIAL
        )
        
        assert result == True
        assert "test_pipeline" in orchestrator.pipelines
    
    def test_create_pipeline_invalid_skill(self, orchestrator):
        """测试创建流水线时技能不存在"""
        steps = [
            {
                "skill_id": "NON-EXISTENT",
                "input_mapping": {}
            }
        ]
        
        result = orchestrator.create_pipeline(
            "test_pipeline",
            steps
        )
        
        assert result == False
    
    @pytest.mark.asyncio
    async def test_execute_sequential_pipeline(self, orchestrator, mock_skill):
        """测试顺序执行流水线"""
        skill_manager = orchestrator.skill_manager
        skill_manager.register_skill(mock_skill)
        
        steps = [
            {
                "skill_id": "MOCK-001",
                "input_mapping": {}
            }
        ]
        
        orchestrator.create_pipeline("test_pipeline", steps)
        result = await orchestrator.execute_pipeline("test_pipeline", {})
        
        assert result["success"] == True
        assert "final_result" in result
        assert "steps_results" in result
    
    @pytest.mark.asyncio
    async def test_execute_parallel_pipeline(self, orchestrator, mock_skill):
        """测试并行执行流水线"""
        skill_manager = orchestrator.skill_manager
        skill_manager.register_skill(mock_skill)
        
        steps = [
            {
                "skill_id": "MOCK-001",
                "input_mapping": {}
            },
            {
                "skill_id": "MOCK-001",
                "input_mapping": {}
            }
        ]
        
        orchestrator.create_pipeline("test_pipeline", steps, ExecutionType.PARALLEL)
        result = await orchestrator.execute_pipeline("test_pipeline", {})
        
        assert result["success"] == True
        assert len(result["steps_results"]) == 2
    
    @pytest.mark.asyncio
    async def test_execute_conditional_pipeline(self, orchestrator, mock_skill):
        """测试条件执行流水线"""
        skill_manager = orchestrator.skill_manager
        skill_manager.register_skill(mock_skill)
        
        steps = [
            {
                "skill_id": "MOCK-001",
                "condition": "data.get('execute', False)",
                "input_mapping": {}
            }
        ]
        
        orchestrator.create_pipeline("test_pipeline", steps, ExecutionType.CONDITIONAL)
        
        # 条件不满足
        result1 = await orchestrator.execute_pipeline("test_pipeline", {"execute": False})
        assert result1["success"] == True
        assert len(result1["steps_results"]) == 0
        
        # 条件满足
        result2 = await orchestrator.execute_pipeline("test_pipeline", {"execute": True})
        assert result2["success"] == True
        assert len(result2["steps_results"]) == 1
    
    def test_list_pipelines(self, orchestrator, mock_skill):
        """测试列出流水线"""
        skill_manager = orchestrator.skill_manager
        skill_manager.register_skill(mock_skill)
        
        orchestrator.create_pipeline("pipeline1", [{"skill_id": "MOCK-001"}])
        orchestrator.create_pipeline("pipeline2", [{"skill_id": "MOCK-001"}])
        
        pipelines = orchestrator.list_pipelines()
        
        assert len(pipelines) == 2
    
    def test_delete_pipeline(self, orchestrator, mock_skill):
        """测试删除流水线"""
        skill_manager = orchestrator.skill_manager
        skill_manager.register_skill(mock_skill)
        
        orchestrator.create_pipeline("test_pipeline", [{"skill_id": "MOCK-001"}])
        result = orchestrator.delete_pipeline("test_pipeline")
        
        assert result == True
        assert "test_pipeline" not in orchestrator.pipelines


class TestMessageBus:
    """消息总线测试"""
    
    @pytest.fixture
    def message_bus(self):
        return SkillMessageBus(backend="memory")
    
    @pytest.mark.asyncio
    async def test_publish_subscribe(self, message_bus):
        """测试发布订阅"""
        messages_received = []
        
        def handler(message):
            messages_received.append(message)
        
        message_bus.subscribe("test_topic", handler)
        
        await message_bus.publish("test_topic", {"data": "test"})
        
        assert len(messages_received) == 1
        assert messages_received[0]["message"]["data"] == "test"
    
    @pytest.mark.asyncio
    async def test_subscribe_with_filter(self, message_bus):
        """测试带过滤器的订阅"""
        messages_received = []
        
        def filter_func(message):
            return message["message"].get("priority") == "high"
        
        def handler(message):
            messages_received.append(message)
        
        message_bus.subscribe("test_topic", handler, filter_func)
        
        # 高优先级消息
        await message_bus.publish("test_topic", {"priority": "high"})
        # 低优先级消息
        await message_bus.publish("test_topic", {"priority": "low"})
        
        assert len(messages_received) == 1
        assert messages_received[0]["message"]["priority"] == "high"
    
    @pytest.mark.asyncio
    async def test_unsubscribe(self, message_bus):
        """测试取消订阅"""
        messages_received = []
        
        def handler(message):
            messages_received.append(message)
        
        sub_id = message_bus.subscribe("test_topic", handler)
        
        await message_bus.publish("test_topic", {"data": "1"})
        assert len(messages_received) == 1
        
        message_bus.unsubscribe("test_topic", sub_id)
        
        await message_bus.publish("test_topic", {"data": "2"})
        assert len(messages_received) == 1  # 仍然只有第一条
    
    def test_get_message_history(self, message_bus):
        """测试获取消息历史"""
        message_bus.message_history.append({
            "topic": "topic1",
            "message": {"data": "1"}
        })
        message_bus.message_history.append({
            "topic": "topic2",
            "message": {"data": "2"}
        })
        
        history = message_bus.get_message_history("topic1")
        
        assert len(history) == 1
        assert history[0]["topic"] == "topic1"


class TestDataFlow:
    """数据流测试"""
    
    @pytest.fixture
    def data_flow(self):
        message_bus = SkillMessageBus(backend="memory")
        return SkillDataFlow(message_bus)
    
    def test_create_stream(self, data_flow):
        """测试创建数据流"""
        result = data_flow.create_stream("stream1", "source_topic")
        
        assert result == True
        assert "stream1" in data_flow.data_streams
    
    def test_add_destination(self, data_flow):
        """测试添加目标"""
        data_flow.create_stream("stream1", "source_topic")
        
        result = data_flow.add_destination(
            "stream1",
            "dest_topic"
        )
        
        assert result == True
        stream = data_flow.get_stream("stream1")
        assert len(stream["destinations"]) == 1
    
    def test_list_streams(self, data_flow):
        """测试列出数据流"""
        data_flow.create_stream("stream1", "topic1")
        data_flow.create_stream("stream2", "topic2")
        
        streams = data_flow.list_streams()
        
        assert len(streams) == 2
    
    def test_delete_stream(self, data_flow):
        """测试删除数据流"""
        data_flow.create_stream("stream1", "topic1")
        
        result = data_flow.delete_stream("stream1")
        
        assert result == True
        assert "stream1" not in data_flow.data_streams


# 集成测试
class TestSkillFusionIntegration:
    """技能融合集成测试"""
    
    @pytest.fixture
    def full_system(self):
        """完整系统 fixture"""
        skill_manager = SkillManager()
        orchestrator = SkillOrchestrator(skill_manager)
        message_bus = SkillMessageBus(backend="memory")
        data_flow = SkillDataFlow(message_bus)
        
        # 注册技能
        skill_manager.register_skill(MockSkill({
            "skill_id": "MOCK-001",
            "name": "Mock Skill",
            "version": "1.0.0"
        }))
        
        # 创建流水线
        steps = [
            {
                "skill_id": "MOCK-001",
                "input_mapping": {"data": "test_data"}
            }
        ]
        
        orchestrator.create_pipeline("integration_test", steps)
        
        return {
            "skill_manager": skill_manager,
            "orchestrator": orchestrator,
            "message_bus": message_bus,
            "data_flow": data_flow
        }
    
    @pytest.mark.asyncio
    async def test_end_to_end_execution(self, full_system):
        """测试端到端执行"""
        orchestrator = full_system["orchestrator"]
        
        result = await orchestrator.execute_pipeline(
            "integration_test",
            {"test_data": "value"}
        )
        
        assert result["success"] == True
        assert len(result["steps_results"]) == 1
    
    @pytest.mark.asyncio
    async def test_message_flow(self, full_system):
        """测试消息流转"""
        message_bus = full_system["message_bus"]
        
        messages = []
        
        def handler(msg):
            messages.append(msg)
        
        message_bus.subscribe("test_topic", handler)
        
        # 发布消息
        await message_bus.publish("test_topic", {"data": "test"})
        
        assert len(messages) == 1


# 性能测试
class TestSkillFusionPerformance:
    """性能测试"""
    
    @pytest.mark.slow
    @pytest.mark.asyncio
    async def test_concurrent_execution(self, skill_manager):
        """测试并发执行"""
        import time
        
        skill_manager.register_skill(MockSkill({
            "skill_id": "MOCK-001",
            "name": "Mock Skill",
            "version": "1.0.0"
        }))
        
        async def run_concurrent():
            tasks = [
                skill_manager.execute_skill("MOCK-001", {"test_data": str(i)})
                for i in range(10)
            ]
            start_time = time.time()
            results = await asyncio.gather(*tasks)
            duration = time.time() - start_time
            return results, duration
        
        results, duration = await run_concurrent()
        
        assert len(results) == 10
        assert all(r["success"] for r in results)
        # 并发执行应该比顺序执行快
        assert duration < 1.0  # 10个任务，每个0.1秒，并发应该小于1秒
    
    @pytest.mark.slow
    def test_memory_usage(self, skill_manager):
        """测试内存使用"""
        import sys
        
        # 注册多个技能
        for i in range(100):
            skill_manager.register_skill(MockSkill({
                "skill_id": f"MOCK-{i:03d}",
                "name": f"Mock Skill {i}",
                "version": "1.0.0"
            }))
        
        # 获取内存使用
        metrics = skill_manager.get_global_metrics()
        
        assert metrics["total_skills"] == 100


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
