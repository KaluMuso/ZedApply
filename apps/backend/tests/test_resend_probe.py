"""Resend send-probe (delivered@resend.dev), Sending-access-only key safe."""
from unittest.mock import patch

from app.services.email_delivery import (
    EMAIL_DOMAIN_UNVERIFIED,
    EMAIL_PROVIDER_UNAVAILABLE,
    RESEND_API_KEY_INVALID,
    classify_resend_error,
)
from app.services.resend_probe import RESEND_PROBE_RECIPIENT, check_resend_send_probe

FROM = "Zed CV <info@vergeo.company>"


def test_missing_key():
    r = check_resend_send_probe(resend_api_key="", resend_from_email=FROM)
    assert r.status == "error" and r.code == EMAIL_PROVIDER_UNAVAILABLE


@patch("resend.Emails.send")
def test_ok_sends_to_delivered_sink_and_never_lists_domains(mock_send):
    with patch("resend.Domains.list") as mock_domains:
        r = check_resend_send_probe(resend_api_key="re_test", resend_from_email=FROM)
    assert r.status == "ok"
    mock_domains.assert_not_called()
    payload = mock_send.call_args.args[0]
    assert payload["to"] == [RESEND_PROBE_RECIPIENT]
    assert payload["from"] == FROM


@patch("resend.Emails.send", side_effect=Exception("403 API key is invalid"))
def test_revoked_key(mock_send):
    r = check_resend_send_probe(resend_api_key="re_bad", resend_from_email=FROM)
    assert r.status == "error" and r.code == RESEND_API_KEY_INVALID


@patch("resend.Emails.send", side_effect=Exception("403 The vergeo.company domain is not verified"))
def test_unverified_domain_is_not_reported_as_bad_key(mock_send):
    r = check_resend_send_probe(resend_api_key="re_test", resend_from_email=FROM)
    assert r.code == EMAIL_DOMAIN_UNVERIFIED


def test_classify_domain_403_before_key():
    assert classify_resend_error(Exception("403 domain is not verified")) == EMAIL_DOMAIN_UNVERIFIED
