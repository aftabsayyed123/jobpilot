"""Sends email through Gmail (SMTP with an app password).

Used by the Apply approval step (application emails, only after you approve)
and by the Interview prep / daily digest (emails to yourself).
Without Gmail settings nothing is sent: the email is saved as an .eml file in
output/outbox/ so you can see exactly what would have gone out.
"""
from __future__ import annotations

import logging
import mimetypes
import re
import smtplib
from email.message import EmailMessage
from pathlib import Path

log = logging.getLogger(__name__)


class Emailer:
    def __init__(self, address: str | None, app_password: str | None, outbox: Path, smtp_factory=None):
        self.address = address
        self.app_password = app_password
        self.outbox = outbox
        # Tests pass a fake SMTP class; real runs use Gmail over SSL
        self._smtp_factory = smtp_factory or (lambda: smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30))

    @property
    def configured(self) -> bool:
        return bool(self.address and self.app_password)

    def build(self, to: str, subject: str, body: str, attachments: list[str] | None = None) -> EmailMessage:
        msg = EmailMessage()
        msg["From"] = self.address or "jobpilot@localhost"
        msg["To"] = to
        msg["Subject"] = subject
        msg.set_content(body)
        for path in attachments or []:
            p = Path(path)
            if not p.exists():
                log.warning("attachment missing, not attached: %s", p)
                continue
            ctype = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
            maintype, subtype = ctype.split("/", 1)
            msg.add_attachment(p.read_bytes(), maintype=maintype, subtype=subtype, filename=p.name)
        return msg

    def send(self, to: str, subject: str, body: str, attachments: list[str] | None = None) -> str:
        """Returns "sent" or "saved" (when Gmail isn't configured)."""
        msg = self.build(to, subject, body, attachments)
        if not self.configured:
            self.outbox.mkdir(parents=True, exist_ok=True)
            name = re.sub(r"[^A-Za-z0-9_.-]+", "_", f"{to}_{subject}")[:100] + ".eml"
            (self.outbox / name).write_bytes(bytes(msg))
            log.info("Gmail not configured: saved %s", self.outbox / name)
            return "saved"
        with self._smtp_factory() as smtp:
            smtp.login(self.address, self.app_password)
            smtp.send_message(msg)
        return "sent"


_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_SKIP = ("noreply", "no-reply", "donotreply", "example.com", "privacy@", "support@", "abuse@", "security@", "legal@")


def find_application_email(text: str) -> str:
    """First address in a posting that looks like where applications go.

    HN posts often write "jobs at acme dot com"; we only accept real addresses,
    and skip no-reply / support / privacy style ones."""
    for m in _EMAIL.finditer(text or ""):
        addr = m.group(0).rstrip(".").lower()
        if not any(s in addr for s in _SKIP):
            return addr
    return ""
