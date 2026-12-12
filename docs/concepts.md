# Codebook concepts

**Search across years. Choose a year to identify an item or category.**
The year tells you which questionnaire, wording and membership you are starting from.

This page defines the planned Python interface. The [annual classification
example](classifications.md) works today. The examples using `cb` describe
queries to be implemented in later roadmap steps.

## What identifies a result?

All keys below refer to one data release.

| Concept | Identity | Example |
|---|---|---|
| Item | Year and canonical expenditure code | 1388, `011241` |
| Classification | Name within the open codebook | `questionnaire` |
| Category | Classification, year and category code | `questionnaire`, 1388, `01124` |
| Change | Recorded change ID within the release | `C0013` |
| Bundle | Derived from a reference selection, requested years and comparison rules | The annual codes needed to compare a total |

For reproducibility, record the data version or build commit. Include the version
of any local classification and the comparison settings when saving a bundle.

## Follow an item through a merge

In 1388, ready-to-cook hamburgers and kebab loghmeh, cutlets, and steaks had
three separate codes. In 1389 the questionnaire combined them under `011241`.

| Year | Category path in the questionnaire | Item codes for the combined total |
|---|---|---|
| 1388 | `011` → `0112, 0113` → `01124` | `011241`, `011242`, `011243` |
| 1389 | `011` → `0112, 0113` → `01124` | `011241` |

Starting from the **1389** item, take all three earlier codes to reconstruct
the total. Starting from **1388** code `011241` alone, the later total cannot
isolate just that item. The broader bundle is an alternative that expands
the 1388 selection. History should show the merge and explain this trade-off.

```python
item = cb.item(1389, "011241")
category = cb.category(1389, "01124")
history = item.history()
history.changes
history.bundles
```

## Look up an item

Use the complete `expenditure_code` string from [items.csv](data.md), including
leading zeros. Codes can have five or six digits. The shorter `code` column
in that file is only part of the expenditure code.

Use an integer to match the numeric value of the canonical codes in that year.
For example, `cb.item(1389, 11241)` selects `011241`. A string is an exact
key. Never pad every code to six digits or guess among numeric matches.

Raw household-data corrections apply when preparing a join. In 1383, raw
value `231` maps to `023111` through `code_corrections.csv`. The questionnaire
lookup for integer `231` does not apply this substitution.

## Find a category

The default classification is `questionnaire`. A section organizes questions
and records their recall period. A category organizes items. An independent
classification can combine monthly and annual clothing while preserving the
section and recall period of each item.

For example, with a locally installed commodity classification:

```python
matches = cb.search("rice", classification="commodity", kind="category")
rice = cb.category(1403, "rice", classification="commodity")
```

Search can group repeated matches for display. Each result must retain its
classification, code and actual matching years, including gaps. A repeated
label or code is no evidence of continuity. Even a reusable definition such
as rice needs a year to select its members. The experimental `Category` in
the [classification model](classifications.md) holds reusable definition data.
The annual classification supplies its name and year.

For questionnaire lookup, copy the entire category code. In 1403,
`01111, 01112` is one combined header. `0314 M` and `0314 A` are distinct.
Preserve punctuation and suffixes. A component or prefix is useful in search
but cannot stand in for the full key. If the same code means different things
in two years, select each year separately. Within one classification and year,
conflicting definitions for one code are invalid.

The [group tables](methods/groups.md) store historical headers. For a given
year, follow `group_l2`, `group_l3` and any `group_l4` on each item to
`groups.csv`. Read the category code and label there. These annual paths
determine membership and parents, including inferred headers. Some paths
end at level 3. Headers with no printed location still have a category key.

## Interpret a change

An annual text difference is an observation. A [recorded item change](methods/items.md)
is a decision linking the complete sets of items before and after a transition.
Spacing differences remain available in the full history. A bundle is calculated
from the evidence and the user's comparison rules.

The current tables use `C` for item decisions, `GH` for category header
decisions and `GC` for calculated category composition links. These IDs
are numbered during the build and can change across releases. Cite the data
version, year and participants with the ID. When updating, verify the participants
before reusing a saved ID. A disappearance with no recorded successor leaves
the destination unknown.

## Query behavior

| Request | Contract |
|---|---|
| One item, category, classification or recorded change | Return one object. An unknown key in covered data raises `KeyError`. |
| Missing required year, invalid year or ambiguous lookup | Omitting a required argument raises `TypeError`. Unsupported years and ambiguous matches raise `ValueError` with available years or candidate keys. |
| Search, item/category lists, changes, predecessors or successors | Always return a collection, including for zero or one match. No year on search means all covered years. |
| History | Return one history with collections of annual items, changes, alerts and candidate bundles. Keep gaps visible. |
| Strict comparison | Return one justified bundle. If coverage or equivalence cannot be established, raise `ComparisonUnavailable` with reasons and available alternatives. |

An absent item in a covered year differs from an unsupported questionnaire.
Neither justifies zero spending. A gap, an unknown assignment or an uncertain
link cannot establish exact equivalence.
