import networkx as nx

from app.services.bank_flow.models import BankAccount, Transaction
from app.services.bank_flow.analysis import AnalysisMixin
from app.services.bank_flow.anomalies import AnomaliesMixin
from app.services.bank_flow.parser import ParserMixin
from app.services.bank_flow.patterns import PatternsMixin
from app.services.bank_flow.reports import ReportsMixin
from app.services.bank_flow.visualization import VisualizationMixin


class EnhancedBankFlowAnalyzer(
    ParserMixin,
    AnalysisMixin,
    PatternsMixin,
    AnomaliesMixin,
    VisualizationMixin,
    ReportsMixin,
):
    def __init__(self):
        self.accounts: dict[str, BankAccount] = {}
        self.transactions: list[Transaction] = []
        self.flow_graph = nx.DiGraph()
        self.risk_rules = self._init_default_risk_rules()
        self.pattern_recognizers = self._init_pattern_recognizers()


class EnhancedBankStatementAnalyzer(EnhancedBankFlowAnalyzer):
    pass
