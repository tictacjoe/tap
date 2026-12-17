"""about.html's tracker table and any tracker counts must stay true.

History: the TFS Phase B cutover review (2026-10-17) found the page still
counting Trump Family as hidden, and by 2026-12-13 it said "Six trackers"
and "three areas" while leaving Ask TAP out of the table. The
2026-12-13 trust-first rewrite dropped the count sentences, so these tests
now check the table itself and any count that comes back.
"""
import re
from pathlib import Path

ABOUT = (Path(__file__).parents[2] / "about.html").read_text(encoding="utf-8")
WORDS = {"three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8}

# Every public tab on the site (seven since Claim-checks, now Ask TAP, was renamed from
# User Topics, 2026-12-10).
TRACKERS = {
    "Corporate Deregulation",
    "Cabinet-Level Accountability",
    "Government Service Redirection",
    "Trump Family",
    "DHS and ICE",
    "Ask TAP",
    "Reporting",
}
# The two lighter trackers; every other row is curated.
NOT_CURATED = {"Ask TAP", "Reporting"}


def _table_rows():
    return re.findall(r"<tr><td>([^<]+)</td>", ABOUT)


def test_table_lists_every_tracker_once():
    rows = _table_rows()
    assert sorted(rows) == sorted(TRACKERS)


def test_any_stated_tracker_count_matches_table():
    # e.g. "Seven trackers" -- optional now, but must be right if present.
    for word in re.findall(r"\b(" + "|".join(WORDS) + r")\s+trackers\b", ABOUT, re.I):
        assert WORDS[word.lower()] == len(_table_rows()), word


def test_any_stated_curated_count_matches_table():
    curated = len([r for r in _table_rows() if r not in NOT_CURATED])
    for word in re.findall(r"\b(" + "|".join(WORDS) + r")\s+curated\s+trackers", ABOUT, re.I):
        assert WORDS[word.lower()] == curated, word


def test_no_first_person_voice():
    # The page speaks for the project, not one person (Joe, 2026-12-13).
    main = re.search(r"<main>(.*?)</main>", ABOUT, re.S).group(1)
    text = re.sub(r"<[^>]+>", " ", main)
    assert not re.search(r"\b(I|I'm|I've|me|my)\b", text), "first-person wording on About"


def test_index_share_card_tracker_count():
    """The link-preview text (og/twitter description in index.html) must
    count every public tab. It said "six trackers" until 2026-12-17."""
    index = (Path(__file__).parents[2] / "index.html").read_text(encoding="utf-8")
    counts = re.findall(r"across (" + "|".join(WORDS) + r") trackers", index, re.I)
    assert counts, "share-card description lost its tracker count"
    for word in counts:
        assert WORDS.get(word.lower()) == len(TRACKERS), word
