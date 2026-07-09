"""ZAQA ribbon on the branded Pillow card + field passthrough."""
from app.services.job_card_renderer import _render_png, _truthy
from app.services.job_social_card import build_job_card_fields


def test_truthy_accepts_bool_and_strings():
    assert _truthy(True) and _truthy("true") and _truthy("1") and _truthy("yes")
    assert not _truthy(False) and not _truthy("") and not _truthy(None) and not _truthy("no")


def test_build_fields_sets_requires_zaqa_flag():
    assert build_job_card_fields({"id": "j1", "title": "X", "requires_zaqa": True})[
        "requires_zaqa"
    ] == "true"
    assert build_job_card_fields({"id": "j1", "title": "X"})["requires_zaqa"] == ""


def test_ribbon_changes_the_rendered_png():
    base = {"title": "Registered Nurse", "company": "MoH", "category": "New Job"}
    without = _render_png(dict(base))
    with_ribbon = _render_png({**base, "requires_zaqa": "true"})
    # Both are valid PNGs; the ribbon meaningfully changes the pixels.
    assert without[:8] == b"\x89PNG\r\n\x1a\n"
    assert with_ribbon[:8] == b"\x89PNG\r\n\x1a\n"
    assert without != with_ribbon
