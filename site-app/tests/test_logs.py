import logging

from app import main  # noqa: F401  (installs the filter)
from app.logs import TidyAccessLog, tidy


def test_tidy_drops_secrets_and_keeps_page():
    assert tidy("/api/auth/google/callback?state=abc&code=4/xyz&hd=example.com") == "/api/auth/google/callback"
    assert tidy("/api/reply-emails/off?token=secret") == "/api/reply-emails/off"
    assert tidy("/api/search?q=my+meds&page=2") == "/api/search?page=2"
    assert tidy("/api/boards/site?page=1") == "/api/boards/site?page=1"
    assert tidy("/api/boards") == "/api/boards"


def test_filter_is_on_uvicorn_access_log():
    log = logging.getLogger("uvicorn.access")
    assert any(isinstance(f, TidyAccessLog) for f in log.filters)
    record = log.makeRecord("uvicorn.access", logging.INFO, __file__, 1, '%s - "%s %s HTTP/%s" %d',
                            ("1.2.3.4:0", "GET", "/api/auth/linkedin/callback?code=AQT&state=x", "1.1", 303), None)
    for f in log.filters:
        f.filter(record)
    assert "code=" not in record.getMessage()
    assert "/api/auth/linkedin/callback" in record.getMessage()
