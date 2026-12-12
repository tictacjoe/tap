"""Publish guard (tap-data spec 2026-10-17-tap-trump-family-phase-b-design.md sec-7)."""
import json
import subprocess
import sys
from pathlib import Path

import hidden_trackers
import publish

SITE = Path(__file__).parents[2]

INDEX_HIDDEN = """const TRACKERS = {
  govservices: {
    label: "x",
  },
  trumpfamily: {
    label: "Trump Family",
    hidden: true,
  },
};
"""


def test_parser_reads_hidden_flags(tmp_path):
    p = tmp_path / "index.html"
    p.write_text(INDEX_HIDDEN)
    assert hidden_trackers.site_hidden_trackers(p) == {"trumpfamily"}
    p.write_text(INDEX_HIDDEN.replace("    hidden: true,\n", ""))
    assert hidden_trackers.site_hidden_trackers(p) == set()


def _working(tmp_path, moved):
    w = tmp_path / "working"
    (w / "tracker").mkdir(parents=True)
    (w / "tracker/moved_ids.json").write_text(json.dumps(moved))
    return w


def test_moved_targets_hidden(tmp_path):
    site = tmp_path / "site"
    site.mkdir()
    (site / "index.html").write_text(INDEX_HIDDEN)
    w = _working(tmp_path, {"m1": {"from": "prosecution", "to": "trumpfamily", "date": "2026-10-20"}})
    assert publish.moved_targets_hidden(w, site) == {"trumpfamily"}
    assert publish.moved_targets_hidden(_working(tmp_path / "b", {}), site) == set()
    (site / "index.html").write_text(INDEX_HIDDEN.replace("    hidden: true,\n", ""))
    assert publish.moved_targets_hidden(w, site) == set()


def test_real_index_matches_sync_parser():
    assert hidden_trackers.site_hidden_trackers(SITE / "index.html") == set()  # DAI public since its Phase B cutover (2026-10-19)


def test_moved_targets_hidden_gsr_origin(tmp_path):
    # DAI Phase B: a GSR-origin move into hidden DAI still holds publishing.
    w = _working(tmp_path, {"g2": {"from": "government-services", "to": "dai", "date": "2026-10-18"}})
    site = tmp_path / "site"
    site.mkdir()
    (site / "index.html").write_text("const TRACKERS = {\n  dai: {\n    hidden: true,\n  },\n};\n")
    assert publish.moved_targets_hidden(w, site) == {"dai"}


def test_moved_targets_hidden_maps_gsr_target_to_site_key(tmp_path):
    # Retire-OEA: moved_ids records `to` as the tap-data name ("government-services");
    # hidden-tracker detection reads site keys ("govservices").
    w = _working(tmp_path, {"n1": {"from": "oea", "to": "government-services", "date": "2026-11-19"}})
    site = tmp_path / "site"
    site.mkdir()
    (site / "index.html").write_text("const TRACKERS = {\n  govservices: {\n    hidden: true,\n  },\n};\n")
    assert publish.moved_targets_hidden(w, site) == {"govservices"}
    (site / "index.html").write_text("const TRACKERS = {\n  govservices: {\n  },\n};\n")
    assert publish.moved_targets_hidden(w, site) == set()
