import pytest
import asyncio
from unittest.mock import MagicMock, AsyncMock, patch
import time
from app.services.audit_rules_manager import AuditRule, AuditRulesManager, RuleConfig as RulesConfig


class TestAuditRule:
    def test_create_rule_basic(self):
        rule = AuditRule(
            id="Rabc123",
            category="财务审计",
            keywords=["贪污", "挪用"],
            severity="high",
            regulations=["会计法第1条"],
            suggestion="建议详细检查",
        )
        assert rule.category == "财务审计"
        assert len(rule.keywords) == 2
        assert rule.severity == "high"
        assert rule.version == 1


class TestAsyncMethods:
    @pytest.mark.asyncio
    async def test_load_rules_async(self):
        config = RulesConfig(rules_file="test_rules.json")
        mock_sm = AuditRulesManager(config)

        with patch("builtins.open", side_effect=FileNotFoundError):
            await mock_sm._load_rules()
            # Falls back to 5 default rules when file not found
            assert len(mock_sm.rules) == 5
