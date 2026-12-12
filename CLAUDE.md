# CLAUDE.md

This is the public site repo for **The Accountability Project** — live at
`https://tictacjoe.github.io/tap/`. It holds the built site
(`index.html`), published tracker data (`data/*.json`), and site-specific
docs. The private working repo (`~/gjoe/tap-data/`) holds raw
research/entry data and is what `publish.py` reads from — see
`~/gjoe/tap-data/CLAUDE.md` and its `docs/` folder for full architecture,
schemas, and workflows. This file is a pointer, not a source of truth.

## This repo

- `index.html` — the live site
- `data/*.json` — one file per tracker (`prosecution.json`,
  `deregulation.json`, `government-services.json`, `trumpfamily.json`,
  `dai.json`, `community-topics.json`, `tracker.json` for Reporting), plus
  `illegality.json`, `claim-checks.json`, `moved-ids.json`, `site_meta.json`, `responsible-names.json` and the slim `data/index/` files —
  all written by `publish.py`, never hand-edited
- `TERMS.md`, `LICENSE.md`, `SUBSCRIBE.md` and the method pages
  (`ACCURACY.md`, `RECHECKS.md`, `LEGAL-LABELS.md`,
  `FACTS-AND-ESTIMATES.md`) — edit these, then run
  `python3 build_legal_pages.py` to regenerate the `.html` pages
- `docs/tap-source-check-method.html` — the evidence-check method page
  the site links to; `docs/tap-about.md` — Markdown copy of the About page,
  edited in step with `about.html`. Nothing else lives in `docs/` (the old
  built webdocs pages, `audio/` and three stale Markdown files were removed
  2026-12-12; tag `archive-2026-12b`). Full two-repo file map:
  `~/gjoe/tap-data/docs/superpowers/tap-file-map.md`
- `publish_exclude.txt` — entries withheld from publish; needs periodic
  review against each entry's *current* confidence, not just checked when
  originally excluded (the Waltz entry incident: the comment at the top
  of the file)
- `tests/` (Node `*.test.js`) and `tests/py/` (pytest, incl. `test_publish.py`;
  moved from the repo root 2026-12-12) — run with `pytest -q`

## Large generated files — never read in full

- `data/tracker.json` (~14MB, the Reporting tracker's published data) is
  regenerated output, not source data — large enough to blow the context
  window if `Read` in full. Use `jq`/`grep`/`head` for targeted lookups
  instead.

## Guided tours

Tours live in `tours/*.md` (see `tours/README.md`); run `python3 build_tours.py` after editing, and install the pre-push hook with `bash tools/install_hooks.sh`.

## The one rule that matters most

**Two repos, both need a commit.** `publish.py` copies data from
`~/gjoe/tap-data` into this repo's `data/` folder but never commits or
pushes in either repo. After any publish run, check `git status` in both
`~/gjoe/tap-data` and `~/gjoe/tap-site` before considering work
done.
