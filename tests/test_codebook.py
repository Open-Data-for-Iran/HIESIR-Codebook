"""Offline loading, schema checks and indexes for Step 2."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from hiesir_codebook import SUPPORTED_YEARS, Codebook, package
from hiesir_codebook.classifications import Assignment, Category, Classification

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "output" / "5_results"


@pytest.fixture(scope="module")
def release(tmp_path_factory):
    return package.write(RESULTS, tmp_path_factory.mktemp("release"), "abc123", "2026-12-12")


@pytest.fixture(scope="module")
def local():
    return Codebook(path=str(RESULTS))


def test_local_and_release_match(local, release):
    cb = Codebook(path=release)
    assert local.version is None
    assert cb.version == package.DATA_VERSION
    assert local.years == cb.years == tuple(SUPPORTED_YEARS)
    assert local.tables.years.height > len(local.years)
    assert set(cb.tables) == {p.stem for p in RESULTS.glob("*.csv")}
    for table in cb.tables:
        assert cb.tables[table].equals(local.tables[table])
    assert cb._index.items == local._index.items
    assert cb._index.observations == local._index.observations
    assert cb._index.participants == local._index.participants
    for year in cb.years:
        q = cb.classification(year=year)
        other = local.classification(year=year)
        assert q.categories == other.categories
        for code in q.categories:
            assert q.codes(code) == other.codes(code)


def test_item_lookup_and_indexes(local):
    index = local._index
    offset = index.item_offset(1389, 11241)
    assert offset == index.item_offset(1389, "011241")
    row = local.tables.items.row(offset, named=True)
    assert (row["year"], row["expenditure_code"]) == (1389, "011241")
    with pytest.raises(KeyError):
        index.item_offset(1389, "11241")
    with pytest.raises(KeyError):
        index.item_offset(1383, 231)
    with pytest.raises(ValueError, match="1381"):
        index.item_offset(1381, 11241)
    sid = row["series_id"]
    assert (1389, "011241") in index.observations[sid]
    (merge,) = index.incoming[sid]
    assert index.participants[merge]["to"] == (sid,)
    assert len(index.participants[merge]["from"]) == 3
    for source in index.participants[merge]["from"]:
        assert merge in index.outgoing[source]
    for table in (local.tables.group_changes, local.tables.group_header_changes):
        for cid in table["change_id"]:
            assert set(index.participants[cid]) == {"from", "to"}
    copy = local.tables.items
    copy.drop_in_place("year")
    assert "year" in local.tables.items.columns


def test_classifications_are_local_and_annual(release):
    cb = Codebook(release)
    with pytest.raises(ValueError, match="already registered"):
        cb.register(cb.classification(year=1403))
    for year in (1402, 1403):
        scheme = Classification(
            "study",
            year,
            universe=cb.classification(year=year).universe,
            categories=[Category("sample", "Sample", "نمونه")],
            assignments=[Assignment("011111", "sample")],
        )
        cb.register(scheme)
        assert cb.classification("study", year=year).codes("sample") == ("011111",)
        with pytest.raises(ValueError, match="already registered"):
            cb.register(scheme)
    assert cb.classifications == ("questionnaire", "study")
    with pytest.raises(KeyError):
        cb.classification("study", year=1401)
    with pytest.raises(ValueError, match="unknown expenditure_code"):
        cb.register(Classification("another", 1403, universe=["bad"], categories=[], assignments=[]))


def test_offline_without_production_imports(release, tmp_path):
    script = """
import sys
for module in ("cyclopts", "dabir", "xlsxwriter"):
    sys.modules[module] = None  # the build extra, absent from a plain installation
from hiesir_codebook import Codebook
cb = Codebook(sys.argv[1])
assert cb.classification(year=1389).categories_for("011241")[-1] == "01124"
assert cb.classifications == ("questionnaire",)
assert cb.item(1388, "011241").history().changes
assert cb.search("rice")
for module in ("extraction", "correction", "linking", "results", "excel", "production", "package", "cli"):
    assert "hiesir_codebook." + module not in sys.modules
"""
    subprocess.run([sys.executable, "-I", "-c", script, str(release)], cwd=tmp_path, check=True)


@pytest.mark.parametrize("problem", ["version", "primaryKey", "path", "type"])
def test_incompatible_release(release, tmp_path, problem):
    manifest = json.loads((release / "datapackage.json").read_text(encoding="utf-8"))
    resource = manifest["resources"][0]
    if problem == "version":
        manifest["version"] = "0.2.0"
    elif problem == "primaryKey":
        resource["schema"]["primaryKey"] = []
    elif problem == "path":
        resource["path"] = "../years.csv"
    else:
        resource["schema"]["fields"][0]["type"] = "string"
    (tmp_path / "datapackage.json").write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ValueError, match=r"datapackage.json.*(version|years.csv)"):
        Codebook(tmp_path)


@pytest.mark.parametrize(
    ("file", "problem", "message"),
    [
        ("items", "column", "expenditure_code"),
        ("items", "duplicate", "duplicate key"),
        ("items", "reference", "series_id"),
        ("change_series", "side", "side"),
        ("change_series", "participant", "from_series"),
    ],
)
def test_inconsistent_tables(release, tmp_path, file, problem, message):
    folder = shutil.copytree(release, tmp_path / "copy")
    path = folder / f"{file}.csv"
    text = path.read_text(encoding="utf-8")
    if problem == "column":
        text = text.replace("expenditure_code", "wrong", 1)
    elif problem == "duplicate":
        text += text.splitlines()[1] + "\n"
    elif problem == "reference":
        text = text.replace("S-011111-1383", "S-999999-1383", 1)
    elif problem == "side":
        text = text.replace(",from,", ",other,", 1)
    else:
        header, _, rest = text.split("\n", 2)
        text = header + "\n" + rest
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        Codebook(folder)
