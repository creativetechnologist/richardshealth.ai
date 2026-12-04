"""The publishing guardrail's matching, and sending email through Postmark."""
import json

import pytest

from app import guard, mail
from tests.conftest import TEST_TERMS


@pytest.fixture
def terms(monkeypatch):
    monkeypatch.delenv("PUBLISH_EXCLUSIONS_FILE", raising=False)
    monkeypatch.setenv("PUBLISH_EXCLUSIONS", TEST_TERMS)


@pytest.mark.parametrize("words, blocked", [
    ("I tried forbiddenword once", True),
    ("FORBIDDENWORD", True),
    ("forbiddenword.", True),
    ("a banned phrase here", True),
    ("banned-phrase", True),
    ("banned_phrase", True),
    ("banned   phrase", True),
    ("forbiddenwords", False),
    ("unforbiddenword", False),
    ("banned phrases", False),
    ("# test terms", False),  # comment lines in the list aren't terms
    ("", False),
])
def test_matching_follows_publish_guard(terms, words, blocked):
    assert guard.matches(words) is blocked


def test_no_terms_means_nothing_is_published(monkeypatch):
    monkeypatch.delenv("PUBLISH_EXCLUSIONS", raising=False)
    monkeypatch.delenv("PUBLISH_EXCLUSIONS_FILE", raising=False)
    assert guard.configured() is False
    with pytest.raises(guard.GuardNotConfigured):
        guard.matches("anything")
    monkeypatch.setenv("PUBLISH_EXCLUSIONS", "# only a comment\n\n")
    with pytest.raises(guard.GuardNotConfigured):
        guard.matches("anything")


def test_terms_can_come_from_a_file(tmp_path, monkeypatch):
    f = tmp_path / "terms.txt"
    f.write_text(TEST_TERMS)
    monkeypatch.delenv("PUBLISH_EXCLUSIONS", raising=False)
    monkeypatch.setenv("PUBLISH_EXCLUSIONS_FILE", str(f))
    assert guard.configured() and guard.matches("forbiddenword")


def test_postmark_gets_the_message(monkeypatch):
    monkeypatch.setenv("POSTMARK_SERVER_TOKEN", "server-token-for-test")
    monkeypatch.delenv("MAIL_FROM", raising=False)
    seen = {}

    class Reply:
        status = 200
        def __enter__(self): return self
        def __exit__(self, *a): return False

    def urlopen(req, timeout):
        seen.update(url=req.full_url, headers=dict(req.header_items()), body=json.loads(req.data), timeout=timeout)
        return Reply()
    monkeypatch.setattr(mail.urllib.request, "urlopen", urlopen)
    mail.send("anna@example.com", "Hello", "Text", "<p>Text</p>", tag="sign-in")
    assert seen["url"] == "https://api.postmarkapp.com/email"
    assert seen["headers"]["X-postmark-server-token"] == "server-token-for-test"
    assert seen["body"] == {"From": "Richard’s Health <hello@richardshealth.ai>", "To": "anna@example.com",
                            "Subject": "Hello", "TextBody": "Text", "HtmlBody": "<p>Text</p>",
                            "MessageStream": "outbound", "Tag": "sign-in"}


def test_without_postmark_emails_are_printed_only_on_this_mac(monkeypatch, capsys):
    monkeypatch.delenv("POSTMARK_SERVER_TOKEN", raising=False)
    monkeypatch.setenv("SITE_APP_DEV", "1")
    mail.send("anna@example.com", "Hello", "The link")
    assert "The link" in capsys.readouterr().out
    monkeypatch.delenv("SITE_APP_DEV")
    with pytest.raises(mail.MailNotConfigured):
        mail.send("anna@example.com", "Hello", "The link")
    assert "The link" not in capsys.readouterr().out
