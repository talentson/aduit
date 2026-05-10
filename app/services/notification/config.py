from dataclasses import dataclass, field


@dataclass
class NotificationConfig:
    email_host: str = ""
    email_port: int = 587
    email_user: str = ""
    email_password: str = ""
    email_from: str = ""
    webhook_urls: dict = field(default_factory=dict)
    webhook_secret: str = ""
    fallback_enabled: bool = True
    default_priority: str = "normal"
    template_dir: str = "app/services/notification/templates"