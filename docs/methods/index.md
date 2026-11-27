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

    Chains, changes and series: how an item is followed through rewording,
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
| **group** | a header printed above items (levels 2–4), followed across years while its code is printed, skipping at most two questionnaires; unlike a chain, a reworded label keeps the group, and only a header reused for something else starts a new one; its id is `G-`, its code and first year, e.g. `G-01124-1383` |
| **chain** | an item followed across years while its code and label stay the same (differences only in spacing, ZWNJ, punctuation, hamza or digits do not count; any other change, or a gap of more than two questionnaires, starts a new chain); its id is `C-`, its code and first year, e.g. `C-011241-1384` |
| **change** | what happened to an item between two years; its `type` says what: `same` (reworded) and `recoded` (new code) are *continuing* changes, one chain to one, and the series goes on; `merged`, `split` and `regrouped` are *breaking* changes: they end a set of series and start another |
| **series** | chains joined by continuing changes: one good or service followed through rewording and recoding, until a merge, split or regrouping ends it; the unit for time series; its id is `I-` and the code and first year of its first chain, e.g. `I-011241-1383` |
| **group change** | how two groups relate, read from where their items went (`continued`, `moved`, `merged`, `split`, `regrouped`) |
| **decision** | who settled a change or group change (`decided_by`): the code, a row in `curated/`, or nobody yet (`open`) |

Every item belongs to exactly one chain, every chain to exactly one series, and every item sits under one group at each level.
