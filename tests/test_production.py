"""Reproduce the release from the tracked inputs alone, outside the checkout."""

import shutil
from pathlib import Path

import pytest

from hiesir_codebook import RESULTS, package
from hiesir_codebook.production.build import build_all

ROOT = Path(__file__).resolve().parents[1]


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
