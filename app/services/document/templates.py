from app.services.document.mixins.reports import ReportMixin
from app.services.document.mixins.notifications import NotificationMixin
from app.services.document.mixins.working_docs import WorkingDocMixin
from app.services.document.mixins.lists_records import ListsRecordsMixin
from app.services.document.mixins.decisions_opinions import DecisionsOpinionsMixin
from app.services.document.mixins.hearings import HearingMixin


class AuditDocumentGenerator(
    ReportMixin,
    NotificationMixin,
    WorkingDocMixin,
    ListsRecordsMixin,
    DecisionsOpinionsMixin,
    HearingMixin,
):
    """Combined document generator with all audit document templates."""
    pass
