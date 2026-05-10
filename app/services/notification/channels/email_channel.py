import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from app.services.notification.base import BaseChannel, Message, SendResult
from app.core.logger import logger


class EmailChannel(BaseChannel):
    @property
    def channel_name(self) -> str:
        return "email"

    async def send(self, message: Message) -> SendResult:
        from app.services.notification.config import NotificationConfig
        config = NotificationConfig()
        if not config.email_host:
            return SendResult(success=False, channel="email", error="Email not configured")
        try:
            msg = MIMEMultipart()
            msg["From"] = config.email_from
            msg["Subject"] = message.title
            msg.attach(MIMEText(message.content, "html" if "<" in message.content else "plain"))
            with smtplib.SMTP(config.email_host, config.email_port) as server:
                server.starttls()
                server.login(config.email_user, config.email_password)
                server.sendmail(config.email_from, message.recipients, msg.as_string())
            return SendResult(success=True, channel="email")
        except Exception as e:
            logger.error(f"Email send failed: {e}")
            return SendResult(success=False, channel="email", error=str(e))

    async def is_available(self) -> bool:
        from app.services.notification.config import NotificationConfig
        config = NotificationConfig()
        return bool(config.email_host and config.email_user)