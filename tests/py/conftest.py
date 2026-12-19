"""Shared setup for tap-site's Python tests (moved here from the repo root
2026-12-12). Puts the site root on sys.path so tests can `import publish`,
`import build_tours` and the other root-level modules."""
import pathlib
import sys

SITE_ROOT = pathlib.Path(__file__).resolve().parents[2]
if str(SITE_ROOT) not in sys.path:
    sys.path.insert(0, str(SITE_ROOT))


import json

import pytest


@pytest.fixture(scope="session")
def triageable_ids():
    """Reporting item ids that still draw a Triage button: everything but
    "promoted" and "queued" (buildReportingTriageHtml in index.html).
    Browser tests that click Triage pick their card from this set, since
    the newest card in the real data is often already promoted
    (2026-12-19: the first card was promoted and two tests timed out)."""
    days = json.loads((SITE_ROOT / "data" / "tracker.json").read_text(encoding="utf-8"))
    return sorted(
        e["id"] for day in days for e in day.get("entries", [])
        if e.get("id") and e.get("triage_status") not in ("promoted", "queued")
    )


# In-page script: the first rendered card under the given selector whose
# data-entry-id is triageable. Use with page.evaluate(FIRST_TRIAGEABLE_JS, [selector, ids]).
FIRST_TRIAGEABLE_JS = """([sel, ids]) => {
    const ok = new Set(ids);
    const card = [...document.querySelectorAll(sel)].find(c => ok.has(c.dataset.entryId));
    return card ? card.dataset.entryId : null;
}"""


@pytest.fixture(scope="session")
def first_triageable(triageable_ids):
    """first_triageable(page, selector) -> id of the first rendered card
    under `selector` that shows a Triage button; skips if none is rendered."""
    def find(page, selector):
        found = page.evaluate(FIRST_TRIAGEABLE_JS, [selector, triageable_ids])
        if not found:
            pytest.skip("no triageable Reporting card rendered")
        return found
    return find
