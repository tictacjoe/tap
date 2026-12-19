#!/usr/bin/env python3
"""
publish.py

Copies data from the PRIVATE working repo (~/gjoe/tap-data/) into the
PUBLIC site repo's data/ folder, applying an exclude list so nothing
gets published until you've deliberately decided it's ready.

This does NOT commit or push anything -- it only writes files into the
site repo's working directory. You review with `git diff` in the site
repo and commit/push yourself. That review step is the actual safety
net; this script is just the copy-and-filter mechanism.

Directory assumptions (override with flags if yours differ):
  Working repo:  ~/gjoe/tap-data/
    prosecution/cabinet-level/*.json
    deregulation/entries/*.json
    government-services/entries/*.json
    trumpfamily/entries/*.json
    dai/entries/*.json
    tracker/moved_ids.json
    community-topics/entries/*.json
    tracker/output/posts.json

  Site repo:     ~/gjoe/tap-site/
    data/prosecution.json
    data/deregulation.json
    data/government-services.json
    data/trumpfamily.json
    data/dai.json
    data/moved-ids.json
    data/illegality.json
    data/community-topics.json
    data/tracker.json
    publish_exclude.txt   <- entry IDs to exclude, one per line, '#' for comments

Usage:
  python3 publish.py
  python3 publish.py --working ~/gjoe/tap-data --site ~/gjoe/tap-site
  python3 publish.py --dry-run
"""

import importlib
import json
import re
import unicodedata
import shutil
import subprocess
import sys
import argparse
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hidden_trackers  # noqa: E402
import feed  # noqa: E402  (feed.xml RSS builder)
import build_tours  # noqa: E402  (tours/tours.json builder)


def load_exclude_list(site_dir: Path) -> set:
    exclude_file = site_dir / "publish_exclude.txt"
    if not exclude_file.exists():
        return set()
    excluded = set()
    for line in exclude_file.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            excluded.add(line)
    return excluded


_BRIEF_CHECK_RE = re.compile(r"\d{4}-\d{2}-\d{2}")


def brief_check_date(value):
    """`value` when it is a real calendar date written YYYY-MM-DD, else
    None (never raises). Used for the `_min_mode` marker a light update
    sets during minimal mode."""
    if not isinstance(value, str) or not _BRIEF_CHECK_RE.fullmatch(value):
        return None
    try:
        date.fromisoformat(value)
    except ValueError:
        return None
    return value


def strip_internal_fields(entry: dict) -> dict:
    """Working-repo entries can carry underscore-prefixed top-level
    fields (e.g. `_leaner_pass`) for internal editorial tracking --
    never meant for the public site. Strip any such key before
    publishing.

    One public field is derived from an underscore field: a valid
    `_min_mode` date publishes as `brief_check`, which the site shows as
    a "brief check" tag on the entry's freshness line (spec:
    docs/superpowers/specs/2026-12-19-brief-check-tag-design.md in
    tap-data). Any `brief_check` already in the source is dropped, so
    only the marker can produce the tag."""
    out = {k: v for k, v in entry.items()
           if not k.startswith("_") and k != "brief_check"}
    brief = brief_check_date(entry.get("_min_mode"))
    if brief:
        out["brief_check"] = brief
    return out


# A leading YYYY, YYYY-MM or YYYY-MM-DD, not followed by more digits or a
# dash (so "20250101" and "2025-1-5" don't half-match).
_STARTED_RE = re.compile(r"^\s*(\d{4}(?:-\d{2}(?:-\d{2})?)?)(?![\d-])")


def started_date(date_of_action):
    """The leading date of an entry's free-text `date_of_action`, as
    written ("2025-03 (ICE arrests ...) through ..." -> "2025-03"), or
    None when it doesn't start with one ("Early 2025", missing, not a
    string). Published as `started` for the cards redesign's Started sort
    (spec: docs/superpowers/specs/2026-12-02-cards-redesign-design.md in
    tap-data)."""
    if not isinstance(date_of_action, str):
        return None
    m = _STARTED_RE.match(date_of_action)
    return m.group(1) if m else None


def responsible_slug(display: str) -> str:
    """URL slug for a responsible name: accents dropped, lowercased, each
    run of non [a-z0-9] becomes one '-', ends trimmed."""
    ascii_text = unicodedata.normalize("NFKD", display).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", ascii_text.lower()).strip("-")


def responsible_names_payload(names: dict, used: set) -> dict:
    """{slug: {display, kind, sort, role}} for the used displays only
    (role "" for agencies and empty roles). Raises ValueError naming both
    displays when two used names share a slug."""
    payload = {}
    owner = {}
    for display in sorted(used):
        slug = responsible_slug(display)
        if slug in owner:
            raise ValueError(f"responsible slug collision {slug!r}: {owner[slug]!r} and {display!r}")
        owner[slug] = display
        info = names[display]
        payload[slug] = {"display": display, "kind": info["kind"], "sort": info["sort"],
                         "role": (info.get("role") or "").strip()}
    return payload


def publish_json_entries(source_dir: Path, dest_file: Path, excluded_ids: set,
                          dry_run: bool = False, check_glance=None,
                          update_markers=None, timeline_fields=(),
                          published_stems=None, check_responsible=None,
                          used_responsible=None, check_at_issue=None,
                          check_court_outcome=None) -> tuple:
    """Read all *.json files in source_dir, exclude by FILENAME (stem,
    no .json extension) -- not a schema field, since prosecution and
    deregulation don't share a consistent id-field name (prosecution
    uses 'official', a full descriptive string; deregulation uses a
    clean 'id' slug). Filenames are consistent and visible via `ls`,
    so that's the exclude-list key for both. Write a single combined
    JSON array to dest_file. Returns (included, excluded_count).

    check_glance, when given, is called with each entry's glance block;
    a block with problems is stripped (the entry itself is still
    published) and a WARNING is printed, so a malformed block can never
    reach the site. check_responsible (from load_responsible_checker)
    guards the `responsible` field the same way.

    update_markers, when given (the module from load_update_markers),
    builds each entry's `timeline` object from the text fields named in
    timeline_fields and adds it next to the untouched prose. `timeline`
    is a reserved key: one already present in a source entry is dropped
    with a WARNING.

    published_stems, when given (a set), gets the filename stem of every
    entry written, so callers know the published ids without re-reading.

    Every kept `responsible` item gets a `slug` derived from its display
    (responsible_slug), overwriting any authored one. used_responsible,
    when given (a set), collects the display of every such item."""
    files = sorted(source_dir.glob("*.json"))
    included = []
    excluded_count = 0

    for f in files:
        if f.stem in excluded_ids:
            excluded_count += 1
            print(f"    excluded: {f.stem}")
            continue
        with open(f) as fh:
            data = json.load(fh)
        published = strip_internal_fields(data)
        if check_responsible is not None and "responsible" in published:
            problems = check_responsible(published["responsible"])
            if problems:
                print(f"    WARNING: malformed responsible stripped from {f.stem}: {'; '.join(problems)}")
                del published["responsible"]
        # at_issue (2026-12-03): the card's drafted concern line; a bad
        # value is stripped the same way, so the entry still publishes.
        if check_at_issue is not None and "at_issue" in published:
            problems = check_at_issue(published["at_issue"])
            if problems:
                print(f"    WARNING: malformed at_issue stripped from {f.stem}: {'; '.join(problems)}")
                del published["at_issue"]
        # court_outcome (2026-12-04): a bad value is stripped the same way,
        # so the site falls back to the generic caveat.
        if check_court_outcome is not None and "court_outcome" in published:
            problems = check_court_outcome(published["court_outcome"])
            if problems:
                print(f"    WARNING: malformed court_outcome stripped from {f.stem}: {'; '.join(problems)}")
                del published["court_outcome"]
        for item in published.get("responsible") or []:
            item["slug"] = responsible_slug(item["display"])
            if used_responsible is not None:
                used_responsible.add(item["display"])
        if check_glance is not None and "glance" in published:
            problems = check_glance(published["glance"])
            if problems:
                print(f"    WARNING: malformed glance stripped from {f.stem}: {'; '.join(problems)}")
                del published["glance"]
        if update_markers is not None:
            if "timeline" in published:
                print(f"    WARNING: {f.stem} already has a 'timeline' key; overwriting")
                del published["timeline"]
            timeline = update_markers.build_timeline(
                published, timeline_fields,
                warn=lambda message, stem=f.stem: print(f"    WARNING: {stem}: {message}"))
            if timeline:
                published["timeline"] = timeline
        # `started` is reserved: always derived from date_of_action here.
        if "started" in published:
            print(f"    WARNING: {f.stem} already has a 'started' key; overwriting")
            del published["started"]
        started = started_date(published.get("date_of_action"))
        if started is not None:
            published["started"] = started
        included.append(published)
        if published_stems is not None:
            published_stems.add(f.stem)

    if not dry_run:
        dest_file.parent.mkdir(parents=True, exist_ok=True)
        with open(dest_file, "w") as fh:
            json.dump(included, fh, indent=2, ensure_ascii=False)
            fh.write("\n")

    return included, excluded_count


def publish_tracker(source_file: Path, dest_file: Path, dry_run: bool = False,
                    categories_file: Path = None, needs_category=None,
                    candidates_file: Path = None, curated_ids: dict = None) -> int:
    """tracker is already a single combined posts.json -- copied whole,
    no per-entry exclude list applied (it's a scraped archive, not
    individually-authored research claims).

    One field is dropped: each post's `unlabeled_sections` (the parser's
    leftover unmatched text). Nothing public reads it -- not index.html's
    flattenTrackerPosts(), not the TAP MCP connector -- and it was ~25% of
    the file's gzipped size. tap-data's posts.json keeps it. (Lazy-load
    spec phase 1, tap-data docs/superpowers/specs/2026-11-23-site-lazy-load-design.md.)

    categories_file (tap-data tracker/reporting_categories.json, {id: category})
    holds TAP-assigned categories for items the newsletter left without one;
    each listed id gets that category. Ids no longer in posts.json are
    ignored; a missing file changes nothing. (Spec tap-data
    docs/superpowers/specs/2026-12-04-reporting-uncategorized-design.md.)

    needs_category (tap-data tracker/reporting_categories.py's function, via
    load_needs_category): when given, a sidecar value is applied only to an
    entry that has no recognized newsletter category, so the newsletter's own
    category is never overridden (e.g. after a parser fix restores one).

    Entries carrying `duplicate_of` are left out: wtfjht's weekly "Last Week
    in WTF" recaps rerun stories already published from its daily posts, and
    tap-data's tracker/flag_wtfjht_recaps.py marks each rerun with its daily
    twin's id (2026-12-06). A post whose entries were all reruns is left out
    too, so no empty recap shell reaches the site.

    candidates_file (tap-data tracker/output/candidates.json) and curated_ids
    ({entry id: tracker field}, the curated entries published this run): when
    the file exists, each kept Reporting entry gets its triage outcome stamped
    by stamp_triage_outcomes(), and the counts land in LAST_TRIAGE_COUNTS. A
    missing file changes nothing. Returns the number of posts written."""
    for k in LAST_TRIAGE_COUNTS:
        LAST_TRIAGE_COUNTS[k] = 0
    if not source_file.exists():
        print(f"    WARNING: {source_file} not found, skipping tracker")
        return 0
    candidates = None
    if candidates_file is not None and Path(candidates_file).exists():
        with open(candidates_file) as fh:
            candidates = json.load(fh)
    with open(source_file) as fh:
        data = json.load(fh)
    assigned = {}
    if categories_file is not None and Path(categories_file).exists():
        with open(categories_file) as fh:
            assigned = json.load(fh)
    kept_posts = []
    for post in data:
        post.pop("unlabeled_sections", None)
        entries = post.get("entries") or []
        if entries:
            post["entries"] = [e for e in entries if not e.get("duplicate_of")]
            if not post["entries"]:
                continue  # every entry was a recap rerun
        for entry in post.get("entries") or []:
            if entry.get("id") in assigned and (needs_category is None or needs_category(entry)):
                entry["category"] = assigned[entry["id"]]
        kept_posts.append(post)
    data = kept_posts
    if candidates is not None:
        all_entries = [e for post in data for e in (post.get("entries") or [])]
        counts = stamp_triage_outcomes(all_entries, candidates, curated_ids or {})
        LAST_TRIAGE_COUNTS.update(counts)
    if not dry_run:
        dest_file.parent.mkdir(parents=True, exist_ok=True)
        with open(dest_file, "w") as fh:
            json.dump(data, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
    return len(data)


# Counts from the last publish_tracker() call that stamped triage outcomes
# (main() prints them). Mutated in place, never rebound, so importers see it.
LAST_TRIAGE_COUNTS = {"linked": 0, "promoted_unlinked": 0, "declined": 0, "queued": 0}

# Slug-shaped token: lowercase letters, digits and hyphens. "/" and "." are
# not allowed, so a "<dir>/entries/" prefix and a ".json" suffix split off.
_SLUG_TOKEN = re.compile(r"[a-z0-9][a-z0-9-]*[a-z0-9]")
TRIAGE_NOTE_MAX = 160


def resolve_promoted_target(note: str, curated_ids: dict):
    """Returns "<tracker field>/<id>" for the first slug token in `note` that
    is a currently published curated entry id, else None. The field comes from
    curated_ids, i.e. where the entry lives now, not what the note says, so a
    tracker move is handled. First match wins: notes put the target before
    any "distinct from <other-id>". (tap-data spec
    docs/superpowers/specs/2026-12-16-reporting-promoted-callout-design.md)"""
    for m in _SLUG_TOKEN.finditer(note or ""):
        tok = m.group(0)
        if tok in curated_ids:
            return f"{curated_ids[tok]}/{tok}"
    return None


def stamp_triage_outcomes(entries: list, candidates: list, curated_ids: dict) -> dict:
    """Stamps each Reporting entry (in place) with its triage outcome from
    tap-data's candidates.json:
      added / folded         -> triage_status "promoted", plus promoted_to
                                when the note (or, failing that, its cluster
                                representative's note, one hop only) names a
                                published curated entry
      declined               -> triage_status "declined", triage_note = note
                                minus a leading "Declined:", cut to 160 chars
      untriaged / nominated  -> triage_status "queued"
      no candidate record    -> untouched (the site reads it as never triaged)
    Returns counts {linked, promoted_unlinked, declined, queued}. (tap-data spec
    docs/superpowers/specs/2026-12-16-reporting-promoted-callout-design.md)"""
    by_id = {c.get("id"): c for c in candidates if c.get("id")}
    reps = {c["cluster_id"]: c for c in candidates
            if c.get("cluster_id") and c.get("is_representative")}
    counts = {"linked": 0, "promoted_unlinked": 0, "declined": 0, "queued": 0}
    for entry in entries:
        rec = by_id.get(entry.get("id"))
        if rec is None:
            continue
        status = rec.get("status")
        if status in ("added", "folded"):
            target = resolve_promoted_target(rec.get("outcome_note") or "", curated_ids)
            if target is None and rec.get("cluster_id") and not rec.get("is_representative"):
                rep = reps.get(rec["cluster_id"])
                if rep is not None:
                    target = resolve_promoted_target(rep.get("outcome_note") or "", curated_ids)
            if target is not None:
                entry["promoted_to"] = target
                counts["linked"] += 1
            else:
                counts["promoted_unlinked"] += 1
            entry["triage_status"] = "promoted"
        elif status == "declined":
            note = re.sub(r"^\s*Declined:\s*", "", rec.get("outcome_note") or "")
            entry["triage_status"] = "declined"
            entry["triage_note"] = note[:TRIAGE_NOTE_MAX]
            counts["declined"] += 1
        elif status in ("untriaged", "nominated"):
            entry["triage_status"] = "queued"
            counts["queued"] += 1
    return counts


def tracker_module(working: Path, name: str, first: bool = False):
    """Imports module `name` from the working repo's tracker/ folder, so
    publish and the authoring tools share one set of rules. first=True moves
    tracker/ to the front of sys.path even if it is already on it (needed for
    illegality: the repo root's illegality/ data folder would otherwise
    shadow the module as a namespace package)."""
    tracker_dir = str(working / "tracker")
    if first and tracker_dir in sys.path:
        sys.path.remove(tracker_dir)
    if tracker_dir not in sys.path:
        sys.path.insert(0, tracker_dir)
    return importlib.import_module(name)


def load_needs_category(working: Path):
    """needs_category from the working repo's tracker/reporting_categories.py."""
    return tracker_module(working, "reporting_categories").needs_category


def load_glance_checker(working: Path):
    """Imports check_glance from the working repo's tracker/validate_glance.py
    so the publish guard and the authoring tools share one set of rules."""
    return tracker_module(working, "validate_glance").check_glance


def load_responsible_checker(working: Path, names_root: Path = None):
    """A one-argument checker for `responsible` values, built from the
    working repo's tracker/validate_responsible.py and its name list
    (names_root/tracker/responsible_names.json; names_root defaults to
    working). None when the name list doesn't exist yet: no entry can
    carry `responsible` before it does (responsible_batch.py apply needs
    it)."""
    vr = tracker_module(working, "validate_responsible")
    root = Path(names_root) if names_root is not None else working
    if not (root / vr.NAMES_FILE).exists():
        return None
    names = vr.load_names(root)
    return lambda value: vr.check_responsible(value, names)


def load_at_issue_checker(working: Path):
    """check_at_issue from the working repo's tracker/validate_at_issue.py
    (a one-argument checker returning a list of problems), or None when
    that checkout predates the field."""
    if not (working / "tracker" / "validate_at_issue.py").exists():
        return None
    return tracker_module(working, "validate_at_issue").check_at_issue


def load_court_outcome_checker(working: Path):
    """check_court_outcome from the working repo's tracker/validate_at_issue.py,
    or None when that checkout predates the field (2026-12-04)."""
    if not (working / "tracker" / "validate_at_issue.py").exists():
        return None
    return getattr(tracker_module(working, "validate_at_issue"), "check_court_outcome", None)


def load_update_markers(working: Path):
    """Imports update_markers from the working repo's tracker/ folder so
    publish and the tests share one parser (same pattern as
    load_glance_checker)."""
    return tracker_module(working, "update_markers")


CLAIMS_RELATIVE = Path("tracker/output/atomic-claims/claims.json")


def load_claim_checks(working: Path):
    """Imports claim_checks_public from the working repo's tracker/ folder so
    publish and the tests share one mapping and one guard (same pattern as
    load_glance_checker / load_update_markers)."""
    return tracker_module(working, "claim_checks_public")


def publish_claim_checks(module, claims_file: Path, published_entries: list,
                         dest_file: Path, dry_run: bool = False):
    """Write the public check file for the Evidence drawer from the internal
    claims.json, through the module's state mapping and stale guard. Returns the
    report dict, or None (with a WARNING) when claims.json is missing. Only
    entries in published_entries are considered, so an excluded entry can never
    leak a check."""
    if not claims_file.exists():
        print(f"    WARNING: {claims_file} not found, claim-checks.json not written; "
              "any existing data/claim-checks.json is left unchanged and may now be stale")
        return None
    with open(claims_file, encoding="utf-8") as fh:
        claims = json.load(fh)
    entries = {e["id"]: e for e in published_entries if "id" in e}
    public, report = module.build_public_checks(
        claims, entries, warn=lambda message: print(f"    WARNING: {message}"))
    if not dry_run:
        dest_file.parent.mkdir(parents=True, exist_ok=True)
        with open(dest_file, "w", encoding="utf-8") as fh:
            json.dump(public, fh, indent=1, ensure_ascii=False)
            fh.write("\n")
    print(f"  claim checks: {report['published']} published, {report['dropped_stale']} dropped as stale, "
          f"{report['unchecked']} evidence items without a check, {report.get('recheck_notes', 0)} recheck notes (never checked), "
          f"{report['withheld']} withheld for review")
    return report


def load_illegality(working: Path):
    """Imports illegality from the working repo's tracker/ folder (same
    pattern as load_claim_checks). tracker/ must be FIRST on sys.path: the
    repo root also has an illegality/ data directory that would otherwise
    shadow the module as a namespace package."""
    return tracker_module(working, "illegality", first=True)


def illegality_problems(module, working: Path, site=None) -> list:
    """validate() messages for the working repo's illegality/ folder. Builds
    the cross-tracker id index; concerns=None lets validate() ask the site
    (via node, using `site`'s tools/cla_concern_ids.js) only when a
    Cabinet-Level id is filed. A failed concern check (RuntimeError) comes
    back as one message, so the caller reports it like any other problem."""
    import tap_entry_index
    index = tap_entry_index.build_entry_index(tap_entry_index.tracker_dirs_under(working))
    try:
        return module.validate(working, index, site=site)
    except RuntimeError as exc:
        return [str(exc)]


def publish_illegality(module, working: Path, dest_file: Path, published_ids: set,
                       excluded_ids: set, dry_run: bool = False, problems=None,
                       site=None) -> dict:
    """Write data/illegality.json: laws, the filed violations of published
    entries, and screening progress. Only ids in published_ids are listed; a
    filed id in excluded_ids is withheld and counted in `omitted`. Any
    validate() message is fatal (ERROR, exit 1) -- or a WARNING on a dry run.
    `problems` lets main() pass messages it already checked up front."""
    if problems is None:
        problems = illegality_problems(module, working, site)
    for msg in problems:
        print(f"{'WARNING' if dry_run else 'ERROR'}: illegality: {msg}")
    if problems and not dry_run:
        sys.exit(1)

    files = module.load_files(working)
    # .get + list check: on a dry run a malformed file (already reported as a
    # WARNING) is skipped rather than crashing the run.
    entries = {fid: data.get("violations") for fid, data in sorted(files.items())
               if fid in published_ids and isinstance(data.get("violations"), list)}
    omitted = sum(1 for fid in files if fid in excluded_ids and fid not in published_ids)
    screened = len(module.screened_ids(working) & published_ids)
    out = {"version": 1, "laws": module.load_laws(working), "entries": entries,
           "progress": {"screened": screened, "total": len(published_ids)}}
    if not dry_run:
        dest_file.parent.mkdir(parents=True, exist_ok=True)
        dest_file.write_text(json.dumps(out, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
                             encoding="utf-8")
    return {"listed": len(entries), "screened": screened,
            "total": len(published_ids), "omitted": omitted}


# tap-data tracker/moved_ids.json records `from`/`to` as tap-data names;
# the site and its links use site keys. This is the one place they are
# mapped: publish writes data/moved-ids.json in site keys, so index.html
# reads them as-is. Names not listed (prosecution, trumpfamily, dai, a
# retired "oea") are already the same in both.
MOVED_SITE_KEYS = {"government-services": "govservices", "cla": "prosecution"}


def moved_to_site_keys(moved):
    """moved_ids.json content with `from`/`to` mapped to site keys."""
    return {entry_id: {**info, **{k: MOVED_SITE_KEYS.get(info[k], info[k]) for k in ("from", "to") if k in info}}
            for entry_id, info in moved.items()}


def moved_targets_hidden(working, site):
    """Move targets (tap-data tracker/moved_ids.json) still hidden on the
    site: publishing then would drop moved entries from their old tab before
    the new tab is visible (Phase B spec sec-7)."""
    path = Path(working) / "tracker" / "moved_ids.json"
    if not path.exists():
        return set()
    targets = {info["to"] for info in moved_to_site_keys(json.loads(path.read_text(encoding="utf-8"))).values()}
    return targets & hidden_trackers.site_hidden_trackers(Path(site) / "index.html")


# Data files of retired trackers. Other Executive Actions (OEA) was retired
# 2026-11-19; its entries moved to GSR and CLA (tap-data tracker/moved_ids.json).
RETIRED_OUTPUTS = ("oea.json",)


def remove_retired_outputs(site, dry_run: bool = False) -> list:
    """Delete any retired tracker's leftover data file; return the names removed
    (on a dry run, the names that would be removed, nothing deleted)."""
    removed = []
    for name in RETIRED_OUTPUTS:
        path = Path(site) / "data" / name
        if path.exists():
            if not dry_run:
                path.unlink()
            removed.append(name)
    return removed


def load_minimal_mode(working: Path):
    """{"since": "YYYY-MM-DD"} when tap-data's tracker/minimal-mode.json
    says minimal mode is on, else None. Never raises: a missing or malformed
    file counts as off (tap-data spec 2026-12-19-minimal-mode-design.md)."""
    try:
        data = json.loads((Path(working) / "tracker" / "minimal-mode.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or data.get("on") is not True or not isinstance(data.get("since"), str):
        return None
    return {"since": data["since"]}


def write_site_meta(dest_file: Path, today: date, dry_run: bool = False, minimal_mode=None) -> dict:
    """Write {"updated": "YYYY-MM-DD"} so the page can show a site update date,
    plus "minimal_mode": {"since": ...} while minimal mode is on (the page
    then shows its notice and hides the intake buttons)."""
    meta = {"updated": today.isoformat()}
    if minimal_mode is not None:
        meta["minimal_mode"] = minimal_mode
    if not dry_run:
        dest_file.parent.mkdir(parents=True, exist_ok=True)
        dest_file.write_text(json.dumps(meta))
    return meta


# Site tracker key -> its file under data/ and data/index/ (as INDEX_FILES in
# tools/build_index.js).
INDEX_FILES = {
    "prosecution": "prosecution.json",
    "deregulation": "deregulation.json",
    "govservices": "government-services.json",
    "trumpfamily": "trumpfamily.json",
    "dai": "dai.json",
}


def remove_index_files(site: Path, keys) -> None:
    """Delete data/index/<file> for each tracker key, so the site loads that
    tracker's full file instead of an index that may be stale."""
    for key in keys:
        dest = site / "data" / "index" / INDEX_FILES[key]
        if dest.exists():
            dest.unlink()
            print(f"  removed data/index/{INDEX_FILES[key]} (the site loads data/{INDEX_FILES[key]} instead)")


def build_site_index(site: Path, dry_run: bool) -> bool:
    """Build data/index/*.json (slim per-tracker lists) with tools/build_index.js.
    The tool also re-runs the site's own sort/filter/group/headline functions on
    every full entry and its slim copy; any difference is reported and that
    tracker's index file is deleted (the site then loads the full file).
    Returns True on success. On failure it prints ERROR (a WARNING on a dry
    run, where node only checks (--check) and writes nothing) and, on a real
    run, deletes the index files of the trackers that failed -- all five if
    node is missing or the tool crashed -- so no stale index stays beside the
    new full files. main() runs this last and exits 1 after it fails."""
    label = "WARNING" if dry_run else "ERROR"
    failed_keys = list(INDEX_FILES)  # node missing, no script, crash: all five
    node = shutil.which("node")
    script = site / "tools" / "build_index.js"
    if node is None:
        msg = "needs `node` on PATH (to run build_index.js)"
    elif not script.exists():
        msg = f"build script not found: {script}"
    else:
        cmd = [node, str(script), str(site)] + (["--check"] if dry_run else [])
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode == 0:
            if res.stdout.strip():
                print(res.stdout.rstrip())
            return True
        msg = res.stderr.strip() or f"build_index.js exited {res.returncode}"
        # Parity problems are reported as "<tracker key>: <id>: <check> ...".
        # Only when EVERY non-empty stderr line is one of those are just the
        # named trackers failed; any other line (a traceback after a parity
        # line for an earlier tracker, say) means the tool crashed: all five.
        lines = [line for line in res.stderr.splitlines() if line.strip()]
        prefixes = tuple(k + ": " for k in INDEX_FILES)
        if lines and all(line.startswith(prefixes) for line in lines):
            failed_keys = [k for k in INDEX_FILES
                           if any(line.startswith(k + ": ") for line in lines)]
    print(f"{label}: index: {msg}")
    if not dry_run:
        remove_index_files(site, failed_keys)
    return False


def publish_tours(site: Path, dry_run: bool = False) -> None:
    """Rebuild tours/tours.json and warn (never fail) about problems.

    Warnings: a malformed tour file (the old tours.json stays in place) or a
    tour pointing at an entry / fact that is not in the published data. The
    exit status is never affected. Under --dry-run nothing is written.
    """
    tours_dir = site / "tours"
    if not tours_dir.is_dir():
        print("  no tours/ folder in this site, skipping")
        return
    try:
        data = build_tours.build(tours_dir)
        if not dry_run:
            build_tours.write(tours_dir)
        print(f"  {len(data['tours'])} tours built")
        for problem in build_tours.published_problems(site, data):
            print(f"  WARNING: {problem}")
    except build_tours.TourFileError as e:
        print(f"  WARNING: {e}")
    except Exception as e:  # never let tours break a publish that already wrote data
        print(f"  WARNING: tours check failed: {e}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--working", default=str(Path.home() / "gjoe/tap-data"),
                         help="Path to the private working repo")
    parser.add_argument("--site", default=str(Path.home() / "gjoe/tap-site"),
                         help="Path to the public site repo")
    parser.add_argument("--dry-run", action="store_true",
                         help="Show what would be published without writing files")
    args = parser.parse_args()

    working = Path(args.working)
    site = Path(args.site)

    if not working.exists():
        print(f"ERROR: working repo not found at {working}")
        sys.exit(1)
    if not site.exists():
        print(f"ERROR: site repo not found at {site}")
        print("Create it first (see setup instructions) before running publish.py")
        sys.exit(1)

    try:
        check_glance = load_glance_checker(working)
    except ImportError as exc:
        print(f"ERROR: cannot load validate_glance from {working / 'tracker'}: {exc}")
        sys.exit(1)

    try:
        check_responsible = load_responsible_checker(working)
    except (ImportError, ValueError) as exc:
        print(f"ERROR: cannot load validate_responsible from {working / 'tracker'}: {exc}")
        sys.exit(1)

    # Slug collisions across the WHOLE name list, checked before anything is
    # written. The names-file step below only sees names on published
    # entries and runs after the tracker files are already on disk, so a
    # collision found there would leave a half-published site.
    if (working / "tracker" / "responsible_names.json").exists():
        from validate_responsible import load_names
        try:
            all_names = load_names(working)
            responsible_names_payload(all_names, set(all_names))
        except ValueError as exc:
            print(f"ERROR: {exc}")
            sys.exit(1)

    try:
        check_at_issue = load_at_issue_checker(working)
        check_court_outcome = load_court_outcome_checker(working)
    except ImportError as exc:
        print(f"ERROR: cannot load validate_at_issue from {working / 'tracker'}: {exc}")
        sys.exit(1)

    used_responsible = set()  # displays on published entries, for the names file

    try:
        update_markers = load_update_markers(working)
    except ImportError as exc:
        print(f"ERROR: cannot load update_markers from {working / 'tracker'}: {exc}")
        sys.exit(1)

    try:
        claim_checks = load_claim_checks(working)
    except ImportError as exc:
        print(f"ERROR: cannot load claim_checks_public from {working / 'tracker'}: {exc}")
        sys.exit(1)

    try:
        illegality = load_illegality(working)
    except ImportError as exc:
        print(f"ERROR: cannot load illegality from {working / 'tracker'}: {exc}")
        sys.exit(1)

    # Validate the illegality data BEFORE any data file is written, like the
    # moved-targets check below: a bad file blocks the whole publish.
    illegality_msgs = illegality_problems(illegality, working, site)
    for msg in illegality_msgs:
        print(f"{'WARNING' if args.dry_run else 'ERROR'}: illegality: {msg}")
    if illegality_msgs and not args.dry_run:
        sys.exit(1)

    blocked = moved_targets_hidden(working, site)
    if blocked:
        msg = ("moved entries target hidden tracker(s): " + ", ".join(sorted(blocked)) +
               ". Finish the Phase B cutover (spec sec-9) before publishing.")
        if args.dry_run:
            print("WARNING: " + msg)
        else:
            print("ERROR: " + msg)
            sys.exit(1)

    excluded_ids = load_exclude_list(site)
    published_ids = set()  # ids written to the five curated data files this run
    curated_ids = {}  # {entry id: tracker field}, for Reporting's promoted_to links
    print(f"Exclude list: {len(excluded_ids)} entry ID(s) — {sorted(excluded_ids) if excluded_ids else '(none)'}")
    print()

    # The index step runs last, so an uncaught exception in any step between
    # here and there would leave the previous publish's index files beside
    # the new full files. Remove them now; build_site_index() rebuilds them.
    if not args.dry_run:
        print("=== index (cleared; rebuilt at the end) ===")
        remove_index_files(site, INDEX_FILES)
        print()

    # --- prosecution ---
    print("=== prosecution ===")
    prosecution_src = working / "prosecution" / "cabinet-level"
    if prosecution_src.exists():
        included, excl_count = publish_json_entries(
            prosecution_src, site / "data" / "prosecution.json",
            excluded_ids, dry_run=args.dry_run, check_glance=check_glance, check_responsible=check_responsible, check_at_issue=check_at_issue, check_court_outcome=check_court_outcome,
            used_responsible=used_responsible,
            update_markers=update_markers,
            timeline_fields=update_markers.TIMELINE_FIELDS["prosecution"],
            published_stems=published_ids
        )
        curated_ids.update({e["id"]: "prosecution" for e in included})
        print(f"  {len(included)} entries published, {excl_count} excluded")
        publish_claim_checks(claim_checks, working / CLAIMS_RELATIVE, included,
                             site / "data" / "claim-checks.json", dry_run=args.dry_run)
    else:
        print(f"  WARNING: {prosecution_src} not found, skipping")
    print()

    # --- deregulation ---
    print("=== deregulation ===")
    deregulation_src = working / "deregulation" / "entries"
    if deregulation_src.exists():
        included, excl_count = publish_json_entries(
            deregulation_src, site / "data" / "deregulation.json",
            excluded_ids, dry_run=args.dry_run, check_glance=check_glance, check_responsible=check_responsible, check_at_issue=check_at_issue, check_court_outcome=check_court_outcome,
            used_responsible=used_responsible,
            update_markers=update_markers,
            timeline_fields=update_markers.TIMELINE_FIELDS["deregulation"],
            published_stems=published_ids
        )
        curated_ids.update({e["id"]: "deregulation" for e in included})
        print(f"  {len(included)} entries published, {excl_count} excluded")
    else:
        print(f"  WARNING: {deregulation_src} not found, skipping")
    print()

    # --- government services (redirected) ---
    print("=== government-services ===")
    govservices_src = working / "government-services" / "entries"
    if govservices_src.exists():
        included, excl_count = publish_json_entries(
            govservices_src, site / "data" / "government-services.json",
            excluded_ids, dry_run=args.dry_run, check_glance=check_glance, check_responsible=check_responsible, check_at_issue=check_at_issue, check_court_outcome=check_court_outcome,
            used_responsible=used_responsible,
            update_markers=update_markers,
            timeline_fields=update_markers.TIMELINE_FIELDS["government-services"],
            published_stems=published_ids
        )
        curated_ids.update({e["id"]: "government-services" for e in included})
        print(f"  {len(included)} entries published, {excl_count} excluded")
    else:
        print(f"  WARNING: {govservices_src} not found, skipping")
    print()

    # --- retired trackers: remove their stale data files ---
    for name in remove_retired_outputs(site, dry_run=args.dry_run):
        print(f"  {'would remove' if args.dry_run else 'removed'} retired data/{name}")

    # --- trump family (TFS, 2026-10-17) ---
    # Own schema (trumpfamily/SCHEMA.md); published even while the site
    # hides the tab, so Phase B entries can be checked before unhiding.
    # An empty folder still publishes [] so the site's fetch never 404s.
    print("=== trumpfamily ===")
    tfs_src = working / "trumpfamily" / "entries"
    if tfs_src.exists():
        included, excl_count = publish_json_entries(
            tfs_src, site / "data" / "trumpfamily.json",
            excluded_ids, dry_run=args.dry_run, check_glance=check_glance, check_responsible=check_responsible, check_at_issue=check_at_issue, check_court_outcome=check_court_outcome,
            used_responsible=used_responsible,
            update_markers=update_markers,
            timeline_fields=update_markers.TIMELINE_FIELDS["trumpfamily"],
            published_stems=published_ids
        )
        curated_ids.update({e["id"]: "trumpfamily" for e in included})
        print(f"  {len(included)} entries published, {excl_count} excluded")
    else:
        print(f"  WARNING: {tfs_src} not found, skipping")
    print()

    # --- dhs and ice (DAI, 2026-10-18) ---
    # Own schema (dai/SCHEMA.md); published even while the site hides the
    # tab, so Phase B entries can be checked before the cutover. An empty
    # folder still publishes [] so the site's fetch never 404s.
    print("=== dai ===")
    dai_src = working / "dai" / "entries"
    if dai_src.exists():
        included, excl_count = publish_json_entries(
            dai_src, site / "data" / "dai.json",
            excluded_ids, dry_run=args.dry_run, check_glance=check_glance, check_responsible=check_responsible, check_at_issue=check_at_issue, check_court_outcome=check_court_outcome,
            used_responsible=used_responsible,
            update_markers=update_markers,
            timeline_fields=update_markers.TIMELINE_FIELDS["dai"],
            published_stems=published_ids
        )
        curated_ids.update({e["id"]: "dai" for e in included})
        print(f"  {len(included)} entries published, {excl_count} excluded")
    else:
        print(f"  WARNING: {dai_src} not found, skipping")
    print()

    # --- responsible names file: only names used by the five trackers ---
    names_file = working / "tracker" / "responsible_names.json"
    if names_file.exists():
        sys.path.insert(0, str(working / "tracker"))
        from validate_responsible import load_names
        try:
            names_payload = responsible_names_payload(load_names(working), used_responsible)
        except ValueError as exc:
            print(f"ERROR: {exc}")
            sys.exit(1)
        people = sum(1 for v in names_payload.values() if v["kind"] == "person")
        print(f"=== responsible-names === {len(names_payload)} names ({people} people, "
              f"{len(names_payload) - people} agencies)")
        if not args.dry_run:
            (site / "data" / "responsible-names.json").write_text(
                json.dumps(names_payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
                encoding="utf-8")
        print()

    # --- moved-ids (Phase B): old-link redirects for site and connector ---
    moved_src = working / "tracker" / "moved_ids.json"
    moved = moved_to_site_keys(json.loads(moved_src.read_text(encoding="utf-8"))) if moved_src.exists() else {}
    print(f"=== moved-ids === {len(moved)} redirect(s)")
    if not args.dry_run:
        (site / "data" / "moved-ids.json").write_text(json.dumps(moved, indent=2, sort_keys=True) + "\n",
                                                      encoding="utf-8")
    print()

    # --- illegality (Possible Illegality view) ---
    # Messages were already checked up front, so pass them through only to
    # print dry-run warnings (a real run never reaches here with any).
    report = publish_illegality(illegality, working, site / "data" / "illegality.json",
                                published_ids, excluded_ids, dry_run=args.dry_run,
                                problems=[], site=site)
    print(f"=== illegality === {report['listed']} listed, "
          f"{report['screened']} of {report['total']} screened, "
          f"{report['omitted']} omitted (withheld)")
    print()

    # --- community topics ---
    print("=== community-topics ===")
    communitytopics_src = working / "community-topics" / "entries"
    if communitytopics_src.exists():
        included, excl_count = publish_json_entries(
            communitytopics_src, site / "data" / "community-topics.json",
            excluded_ids, dry_run=args.dry_run
        )
        print(f"  {len(included)} entries published, {excl_count} excluded")
    else:
        print(f"  WARNING: {communitytopics_src} not found, skipping")
    print()

    # --- tracker ---
    print("=== tracker ===")
    tracker_src = working / "tracker" / "output" / "posts.json"
    count = publish_tracker(tracker_src, site / "data" / "tracker.json", dry_run=args.dry_run,
                            categories_file=working / "tracker" / "reporting_categories.json",
                            needs_category=load_needs_category(working),
                            candidates_file=working / "tracker" / "output" / "candidates.json",
                            curated_ids=curated_ids)
    print(f"  {count} posts published (no per-entry exclude list applied)")
    t = LAST_TRIAGE_COUNTS
    print(f"  triage: {t['linked']} linked, {t['promoted_unlinked']} promoted without link, "
          f"{t['declined']} declined, {t['queued']} queued")
    print()

    # --- site meta ---
    print("=== site meta ===")
    meta = write_site_meta(site / "data" / "site_meta.json", date.today(),
                           dry_run=args.dry_run, minimal_mode=load_minimal_mode(working))
    print(f"  updated {meta['updated']}")
    if meta.get("minimal_mode"):
        print(f"  minimal mode on since {meta['minimal_mode']['since']}")
    print()

    # --- RSS feed (feed.xml at the site root) ---
    # Runs last: it reads the data/*.json files written above, so it only
    # ever lists entries that are actually published. Hidden trackers and
    # Reporting are left out (see feed.py).
    print("=== feed ===")
    feed_items = feed.write_feed(site, hidden_trackers.site_hidden_trackers(site / "index.html"),
                                 date.today(), dry_run=args.dry_run)
    print(f"  {feed_items} items in feed.xml")
    print()

    # --- guided tours (tours/tours.json) ---
    # After the feed, before the index. Problems are warnings only.
    print("=== tours ===")
    publish_tours(site, dry_run=args.dry_run)
    print()

    # --- slim per-tracker index files (lazy-load phase 3b) ---
    # Last, after every data file is written, so a failure here (parity, node
    # missing, crash) never leaves the rest of the site half-published: the
    # failed trackers' index files are removed (the site loads their full
    # files) and the run exits 1 only now.
    print("=== index ===")
    index_ok = build_site_index(site, args.dry_run)
    print()

    print("---")
    if not index_ok and not args.dry_run:
        print("ERROR: index: everything else was published; fix the index problem above and publish again.")
        sys.exit(1)
    if args.dry_run:
        print("DRY RUN — no files were written. Re-run without --dry-run to publish.")
    else:
        print(f"Done. Now review and commit in the site repo:")
        print(f"  cd {site}")
        print(f"  git diff data/ feed.xml tours/tours.json")
        print(f"  git add data/ feed.xml tours/tours.json")
        print(f"  git commit -m \"publish: update site data ($(date +%Y-%m-%d))\"")
        print(f"  git push")


if __name__ == "__main__":
    main()
