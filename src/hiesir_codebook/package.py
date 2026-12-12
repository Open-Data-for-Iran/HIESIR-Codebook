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
import re
import shutil
import subprocess
from pathlib import Path

from . import RESULTS, SUPPORTED_YEARS, csv_io
from .excel import REPOSITORY, SITE
from .storage.schema import NAME, RESOURCES, table_schema

DATA_VERSION = "0.5.0"
SPAN = f"{SUPPORTED_YEARS[0]}-{SUPPORTED_YEARS[-1]}"  # the years in the codebook: 1383-1403
TAG = f"data-v{DATA_VERSION}"
PACKAGE = Path("dist") / "package"


def package(results: Path = RESULTS, commit: str = "", created: str = "") -> dict:
    """The datapackage.json of the CSVs in ``results``."""
    names = sorted(p.name for p in results.glob("*.csv"))
    if set(names) != set(RESOURCES):
        raise ValueError(f"the files are not those the schema knows: {sorted(set(names) ^ set(RESOURCES))}")
    resources = []
    for file, (title, _, _) in RESOURCES.items():
        schema = table_schema(file, csv_io.columns(results / file))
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


def _value(kind: str, text: str) -> object:
    if kind == "integer":
        return int(text)
    if kind == "number":
        return float(text)
    return text


def check(folder: Path) -> None:
    """Every file of the package against datapackage.json: no BOM, the columns,
    each value's type and constraints, the primary keys and the foreign keys."""
    pkg = json.loads((folder / "datapackage.json").read_text(encoding="utf-8"))
    problems: list[str] = []
    keys: dict[str, dict[tuple[str, ...], set[tuple]]] = {}
    tables: dict[str, list[dict[str, str]]] = {}
    for r in pkg["resources"]:
        raw = (folder / r["path"]).read_bytes()
        if raw.startswith(b"\xef\xbb\xbf"):
            problems.append(f"{r['path']}: has a BOM")
        rows = csv_io.read(folder / r["path"])
        tables[r["name"]] = rows
        fields = r["schema"]["fields"]
        header = raw.split(b"\n", 1)[0].decode("utf-8-sig").split(",")
        if header != [f["name"] for f in fields]:
            problems.append(f"{r['path']}: columns {header} are not the schema's")
        for f in fields:
            c, kind, rules = f["name"], f["type"], f.get("constraints", {})
            pattern = re.compile(rules["pattern"]) if "pattern" in rules else None
            for i, row in enumerate(rows, start=2):
                text = row[c]
                if text == "":
                    if rules.get("required"):
                        problems.append(f"{r['path']}:{i} {c} is empty")
                    continue
                try:
                    v = _value(kind, text)
                except ValueError:
                    problems.append(f"{r['path']}:{i} {c}={text!r} is not {kind}")
                    continue
                if pattern and not pattern.match(text):
                    problems.append(f"{r['path']}:{i} {c}={text!r} does not match {rules['pattern']}")
                if "enum" in rules and v not in rules["enum"]:
                    problems.append(f"{r['path']}:{i} {c}={text!r} is not one of {rules['enum']}")
                if ("minimum" in rules and v < rules["minimum"]) or (
                    "maximum" in rules and v > rules["maximum"]
                ):
                    problems.append(f"{r['path']}:{i} {c}={text!r} out of range")
        pk = r["schema"].get("primaryKey")
        if pk:
            seen = [tuple(row[c] for c in pk) for row in rows]
            if len(seen) != len(set(seen)):
                problems.append(f"{r['path']}: {len(seen) - len(set(seen))} rows repeat the key {pk}")
    for r in pkg["resources"]:
        for fk in r["schema"].get("foreignKeys", []):
            ref = fk["reference"]["resource"] or r["name"]
            to = tuple(fk["reference"]["fields"])
            have = keys.setdefault(ref, {}).setdefault(to, {tuple(x[c] for c in to) for x in tables[ref]})
            for i, row in enumerate(tables[r["name"]], start=2):
                v = tuple(row[c] for c in fk["fields"])
                if all(v) and v not in have:
                    problems.append(f"{r['path']}:{i} {fk['fields']}={v} is not in {ref}")
                    break
    if problems:
        raise ValueError(f"{folder.as_posix()}: {len(problems)} problems:\n" + "\n".join(problems[:30]))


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
        f"{len(RESOURCES)} files + datapackage.json + README.md -> {folder.as_posix()}/ and {folder.name}.zip"
    )
    print(f"to release: gh release create {TAG} {folder.as_posix()}.zip --title 'Data {DATA_VERSION}'")
