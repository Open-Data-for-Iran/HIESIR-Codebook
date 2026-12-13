"""The correction stage: ``output/1_extracted/`` -> ``output/2_corrected/``.

Every questionnaire is read into one polars table (a ``year`` column added),
its misreads put right (:mod:`.misreads`) and the label kept as ``printed``;
step 1 (:mod:`.corrections`: ``curated/2_corrected/corrections.csv``) fixes
its codes, rows and sections, and :func:`trace` then takes each description
through the label steps, adding one column per step.  The first repairs the
print and leaves the label as ``intended``; the others normalize it:

=============== ======================================================== ==========
column          what the step does                                       per year
=============== ======================================================== ==========
``typos``       the print errors (``typos.csv``): wrong letters, words    yes
                cut off, stray marks; the label as intended
``canonical``   a label printed in several ways gets its group's wording no
                (``canonical.csv``)
``house_style`` punctuation spacing and the Academy's spelling rules     no
                (:mod:`.rules`)
``letters``     the ``text`` rows of ``writing.csv``: letters inside     yes
                words
``words``       the automatic word fixes (``words.csv``): learned from   no
                the groups, folded letter forms, variants, hazm's
                rules; applied until the label stops changing
``spelling``    the ``word`` rows of ``writing.csv``: the hand           yes
                decisions on words
=============== ======================================================== ==========

and the ``label`` column last (:mod:`.labels`: ``labels.csv``, the hand
decisions on single rows), the corrected description.  A corrected
questionnaire has the columns of the extracted one, ``description`` the
normalized label, and next to it ``printed``, the label as the PDF prints it,
and ``intended``, the label as the form meant it (``printed`` with the row
corrections and the typos fixed, written as printed).  No two normalized
descriptions in the same classification differ only in how they are written
(:func:`.labels.unsettled_by_scheme`), so the stages after this one compare them as
they are.

(the files are described in :mod:`.fixes`).  A step runs once per distinct
text (and year, for a step whose rows may be bound to some years): 27,000
rows hold about 3,500 distinct labels.  The ``words`` step leaves the
stretches a ``word`` row of ``writing.csv`` matches to that row, so a hand
decision always wins.

The ``autocorrect`` command (:mod:`.words`) writes ``canonical.csv`` and
``words.csv`` from this same table. ``label_changes.csv`` keeps yearly counts
for the intermediate steps that the questionnaire CSVs do not retain.

``--check`` adds the code usage table
(``data/code_usage.csv``): the evidence for each
correction, and the codes reported by households but missing from the
questionnaire, or printed but never reported.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from pathlib import Path
from typing import NamedTuple

import polars as pl

from .. import CORRECTED, CSV_COLUMNS, EXTRACTED, SUPPORTED_YEARS, read_table, write_table
from ..usage import CODE_USAGE
from .corrections import CORRECTIONS, check_occurrence, corrected_questionnaires, load_corrections, verify
from .fixes import CANONICAL, HAND, TYPOS, WORDS, WRITING, Fix, Fixes, read_hand
from .labels import LABELS, LabelFix, apply_labels, read_labels, unsettled_by_scheme
from .misreads import MISREADS, read_misreads
from .rules import house_style
from .wordings import WORDINGS, apply_wordings, read_wordings

# the columns of a corrected questionnaire: the normalized label, then the
# label as printed and as intended
COLUMNS = [x for c in CSV_COLUMNS for x in ((c, "printed", "intended") if c == "description" else (c,))]
#: the label step after which the row decisions of labels.csv apply: the
#: label they leave is the label as intended, and the steps after normalize it
INTENDED = "typos"


class Step(NamedTuple):
    name: str
    run: Callable[[str, int, list[Fix]], str]  # (text, year, hits) -> text
    per_year: bool  # does the year matter (rows bound to some years)?


def steps(fixes: Fixes) -> list[Step]:
    """The label steps, in order, with the fixes each applies."""
    return [
        Step("typos", fixes.typos.apply, True),
        Step("canonical", lambda text, year, hits: fixes.variants.get(text, text), False),
        Step("house_style", lambda text, year, hits: house_style(text), False),
        Step("letters", fixes.letters.apply, True),
        Step("words", lambda text, year, hits: fixes.words.settle(text, year, hits, fixes.spelling), False),
        Step("spelling", fixes.spelling.apply, True),
    ]


STEPS = [s.name for s in steps(Fixes())]


def trace(
    labels: pl.DataFrame, fixes: Fixes, upto: str = STEPS[-1], after: str | None = None
) -> pl.DataFrame:
    """``labels`` (``year``, ``description``) with a column for each label step
    up to ``upto`` (from the step after ``after``, when given): the text as
    that step leaves it, and ``<step>_hits``, the finds of the fixes that
    matched it."""
    df, text = labels, "description"
    first = STEPS.index(after) + 1 if after else 0
    for step in steps(fixes)[first : STEPS.index(upto) + 1]:
        keys = [text, "year"] if step.per_year else [text]
        todo = df.select(keys).unique(maintain_order=True)
        done, hits = [], []
        for row in todo.iter_rows():
            h: list[Fix] = []
            done.append(step.run(row[0], row[1] if step.per_year else 0, h))
            hits.append([fx.find for fx in h])
        todo = todo.with_columns(
            pl.Series(step.name, done, dtype=pl.String),
            pl.Series(f"{step.name}_hits", hits, dtype=pl.List(pl.String)),
        )
        df = df.join(todo, on=keys, how="left", maintain_order="left")
        text = step.name
    return df


# --- the stage ------------------------------------------------------------------


def corrected(
    years: Iterable[int] = SUPPORTED_YEARS,
    extracted: Path = EXTRACTED,
    corrections: Path = CORRECTIONS,
    fixes: Fixes | None = None,
    upto: str = STEPS[-1],
    labels: list[LabelFix] | None = None,
    label_hits: list[int] | None = None,
    misreads: Path = MISREADS,
    wordings: Path = WORDINGS,
    wording_hits: list[int] | None = None,
) -> pl.DataFrame:
    """Every row of every year after step 1, traced through the label steps
    up to ``upto`` (see :func:`trace`): the typos, then ``intended``, the row
    decisions ``labels`` (``labels.csv`` when not given, see
    :func:`.labels.apply_labels`), then the steps that normalize; traced to
    the end, also ``label``, the corrected description: the last step with
    one wording for an item whose labels say the same (``wordings.csv``, see
    :func:`.wordings.apply_wordings`)."""
    rows = corrected_questionnaires(years, extracted, load_corrections(corrections), read_misreads(misreads))
    fixes = fixes or Fixes.load()
    first = trace(rows.select("year", "description"), fixes, INTENDED)
    df = pl.concat([rows.drop("description"), first.drop("year")], how="horizontal")
    df = apply_labels(df, read_labels() if labels is None else labels, INTENDED, label_hits)
    if upto == INTENDED:
        return df
    rest = trace(df.select("year", pl.col("intended").alias("description")), fixes, upto, after=INTENDED)
    df = pl.concat([df, rest.drop("year", "description")], how="horizontal")
    if upto != STEPS[-1]:
        return df
    df = df.with_columns(pl.col(STEPS[-1]).alias("label"))
    return apply_wordings(df, read_wordings(wordings), "label", wording_hits)


def labels(
    years: Iterable[int] = SUPPORTED_YEARS,
    extracted: Path = EXTRACTED,
    corrections: Path = CORRECTIONS,
    misreads: Path = MISREADS,
    typos: Path = TYPOS,
    decisions: Path = LABELS,
) -> pl.DataFrame:
    """``year``, ``key`` (the item: its expenditure code; for a header or a
    section title, its kind, section and code) and ``description`` of every row
    as intended: after step 1, the typos and the row decisions, before the
    steps that normalize."""
    df = corrected(
        years,
        extracted,
        corrections,
        Fixes(typos=read_hand(typos)),
        upto=INTENDED,
        labels=read_labels(decisions),
        misreads=misreads,
    )
    key = (
        pl.when(pl.col("kind") == "item")
        .then(pl.col("expenditure_code"))
        .otherwise(pl.concat_str("kind", "section", "code", separator=" "))
    )
    return df.select("year", key.alias("key"), pl.col("intended").alias("description"))


def _label_changes(df: pl.DataFrame) -> pl.DataFrame:
    """Count changed rows while the intermediate labels are still available."""

    def changed(before: str, after: str) -> pl.Expr:
        return pl.col(before) != pl.col(after)

    return df.group_by("year").agg(
        canonical=changed("intended", "canonical").sum(),
        punctuation=changed("canonical", "house_style").sum(),
        typos=changed("description", "typos").sum(),
        # Both writing steps can change the same label. Count that row once.
        writing=(changed("house_style", "letters") | changed("words", "spelling")).sum(),
        wordings=changed("spelling", "label").sum(),
        autocorrect=changed("letters", "words").sum(),
        decisions=changed("typos", "intended").sum(),
    )


def correct(
    years: Iterable[int] = SUPPORTED_YEARS,
    extracted: Path = EXTRACTED,
    out: Path = CORRECTED,
    corrections: Path = CORRECTIONS,
    spelling: Path | tuple[Path, ...] = HAND,
    words: Path = WORDS,
    canonical: Path = CANONICAL,
    labels: Path = LABELS,
    label_hits: list[int] | None = None,
    misreads: Path = MISREADS,
    wording_hits: list[int] | None = None,
) -> pl.DataFrame:
    """Write ``out/questionnaire_<year>.csv`` for every year; return the traced
    table (see :func:`corrected`)."""
    years = list(years)
    unknown = {c.year for c in load_corrections(corrections)} - set(years)
    if unknown:
        raise ValueError(f"corrections for years not processed: {sorted(unknown)}")
    fixes = Fixes.load(spelling, words, canonical)
    df = corrected(
        years,
        extracted,
        corrections,
        fixes,
        labels=read_labels(labels),
        label_hits=label_hits,
        misreads=misreads,
        wording_hits=wording_hits,
    )
    for (year,), rows in df.group_by("year", maintain_order=True):
        rows = rows.with_columns(pl.col("label").alias("description"))
        columns = [c for c in COLUMNS if c in rows.columns]
        write_table(rows.select(columns), out / f"questionnaire_{year}.csv")
    summary = out / "label_changes.csv"
    counts = _label_changes(df)
    if summary.exists() and set(years) != set(SUPPORTED_YEARS):
        # A partial correction leaves the other years' questionnaires in place.
        previous = read_table(summary).cast(counts.schema).filter(~pl.col("year").is_in(years))
        counts = pl.concat([previous, counts])
    write_table(counts.sort("year"), summary)
    return df


def spelling_hits(df: pl.DataFrame) -> dict[str, int]:
    """How many descriptions each hand fix (typos.csv, writing.csv) matched, from a traced table."""
    columns = ("typos_hits", "letters_hits", "spelling_hits")
    hits = pl.concat([df.select(h=c).explode("h") for c in columns]).drop_nulls()
    counts = hits.group_by("h").len()
    return dict(zip(counts["h"], counts["len"], strict=True))


def main(
    *,
    extracted: Path = EXTRACTED,
    out: Path = CORRECTED,
    corrections: Path = CORRECTIONS,
    typos: Path = TYPOS,
    writing: Path = WRITING,
    labels: Path = LABELS,
    check: bool = False,
    usage: Path = CODE_USAGE,
) -> int:
    """Apply curated/2_corrected/ to output/1_extracted/ -> output/2_corrected/.

    Parameters
    ----------
    extracted
        The questionnaires as read.
    out
        Where the corrected questionnaires go.
    corrections
        The row corrections.
    typos
        The typos: the hand fixes that change what a label reads.
    writing
        The hand fixes of how a word is written (spaces, ZWNJs, one form).
    labels
        The row decisions on labels.
    check
        Also compare with the code usage table; fails when the raw data
        contradicts a correction or a corrected questionnaire.
    usage
        The code usage table.
    """
    label_hits: list[int] = []
    wording_hits: list[int] = []
    df = correct(
        SUPPORTED_YEARS,
        extracted,
        out,
        corrections,
        (typos, writing),
        labels=labels,
        label_hits=label_hits,
        wording_hits=wording_hits,
    )
    misreads = read_misreads()
    print(f"{len(misreads)} misreads put right before the label is kept as printed")
    fixes = load_corrections(corrections)
    by_year = {y: sum(c.year == y for c in fixes) for y in SUPPORTED_YEARS}
    print(
        f"{sum(by_year.values())} row corrections applied: "
        + ", ".join(f"{y}: {n}" for y, n in by_year.items() if n)
    )
    hits = spelling_hits(df)
    rows = read_hand((typos, writing))
    print(f"{len(rows)} label fixes changed {sum(hits.values())} descriptions")
    if check:
        for fx in rows:
            print(f"    {hits.get(fx.find, 0):4}  {fx.find} -> {fx.replace}")
    unused = [fx.find for fx in rows if fx.find not in hits]
    if unused:
        # such a row may still work through the automatic fixes: it decides the
        # wording of a canonical group, or teaches a learned word fix
        print("label fixes that change no description themselves: " + ", ".join(unused))
    decisions = read_labels(labels)
    print(f"{len(decisions)} row decisions on labels changed {sum(label_hits)} descriptions")
    idle = [f"{fx.code} {fx.find}".strip() for fx, n in zip(decisions, label_hits, strict=True) if not n]
    if idle:
        print("row decisions that match no row:\n    " + "\n    ".join(idle))
    wordings = read_wordings()
    print(f"{len(wordings)} items given one wording, {sum(wording_hits)} descriptions changed")
    idle = [w.code for w, n in zip(wordings, wording_hits, strict=True) if not n]
    if idle:
        print("wordings that change no description: " + ", ".join(idle))
    left = unsettled_by_scheme(df)
    if left:
        print(f"{len(left)} groups of descriptions differ only in how they are written ({labels} decides):")
        for group in left:
            print("    " + " | ".join(group))
    if not check:
        return 0
    print("\nEvidence for each correction (households reporting the code):")
    contradicted = verify(fixes, extracted, usage)
    print("\nCorrected questionnaires against the raw data:")
    failed = check_occurrence(SUPPORTED_YEARS, out, usage)
    return 1 if contradicted or failed else 0
