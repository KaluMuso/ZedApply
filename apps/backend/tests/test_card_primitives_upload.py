"""_upload resilience: a transient Supabase Storage blip must not kill the card.

storage3 masks upload transport failures as `UnboundLocalError: 'response'`.
Before the retry, that bubbled up through render_countdown_card and the deadline
reminder fell back to text with no image ("some jobs still have no cards").
"""
from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from app.services import card_primitives as cp


def _supabase(upload_side_effect):
    supabase = MagicMock()
    bucket = MagicMock()
    bucket.upload.side_effect = upload_side_effect
    bucket.get_public_url.return_value = "https://cdn/social-cards/x.png"
    supabase.storage.from_.return_value = bucket
    return supabase, bucket


def test_retries_transient_storage3_unbound_local_then_succeeds():
    # storage3 raises UnboundLocalError when its underlying httpx call fails.
    err = UnboundLocalError("cannot access local variable 'response'")
    supabase, bucket = _supabase([err, err, None])  # fail, fail, succeed
    with patch.object(cp.time, "sleep") as mock_sleep:
        path, url = cp._upload(b"pngbytes", supabase, "countdown")
    assert bucket.upload.call_count == 3
    assert url.endswith("x.png")
    assert path.startswith("countdown/")
    assert mock_sleep.call_count == 2  # slept between the two failed attempts


def test_raises_after_exhausting_attempts():
    err = UnboundLocalError("cannot access local variable 'response'")
    supabase, bucket = _supabase([err, err, err])
    with patch.object(cp.time, "sleep"):
        with pytest.raises(UnboundLocalError):
            cp._upload(b"pngbytes", supabase, "countdown")
    assert bucket.upload.call_count == cp._UPLOAD_ATTEMPTS


def test_duplicate_is_not_an_error():
    """Content-hashed path already present = identical bytes; reuse, don't retry."""
    supabase, bucket = _supabase(Exception("Duplicate resource already exists"))
    with patch.object(cp.time, "sleep") as mock_sleep:
        path, url = cp._upload(b"pngbytes", supabase, "job")
    assert bucket.upload.call_count == 1
    assert mock_sleep.call_count == 0
    assert url.endswith("x.png")
