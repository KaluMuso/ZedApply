"""waha_send_image must send a clean URL + media metadata (fixes the 422).

The supabase get_public_url quirk appended a trailing '?' which WAHA's URL
validator rejected with 422 Unprocessable Entity, so channel card images never
sent. This pins the strip + the documented mimetype/filename fields.
"""
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.notification_queue import waha_client


class _Resp:
    status_code = 200

    def raise_for_status(self):
        return None

    def json(self):
        return {"id": "wamid.X"}


class _Client:
    def __init__(self):
        self.posted_json = None

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def post(self, url, json=None, headers=None, timeout=None):
        self.posted_json = json
        return _Resp()


@pytest.mark.asyncio
async def test_send_image_strips_trailing_question_mark_and_sets_mimetype():
    client = _Client()
    settings = MagicMock(
        waha_api_url="http://waha:3000", waha_api_key="k", waha_session_name="default"
    )
    with patch.object(waha_client.httpx, "AsyncClient", return_value=client):
        await waha_client.waha_send_image(
            chat_id="123@newsletter",
            image_url="https://cdn/social-cards/x.png?",
            caption="hi",
            settings=settings,
        )
    file_obj = client.posted_json["file"]
    assert file_obj["url"] == "https://cdn/social-cards/x.png"  # trailing ? stripped
    assert file_obj["mimetype"] == "image/png"
    assert file_obj["filename"] == "card.png"
