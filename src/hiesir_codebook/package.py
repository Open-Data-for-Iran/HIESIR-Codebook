"""The data release: ``output/5_results/`` as a Frictionless data package.

    uv run hiesir-codebook package

writes ``dist/package/hies-expenditure-codebook-v<version>/`` and its zip:

- every CSV of ``output/5_results/``, byte for byte but without the BOM
  (the package is for programs; the Excel release is for people);
- ``datapackage.json``: the version, the commit it was built from, the
  licence, how to cite it, and a schema for every file: each column's type,
  what it means, the values it may take, the primary key and the foreign
  keys between the files;
- ``README.md``: a short guide.

Then it checks the package against its own schema (:func:`check`).  Nothing
is tracked: ``dist/`` is ignored, the release is made whenever one is due.

The schema is a contract.  The version says what changed:

- patch: corrections to the data;
- minor: a new year, new changes, new columns or files;
- major: a column renamed or removed, or its meaning changed (before 1.0.0
  such a change raises the minor version: 0.3.0 renamed ``note`` of
  ``years.csv`` to ``note_en``).

The release is tagged ``data-v<version>``, apart from the questionnaire
PDFs (``questionnaires``) and the Excel workbooks.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import polars as pl

from . import RESULTS, SUPPORTED_YEARS
from .metadata import REPOSITORY, SITE
from .storage.columns import BY_FILE
from .storage.loader import load
from .storage.schema import NAME, RESOURCES, table_schema

DATA_VERSION = "0.7.0"
SPAN = f"{SUPPORTED_YEARS[0]}-{SUPPORTED_YEARS[-1]}"  # the years in the codebook: 1382-1404
TAG = f"data-v{DATA_VERSION}"
PACKAGE = Path("dist") / "package"


def package(results: Path = RESULTS, commit: str = "", created: str = "") -> dict:
    """The datapackage.json of the CSVs in ``results``."""
    names = sorted(p.name for p in results.glob("*.csv"))
    if set(names) != set(BY_FILE):
        raise ValueError(f"the files are not those the schema knows: {sorted(set(names) ^ set(BY_FILE))}")
    resources = []
    for file, columns in BY_FILE.items():
        title, _, _ = RESOURCES[file]
        if pl.scan_csv(results / file, infer_schema=False).collect_schema().names() != columns:
            raise ValueError(f"{file}: unexpected columns or order")
        schema = table_schema(file, columns)
        resources.append(
            {
                "name": file[:-4],
                "path": file,
                "profile": "tabular-data-resource",
                "description": title,
                "format": "csv",
                "mediatype": "text/csv",
                "encoding": "utf-8",
                "dialect": {"delimiter": ",", "lineTerminator": "\n", "header": True},
                "schema": schema,
            }
        )
    return {
        "profile": "tabular-data-package",
        "name": NAME,
        "title": "HIES expenditure codebook",
        "description": (
            "The expenditure items of the questionnaires of the Household Income and Expenditure "
            f"Survey of Iran (HIES), {SPAN}: extracted from the PDF forms, corrected, and matched "
            "across years, with English labels. Join items.csv with the household data on year and "
            "int(expenditure_code) = Commodity_Code."
        ),
        "version": DATA_VERSION,
        "homepage": SITE,
        "sources": [
            {
                "title": "The HIES questionnaires (Statistical Centre of Iran)",
                "path": f"{REPOSITORY}/releases/tag/questionnaires",
            }
        ],
        "licenses": [{"name": "MIT", "path": f"{REPOSITORY}/blob/main/LICENSE", "title": "MIT License"}],
        "contributors": [{"title": "Mohammad Amin Alavian", "role": "author"}],
        "citation": f"Alavian, M. A. HIES expenditure codebook, version {DATA_VERSION}. {REPOSITORY}",
        "repository": REPOSITORY,
        "commit": commit,
        "created": created,
        "conventions": {
            "encoding": "UTF-8 without a BOM",
            "missing": "an empty field is a missing value",
            "lists": "space-separated ids",
            "codes": "codes and ids are strings: expenditure_code keeps its leading zero; raw_code is "
            "the number the raw data stores",
            "versioning": "patch: corrections to the data; minor: a new year, new changes, new columns "
            "or files; major: a column renamed or removed, or its meaning changed",
        },
        "resources": resources,
    }


README = """# HIES expenditure codebook, version {version}

The expenditure items of the questionnaires of Iran's Household Income and
Expenditure Survey, {span}: extracted from the PDF forms, corrected and
matched across years, with English labels.

Start with `items.csv`: one row per year and expenditure code, with its
series and groups. Join it with the household data on `year` and
`int(expenditure_code)` = `Commodity_Code`.

```python
import pandas as pd
items = pd.read_csv("items.csv", dtype={{"expenditure_code": str, "code": str, "sub": str}})
```

| File | One row per |
|---|---|
{files}

`datapackage.json` describes every column, its type and the keys between
the files (a Frictionless data package). UTF-8 without a BOM; an empty field
is missing; lists are space-separated ids.

- Documentation and explorer: {site}
- Source and issues: {repository} (built from commit `{commit}`)
- Licence: MIT
"""


def _git(*args: str) -> str:
    try:
        return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


def write(results: Path, out: Path, commit: str, created: str) -> Path:
    """The package in ``out/<name>-v<version>/`` and its zip; returns the folder."""
    folder = out / f"{NAME}-v{DATA_VERSION}"
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    pkg = package(results, commit, created)
    for r in pkg["resources"]:
        data = (results / r["path"]).read_bytes()
        (folder / r["path"]).write_bytes(data.removeprefix(b"\xef\xbb\xbf"))
    (folder / "datapackage.json").write_text(
        json.dumps(pkg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    files = "\n".join(f"| `{r['path']}` | {r['description']} |" for r in pkg["resources"])
    (folder / "README.md").write_text(
        README.format(
            version=DATA_VERSION,
            span=SPAN,
            files=files,
            site=SITE,
            repository=REPOSITORY,
            commit=commit or "?",
        ),
        encoding="utf-8",
        newline="\n",
    )
    shutil.make_archive(str(folder), "zip", out, folder.name)
    return folder


def check(folder: Path) -> None:
    """Use the offline reader plus the stricter release schema and encoding checks."""
    load(folder, strict=True)


def main(*, results: Path = RESULTS, out: Path = PACKAGE) -> None:
    """The data release: output/5_results/ as a data package -> dist/package/.

    Parameters
    ----------
    results
        The folder with the results CSVs.
    out
        Where the package and its zip go.
    """
    commit = _git("rev-parse", "HEAD")
    if _git("status", "--porcelain", "--", results.as_posix()):
        print(f"warning: {results.as_posix()} has changes that are not committed")
        commit += "-dirty"
    folder = write(results, out, commit, _git("log", "-1", "--format=%cI"))
    check(folder)
    print(
        f"{len(BY_FILE)} files + datapackage.json + README.md -> {folder.as_posix()}/ and {folder.name}.zip"
    )
    print(f"to release: gh release create {TAG} {folder.as_posix()}.zip --title 'Data {DATA_VERSION}'")
