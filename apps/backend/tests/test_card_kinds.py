"""Per-opportunity-type resolution + the card variations it drives."""
from app.services.card_kinds import kind_label, kind_of
from app.services.job_card_renderer import _CTA_BY_KIND, _render_png
from app.services.card_themes import resolve_card_theme


def test_kind_of_from_explicit_and_category():
    assert kind_of({"kind": "tender"}) == "tender"
    assert kind_of({"category": "Tender"}) == "tender"
    assert kind_of({"category": "Youth Grant 2026"}) == "grant"
    assert kind_of({"category": "1 DAY LEFT"}) == "countdown"
    assert kind_of({"category": "New Job"}) == "job"
    assert kind_of({}) == "job"


def test_kind_label_prefers_specific_category():
    # A generic marker is upgraded to the rich per-kind label...
    assert kind_label({"category": "New Job", "kind": "job"}) == "NEW JOB"
    assert kind_label({"kind": "tender"}) == "TENDER"
    # ...but a specific countdown category is kept verbatim.
    assert kind_label({"category": "1 DAY LEFT", "kind": "countdown"}) == "1 DAY LEFT"


def test_cta_differs_by_kind():
    assert _CTA_BY_KIND["tender"] != _CTA_BY_KIND["job"]
    assert "tender" in _CTA_BY_KIND["tender"].lower()
    assert "grant" in _CTA_BY_KIND["grant"].lower()


def test_type_emblem_changes_the_render():
    base = {"title": "Supply of Goods", "company": "ZPPA"}
    job = _render_png({**base, "kind": "job"}, resolve_card_theme(base, dark=False))
    tender = _render_png({**base, "kind": "tender"}, resolve_card_theme(base, dark=False))
    assert job[:8] == b"\x89PNG\r\n\x1a\n"
    # Different emblem + pill label + CTA => different pixels.
    assert job != tender
