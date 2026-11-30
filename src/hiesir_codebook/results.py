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
- ``bundles.csv``, ``bundle_series.csv`` and ``bundle_years.csv``: sets of
  series whose total is comparable across their years, nested by the merges,
  splits and regroups that join them, with the codes to add up each year
  (:mod:`.bundles`);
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

from . import bundles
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
    SUPPORTED_YEARS,
    csv_io,
)
from .extraction.pdfs import RELEASE_URL
from .linking.compare import YEARS, recall_period
from .linking.series import read_series

ITEM_COLUMNS = [
    "year",
    "expenditure_code",
    "section",
    "code",
    "sub",
    "label_fa",
    "printed",
    "intended",
    "label_en",
    "series_id",
    "group_l2",
    "group_l3",
    "group_l4",
    "page",
    "top",
    "bottom",
    "left",
    "right",
]
SERIES_COLUMNS = [
    "series_id",
    "section",
    "expenditure_code",
    "first_year",
    "last_year",
    "missing_years",
    "recall_period",
    "starts",
    "ends",
    "alerts",
    "label_fa",
    "label_en",
]
ALERT_COLUMNS = [
    "alert_id",
    "year",
    "series",
    "title_en",
    "title_fa",
    "text_en",
    "text_fa",
    "agent",
    "confidence",
    "checked",
]
ALERT_SERIES_COLUMNS = ["alert_id", "series_id"]
GROUP_COLUMNS = [
    "group_id",
    "section",
    "level",
    "code",
    "parent_id",
    "first_year",
    "last_year",
    "missing_years",
    "items",
    "printed",
    "label_fa",
    "label_en",
]
CHANGE_COLUMNS = [
    "change_id",
    "type",
    "detail",
    "recall",
    "year",
    "from_series",
    "to_series",
    "score",
    "decision",
    "confidence",
    "note",
    "from_label_fa",
    "to_label_fa",
]
CHANGE_SERIES_COLUMNS = ["change_id", "side", "series_id"]
GROUP_HEADER_CHANGE_GROUPS_COLUMNS = ["change_id", "side", "group_id"]
GROUP_HEADER_CHANGE_FLOW_COLUMNS = [
    "change_id",
    "group_change_id",
    "from_group",
    "to_group",
    "year",
    "type",
    "from_share",
    "to_share",
    "exact",
    "outside",
    "items",
    "from_code",
    "to_code",
]
GROUP_CHANGE_COLUMNS = [
    "change_id",
    "from_group",
    "to_group",
    "type",
    "year",
    "score",
    "items",
    "from_items",
    "to_items",
    "from_label_fa",
    "to_label_fa",
    "item_series",
]
GROUP_HEADER_CHANGE_COLUMNS = [
    "change_id",
    "from_group",
    "to_group",
    "type",
    "detail",
    "year",
    "decision",
    "confidence",
    "note",
    "from_code",
    "to_code",
    "from_label_fa",
    "to_label_fa",
]
YEAR_COLUMNS = ["year", "status", "pdfs", "items", "note_en", "note_fa"]
PDF_COLUMNS = ["year", "area", "name", "kind", "bytes", "sha256", "url"]
SECTION_COLUMNS = ["year", "section", "label_fa", "label_en", "recall_period", "page", "note_en", "note_fa"]
HEADER_COLUMNS = [
    "year",
    "section",
    "level",
    "code",
    "group_id",
    "label_fa",
    "page",
    "top",
    "bottom",
    "left",
    "right",
]
CODE_CORRECTION_COLUMNS = ["year", "raw_code", "expenditure_code", "reason"]
CODE_USAGE_COLUMNS = ["year", "raw_code", "households", "expenditure_share"]

OLD_CODE_SCHEME = 1382
# status -> (note_en, note_fa)
YEAR_NOTES = {
    "covered": ("", ""),
    "old_code_scheme": (
        "a text PDF, but its 3+2 digit codes are not matched across years",
        "PDF متنی است، اما کدهای ۳+۲ رقمی آن در میان سال‌ها جفت نشده‌اند",
    ),
    "scan_only": (
        "the PDF is a scan, without a text layer to extract",
        "PDF اسکن است و لایه متنی برای استخراج ندارد",
    ),
    "no_pdf": ("no questionnaire PDF in the collection", "PDF پرسشنامه‌ای در مجموعه نیست"),
}


def read_labels(path: Path, key: str | tuple[str, ...], ids: list) -> dict:
    """The English label of each of ``ids`` from ``path`` (columns ``key``,
    ``label_en``); every id must have one, and no row may name another id.
    With several key columns, an id is the tuple of their values."""

    def id_of(r: dict[str, str]):
        return r[key] if isinstance(key, str) else tuple(r[k] for k in key)

    def show(ids) -> str:
        return " ".join(i if isinstance(i, str) else "/".join(i) for i in ids[:10])

    labels: dict = {}
    for r in csv_io.read(path):
        i = id_of(r)
        if i in labels:
            raise ValueError(f"{path.as_posix()}: {show([i])} has two English labels")
        labels[i] = r["label_en"].strip()
    known = set(ids)
    gone = sorted(k for k in labels if k not in known)
    missing = [i for i in ids if not labels.get(i)]
    problems = []
    if missing:
        problems.append(f"no English label for {len(missing)}: {show(missing)}")
    if gone:
        problems.append(f"labels for {len(gone)} that no longer exist: {show(gone)}")
    if problems:
        raise ValueError(f"{path.as_posix()}: " + "; ".join(problems))
    return labels


def read_section_notes(path: Path, printed: list[tuple[str, str]]) -> dict[tuple[str, str], tuple[str, str]]:
    """The note of each (year, section) from ``path`` (columns ``years``: one
    year or a range ``1384-1403``, ``section``, ``note_en``, ``note_fa``).
    Every note has both languages and names a section printed that year, once."""
    known = set(printed)
    notes: dict[tuple[str, str], tuple[str, str]] = {}
    problems = []
    for r in csv_io.read(path):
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
    """The alerts of ``path``, checked: an id ``A0001``, once; a year of the
    codebook; at least one series, each one that exists; a title and a text
    in both languages; an agent and a confidence.  None without the file."""
    if not path.exists():
        return []
    known = set(series_ids)
    rows = csv_io.read(path)
    problems, seen = [], set()
    for r in rows:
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
) -> dict[str, tuple[list[str], list[dict[str, str]]]]:
    """Every results table, by file name: (columns, rows)."""
    series = read_series(items / "series.csv", years)
    series_rows = csv_io.read(items / "series.csv")
    group_rows = csv_io.read(groups / "groups.csv")
    en_series = read_labels(series_labels, "series_id", [r["series_id"] for r in series_rows])
    wording = {r["group_id"]: (r["section"], r["code"], r["label"]) for r in group_rows}
    en_wording = read_labels(
        group_labels, ("section", "code", "label_fa"), list(dict.fromkeys(wording.values()))
    )
    en_group = {gid: en_wording[w] for gid, w in wording.items()}

    # (year, code) -> series
    series_of: dict[tuple[int, str], str] = {}
    for s in series:
        for y in s.years:
            series_of[y, s.code] = s.id
    member = {(int(r["year"]), r["expenditure_code"]): r for r in csv_io.read(groups / "members.csv")}

    # (section, code) -> [(years printed, group id)]: the group of a printed header
    printed: dict[tuple[str, str], list[tuple[set[int], str]]] = {}
    for g in group_rows:
        missing = {int(y) for y in g["missing_years"].split()}
        span = set(range(int(g["first_year"]), int(g["last_year"]) + 1)) - missing
        printed.setdefault((g["section"], g["code"]), []).append((span, g["group_id"]))

    item_rows, section_rows, header_rows = [], [], []
    for y in years:
        for r in csv_io.read(corrected / f"questionnaire_{y}.csv"):
            if r["kind"] == "section":
                section_rows.append(
                    {
                        "year": str(y),
                        "section": r["section"],
                        "label_fa": r["description"],
                        "label_en": "",
                        "recall_period": recall_period(r["description"]),
                        "page": r["page"],
                        "note_en": "",
                        "note_fa": "",
                    }
                )
                continue
            if r["kind"] == "header":
                found = [gid for span, gid in printed.get((r["section"], r["code"]), ()) if y in span]
                if len(found) != 1:
                    raise ValueError(f"{y} header {r['section']} {r['code']}: in {len(found)} groups")
                header_rows.append(
                    {
                        "year": str(y),
                        "section": r["section"],
                        "level": r["level"],
                        "code": r["code"],
                        "group_id": found[0],
                        "label_fa": r["description"],
                        **{k: r[k] for k in ("page", "top", "bottom", "left", "right")},
                    }
                )
                continue
            if r["kind"] != "item" or not r["expenditure_code"]:
                continue
            key = (y, r["expenditure_code"])
            if key not in series_of:
                raise ValueError(f"{y} {key[1]}: an item in no series")
            if key not in member:
                raise ValueError(f"{y} {key[1]}: an item in no group (members.csv)")
            sid, m = series_of[key], member[key]
            item_rows.append(
                {
                    "year": str(y),
                    "expenditure_code": key[1],
                    "section": r["section"],
                    "code": r["code"],
                    "sub": r["sub"],
                    "label_fa": r["description"],
                    "printed": r["printed"],
                    "intended": r["intended"],
                    "label_en": en_series[sid],
                    "series_id": sid,
                    "group_l2": m["level_2"],
                    "group_l3": m["level_3"],
                    "group_l4": m["level_4"],
                    **{k: r[k] for k in ("page", "top", "bottom", "left", "right")},
                }
            )
    if len(item_rows) != len(series_of):
        raise ValueError(f"{len(item_rows)} items but the series name {len(series_of)}")
    wordings = list(dict.fromkeys((r["section"], r["label_fa"]) for r in section_rows))
    en_section = read_labels(section_labels, ("section", "label_fa"), wordings)
    for r in section_rows:
        r["label_en"] = en_section[r["section"], r["label_fa"]]
    notes = read_section_notes(section_notes, [(r["year"], r["section"]) for r in section_rows])
    for r in section_rows:
        r["note_en"], r["note_fa"] = notes.get((r["year"], r["section"]), ("", ""))

    item_changes = csv_io.read(items / "changes.csv")
    # the changes that started and ended each series (a change breaks every
    # series it names)
    starts: dict[str, list[str]] = {}
    ends: dict[str, list[str]] = {}
    for c in item_changes:
        before, after = c["from_series"].split(), c["to_series"].split()
        for x in after:
            if x not in before:
                starts.setdefault(x, []).append(c["change_id"])
        for x in before:
            if x not in after:
                ends.setdefault(x, []).append(c["change_id"])
    alert_rows = read_alerts(alerts, [r["series_id"] for r in series_rows], years)
    alerts_of: dict[str, list[str]] = {}
    for a in alert_rows:
        for x in a["series"].split():
            alerts_of.setdefault(x, []).append(a["alert_id"])
    out_alerts = [{k: a[k] for k in ALERT_COLUMNS} for a in alert_rows]
    out_alert_series = [
        {"alert_id": a["alert_id"], "series_id": x} for a in alert_rows for x in a["series"].split()
    ]
    out_series = [
        {
            **{k: s[k] for k in SERIES_COLUMNS[:7]},
            "starts": " ".join(starts.get(s["series_id"], [])),
            "ends": " ".join(ends.get(s["series_id"], [])),
            "alerts": " ".join(alerts_of.get(s["series_id"], [])),
            "label_fa": s["text"],
            "label_en": en_series[s["series_id"]],
        }
        for s in series_rows
    ]
    out_groups = [
        {**{k: g[k] for k in GROUP_COLUMNS[:10]}, "label_fa": g["label"], "label_en": en_group[g["group_id"]]}
        for g in group_rows
    ]
    out_changes = [
        {
            **{k: c[k] for k in CHANGE_COLUMNS[:11]},
            "from_label_fa": c["from_text"],
            "to_label_fa": c["to_text"],
        }
        for c in item_changes
    ]
    out_change_series = [
        {"change_id": c["change_id"], "side": side, "series_id": x}
        for c in item_changes
        for side in ("from", "to")
        for x in c[f"{side}_series"].split()
    ]
    out_group_changes = [
        {
            **{k: c[k] for k in GROUP_CHANGE_COLUMNS[:9]},
            "from_label_fa": c["from_label"],
            "to_label_fa": c["to_label"],
            "item_series": c["item_series"],
        }
        for c in csv_io.read(groups / "changes.csv")
    ]
    out_group_header_changes = [
        {
            **{k: c[k] for k in GROUP_HEADER_CHANGE_COLUMNS[:11]},
            "from_label_fa": c["from_label"],
            "to_label_fa": c["to_label"],
        }
        for c in csv_io.read(groups / "header_changes.csv")
    ]
    out_group_header_change_groups = [
        {"change_id": c["change_id"], "side": side, "group_id": g}
        for c in out_group_header_changes
        for side in ("from", "to")
        for g in c[f"{side}_group"].split()
    ]
    out_group_header_change_flows = [
        {k: f[k] for k in GROUP_HEADER_CHANGE_FLOW_COLUMNS}
        for f in csv_io.read(groups / "header_change_flows.csv")
    ]
    items_of: dict[int, int] = {}
    for r in item_rows:
        items_of[int(r["year"])] = items_of.get(int(r["year"]), 0) + 1
    pdf_rows = csv_io.read(data / "pdfs.csv")
    pdfs_of: dict[int, int] = {}
    kinds: dict[int, str] = {}
    for r in pdf_rows:
        pdfs_of[int(r["year"])] = pdfs_of.get(int(r["year"]), 0) + 1
        kinds[int(r["year"])] = r["kind"]
    year_rows = []
    for y in range(min(pdfs_of), max(pdfs_of) + 1):
        if y in SUPPORTED_YEARS:
            status = "covered"
        elif y == OLD_CODE_SCHEME:
            status = "old_code_scheme"
        elif kinds.get(y) == "scan":
            status = "scan_only"
        else:
            status = "no_pdf"
        year_rows.append(
            {
                "year": str(y),
                "status": status,
                "pdfs": str(pdfs_of.get(y, 0)),
                "items": str(items_of.get(y, 0)) if status == "covered" else "",
                "note_en": YEAR_NOTES[status][0],
                "note_fa": YEAR_NOTES[status][1],
            }
        )
    out_pdfs = [
        {**{k: r[k] for k in PDF_COLUMNS[:6]}, "url": f"{RELEASE_URL}/{r['name']}"}
        for r in sorted(pdf_rows, key=lambda r: (int(r["year"]), r["area"]))
    ]
    out_code_corrections = [
        {
            "year": r["year"],
            "raw_code": r["data_code"],
            "expenditure_code": r["expenditure_code"],
            "reason": r["reason"],
        }
        for r in csv_io.read(code_corrections)
    ]
    out_code_usage = [
        {
            "year": r["year"],
            "raw_code": r["expenditure_code"],
            "households": r["occurrence"],
            "expenditure_share": r["expenditure_share"],
        }
        for r in csv_io.read(data / "code_usage.csv")
    ]
    out_bundles, out_bundle_series, out_bundle_years = bundles.build(
        {s.id: s.years for s in series}, {s.id: s.code for s in series}, item_changes
    )
    return {
        "years.csv": (YEAR_COLUMNS, year_rows),
        "pdfs.csv": (PDF_COLUMNS, out_pdfs),
        "sections.csv": (SECTION_COLUMNS, section_rows),
        "headers.csv": (HEADER_COLUMNS, header_rows),
        "items.csv": (ITEM_COLUMNS, item_rows),
        "series.csv": (SERIES_COLUMNS, out_series),
        "groups.csv": (GROUP_COLUMNS, out_groups),
        "changes.csv": (CHANGE_COLUMNS, out_changes),
        "change_series.csv": (CHANGE_SERIES_COLUMNS, out_change_series),
        "group_changes.csv": (GROUP_CHANGE_COLUMNS, out_group_changes),
        "group_header_changes.csv": (GROUP_HEADER_CHANGE_COLUMNS, out_group_header_changes),
        "group_header_change_groups.csv": (
            GROUP_HEADER_CHANGE_GROUPS_COLUMNS,
            out_group_header_change_groups,
        ),
        "group_header_change_flows.csv": (GROUP_HEADER_CHANGE_FLOW_COLUMNS, out_group_header_change_flows),
        "alerts.csv": (ALERT_COLUMNS, out_alerts),
        "alert_series.csv": (ALERT_SERIES_COLUMNS, out_alert_series),
        "bundles.csv": (bundles.COLUMNS, out_bundles),
        "bundle_series.csv": (bundles.SERIES_COLUMNS, out_bundle_series),
        "bundle_years.csv": (bundles.YEAR_COLUMNS, out_bundle_years),
        "code_corrections.csv": (CODE_CORRECTION_COLUMNS, out_code_corrections),
        "code_usage.csv": (CODE_USAGE_COLUMNS, out_code_usage),
    }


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
    )
    for name, (header, rows) in tables.items():
        csv_io.write(out / name, header, rows)
    print(
        ", ".join(f"{len(rows)} {name[:-4].replace('_', ' ')}" for name, (_, rows) in tables.items())
        + f" -> {out.as_posix()}/"
    )
