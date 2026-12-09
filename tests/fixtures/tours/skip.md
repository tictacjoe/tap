title: Skip fixture tour
goal: Prove that a step whose target is missing is skipped
group: start
order: 2
entry: prosecution/abrego-garcia-vindictive-prosecution-2025-2026
hidden: yes

## First
target: top-bar
The first step points at the top bar.

## Missing
target: fact:key_events/999
This fact does not exist, so the player skips this step.

## Last
target: search-box
The last step points at the search box.
