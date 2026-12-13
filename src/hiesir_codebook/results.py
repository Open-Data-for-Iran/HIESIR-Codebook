"""The results: one flat folder, one table per thing, for people who use the codebook.

Stages 1 to 4 each keep what the next stage needs; this one gathers what a
user of the codebook wants, without having to know the stages:

- ``items.csv``: every item of every year (year + expenditure code) with its
  series and its group at levels 2, 3 and 4: the crosswalk to join with the
  household data;
- ``series.csv``, ``groups.csv``: one row each, with the Persian label and
  the English one; a series also names the changes that started and ended it;
- ``changes.csv``: the changes between series; ``change_series.csv`` is
  ``from_series`` / ``to_series`` in long form, one row per series on each
  side of a change;
- ``group_changes.csv`` and ``group_header_changes.csv``: the changes between
  groups, in what they hold (found by the code, with a score) and in their
  header (stated in ``curated/``); ``group_header_change_groups.csv`` is
  ``from_group`` / ``to_group`` of the header changes in long form, and
  ``group_header_change_flows.csv`` what went where inside each: its group
  changes, each with how much of the two groups it is;
- ``years.csv``: every year from the first questionnaire PDF to the last,
  and whether the codebook covers it; ``pdfs.csv``: the PDFs, with where to
  download them;
- ``sections.csv`` and ``headers.csv``: the sections and group headers as
  printed each year, each section with its English label and each header
  with its group;
- ``alerts.csv``: what a data user must know before comparing across a
  year, though the questionnaire's text does not show it (the surgeon fees
  of 063147 reported with the hospital bill from 1397): kept by hand in
  ``curated/5_results/alerts.csv``, never a change the text does not state;
  ``alert_series.csv`` names the series each concerns, and ``series.csv``
  lists a series' alerts (``alerts``);
- ``code_corrections.csv`` and ``code_usage.csv``: the wrong codes in the
  raw data and how many households used each code.  ``raw_code`` is the code
  as the raw data stores it, a number without its leading zero.

The English labels are hand-kept: ``curated/2_corrected/labels_en.csv``
(per section wording), ``curated/3_items/labels_en.csv`` (per series) and
``curated/4_groups/labels_en.csv`` (per wording of a group header: section,
code and Persian label).  Every text column is
``label_fa`` or ``label_en``.

Nothing here is decided anew: the stage only joins.  It checks that every
item has one series and a group at each level, and that every section, series
and group has an English label and no label names a series or group that is
gone.

The notes come in both languages, ``note_en`` and ``note_fa``: a year's from
its status, a section's from ``curated/5_results/section_notes.csv`` (a
section that moved, a page that is blank).

Output: ``output/5_results/``.
"""

from __future__ import annotations

import re
from pathlib import Path

import polars as pl

from . import (
    CORRECTED,
    CURATED_CORRECTED,
    CURATED_DATA,
    CURATED_GROUPS,
    CURATED_ITEMS,
    CURATED_RESULTS,
    DATA_DIR,
    GROUPS,
    ITEMS,
    RESULTS,
    read_table,
    write_table,
)
from .classifications import LAST_OLD_SCHEME_YEAR
from .extraction.pdfs import RELEASE_URL
from .linking.compare import YEARS, recall_period
from .storage import columns

# status -> (note_en, note_fa)
YEAR_NOTES = {
    "covered": ("", ""),
    "old_code_scheme": (
        "extracted with the earlier 3+2 digit classification, without a crosswalk to 1383",
        "با طبقه‌بندی قدیمی ۳+۲ رقمی استخراج شده و هنوز به سال ۱۳۸۳ پیوند داده نشده است",
    ),
    "scan_only": (
        "the PDF is a scan, without a text layer to extract",
        "PDF اسکن است و لایه متنی برای استخراج ندارد",
    ),
    "no_pdf": ("no questionnaire PDF in the collection", "PDF پرسشنامه‌ای در مجموعه نیست"),
}


def _with_labels(table: pl.DataFrame, path: Path, *keys: str) -> pl.DataFrame:
    """Validate each distinct wording once, then attach its translation to all occurrences."""
    known = table.select(keys).unique(maintain_order=True)
    labels = read_table(path).select(*keys, pl.col("label_en").str.strip_chars())
    duplicate = labels.filter(pl.struct(keys).is_duplicated())
    if duplicate.height:
        raise ValueError(f"{path.as_posix()}: {'/'.join(duplicate.row(0)[:-1])} has two English labels")
    translated = table.join(labels, on=keys, how="left", maintain_order="left")
    missing = (
        translated.filter(pl.col("label_en").fill_null("") == "").select(keys).unique(maintain_order=True)
    )
    gone = labels.join(known, on=keys, how="anti").select(keys).sort(keys)

    def examples(rows: pl.DataFrame) -> str:
        return " ".join("/".join(row) for row in rows.head(10).rows())

    problems = []
    if missing.height:
        problems.append(f"no English label for {missing.height}: {examples(missing)}")
    if gone.height:
        problems.append(f"labels for {gone.height} that no longer exist: {examples(gone)}")
    if problems:
        raise ValueError(f"{path.as_posix()}: " + "; ".join(problems))
    return translated


def read_labels(path: Path, key: str | tuple[str, ...], ids: list) -> dict:
    """Return validated English labels keyed by a single ID or a tuple of fields."""
    keys = [key] if isinstance(key, str) else list(key)
    rows = [(i,) for i in ids] if isinstance(key, str) else ids
    known = pl.DataFrame(rows, schema=dict.fromkeys(keys, pl.String), orient="row")
    return dict(zip(ids, _with_labels(known, path, *keys)["label_en"], strict=True))


def read_section_notes(path: Path, printed: list[tuple[str, str]]) -> dict[tuple[str, str], tuple[str, str]]:
    """The note of each (year, section) from ``path`` (columns ``years``: one
    year or a range ``1384-1403``, ``section``, ``note_en``, ``note_fa``).
    Every note has both languages and names a section printed that year, once."""
    known = set(printed)
    notes: dict[tuple[str, str], tuple[str, str]] = {}
    problems = []
    for r in read_table(path).iter_rows(named=True):
        first, _, last = r["years"].partition("-")
        en, fa = r["note_en"].strip(), r["note_fa"].strip()
        if not (en and fa):
            which = "one language only" if en or fa else "neither language"
            problems.append(f"{r['years']} section {r['section']}: a note in {which}")
        if not (first.isascii() and first.isdigit() and (not last or (last.isascii() and last.isdigit()))):
            problems.append(
                f"{r['years']!r} section {r['section']}: years is not a year or a range 1384-1403"
            )
            continue
        if last and int(last) < int(first):
            problems.append(f"{r['years']} section {r['section']}: the range ends before it starts")
            continue
        for y in range(int(first), int(last or first) + 1):
            key = (str(y), r["section"])
            if key not in known:
                problems.append(f"{y} has no section {r['section']}")
            elif key in notes:
                problems.append(f"{y} section {r['section']} has two notes")
            notes[key] = (en, fa)
    if problems:
        raise ValueError(f"{path.as_posix()}: " + "; ".join(problems[:10]))
    return notes


def read_alerts(path: Path, series_ids: list[str], years: list[int]) -> list[dict[str, str]]:
    """Return validated alert records, or an empty list when the file is absent."""
    return _alerts(path, series_ids, years).to_dicts()


def _alerts(path: Path, series_ids: list[str], years: list[int]) -> pl.DataFrame:
    """The alerts of ``path``, checked: an id ``A0001``, once; a year of the
    codebook; at least one series, each one that exists; a title and a text
    in both languages; an agent and a confidence.  None without the file."""
    if not path.exists():
        return pl.DataFrame(schema=dict.fromkeys(columns.ALERT_COLUMNS, pl.String))
    known = set(series_ids)
    rows = read_table(path)
    problems, seen = [], set()
    for r in rows.iter_rows(named=True):
        a = r["alert_id"]
        if not re.fullmatch(r"A[0-9]{4}", a) or a in seen:
            problems.append(f"{a!r}: not an id A0001 or used twice")
        seen.add(a)
        if not (r["year"].isdigit() and int(r["year"]) in years):
            problems.append(f"{a}: year {r['year']!r} is not a year of the codebook")
        ids = r["series"].split()
        if not ids:
            problems.append(f"{a}: names no series")
        problems += [f"{a}: no series {x}" for x in ids if x not in known]
        for k in ("title_en", "title_fa", "text_en", "text_fa", "agent", "confidence"):
            if not r[k].strip():
                problems.append(f"{a}: no {k}")
        if r["checked"] not in ("true", "false"):
            problems.append(f"{a}: checked is {r['checked']!r}, not true or false")
    if problems:
        raise ValueError(f"{path.as_posix()}: " + "; ".join(problems[:10]))
    return rows


def _attach_review(changes: pl.DataFrame, path: Path, kind: str) -> pl.DataFrame:
    """Match decisions by both participant sets, ignoring order and repeated IDs."""
    keys = ["_from", "_to"]
    participants = [
        pl.col(f"{side}_{kind}")
        .str.extract_all(r"\S+")
        .list.unique()
        .list.sort()
        .list.join(" ")
        .alias(f"_{side}")
        for side in ("from", "to")
    ]
    decisions = read_table(path).filter(pl.col("type") != "unrelated").with_columns(participants)
    invalid = decisions.filter(
        pl.struct(keys).is_duplicated()
        | ~pl.col("checked").is_in(["true", "false"])
        | (pl.col("agent").str.strip_chars() == "")
    )
    if invalid.height:
        raise ValueError(
            f"{path}: duplicate decision or invalid review fields for {invalid[f'from_{kind}'][0]}"
        )
    reviewed = changes.with_columns(participants).join(
        decisions.select(*keys, "type", "agent", "checked"),
        on=[*keys, "type"],
        how="left",
        maintain_order="left",
    )
    missing = reviewed.filter(pl.col("checked").is_null())
    if missing.height:
        raise ValueError(f"{path}: no matching decision for {missing['change_id'][0]}")
    return reviewed.drop(keys)


def _questionnaire_corrections(path: Path) -> pl.DataFrame:
    """Index manual corrections by their destination, even for duplicate printed codes."""
    recode = pl.col("action").is_in(["recode", "recode_header"])
    section = pl.col("action") == "add_section"
    return read_table(path).select(
        "year",
        "action",
        code=pl.when(recode).then("value").when(section).then("description").otherwise("expenditure_code"),
        original=pl.when(recode)
        .then("expenditure_code")
        .when(section)
        .then(pl.lit(""))
        .otherwise("description"),
        replacement="value",
        reason="reason",
    )


def _active_years(table: pl.DataFrame, years: list[int], *fields: str) -> pl.DataFrame:
    """Expand inclusive spans, excluding gaps and years outside the requested release."""
    return (
        table.select(
            *fields,
            "missing_years",
            year=pl.int_ranges(pl.col("first_year").cast(pl.Int32), pl.col("last_year").cast(pl.Int32) + 1),
        )
        .explode("year")
        .filter(pl.col("year").is_in(years))
        .with_columns(pl.col("year").cast(pl.String))
        .filter(~pl.col("missing_years").str.extract_all(r"\S+").list.contains(pl.col("year")))
        .drop("missing_years")
    )


def _items(
    questions: pl.DataFrame, series: pl.DataFrame, members: pl.DataFrame, years: list[int]
) -> pl.DataFrame:
    key = ["year", "expenditure_code"]
    active = _active_years(series, years, "expenditure_code", "series_id", "label_en")
    items = (
        questions.filter((pl.col("kind") == "item") & (pl.col("expenditure_code") != ""))
        .join(active, on=key, how="left", validate="m:1", maintain_order="left")
        .join(members, on=key, how="left", validate="m:1", maintain_order="left")
        .rename({f"level_{n}": f"group_l{n}" for n in (2, 3, 4)})
    )
    # A blank level is valid. Only an unmatched left join produces a null.
    for column, message in (("series_id", "series"), ("group_l2", "group (members.csv)")):
        missing = items.filter(pl.col(column).is_null())
        if missing.height:
            year, code = missing.select(key).row(0)
            raise ValueError(f"{year} {code}: an item in no {message}")
    if items.height != active.height:
        raise ValueError(f"{items.height} items but the series name {active.height}")
    return items


def _headers(questions: pl.DataFrame, groups: pl.DataFrame, years: list[int]) -> pl.DataFrame:
    key = ["year", "section", "code"]
    printed = (
        _active_years(groups, years, "section", "code", "group_id")
        .group_by(key)
        .agg(pl.col("group_id").first(), count=pl.len())
    )
    headers = questions.filter(kind="header").join(printed, on=key, how="left", maintain_order="left")
    invalid = headers.filter(pl.col("count").fill_null(0) != 1)
    if invalid.height:
        year, section, code, count = invalid.select(*key, "count").row(0)
        raise ValueError(f"{year} header {section} {code}: in {count or 0} groups")
    return headers.drop("count")


def _sections(questions: pl.DataFrame, labels: Path, notes: Path) -> pl.DataFrame:
    sections = _with_labels(questions.filter(kind="section"), labels, "section", "label_fa")
    key = ["year", "section"]
    by_section = read_section_notes(notes, sections.select(key).rows())
    annotations = pl.DataFrame(
        [(*k, *v) for k, v in by_section.items()],
        schema=dict.fromkeys([*key, "note_en", "note_fa"], pl.String),
        orient="row",
    )
    return sections.join(annotations, on=key, how="left", maintain_order="left").with_columns(
        pl.col("note_en", "note_fa").fill_null(""),
        recall_period=pl.Series([recall_period(label) for label in sections["label_fa"]], dtype=pl.String),
    )


def _participants(changes: pl.DataFrame, kind: str) -> pl.DataFrame:
    """Keep each change's from side before its to side, including the original ID order."""
    return (
        changes.select(
            "change_id",
            side=pl.lit(["from", "to"]),
            ids=pl.concat_list(f"from_{kind}", f"to_{kind}"),
        )
        .explode("side", "ids")
        .with_columns(pl.col("ids").str.extract_all(r"\S+"))
        .explode("ids")
        .rename({"ids": f"{kind}_id"})
    )


def _series_events(series: pl.DataFrame, participants: pl.DataFrame, alerts: pl.DataFrame) -> pl.DataFrame:
    # A series present on both sides continues through the change.
    events = (
        participants.filter(pl.col("side").n_unique().over("series_id", "change_id") == 1)
        .group_by("series_id")
        .agg(
            starts=pl.col("change_id").filter(pl.col("side") == "to").str.join(" "),
            ends=pl.col("change_id").filter(pl.col("side") == "from").str.join(" "),
        )
    )
    warnings = alerts.group_by("series_id").agg(alerts=pl.col("alert_id").str.join(" "))
    return (
        series.join(events, on="series_id", how="left", maintain_order="left")
        .join(warnings, on="series_id", how="left", maintain_order="left")
        .with_columns(pl.col("starts", "ends", "alerts").fill_null(""))
    )


def _years(pdfs: pl.DataFrame, items: pl.DataFrame, years: list[int]) -> pl.DataFrame:
    counts = pdfs.group_by("year").agg(pdfs=pl.len(), kind=pl.col("kind").last())
    dates = pl.col("year").cast(pl.Int32)
    calendar = pdfs.select(year=pl.int_range(dates.min(), dates.max() + 1).cast(pl.String))
    covered = pl.col("year").is_in([str(y) for y in years])
    status = (
        pl.when(covered)
        .then(pl.lit("covered"))
        .when(pl.col("kind") == "scan")
        .then(pl.lit("scan_only"))
        .otherwise(pl.lit("no_pdf"))
    )
    old = covered & (pl.col("year") == str(LAST_OLD_SCHEME_YEAR))
    notes = pl.when(old).then(pl.lit("old_code_scheme")).otherwise(status)
    return (
        calendar.join(counts, on="year", how="left", maintain_order="left")
        .join(items.group_by("year").len("items"), on="year", how="left", maintain_order="left")
        .with_columns(
            status=status,
            pdfs=pl.col("pdfs").fill_null(0).cast(pl.String),
            items=pl.when(covered).then(pl.col("items").fill_null(0).cast(pl.String)).otherwise(pl.lit("")),
            note_en=notes.replace_strict({k: v[0] for k, v in YEAR_NOTES.items()}),
            note_fa=notes.replace_strict({k: v[1] for k, v in YEAR_NOTES.items()}),
        )
    )


def build(
    corrected: Path = CORRECTED,
    items: Path = ITEMS,
    groups: Path = GROUPS,
    section_labels: Path = CURATED_CORRECTED / "labels_en.csv",
    series_labels: Path = CURATED_ITEMS / "labels_en.csv",
    group_labels: Path = CURATED_GROUPS / "labels_en.csv",
    section_notes: Path = CURATED_RESULTS / "section_notes.csv",
    data: Path = DATA_DIR,
    code_corrections: Path = CURATED_DATA / "code_corrections.csv",
    years: list[int] = YEARS,
    alerts: Path = CURATED_RESULTS / "alerts.csv",
    item_decisions: Path = CURATED_ITEMS / "changes.csv",
    header_decisions: Path = CURATED_GROUPS / "header_changes.csv",
    corrections: Path = CURATED_CORRECTED / "corrections.csv",
) -> dict[str, pl.DataFrame]:
    """Build all release tables in their published column and row order."""
    series = _with_labels(
        read_table(items / "series.csv").rename({"text": "label_fa"}), series_labels, "series_id"
    )
    group_table = _with_labels(
        read_table(groups / "groups.csv").rename({"label": "label_fa"}),
        group_labels,
        "section",
        "code",
        "label_fa",
    )
    questions = pl.concat(
        [read_table(corrected / f"questionnaire_{y}.csv").with_columns(year=pl.lit(str(y))) for y in years]
    ).rename({"description": "label_fa"})
    item_table = _items(questions, series, read_table(groups / "members.csv"), years)
    changes = _attach_review(
        read_table(items / "changes.csv").rename({"from_text": "from_label_fa", "to_text": "to_label_fa"}),
        item_decisions,
        "series",
    )
    group_names = {"from_label": "from_label_fa", "to_label": "to_label_fa"}
    header_changes = _attach_review(
        read_table(groups / "header_changes.csv").rename(group_names),
        header_decisions,
        "group",
    )
    participants = _participants(changes, "series")
    alert_table = _alerts(alerts, series["series_id"].to_list(), years)
    alert_series = alert_table.select("alert_id", series_id=pl.col("series").str.extract_all(r"\S+")).explode(
        "series_id"
    )
    pdfs = read_table(data / "pdfs.csv")
    tables = {
        "years.csv": _years(pdfs, item_table, years),
        "pdfs.csv": pdfs.sort(pl.col("year").cast(pl.Int32), "area").with_columns(
            url=pl.lit(f"{RELEASE_URL}/") + pl.col("name")
        ),
        "sections.csv": _sections(questions, section_labels, section_notes),
        "headers.csv": _headers(questions, group_table, years),
        "items.csv": item_table,
        "series.csv": _series_events(series, participants, alert_series),
        "groups.csv": group_table,
        "changes.csv": changes,
        "change_series.csv": participants,
        "group_changes.csv": read_table(groups / "changes.csv").rename(group_names),
        "group_header_changes.csv": header_changes,
        "group_header_change_groups.csv": _participants(header_changes, "group"),
        "group_header_change_flows.csv": read_table(groups / "header_change_flows.csv"),
        "alerts.csv": alert_table,
        "alert_series.csv": alert_series,
        "code_corrections.csv": read_table(code_corrections).rename({"data_code": "raw_code"}),
        "code_usage.csv": read_table(data / "code_usage.csv").rename(
            {"expenditure_code": "raw_code", "occurrence": "households"}
        ),
        "questionnaire_corrections.csv": _questionnaire_corrections(corrections),
    }
    return {name: frame.select(columns.BY_FILE[name]) for name, frame in tables.items()}


def main(
    *,
    corrected: Path = CORRECTED,
    items: Path = ITEMS,
    groups: Path = GROUPS,
    curated_corrected: Path = CURATED_CORRECTED,
    curated_items: Path = CURATED_ITEMS,
    curated_groups: Path = CURATED_GROUPS,
    curated_results: Path = CURATED_RESULTS,
    curated_data: Path = CURATED_DATA,
    data: Path = DATA_DIR,
    out: Path = RESULTS,
) -> None:
    """The results, stages 2 to 4 + the English labels + data/ -> output/5_results/.

    Parameters
    ----------
    corrected
        The yearly CSVs.
    items
        The folder with series.csv and changes.csv.
    groups
        The folder with groups.csv, members.csv and changes.csv.
    curated_corrected
        The folder with labels_en.csv for the sections.
    curated_items
        The folder with labels_en.csv for the series.
    curated_groups
        The folder with labels_en.csv for the groups.
    curated_results
        The folder with section_notes.csv and alerts.csv.
    curated_data
        The folder with code_corrections.csv.
    data
        The folder with pdfs.csv and code_usage.csv.
    out
        Where the tables go.
    """
    tables = build(
        corrected,
        items,
        groups,
        curated_corrected / "labels_en.csv",
        curated_items / "labels_en.csv",
        curated_groups / "labels_en.csv",
        curated_results / "section_notes.csv",
        data,
        curated_data / "code_corrections.csv",
        alerts=curated_results / "alerts.csv",
        item_decisions=curated_items / "changes.csv",
        header_decisions=curated_groups / "header_changes.csv",
        corrections=curated_corrected / "corrections.csv",
    )
    for name, frame in tables.items():
        write_table(frame, out / name)
    print(
        ", ".join(f"{len(rows)} {name[:-4].replace('_', ' ')}" for name, rows in tables.items())
        + f" -> {out.as_posix()}/"
    )
