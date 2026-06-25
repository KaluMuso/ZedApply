from app.api.v1.matches import _auto_match_digest_allowed


class TestAutoMatchDigestAllowed:
    def test_muted_and_weekly_blocked(self):
        assert _auto_match_digest_allowed({"alert_frequency": "muted"}) is False
        assert _auto_match_digest_allowed({"alert_frequency": "weekly"}) is False

    def test_daily_allowed(self):
        assert _auto_match_digest_allowed({"alert_frequency": "daily"}) is True
        assert _auto_match_digest_allowed({}) is True
