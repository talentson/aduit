import pytest
from app.knowledge_graph.integration.all import CaseBaseIntegration, RegulationIntegration, RuleBaseIntegration
from app.knowledge_graph.engine import get_knowledge_graph_engine
from app.knowledge_graph.storage.memory import InMemoryBackend


class TestIntegration:
    @pytest.fixture(autouse=True)
    def setup_engine(self):
        engine = get_knowledge_graph_engine()
        engine.set_storage(InMemoryBackend())
        return engine

    def test_case_base_integration(self, setup_engine):
        integration = CaseBaseIntegration()
        cases = [
            {"case_name": "虚列支出案例1", "summary": "某单位虚列办公经费50万元"},
            {"case_name": "截留挪用案例2", "summary": "某部门截留专项资金100万元"},
        ]
        result = integration.integrate(cases, setup_engine)
        assert result.entities_added == 2

    def test_regulation_integration(self, setup_engine):
        integration = RegulationIntegration()
        regs = [
            {"name": "审计法", "content": "中华人民共和国审计法相关条款"},
        ]
        result = integration.integrate(regs, setup_engine)
        assert result.entities_added == 1