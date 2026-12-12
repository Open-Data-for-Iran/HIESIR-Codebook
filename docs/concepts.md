# Codebook concepts

**Search across years. Choose a year to identify an item or category.**
The year tells you which questionnaire, wording and membership you are starting from.

The [offline Python API](data.md#quick-start) supports annual browsing, search,
changes and history. Choosing the smallest comparable bundle for a period is
planned for a later step.

## Browse one questionnaire

```python
from hiesir_codebook import Codebook

cb = Codebook(path="output/5_results")
q = cb[1403]
rice = q.item("011111")
print(rice.label_fa, rice.label_en, rice.recall_period)
print(rice.category.path)
print(q.category("01111, 01112").items.to_frame())
print(q.categories(level=2))
print(cb.search("rice", kind="item")[:5].to_frame())
```

`cb.item(1403, "011111")` and `q.item("011111")` return the same annual item.
`label` defaults to English. Pass `language="fa"` to `Codebook` for Persian.
Inspect `printed`, `intended`, `section`, `alerts` and `source` on the item.
`source.bbox` gives left, top, right and bottom in PDF points. For the missing
page in 1383 section 2, the page and box are `None`. Read `source.note_en` for
the reason. Inferred categories have no source.

Use `item.categories` for the questionnaire path and `item.category` for the
deepest category. Follow `parent`, `children`, `ancestors` or `descendants` on
a category. Its `items` include fully assigned members of all descendants once.
Questionnaire levels start at 2. Local classification levels start at 1.

Search matches English word prefixes, Persian text and codes in either digit
form. Use `kind="item"` or `kind="category"` to narrow a search. With no filters
you get items and all registered categories. A named classification defaults
to categories. Add `kind="item"` to search its fully assigned items. Results
retain one row per match per year. Iterate, slice or call `to_frame()` for Polars.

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
combined = cb.item(1389, "011241")
print(combined.previous().to_frame())
merges = cb[1389].changes(kind="item", type="merged")
merge = next(c for c in merges if combined in c.after)
print(merge.before, merge.after)
print(cb.change(merge.id).note)
```

`previous()` and `next()` return collections for the adjacent year. Use
`cb.item(1395, "011241").previous(change=True)` to skip repeated observations
and go straight to the last items before the merge. A link describes the whole
transition. It does not imply that each participant equals every other one.
Code `011247` illustrates unrelated reuse. The soup item in 1383 has no
successor, even though another item has that code in 1384.

## Follow a history over a period

```python
history = cb.item(1395, "011241").history(years=[1383, 1388, 1395])
print(history.items.to_frame())
for change in history.changes:
    print(change.year, change.type, change.detail)
print(history.missing_years, history.alerts)
```

The 1395 item leads back to all three earlier constituents. You see the
1384 broadening and the 1389 merge even though neither year was requested.
`years` selects the annual rows. The reference stays fixed even if you leave
its year out. Changes and reporting alerts cover transitions between the
earliest and latest years including the reference. With no year filter,
the query covers every supported questionnaire.

Start instead with the separate cutlet item in 1388.

```python
cutlets = cb.item(1388, "011242").history()
print(cutlets.related_items.to_frame())
postal = cb.category(1385, "0811").history(years=[1385, 1386])
print(postal.categories.to_frame())
print(postal.changes)
```

The cutlet history follows its successors through the merger. The other two
1388 items appear in `related_items`. Their earlier changes stay outside the
cutlet history. Each change retains both complete sides, including participants
in omitted years. **Historical links alone do not establish equivalent totals.**

Category histories include the observed categories, their fully assigned items
and changes affecting those items. For a local classification, history lists
annual snapshots with the same classification name and code. It reports changes
in the stored labels or parent as `definition_changed` and changes in assigned
codes or assignment status as `membership_changed`. It does not infer changes
across a missing snapshot. Use `missing_years` to see requested years without
an observation on the path.

On data versions 0.3–0.5 only, pass an ID from `cb.tables.bundles` to
`cb.bundle_history(bundle_id)` to reproduce a [legacy selection](methods/items.md#bundles).
Its recorded links alone cannot establish comparability.

### Read the warnings

- A period with one item shows its label at the start of the period. When
  `011241` absorbs cutlets and steaks in 1389 the code stays the same, but the
  later total cannot isolate the earlier hamburger and kebab item.
- A reused code can identify two unrelated items. `011247` ends as soup in
  1383 and starts as meat in 1384. Missing years refer to the selected history.
- Try `cb.category(1383, "044 M").history([1383, 1384])`. Its calculated link
  to `056 M` brings in all 45 items in that category. The expenditure shares
  of 0.6% and 1.1% are upper bounds because the underlying regrouping cannot
  be allocated precisely. These percentages describe overlap. Do not use
  them as weights for constructing a comparable total.
- Human review status applies to a recorded decision. An unchecked decision
  is awaiting review. An unknown status means the data lacks that information.

## Choose how much to show

```python
h = cb.item(1385, "011113").history([1385, 1386])
print(h)
print(h.with_detail("all"))
h.plot().save("rice.svg")
```

The default `summary` groups consecutive years and keeps scope warnings,
recall changes and merges visible. Use `detail="standard"` to include
rewordings or `detail="all"` for annual wording, corrections and sources.
Here the printed rice label changes only in spacing on pages 4 and 9.
`h.visible_changes` follows the display settings. `h.changes` and `h.items`
always retain the underlying records.

The timeline shows events and warnings. Use text or notebook tables for annual
wording and exact spacing differences. In a notebook, display `h.plot()` directly. To inspect a highlighted crop,
try `cb.item(1386, "041113").source.show()`. It uses local PDFs in
`data/pdf` or `HIESIR_PDF_DIR`, with pypdfium2 and Pillow. If a preview
is unavailable, the method explains why.

## Filter changes and inspect evidence

```python
print(cb.changes(years=[1384, 1389], kind="item", type="recoded"))
print(len(cb.changes(checked=False)))
header = cb.changes(kind="category", origin="decision")[0]
for flow in header.flows:
    print(flow.change.id, flow.type, flow.from_share, flow.to_share, flow.exact)
```

The event year is the destination year. `cb.changes()` returns a tuple.
Use `year` or `years` for selected transitions. Choose one source with `origin`.

| Origin | Interpretation |
|---|---|
| `decision` | Item or header relationship. Inspect `detail`, `recall`, `note`, `decision`, `confidence`, `agent` and `checked`. |
| `composition` | Calculated link between category contents. Inspect `score` and `header_ids`. The default listing nests linked flows under their header decisions. This filter returns every composition link. |
| `observation` | An unlinked first appearance (`introduced`) or first year absent (`discontinued`). These events have no recorded ID. Coverage boundaries and internal gaps alone create no event. |

Questionnaire categories follow header decisions first, then composition links
when no decision exists in that direction. A local category has no recorded
historical links. From 0.4.0 onward, review status in the decision tables distinguishes
human-checked (`True`) from unchecked (`False`). Older 0.3.x releases and
calculated events give `None` and are excluded from both review filters.

Use `item.numeric_code` for the integer form of a questionnaire code. Check
year-specific corrections before joining household records. On a category,
`has_printed_location` indicates whether its header has a recorded page.
The earlier names `item.raw_code` and `category.printed` still work.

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

For example, after registering a local commodity classification for 1403:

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

Pass integer years. A string or floating-point year raises `TypeError`.
Search and navigation return a `Collection` with `to_frame()`. The change
lists from `cb.changes()` and histories are tuples. For all annual contributors
to a legacy bundle use `history.items.to_frame()`. Item rows have no classification
or level because the same item can belong to multiple classifications.

| Request | Contract |
|---|---|
| One item, category, classification or recorded change | Return one object. An unknown key in covered data raises `KeyError`. |
| Missing required year, invalid year or ambiguous lookup | Omitting a required argument raises `TypeError`. Unsupported years and ambiguous matches raise `ValueError` with available years or candidate keys. |
| Search, item/category lists, predecessors or successors | Always return a collection, including for zero or one match. No year on search means all covered years. |
| History | Return one history with annual rows, complete changes, related participants, reporting alerts and missing years. |
| Strict comparison (planned) | Return one justified bundle. If coverage or equivalence cannot be established, raise `ComparisonUnavailable` with reasons and available alternatives. |

An absent item in a covered year differs from an unsupported questionnaire.
Neither justifies zero spending. A gap, an unknown assignment or an uncertain
link cannot establish exact equivalence.
