"""ZAQA requirement detection: precise acronym + full-name matching."""
from app.services.zaqa import mentions_zaqa


def test_detects_acronym_word_boundary():
    assert mentions_zaqa("Foreign degrees must be ZAQA verified.")
    assert mentions_zaqa("Applicants require a ZAQA certificate")
    assert mentions_zaqa("Qualifications evaluated by ZAQA before shortlisting")


def test_detects_full_name():
    assert mentions_zaqa("verified by the Zambia Qualifications Authority")
    assert mentions_zaqa("Zambia Qualification Authority evaluation required")


def test_scans_lists_and_multiple_fields():
    assert mentions_zaqa("Registered Nurse", ["Degree in Nursing", "ZAQA certificate"])
    assert mentions_zaqa(None, "", ["diploma", "zaqa"])


def test_no_false_positive_on_unrelated_text():
    assert not mentions_zaqa("Plaza Bazaar cashier role in Lusaka")
    assert not mentions_zaqa("Software Engineer", ["python", "django"], None)
    assert not mentions_zaqa()
    assert not mentions_zaqa("", None, [])
