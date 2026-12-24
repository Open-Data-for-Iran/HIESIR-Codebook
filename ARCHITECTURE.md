# Architecture and data decisions

## Classification boundary in data 0.7.0

The 1382 questionnaire adds annual records to the existing tables. Keep its 3+2 digit codes separate from 1383 onward when building series, header histories and change candidates. A code match alone cannot establish continuity. Default questionnaire histories stay within the reference classification. Explicit requests across the boundary show missing years and a warning. Research classifications can span both.

The production pipeline records what was observed, corrected and inferred.
Researchers can open the published data without a checkout, PDFs or matching
software. A history explains links over time. Establishing which expenditures
can be added together requires a reference definition and comparison rules.

## Where a change belongs

| Question | Owner |
|---|---|
| How do we rebuild the data? | [Production orchestration](src/hiesir_codebook/production/build.py) |
| What was printed and how did we correct it? | [Extraction](src/hiesir_codebook/extraction/) and [correction](src/hiesir_codebook/correction/) |
| Which historical relationships does the evidence support? | [Linking](src/hiesir_codebook/linking/) and [curated decisions](curated/) |
| What do we publish? | [Results](src/hiesir_codebook/results.py), [current columns](src/hiesir_codebook/storage/columns.py) and [field and key definitions](src/hiesir_codebook/storage/schema.py) |
| Which data can readers trust structurally? | [Loader](src/hiesir_codebook/storage/loader.py) validates tables and resolves versions. [Index](src/hiesir_codebook/storage/index.py) checks cross-table invariants. |
| How does a researcher ask a question? | [Public objects](src/hiesir_codebook/api/) and [annual classifications](src/hiesir_codebook/classifications.py) |
| Which observations and events answer it? | [Queries](src/hiesir_codebook/query/) |
| How much evidence should the user see? | [Displays](src/hiesir_codebook/display/) |
| How does a person check a curated decision? | [Review tools](review/), used by the notebooks and kept out of the installed package |

Installing the package brings only what reading a release needs. The pipeline's
libraries are the `build` extra, which the `dev` group includes in a checkout.

The offline reader and the release checker share type, constraint and key
checks. The release checker additionally requires a matching descriptor and
UTF-8 files without a BOM. Local CSVs can retain the BOM for spreadsheet users.

## Published evidence in 0.6.0

Each name below identifies a CSV in `output/5_results/`. All 18 retain the
same columns and contents as the 0.5.0 snapshot.

| Tables | Why retain them |
|---|---|
| `years`, `pdfs` | Distinguish absent sources, excluded years and covered questionnaires. Identify the original documents. |
| `sections`, `headers`, `items` | Preserve annual wording, printed locations, recall context and questionnaire membership. |
| `series`, `groups` | Identify the segments referenced by decisions. Repeated codes alone cannot reconstruct these boundaries. |
| `changes`, `group_header_changes` | Preserve complete item and header decisions, notes and review status. |
| `change_series`, `group_header_change_groups` | Provide relational keys for each participant. Check these against the compact lists on decisions. |
| `group_changes`, `group_header_change_flows` | Preserve measured overlap, partial movement and uncertainty without rerunning matching. |
| `alerts`, `alert_series` | Connect reporting evidence to every affected segment, including changes invisible in the wording. |
| `questionnaire_corrections` | Explain corrections to the source questionnaire. |
| `code_corrections`, `code_usage` | Keep raw household codes, exceptions and observed usage distinct from questionnaire text. |

## Why retire precomputed bundles?

The former algorithm joined one-to-one changes into chains and joined chains at
merges and splits. For example, [B0056](tests/fixtures/legacy_bundles/bundle_years.csv)
selects the same three codes in 1383 and 1384. Yet decision C0012 records that
one of those codes broadened to include kebab loghmeh. A connected chain alone
cannot establish that the totals measure the same goods.

Data 0.6.0 drops `bundles.csv`, `bundle_series.csv` and `bundle_years.csv`.
Use the original 0.3–0.5 release and `cb.bundle_history(id)` to reproduce an
old selection. Commit `0c741b0` contains the complete baseline and generator.
The retained fixture is a historical example, not a target for the new solver.

## Before comparison

Keep the original reference, annual membership and whole transition together.
An annual selection uses canonical string codes. A year with an observed category
and no fully assigned items has an empty selection. An unavailable year has no
entry. Keep partial and unknown assignments accessible on the category.
Never use the compressed display periods as comparison input.

Step 7 must decide how to handle scope changes, small omissions and partial
links. For `044 M` in 1383, following a small link to `056 M` adds an entire
category in 1384. Its expenditure shares are upper bounds. No tolerance or
allocation rule is implied by the history.

## Rebuilding

The tracked inputs to `build --no-extract` include `output/1_extracted/`,
`output/2_corrected/autocorrect/{canonical,words}.csv`, `curated/` and
`data/{code_usage,pdfs}.csv`. The correction dictionaries are generated
separately by `autocorrect`. The [isolated build test](tests/test_production.py)
checks that these inputs reproduce every published table byte for byte.

Further cleanup can separate matching heuristics from recorded decisions.
Keep the draft review path usable before publication. Keep the explorer's correction inputs until its
use of the original source fields has been checked.
