# curated/ — hand-kept decisions

These are the only data files anyone edits; every row says why. Each folder
holds the decisions applied to the `output/` folder of the same name.

| File | What it fixes | Applied by |
|---|---|---|
| `2_corrected/corrections.csv` | single items and group headers in a single year: wrong codes, wrong texts, missing sections | `correct` |
| `2_corrected/spelling.csv` | the errors no rule settles: typos, truncated words, glued words, text the PDF reading mangled | `correct` |
| `2_corrected/labels.csv` | single rows whose label differs from the other years only in how it is written (a missing comma or bracket), where the meaning decides (`years`, `code`, `find`, `replace`, `reason`) | `correct` |
| `2_corrected/words.csv` | correct words that hazm's word list lacks (`word`, `reason`), so the automatic fixes leave them alone (`والک`, a plant, is not و + الک) | `autocorrect` |
| `2_corrected/header_exceptions.csv` | items printed under a header whose code does not cover them, accepted as printed | `check-structure` (a check, it changes nothing) |
| `3_items/changes.csv` | decisions on changes between chains (`from_chains` → `to_chains`: same, recoded, merged, split, regrouped): add, reject, amend on top, confirm below | `changes` |
| `4_groups/changes.csv` | decisions on changes between group headers (`from_group` → `to_group`: continued, split, merged, regrouped, moved): add, reject, amend on top, confirm below | `groups` |
| `2_corrected/labels_en.csv` | the English label of each section wording (`section`, `label_fa` as printed, `label_en`, `note`, `source`, `checked`) | `results` |
| `3_items/labels_en.csv` | the English label of each chain (`chain_id`, `label_en`, `note`: what was looked up, `source`, `checked`); a series takes its last chain's | `results` |
| `4_groups/labels_en.csv` | the English label of each group (`group_id`, `label_en`, `note`, `source`, `checked`) | `results` |
| `5_results/section_notes.csv` | what to know about a section in some years, in English and Persian (`years`: one year or a range like `1384-1403`, `section`, `note_en`, `note_fa`): section 10 emptied into section 13 from 1384, the blank page of 1383 section 2 | `results` |
| `data/code_corrections.csv` | wrong codes in the raw data (`data/code_usage.csv`): `year`, `data_code` as the data stores it, the `expenditure_code` it stands for in the codebook (empty: noise, no item), `reason` | the household checks of `correct` (`correct --check`); nothing else yet |

`checked` is `true` once a person has checked a row and `false` for an AI
model's row nobody has checked yet (the decision tables and the label tables
have it; the build does not read it).

After editing, run `uv run hiesir-codebook build --no-extract` and review
the diff in `output/`. The columns are described in `docs/methods/`.
