"""Email sending: a real SMTP mailer and a file mailer for demos and tests.

Production sent through SMTP with credentials stored encrypted (never in the
code). Here SmtpMailer reads them from environment variables, and FileMailer
writes each email as an .eml file you can open in any mail client.
"""

from __future__ import annotations

import os
import re
import smtplib
from email.message import EmailMessage
from pathlib import Path


def build_message(sender: str, to: str, subject: str, html: str,
                  cc: str = "", bcc: str = "", reply_to: str = "") -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = to
    if cc:
        msg["Cc"] = cc
    if bcc:
        msg["Bcc"] = bcc
    if reply_to:
        msg["Reply-To"] = reply_to
    msg["Subject"] = subject
    msg.set_content("This email is in HTML. Please open it in an HTML-capable mail client.")
    msg.add_alternative(html, subtype="html")
    return msg


class FileMailer:
    """Writes emails to a folder instead of sending them."""

    def __init__(self, outbox: Path) -> None:
        self.outbox = Path(outbox)
        self.outbox.mkdir(parents=True, exist_ok=True)
        self.sent: list[EmailMessage] = []

    def send(self, msg: EmailMessage) -> None:
        name = re.sub(r"[^\w.-]+", "_", msg["Subject"])[:80]
        (self.outbox / f"{len(self.sent) + 1:02d}_{name}.eml").write_bytes(bytes(msg))
        self.sent.append(msg)


class SmtpMailer:
    """Sends through SMTP. Needs SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD."""

    def __init__(self) -> None:
        self.host = os.environ["SMTP_HOST"]
        self.port = int(os.environ.get("SMTP_PORT", "587"))
        self.user = os.environ["SMTP_USER"]
        self.password = os.environ["SMTP_PASSWORD"]

    def send(self, msg: EmailMessage) -> None:
        with smtplib.SMTP(self.host, self.port) as smtp:
            smtp.starttls()
            smtp.login(self.user, self.password)
            smtp.send_message(msg)
