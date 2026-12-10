"""Compile the site's guided-tour Markdown files into one tours/tours.json.

Input:  tours/<slug>.md (one file per tour) and tours/explanations.md
        (the text behind the "?" markers).
Output: tours/tours.json, which tour.js loads on demand.

File format (spec 6.4): header lines `key: value` up to the first `## `, then
one `## Step title` section per step. A step starts with `target:` (required)
and optional `action:`; everything after is the card text.

Run it from the site root after editing a tour:

    python3 build_tours.py                  # write tours/tours.json
    python3 build_tours.py --check          # write nothing; exit 1 if stale
    python3 build_tours.py --tours DIR      # use a different tours folder

A malformed file stops the build with "<file>:<line>: <message>" and exit 1.
Standard library only.
"""
import argparse
import html
import json
import re
import sys
from pathlib import Path

# Group keys in menu order (spec 6.2). Tours sort by position in this list.
GROUPS = ["start", "reading", "finding", "trackers", "using", "taking-part"]

# Header keys a tour file may use.
HEADER_KEYS = {"title", "goal", "group", "order", "entry", "hidden"}
REQUIRED_KEYS = ["title", "goal", "group", "order"]

STALE_MESSAGE = "tours.json is out of date: run python3 build_tours.py"


class TourFileError(Exception):
    """A tour file is malformed. str() is '<path>:<line>: <message>'."""

    def __init__(self, path, line, message):
        self.path = Path(path)
        self.line = line  # 1-based
        self.message = message
        super().__init__(f"{self.path}:{line}: {message}")


# ---------------------------------------------------------------- text -> HTML

_KEY_LINE = re.compile(r"^([A-Za-z][\w-]*):[ \t]*(.*?)\s*$")
_BOLD = re.compile(r"\*\*(.+?)\*\*")
# After escaping, a link looks like [text](url) with no spaces or ) in the url.
_LINK = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")
# Link URLs a card may use: an ALLOWLIST (final review, 2026-12-08), because
# a blocklist of bad schemes is easy to slip past (browsers ignore leading
# control characters and spaces, so "\x01javascript:" still runs script).
#   http:// or https://                    an outside page
#   /path        (but not //host)          a site-absolute path
#   about.html, docs/x.md#part, ...        a relative path: starts with a
#                                          plain character, has no colon
_SAFE_URL = re.compile(r"^(?:https?://|/(?!/)|[A-Za-z0-9._~-][^:]*$)", re.IGNORECASE)


def _safe_url(url):
    """True for http(s) URLs and site paths; False for anything else
    (javascript:, data:, mailto:, protocol-relative //host, backslashes,
    and any control character, which browsers may silently drop)."""
    if "\\" in url or any(ord(c) < 0x20 or ord(c) == 0x7F for c in url):
        return False
    return bool(_SAFE_URL.match(url))


def text_to_html(text):
    """Card text -> HTML. Escape everything first, then re-allow only
    **bold** and [link](url) with a safe url. Blank lines split paragraphs."""
    paragraphs = re.split(r"\n\s*\n", text.strip())
    out = []
    for para in paragraphs:
        if not para.strip():
            continue
        s = html.escape(" ".join(line.strip() for line in para.splitlines()), quote=True)
        s = _BOLD.sub(r"<strong>\1</strong>", s)

        def link(m):
            label, url = m.group(1), m.group(2)
            # url is already escaped, so it is safe inside the quotes
            if not _safe_url(html.unescape(url)):
                return m.group(0)  # leave as visible plain text
            return f'<a href="{url}" target="_blank" rel="noopener">{label}</a>'

        out.append("<p>" + _LINK.sub(link, s) + "</p>")
    return "\n".join(out)


# --------------------------------------------------------------------- parsing

def _read_lines(path):
    return Path(path).read_text(encoding="utf-8").splitlines()


def _parse_action(value):
    """'type-search Abrego Garcia' -> {name, args:[rest kept whole]}."""
    name, _, rest = value.strip().partition(" ")
    rest = rest.strip()
    return {"name": name, "args": [rest] if rest else []}


def _split_steps(lines, start, path):
    """Yield (heading_line_no, title, body_lines) for each `## ` section from
    index `start` on. body_lines is a list of (line_no, text)."""
    sections = []
    for i in range(start, len(lines)):
        if lines[i].startswith("## "):
            sections.append((i + 1, lines[i][3:].strip(), []))
        elif sections:
            sections[-1][2].append((i + 1, lines[i]))
    return sections


def parse_tour(path):
    path = Path(path)
    lines = _read_lines(path)

    # --- header: `key: value` lines until the first `## `
    header = {}
    header_lines = {}  # key -> line number, for error reporting
    first_step = len(lines)
    for i, raw in enumerate(lines):
        if raw.startswith("## "):
            first_step = i
            break
        if not raw.strip():
            continue
        m = _KEY_LINE.match(raw)
        if not m:
            raise TourFileError(path, i + 1, f"expected 'key: value', got {raw.strip()!r}")
        key, value = m.group(1), m.group(2)
        if key not in HEADER_KEYS:
            raise TourFileError(path, i + 1, f"unknown header key '{key}'")
        if key in header:
            raise TourFileError(path, i + 1, f"duplicate header key '{key}'")
        header[key] = value
        header_lines[key] = i + 1

    for key in REQUIRED_KEYS:
        if not header.get(key):
            raise TourFileError(path, 1, f"missing {key}")

    if header["group"] not in GROUPS:
        raise TourFileError(path, header_lines["group"], f"unknown group '{header['group']}'")
    if not re.fullmatch(r"\d+", header["order"]):
        raise TourFileError(path, header_lines["order"], "order must be a whole number")

    entry = None
    if "entry" in header:
        m = re.fullmatch(r"([^/\s]+)/([^/\s]+)", header["entry"])
        if not m:
            raise TourFileError(path, header_lines["entry"], "entry must be tracker/id")
        entry = {"tracker": m.group(1), "id": m.group(2)}

    hidden = False
    if "hidden" in header:
        if header["hidden"] not in ("yes", "no"):
            raise TourFileError(path, header_lines["hidden"], "hidden must be yes or no")
        hidden = header["hidden"] == "yes"

    # --- steps
    steps = []
    # A tour can move to another entry partway through: a step whose action
    # is `open-entry tracker/id` names it. From that step on, each step
    # carries `entry`, and tour.js aims that step's targets at it instead of
    # the header's entry. Steps before any such switch carry no `entry`.
    step_entry = None
    for heading_no, title, body in _split_steps(lines, first_step, path):
        target = action = None
        text_start = 0
        # target:/action: lines come first (blank lines between them are fine)
        for j, (no, raw) in enumerate(body):
            if not raw.strip():
                text_start = j + 1
                continue
            m = _KEY_LINE.match(raw)
            if m and m.group(1) == "target" and target is None:
                target = m.group(2)
            elif m and m.group(1) == "action" and action is None:
                action = _parse_action(m.group(2)) if m.group(2) else None
            else:
                break
            text_start = j + 1
        if not target:
            raise TourFileError(path, heading_no, f"step '{title}' has no target")
        if action and action["name"] == "open-entry" and action["args"]:
            m = re.fullmatch(r"([^/\s]+)/([^/\s]+)", action["args"][0])
            if not m:
                raise TourFileError(path, heading_no,
                                    f"step '{title}': open-entry needs tracker/id")
            step_entry = {"tracker": m.group(1), "id": m.group(2)}
        text = "\n".join(raw for _, raw in body[text_start:])
        step = {"title": title, "target": target, "action": action,
                "html": text_to_html(text)}
        if step_entry:
            step["entry"] = step_entry
        steps.append(step)

    if not steps:
        raise TourFileError(path, 1, "tour has no steps")

    return {
        "slug": path.stem,
        "title": header["title"],
        "goal": header["goal"],
        "group": header["group"],
        "order": int(header["order"]),
        "entry": entry,
        "hidden": hidden,
        "steps": steps,
    }


def parse_explanations(path):
    """explanations.md -> {target-name: {title, html, tour}}. Text before the
    first `## ` is ignored (room for a comment)."""
    return _parse_explanations(path)[0]


def _parse_explanations(path):
    """parse_explanations(), plus {target-name: line of its `tour:` line}
    so build() can point at the line of a tour slug that does not exist."""
    path = Path(path)
    lines = _read_lines(path)
    first = next((i for i, l in enumerate(lines) if l.startswith("## ")), len(lines))
    result = {}
    tour_lines = {}
    for heading_no, name, body in _split_steps(lines, first, path):
        if not name:
            raise TourFileError(path, heading_no, "explanation has no target name")
        if name in result:
            raise TourFileError(path, heading_no, f"duplicate explanation '{name}'")
        title, tour = name, None  # title defaults to the target name
        text_start = 0
        for j, (no, raw) in enumerate(body):
            if not raw.strip():
                text_start = j + 1
                continue
            m = _KEY_LINE.match(raw)
            if m and m.group(1) == "title":
                title = m.group(2) or name
            elif m and m.group(1) == "tour":
                tour = m.group(2) or None
                tour_lines[name] = no
            else:
                break
            text_start = j + 1
        text = "\n".join(raw for _, raw in body[text_start:])
        result[name] = {"title": title, "html": text_to_html(text), "tour": tour}
    return result, tour_lines


# ----------------------------------------------------------------------- build

def build(tours_dir):
    tours_dir = Path(tours_dir)
    tours = [parse_tour(p) for p in sorted(tours_dir.glob("*.md"))
             if p.name not in ("explanations.md", "README.md")]  # README.md is docs
    tours.sort(key=lambda t: (GROUPS.index(t["group"]), t["order"], t["slug"]))
    ex_path = tours_dir / "explanations.md"
    explanations, tour_lines = _parse_explanations(ex_path) if ex_path.exists() else ({}, {})
    # An explanation's "Take the tour on this" link must start a real tour
    # (hidden drafts count: they have a slug too).
    slugs = {t["slug"] for t in tours}
    for name, ex in explanations.items():
        if ex["tour"] and ex["tour"] not in slugs:
            raise TourFileError(ex_path, tour_lines.get(name, 1),
                                f"unknown tour '{ex['tour']}' (no tours/{ex['tour']}.md)")
    return {"version": 1, "tours": tours, "explanations": explanations}


def _render(tours_dir):
    return json.dumps(build(tours_dir), indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def write(tours_dir):
    out = Path(tours_dir) / "tours.json"
    out.write_text(_render(tours_dir), encoding="utf-8")
    return out


def is_fresh(tours_dir):
    out = Path(tours_dir) / "tours.json"
    return out.exists() and out.read_text(encoding="utf-8") == _render(tours_dir)


# ------------------------------------------------------- published-data check

# Tracker key (as in tour headers and index.html's TRACKERS) -> its full data
# file under data/. publish.py's INDEX_FILES is the same map minus
# communitytopics and is not importable cheaply (publish.py inserts into
# sys.path and imports feed/hidden_trackers), so the map lives here.
# NOTE: the slim data/index/*.json files lack fields such as key_events, so
# fact paths are checked against the FULL data/<file>.json.
TRACKER_FILES = {
    "prosecution": "prosecution.json",
    "deregulation": "deregulation.json",
    "govservices": "government-services.json",
    "trumpfamily": "trumpfamily.json",
    "dai": "dai.json",
    "communitytopics": "community-topics.json",
}


def _fact_exists(entry, field, key):
    """True if entry[field][key] exists (int index for lists, key for dicts)."""
    value = entry.get(field)
    if isinstance(value, list):
        return key.isdigit() and int(key) < len(value)
    if isinstance(value, dict):
        return key in value
    return False


def published_problems(site, data):
    """Return warning strings for tours whose entry or fact targets are not in
    the published data under site/data/. `data` is build()'s output."""
    site = Path(site)
    problems = []
    cache = {}  # tracker -> {id: entry} or None when the file is unreadable
    def lookup(tracker, eid):
        if tracker not in cache:
            fname = TRACKER_FILES.get(tracker)
            try:
                rows = json.loads((site / "data" / fname).read_text(encoding="utf-8"))
                cache[tracker] = {e["id"]: e for e in rows if isinstance(e, dict) and "id" in e}
            except (TypeError, OSError, ValueError):
                cache[tracker] = None
        entries = cache[tracker]
        return entries.get(eid) if entries is not None else None

    for tour in data["tours"]:
        reported = set()  # (tracker, id) already reported missing in this tour
        for n, step in enumerate(tour["steps"], start=1):
            # The step's own entry (after an open-entry switch), else the
            # tour's header entry. Checked where the tour first uses it.
            ref = step.get("entry") or tour.get("entry")
            if not ref:
                continue
            tracker, eid = ref["tracker"], ref["id"]
            if (tracker, eid) in reported:
                continue
            if tracker not in TRACKER_FILES:
                # A typo or a non-curated view (e.g. Reporting): say so, rather
                # than the misleading "entry ... is not published".
                problems.append(f"tour {tour['slug']} step {n}: tracker '{tracker}' is not a curated tracker")
                reported.add((tracker, eid))
                continue
            entry = lookup(tracker, eid)
            if entry is None:
                problems.append(f"tour {tour['slug']} step {n}: entry {tracker}/{eid} is not published")
                reported.add((tracker, eid))
                continue
            m = re.fullmatch(r"fact:([^/]+)/(.+)", step["target"])
            if m and not _fact_exists(entry, m.group(1), m.group(2)):
                problems.append(f"tour {tour['slug']} step {n}: {m.group(1)}/{m.group(2)} "
                                f"not found in entry {tracker}/{eid}")
    return problems


def main(argv=None):
    ap = argparse.ArgumentParser(description="Build tours/tours.json from tour Markdown files.")
    ap.add_argument("--tours", type=Path, default=Path(__file__).resolve().parent / "tours",
                    help="folder holding the tour .md files (default: tours/ next to this script)")
    ap.add_argument("--check", action="store_true",
                    help="write nothing; exit 1 if tours.json is stale")
    args = ap.parse_args(argv)
    try:
        if args.check:
            if not is_fresh(args.tours):
                print(STALE_MESSAGE)
                return 1
            return 0
        print(f"wrote {write(args.tours)}")
        return 0
    except TourFileError as e:
        print(e)
        return 1


if __name__ == "__main__":
    sys.exit(main())
