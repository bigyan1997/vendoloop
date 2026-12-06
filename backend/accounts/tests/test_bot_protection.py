import pytest
from django.core.exceptions import ValidationError
from django.test import override_settings

from accounts import password_validation
from accounts.bot_protection import BotCheckFailed, is_honeypot_filled, verify_turnstile
from accounts.password_validation import BreachedPasswordValidator, breach_count


class TestTurnstile:
    def test_genuine_token_passes(self):
        verify_turnstile("ok", "203.0.113.7")

    def test_failed_token_is_refused(self):
        with pytest.raises(BotCheckFailed):
            verify_turnstile("fail", None)

    def test_missing_token_is_refused(self):
        with pytest.raises(BotCheckFailed):
            verify_turnstile("", None)

    @override_settings(TURNSTILE_SECRET_KEY="")
    def test_fails_closed_when_not_configured(self):
        with pytest.raises(BotCheckFailed):
            verify_turnstile("ok", None)

    def test_fails_closed_when_cloudflare_is_unreachable(self, monkeypatch):
        def unreachable(*args):
            raise OSError("network down")

        monkeypatch.setattr("accounts.bot_protection._siteverify", unreachable)
        with pytest.raises(BotCheckFailed):
            verify_turnstile("ok", None)


def test_honeypot():
    assert is_honeypot_filled({"website": "http://spam.example"})
    assert not is_honeypot_filled({"website": ""})
    assert not is_honeypot_filled({})


class TestBreachedPasswords:
    def test_breached_password_is_refused(self):
        with pytest.raises(ValidationError):
            BreachedPasswordValidator().validate("breached-password-123")

    def test_other_passwords_pass(self):
        BreachedPasswordValidator().validate("a-perfectly-fine-password")

    def test_only_five_hash_characters_leave_the_server(self, monkeypatch):
        sent = []
        monkeypatch.setattr(
            password_validation, "_fetch_range", lambda prefix: sent.append(prefix) or ""
        )
        breach_count("my secret password")
        assert len(sent) == 1 and len(sent[0]) == 5
        assert "secret" not in sent[0]

    def test_outage_does_not_block_signups(self, monkeypatch):
        def unreachable(prefix):
            raise OSError("down")

        monkeypatch.setattr(password_validation, "_fetch_range", unreachable)
        assert breach_count("anything-at-all") is None
        BreachedPasswordValidator().validate("anything-at-all")  # allowed
