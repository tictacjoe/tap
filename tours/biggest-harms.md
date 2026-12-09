title: Biggest harms
goal: See who was hurt across every tracker, worst harms first, and how sure each one is
group: finding
order: 3

## One list of harms
target: result-count
action: open-tracker harms

**Harms** pulls the harm named in each curated entry, from every tracker, into one list. The line at the top counts them by certainty.

## Worst first
target: harms-tiers
action: scroll-to

Harms are ranked in this order: **life and health** first, then **money harm that puts life or health at risk**, then **money**. Other harms, such as to rights or to institutions, follow by kind.

## How sure is it?
target: filters
action: set-filter documented

Every harm carries a certainty. **Documented** is on the record: an official record, a court finding or an admission. **Projected** means the action happened and the harm is expected. **Alleged** means critics claim it and it is disputed, or there is no official record. **Averted** was blocked or withdrawn before it took effect. Documented harms are the hardest to dispute, so lead with them. Here **Certainty** is set to **Documented**.

## Narrow by kind
target: filters
action: set-filter physical

**Kind** narrows the list to one sort of harm. Together with **Certainty**, the list now shows documented **Physical / life** harms.

## Each harm, one card
target: first-result
action: scroll-to

Each card gives what happened, **Who** acted, who was harmed, what is **At issue** and the **Status**, with its certainty tag on top. Click the headline to open the full entry and its sources.

## Clear the filters
target: filters
action: set-filter all

Set **Kind** and **Certainty** back to **All** to see every harm again, or sort by when entries were updated to see the newest.
