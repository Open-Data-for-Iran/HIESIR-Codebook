# How the code works

The code lives in three folders under `src/hiesir_codebook/`, one per kind of
work: `extraction/` (PDFs to `output/1_extracted/`), `correction/` (to
`output/2_corrected/`) and `linking/` (chains, changes, series and groups
across years, to `output/3_items/` and `output/4_groups/`).

- `pdf_text.py` rebuilds right-to-left text from glyph positions. Glyphs without
  a Unicode mapping (1382) are decoded through their glyph names. A gap wider than
  0.15 of the font size is a space. A ZWNJ is recovered where a joining letter is
  drawn in its final or isolated form and touches the next letter (`چراغ‌خوراک‌پزی`);
  fonts that map each letter form to its own code map the isolated form to the
  plain letter, so there a plain letter counts as isolated.
- `glyph_db.py` repairs fonts whose ToUnicode map is wrong (1395, 1396, 1399,
  1402: بخش extracts as لاوش). Each glyph's outline is hashed and looked up in
  `src/hiesir_codebook/extraction/data/glyph_db.json` (tracked), which is built from the clean PDFs. A font is treated as
  broken when its ToUnicode map disagrees with the database: clean PDFs agree
  100%, broken fonts disagree on 0.8% or more. A text span names its font
  without the subset prefix, and a page often embeds two subsets under one
  name (a few digits, and the letters); the span's font is the one that has
  outlines for its glyphs. The database keeps each glyph's
  form as the clean PDFs' shaped fonts map it (ﻬ medial, ﻪ final, ه isolated), so
  the ZWNJ recovery works in the repaired years too (میوه‌گیری). To rebuild the database:
  `uv run hiesir-codebook glyph-db`. The extraction
  stops with an error when the database is missing, or knows under 50% of a
  PDF's glyph outlines (0.94–1.0 in 1383–1403, 0.82 in 1382): then the hashes no
  longer match, for example after a fontTools change, and broken fonts would go
  unnoticed. A unit test pins the hash of a known outline for the same reason.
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
  before the first section, a page whose text is turned sideways), the glyphs it could not read (a broken font's
  glyph missing from the database, an unmapped glyph without a usable name)
  and every quirk repair it made (`repaired: ...`, `left out: ...`),
  one row per reason and text with its count and pages. A test fails when a
  repair turns up in a year `layout.QUIRKS` does not list for it: look at the
  PDF, then add the year there. Most rows are table
  headings repeated on every page; the rest is what to look at in a new year.
  Pages turned sideways (a /Rotate, or text drawn vertically on an upright
  page) are not read: glyph boxes are read unrotated, so their text would fall
  apart into letters. In every year they are the landscape income tables after
  the expenditure part.
- `correct.py` reads every questionnaire of `output/1_extracted/` into one
  polars table and, with `--check`, tests the result against the code
  usage table. `corrections.py` first applies
  `curated/2_corrected/corrections.csv` (codes, rows, sections) and holds the
  structure check, with `curated/2_corrected/header_exceptions.csv` (see
  [Corrections](corrections.md)). Then each description goes through the label
  steps, each adding a column to the table (each distinct label once):
  `canonical` (`canonical.csv`), `house_style`
  (`rules.py`: punctuation spacing, the Academy's spelling rules), `letters`
  (the `text` rows of `spelling.csv`), `words` (`words.csv`) and
  `spelling` (the `word` rows of `spelling.csv`); `labels.py` then applies the
  row decisions of `labels.csv` (the `label` column, the corrected description)
  and finds the labels still written two ways. `fixes.py` reads every file of
  fixes; `metrics.py` counts what each column changes.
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
- `chains.py` builds the chains (matching stage 1), `changes.py` finds the
  changes between them (stage 2), `series.py` joins them into series
  (stage 3), and `groups.py`
  follows the group headers.
- `pdfs.py` lists the PDFs in `data/pdfs.csv` (name, year, form, size,
  SHA-256), downloads them from the release and checks a copy against it.
- `usage.py` reads the code usage table
  (`data/code_usage.csv`) for `correct.py` and `changes.py`.
- `csv_io.py` reads and writes every CSV the same way: UTF-8 with a BOM (so
  Excel shows the Persian text), LF line endings, every field a string (so a
  code keeps its leading zero).
- `utils.py` holds the Persian text normalisation helpers, usable on their own:
  `normalize_persian` (letters, digits, tatweel, spacing), `to_ascii_digits` /
  `to_persian_digits`, `canonical` (presentation forms → base letters),
  `normalize_visual` (fix-up for right-to-left glyph text) and `loose_key`
  (comparison that ignores spacing, ZWNJ and punctuation).
