# How accuracy is built in

**Raw reporting gets filtered and deduplicated before it becomes an entry.** A single policy announcement can spawn dozens of overlapping news stories across days or weeks; those get clustered into one event and checked for specifics — a named official, a cited statute, a quantified impact — before anything is written up, rather than being treated as dozens of separate, thinner stories.

**Primary sources come first, wherever they exist.** What's available differs by subject across the five curated trackers. For example, Corporate Deregulation and Cabinet-Level Accountability lean most heavily on agency filings, court dockets, Federal Register entries, and GAO or Inspector General findings; Government Service Redirection leans more on investigative and mainstream reporting, since primary documentation is often thinner for that kind of change. In every case, the strongest available source type is used first, and the entry says which kind of source it's relying on.

**Entries are framed to a legal standard, not a political one — and lawful conduct is never inflated into something it isn't.** In the Cabinet-Level Accountability tracker, entries alleging an actual statutory or constitutional violation lay out the legal elements that would need to be proven, then map specific evidence to each element. Entries about conduct that's lawful but still accountability-relevant — a pardon, a personnel removal, an appointment — are labeled as an accountability concern instead, never dressed up as an alleged violation. Alleged conduct and proven conduct are always kept distinct — an open investigation is never presented as a settled finding.

**Facts and modeled estimates are kept strictly separate.** Verifiable government actions — a signed directive, an administrative stay, a formal notice of proposed rulemaking — are documented on their own. Any modeled figure layered on top, like an estimated cost, job loss, or health impact, has to cite the specific agency analysis or academic source that produced it, so a reader can tell a documented fact from a projection.

**Every entry carries a confidence note.** This is a plain-language flag for how strongly an entry should be relied on — whether the sourcing is solid, contested, or still developing. A user can see at a glance whether they're looking at something well-established or something with acknowledged limits.

**Individuals are named, not vague institutions.** Whether it's a Cabinet official facing statutory liability or an agency administrator driving a regulatory rollback, an entry says which specific official did what, wherever it can be documented, rather than attributing an action to "the administration" generically.

**Genuine disputes get fair treatment.** If a fact or characterization is actually contested, the entry says so and presents the other side's rationale — it doesn't quietly pick a side.

**Nothing publishes without clearing code-enforced gates, and entries get rechecked, not just written once.** Every entry has to pass validation scripts that check far more than syntax — required evidence, sourcing, and confidence caveats all have to be present before a build can succeed. Each new or substantially changed entry is also checked against its sources by a separate review before it goes out. After publishing, entries are rechecked when new reporting adds to the story, when a scheduled date such as a hearing or deadline passes, when a reader requests an update, or when an automated check finds that part of an entry has fallen behind the rest. Entries due for a recheck are worked through in batches, reader requests first, and corrections get made when something's found to be out of date ([how entries are rechecked and corrected](rechecks.html)) — this has already caught and fixed real errors, like an entry about active litigation that had actually been dismissed months earlier.

## Read more

1. [How TAP labels legal questions](legal-labels.html)
2. [Facts, figures and estimates](facts-and-estimates.html)
3. [How entries are rechecked and corrected](rechecks.html)
4. [About TAP](about.html): how TAP started and how information is presented.
