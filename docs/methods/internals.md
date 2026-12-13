# How the code works

The code lives in three folders under `src/hiesir_codebook/`, one per kind of
work: `extraction/` (PDFs to `output/1_extracted/`), `correction/` (to
`output/2_corrected/`) and `linking/` (series, changes and groups
across years, to `output/3_items/` and `output/4_groups/`).

- `dabir_text.py` reads the PDFs with [Dabir](https://github.com/Open-Data-for-Iran/Dabir)
  (since 2026-11-29). Dabir identifies each embedded font by its glyph shapes and takes every
  character from a reference copy of the font, so the broken ToUnicode maps of 1395–1402 need no
  repair here; it finds spaces and ZWNJs from the gaps between glyphs and splits a line at the
  table's drawn column borders. This module writes the text in this project's conventions:
  Dabir's characters, right to left as drawn, go through `normalize_visual`, so codes and Latin
  letters come out as before (`03123 M`). It keeps two spacing rules (digits of one number may be
  kerned apart; a space needs a gap on the page), flips positions to measure from the top of the
  page, and counts the glyphs Dabir could not verify into the report. `lines.py` holds what it
  gives `parse.py`: lines with their segments, table rules, and the report's notes.
- The PyMuPDF reader used before, with its glyph database for the broken fonts
  (`pdf_text.py`, `glyph_db.py`, `uv run hiesir-codebook glyph-db`), is kept on the branch
  `pymupdf-extraction`. Against it, Dabir keeps every row of every year; the descriptions differ
  in the ellipses (three dots are drawn, the old reader dropped one) and in one bracket in 1384
  that Dabir's PDF parser cannot read (put back in `curated/2_corrected/misreads.csv`).
- `parse.py` finds code lines and attaches wrapped description lines to them,
  using the table rules and column borders.
- `layout.py` holds what a new year may need changed: the distances within a
  table row (in points; not relative to the font size, since the 12 pt text of
  1382–1385 sits in rows as tall as the 11 pt text of later years, and scaled
  distances pulled column headings into descriptions there), the field labels
  printed inside description cells, and the print quirks the parser repairs,
  each with the years it is seen in: a stray comma inside a code (1384–1385),
  a header code list wrapped onto the next line or split around its text, a
  sub-code above its code in a tall cell (1391–1394), an item continued on
  the next page, source-code notes and field labels left out.
- Each extraction also writes `output/1_extracted/reports/report_<year>.csv` (tracked, so a change shows in the diff): the text it left
  out (not aligned to its column border, no code line near it, a code
  continuation with no header, a page number, a stray two-digit header, text
  before the first section, a page whose text is turned sideways), the glyphs it could not read (a glyph no font
  could verify, kept as the PDF maps it)
  and every quirk repair it made (`repaired: ...`, `left out: ...`),
  one row per reason and text with its count and pages. A test fails when a
  repair turns up in a year `layout.QUIRKS` does not list for it: look at the
  PDF, then add the year there. Most rows are table
  headings repeated on every page; the rest is what to look at in a new year.
  Pages turned sideways (a /Rotate, or text drawn vertically on an upright
  page) are not read. In every year they are the landscape income tables after
  the expenditure part.
- `correct.py` reads every questionnaire of `output/1_extracted/` into one
  polars table and, with `--check`, tests the result against the code
  usage table. `misreads.py` first puts right what the PDF reader misread
  (`curated/2_corrected/misreads.csv`), and the label is kept as `printed`;
  `corrections.py` then applies
  `curated/2_corrected/corrections.csv` (codes, rows, sections) and holds the
  structure check, with `curated/2_corrected/header_exceptions.csv` (see
  [Corrections](corrections.md)). Then each description goes through the label
  steps, each adding a column to the table (each distinct label once):
  `typos` (`typos.csv`), then `labels.py` applies the row decisions of
  `labels.csv` (the `intended` column, the label as the form meant it), then
  the steps that normalize: `canonical` (`canonical.csv`), `house_style`
  (`rules.py`: punctuation spacing, the Academy's spelling rules), `letters`
  (the `text` rows of `writing.csv`), `words` (`words.csv`) and `spelling`
  (the `word` rows of `writing.csv`); `wordings.py` then gives an item one
  wording (`wordings.csv`: the `label` column, the corrected description); `labels.py` also finds the labels still written two ways. `fixes.py` reads every file of
  fixes. During correction, `correct.py` saves yearly counts for intermediate
  label changes in `output/2_corrected/label_changes.csv`. `metrics.py` reads
  these counts alongside the corrected questionnaires.
- `words.py` (`hiesir-codebook autocorrect`) writes the two files of fixes
  the build applies (`output/2_corrected/autocorrect/`): `canonical.csv`
  (`canonical.py`) and `words.csv`, from a chain of finders (learned and folded
  in `canonical.py`, variant in `variants.py`, hazm's rules in `hazm_rules.py`),
  with hazm's word list
  (`lexicon.py`: hazm's words, the forms of its verbs and
  `curated/2_corrected/words.csv`, as one polars table). `text.py` holds what
  all the steps mean by a word and the folds that make two spellings one key
  (`letters`, `word_key`, `label_key`), each usable on a string and on a polars
  column alike.
- `compare.py` compares two descriptions (`same`, `minor`, `broadened`, ...)
  and handles provider qualifiers; shared by the matching stages.
- `series.py` builds the series (matching stage 1), `changes.py` finds the changes between them (stage 2),
  and `groups.py` follows the group headers, types their changes and finds the flows inside them.
- `results.py` joins the stages into the flat tables of `5_results/`, with the alerts of
  `curated/5_results/alerts.csv`;
  `package.py` makes them a data package.
- `pdfs.py` lists the PDFs in `data/pdfs.csv` (name, year, form, size,
  SHA-256), downloads them from the release and checks a copy against it.
- `usage.py` reads the code usage table
  (`data/code_usage.csv`) for `correct.py` and `changes.py`.
- `read_table` in `__init__.py` reads CSV fields as Polars strings so codes keep
  their leading zeros and blank cells stay empty. `write_table` and `write_rows`
  use LF line endings and include a UTF-8 BOM by default so Excel shows Persian text.
- `utils.py` holds the Persian text normalisation helpers, usable on their own:
  `normalize_persian` (letters, digits, tatweel, spacing), `to_ascii_digits` /
  `to_persian_digits`, `canonical` (presentation forms → base letters),
  `normalize_visual` (fix-up for right-to-left glyph text) and `loose_key`
  (comparison that ignores spacing, ZWNJ and punctuation).
