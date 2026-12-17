# How to write a site tour

Each guided tour is one Markdown file in this folder, `tours/<slug>.md`. The file name (without `.md`) is the tour's slug, used in the web address. Text behind the small "?" markers lives in `tours/explanations.md`. The site reads one generated file, `tours/tours.json`, which you rebuild after every edit.

## Rebuild after editing

1. Edit a file in `tours/`.
2. Run `python3 build_tours.py` from the site folder.
3. Commit both the Markdown and the regenerated `tours/tours.json`.

`python3 build_tours.py --check` writes nothing and exits 1 if `tours.json` is out of date. A mistake in a file stops the build with a message like `tours/foo.md:12: unknown header key 'gruop'`, and the old `tours.json` stays in place.

## Tour file format

The file starts with header lines, one `key: value` per line, then one `## Step title` section per step.

| Header key | Required | Meaning |
| --- | --- | --- |
| title | yes | Name shown in the Tours menu |
| goal | yes | One line shown under the name in the menu |
| group | yes | Menu group, see the next section |
| order | yes | Number; lower comes first within the group |
| entry | no | `tracker/id` of the entry the tour opens |
| hidden | no | `yes` keeps the tour out of the menu (default `no`) |

## Group keys

The menu shows groups in this order.

| Key | Menu label |
| --- | --- |
| start | Start here |
| reading | Reading an entry |
| finding | Finding things |
| trackers | Tracker by tracker (unused since 2026-12-09) |
| using | Using what you find |
| taking-part | Taking part (unused since 2026-12-09) |

## Steps

A step is a `## Title` line, then a `target:` line, an optional `action:` line, a blank line, and the card text.

```
## Search everything
target: search-box
action: type-search Abrego Garcia

Start here. Search for a person, agency or topic.
```

A tour can move to a second entry partway through. Give that step `action: open-entry tracker/id`: it opens that entry, and from then on every step's spotlight, `scroll-to` and `fact:` target point at it instead of the header's `entry`. Going Back past the switch returns to the earlier entry. Plain `action: open-entry`, with nothing after it, opens the header's entry.

Card text allows only `**bold**` and `[label](url)`, where the url is `http://`, `https://` or a site-relative path. Everything else is shown as plain text. Blank lines start a new paragraph. Do not write counts of entries in tour text.

## Targets

The target says what the spotlight points at.

1. `none` : no spotlight, the card sits in the middle.
2. `top-bar` : the bar across the top of the page.
3. `masthead` : the TAP title block.
4. `take-tour` : the Take a Tour button.
5. `search-box` : the search box.
6. `search-results` : the list of results.
7. `tracker-tabs` : the Browse by type of action menu (#tracker-menu).
8. `entry` : the entry card that is open.
9. `entry-status` : the Status line of the open entry.
10. `entry-at-issue` : the At issue line of the open entry.
11. `confidence-note` : the confidence note box.
12. `sources` : the Sources card.
13. `illegality` : the Possible illegality card (the spotlight covers the whole card, not just its label).
14. `request-update` : the Request an update button.
15. `copy-link` : the Copy link button.
16. `suggest-topic` : the Ask TAP button (formerly Suggest a topic).
17. `fact:<f>/<k>` : one marked fact inside the tour's entry.
18. `key-events` : the Timeline of key events in the open entry.
19. `full-story` : the Read the full story card, including its Updates.
20. `updates` : the Updates list in the Confidence note card (only on entries whose confidence note has updates).
21. `last-verified` : the Last updated and verified line, with the Request an update button.
22. `broader-pattern` : the Broader Pattern card.
23. `anticipated-defense` : the card holding Anticipated Defense and TAP's Rebuttal.
24. `estimated-impact` : the Estimated impact card, including its Caveat.
25. `by-the-numbers` : the By the numbers card.
26. `verdict` : an Ask TAP entry's verdict (Confirmed, Partially confirmed, and so on).
27. `filters` : the filter controls of the list showing now: a tracker's or the home list's Where it stands row, the Harms Kind and Certainty row, the Possible illegality row, or a Who page's Where it stands and Sort row.
28. `sort` : the Sort dropdown of the list showing now.
29. `view-mode` : a tracker's View dropdown (Individual entries, List by individual).
30. `result-count` : the line saying how many entries (or harms) are shown.
31. `first-result` : the first card in the list showing now.
32. `updated-date` : the "Updated" date in the top bar.
33. `subscribe` : the RSS feed button in the top bar (labelled Subscribe until 2026-12-17).
34. `where-it-stands` : the Where it stands dropdown of the list showing now: a tracker's, the home list's or a Who page's (replaced `who-head` 2026-12-14, when Who pages lost their name heading).
35. `harms-tiers` : the first ranked group on the Harms view.
36. `reporting-label` : the Uncurated reporting heading over the Reporting list.
37. `who-menu` : the Browse by who menu, under Browse by type of action (added 2026-12-14).
38. `harm-kind` : the Harms view's Kind dropdown.
39. `harm-certainty` : the Harms view's Certainty dropdown.
40. `status-key` : the status stages: the View dropdown beside Cabinet-Level's "Group by status" checkbox (the old layout's Status key line).
41. `illegality-view` : the Possible illegality view's heading.
42. `more-menu` : the Browse more views menu (Possible illegality, Harms, Uncurated reporting, Ask TAP), under Browse by who (added 2026-12-16).

Targets 27 to 42 are page-level: they find the part in whatever view is showing, so set the view first (`open-tracker`, `open-who`). Targets 18 to 26 exist only on entries that have that part; for example `anticipated-defense` is on Cabinet-Level entries, `estimated-impact` and `by-the-numbers` on entries with impact figures, and `verdict` on Ask TAP. Pick a showcase entry that has every part the tour points at. The `open-tracker` action also takes `illegality`, which opens the Possible illegality view.

A step whose target is not found on the page is skipped.

## Actions

An action sets the page up before the step is shown. Every action starts from whatever state the visitor left, so the tour plays the same each time.

1. `type-search <text>` : types the text into the search box. Widens to All trackers first.
2. `clear-search` : empties the search box. Widens to All trackers first.
3. `open-tracker <tracker>` : picks a tracker in the Browse by type of action menu (#tracker-menu), after emptying the search box (a word left in the box would narrow the list the tour describes).
4. `open-entry [tracker/id]` : opens an entry card; with no argument it opens the tour's `entry:`.
5. `scroll-to` : scrolls the target into view. If it is in a closed section, that section is opened.
6. `set-filter <value>` : picks a value in the showing list's filters, e.g. `set-filter Court ruled`, or `set-filter documented` on Harms (it finds the dropdown that offers the value). It matches the option's stored value, not its label: `Unchallenged`, not `No formal challenge yet`; `Reversed or withdrawn`, not `Reversed`. On a Who page it picks the value in the Where it stands dropdown (status buttons until 2026-12-14). `set-filter all` sets every filter back to All.
7. `set-sort <key:dir>` : picks a sort, e.g. `set-sort updated:desc` (Updated: newest first) or `set-sort status:asc`.
8. `group-by <mode>` : a tracker's View: `individual` (List by individual) or `entries` (Individual entries); trackers with more View choices (Trump Family, DHS and ICE) also take those values, e.g. `family`, `agency`, `official`.
9. `open-who <slug>` : opens an official's or agency's page, e.g. `open-who pam-bondi`. The slug is required: there is no Who's responsible index any more (removed 2026-12-14), so with no slug it does nothing.

## Preview a tour

Open the site with `?tour=<slug>`, for example `index.html?tour=getting-started`. This also works for hidden drafts, which never appear in the menu. Tours work only in the default cards layout; with `?cards=0` the button and "?" markers are hidden.

To keep a draft out of the menu, put `hidden: yes` in its header. Remove that line (or write `hidden: no`) and rebuild when it is ready.

## Add a "?" explanation

Add a block to `tours/explanations.md`:

```
## entry-status
title: Status
tour: getting-started

One to three sentences.
```

The heading is the target name. `title:` is the popover heading and `tour:` (optional) names the tour its "Take a tour on this" link starts; it must be the slug of a tour file in this folder, or the build stops with an error. "?" markers can have these targets: `search-box`, `tracker-tabs`, `who-menu`, `more-menu` (Browse more views, added 2026-12-16), `where-it-stands` (the Where it stands dropdown), `sort`, `suggest-topic` and `reporting-label` on the page, `harm-kind`, `harm-certainty`, `status-key` and `illegality-view` on their views (added 2026-12-10), and `entry-status`, `entry-at-issue`, `confidence-note`, `sources`, `illegality`, `estimated-impact` and `request-update` in an opened entry (the last two added 2026-12-10, with the four page targets after `tracker-tabs`). An explanation for any other target is ignored (no marker is shown for it).

## Checks

1. A pre-push hook runs `build_tours.py --check` plus the tour tests, and blocks the push if they fail. Install it once per clone with `bash tools/install_hooks.sh`. Override with `git push --no-verify`. The installed hook is a copy of `tools/hooks/pre-push`: after editing that file, run `bash tools/install_hooks.sh` again. The hook tests the files on disk, so it warns when tour files have uncommitted changes (those are tested but not pushed).
2. `publish.py` rebuilds `tours.json` and prints warnings (never errors) for a malformed tour file or a tour whose entry or fact is not in the published data.

## Changing the Getting started showcase entry

Getting started's Status and At issue steps state facts about its showcase entry (that a court has ruled, that it reads Violation found). `test_tours_content_browser.py` checks those facts in `GETTING_STARTED_CHECKS`, so the pre-push hook fails if the entry changes under the text. If you change the showcase entry (the tour's `entry:` line) or its text, update those checks in `test_tours_content_browser.py` to match.

## What needs a code change

New target names and new action names are code, not text. They are added in `tour.js` (the target and action registries) and tested; a tour file that names an unknown one will not work.
