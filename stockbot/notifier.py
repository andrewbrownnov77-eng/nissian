"""Email alerts over SMTP (STARTTLS). Failures are logged, never fatal."""
import logging
import smtplib
from email.message import EmailMessage

log = logging.getLogger(__name__)


class EmailNotifier:
    def __init__(self, cfg):
        self.cfg = cfg
        self.ready = cfg.enabled and cfg.user and cfg.password and cfg.to
        if cfg.enabled and not self.ready:
            log.warning("Email enabled but SMTP_USER / SMTP_PASSWORD / ALERT_TO missing; alerts go to the log only")

    def send(self, subject: str, body: str) -> bool:
        log.info("ALERT: %s\n%s", subject, body)
        if not self.ready:
            return False
        msg = EmailMessage()
        msg["Subject"] = f"[StockBot] {subject}"
        msg["From"] = self.cfg.user
        msg["To"] = self.cfg.to
        msg.set_content(body)
        try:
            with smtplib.SMTP(self.cfg.host, self.cfg.port, timeout=30) as s:
                s.starttls()
                s.login(self.cfg.user, self.cfg.password)
                s.send_message(msg)
            return True
        except Exception as exc:  # noqa: BLE001 - an email failure must not stop trading logic
            log.error("Email send failed: %s", exc)
            return False
