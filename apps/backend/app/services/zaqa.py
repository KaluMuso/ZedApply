"""ZAQA (Zambia Qualifications Authority) requirement detection.

Some Zambian job/tender notices require candidates to hold a ZAQA verification
certificate (common for foreign-earned qualifications and regulated
professions). We surface this as a ribbon on the site + social cards so seekers
don't waste an application. Detection is deterministic keyword matching over the
posting text — "ZAQA" is an unambiguous acronym, so this is precise and free,
and it runs on EVERY ingest path (not just the ones with an LLM prompt field).
The extraction LLMs also emit a requires_zaqa hint; callers OR the two.
"""
from __future__ import annotations

import re

# \bzaqa\b catches "ZAQA", "ZAQA-verified", "evaluated by ZAQA", etc. The
# full-name alternative catches spelled-out mentions that omit the acronym.
_ZAQA_RE = re.compile(
    r"\bzaqa\b|zambia\s+qualifications?\s+authority",
    re.IGNORECASE,
)


def mentions_zaqa(*texts: object) -> bool:
    """True when any provided text references a ZAQA requirement.

    Accepts strings, lists of strings (e.g. requirements/qualifications), and
    None — anything else is stringified. Cheap enough to call inline at ingest.
    """
    for text in texts:
        if not text:
            continue
        if isinstance(text, (list, tuple, set)):
            blob = " ".join(str(t) for t in text if t)
        else:
            blob = str(text)
        if _ZAQA_RE.search(blob):
            return True
    return False
