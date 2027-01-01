# -*- coding: utf-8 -*-
from CORE.log_redaction import redact_secrets


def test_redact_api_key_assignment():
    s = "api_key=sk-1234567890abcdef"
    out = redact_secrets(s)
    assert "sk-1234567890abcdef" not in out
    assert "[REDACTED]" in out


def test_redact_bearer_token():
    s = "Authorization: Bearer abcdefghijklmnop123456"
    out = redact_secrets(s)
    assert "abcdefghijklmnop123456" not in out
    assert "Bearer [REDACTED]" in out


def test_redact_private_key_block():
    s = "-----BEGIN RSA PRIVATE KEY-----\nABCDEF\n-----END RSA PRIVATE KEY-----"
    out = redact_secrets(s)
    assert "ABCDEF" not in out
    assert "BEGIN RSA PRIVATE KEY" in out


def test_no_redact_normal_text():
    s = "task completed ok path=project/main.py"
    assert redact_secrets(s) == s
