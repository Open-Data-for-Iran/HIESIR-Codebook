# HIESIR Codebook Python API roadmap

The researcher starts with an expenditure item or category in one questionnaire.
The library explains its history, shows which comparisons are possible, and returns
the codes to select in each requested year.

## How to work through this plan

Steps 9.1 to 9.4 are complete. Basic discovery and canonical mappings are
available. Annual failure explanations are next. Acceptance rules remain proposals.
The item parts pilot is paused.
Reserve human usability review for the release candidate.
Treat each checkbox as a small change that can be reviewed
independently. Mark a step complete when its acceptance check passes. Add tests
alongside each change. The API examples below describe the target interface.

| Suggested Python release | Steps | Usable result |
|---|---|---|
| 0.2.0 | 0–3 | Browse a questionnaire and inspect an item or category |
| 0.3.0 | 4–6.7 | Follow changes across years, inspect original wording and review usability |
| 0.4.0 | 7–8 | Evaluate compatibility between two supplied annual selections |
| 0.5.0 | 9–10 | Find comparable bundles, check joint selections and export mappings |
| 1.0.0 | 11 | Install and use a documented, stable API |

Python releases, data releases and schema versions evolve independently.

## Target experience

```python
import hiesir_codebook as hies

cb = hies.Codebook(path="output/5_results")
item = cb.item(1395, "011241")
history = item.history()

history.items
history.changes
item.history(detail="all")

# The researcher supplies both selections.
source = [cb.item(1388, code) for code in ("011241", "011242", "011243")]
target = [cb.item(1389, "011241")]
result = cb.compatibility(source, target)
result.relationship
result.diagnostics()
cb.compatibility_series(source, [target, item])

for option in item.history(years=[1388, 1389, 1395]).bundles:
    print(option.rank, option.similarity, option.added, option.dropped)
    print(option.mapping())

# Planned acceptance, diagnostics and raw household mappings.
bundle = history.compare(years=[1388, 1389, 1395])
bundle.codes(1388)
bundle.diagnostics()
bundle.mapping(raw=True)
```

An **item** is an annual expenditure entry. A **classification** organizes items
into **categories** with annual membership. A **change** records a historical relationship. A **bundle**
is a derived set of annual selections for comparison. `Codebook` opens the data
and `History` holds a query result. Series, historical group IDs and graph
traversal remain internal.

## Phase I — Foundation

### Step 0 — Establish a reproducible baseline

**Start in** `tests/test_review.py`, `tests/test_series.py`, `curated/3_items/changes.csv`
and `uv.lock`.

- [x] Inspect the working changes before rebuilding. Keep the review decisions and
  dependency changes separate. Record which lockfile changes are intentional.
- [x] Reproduce the last observed failures with the focused command below. Make
  the review test use a fixture with known checked and unchecked rows.
- [x] Resolve the discrepancy around the 1386 merge of `054024` and `054031`
  into `054045`. The last inspection found the merge in generated results
  and absent from the working decisions. Check the evidence before deciding
  whether to retain it. Record the decision in the curated inputs.
- [x] Rebuild from the tracked extracts, review the generated diff and recreate
  the local package. Check the packaged column order against `items.csv`.
- [x] Record the baseline counts from `output/metrics.json` and the test results.
  Track outstanding human review separately from API development.

```bash
uv sync --locked --group docs
uv run --no-sync hiesir-codebook build --no-extract
uv run --no-sync pytest tests/test_review.py tests/test_series.py
uv run --no-sync hiesir-codebook package
uv run --no-sync pytest -m "slow or not slow" -rs
uv run --no-sync hiesir-codebook build --no-extract
git diff --exit-code HEAD -- output/
```

**Done when** a second build produces no further tracked differences, the package
matches the results and the applicable tests pass. Investigate any skips.

#### Baseline at 6c71b29 (2026-12-12)

Use the tracked extracts for both builds. The full test command also needs
the local questionnaire PDFs, Hazm data and Node.js. It includes the 21 PDF
extraction tests that the default pytest selection omits.

**Verification.** The focused run initially failed on a pre-checked decision
and stale generated changes. With a fixed review fixture and rebuilt results,
all 20 focused tests passed. The full suite passed all 474 tests without
skips. A second build reproduced all 96 output files byte for byte.
The local v0.3.0 package and ZIP matched all 20 result CSVs after removing
the UTF-8 BOM from the results. In `items.csv`, `printed` and `intended`
precede `label_fa` and `label_en`.

| Measure | Count | Source |
|---|---:|---|
| Covered years (1383–1403) | 21 | `output/metrics.json` |
| Annual items | 22,864 | `output/metrics.json` |
| Series | 1,723 | `output/metrics.json` |
| Item changes | 357 (195 one-to-one, 162 many) | `output/metrics.json` |
| Historical groups | 1,079 | `output/metrics.json` |
| Group content changes | 839 | `output/metrics.json` |
| Header changes | 84 | `output/metrics.json` |
| Legacy bundles | 1,690 | `bundles.csv` in the 0.3.0 snapshot |

**Data decisions.** Commit `6bcf907` recorded 19 human checks. Commit
`45fe418` removed the proposed [1386 household goods merge](curated/README.md#why-054045-has-no-recorded-predecessors-in-1386).
Rebuilding removed one bundle and three group links. Six remaining links
became continuations. All other bundles retained their annual code selections.

**Environment.** Keep the full lockfile refresh in `3113b9d` as the tested
baseline for Python 3.14.8. It updates 29 packages, including Polars 2.2.0,
Cyclopts 5.7.5, XlsxWriter 3.3.5, Marimo 0.26.1, Ruff 0.17.7 and
MkDocs Material 9.8.2, and removes `loro`. The declared dependency constraints
and the Dabir source are unchanged.

**Human review.** The build has zero undecided suggestions. The review
notebook still has 306 of 367 item decisions and 83 of 84 header decisions
awaiting human checks. Track those separately from API development.

### Step 0.5 — Define the classification model (complete)

**Implementation** in [classifications.py](src/hiesir_codebook/classifications.py),
with [examples and rules](docs/classifications.md) and
[tests](tests/test_classifications.py). This is the annual membership layer.
The `Codebook` interface and historical queries come later.

- [x] Keep questionnaire sections and recall periods on the original items.
  Read their actual annual classification paths, including inferred and combined
  headers and paths ending at level 3.
- [x] Scope each category code to its classification. Reuse analytical definitions
  across years with explicit annual assignments. Anchor questionnaire codes to
  a year because the same code can change meaning.
- [x] Support independent flat and hierarchical classifications. Distinguish
  exclusivity from complete coverage of a declared item universe.
- [x] Inherit membership up the hierarchy, deduplicate ancestors and reject
  conflicting assignments. Require evidence before carrying membership across
  years, including across splits and merges.
- [x] Keep partial, unknown and unassigned items visible outside full totals.
- [x] Use the questionnaire as the default and first maintained classification.
  Allow local definitions without editing the questionnaire. Demonstrate combining
  monthly and annual clothing and overlapping research categories.

**Acceptance check** Run `uv run --locked pytest tests/test_classifications.py`.
Every annual path must match the results. The same item can belong to a second
classification without changing its questionnaire path or recall period.

**Follow-up data work** Maintain separate versioned definitions for combined
expenditure categories, commodities such as rice, and durability as their scope
and assignments are reviewed. Record provenance, exceptions and changes in
definition. The examples do not establish official mappings for these schemes.

### Step 1 — Define the public vocabulary and identities (complete)

**Contract** in [English](docs/concepts.md) and [Persian](docs/concepts.fa.md).
Search spans years. All item and category lookups require a year.

- [x] Document item identity as year plus canonical expenditure code. Preserve
  leading zeros and define numeric lookup separately from raw-data corrections.
- [x] Specify category identity as classification, year and code for every
  scheme. Keep reusable definitions internal. Define unambiguous lookup for combined
  headers, inferred headers, repeated codes and suffixes such as `0314 M`.
  Keep questionnaire sections separate from classification levels.
- [x] Map public categories to the current historical groups and annual membership.
  Keep `4_groups/`, existing identifiers and CSV names compatible.
- [x] Define change identity and its stability across releases. Distinguish
  recorded decisions, observed differences and derived comparisons.
- [x] Specify behavior for missing years, ambiguous codes, unsupported years
  and unknown equivalence. Document which queries return collections.

**Acceptance check** Follow the 1389 merge in the concepts guide in either
direction using only annual codes. Verify examples with `pytest tests/test_concepts.py`.

### Step 2 — Load completed data independently of production (complete)

**Start in** `src/hiesir_codebook/__init__.py`, `package.py`, `results.py` and
`pyproject.toml`. New Python module paths below are relative to `src/hiesir_codebook/`.

- [x] Add `storage/loader.py` and `storage/schema.py` for a results directory
  and an unpacked release with `datapackage.json`. Validate keys, columns,
  relationships and supported schema versions. Identify unversioned local builds.
- [x] Feed the annual classification model from loaded tables. Add a registry
  for maintained and local definitions, with explicit handling of name conflicts.
- [x] Add `storage/index.py` with in-memory lookups for year/code, category
  membership, series observations, incoming and outgoing changes and participants.
- [x] Export `Codebook` from `api/codebook.py` through the package root.
  Implement `Codebook(path=...)`, `cb.years`, `cb.version` and `cb.tables`.
- [x] Keep production imports lazy. Test loading a package from outside the
  repository with no questionnaires or curated inputs.

**Acceptance check** Run `uv run --locked pytest tests/test_codebook.py tests/test_package.py`.
The [offline loader](docs/data.md#quick-start) supports local results
(`version is None`) and unpacked 0.3.x releases. Tests compare every table
and annual category, check malformed data and exercise the registry outside
the production pipeline. Step 3 will wrap the indexes in researcher-facing objects.

## Phase II — Exploration

### Step 3 — Build Item, Category and annual browsing (complete)

**Start in** `api/item.py`, `api/category.py`, `api/collections.py` and
`api/questionnaire.py`. Read `items.csv`, `groups.csv`, `headers.csv`,
`series.csv`, `sections.csv` and `pdfs.csv`.

- [x] Implement `cb.item(year, code)` with labels, printed and intended text,
  recall period, section, alerts and source location. Handle missing page boxes.
- [x] Build `cb.category(year, code, classification="questionnaire")` on
  `cb.classifications` and `cb.classification(name, year=year)`. With a commodity
  classification installed, discover rice via `cb.search("rice", classification="commodity")`
  and select `cb.category(1403, "rice", classification="commodity")`.
  Keep actual matching years visible in search. Provide parent/child navigation,
  paths and all memberships, including multiple branches in overlapping schemes.
- [x] Expose the Step 0.5 annual views through the API. Keep memberships
  in memory for now. Revisit publishing classification tables when another
  consumer needs them. Existing results and package schemas stay unchanged.
- [x] Implement `cb[year]`, `items()`, `categories(level=...)` and search by
  Persian text, English text and code. Support iteration, indexing and
  `to_frame()` with Polars as the native backend.

**Acceptance check** Run `uv run --locked pytest tests/test_browsing.py`.
All 22,864 annual entries round-trip through string and numeric lookup and
their questionnaire paths. Tests also cover inferred and combined headers,
missing pages, alerts, search across gaps and overlapping local definitions.
See [annual browsing](docs/concepts.md) and [local schemes](docs/classifications.md).

### Step 4 — Expose changes consistently (complete)

**Start in** `linking/changes.py`, `linking/groups.py`, `results.py`,
`package.py` and new `api/change.py`.

- [x] Map item changes, category header decisions and category composition
  flows into a common view. Preserve their distinct evidence and connect
  related records so a single event is not announced twice.
- [x] Resolve `before` and `after` to annual participants. Preserve all sides
  of a merge, split or regrouping as one relationship.
- [x] Expose year, type, detail, recall changes, notes and available evidence.
  Carry review status, agent and confidence through the results where recorded.
  Keep absent review information distinguishable from an unchecked decision.
- [x] Derive introductions and disappearances where no link is established.
  Distinguish questionnaire boundaries and missing observations from known breaks.
- [x] Implement `cb.change(id)`, filtered `cb.changes(...)`, `previous()`
  and `next()`. Return collections for navigation even with one participant.

**Acceptance check** Run `uv run --locked pytest tests/test_change_api.py`.
The 1389 hamburger merge returns three items before and one after. Unrelated
reuse of `011247` creates no link. Data schema 0.4.0 adds review metadata to
the two decision tables. The reader also accepts 0.3.x with unknown review status.

### Step 5 — Build History and historical traversal (complete)

**Start in** new `query/traversal.py`, `query/events.py` and `api/history.py`.
Use `changes.csv`, `change_series.csv`, category changes and alerts as inputs.

- [x] Traverse backward and forward through series and complete change events.
  Keep direct successors, other participants and potential comparison items
  distinguishable. A merge of A and B into C does not imply A equals C.
- [x] Distinguish changes to an analytical definition from changes in its
  annual items. Shared category names do not establish comparability.
- [x] Implement `item.history()` and `category.history()` with `reference`,
  `years`, `items`, `changes` and `alerts`. Include direct changes by default.
  Expose the full history of contributing items when inspecting a bundle.
- [x] Support arbitrary requested years. Inspect intervening changes even when
  a year is omitted from the output. Keep the reference as an anchor even if
  the requested years exclude it.
- [x] Test gaps, code reuse, splits, regroupings and changes in both directions.
  Keep historical traversal independent of comparison decisions.

**Acceptance check** Run `uv run --locked pytest tests/test_history.py`.
The [worked example](docs/concepts.md#follow-a-history-over-a-period) shows
the 1384 broadening and 1389 merge from `011241` in 1395. From cutlets in
1388, the other participants appear in `related_items` without their earlier
changes. Use `cb.bundle_history(bundle_id)` for all contributors to an existing
release bundle. Finding comparable bundles for a new query remains in Step 9.

### Step 6 — Show the right amount of detail (complete)

**Start in** new `display/`, the annual label fields and the correction records
under `output/2_corrected/`. Compare with `web/explorer/src/`.

- [x] Make `detail="summary"` the default. Show code, scope, aggregation,
  recall and reporting changes. Collapse consecutive identical selections.
- [x] Add `detail="standard"` for substantive rewordings and `detail="all"`
  for annual wording, spacing, spelling, corrections and available evidence.
  Publish any missing provenance needed for offline inspection.
- [x] Implement text and notebook displays, `history.plot()` and optional
  `item.source.show()`. Explain unavailable source documents gracefully.
- [x] Test that filtering affects presentation while preserving access to
  annual rows and historical evidence.

**Done when** a spacing-only change is invisible in the summary, discoverable
in the full history and traceable to its source. Scope warnings remain visible.

### Step 6.5 — Review and corrections (complete)

- [x] Assess the [reviewer tasks](REVIEW.md) through three AI reviews and
  reproduce key findings against the tracked data.
- [x] Fix alert boundaries and input validation. Explain unrelated code reuse,
  changes in scope and membership, review status and partial category links.
- [x] Keep historical traversal separate from comparison. In Step 7, decide
  how partial overlap, uncertain expenditure shares and small membership
  changes qualify a comparison. Test `044 M` in 1383–1384 and `0811` in 1385–1386.

### Step 6.6 — Simplify history queries (complete)

- [x] Share year validation and history assembly across items, categories and bundles.
- [x] Index changes by annual participant and share event explanations across
  text, notebook and timeline views. Preserve all underlying evidence.

### Step 6.7 — Simplify the research data model (complete)

- [x] Publish 18 evidence tables in data version 0.6.0. Preserve the 0.3–0.5
  reader and a small [legacy fixture](tests/fixtures/legacy_bundles/).
- [x] Move orchestration into `production/build.py`. Check that a clean build
  with the tracked extracts and correction dictionaries reproduces all tables.
- [x] Use one validator for publication and offline reading. Keep older layouts
  in the loader. Avoid importing Excel or matching code for package validation.
- [x] Move search, navigation and history assembly into `query/`. Index
  annual members by year and canonical code independently of display detail.
- [x] Clarify the reusable category definition, numeric questionnaire code and
  printed header location. Keep compatibility aliases for existing callers.

See [architecture and data decisions](ARCHITECTURE.md) for the table inventory,
remaining production cleanup and assumptions for Step 7.

### Classification boundary before Step 7

- [x] Include the 1382 questionnaire in data 0.7.0. Its 655 items and 127
  categories bring coverage to 23,519 annual items in 22 questionnaires.
  The Step 0 counts above describe the original baseline.
- [x] Keep the earlier classification separate in histories, the explorer
  and change counts. An explicit query across 1382–1383 shows the gap.
- [x] Use `33112` in 1382 and 1383 as a comparison test. The same code
  and label alone cannot establish a comparable sum. Require evidence
  before offering a crosswalk.

## Paused pilot — Item parts and evidence

The sample and reviewer are ready for future work. Steps 6.8–6.12 are
independent of Step 7. Full curation, production integration and public API
work are deferred. The [pilot guide](experiments/parts/README.md) explains
how to reproduce the sample and resume review.

The goal is a reusable reading of every normalized item description, including
single goods. A part explains wording. The item remains the smallest unit of
observed expenditure. Search, validation, translation and historical comparisons
can use the same evidence without requiring users to learn the annotation format.

### Step 6.8 — Survey descriptions

- [x] Generate a reproducible inventory from the annual items. In data 0.7.0
  there are 1,972 normalized Persian labels across 23,519 annual rows.
  Flag lists, parentheses, examples, residuals, exclusions and references.
  These flags overlap. A label without a flag can still require interpretation.
- [ ] Inspect combinations, shared modifiers and repeated labels under different
  headings. Prioritize reusable patterns and potentially ambiguous scope.

### Step 6.9 — Pilot the annotation format

- [x] Try 50 descriptions in
  [parts.csv](curated/2_corrected/parts.csv) across 1,098 matching annual items.
- [x] Resolve repeated and discontinuous fragments to exact Unicode offsets
  in the normalized source. Check the text and heading when rebuilding.
- [x] Distinguish unnamed members of the main list (`residual`) from wording
  that leaves a list of examples open (`example_residual`).
- [x] Keep qualifier phrases intact. Apply them to all explicit members or
  one selected member before composing with the heading.
- [ ] Decide how to attach exclusions and qualifiers to subsets of members
  of nested lists. Test whether the flat CSV remains sufficient.

### Step 6.10 — Complete textual decomposition

- [ ] Curate every distinct normalized item label once. Preserve compounds,
  shared words, examples, residuals, exclusions and unresolved references.
  Track authorship and human review independently. Rebuild offline without AI.
- [ ] Check that normalization preserves relevant distinctions. Map spans back
  to intended and printed wording where possible and flag ambiguous alignments.

### Step 6.11 — Compose item parts with heading terms

- [x] Match [composition rules](curated/3_items/composition_rules.csv) by case,
  heading level and normalized heading through each year's group membership.
  The 26 pilot rules compose 489 items including 21 with tentative references,
  and cite a heading for 106 more. The remaining 503 use item wording alone.
- [x] Replace وسایل فوق in description 11 with a collective heading phrase.
  Preserve the exact spans of both the reference and its replacement.
  Flag 053311 for review because the preceding group and heading disagree.
- [x] Preserve qualifiers in combined and expanded readings with
  separate item and heading spans. Mark inserted connectors as unsourced.
  Keep tentative historical assignments in
  [part_inferences.csv](curated/3_items/part_inferences.csv).
- [ ] Detect changes in ancestors,
  neighboring items and exclusions. Resolve references such as وسایل فوق.
  Keep implicit membership open to additional evidence. Never silently turn
  a proposed inclusion into a crosswalk or a separately measurable expenditure.

### Step 6.12 — Validate and expose the evidence

- [x] Inspect sample pairs with highlights, differing expressions and source ranges.
- [x] Review descriptions, composition rules and inferred inclusions independently
  in [review_parts.py](notebooks/review_parts.py). Record reversible approvals.
- [ ] Report coverage, unmatched text, stale spans and uncertain decisions.
  Add validated tables to the production build and release schema once stable.
- [ ] Support optional item.parts, part and contextual search, and differences
  with linked evidence. Keep minor edits available on demand.

**Done when** every label has an explicit reading, relevant context has been
checked or flagged, and users can inspect why a search or diff matched.
Step 7 must evaluate aggregate scope independently of textual similarity.

## Phase III — Comparison

### Step 7 — Define compatibility between arbitrary annual selections (complete)

**Scope.** Given two independently specified sets of annual items,
what can we establish about their common, missing and additional expenditure
scope? Keep both inputs fixed during evaluation. Finding better selections
is a separate operation that uses the same evaluator.

#### Decisions

See [comparability](docs/methods/comparability.md) for examples and tests.

- Resolve each category to its items in its own year. Accept individual
  items, multiple categories and arbitrary sets on either side.
- Follow recorded recodes and wording changes unless coverage evidence
  overrides them. Preserve reporting alerts, recall changes and review status.
- Treat recorded merges, splits and regroupings as equivalent in aggregate
  by default. A partial selection needs its own evidence. For example, the
  1389 total can be recovered from all three 1388 items, but the link alone
  cannot recover cutlets separately.
- Assess each requested year against the reference. Preserve gaps and
  distinguish annual results from coverage of the entire requested period.
- Rank changes to a reference selection using reference-year expenditure-
  weighted Jaccard similarity. Keep all ties visible. Tolerance affects
  acceptance only. Defer default acceptance behavior until Step 9.
- Classify the target relative to the source independently of weights.
  Report both directional coverages and weighted Jaccard bounds. Reversing
  the inputs with the same weight year preserves similarity.
- Localize unlinked scope only when the affected items are observed in
  the weighting year and there is confirmed common scope. Keep unknown
  relationships explicit even when similarity can reach 100%.
- Count exposure to multiple questionnaire changes once per weighting-year
  item. Interpret exactness as scope equivalence only. Defer estimated
  allocations and new transfer annotations.

#### Implementation checklist

**Start in** `docs/methods/comparability.md`, `curated/3_items/changes.csv`,
`linking/changes.py`, `review.py` and `notebooks/review_changes.py`.

- [x] Define the scope relationship between the complete source and destination
  selections as equivalent, broadened, narrowed, overlapping, disjoint or unknown.
  Keep recall periods and reporting alerts as separate dimensions.
- [x] Map existing decisions to scope relationships where evidence permits.
  Extend curated fields only for judgments the current inputs cannot express.
  Route ambiguous transitions through the review notebook and publish their status.
- [x] Specify the inputs, methods and result of evaluating a fixed pair.
  Distinguish the compatibility of two annual selections from the similarity
  of a proposed replacement to the original request.
- [x] Define how to evaluate overlapping groups of changes without counting
  the same expenditure twice. Document when bounds are valid.
- [x] Write small synthetic fixtures and expected annual selections in
  `tests/fixtures/` and `tests/query/` before building the solver.

| Fixture | Expected behavior |
|---|---|
| Recode with unchanged scope | Follow the new code |
| A + B becomes C | Reconstruct C backward from A + B |
| A becomes inseparable from B | Report A unavailable and offer A + B |
| A + B becomes C and splits again | Require evidence to identify A across the gap |
| Regrouping | Preserve the complete aggregate relationship |
| Broadened definition | Qualify the comparison even if the code is unchanged |
| Changed recall or reporting | Retain the warning even with equivalent scope |
| Multiple equally ranked alternatives | Show every tie regardless of tolerance |
| B + D becomes E + F | Test the whole aggregate and partial selections in both directions |
| Stamped postcards disappear from 0811 | Separate a discontinued code from confirmed loss of scope |
| Partial flow from 044 M to 056 M | Do not use flow shares directly as Jaccard bounds |

**Done when** expected outcomes are documented for both directions of each
relationship and unknown scope cannot silently pass as exact.

### Step 8 — Evaluate two supplied selections (complete)

The first implementation lives in `query/compatibility.py`. It uses existing
aggregate links, source-year weights by default and optional target-year
weights. Defer structured internal transfers and inferred allocations.

**Verified in** `tests/query/test_compatibility.py` and
`tests/query/test_comparability.py`. The tests check the full participants
of every recorded item decision in both directions and enumerate small
allocations to verify the bounds.

- [x] Normalize each annual selection, deduplicate items and retain provenance.
  Verify that category inputs agree with their explicit item sets.
- [x] Implement the methods agreed in Step 7 behind one evaluation interface.
  Separate scope evidence from weighting. Report affected items, changes,
  review status, recall and reporting alerts alongside the measures.
- [x] Validate any conservative bounds against feasible allocations on small
  fixtures. Never assign a guessed share to an unresolved regrouping.
- [x] Check both directions of the 1384 regrouping and 1386 postcard case.
  Test the 1382–1383 boundary, unknown weights, repeated losses and new items.
  Evaluate a supplied time series against its fixed reference without
  multiplying adjacent-year similarities.

**Done when** researchers can evaluate two arbitrary selections without a
bundle search, trace each result to its evidence and distinguish measured
values, guaranteed bounds and unknowns.

### Step 9 — Discover and rank comparable bundles

#### Step 9.1 — Find indivisible comparable bundles locally (complete)

- [x] Starting with one annual item, follow recorded changes in both
  directions within the span. Include every participant of each required
  change until no more items are needed. Use no expenditure weights.
- [x] Resolve only requested seeds. Reuse each discovered component within
  a query. Keep ordinary history traversal independent.
- [x] Return annual items for the requested years and evidence for the
  intervening changes. Include the reference year in the search span even
  if it is omitted from the output. Block a component on an unlinked
  endpoint, a missing observation or a classification boundary.
- [x] Check seed independence, exclusivity, exhaustive minimality on small
  cases and the 1385–1395 medical equipment changes in both directions.

The internal functions `local_closure` and `local_closures` live in
`query/comparison.py`. For 1385 thermometers, the 1386 merge and 1389 split
require all three original items through 1394. Extending through 1395 also
requires first-aid supplies and syringes. Omitting the merged years does
not restore separate identities without additional evidence.

#### Step 9.2 — Reconstruct the requested selection (complete)

Use the local components and the Step 8 evaluator. A failed full-span
closure can still have valid shorter spans. Keep annual results separate
from the existence of a single bundle for the entire request.

- [x] Try strict reconstruction first. Explain unavailable years and identify
  the items responsible. Support item, category and researcher-defined sets.
- [x] Separate a year whose items are known to combine requested and other
  scope (`inseparable`) from one without enough evidence (`unconfirmed`).
- [x] Check agreement with the Step 8 evaluator for every category in three
  reference years and with exhaustive search on small sets in both directions.

The internal function `reconstruct` lives in `query/comparison.py`. It moves
outward from the reference year. Each `Obstacle` records the first year that
fails, the requested items affected, the other reference-year items the links
require, and the changes or blockers involved. Requesting 1388 cutlets gives
`011242` through 1388. From 1389 the merge also requires `011241` and `011243`.
The public bundle interface remains in the work below.

#### Step 9.3 — Search and rank alternatives (complete)

- [x] Search expansions, restrictions and combinations of both. Test cases
  with no nonempty solution retaining any requested scope. Distinguish exact
  equivalence across years from the cost of modifying the reference.
- [x] Rank alternatives by weighted Jaccard similarity to the request.
  Show added and dropped items, all tied options and unscored alternatives.
  Apply explicit tolerance to unrounded differences after discovery.
- [x] Check the best options and their ties against exhaustive search on
  small families in both directions, including nonconsecutive years.

The internal function `alternatives` lives in `query/alternatives.py`. Each
requested item belongs to one indivisible component from Step 9.1. Components
inside the request are always kept and blocked ones are always dropped.
A component that needs unrequested items can be expanded or dropped, and
every combination is listed. Weights affect only scores and order. Requests
touching more than 12 such components raise an error. Categories over the
full period in 1383, 1390 and 1403 touch at most four.

First measurements, as the number of categories whose best option passes
each tolerance over 1383–1403:

| Reference | Categories | Exact | 0.1% | 0.5% | 1% | 2% | 5% | Unscored | No option |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1383 | 353 | 239 | 245 | 262 | 267 | 277 | 285 | 18 | 4 |
| 1390 | 364 | 204 | 216 | 231 | 241 | 253 | 285 | 0 | 3 |
| 1403 | 355 | 204 | 209 | 226 | 235 | 247 | 268 | 25 | 6 |

Unscored categories lack a required reference-year weight. The remaining
categories have a best option that differs by more than 5%. Most passing options drop items rather than add them.

#### Step 9.4 — Represent one comparable bundle (complete)

- [x] Add `Bundle` in `api/bundle.py`. Wrap the existing query results.
  Expose `years`, `bundle[year]`, `codes(year)`, `items`, `changes` and
  `alerts`. Return only requested years and retain intervening evidence.
- [x] Show `added`, `dropped`, `similarity` and `rank` relative to the request.
  Empty additions and drops mean unchanged scope. Return the canonical
  year and code selection with `bundle.mapping()`.
- [x] Test the 1395 hamburger reference over 1388 and 1389. Expect
  `011241`, `011242`, `011243` in 1388 and only `011241` in 1389.
  Accessing the omitted reference year should raise `KeyError`.

#### Step 9.5 — Discover bundles and explain failures

- [x] Make `history.bundles` discover options on demand for `history.years`.
  Use the reference selection, including registered categories. Keep ordinary
  history browsing independent of search. Give legacy string references a
  clear message directing users to choose an annual reference.
- [x] Provide the same search for arbitrary annual selections through
  `cb.bundles(source, years)`. Preserve ties and unscored options, exclude
  redundant supersets and report the existing 12-choice limit explicitly.
- [ ] Expose annual reconstruction alongside full-period options. Show
  recoverable years, gaps and the first obstacle for each affected group,
  even when no full-period option exists. Test shorter and nonconsecutive
  periods, including a merge followed by a split.

#### Step 9.6 — Select a bundle and explain the decision

- [ ] Add `history.compare(years=..., tolerance=None)` and the equivalent
  `cb.compare(source, years, tolerance=None)`. Try strict reconstruction
  first. With no tolerance, accept only unchanged scope, even when changing
  a zero-weight item would give a similarity of 100%.
- [ ] With an explicit tolerance, accept a unique best scored option within
  the inclusive limit. If no option qualifies or first place is tied, raise
  `ComparisonUnavailable` with reasons and all alternatives for inspection.
  Test that changing tolerance leaves discovery and ranking unchanged.
- [ ] Have `bundle.diagnostics()` explain retained, added and dropped items,
  changes, alerts, reference-year weights, missing scores and the decision.
  Keep the original request visible when the selected scope changes.

#### Step 9.7 — Validate the public API and document the default

- [ ] Run the Step 7 fixtures through the public API. Compare with exhaustive
  search on small cases and explain differences from the legacy examples,
  including the scope change in B0056.
- [ ] Add a reproducible threshold report, including expansion, restriction,
  mixed changes, ties and unresolved cases. Document strict and opt-in
  examples. Leave validated custom weights for a follow-up and raw mappings
  for Step 10.

**Evidence for the proposed default.** Using the 1383–1404 span, count each
reference-year category once. Threshold counts include exact selections.
Unscored means options exist but none has a score. No first-place ties occurred.

| Reference | Categories | Exact | 0% | 0.1% | 0.5% | 1% | 2% | 5% | Unscored | No option |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1383 | 353 | 239 | 239 | 245 | 262 | 267 | 277 | 285 | 18 | 4 |
| 1390 | 364 | 204 | 204 | 216 | 231 | 241 | 253 | 285 | 0 | 3 |
| 1404 | 355 | 204 | 204 | 212 | 225 | 235 | 248 | 272 | 21 | 6 |

At 1%, 96 additional selections qualify. Of these, 86 only drop items,
six only add items and four do both. A positive default would therefore
silently narrow many requests. Require an explicit tolerance to change scope.

**Done when** the solver passes the Step 7 fixtures, changing tolerance
leaves discovery and ranking unchanged, and `bundle.diagnostics()` explains
each difference. Expenditure shares do not bound statistical bias.

## Phase IV — Integration and release

### Step 10 — Evaluate joint selections and export analysis-ready mappings

**Start in** `api/bundle.py`, `usage.py`, `excel.py` and `code_corrections.csv`.

- [ ] Evaluate multiple supplied series together. Flag overlaps and omissions
  for each year. When a partition is requested, enforce disjointness and
  check coverage against the requested universe.
- [ ] Test X = A + B and Y = C + D when B + D becomes E + F. Independent
  expansions can count the same expenditure twice. Evaluate the original
  categories first. Compare merging, separating a residual and restricting
  both series. Decide how to rank joint alternatives and report infeasibility.
- [ ] Extend `bundle.mapping()` with optional labels and diagnostics.
  Preserve unique year and canonical code rows and leading zeros.
- [ ] Implement `mapping(raw=True)` for numeric household-data joins.
  Apply year-specific corrections, including 1383 raw code `231` for `023111`.
  Explicitly report unresolved codes. Test that joins never duplicate spending.
- [ ] Add CSV and Excel exports with reproducibility metadata covering the
  data version, reference selection, years, expansion, tolerance, weights
  and warnings. Document the separate responsibilities of recall adjustment,
  annualization and survey weighting.
- [ ] Add an end-to-end example joining a mapping to sample household records.
  Verify the totals and retain households with no spending when appropriate.

**Done when** an exported mapping reproduces the in-memory selection and
expected totals, including the raw-code correction case. A disjoint partition
counts each covered expenditure once and identifies excluded items.

### Step 11 — Align the explorer, documentation and distribution

**Start in** `README.md`, `docs/`, `mkdocs.yml`, `web/explorer/`,
`scripts/mkdocs_hooks.py`, `pyproject.toml` and `.github/workflows/pages.yml`.

- [ ] Add bilingual quick starts, guides, API reference and methodology.
  Explain the five public concepts before introducing internal tables.
- [ ] Align explorer terminology and default detail with Python. Offer bundle
  alternatives, period selection, qualifications and mapping downloads.
  Share expected-result fixtures across Python and JavaScript.
- [ ] Implement explicit `hies.download(version=...)`, local version selection
  and offline `Codebook()` loading. Verify downloads and document supported
  schema versions, cache location and behavior when data is unavailable.
- [x] Separate optional production and rendering dependencies. Verify a clean
  installation can query a release without extraction tools. Keep the existing
  production CLI and dependency setup working.
- [ ] Have a Python developer and an HIES researcher try the near-final package
  using the [reviewer guide](REVIEW.md). Include comparing and exporting
  annual selections. Record any need for internal terminology or assistance,
  resolve findings and repeat affected checks.
- [ ] Run the full checks below and test the published examples against a
  packaged release. Record the supported API and migration guidance.

```bash
uv sync --locked --group docs
uv run --no-sync pytest -m "slow or not slow"
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .
uv run --no-sync mkdocs build --strict
```

The extraction checks need the questionnaire PDFs. Use the existing
`hiesir-codebook pdfs download` command when they are missing and inspect
skips before declaring the release verified.

**Done when** a researcher can install the library, open a pinned data release,
inspect a change, select a qualified bundle and export the same annual codes
through Python and the explorer.
