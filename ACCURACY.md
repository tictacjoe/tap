# How accuracy is built in

**Raw reporting gets filtered and deduplicated before it becomes an entry.** A single policy announcement can spawn dozens of overlapping news stories across days or weeks; those get clustered into one event and checked for specifics — a named official, a cited statute, a quantified impact — before anything is written up, rather than being treated as dozens of separate, thinner stories.

**Primary sources come first, wherever they exist.** What's available differs by subject across the five curated trackers. For example, Corporate Deregulation and Cabinet-Level Accountability lean most heavily on agency filings, court dockets, Federal Register entries, and GAO or Inspector General findings; Government Service Redirection leans more on investigative and mainstream reporting, since primary documentation is often thinner for that kind of change. In every case, the strongest available source type is used first, and the entry says which kind of source it's relying on.

**Entries are framed to a legal standard, not a political one — and lawful conduct is never inflated into something it isn't.** In the Cabinet-Level Accountability tracker, entries alleging an actual statutory or constitutional violation lay out the legal elements that would need to be proven, then map specific evidence to each element. Entries about conduct that's lawful but still accountability-relevant — a pardon, a personnel removal, an appointment — are labeled as an accountability concern instead, never dressed up as an alleged violation. Alleged conduct and proven conduct are always kept distinct — an open investigation is never presented as a settled finding.

**Facts and modeled estimates are kept strictly separate.** Verifiable government actions — a signed directive, an administrative stay, a formal notice of proposed rulemaking — are documented on their own. Any modeled figure layered on top, like an estimated cost, job loss, or health impact, has to cite the specific agency analysis or academic source that produced it, so a reader can tell a documented fact from a projection.

**Every entry carries a confidence note.** This is a plain-language flag for how strongly an entry should be relied on — whether the sourcing is solid, contested, or still developing. A user can see at a glance whether they're looking at something well-established or something with acknowledged limits.

**Individuals are named, not vague institutions.** Whether it's a Cabinet official facing statutory liability or an agency administrator driving a regulatory rollback, an entry says which specific official did what, wherever it can be documented, rather than attributing an action to "the administration" generically.

**Genuine disputes get fair treatment.** If a fact or characterization is actually contested, the entry says so and presents the other side's rationale — it doesn't quietly pick a side.

**Nothing publishes without clearing code-enforced gates, and entries get rechecked, not just written once.** Every entry has to pass validation scripts that check far more than syntax — required evidence, sourcing, and confidence caveats all have to be present before a build can succeed. Each new or substantially changed entry is also checked against its sources by a separate AI review before it goes out ([how TAP uses AI](#ai)). After publishing, entries are rechecked when new reporting adds to the story, when a scheduled date such as a hearing or deadline passes, when a reader requests an update, or when an automated check finds that part of an entry has fallen behind the rest. Entries due for a recheck are worked through in batches, reader requests first, and corrections get made when something's found to be out of date ([how entries are rechecked and corrected](rechecks.html)) — this has already caught and fixed real errors, like an entry about active litigation that had actually been dismissed months earlier.

<h2 id="ai">How TAP uses AI, and guards against its errors</h2>

Entries in the curated trackers are drafted with AI (Anthropic's Claude) and checked against their sources by a separate AI review. A person sets the rules and makes the judgment calls, but does not read every entry before it publishes.

Ask TAP answers are also researched and drafted with AI. They get lighter checks, so not every safeguard below applies to them.

AI can invent facts, misquote people and mix up dates. That is often called hallucination. TAP treats every AI-written claim as unverified until it has been checked against a source. The safeguards below apply to new and substantially changed entries in the curated trackers.

### How a separate AI review helps

An AI that has just written a draft is poorly placed to catch its own mistakes. It tends to trust what it already wrote, and a confident guess can look the same to it as a fact. So the review is a separate job, done by an AI that did not write the draft:

1. **It starts from the sources, not the draft's reasoning.** For each new or changed fact, the reviewer goes to the cited page and checks that the page really says it.
2. **It has a different job.** The drafter's job is to write the story. The reviewer's job is to find what is wrong with it, using a checklist of mistakes AI has made in past TAP drafts.
3. **It reads the whole entry.** A mistake fixed in one place can survive in another, so the reviewer looks for the same error everywhere in the entry.
4. **It has to show its evidence.** The reviewer does not change the entry itself. It reports each problem with the exact wording, what the source says and a proposed correction.
5. **Serious errors get another review.** After a serious error is corrected, the correction is checked again.

A recheck that finds nothing new adds no new facts, so it skips this review.

### What the review looks for

1. **Quotes**: word for word on the page, not stitched together, and credited to the right speaker.
2. **Dates**: matching the source, and in an order that makes sense. A page published before an event can't be proof of it.
3. **People**: the right person, with the title they held on that date.
4. **Figures**: the right scope, such as one office or a whole agency, one year or several, proposed or enacted.
5. **Allegations**: not stated as fact.
6. **Current status**: whether a later ruling, reversal or deadline has changed the story.

### Other safeguards

1. **Only pages actually read count.** Search results are used to find sources, not as evidence, because search summaries can contain invented details. If a page can't be opened, it can't be quoted.
2. **Source text is saved.** The text of cited pages TAP can open is kept, so a claim can be checked again later against what the page said.
3. **Original records come first.** Court facts are checked against dockets and filings before news stories, and claims that a law passed are checked against official congressional records, wherever those are available.
4. **Copies don't count twice.** The same wire story printed by several outlets is one source, not several.
5. **Software checks every entry.** Ordinary software, not AI, checks for required evidence, sources and confidence notes, and for dates that are out of order. An entry can't publish until new problems it finds are fixed.
6. **Software also flags warning signs.** One check compares dollar figures and exact dates with the cited pages. Another notices when an edit removes most of a section. These are warnings and do not block publishing.
7. **TAP's own analysis is labeled.** Where an entry gives TAP's view of why something happened, it is marked as analysis, not sourced fact.
8. **Judgment calls go to a person.** Examples are dropping a central claim or taking on a new storyline.

### What this can't guarantee

These steps reduce errors but don't eliminate them. The drafter and the reviewer are both AI, so they can share a mistake. Some sites also block automated readers, which makes their pages harder to check. That is why entries link to their sources: check anything you doubt, and use **Request an update for this entry** if something is wrong.

## Read more

1. [How TAP labels legal questions](legal-labels.html)
2. [Facts, figures and estimates](facts-and-estimates.html)
3. [How entries are rechecked and corrected](rechecks.html)
4. [About TAP](about.html): how TAP started and how information is presented.
