"""Verify each year's extraction once per PDF digest and installed Dabir revision.

The PDFs are not in git, so these tests skip when data/pdf/ is missing (CI
downloads them from the release).  A failure means the extractor's output
changed: if the change is intended, regenerate with `uv run hiesir-codebook
extract` and review the diff.
"""

from pathlib import Path

import pytest

from hiesir_codebook import SUPPORTED_YEARS, write_csv
from hiesir_codebook.extraction import Notes, dabir_version, write_report
from hiesir_codebook.extraction.layout import QUIRKS
from hiesir_codebook.extraction.parse import extract_year, pdf_path
from hiesir_codebook.extraction.pdfs import sha256

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
EXTRACTED = ROOT / "output" / "1_extracted"
REPAIRED_FONT_YEARS = [1395, 1396, 1399, 1402]


@pytest.mark.slow
@pytest.mark.parametrize("year", SUPPORTED_YEARS)
def test_extract_matches_tracked_csv(year, tmp_path, cache):
    """On a cache miss, extract the year and run three checks:

    - the CSV and its report are the tracked ones;
    - every print-quirk repair it makes is one ``layout.QUIRKS`` lists for the
      year (a repair in a new year: look at the PDF, then add the year);
    - in the repaired-font years every glyph is found in the glyph database
      (the 1396 isolated alef is learnt from 1387).
    """
    pdf = pdf_path(year, DATA)
    if not pdf.exists():
        pytest.skip(f"no PDF for {year} in {DATA / 'pdf'}")
    out = tmp_path / f"questionnaire_{year}.csv"
    report = tmp_path / f"report_{year}.csv"
    key = f"extraction/{year}"
    inputs = {"pdf": sha256(pdf), "dabir": dabir_version()}
    tracked = {p.name: sha256(p) for p in (EXTRACTED / out.name, EXTRACTED / "reports" / report.name)}
    previous = cache.get(key, {})
    if previous.get("inputs") == inputs:
        assert tracked == previous["outputs"], "Tracked CSV changed. Verify with pytest -m slow --cache-clear"
        return

    notes = Notes()
    write_csv(extract_year(year, DATA, notes), out)
    write_report(notes.items, report)
    assert out.read_bytes() == (EXTRACTED / out.name).read_bytes()
    assert report.read_bytes() == (EXTRACTED / "reports" / report.name).read_bytes()

    quirk_of = {q.note: name for name, q in QUIRKS.items()}
    unlisted = sorted(
        {
            quirk_of[d.reason]
            for d in notes.items
            if d.reason in quirk_of and year not in QUIRKS[quirk_of[d.reason]].years
        }
    )
    assert unlisted == [], f"repairs not listed for {year} in layout.QUIRKS: {unlisted}"

    if year in REPAIRED_FONT_YEARS:
        assert [n for n in notes.items if "glyph" in n.reason] == []

    # Never cache a failed extraction or a missing PDF.
    cache.set(key, {"inputs": inputs, "outputs": tracked})


@pytest.mark.parametrize("year", REPAIRED_FONT_YEARS)
def test_repaired_fonts_keep_zwnj(year):
    """In the years whose ToUnicode maps are broken, the glyphs are read by their shapes, and the
    ZWNJ after a final ه is still recovered."""
    text = (EXTRACTED / f"questionnaire_{year}.csv").read_text(encoding="utf-8-sig")
    assert "میوه‌گیری" in text  # 053214, printed with a final ه
    assert "میوهگیری" not in text
