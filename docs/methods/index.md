# Methods

How the questionnaires are corrected, how items are matched across years, and
what the verification found. The build runs in stages, each reading the one
before it:

<!-- diagram: pipeline -->

<div class="grid cards" markdown>

-   :material-pencil-ruler: **Corrections**

    ---

    From the print to what was intended: the listed fixes to codes and labels,
    the punctuation and spelling rules, the automatic word fixes, and the
    checks against the raw data.

    [Corrections](corrections.md)

-   :material-transit-connection-variant: **Matching items**

    ---

    Series and changes: how an item is followed through relabeling,
    recoding, merges and splits, who decided each change, and what the
    household counts showed.

    [Matching items across years](items.md)

-   :material-file-tree: **Groups**

    ---

    The headers printed above the items, followed the same way, and what the
    `M` and `A` suffixes mean.

    [Groups across years](groups.md)

-   :material-code-braces: **The code**

    ---

    Reading the PDFs, repairing broken fonts, and which module does what, for
    those who change the pipeline.

    [How the code works](internals.md)

</div>

## Terms

| Term | Meaning |
|---|---|
| **item** | one row of one year's questionnaire: an expenditure code and its label, e.g. `011241` «همبرگر آماده برای طبخ» in 1383; identified by year and code |
| **section** | a numbered part of the questionnaire, e.g. section 1, food bought in the past month; section 13, purchases in the past 12 months |
| **group** | a header printed above items (levels 2–4), with its code and label, while the series under it stay the same; like a series, any change starts a new group; its id is `G-`, its code and first year, e.g. `G-01124-1383` |
| **series** | an item followed across years while its code and label stay the same (differences only in spacing, ZWNJ, punctuation, hamza, digits or the case of Latin letters do not count; any other change, a gap of more than two questionnaires, or a break where the same label comes to mean more or less, starts a new series); its id is `S-`, its code and first year, e.g. `S-011241-1384` |
| **change** | what happened to an item between two years; its `type` says what: `relabeled` (the same code, a new label), `recoded` (a new code) and `recall_changed` (the same item asked over another recall period) join one series to one, `merged`, `split` and `regrouped` sets of series; every change ends the series before it and starts those after it, so a long time series follows its changes |
| **content change** | how two groups relate, read from where their items went (`continued`, `merged`, `split`, `regrouped`), with a score of how compatible they are; found by the code, decided by no one |
| **header change** | what happened to a group header between two years: one header going on as another, under a new label (`relabeled`), recall period (`recall_changed`) or code (`recoded`), or under the same code with items added or dropped (`continued`); or one divided among several (`split`), several joined (`merged`) or both (`regrouped`); stated in `curated/`, as item changes are |
| **flow** | what went where inside a header change: from one header to another, how much of the one before went (by its share of expenditure) and how much of the one after came from it (`moved`, `split_off`, `merged_in`, `part`) |
| **decision** | a row in `curated/` that states a change that happened, or (`unrelated`) that a suggestion is none; the results say how each stated change relates to the code's suggestions (`confirm`, `amend`, `add`), and a suggestion a stated change covers is replaced; every suggestion is settled, the code decides none |
| **alert** | what a data user must know before comparing series across a year when the questionnaire's text does not show it, such as a shift in reporting; never a change, since the changes follow the text only; its id is `A` and a number, e.g. `A0001` |
| **bundle** | a set of series whose total is comparable across their years: level 1 follows one code a year through label, code and recall changes; a merge, split or regroup makes a bundle one level up that adds up the bundles on its two sides |

Every item belongs to exactly one series, and every item sits under one group at each level.
