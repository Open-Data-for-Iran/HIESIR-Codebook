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

DATA_VERSION = "0.3.0"
SPAN = f"{SUPPORTED_YEARS[0]}-{SUPPORTED_YEARS[-1]}"  # the years in the codebook: 1383-1403
NAME = "hies-expenditure-codebook"
TAG = f"data-v{DATA_VERSION}"
PACKAGE = Path("dist") / "package"

CODE = r"[0-9]{5,6}"
SERIES = rf"S-{CODE}-[0-9]{{4}}"
GROUP = r"G-[0-9A-Z+]+-[0-9]{4}(-[0-9]+)?"


def _list(one: str) -> str:
    return rf"^{one}( {one})*$"


# column -> (type, what it means, constraints); a file may mean something else
# by a column (OVERRIDES)
FIELDS: dict[str, tuple[str, str, dict]] = {
    "year": ("integer", "Survey year, in the Iranian (Solar Hijri) calendar.", {"required": True}),
    "expenditure_code": (
        "string",
        "The item's code as the questionnaire prints it, with its leading zero (011111). "
        "The raw data's Commodity_Code stores it as a number: join on int(expenditure_code).",
        {"pattern": f"^{CODE}$"},
    ),
    "raw_code": (
        "integer",
        "The code as the raw data's Commodity_Code stores it: a number, without the leading zero.",
        {"required": True},
    ),
    "section": ("integer", "The questionnaire section, 1 to 14.", {"minimum": 1, "maximum": 14}),
    "code": ("string", "The code printed in the code column of the questionnaire.", {}),
    "sub": ("string", "The sub-code printed next to the code (the last two digits of the item's code).", {}),
    "level": ("integer", "Group level: 2 (division), 3 (group) or 4 (class).", {"enum": [2, 3, 4]}),
    "label_fa": ("string", "The label in Persian, as printed (corrected).", {}),
    "label_en": (
        "string",
        "An English label, kept by hand. Worded after COICOP's English titles where they fit; "
        "a term with no proper English name is written in English letters (Charghad). "
        "Not a COICOP classification.",
        {},
    ),
    "series_id": (
        "string",
        "A series: one code with one label, followed across the years while both stay the same; "
        "any other change of the label or the code starts a new one. S-<code>-<first year>.",
        {"pattern": f"^{SERIES}$"},
    ),
    "group_id": (
        "string",
        "A group: one group header while its label and the series under it stay the same; any other "
        "change starts a new one. G-<code>-<first year>.",
        {"pattern": f"^{GROUP}$"},
    ),
    "group_l2": ("string", "The item's group at level 2 that year.", {"pattern": f"^{GROUP}$"}),
    "group_l3": ("string", "The item's group at level 3 that year.", {"pattern": f"^{GROUP}$"}),
    "group_l4": (
        "string",
        "The item's group at level 4 that year; empty where the questionnaire prints no level 4 header.",
        {"pattern": f"^{GROUP}$"},
    ),
    "parent_id": ("string", "The group one level up, in the group's last year.", {"pattern": f"^{GROUP}$"}),
    "page": (
        "integer",
        "The page of the PDF it is printed on; empty with top, bottom, left and right where it is "
        "not printed: a section copied from another year (1383 section 2, page 14 of that PDF "
        "is blank, copied from 1384; see the correction in curated/2_corrected/corrections.csv).",
        {},
    ),
    "top": ("number", "Where it is printed on the page, in PDF points from the top.", {}),
    "bottom": ("number", "Where it is printed on the page, in PDF points from the top.", {}),
    "left": ("number", "Where it is printed on the page, in PDF points from the left.", {}),
    "right": ("number", "Where it is printed on the page, in PDF points from the left.", {}),
    "first_year": ("integer", "The first year it is printed.", {"required": True}),
    "last_year": ("integer", "The last year it is printed.", {"required": True}),
    "missing_years": (
        "string",
        "Years between the first and the last in which it is not printed, space-separated.",
        {"pattern": _list("[0-9]{4}")},
    ),
    "starts": (
        "string",
        "The changes the series starts with, space-separated; empty: none (a new item).",
        {"pattern": _list("C[0-9]{4}")},
    ),
    "ends": (
        "string",
        "The changes the series ends with, space-separated; empty: none (dropped, or still asked).",
        {"pattern": _list("C[0-9]{4}")},
    ),
    "items": ("integer", "Items under the group, at any depth, in its last year.", {}),
    "printed": (
        "string",
        "true: the questionnaire prints the header every year of the group; false: it prints it in none, "
        "the header is made (its code the prefixes of its items, its label the header's above); or the "
        "years it is printed, space-separated, when it is made in the others.",
        {"pattern": "^(true|false|1[34][0-9]{2}( 1[34][0-9]{2})*)$"},
    ),
    "change_id": ("string", "A change between series. C<number>.", {"pattern": "^C[0-9]{4}$"}),
    "type": (
        "string",
        "relabeled (the same code, a new label), recoded (a new code), recall_changed (the same code and "
        "label, asked over another recall period), merged, split or regrouped (between sets of series).",
        {
            "enum": ["relabeled", "recoded", "recall_changed", "merged", "split", "regrouped"],
            "required": True,
        },
    ),
    "detail": (
        "string",
        "How the label changed in a 1 to 1 change: minor, label_broadened, label_narrowed, "
        "label_reworded; empty: not at all.",
        {"enum": ["minor", "label_broadened", "label_narrowed", "label_reworded"]},
    ),
    "recall": (
        "string",
        "The recall periods of the two sides when they differ, e.g. month -> 12_months: household counts "
        "on either side are not comparable (a longer period catches more households), expenditure is; "
        "empty: the same period.",
        {},
    ),
    "from_series": ("string", "The series before the change, space-separated.", {"pattern": _list(SERIES)}),
    "to_series": ("string", "The series after the change, space-separated.", {"pattern": _list(SERIES)}),
    "score": ("number", "How alike the labels are, 0 to 1, for a 1 to 1 change; empty otherwise.", {}),
    "decision": (
        "string",
        "How the change curated/ states relates to the code's suggestions: confirm (as the code found "
        "it), amend (found, with another type or detail) or add (the code did not find it).",
        {"enum": ["confirm", "amend", "add"], "required": True},
    ),
    "confidence": (
        "number",
        "How sure the agent that made the decision (a person or an AI model) is of its judgment, "
        "from 0 to 1: the agent's own estimate, not a probability.",
        {"minimum": 0, "maximum": 1, "required": True},
    ),
    "note": ("string", "Why, in a sentence.", {}),
    "from_label_fa": ("string", "The Persian label(s) before the change.", {}),
    "to_label_fa": ("string", "The Persian label(s) after the change.", {}),
    "side": ("string", "from: before the change; to: after it.", {"enum": ["from", "to"], "required": True}),
    "from_group": ("string", "The group before the change.", {"pattern": f"^{GROUP}$"}),
    "to_group": ("string", "The group after the change.", {"pattern": f"^{GROUP}$"}),
    "from_code": (
        "string",
        "The code of the group header before the change, as printed.",
        {"required": True},
    ),
    "to_code": ("string", "The code of the group header after the change, as printed.", {"required": True}),
    "from_items": ("integer", "Items under the group before, that year.", {}),
    "to_items": ("integer", "Items under the group after, that year.", {}),
    "item_series": ("string", "The item series that moved, space-separated.", {"pattern": _list(SERIES)}),
    "status": (
        "string",
        "covered: in the codebook; old_code_scheme: a text PDF whose 3+2 digit codes are not matched; "
        "scan_only: the PDF is a scan; no_pdf: no questionnaire PDF in the collection.",
        {"enum": ["covered", "old_code_scheme", "scan_only", "no_pdf"], "required": True},
    ),
    "pdfs": ("integer", "Questionnaire PDFs of the year (two where urban and rural were apart).", {}),
    "area": ("string", "urban or rural; empty: one questionnaire for both.", {"enum": ["urban", "rural"]}),
    "name": ("string", "The PDF's file name.", {"required": True}),
    "kind": (
        "string",
        "extracted: in the codebook; text: has a text layer, left out (1382); scan: images only.",
        {"enum": ["extracted", "text", "scan"]},
    ),
    "bytes": ("integer", "The PDF's size.", {}),
    "sha256": ("string", "The PDF's SHA-256.", {"pattern": "^[0-9a-f]{64}$"}),
    "url": ("string", "Where to download the PDF.", {}),
    "recall_period": (
        "string",
        "The period the section asks about: month (the past month) or 12_months (the past 12 months); "
        "empty where the label names none.",
        {"enum": ["month", "12_months"]},
    ),
    "reason": ("string", "Why the code is wrong, and the evidence.", {}),
    "households": ("integer", "Households that reported the code that year.", {}),
    "expenditure_share": ("number", "The code's percent of that year's expenditure; empty: unknown.", {}),
}
OVERRIDES: dict[tuple[str, str], tuple[str, str, dict]] = {
    ("series.csv", "recall_period"): (
        "string",
        "The period the series is asked about: month (the past month) or 12_months (the past 12 months); "
        "a change of period starts a new series.",
        {"enum": ["month", "12_months"]},
    ),
    ("years.csv", "items"): ("integer", "Items in the codebook that year; empty: not covered.", {}),
    ("years.csv", "note_en"): ("string", "What the status means, in English.", {}),
    ("years.csv", "note_fa"): ("string", "What the status means, in Persian.", {}),
    ("sections.csv", "note_en"): (
        "string",
        "What to know about the section that year, in English: a section that moved, a page that is blank.",
        {},
    ),
    ("sections.csv", "note_fa"): ("string", "The same note, in Persian.", {}),
    ("group_changes.csv", "change_id"): (
        "string",
        "A change in what groups hold, found by the code. GC<number>.",
        {"pattern": "^GC[0-9]{4}$"},
    ),
    ("group_changes.csv", "type"): (
        "string",
        "continued (one group goes on as one), split (in several), merged (several in one) or "
        "regrouped (several in several).",
        {"enum": ["continued", "split", "merged", "regrouped"], "required": True},
    ),
    ("group_changes.csv", "score"): (
        "number",
        "How compatible the two groups are, 0 to 1: the expenditure share of the series carried from one "
        "to the other over that of every series of both, each side in its own year; 1: every series "
        "is carried.",
        {"minimum": 0, "maximum": 1, "required": True},
    ),
    ("group_changes.csv", "items"): ("integer", "Item series that went from the one group to the other.", {}),
    ("group_changes.csv", "from_label_fa"): ("string", "The Persian label of the group before.", {}),
    ("group_changes.csv", "to_label_fa"): ("string", "The Persian label of the group after.", {}),
    ("group_header_changes.csv", "change_id"): (
        "string",
        "A change in a group's header, stated in curated/. GH<number>.",
        {"pattern": "^GH[0-9]{4}$"},
    ),
    ("group_header_changes.csv", "type"): (
        "string",
        "One header to one: relabeled (a new label), continued (the same header and label, its code "
        "following its items or its M or A mark), recall_changed (the same digits in another section, "
        "asked over another recall period) or recoded (every item carried, under new codes); several: "
        "split (one ends, several start), merged (several end, one starts) or regrouped (several to "
        "several).",
        {
            "enum": ["relabeled", "continued", "recall_changed", "recoded", "split", "merged", "regrouped"],
            "required": True,
        },
    ),
    ("group_header_changes.csv", "detail"): (
        "string",
        "A relabel: how the label changed (minor, label_broadened, label_narrowed, label_reworded). A "
        "continued header: why its code changed (items_added, items_dropped, items_added_dropped: its "
        "items; suffix_changed: its M or A came or went, as its other part in another section did). "
        "Empty otherwise.",
        {
            "enum": [
                "minor",
                "label_broadened",
                "label_narrowed",
                "label_reworded",
                "items_added",
                "items_dropped",
                "items_added_dropped",
                "suffix_changed",
            ]
        },
    ),
    ("group_header_changes.csv", "from_group"): (
        "string",
        "The group(s) before the change, space-separated.",
        {"pattern": _list(GROUP), "required": True},
    ),
    ("group_header_changes.csv", "to_group"): (
        "string",
        "The group(s) after the change, space-separated.",
        {"pattern": _list(GROUP), "required": True},
    ),
    ("group_header_changes.csv", "from_code"): (
        "string",
        "The code(s) of the group header(s) before the change, as printed, separated by ' | '.",
        {"required": True},
    ),
    ("group_header_changes.csv", "to_code"): (
        "string",
        "The code(s) of the group header(s) after the change, as printed, separated by ' | '.",
        {"required": True},
    ),
    ("group_header_changes.csv", "from_label_fa"): (
        "string",
        "The Persian label(s) of the group(s) before, separated by ' | '.",
        {},
    ),
    ("group_header_changes.csv", "to_label_fa"): (
        "string",
        "The Persian label(s) of the group(s) after, separated by ' | '.",
        {},
    ),
    ("group_header_change_groups.csv", "change_id"): (
        "string",
        "A change in a group's header. GH<number>.",
        {"pattern": "^GH[0-9]{4}$", "required": True},
    ),
    ("group_header_change_flows.csv", "change_id"): (
        "string",
        "The header change the flow is part of. GH<number>.",
        {"pattern": "^GH[0-9]{4}$", "required": True},
    ),
    ("group_header_change_flows.csv", "group_change_id"): (
        "string",
        "The group change (group_changes.csv) that is the flow. GC<number>.",
        {"pattern": "^GC[0-9]{4}$", "required": True},
    ),
    ("group_header_change_flows.csv", "type"): (
        "string",
        "moved (all of the group before, all of the group after), split_off (part of the one before, "
        "all of the one after), merged_in (all of the one before, part of the one after) or part "
        "(part of both).",
        {"enum": ["moved", "split_off", "merged_in", "part"], "required": True},
    ),
    ("group_header_change_flows.csv", "from_share"): (
        "number",
        "The expenditure share of the group before (its last year before the change) that went to the "
        "group after; 1: all of it (at most 0.999 otherwise).",
        {"minimum": 0, "maximum": 1, "required": True},
    ),
    ("group_header_change_flows.csv", "to_share"): (
        "number",
        "The expenditure share of the group after (its first year) that came from the group before; "
        "1: all of it (at most 0.999 otherwise).",
        {"minimum": 0, "maximum": 1, "required": True},
    ),
    ("group_header_change_flows.csv", "exact"): (
        "boolean",
        "true: every item change the flow goes through starts in the one group and ends in the other; "
        "false: one also reaches other groups and does not say which item went where, so the shares "
        "are at most these.",
        {"required": True},
    ),
    ("group_header_change_flows.csv", "outside"): (
        "string",
        "to: the group after is in neither side of the change (the flow leaves it); from: the group "
        "before is (the flow comes into it); empty: both are in the change.",
        {"enum": ["to", "from"]},
    ),
    ("group_header_change_flows.csv", "items"): (
        "integer",
        "Item series that went from the one group to the other.",
        {},
    ),
    ("items.csv", "printed"): (
        "string",
        "The label as the PDF prints it, the misreads of the extraction put right; label_fa is it "
        "corrected and normalized.",
        {},
    ),
    ("items.csv", "intended"): (
        "string",
        "The label as the form meant it: printed with the row corrections and typos fixed, still "
        "written as printed (spacing, punctuation and spelling).",
        {},
    ),
    ("series.csv", "alerts"): (
        "string",
        "The alerts (alerts.csv) about the series, space-separated: read them before comparing it "
        "across their year.",
        {"pattern": _list("A[0-9]{4}")},
    ),
    ("bundles.csv", "bundle_id"): (
        "string",
        "A bundle: series whose total is comparable across their years. B<number>.",
        {"pattern": "^B[0-9]{4}$", "required": True},
    ),
    ("bundles.csv", "parent"): (
        "string",
        "The bundle one level up, made by a later merge, split or regroup; empty: as far as the "
        "changes reach.",
        {"pattern": "^B[0-9]{4}$"},
    ),
    ("bundles.csv", "level"): (
        "integer",
        "1: series carried on one to one (a label, code or recall period changed), one code a year; "
        "higher: the bundles on the two sides of a merge, split or regroup, comparable as a total.",
        {"minimum": 1, "required": True},
    ),
    ("bundles.csv", "width"): (
        "integer",
        "The most series it holds in one year: 1, follow one code; more, add the codes up.",
        {"minimum": 1, "required": True},
    ),
    ("bundles.csv", "first_year"): (
        "integer",
        "The first year one of its series is printed.",
        {"required": True},
    ),
    ("bundles.csv", "last_year"): (
        "integer",
        "The last year one of its series is printed.",
        {"required": True},
    ),
    ("bundles.csv", "year"): (
        "integer",
        "The year of the merges, splits or regroups that made it; empty for level 1.",
        {},
    ),
    ("bundles.csv", "changes"): (
        "string",
        "Level 1: the one to one changes inside it; higher: the changes that made it. Space-separated.",
        {"pattern": _list("C[0-9]{4}")},
    ),
    ("bundles.csv", "series"): ("integer", "Series in it, those of the bundles inside it included.", {}),
    ("bundle_series.csv", "bundle_id"): (
        "string",
        "A bundle. B<number>.",
        {"pattern": "^B[0-9]{4}$", "required": True},
    ),
    ("bundle_years.csv", "bundle_id"): (
        "string",
        "A bundle. B<number>.",
        {"pattern": "^B[0-9]{4}$", "required": True},
    ),
    ("bundle_years.csv", "series"): (
        "string",
        "Its series printed that year, space-separated.",
        {"pattern": _list(SERIES), "required": True},
    ),
    ("bundle_years.csv", "codes"): (
        "string",
        "Their codes, in the same order: add these up for the bundle's total that year.",
        {"required": True},
    ),
    ("alerts.csv", "alert_id"): (
        "string",
        "An alert. A<number>.",
        {"pattern": "^A[0-9]{4}$", "required": True},
    ),
    ("alerts.csv", "year"): (
        "integer",
        "The year the alert is about: compare the series across it with care.",
        {"required": True},
    ),
    ("alerts.csv", "series"): (
        "string",
        "The series it concerns, space-separated.",
        {"pattern": _list(SERIES), "required": True},
    ),
    ("alerts.csv", "title_en"): ("string", "The alert in a line, in English.", {"required": True}),
    ("alerts.csv", "title_fa"): ("string", "The alert in a line, in Persian.", {"required": True}),
    ("alerts.csv", "text_en"): (
        "string",
        "What happened, the evidence and what to do, in English.",
        {"required": True},
    ),
    ("alerts.csv", "text_fa"): (
        "string",
        "What happened, the evidence and what to do, in Persian.",
        {"required": True},
    ),
    ("alerts.csv", "agent"): ("string", "Who wrote it: a person or an AI model.", {"required": True}),
    ("alerts.csv", "checked"): (
        "boolean",
        "true: a person has approved it; false: not yet.",
        {"required": True},
    ),
    ("alert_series.csv", "alert_id"): (
        "string",
        "An alert. A<number>.",
        {"pattern": "^A[0-9]{4}$", "required": True},
    ),
    ("change_series.csv", "change_id"): FIELDS["change_id"],
    ("headers.csv", "code"): (
        "string",
        "The group code as printed: digits, maybe several ('01121, 01122'), maybe with an M or A "
        "suffix (the recall period's part of a group split between both).",
        {"required": True},
    ),
    ("code_corrections.csv", "expenditure_code"): (
        "string",
        "The code the raw code stands for; empty: it stands for no item (drop it).",
        {"pattern": f"^{CODE}$"},
    ),
}

# file -> (what one row is, primary key, foreign keys: (columns, file, columns))
RESOURCES: dict[str, tuple[str, list[str], list[tuple[list[str], str, list[str]]]]] = {
    "years.csv": ("A survey year, and whether the codebook covers it.", ["year"], []),
    "pdfs.csv": ("A questionnaire PDF.", ["name"], [(["year"], "years", ["year"])]),
    "sections.csv": (
        "A section, as printed that year.",
        ["year", "section"],
        [(["year"], "years", ["year"])],
    ),
    "headers.csv": (
        "A group header, as printed that year, with its group across years.",
        ["year", "section", "level", "code"],
        [(["group_id"], "groups", ["group_id"]), (["year"], "years", ["year"])],
    ),
    "items.csv": (
        "An item of a year: the crosswalk from year and code to series and groups.",
        ["year", "expenditure_code"],
        [
            (["series_id"], "series", ["series_id"]),
            (["group_l2"], "groups", ["group_id"]),
            (["group_l3"], "groups", ["group_id"]),
            (["group_l4"], "groups", ["group_id"]),
            (["year"], "years", ["year"]),
        ],
    ),
    "series.csv": ("A series: one code with one label, while both stay the same.", ["series_id"], []),
    "groups.csv": (
        "A group: one group header while its label and the series under it stay the same.",
        ["group_id"],
        [(["parent_id"], "groups", ["group_id"])],
    ),
    "changes.csv": ("A change between series.", ["change_id"], []),
    "change_series.csv": (
        "A series on one side of a change: from_series and to_series of changes.csv in long form.",
        ["change_id", "side", "series_id"],
        [(["change_id"], "changes", ["change_id"]), (["series_id"], "series", ["series_id"])],
    ),
    "group_changes.csv": (
        "A pair of groups that items went on between, with how compatible they are.",
        ["change_id"],
        [(["from_group"], "groups", ["group_id"]), (["to_group"], "groups", ["group_id"])],
    ),
    "group_header_changes.csv": (
        "A change in a group's header: under a new label or code, or split, merged or regrouped.",
        ["change_id"],
        [],
    ),
    "group_header_change_groups.csv": (
        "A group on one side of a header change: from_group and to_group of group_header_changes.csv "
        "in long form.",
        ["change_id", "side", "group_id"],
        [(["change_id"], "group_header_changes", ["change_id"]), (["group_id"], "groups", ["group_id"])],
    ),
    "group_header_change_flows.csv": (
        "What went from one group to another inside a header change: one of its group changes, "
        "with how much of each group it is.",
        ["change_id", "group_change_id"],
        [
            (["change_id"], "group_header_changes", ["change_id"]),
            (["group_change_id"], "group_changes", ["change_id"]),
            (["from_group"], "groups", ["group_id"]),
            (["to_group"], "groups", ["group_id"]),
        ],
    ),
    "alerts.csv": (
        "What a data user must know before comparing series across a year, though the questionnaire's "
        "text does not show it: a shift in reporting the codebook does not record as a change.",
        ["alert_id"],
        [(["year"], "years", ["year"])],
    ),
    "alert_series.csv": (
        "A series an alert concerns: the series of alerts.csv in long form.",
        ["alert_id", "series_id"],
        [(["alert_id"], "alerts", ["alert_id"]), (["series_id"], "series", ["series_id"])],
    ),
    "bundles.csv": (
        "A set of series whose total is comparable across their years, built from the changes: "
        "level 1 follows one code a year, a higher level adds up the bundles a merge, split or "
        "regroup joined.",
        ["bundle_id"],
        [(["parent"], "bundles", ["bundle_id"])],
    ),
    "bundle_series.csv": (
        "A series in a bundle, those of the bundles inside it included.",
        ["bundle_id", "series_id"],
        [(["bundle_id"], "bundles", ["bundle_id"]), (["series_id"], "series", ["series_id"])],
    ),
    "bundle_years.csv": (
        "A bundle in a year: its series printed then and their codes, to add up.",
        ["bundle_id", "year"],
        [(["bundle_id"], "bundles", ["bundle_id"]), (["year"], "years", ["year"])],
    ),
    "code_corrections.csv": (
        "A wrong code in the raw data, and the code it stands for.",
        ["year", "raw_code"],
        [(["year"], "years", ["year"])],
    ),
    "code_usage.csv": (
        "A code of the raw data in a year: how many households reported it, and its share of expenditure.",
        ["year", "raw_code"],
        [(["year"], "years", ["year"])],
    ),
}


def field(file: str, column: str) -> dict:
    kind, description, constraints = OVERRIDES.get((file, column)) or FIELDS[column]
    out = {"name": column, "type": kind, "description": description}
    if constraints:
        out["constraints"] = constraints
    return out


def package(results: Path = RESULTS, commit: str = "", created: str = "") -> dict:
    """The datapackage.json of the CSVs in ``results``."""
    names = sorted(p.name for p in results.glob("*.csv"))
    if set(names) != set(RESOURCES):
        raise ValueError(f"the files are not those the schema knows: {sorted(set(names) ^ set(RESOURCES))}")
    resources = []
    for file, (title, key, foreign) in RESOURCES.items():
        with open(results / file, encoding=csv_io.ENCODING) as f:
            header = f.readline().rstrip("\n").split(",")
        schema: dict = {"fields": [field(file, c) for c in header], "missingValues": [""]}
        if key:
            schema["primaryKey"] = key
        if foreign:
            schema["foreignKeys"] = [
                {"fields": cols, "reference": {"resource": "" if ref == file[:-4] else ref, "fields": to}}
                for cols, ref, to in foreign
            ]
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
