"""The ``hiesir-codebook`` command: every stage of the build, and the data it needs.

Each command is the ``main`` of its module, loaded only when it runs, so
``hiesir-codebook --help`` stays quick and a command imports only what it uses
(the PDF libraries load with the extraction alone).
Their options come from the function's signature and its docstring.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from cyclopts import App, Group, Parameter

from . import CURATED, DATA_DIR, EXTRACTED, OUTPUT, SUPPORTED_YEARS


def _default(value: object) -> str | None:
    """A default as --help shows it: paths with /, as the documentation writes them."""
    if value is None or value is False:
        return None  # nothing to show: no value, or a flag left off
    return value.as_posix() if isinstance(value, Path) else str(value)


app = App(
    name="hiesir-codebook",
    help="The HIES questionnaires as a codebook: extracted, corrected, matched across years.",
    help_format="restructuredtext",
    version_flags=[],
    # a flag is just --flag (no --no-flag), a list just its values (no --empty-list)
    default_parameter=Parameter(negative=(), show_default=_default),
)

BUILD = Group("Build", sort_key=0)
STAGES = Group("Stages, in the order build runs them", sort_key=1)
WORDS = Group("Automatic fixes (need hazm's data; build reads what they write)", sort_key=2)
RELEASE = Group("Release files (made from output/, not tracked)", sort_key=3)
DATA = Group("Data", sort_key=4)


@app.command(group=BUILD)
def build(*, no_extract: bool = False, data: Path = DATA_DIR) -> None:
    """Regenerate every stage of output/, in order.

    extract (PDFs -> 1_extracted, skipped when the PDFs are not there) -> correct
    (-> 2_corrected) -> chains, changes and series (-> 3_items) -> groups (-> 4_groups)
    -> results (-> 5_results) -> metrics (-> metrics.json).

    Parameters
    ----------
    no_extract
        Keep output/1_extracted/ as it is, do not read the PDFs.
    data
        The folder with pdf/.
    """
    from . import build_all

    build_all(data, extract_pdfs=not no_extract)


@app.command(group=STAGES, sort_key=0)
def extract(years: list[int] | None = None, *, data: Path = DATA_DIR, csv_dir: Path = EXTRACTED) -> None:
    """Extract the PDFs -> output/1_extracted/ (what each left out: reports/).

    Parameters
    ----------
    years
        Survey years (default: all supported).
    data
        The folder with pdf/.
    csv_dir
        Where the CSVs go.
    """
    from .extraction import build as build_year

    for y in years or SUPPORTED_YEARS:
        print(build_year(y, data, csv_dir), flush=True)


# (name, import path, group, the line --help shows: a lazy command is not
# imported to list it, so its docstring cannot give that line)
LAZY = [
    ("correct", "correction.correct:main", STAGES, "Apply curated/2_corrected/ -> output/2_corrected/."),
    ("check-structure", "correction.corrections:main", STAGES, "What must hold in every questionnaire CSV."),
    ("chains", "linking.chains:main", STAGES, "Matching stage 1: chains -> output/3_items/chains.csv."),
    (
        "changes",
        "linking.changes:main",
        STAGES,
        "Matching stage 2: changes between chains -> output/3_items/changes.csv.",
    ),
    ("series", "linking.series:main", STAGES, "Matching stage 3: series and their codes -> output/3_items/."),
    ("groups", "linking.groups:main", STAGES, "Group headers across years -> output/4_groups/."),
    ("results", "results:main", STAGES, "One table per thing, with English labels -> output/5_results/."),
    ("metrics", "metrics:main", STAGES, "The figures of the build -> output/metrics.json."),
    ("autocorrect", "correction.words:main", WORDS, "Write canonical.csv and words.csv with hazm's words."),
    ("excel", "excel:main", RELEASE, "The corrected questionnaires as Excel workbooks -> dist/excel/."),
    ("bundle", "bundle:main", RELEASE, "output/5_results/ as a data package, without BOM -> dist/bundle/."),
    ("pdfs", "extraction.pdfs:cli", DATA, "Download, verify or list the questionnaire PDFs."),
    ("hazm", "hazm_data:cli", DATA, "Download, verify or list hazm's word list and data."),
    ("glyph-db", "extraction.build_glyph_db:main", DATA, "Rebuild the glyph database from good PDFs."),
]
for i, (name, path, group, short) in enumerate(LAZY, start=1):
    app.command(f"hiesir_codebook.{path}", name=name, group=group, help=short, sort_key=i)


def repository(start: Path) -> Path | None:
    """The checkout ``start`` is in: the nearest folder, from it upwards, that
    holds curated/ and output/; None outside one."""
    for folder in (start, *start.parents):
        if (folder / CURATED).is_dir() and (folder / OUTPUT).is_dir():
            return folder
    return None


def main(argv: list[str] | None = None) -> int:
    """Run the command line; returns the exit code of the command.

    data/, curated/ and output/ are read from the repository: started in a
    folder under it, the command moves to its root first (and says so), so a
    path given as an option is relative to the root too."""
    # the reports name Persian words: a Windows console's code page cannot show them
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    here = Path.cwd()
    root = repository(here)
    if root is not None and root != here:
        print(f"in {root.as_posix()}: paths are relative to the repository", file=sys.stderr)
        os.chdir(root)
    result = app(argv, result_action="return_int_as_exit_code_else_zero")
    return result if isinstance(result, int) else 0
