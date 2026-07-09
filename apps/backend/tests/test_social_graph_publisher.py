"""Facebook Page + Instagram Graph publishing: gating + happy/error paths."""
from unittest.mock import MagicMock, patch

import pytest

from app.services import social_graph_publisher as sgp


def _settings(**kw) -> MagicMock:
    s = MagicMock()
    s.social_graph_enabled = kw.get("social_graph_enabled", True)
    s.facebook_page_id = kw.get("facebook_page_id", "")
    s.facebook_page_access_token = kw.get("facebook_page_access_token", "")
    s.instagram_business_id = kw.get("instagram_business_id", "")
    s.graph_api_version = "v21.0"
    return s


class _Resp:
    def __init__(self, status=200, data=None, text="error-body"):
        self.status_code = status
        self._data = data or {}
        self.text = text

    def json(self):
        return self._data


class _Client:
    """Async-context httpx.AsyncClient stub returning queued responses.

    ``post`` and ``get`` share one queue and pop in call order, so a test can
    line up create -> publish -> container-status responses.
    """

    def __init__(self, responses):
        self._responses = list(responses)
        self.posts: list[str] = []
        self.gets: list[str] = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def post(self, url, data=None):
        self.posts.append(url)
        return self._responses.pop(0)

    async def get(self, url, params=None):
        self.gets.append(url)
        return self._responses.pop(0)


_APP_LIMIT_BODY = (
    '{"error":{"message":"Application request limit reached",'
    '"type":"OAuthException","code":4,"error_subcode":2207051}}'
)


class TestGating:
    def test_facebook_disabled_without_keys(self):
        with patch.object(sgp, "get_settings", return_value=_settings()):
            assert sgp.facebook_enabled() is False

    def test_facebook_enabled_with_keys(self):
        with patch.object(
            sgp,
            "get_settings",
            return_value=_settings(facebook_page_id="123", facebook_page_access_token="tok"),
        ):
            assert sgp.facebook_enabled() is True

    def test_kill_switch_overrides_keys(self):
        with patch.object(
            sgp,
            "get_settings",
            return_value=_settings(
                social_graph_enabled=False,
                facebook_page_id="123",
                facebook_page_access_token="tok",
                instagram_business_id="ig",
            ),
        ):
            assert sgp.facebook_enabled() is False
            assert sgp.instagram_enabled() is False

    @pytest.mark.asyncio
    async def test_publish_noop_when_disabled(self):
        with patch.object(sgp, "get_settings", return_value=_settings()):
            assert await sgp.publish_to_facebook_page("hi") is False
            assert await sgp.publish_to_instagram("http://x/c.png", "hi") is False


class TestFacebook:
    @pytest.mark.asyncio
    async def test_photo_post_uses_photos_endpoint(self):
        client = _Client([_Resp(200, {"id": "p1"})])
        with patch.object(
            sgp,
            "get_settings",
            return_value=_settings(facebook_page_id="123", facebook_page_access_token="tok"),
        ), patch.object(sgp.httpx, "AsyncClient", return_value=client):
            ok = await sgp.publish_to_facebook_page("caption", "https://cdn/x.png")
        assert ok is True
        assert client.posts[0].endswith("/123/photos")

    @pytest.mark.asyncio
    async def test_text_post_uses_feed_endpoint(self):
        client = _Client([_Resp(200, {"id": "p1"})])
        with patch.object(
            sgp,
            "get_settings",
            return_value=_settings(facebook_page_id="123", facebook_page_access_token="tok"),
        ), patch.object(sgp.httpx, "AsyncClient", return_value=client):
            ok = await sgp.publish_to_facebook_page("just text")
        assert ok is True
        assert client.posts[0].endswith("/123/feed")

    @pytest.mark.asyncio
    async def test_graph_error_returns_false(self):
        client = _Client([_Resp(400, {"error": "bad"})])
        with patch.object(
            sgp,
            "get_settings",
            return_value=_settings(facebook_page_id="123", facebook_page_access_token="tok"),
        ), patch.object(sgp.httpx, "AsyncClient", return_value=client):
            assert await sgp.publish_to_facebook_page("x", "https://cdn/x.png") is False


class TestInstagram:
    @pytest.mark.asyncio
    async def test_two_step_container_flow(self):
        client = _Client([_Resp(200, {"id": "cid"}), _Resp(200, {"id": "media"})])
        with patch.object(
            sgp,
            "get_settings",
            return_value=_settings(instagram_business_id="ig", facebook_page_access_token="tok"),
        ), patch.object(sgp.httpx, "AsyncClient", return_value=client):
            ok = await sgp.publish_to_instagram("https://cdn/x.png", "caption")
        assert ok is True
        assert client.posts[0].endswith("/ig/media")
        assert client.posts[1].endswith("/ig/media_publish")

    @pytest.mark.asyncio
    async def test_missing_creation_id_returns_false(self):
        client = _Client([_Resp(200, {})])  # no id
        with patch.object(
            sgp,
            "get_settings",
            return_value=_settings(instagram_business_id="ig", facebook_page_access_token="tok"),
        ), patch.object(sgp.httpx, "AsyncClient", return_value=client):
            assert await sgp.publish_to_instagram("https://cdn/x.png", "c") is False

    @pytest.mark.asyncio
    async def test_app_rate_limit_but_container_published_is_success(self):
        """IG publishes despite the app-rate-limit 403; polling the container
        confirms PUBLISHED, so we return True (dedup marks it done -> no
        every-5-min duplicate re-post)."""
        client = _Client([
            _Resp(200, {"id": "cid"}),                       # create
            _Resp(403, text=_APP_LIMIT_BODY),                # media_publish throttled
            _Resp(200, {"status_code": "PUBLISHED"}),        # container status poll
        ])
        with patch.object(
            sgp,
            "get_settings",
            return_value=_settings(instagram_business_id="ig", facebook_page_access_token="tok"),
        ), patch.object(sgp.httpx, "AsyncClient", return_value=client):
            ok = await sgp.publish_to_instagram("https://cdn/x.png", "caption")
        assert ok is True
        assert client.gets and client.gets[0].endswith("/cid")
        assert sgp.get_last_graph_error("instagram") is None

    @pytest.mark.asyncio
    async def test_app_rate_limit_with_container_error_is_failure(self):
        """If the container genuinely errored, the rate-limit path still fails."""
        client = _Client([
            _Resp(200, {"id": "cid"}),
            _Resp(403, text=_APP_LIMIT_BODY),
            _Resp(200, {"status_code": "ERROR"}),
        ])
        with patch.object(
            sgp,
            "get_settings",
            return_value=_settings(instagram_business_id="ig", facebook_page_access_token="tok"),
        ), patch.object(sgp.httpx, "AsyncClient", return_value=client):
            assert await sgp.publish_to_instagram("https://cdn/x.png", "c") is False

    @pytest.mark.asyncio
    async def test_non_rate_limit_publish_error_returns_false(self):
        """A real publish error (not the app-rate-limit) still fails, no poll."""
        client = _Client([
            _Resp(200, {"id": "cid"}),
            _Resp(400, {"error": {"message": "Invalid media", "code": 100}}, text='{"error":{"code":100}}'),
        ])
        with patch.object(
            sgp,
            "get_settings",
            return_value=_settings(instagram_business_id="ig", facebook_page_access_token="tok"),
        ), patch.object(sgp.httpx, "AsyncClient", return_value=client):
            assert await sgp.publish_to_instagram("https://cdn/x.png", "c") is False
            assert not client.gets  # no status poll for a non-throttle error
