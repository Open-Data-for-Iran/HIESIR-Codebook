"""The curated decisions as the review table lists them, and their approval."""

from __future__ import annotations

import hashlib
from functools import lru_cache
from pathlib import Path

import polars as pl

from hiesir_codebook import DATA_DIR, GROUPS, ITEMS, read_table, write_table
from hiesir_codebook.linking.changes import build_changes, evidence, load_decisions
from hiesir_codebook.linking.compare import YEARS
from hiesir_codebook.linking.series import read_series
from hiesir_codebook.usage import load_occurrence

from .context import KINDS, Context, key_of, span
from .evidence import group_evidence

COLUMNS = [
    "key",
    "decision",
    "type",
    "detail",
    "year",
    "level",
    "verdict",
    "ratio",
    "from_codes",
    "from_years",
    "from_label",
    "to_codes",
    "to_years",
    "to_label",
    "replaces",
    "note",
    "agent",
    "confidence",
    "checked",
]


def _sides(kind: str, root: Path) -> dict[str, tuple[str, str, str, str]]:
    """Each series or group id -> (code, years, label, level: a group's 2-4,
    empty for a series)."""
    if kind == "items":
        rows = read_table(root / ITEMS / "series.csv").to_dicts()
        return {r["series_id"]: (r["expenditure_code"], span(r), r["text"], "") for r in rows}
    rows = read_table(root / GROUPS / "groups.csv").to_dicts()
    return {r["group_id"]: (r["code"], span(r), r["label"], r["level"]) for r in rows}


def _key(r) -> str:
    return f"{' '.join(sorted(c.id for c in r.sources))} -> {' '.join(sorted(c.id for c in r.targets))}"


def _verdicts(root: Path) -> tuple[dict[str, tuple[str, float | None]], dict[str, str]]:
    """The household evidence of every item change the build knows (stated
    or not), by key: (verdict, ratio); and for each stated change that
    replaces suggestions, what they were (``relabeled A -> B; ...``)."""
    series = read_series(root / ITEMS / "series.csv")
    changes, _ = build_changes(series, load_decisions(root / KINDS["items"][0]), YEARS)
    replaces: dict[str, list[str]] = {}
    for r in changes:
        for k in r.replaced_by:
            replaces.setdefault(_key(k), []).append(f"{r.type} {_key(r)}")
    usage = root / DATA_DIR / "code_usage.csv"
    out = {}
    if usage.exists():
        occ = {y: v for y, v in load_occurrence(usage).items() if y in YEARS}
        for r in changes:
            e = evidence(r, occ, series)
            out[_key(r)] = (e.verdict, e.ratio) if e else ("no data", None)
    return out, {k: "; ".join(v) for k, v in replaces.items()}


def _stamp(kind: str, root: Path, rows: list[dict[str, str]]) -> tuple:
    """What the build-derived part of :func:`review_rows` depends on: the
    files the build writes and the decisions, all but ``checked``.  An
    approval changes none of it; a rebuild or an edited decision does."""
    path, folder, _ = KINDS[kind]
    files = [
        root / (ITEMS / "series.csv" if kind == "items" else GROUPS / "groups.csv"),
        root / folder / path.name,
        root / folder / "suggested" / path.name,
        root / DATA_DIR / "code_usage.csv",
        root / ITEMS / "changes.csv",
    ]
    times = tuple(f.stat().st_mtime_ns if f.exists() else 0 for f in files)
    h = hashlib.sha1()
    for r in rows:
        h.update(repr(sorted((k, v) for k, v in r.items() if k != "checked")).encode())
    return (*times, h.hexdigest())


@lru_cache(maxsize=4)
def _built(kind: str, root: Path, stamp: tuple) -> tuple[dict, dict, dict, dict]:
    """(sides, verdicts, replaces, found) of :func:`review_rows`, kept while
    ``stamp`` holds: finding every change and its household evidence takes
    seconds."""
    sides = _sides(kind, root)
    verdicts, replaces = _verdicts(root) if kind == "items" else ({}, {})
    # what each change is: the results first, then the suggestions (unrelated ones)
    found: dict[str, dict[str, str]] = {}
    path, folder, _ = KINDS[kind]
    for name in (path.name, f"suggested/{path.name}"):
        for r in read_table(root / folder / name).iter_rows(named=True):
            found.setdefault(key_of(r, kind), r)
    if kind == "groups":
        # how much of the one header goes on under the other (evidence.group_evidence)
        context = Context(root)
        for k, r in found.items():
            if not r.get("year"):
                continue
            a, b = (x.split() for x in k.split(" -> "))
            if all(g in context.groups for g in a + b):
                y = int(r["year"])
                e = group_evidence(context, a, b, y, context.group_before(a, y))
                verdicts[k] = (e["verdict"], e["ratio"])
    return sides, verdicts, replaces, found


def review_rows(kind: str, root: Path = Path()) -> pl.DataFrame:
    """One row per decision of ``kind`` (``items`` or ``groups``), in the
    order of the curated file: the decision with its type, detail and year as
    the build has them (from the results, or for an unrelated row from the
    suggestions), its evidence (item changes: the household verdict and
    ratio; group header changes: how much of the one header goes on under
    the other, :func:`review.evidence.group_evidence`), the two sides, the note, who decided and ``checked``.

    The part from the build is kept between calls (see :func:`_stamp`), so
    after an approval only the curated file is read again."""
    path, _, (a, b) = KINDS[kind]
    decisions = read_table(root / path).to_dicts()
    sides, verdicts, replaces, found = _built(kind, root.resolve(), _stamp(kind, root, decisions))

    def side(ids: str, i: int) -> str:
        return " | ".join(sides[x][i] if x in sides else x for x in ids.split())

    out = []
    for r in decisions:
        k = key_of(r, kind)
        f = found.get(k, {})
        verdict, ratio = verdicts.get(k, ("", None))
        unrelated = r["type"] == "unrelated"
        out.append(
            {
                "key": k,
                # how it relates to the suggestions, as the build has it
                "decision": "unrelated" if unrelated else f.get("decision", ""),
                # an unrelated row: the change the code suggested
                "type": f.get("type", "") if unrelated else r["type"],
                "detail": f.get("detail", "") if unrelated else r.get("detail", ""),
                "year": f.get("year", ""),
                # a group header change: the level of its headers (both sides share it)
                "level": next((int(sides[x][3]) for x in r[a].split() if x in sides and sides[x][3]), None),
                "verdict": verdict,
                "ratio": ratio,
                "from_codes": side(r[a], 0),
                "from_years": side(r[a], 1),
                "from_label": side(r[a], 2),
                "to_codes": side(r[b], 0),
                "to_years": side(r[b], 1),
                "to_label": side(r[b], 2),
                "replaces": replaces.get(k, ""),
                "note": r["note"],
                "agent": r["agent"],
                "confidence": float(r["confidence"]) if r.get("confidence") else None,
                "checked": r["checked"] == "true",
            }
        )
    numbers = {"checked": pl.Boolean, "ratio": pl.Float64, "confidence": pl.Float64, "level": pl.Int64}
    types = dict.fromkeys(COLUMNS, pl.String) | numbers
    return pl.DataFrame(out, schema=types)


def set_checked(kind: str, keys: list[str], checked: bool, root: Path = Path()) -> int:
    """Set ``checked`` of the decisions ``keys`` (as :func:`key_of` gives
    them) in the curated file of ``kind``; returns how many rows changed.
    Every other cell, and the order of the rows, stays as it was."""
    path = root / KINDS[kind][0]
    rows = read_table(path).to_dicts()
    want, value, n = set(keys), "true" if checked else "false", 0
    unknown = want - {key_of(r, kind) for r in rows}
    if unknown:
        raise ValueError(f"{path.as_posix()}: no decision {sorted(unknown)[:3]}")
    for r in rows:
        if key_of(r, kind) in want and r["checked"] != value:
            r["checked"] = value
            n += 1
    if n:
        write_table(pl.DataFrame(rows), path)
    return n
