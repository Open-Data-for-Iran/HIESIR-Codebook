# Data files

Where everything lives, what each column means, and how to load the files without losing the leading zeros.

See [Codebook concepts](concepts.md) for annual keys, raw-code corrections and a worked example of a merge.

!!! tip "Just looking up an item?"
    The [explorer](explorer.md) answers most questions without opening a CSV.

## Quick start

Open the results from the repository root, or pass the path to an unpacked
0.3.x, 0.4.x or 0.5.x data release containing `datapackage.json`. This reads local files only.

```python
from hiesir_codebook import Codebook

cb = Codebook(path="output/5_results")
print(cb.years)  # covered questionnaires
print(cb.version)  # None for local results without a release descriptor
print(cb.tables.items.head())
print(cb.classification(year=1403).categories_for("011111"))
```

`cb.tables` exposes Polars frames by name. Codes keep their leading zeros.
`cb.tables.years` includes unsupported years and their status. Use
`cb.register(combined)` with the [local clothing example](classifications.md)
to add an annual scheme to this instance. Read it with
`cb.classification("my_expenditure", year=1403)`. Registering a second
scheme with the same name and year raises `ValueError`.

### Read individual CSVs with pandas

```python
import pandas as pd

TEXT = {"code": str, "sub": str, "expenditure_code": str}
q = pd.read_csv("output/2_corrected/questionnaire_1403.csv", dtype=TEXT)
items = q[q.kind == "item"]

series = pd.read_csv("output/3_items/series.csv", dtype={"expenditure_code": str})  # code, label, recall
changes = pd.read_csv("output/3_items/changes.csv")  # 1 -> 1 changes, merges, splits

# or the results: one table per thing, with English labels
crosswalk = pd.read_csv(
    "output/5_results/items.csv", dtype={"expenditure_code": str, "code": str, "sub": str}
)

# join with the raw data, which stores codes as numbers
items = items.assign(Commodity_Code=items.expenditure_code.astype(int))
```

The same files can be downloaded from this site:
[2_corrected/questionnaire_1403.csv](2_corrected/questionnaire_1403.csv) (any year in place of 1403),
[3_items/series.csv](3_items/series.csv), [3_items/changes.csv](3_items/changes.csv),
[4_groups/groups.csv](4_groups/groups.csv), [4_groups/members.csv](4_groups/members.csv), [4_groups/changes.csv](4_groups/changes.csv) and [4_groups/header_changes.csv](4_groups/header_changes.csv); the results: [5_results/years.csv](5_results/years.csv), [5_results/pdfs.csv](5_results/pdfs.csv), [5_results/sections.csv](5_results/sections.csv), [5_results/headers.csv](5_results/headers.csv), [5_results/items.csv](5_results/items.csv), [5_results/series.csv](5_results/series.csv), [5_results/groups.csv](5_results/groups.csv), [5_results/changes.csv](5_results/changes.csv), [5_results/change_series.csv](5_results/change_series.csv), [5_results/group_changes.csv](5_results/group_changes.csv), [5_results/group_header_changes.csv](5_results/group_header_changes.csv), [5_results/code_corrections.csv](5_results/code_corrections.csv) and [5_results/code_usage.csv](5_results/code_usage.csv).

| File | One row per | Details |
|---|---|---|
| `2_corrected/questionnaire_<year>.csv` | section, group header or item of that year | [CSV columns](#csv-columns) |
| `2_corrected/autocorrect/canonical.csv` | label printed in several ways, with the one wording its group gets and why | [Corrections](methods/corrections.md) |
| `2_corrected/autocorrect/words.csv` | word fixed automatically: learned from the groups of labels, folded (ی, ک, hamza), one form of a word an item prints two ways, or found with hazm's word list, with its kind, uses and evidence | [Corrections](methods/corrections.md) |
| `3_items/series.csv` | series: one code with one label and one recall period (`recall_period`), followed while all stay the same | [Stage 1](methods/items.md#stage-1-series) |
| `3_items/changes.csv` | change between series: relabeled, recoded or recall_changed (1 → 1), or a merge, split or regrouping between sets of series; every change ends the series before it and starts those after it | [Stage 2](methods/items.md#stage-2-changes) |
| `3_items/suggested/changes.csv` | change the code found, as it found it: no id, no decision, no note | [Suggestions and decisions](methods/items.md#who-decides) |
| `4_groups/groups.csv` | group: one header with its code and label, while the series under it stay the same; `printed` false where the questionnaire does not print it and it is made from its items' prefixes | [Groups](methods/groups.md) |
| `4_groups/members.csv` | item and year: its group at levels 2, 3 and 4 | [Groups](methods/groups.md) |
| `4_groups/changes.csv` | content change: two groups that items went on between (continued, split, merged, regrouped), with a `score` of how compatible they are; found by the code | [Content changes](methods/groups.md#content-changes) |
| `4_groups/header_changes.csv` | header change that curated/ states: relabeled, recoded (1 → 1), split, merged or regrouped | [Header changes](methods/groups.md#header-changes) |
| `4_groups/suggested/header_changes.csv` | header change the code found, as it found it: no id, no decision, no note | [Header changes](methods/groups.md#header-changes) |
| `5_results/items.csv` | item and year: its Persian label (normalized, and as printed and intended) and English label, series and group at levels 2, 3 and 4, and where it is printed: the crosswalk to join with the household data | [Results](#results) |
| `5_results/series.csv`, `groups.csv` | series or group, with `label_fa` and `label_en`; a series also with the changes that started and ended it (`starts`, `ends`) | [Results](#results) |
| `5_results/changes.csv`, `group_changes.csv`, `group_header_changes.csv` | change between series, in what groups hold, or in a group's header, as in `3_items/` and `4_groups/`, text columns named `from_label_fa` / `to_label_fa` | [Results](#results) |
| `5_results/change_series.csv` | series on one side of a change: `from_series` / `to_series` in long form | [Results](#results) |
| `5_results/group_header_change_groups.csv` | group on one side of a header change: `from_group` / `to_group` in long form | [Results](#results) |
| `4_groups/header_change_flows.csv`, `5_results/group_header_change_flows.csv` | what went where inside a header change: a group change, typed moved, split_off, merged_in or part by how much of each group it is | [What went where](methods/groups.md#what-went-where) |
| `5_results/years.csv` | year from 1363 to 1403: `covered`, `old_code_scheme` (1382), `scan_only` or `no_pdf`, with its PDFs and items, and a note on the status in English and Persian (`note_en`, `note_fa`) | [Results](#results) |
| `5_results/pdfs.csv` | questionnaire PDF: `data/pdfs.csv` with its download `url` | [Results](#results) |
| `5_results/sections.csv`, `headers.csv` | section or group header as printed that year; a section with its `label_en` and `recall_period` (`month`, `12_months`), a header with its `group_id`; `page` and the box are empty where nothing was printed (1383 section 2: page 14 of that PDF is blank, the section is copied from 1384); a section with a note in English and Persian (`note_en`, `note_fa`) where there is something to know, from `curated/5_results/section_notes.csv` | [Results](#results) |
| `5_results/alerts.csv`, `alert_series.csv` | alert: what to know before comparing series across a year when the questionnaire's text does not show it, in English and Persian; `alert_series.csv` names its series, and `series.csv` lists a series' alerts (`alerts`). Read them first: `A0001`, the surgeon fees of 063147 and 063148 reported with the hospital bill from 1397 | [Results](#results) |
| `5_results/bundles.csv`, `bundle_series.csv`, `bundle_years.csv` | sets of series whose total is comparable across their years: level 1 follows one code a year through label, code and recall changes; a higher level adds up the bundles a merge, split or regroup joined (`parent`, `level`, `width`, `first_year`, `last_year`, `year`, `changes`, `series`). `bundle_series.csv` lists each bundle's series, `bundle_years.csv` the series and `codes` to add up each year | [Bundles](methods/items.md#bundles) |
| `5_results/code_corrections.csv`, `code_usage.csv` | `curated/data/code_corrections.csv` and `data/code_usage.csv`, the raw data's code as `raw_code`, `occurrence` as `households` | [Results](#results) |

The `changes.csv` files outside `suggested/` are the results: every row in
them is confirmed, amended or added by a row of `curated/`, with the
`decision` and its `note`. The code decides nothing on its own; what it
suggested is in `suggested/`, without ids or decisions.

## Results

Starting with data version 0.5.0, `questionnaire_corrections.csv` records
structural corrections and their reasons. Inspect them with
`item.source.corrections`. Older packages lack this table and return an
empty tuple even when a correction was made.

`output/5_results/` gathers what a user of the codebook needs into one flat
folder, without knowing the stages. Nothing in it is decided anew: it joins
`2_corrected/`, `3_items/` and `4_groups/` with the English labels kept by
hand in `curated/2_corrected/labels_en.csv` (one per section wording),
`curated/3_items/labels_en.csv` (one per series) and
`curated/4_groups/labels_en.csv` (one per wording of a group header). Every text column is
`label_fa` or `label_en`.

The English labels take their wording from COICOP's English titles where
those fit the Persian; they are not a COICOP classification. A term with no
proper English name stays in English letters (`Charghad`, `Kalbas`). Each
label file has a `note` with what was checked and a `source` with where.

The build checks that every item has one series and a group, and that
every series and group has an English label and no label names one that is
gone.

The same files, without the BOM, are released as a data package: a zip
with a `datapackage.json` that gives every column its type, meaning and
allowed values, and the keys between the files. `uv run hiesir-codebook
package` makes it in `dist/package/` and checks it against its own schema;
it is tagged `data-v<version>`. A patch version corrects data, a minor one
adds a year, changes, columns or files, and a major one renames or removes
a column.

## Folders

| Folder | Content | In git | Edited by |
|---|---|---|---|
| `data/` | external inputs: the PDFs, the code usage table | the code usage table and `pdfs.csv` (the PDFs are in a GitHub release) | nobody (only replaced) |
| `curated/` | hand-kept decisions: `2_corrected/` (`misreads.csv`: where the PDF reader got the page wrong; `corrections.csv`: item and header fixes; `typos.csv` and `writing.csv`: hand fixes of print errors and of how words are written; `labels.csv`: row decisions on labels; `wordings.csv`: one wording for an item; `words.csv`: words hazm lacks; `header_exceptions.csv`; `labels_en.csv`: English labels of sections), `3_items/` (`changes.csv`; `labels_en.csv`: English labels of series), `4_groups/` (`changes.csv`; `labels_en.csv`: English labels of groups): the decisions for the `output/` folder of the same name; `data/` (`code_corrections.csv`): wrong codes in the raw data, kept for later | yes | people |
| `output/` | every stage's result: `1_extracted/`, `2_corrected/`, `3_items/`, `4_groups/`, `5_results/` and `metrics.json` (the figures of the build, which these pages quote) | yes | the pipeline only |
| `reports/` | review aids: `change_evidence.csv` (household counts behind each change) and `code_reuse.csv` (codes reused for another item) | no | the pipeline only |

## CSV columns

| Column | Meaning |
|---|---|
| `section` | بخش number |
| `kind` | `section`, `header` (group row) or `item` |
| `level` | 2–4 for group headers, 5 for items |
| `code` | code as printed, normalised: `0111`, `091 A`, `01111, 01112` |
| `sub` | two-digit item sub-code |
| `expenditure_code` | full code of an item: `code` digits followed by `sub` (`0111` + `11` → `011111`); empty for sections and headers |
| `description` | item description, or the full section title for section rows; in `2_corrected/` the normalized one: no two differ only in how they are written |
| `printed` | `2_corrected/` and `5_results/items.csv`: the description as the PDF prints it: as in `1_extracted/`, with the misreads of `curated/2_corrected/misreads.csv` put right; empty for rows not printed in the PDF |
| `intended` | `2_corrected/` and `5_results/items.csv`: the description as the form meant it: `printed` with the row corrections of `corrections.csv` and the typos of `typos.csv` fixed, still written as printed (spacing, punctuation and spelling as the PDF has them); `description` (`label_fa` in `items.csv`) is this label normalized |
| `page` | 1-based PDF page |
| `top`, `bottom`, `left`, `right` | the table row it is printed in on that page, in points (1/72 inch) from the page's top-left corner: between the row's rules and across the table's outer borders (where a row has no rule, the extent of its code line and wrapped description lines); empty for rows not printed in the PDF, such as a section copied from another year. The explorer uses them to highlight the row on the printed form |

"Expenditure code" covers goods and services alike (rent, tuition, insurance,
transfers), following the questionnaire's "شرح هزینه". It is the same code the
raw data calls `Commodity_Code`.

Codes are text and keep their leading zero (`011111`): COICOP divisions 01–09
start with 0, and the zero is part of the code. The raw data stores codes as
numbers (`11111`), so join on `int(expenditure_code)`. In pandas, read with
`dtype={"code": str, "sub": str, "expenditure_code": str}`. Opening a CSV
directly in Excel strips the zeros on screen, so use Data → From Text/CSV and
set those columns to Text.

The files are UTF-8 with a BOM so Excel displays the Persian text correctly,
with LF line endings (enforced by `.gitattributes`) so diffs are clean on every OS.

## Coverage

"Raw-data codes missing" counts codes that occur in that year's raw data but
not in the questionnaire, before → after the corrections.

| Years | Raw-data codes missing | Notes |
|---|---|---|
| 1383 | 7 → 1 | Section 2 page blank in the PDF; the one left, `231`, is not an item code |
| 1384 | 1 → 0 | |
| 1385 | 0 | |
| 1386 | 9 → 0 | Code typos on page 27 and elsewhere |
| 1387–1389 | 0, 5, 1 | The ones left are reported by 1–2 households each |
| 1390–1403 | 0 | 1395, 1396, 1399 and 1402 go through the glyph repair |
| 1363–1381 | n/a | Scanned images only; needs OCR |

During development the extracts were also checked against the earlier
hand-made workbooks: item codes matched, and 96–99% of descriptions matched
for 1390–1403. The remaining differences were manual edits (typo fixes,
Persian digits, later wording), not extraction errors.

## Input files

The PDFs are kept out of git (see `.gitignore`; the `questionnaires` release holds them,
and `data/pdfs.csv` lists them with their size and SHA-256; `hiesir-codebook pdfs download`
fetches and checks them); the code usage table is in git. All are expected in `data/`:

```
data/
  pdf/questionnaire_<year>[_urban|_rural].pdf
  pdfs.csv
  code_usage.csv
```

The code usage table is in long format, one row per year and code (1363–1403):
`year`, `expenditure_code` (a number, as the raw data stores it: `11111`),
`occurrence` (households that reported it) and `expenditure_share` (its percent
of that year's expenditure; may be empty). It is made from the raw data by
hbsir, which first puts every
expenditure on a yearly basis (divided by the table's recall period, 30 or
360 days, times 360), so a share needs no adjustment for the recall period.
The household count does: a household is counted when it reported the code
over the recall period, so a longer period counts more of them.

Use `--data <folder>` to point the CLI somewhere else.
