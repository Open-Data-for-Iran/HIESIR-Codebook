# Contributing

Requires Python 3.11+ and [uv](https://docs.astral.sh/uv/). In a checkout, uv also
installs the pipeline's libraries (the `build` extra). The package alone needs only Polars.

## The pipeline

<!-- diagram: pipeline -->

`output/1_extracted/` reproduces each PDF exactly, typos included, so it
shows what changes when the extractor changes or a PDF is replaced. Every
deviation from the print is a row in `curated/`, applied to produce
`output/2_corrected/`, which has the same columns. `output/` is tracked so
that each change shows up as a diff, and the tests fail when a stage is out
of date; GitHub folds these files in diffs (`.gitattributes`).

```bash
uv run hiesir-codebook --help                # every command, each with its own --help
uv run hiesir-codebook build                 # reuse current extractions and rebuild later stages
uv run hiesir-codebook build --no-extract    # keep 1_extracted/ (no PDFs needed)
uv run hiesir-codebook pdfs download         # the PDFs from the release, checked against data/pdfs.csv
uv run hiesir-codebook hazm download         # hazm's word list and data files -> data/hazm/, checked
uv run hiesir-codebook extract               # just extract: PDFs -> output/1_extracted/ (reports in reports/)
uv run hiesir-codebook extract 1383 1403     # or just some years
uv run hiesir-codebook correct --check       # correct and check against the raw data
uv run hiesir-codebook check-structure       # check the corrected CSVs from the CSVs alone
```

`build` checks each PDF's SHA-256 and the installed Dabir version and Git revision
against `output/1_extracted/manifest.json`. It reuses the questionnaire and report
when both match their recorded hashes. Missing or changed files are regenerated
for that year. Use `extract` to force a fresh extraction after editing the parser.
Commit the updated manifest alongside the CSVs.

## Fixing the data

Never edit `output/`. Every change goes into `curated/`, one row per decision,
each with its reason:

| File | What it fixes | Applied by |
|---|---|---|
| `2_corrected/misreads.csv` | where the PDF reader got the page wrong (a box caption read into a label, a printed bracket left out), so `printed` is the label as printed; applied first | `correct` |
| `2_corrected/corrections.csv` | single items and group headers in a single year: wrong codes, wrong texts, missing sections | `correct` |
| `2_corrected/typos.csv` | the print errors no rule settles that change what a label reads: wrong letters, words cut off, stray marks, wrong words | `correct` |
| `2_corrected/writing.csv` | the same for how a word is written: glued words, a glued و, a suffix set apart, or one of two correct forms (`حیوانات` → `حیوان‌ها`) | `correct` |
| `2_corrected/labels.csv` | single rows that miss a comma, a bracket or a colon the meaning needs, or have one too many; each row names only the stretch it changes | `correct` |
| `2_corrected/wordings.csv` | one normalized label for an item whose labels read differently but cover the same thing; applied last | `correct` |
| `2_corrected/words.csv` | correct words that hazm's word list lacks, so the automatic fixes leave them alone | `autocorrect` |
| `2_corrected/header_exceptions.csv` | items printed under a header whose code does not cover them, accepted as printed (a check, it changes nothing) | `check-structure` |
| `3_items/changes.csv` | the changes between series that happened, one row each (`from_series` → `to_series`, `type`: relabeled, recoded, recall_changed, merged, split, regrouped), or `unrelated` for a suggestion that is none; a suggestion a stated change covers needs no row | `changes` |
| `3_items/breaks.csv` | where a series breaks with its label unchanged, because what it covers changed (an "other X" item whose siblings end, an item that another stops overlapping), one row each (`series_id`, the series cut; `year`, the first year after it; `reason`, `agent`, `confidence`, `checked`). A change breaks every series it names, so an item that takes in what another drops needs a break | `series` |
| `4_groups/header_changes.csv` | the changes of group headers that happened, one row each (`from_group` → `to_group`, `type`: relabeled, continued, recall_changed, recoded, split, merged, regrouped, `detail`), or `unrelated` for a suggestion that is none | `groups` |
| `5_results/alerts.csv` | what a data user must know before comparing series across a year when the questionnaire's text does not show it (`A0001`: the surgeon fees of 063147 and 063148 reported with the hospital bill from 1397), one row each (`alert_id`, `year`, `series`, `title_en`, `title_fa`, `text_en`, `text_fa`, `agent`, `confidence`, `checked`). The changes follow the text only; a shift the data shows but no label states is an alert, never a change | `results` |

The columns of each are described in [Methods](methods/index.md): [corrections](methods/corrections.md)
and [matching decisions](methods/items.md). After editing,
run `uv run hiesir-codebook build --no-extract` and review the diff in `output/`.

### Which file a label fix goes in

A label change between two years becomes a recorded change of the item only
when what the item covers changes. Anything else is settled in correction,
so the item keeps one series:

- the PDF reader got the page wrong: `misreads.csv`;
- the print is wrong and the label reads otherwise once fixed (a wrong
  letter, a word cut off, a missing ezafe): `typos.csv`;
- a missing or extra comma, bracket or colon, where the meaning decides:
  `labels.csv`;
- the same word written two ways (spacing, ZWNJ, two correct forms or
  plurals): `writing.csv`;
- two wordings that cover the same thing (a word that adds nothing, the same
  list reordered): `wordings.csv`, taking the latest wording.

A real change in coverage (an item added to a list or dropped, a renamed
school level) stays a change of the item.

### When a fix merges series {#when-a-fix-merges-chains}

A fix that makes two years' labels alike merges their series, and the build
then reports what still points at the series that went away:

1. **Stale rows** in `curated/3_items/changes.csv`. Point each at the
   series of the same code that now covers its years; delete a row that
   now has the same series on both sides (it recorded the label change you
   just settled). An `unrelated` row for a suggestion the code no longer
   makes goes.
2. **English labels** of series that no longer exist in
   `curated/3_items/labels_en.csv`: delete them (the surviving series keeps its
   own).
3. **Household figures** quoted in decision notes can move a little, since a
   merged series changes its group's totals; a test checks every quote. Update
   the figure, and look again at any decision whose verdict changed.
4. **Run `uv run hiesir-codebook autocorrect`** and compare the normalized
   labels with the build before. A `variants` fix exists only while some
   item prints a word two ways in consecutive years; when the merge removes
   that item, the fix goes and the word can flip in every label (`برآورد`,
   `کم دوام`). Pin the form with a row in `writing.csv`.

Most decisions on changes were made by an AI model, with `checked` `false`.
To supervise them, open the review notebook:

```bash
uv run marimo run notebooks/review_changes.py
```

It lists the item or group decisions still to review (or the approved ones),
each column filtered in the table itself. *Riskiest first* puts on
top the decisions the evidence disagrees with: a change kept although its
households do not fit, or called unrelated although they do. A suggestion
that a stated change replaces has no row: the change lists it under
*replaces*, and approving the change approves that too. Each selected decision
gets a card with what it takes to judge it:

- the two sides, codes, years and labels, with the words a label gained or
  lost marked;
- the usage of each side by year (`data/code_usage.csv`): households, shown
  first, or share of expenditure, which adds up across codes (after a merge
  the share after should come near the sum before), where households do not;
  a side of several codes drawn as their sum, which **parts** breaks into one
  line per code (a sum of households counts some twice); the change marked
  in the colour of the household evidence (fits, does not fit, too few), a
  dotted line across it, and the rest of the code group as a trend line;
  where the recall period changes, each side shows its period and the card
  opens on shares: households move with how often an item is bought (×1 for
  one paid every month, up to ×12 for one bought once a year), shares are
  yearly whatever the period. A table lists the other codes of the group
  whose recall period changed that year, their share and households after
  over before, to show how items next to it took the new period;
- the neighbours: the items under the same headers in the year before and
  the year of the change, those that end or start marked;
- the rows as printed, cropped from the questionnaire PDFs (when they are in
  `data/pdf/`);
- the note.

A group header change gets a card of its own kind. Its evidence is how much
of the one header goes on under the other, by share of expenditure, each side
in its own year: of the header before, the share of the items still under the
header after (as they are, or through an item change), and of the header
after, the share that came from the header before. A header change is one
line going on, so one side at least should be mostly the other: a part split
off is all of the header after, a part merged in all of the header before.
The larger of the two decides: *fits* from 80%, *partly* from 40%, else *does
not fit*; *Riskiest first* puts the lowest on top. The card shows:

- the two headers, codes, years, labels and the two shares in words;
- the share of each header by year, the sum of its items, which **parts**
  stacks item by item (the seven largest, the others together), with the rest
  of the header above it as a trend line;
- its items under the headers printed above them, in the year before and the
  year of the change, each that does not go on tagged with what became of it:
  the header it moved to or came from, *ends* or *new*;
- the headers next to it, under the same header above, in printed order;
- the headers as printed, and the note.

The table selects one decision at a time; *Select: several* lets you tick
more, a card each. Each is approved on its own card: *Approve*, at the top of the card, sets its `checked` to `true` in
`curated/3_items/changes.csv` or `curated/4_groups/header_changes.csv`, *Take
back* to `false`; nothing else in the file changes. The table and its
selection stay as they are; the approval shows in it when a filter changes, or on *Refresh*, which
reads the curated file again (an edit made outside the notebook too).
A decision you disagree with stays unapproved: change the row and rebuild.

To learn more about a subject, *Search the questionnaires* at the bottom
finds every printed row, items and group headers: a code or its start
(`0631`), Persian words (`جراحی`, spaces and letter forms ignored) or the
start of English ones (`surg`), every word matching, between two years. A
row printed alike over several years is one row with its years (or one row
per year); selected rows show as printed, with the rows around them, in
their first and last year.

Open the notebook in one browser tab while it starts: `marimo run` gives
each tab its own session, and two sessions starting at once can fail on
importing IPython. Restart it if a card does not show.

## Tests

```bash
uv run pytest                     # everything but the slow tests (under a minute)
uv run pytest -m slow             # verify PDF extraction using the cache (needs data/pdf/)
uv run pytest -m slow --cache-clear  # clear pytest's cache and re-extract all years
uv run pytest -m "slow or not slow"   # all, as CI runs them
uv run ruff check . && uv run ruff format --check .
```

The slow tests record each PDF's SHA-256 and the installed Dabir version and Git
revision after a successful byte-for-byte comparison with `output/1_extracted/`.
CI restores these records across runs. A changed PDF triggers extraction for that
year. A Dabir change or an empty cache triggers extraction for every available year.
On a cache hit the test still checks the questionnaire and report hashes.

Changes to our own extraction code do not invalidate this cache. Run
`uv run pytest -m slow --cache-clear` to test such changes locally. To force a
fresh run in CI, delete the relevant `extraction-v1-` caches in GitHub Actions.
When an extractor change is intended, regenerate with
`uv run hiesir-codebook extract` and review the CSV diff before committing.
Fast tests also check that `output/2_corrected/`, `output/3_items/`,
and `output/4_groups/` are up to date; after changing `curated/` or the code, run
`uv run hiesir-codebook build --no-extract` and review the diff. Tests that
need the PDFs are skipped when `data/pdf/` is missing; on GitHub the workflow
downloads them from the release, and the code usage table is in git, so
every test runs there. `hiesir-codebook check-structure`
checks the corrected CSVs from the CSVs alone (duplicate codes, sub-code and
section order, empty texts, items outside their header; a test runs it too).

## Documentation

This site is built with [Material for MkDocs](https://squidfunk.github.io/mkdocs-material/)
from `docs/` and `mkdocs.yml`. The CSVs are copied in from `output/` at build
time, and the explorer's data (`explorer/data.json`) is made from them then
(`scripts/mkdocs_hooks.py`), so neither is duplicated in git.

The explorer is one component in `web/explorer/`, apart from the Python code
(its `README.md` describes the parts): the `<hies-explorer>` element, written
as ES modules in `src/` (the data logic in `src/core/`, the interface text in
`src/i18n/`, English and Farsi, the views in `src/ui/`) and styles in
`styles/`. The build bundles
them, without Node, into one script and one stylesheet. The docs page
`docs/explorer.md` (and `explorer.fa.md`) loads those inside the site through
`overrides/explorer.html`, taking the site's colours, fonts and dark mode.

Diagrams are drawn as inline SVG by `scripts/diagrams.py`, one function per
diagram, after the editorial rules of
[diagram-design](https://github.com/cathrynlavery/diagram-design): every node a
distinct idea, connectors at right angles, labels on a mask clear of their
line, at most one element in the accent colour. A page places one with the
marker `<!-- diagram: name -->` on a line of its own; the Farsi page gets the
same layout mirrored, with its own text. Colours and fonts come from classes
styled in `docs/assets/extra.css` with the theme's colours, so a diagram takes
the site's light or dark scheme. An unknown name stops the site build.

Counts are never typed into a page: write the name of a figure in
`output/metrics.json` between double curly braces, such as `changes.one_to_one.confirm`,
and the build writes the number (in Persian digits on Farsi pages). Each build
rewrites the file, so its diff shows what a change did; an unknown name
stops the site build and fails a test.

Every page has two versions: `page.md` (English) and `page.fa.md` (Farsi, served
under `/fa/`, right to left). A page without a Farsi version falls back to the
English one. When you change a page, update the other language too; Farsi
headings carry the English id (`## اصلاحات {#corrections}`) so that links work in
both languages.

```bash
uv run --group docs mkdocs serve      # preview at http://127.0.0.1:8000, reloads on save
uv run --group docs mkdocs build --strict   # what GitHub runs: fails on broken links
```

Every push to `main` runs the tests and publishes the site to GitHub Pages
(`.github/workflows/pages.yml`).

## Questionnaire PDFs

The PDFs are not in git: they are attached to the GitHub release
[`questionnaires`](https://github.com/Open-Data-for-Iran/HIESIR-Codebook/releases/tag/questionnaires),
and every site build downloads them and publishes them under `pdf/`, listed on
the [Questionnaires](questionnaires.md) page and linked from each item in the
explorer. `data/pdfs.csv` (in git) lists each one with its size and SHA-256;
`hiesir-codebook pdfs download` fetches them into `data/pdf/` under the
release's names (`questionnaire_<year>[_urban|_rural].pdf`) and checks each
against the list, and `pdfs verify` checks a copy you already have. The site
workflow downloads them the same way. To add or replace one:

```bash
cp <file> data/pdf/questionnaire_1404.pdf                               # the release name
uv run hiesir-codebook pdfs manifest                                    # data/pdfs.csv from data/pdf/
gh release upload questionnaires data/pdf/questionnaire_1404.pdf --clobber
```

then commit `data/pdfs.csv`. A local site build uses `data/pdf/`, or the
folder in `$HIESIR_PDF_DIR`. A copy with the old names (`Questionnaire 1386.pdf`)
is renamed with `hiesir-codebook pdfs rename`.

### hazm's word list

[hazm](https://github.com/roshan-research/hazm) (MIT licence) ships a Persian
word list with corpus frequencies and parts of speech, verb stems, stopwords
and abbreviations as plain text files. `hiesir-codebook hazm download` fetches
them from hazm's repository at a fixed release (v0.12.1) into `data/hazm/`,
outside git, and checks each against the size and SHA-256 listed in
`hazm_data.py`; `hazm verify` checks a copy, `hazm list` shows what each file
holds. `hazm_data.words()`, `verbs()` and `stopwords()` read them as polars
tables, so hazm itself (which needs Python 3.12 or 3.13) is not needed. The
correction's lexicon (`correction/lexicon.py`) is built from them.

## License

MIT, see `LICENSE` in the repository.
