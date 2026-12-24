"""Unit tests for the secret scrubber across common credential formats."""

from __future__ import annotations

from expiry.safety import scrub_secrets


def test_scrubs_api_keys_and_tokens() -> None:
    samples = [
        "sk-ant-api03-abcdef1234567890xyz",
        "sk-proj-1234567890abcdefXYZ",
        "ghp_1234567890abcdef1234567890abcdef",
        "xoxb-1234567890-1234567890-abcdefgh",
        "AIzaSyD1234567890abcdefghijklmno",
        "AKIAIOSFODNN7EXAMPLE",
    ]
    for secret in samples:
        scrubbed = scrub_secrets(f"key = '{secret}'")
        assert secret not in scrubbed


def test_scrubs_auth_headers_url_credentials_and_pem() -> None:
    text = (
        "Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9\n"
        "url = 'https://alice:supersecretpass@db.example.com/prod'\n"
        "password='my_db_password_99'\n"
        "-----BEGIN RSA PRIVATE KEY-----\nMIIEowIBAAKCAQEA\n-----END RSA PRIVATE KEY-----\n"
        "def safe_func(x):\n    return x + 1\n"
    )
    scrubbed = scrub_secrets(text)
    assert "eyJhbGci" not in scrubbed
    assert "supersecretpass" not in scrubbed
    assert "my_db_password_99" not in scrubbed
    assert "MIIEowIBAAKCAQEA" not in scrubbed
    assert "def safe_func(x):" in scrubbed
