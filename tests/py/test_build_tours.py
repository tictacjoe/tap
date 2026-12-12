"""Unit tests for build_tours.py (tour Markdown files -> tours/tours.json).

Run with: pytest -q test_build_tours.py
"""
import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))  # so `import build_tours` works from any cwd

import build_tours  # noqa: E402

FIX = ROOT / "tests" / "fixtures"


def test_parse_basic_tour():
    t = build_tours.parse_tour(FIX / "tours" / "basic.md")
    assert t["slug"] == "basic"
    assert t["group"] == "start" and t["order"] == 1 and t["hidden"] is False
    assert t["entry"] == {"tracker": "prosecution", "id": "abrego-garcia-vindictive-prosecution-2025-2026"}
    assert len(t["steps"]) == 3
    assert t["steps"][1]["action"] == {"name": "type-search", "args": ["Abrego Garcia"]}
    assert t["steps"][0]["action"] is None


def test_text_to_html_escapes_and_allows_bold_and_links():
    html = build_tours.parse_tour(FIX / "tours" / "basic.md")["steps"][0]["html"]
    assert "<strong>sourced</strong>" in html
    assert '<a href="about.html" target="_blank" rel="noopener">About</a>' in html
    assert "&lt;script&gt;" in html and "<script>" not in html
    assert html.count("<p>") == 2  # blank line splits paragraphs


def test_javascript_link_is_not_linked():
    # fixture step 3 contains [x](javascript:alert(1))
    html = build_tours.parse_tour(FIX / "tours" / "basic.md")["steps"][2]["html"]
    assert "<a " not in html


@pytest.mark.parametrize("name,line,msg", [
    ("unknown-key.md", 3, "unknown header key 'colour'"),
    ("bad-group.md", 3, "unknown group 'misc'"),
    ("no-title.md", 1, "missing title"),
    ("step-no-target.md", 7, "step 'Search' has no target"),
    ("bad-order.md", 4, "order must be a whole number"),
    ("bad-entry.md", 5, "entry must be tracker/id"),
])
def test_bad_files_raise_with_line(name, line, msg):
    with pytest.raises(build_tours.TourFileError) as e:
        build_tours.parse_tour(FIX / "tours-bad" / name)
    assert e.value.line == line and msg in str(e.value)
    assert str(e.value).startswith(f"{e.value.path}:{line}: ")


def test_explanations():
    ex = build_tours.parse_explanations(FIX / "tours" / "explanations.md")
    assert ex["entry-status"]["tour"] == "basic"
    assert ex["search-box"]["tour"] is None


def test_build_sorts_and_check_detects_stale(tmp_path):
    shutil.copytree(FIX / "tours", tmp_path / "tours")
    build_tours.write(tmp_path / "tours")
    assert build_tours.is_fresh(tmp_path / "tours")
    (tmp_path / "tours" / "basic.md").write_text((tmp_path / "tours" / "basic.md").read_text() + "\nMore.\n")
    assert not build_tours.is_fresh(tmp_path / "tours")


def test_build_orders_by_group_then_order_then_slug(tmp_path):
    d = tmp_path / "tours"
    d.mkdir()
    tpl = "title: {s}\ngoal: g\ngroup: {g}\norder: {o}\n\n## S\ntarget: none\nText.\n"
    for slug, g, o in [("z", "start", 1), ("a", "reading", 1), ("m", "start", 1), ("b", "start", 0)]:
        (d / f"{slug}.md").write_text(tpl.format(s=slug, g=g, o=o))
    assert [t["slug"] for t in build_tours.build(d)["tours"]] == ["b", "m", "z", "a"]
    assert build_tours.build(d)["explanations"] == {}  # no explanations.md


def test_cli_check_exit_codes(tmp_path):
    import subprocess
    shutil.copytree(FIX / "tours", tmp_path / "tours")
    cmd = [sys.executable, str(ROOT / "build_tours.py"), "--tours", str(tmp_path / "tours")]
    stale = subprocess.run(cmd + ["--check"], capture_output=True, text=True)
    assert stale.returncode == 1 and "tours.json is out of date" in stale.stdout
    assert subprocess.run(cmd, capture_output=True, text=True).returncode == 0
    assert subprocess.run(cmd + ["--check"], capture_output=True, text=True).returncode == 0


# --------------------------------------------- published_problems / publish

def _fake_site(tmp_path, entries):
    """A site dir whose data/prosecution.json holds `entries`."""
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "prosecution.json").write_text(json.dumps(entries))
    return tmp_path


def _tour_data(target="entry"):
    return {"tours": [{"slug": "getting-started",
                       "entry": {"tracker": "prosecution", "id": "e1"},
                       "steps": [{"target": "search"}, {"target": target}]}]}


def test_published_problems_missing_entry(tmp_path):
    site = _fake_site(tmp_path, [{"id": "other"}])
    out = build_tours.published_problems(site, _tour_data())
    assert len(out) == 1 and "is not published" in out[0]
    assert "entry prosecution/e1" in out[0]


def test_published_problems_bad_fact_path(tmp_path):
    site = _fake_site(tmp_path, [{"id": "e1", "key_events": [{"a": 1}]}])
    out = build_tours.published_problems(site, _tour_data("fact:key_events/99"))
    assert len(out) == 1 and "key_events/99" in out[0]


def test_published_problems_clean(tmp_path):
    site = _fake_site(tmp_path, [{"id": "e1", "key_events": [{"a": 1}], "glance": {"k": 1}}])
    assert build_tours.published_problems(site, _tour_data("fact:key_events/0")) == []
    assert build_tours.published_problems(site, _tour_data("fact:glance/k")) == []


def test_publish_warns_but_succeeds(tmp_path, capsys):
    import publish
    shutil.copytree(FIX / "tours", tmp_path / "tours")
    (tmp_path / "tours" / "bad.md").write_text("bogus: 1\n")
    publish.publish_tours(tmp_path, dry_run=False)  # must not raise
    assert "WARNING:" in capsys.readouterr().out


def test_publish_tours_survives_unexpected_error(tmp_path, capsys, monkeypatch):
    import publish
    shutil.copytree(FIX / "tours", tmp_path / "tours")
    def boom(site, data):
        raise KeyError("boom")
    monkeypatch.setattr(build_tours, "published_problems", boom)
    publish.publish_tours(tmp_path, dry_run=False)  # must not raise
    assert "WARNING: tours check failed" in capsys.readouterr().out


def test_publish_tours_dry_run_writes_nothing(tmp_path, capsys):
    import publish
    shutil.copytree(FIX / "tours", tmp_path / "tours")
    publish.publish_tours(tmp_path, dry_run=True)
    assert not (tmp_path / "tours" / "tours.json").exists()
    assert "tours built" in capsys.readouterr().out


# ------------------------------------------- final review fixes (2026-12-08)

@pytest.mark.parametrize("url", [
    "\x01javascript:alert(1)",   # control char before the scheme (browsers strip it)
    "\x7fjavascript:alert(1)",
    "java\tscript:alert(1)",     # a tab inside the scheme
    " javascript:alert(1)",      # leading space
    "JaVaScRiPt:alert(1)",
    "//evil.example/x",          # protocol-relative: another host
    "data:text/html,hi",
    "mailto:x@example.com",      # any scheme but http(s)
])
def test_unsafe_urls_are_not_linked(url):
    # I2: an allowlist, not a scheme blocklist.
    assert build_tours._safe_url(url) is False
    assert "<a " not in build_tours.text_to_html(f"See [x]({url}).")


@pytest.mark.parametrize("url", [
    "https://example.com/a?b=1", "http://example.com", "about.html",
    "/tap/about.html", "docs/x.md#part", "index.html?tour=getting-started",
])
def test_safe_urls_are_linked(url):
    assert build_tours._safe_url(url) is True
    assert '<a href="' in build_tours.text_to_html(f"See [x]({url}).")


def test_explanation_tour_must_exist(tmp_path):
    # M4: an explanation's `tour:` must name a real tour slug, reported with
    # the file and line of the `tour:` line.
    shutil.copytree(FIX / "tours", tmp_path / "tours")
    ex = tmp_path / "tours" / "explanations.md"
    ex.write_text(ex.read_text().replace("tour: basic", "tour: no-such-tour"))
    with pytest.raises(build_tours.TourFileError) as e:
        build_tours.build(tmp_path / "tours")
    assert e.value.path == ex and e.value.line == 3
    assert "unknown tour 'no-such-tour'" in str(e.value)


def test_published_problems_unknown_tracker(tmp_path):
    # M6: a tracker that is not one of TRACKER_FILES gets its own message.
    site = _fake_site(tmp_path, [{"id": "e1"}])
    data = _tour_data()
    data["tours"][0]["entry"]["tracker"] = "nosuch"
    out = build_tours.published_problems(site, data)
    assert out == ["tour getting-started step 1: tracker 'nosuch' is not a curated tracker"]


def test_trackers_group_orders_after_finding(tmp_path):
    d = tmp_path / "tours"
    d.mkdir()
    tpl = "title: {s}\ngoal: g\ngroup: {g}\norder: 1\n\n## S\ntarget: none\nText.\n"
    for slug, g in [("a", "using"), ("b", "trackers"), ("c", "finding")]:
        (d / f"{slug}.md").write_text(tpl.format(s=slug, g=g))
    assert [t["slug"] for t in build_tours.build(d)["tours"]] == ["c", "b", "a"]


# ------------------------------- entry switch inside one tour (2026-12-09)

def _write_tour(tmp_path, body):
    p = tmp_path / "t.md"
    p.write_text("title: T\ngoal: G\ngroup: reading\norder: 1\n"
                 "entry: prosecution/e1\n\n" + body)
    return p


def test_open_entry_with_arg_sets_step_entry(tmp_path):
    # Steps before the switch carry no entry; the switch step and every
    # step after it carry the switched-to entry.
    p = _write_tour(tmp_path,
                    "## A\ntarget: entry\naction: open-entry\n\nx\n\n"
                    "## B\ntarget: entry\naction: open-entry deregulation/e2\n\nx\n\n"
                    "## C\ntarget: sources\naction: scroll-to\n\nx\n")
    steps = build_tours.parse_tour(p)["steps"]
    assert "entry" not in steps[0]
    assert steps[1]["entry"] == {"tracker": "deregulation", "id": "e2"}
    assert steps[2]["entry"] == {"tracker": "deregulation", "id": "e2"}


def test_open_entry_bad_arg_is_an_error(tmp_path):
    p = _write_tour(tmp_path, "## A\ntarget: entry\naction: open-entry nope\n\nx\n")
    with pytest.raises(build_tours.TourFileError) as e:
        build_tours.parse_tour(p)
    assert "open-entry needs tracker/id" in str(e.value)


def test_published_problems_checks_switched_entry(tmp_path):
    # A switched-to entry that is not published is reported at the step
    # that switches to it; its facts are checked against it, not the header.
    site = _fake_site(tmp_path, [{"id": "e1"}, {"id": "e2", "glance": {"k": 1}}])
    data = {"tours": [{"slug": "s", "entry": {"tracker": "prosecution", "id": "e1"},
                       "steps": [{"target": "entry"},
                                 {"target": "entry", "entry": {"tracker": "prosecution", "id": "e2"}},
                                 {"target": "fact:glance/k", "entry": {"tracker": "prosecution", "id": "e2"}},
                                 {"target": "entry", "entry": {"tracker": "prosecution", "id": "gone"}},
                                 {"target": "sources", "entry": {"tracker": "prosecution", "id": "gone"}}]}]}
    out = build_tours.published_problems(site, data)
    assert out == ["tour s step 4: entry prosecution/gone is not published"]
