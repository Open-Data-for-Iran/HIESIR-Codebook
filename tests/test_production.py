"""Reproduce the release from the tracked inputs alone, outside the checkout."""

import json
import shutil
from pathlib import Path

import pytest

from hiesir_codebook import EXTRACTED, RESULTS, SUPPORTED_YEARS, extraction, package
from hiesir_codebook.extraction import parse, pdfs
from hiesir_codebook.production.build import build_all

ROOT = Path(__file__).resolve().parents[1]


def test_extraction_manifest_matches_tracked_files():
    """Check the shipped records even in a checkout without the PDFs."""
    folder = ROOT / EXTRACTED
    records = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    digests = {e.name: e.sha256 for e in pdfs.load_manifest(ROOT / "data/pdfs.csv")}
    assert set(records) == {str(year) for year in SUPPORTED_YEARS}
    for year in SUPPORTED_YEARS:
        record = records[str(year)]
        assert record["inputs"]["pdf"] == digests[pdfs.published_name(year)]
        files = (folder / f"questionnaire_{year}.csv", folder / "reports" / f"report_{year}.csv")
        assert record["outputs"] == {p.name: pdfs.sha256(p) for p in files}


def test_build_reuses_each_year_until_inputs_or_outputs_change(tmp_path, monkeypatch):
    data, out = tmp_path / "data", tmp_path / "extracted"
    (data / "pdf").mkdir(parents=True)
    for year in (1382, 1383):
        parse.pdf_path(year, data).write_bytes(b"first PDF")
    calls = []

    def extract_year(year, data, notes):
        calls.append(year)
        return []

    monkeypatch.setattr(parse, "extract_year", extract_year)
    monkeypatch.setattr(extraction, "dabir_version", lambda: ["1", "abc"])

    def refresh():
        calls.clear()
        for year in (1382, 1383):
            extraction.build(year, data, out)
        return calls

    assert refresh() == [1382, 1383]
    assert refresh() == []
    parse.pdf_path(1383, data).write_bytes(b"other PDF")
    assert refresh() == [1383]
    monkeypatch.setattr(extraction, "dabir_version", lambda: ["1", "def"])
    assert refresh() == [1382, 1383]
    (out / "questionnaire_1382.csv").write_bytes(b"damaged")
    assert refresh() == [1382]
    (out / "reports/report_1383.csv").unlink()
    assert refresh() == [1383]
    assert refresh() == []
    extraction.build(1382, data, out, force=True)
    assert calls == [1382]


def test_failed_extraction_does_not_mark_year_current(tmp_path, monkeypatch):
    (tmp_path / "pdf").mkdir()
    parse.pdf_path(1382, tmp_path).write_bytes(b"PDF")
    out = tmp_path / "extracted"
    monkeypatch.setattr(parse, "extract_year", lambda *_: [])

    def fail(*args):
        raise OSError("report failed")

    monkeypatch.setattr(extraction, "write_report", fail)
    with pytest.raises(OSError, match="report failed"):
        extraction.build(1382, tmp_path, out)
    assert not (out / "manifest.json").exists()


def test_missing_dictionary_fails_before_writing_any_output(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(FileNotFoundError, match="autocorrect"):
        build_all(extract_pdfs=False)
    assert not Path("output").exists()


def test_production_from_tracked_inputs(tmp_path, monkeypatch):
    for folder in ("curated", "output/1_extracted", "output/2_corrected/autocorrect"):
        shutil.copytree(ROOT / folder, tmp_path / folder)
    (tmp_path / "data").mkdir()
    for file in ("pdfs.csv", "code_usage.csv"):
        shutil.copyfile(ROOT / "data" / file, tmp_path / "data" / file)

    monkeypatch.chdir(tmp_path)
    build_all(extract_pdfs=False)
    expected = ROOT / RESULTS
    assert {p.name for p in RESULTS.glob("*.csv")} == {p.name for p in expected.glob("*.csv")}
    for path in RESULTS.glob("*.csv"):
        assert path.read_bytes() == (expected / path.name).read_bytes(), path.name
    package.check(package.write(RESULTS, tmp_path / "package", "test", ""))
