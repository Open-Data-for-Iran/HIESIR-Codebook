# curated/ — hand-kept decisions

These are the only data files anyone edits; every row says why. Each folder
holds the decisions applied to the `output/` folder of the same name.

| File | What it fixes | Applied by |
|---|---|---|
| `2_corrected/misreads.csv` | where the PDF reader got the page wrong (a box caption read into a label, a printed bracket left out, the letters of a word set apart), so `printed` is the label as the page prints it (`years`, `code`, `find`, `replace`, `kind`, `reason`); applied first | `correct` |
| `2_corrected/corrections.csv` | single items and group headers in a single year: wrong codes, wrong texts, missing sections | `correct` |
| `2_corrected/typos.csv` | the print errors no rule settles that change what a label reads: wrong letters, words cut off, stray marks, wrong words (`find`, `replace`, `match`, `years`, `reason`) | `correct` |
| `2_corrected/writing.csv` | the same for how a word is written, where the label reads the same once fixed: glued words, a glued و, a suffix set apart, or one of two correct forms (حیوانات -> حیوان‌ها) (same columns) | `correct` |
| `2_corrected/labels.csv` | single rows that miss a comma, a bracket or a colon the meaning needs, or have one too many; each row names only the stretch it changes, in the label as intended (`years`, `code`, `find`, `replace`, `reason`); applied right after the typos | `correct` |
| `2_corrected/wordings.csv` | one normalized label for an item whose labels read differently but cover the same thing (a word that adds nothing, a generic word, the same list reordered): the years take the label of the `like` year (`code`, `years`, `like`, `reason`); applied last | `correct` |
| `2_corrected/words.csv` | correct words that hazm's word list lacks (`word`, `reason`), so the automatic fixes leave them alone (`والک`, a plant, is not و + الک) | `autocorrect` |
| `2_corrected/header_exceptions.csv` | items printed under a header whose code does not cover them, accepted as printed | `check-structure` (a check, it changes nothing) |
| `3_items/changes.csv` | the changes between series that happened, one row each (`from_series` → `to_series`, `type`: relabeled, recoded, recall_changed, merged, split, regrouped), or `unrelated` for a suggestion that is none; a suggestion a stated change covers needs no row; in series-id order | `changes` |
| `4_groups/header_changes.csv` | the header changes between groups that happened, one row each (`from_group` → `to_group`, `type`: relabeled, recoded; `detail` as for items), or `unrelated` for a suggestion that is none; in group-id order. Content changes need no row: the code finds them from the items and scores them | `groups` |
| `2_corrected/labels_en.csv` | the English label of each section wording (`section`, `label_fa` as printed, `label_en`, `note`, `source`, `checked`) | `results` |
| `3_items/labels_en.csv` | the English label of each series (`series_id`, `label_en`, `note`: what was looked up, `source`, `checked`) | `results` |
| `4_groups/labels_en.csv` | the English label of each wording of a group header (`section`, `code`, `label_fa`, `label_en`, `note`, `source`, `checked`) | `results` |
| `5_results/section_notes.csv` | what to know about a section in some years, in English and Persian (`years`: one year or a range like `1384-1404`, `section`, `note_en`, `note_fa`): section 10 emptied into section 13 from 1384, the blank page of 1383 section 2 | `results` |
| `data/code_corrections.csv` | wrong codes in the raw data (`data/code_usage.csv`): `year`, `data_code` as the data stores it, the `expenditure_code` it stands for in the codebook (empty: noise, no item), `reason` | the household checks of `correct` (`correct --check`); nothing else yet |

`confidence` (the decision tables) is how sure the deciding agent is of its
judgment, from 0 to 1: its own estimate, not a probability; the build checks
the range and carries it to the results. `checked` is `true` once a person has checked a row and `false` for an AI
model's row nobody has checked yet (the decision tables and the label tables
have it; the build does not read it). To review the decisions on changes,
open the notebook `uv run marimo run notebooks/review_changes.py`: it shows
each decision with its two sides (the words a label gained or lost marked),
its usage by year, its neighbours, its rows as printed and its note, and its
*Approve selected* button sets `checked` to `true` in
`3_items/changes.csv` or `4_groups/header_changes.csv`, changing nothing else.

After editing, run `uv run hiesir-codebook build --no-extract` and review
the diff in `output/`. The columns are described in `docs/methods/`.

## Why 054045 has no recorded predecessors in 1386

The last questionnaire to list choppers (`054024`, annual recall) and
earthenware and stone cookware (`054031`, monthly recall) was 1385. In 1386
the questionnaire introduced `054045` for other household articles, with
annual recall. Its wording leaves open which goods it covers. The sum of
the two earlier household counts was 49, compared with 160 for the new
code. The different recall periods also limit that comparison.

The timing alone provides too little evidence to treat the two earlier
items as an exhaustive match for the new code. We removed the manually
added merge from `3_items/changes.csv` and leave the relationship unknown.
There was no automatic suggestion to reject with an `unrelated` row.
