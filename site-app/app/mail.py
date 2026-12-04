"""Sending email through Postmark. On Richard's Mac (dev), emails are printed in the dev.sh terminal instead."""
import json
import logging
import urllib.request

from .config import settings

log = logging.getLogger("site_app.mail")
POSTMARK_URL = "https://api.postmarkapp.com/email"


class MailNotConfigured(Exception):
    """POSTMARK_SERVER_TOKEN isn't set (and this isn't Richard's Mac)."""


def send(to: str, subject: str, text: str, html: str | None = None, tag: str | None = None,
         headers: dict[str, str] | None = None):
    s = settings()
    if not s.postmark_token:
        if s.dev:
            # only ever on Richard's Mac: never print sign-in links in the hosted site's logs
            print(f"\n--- email to {to}: {subject}\n{text}\n---\n", flush=True)
            return
        raise MailNotConfigured()
    message = {"From": s.mail_from, "To": to, "Subject": subject, "TextBody": text, "MessageStream": "outbound"}
    if html:
        message["HtmlBody"] = html
    if tag:
        message["Tag"] = tag
    if headers:
        message["Headers"] = [{"Name": k, "Value": v} for k, v in headers.items()]
    req = urllib.request.Request(
        POSTMARK_URL, data=json.dumps(message).encode(), method="POST",
        headers={"Accept": "application/json", "Content-Type": "application/json",
                 "X-Postmark-Server-Token": s.postmark_token},
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        if resp.status != 200:
            raise RuntimeError(f"Postmark answered {resp.status}")
