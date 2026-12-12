# HIESIR Codebook Python API roadmap

The researcher starts with an expenditure item or category in one questionnaire.
The library explains its history, shows which comparisons are possible, and returns
the codes to select in each requested year.

## How to work through this plan

Phase II is complete. Step 7 is next. The item parts pilot is paused.
Reserve human usability review for the release candidate.
Treat each checkbox as a small change that can be reviewed
independently. Mark a step complete when its acceptance check passes. Add tests
alongside each change. The API examples below describe the target interface.

| Suggested Python release | Steps | Usable result |
|---|---|---|
| 0.2.0 | 0–3 | Browse a questionnaire and inspect an item or category |
| 0.3.0 | 4–6.7 | Follow changes across years, inspect original wording and review usability |
| 0.4.0 | 7–8 | Reconstruct exact selections and discover broader bundles |
| 0.5.0 | 9–10 | Evaluate approximate comparisons and export mappings |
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
history.bundles
item.history(detail="all")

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
release bundle. Finding comparable bundles for a new query remains in Step 8.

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
- [ ] Use `33112` in 1382 and 1383 as a comparison test. The same code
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

### Step 7 — Specify comparability before implementing it

#### Discussion agenda

Work through one question at a time. Record agreed rules in
`docs/methods/comparability.md` and pair each rule with a test case.
The examples below are proposals for discussion.

1. **What must stay the same?** Fix the reference year's expenditure scope.
   Test the 1389 merge in both directions and the 1384 change in wording.
2. **What evidence establishes equivalence?** Separate recorded links,
   review status and evidence of coverage. Decide how to handle uncertainty.
3. **Which years can we reconstruct?** Examine a merge followed by a split,
   gaps and omitted years. Distinguish a missing annual answer from failure
   to construct one comparison for the whole interval.
4. **What alternatives should we offer?** Compare expansion with restricting
   the reference to a common subset. Decide how to present ties.
5. **How should categories and small differences work?** Use the loss of
   postcards from `0811` and the partial link from `044 M` to `056 M`.
   Identify which differences can be measured. Leave threshold testing to Step 9.
6. **What should the user see?** Decide how to report scope, recall,
   reporting changes and uncertainty. Turn the agreed cases into fixtures
   before implementing the solver.

**Opening case.** In the 0.6.0 data, C0013 links three 1388 codes
(`011241`, `011242`, `011243`) to one 1389 code (`011241`). Assume for this
exercise that the combined scope is conserved. Can we recover the 1389
total in 1388? Can we recover 1388 cutlets alone in 1389? How far back
does the answer hold when C0012 adds kebab loghmeh to the label in 1384?
Both decisions await human review. The assumption applies only to this exercise.

#### Implementation checklist

**Start in** `docs/methods/comparability.md`, `curated/3_items/changes.csv`,
`linking/changes.py`, `review.py` and `notebooks/review_changes.py`.

- [ ] Define the scope relationship between the complete source and destination
  selections as equivalent, broadened, narrowed, overlapping or unknown.
  Keep recall periods and reporting alerts as separate dimensions.
- [ ] Map existing decisions to scope relationships where evidence permits.
  Extend curated fields only for judgments the current inputs cannot express.
  Route ambiguous transitions through the review notebook and publish their status.
- [ ] Define strict reconstruction, allowed expansion, common subsets and the
  treatment of unknown evidence. Specify how to rank expansions and present
  multiple incomparable minima. Preserve the original reference by default.
- [ ] Write small synthetic fixtures and expected annual selections in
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
| Multiple valid expansions | Show the alternatives and the reason for each |

**Done when** expected outcomes are documented for both directions of each
relationship and unknown scope cannot silently pass as exact.

### Step 8 — Derive exact bundles for the requested years

**Start in** new `query/comparison.py` and `api/bundle.py`. Use annual items and
complete change participants. Keep the comparison independent of display detail.

- [ ] Implement `history.compare(years=..., expand=False, tolerance=0)`
  and the equivalent shortcuts on items and categories.
- [ ] Resolve the original selection first. With `expand=True`, find the
  smallest justified expansion under the Step 7 rules. Report ties explicitly.
- [ ] Populate `history.bundles` with meaningful alternatives. Show what each
  adds, the years it covers, the changes involved and any qualifications.
  Avoid redundant supersets. Use actual covered years so gaps stay visible.
- [ ] Implement `bundle[year]`, `codes(year)`, `items`, `changes`, `alerts`,
  `exact` and `expanded`. Raise `ComparisonUnavailable` with reasons and
  alternatives when a strict request cannot be satisfied.
- [ ] Verify against exhaustive enumeration on small fixtures. Explain where
  selections differ from the legacy examples, including the scope change in B0056.

**Done when** the solver passes the Step 7 cases and respects shorter periods,
nonconsecutive years and the reference definition. For an accepted 1389 merge,
the 1395 hamburger selection returns `011241`, `011242`, `011243` in 1388
and only `011241` in 1389.

### Step 9 — Allow transparent approximate comparisons

**Start in** `linking/groups.py`, `usage.py`, `code_usage.csv` and new
`query/weights.py`, `query/approximate.py` and `query/diagnostics.py`.

- [ ] Define the weighting base and denominators. Report reference coverage,
  missing reference scope, additional target scope and unquantifiable differences
  separately for each year. Keep missing evidence distinct from observed zero.
- [ ] Add `tolerance` and `weights="expenditure"`. Check each requested year
  against the reference. Do not compound scores between adjacent years.
  Keep permission to expand independent of tolerance.
- [ ] Show approximate alternatives in history while keeping programmatic
  comparison strict by default. Offer the exact common subset separately when
  it would drop part of the reference definition.
- [ ] Test the 1386 disappearance of stamped postcards (`081114`) from
  `0811`. Their prior share was about 0.11%. Verify the scope interpretation
  before treating disappearance as an omission. Test repeated small losses,
  unknown weights and a newly introduced item.
- [ ] Evaluate thresholds of 0%, 0.1%, 0.5%, 1%, 2% and 5% across real
  categories. Record coverage, expansion and unresolved cases. Support
  validated custom weights for subpopulation analyses as a follow-up.

**Done when** `bundle.diagnostics()` explains each discrepancy and a researcher
can tell which assumptions change the result. Expenditure shares describe the
size of observed differences and do not establish a bound on statistical bias.

## Phase IV — Integration and release

### Step 10 — Export analysis-ready mappings

**Start in** `api/bundle.py`, `usage.py`, `excel.py` and `code_corrections.csv`.

- [ ] Implement `bundle.mapping()` with unique year and canonical code rows.
  Support optional labels and diagnostics. Preserve leading zeros.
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
expected totals, including the raw-code correction case.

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
- [ ] Separate optional production and rendering dependencies. Verify a clean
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
