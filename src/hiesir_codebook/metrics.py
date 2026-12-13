"""The figures of the build, in one tracked file: ``output/metrics.json``.

Written at the end of every ``hiesir-codebook build``, so any change to the
curated decisions or the code shows its effect as a diff of this file, and
read by the documentation (``scripts/mkdocs_hooks.py``), which writes
``{{ changes.one_to_one.confirm }}`` for the number of confirmed 1 -> 1
changes, so the pages
never quote an out-of-date figure.

    uv run hiesir-codebook metrics
"""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

import polars as pl

from . import (
    CORRECTED,
    CURATED_CORRECTED,
    CURATED_GROUPS,
    CURATED_ITEMS,
    CURATED_RESULTS,
    EXTRACTED,
    GROUPS,
    ITEMS,
    OUTPUT,
    SUPPORTED_YEARS,
    read_table,
)
from .correction import corrections as step1
from .correction.fixes import Fixes, read_hand
from .correction.labels import LabelFix, read_labels
from .correction.misreads import Misread, read_misreads
from .correction.wordings import read_wordings
from .linking.changes import MANY, ONE_TO_ONE, code_reuse
from .linking.compare import YEARS
from .linking.groups import CONTENT_TYPES, HEADER_TYPES
from .linking.series import read_series

OUT = OUTPUT / "metrics.json"
SERIES_SIDES = ("from_series", "to_series")
DECISIONS = ("confirm", "amend", "add", "replaced", "unrelated")


def _read(path: Path) -> list[dict[str, str]]:
    return read_table(path).to_dicts()


def _span(years: list[int]) -> str:
    """[1383, 1386, 1390] -> "1383–1390"."""
    return f"{min(years)}–{max(years)}" if len(set(years)) > 1 else str(years[0])


def _key(r: dict[str, str], sides: tuple[str, str]) -> tuple[frozenset[str], frozenset[str]]:
    return frozenset(r[sides[0]].split()), frozenset(r[sides[1]].split())


def _decisions(
    folder: Path, decisions: Path, sides: tuple[str, str], kinds: tuple[str, ...], name: str = "changes.csv"
) -> dict[str, int]:
    """For the changes of the types ``kinds``: how many the code suggested
    (``folder/suggested/<name>``, by the type it found), how each was
    settled (``confirm``, ``amend`` as the results say; ``unrelated`` by a
    row of ``decisions``; ``replaced`` when one kept change of the same year
    holds all its ids; ``add``: by the type added), how many are still
    undecided, how many are kept (``folder/<name>``) and how many of each
    type."""
    suggested = [r for r in _read(folder / "suggested" / name) if r["type"] in kinds]
    kept = _read(folder / name)
    final = [r for r in kept if r["type"] in kinds]
    settled = {_key(r, sides): r["decision"] for r in kept}
    settled |= {_key(r, sides): "unrelated" for r in _read(decisions) if r["type"] == "unrelated"}

    def ids(r: dict[str, str]) -> frozenset[str]:
        a, b = _key(r, sides)
        return a | b

    def how_settled(r: dict[str, str]) -> str:
        if (d := settled.get(_key(r, sides))) is not None:
            return d
        mine = ids(r)
        return "replaced" if any(k["year"] == r["year"] and mine <= ids(k) for k in kept) else ""

    how = Counter(how_settled(r) for r in suggested)
    how["add"] = sum(r["decision"] == "add" for r in final)
    out = {"suggested": len(suggested), "kept": len(final)}
    out |= {k: how[k] for k in DECISIONS}
    out["undecided"] = how[""]
    types = Counter(r["type"] for r in final)
    return out | {k: types[k] for k in kinds}


def _flows(rows: list[dict[str, str]]) -> dict[str, int]:
    """The flows of the header changes: how many, by type, and how many
    are not exact."""
    kinds = Counter(r["type"] for r in rows)
    return {
        "total": len(rows),
        **{k: kinds.get(k, 0) for k in ("moved", "split_off", "merged_in", "part")},
        "not_exact": sum(r["exact"] != "true" for r in rows),
    }


def _content(rows: list[dict[str, str]]) -> dict[str, int]:
    """The content changes between groups: how many, of each type, and by
    score (1: every series carried; at least 0.95; at least 0.5; below)."""
    scores = [float(r["score"]) for r in rows]
    types = Counter(r["type"] for r in rows)
    return {
        "total": len(rows),
        **{k: types[k] for k in CONTENT_TYPES},
        "score_1": sum(s == 1 for s in scores),
        "score_95": sum(0.95 <= s < 1 for s in scores),
        "score_50": sum(0.5 <= s < 0.95 for s in scores),
        "score_low": sum(s < 0.5 for s in scores),
    }


def _labels(extracted: Path, corrections: Path, fixes: Fixes, rows: list[LabelFix]) -> dict[str, int]:
    """How many descriptions (items, headers and section titles, all years)
    each label step of the correction changes: the columns of the traced table
    compared one with the next."""
    from .correction.correct import corrected

    df = corrected(SUPPORTED_YEARS, extracted, corrections, fixes, labels=rows)

    def changed(*pairs: tuple[str, str]) -> int:
        return df.select(pl.any_horizontal(pl.col(a) != pl.col(b) for a, b in pairs).sum()).item()

    return {
        "rows": df.height,
        "typos": changed(("description", "typos")),
        "decisions": changed(("typos", "intended")),
        "intended": df.select((pl.col("printed") != pl.col("intended")).sum()).item(),
        "canonical": changed(("intended", "canonical")),
        "punctuation": changed(("canonical", "house_style")),
        "autocorrect": changed(("letters", "words")),
        "writing": changed(("house_style", "letters"), ("words", "spelling")),
        "wordings": changed(("spelling", "label")),
    }


def _misread_labels(extracted: Path, misreads: list[Misread]) -> int:
    """How many labels (one row in one year) the misreads put right."""
    n = 0
    for y in SUPPORTED_YEARS:
        rows = _read(extracted / f"questionnaire_{y}.csv")
        keys = [r["expenditure_code"] if r["kind"] == "item" else r["code"] for r in rows]
        for m in misreads:
            if m.years is None or y in m.years:
                n += sum(k == m.code and m.find in r["description"] for k, r in zip(keys, rows, strict=True))
    return n


def compute(
    extracted: Path = EXTRACTED,
    corrected: Path = CORRECTED,
    curated: Path = CURATED_CORRECTED,
    items: Path = ITEMS,
    groups: Path = GROUPS,
    item_decisions: Path = CURATED_ITEMS / "changes.csv",
    group_decisions: Path = CURATED_GROUPS / "header_changes.csv",
    alerts: Path = CURATED_RESULTS / "alerts.csv",
) -> dict:
    """Every figure, as plain JSON-able data."""
    corrections = curated / "corrections.csv"
    hand = (curated / "typos.csv", curated / "writing.csv")
    auto = corrected / "autocorrect" / "words.csv"
    canonical = corrected / "autocorrect" / "canonical.csv"

    fixes = step1.load_corrections(corrections)
    misreads = read_misreads(curated / "misreads.csv")
    label_fixes = Fixes.load(hand, auto, canonical)
    label_rows = read_labels(curated / "labels.csv")
    changed = _labels(extracted, corrections, label_fixes, label_rows)
    auto_rows = read_table(auto).to_dicts() if auto.exists() else []
    canonical_rows = read_table(canonical).to_dicts() if canonical.exists() else []

    item_years = {}
    for y in SUPPORTED_YEARS:
        rows = _read(corrected / f"questionnaire_{y}.csv")
        item_years[str(y)] = sum(r["kind"] == "item" for r in rows)

    series = read_series(items / "series.csv")
    # as changes.main: a pair already related by any change is no reuse
    rows = _read(items / "changes.csv") + _read(items / "suggested" / "changes.csv")
    linked = {(a, b) for r in rows for a in r["from_series"].split() for b in r["to_series"].split()}
    reused = [p for p in code_reuse(series, YEARS) if (p[0].id, p[1].id) not in linked]

    return {
        "questionnaires": {
            "years": len(SUPPORTED_YEARS),
            "items": sum(item_years.values()),
            "items_by_year": item_years,
        },
        "misreads": {
            "total": len(misreads),
            "labels": _misread_labels(extracted, misreads),
            **dict(sorted(Counter(m.kind for m in misreads).items())),
        },
        "corrections": {
            "total": len(fixes),
            "years": _span([c.year for c in fixes]),
            **dict(sorted(Counter(c.action for c in fixes).items())),
        },
        "labels": {
            "total": changed["rows"],
            "canonical": changed["canonical"],
            "punctuation": changed["punctuation"],
            "typos": changed["typos"],
            "intended": changed["intended"],
            "writing": changed["writing"],
            "wordings": changed["wordings"],
            "autocorrect": changed["autocorrect"],
            "decisions": changed["decisions"],
        },
        "label_decisions": {"total": len(label_rows)},
        "typos": {"total": len(read_hand(hand[0]))},
        "writing": {"total": len(read_hand(hand[1]))},
        "wordings": {"total": len(read_wordings(curated / "wordings.csv"))},
        "canonical": {"total": len(canonical_rows)},
        "autocorrect": {
            "total": len(auto_rows),
            **dict(sorted(Counter(r["kind"] for r in auto_rows).items())),
        },
        "series": {
            "total": len(series),
            "asked_last_year": sum(s.years[-1] == YEARS[-1] for s in series),
        },
        "changes": {
            "one_to_one": _decisions(items, item_decisions, SERIES_SIDES, ONE_TO_ONE),
            "many": _decisions(items, item_decisions, SERIES_SIDES, MANY),
        },
        "code_reuse": len(reused),
        "groups": {
            "total": len(_read(groups / "groups.csv")),
            "made": sum(g["printed"] == "false" for g in _read(groups / "groups.csv")),
            "flows": _flows(_read(groups / "header_change_flows.csv")),
            "changes": _content(_read(groups / "changes.csv")),
            "header_changes": _decisions(
                groups, group_decisions, ("from_group", "to_group"), HEADER_TYPES, "header_changes.csv"
            ),
        },
        "alerts": {"total": len(_read(alerts)) if alerts.exists() else 0},
    }


def to_json(metrics: dict) -> str:
    return json.dumps(metrics, ensure_ascii=False, indent=2) + "\n"


def lookup(metrics: dict, key: str):
    """``lookup(m, "changes.one_to_one.confirm")``: one figure by its dotted name."""
    value = metrics
    for part in key.split("."):
        if not isinstance(value, dict) or part not in value:
            raise KeyError(f"no metric {key!r} in {OUT.as_posix()}")
        value = value[part]
    if isinstance(value, dict):
        raise KeyError(f"{key!r} is a group of metrics, not one: {', '.join(value)}")
    return value


FIGURE = re.compile(r"\{\{\s*([\w.]+)\s*\}\}")
PERSIAN = str.maketrans("0123456789,", "۰۱۲۳۴۵۶۷۸۹٬")


def figure(value, lang: str = "en") -> str:
    """1064 -> "1,064" ("۱٬۰۶۴" in Farsi); text such as "1383–1390" as it is
    (in Persian digits in Farsi)."""
    text = f"{value:,}" if isinstance(value, int) else str(value)
    return text.translate(PERSIAN) if lang == "fa" else text


def fill(text: str, metrics: dict, lang: str = "en", where: str = "") -> str:
    """Every ``{{ name }}`` in a page replaced by its figure; an unknown name
    is an error, so a renamed metric cannot leave a page saying nothing."""

    def one(m: re.Match) -> str:
        try:
            return figure(lookup(metrics, m.group(1)), lang)
        except KeyError as e:
            raise ValueError(f"{where}: {e.args[0]}" if where else e.args[0]) from None

    return FIGURE.sub(one, text)


def build(out: Path = OUT, **kwargs) -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write(to_json(compute(**kwargs)))
    return out


def main(*, out: Path = OUT) -> None:
    """The figures of the build -> output/metrics.json.

    Parameters
    ----------
    out
        Where the figures go.
    """
    print(f"metrics -> {build(out).as_posix()}")
