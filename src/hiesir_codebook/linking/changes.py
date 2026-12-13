"""Matching, stage 2: the changes between series.

Reads ``output/3_items/series.csv`` (stage 1).  A change is what happened to
an item between two years: it joins a *set* of earlier series to a *set* of
later series, and its shape gives its ``type``:

========== ======== =========================================================
type       shape    meaning
========== ======== =========================================================
relabeled  1 -> 1   the same code with a changed label
recoded    1 -> 1   the item under a new code
merged     n -> 1   several items combined into one
split      1 -> n   one item divided into several
regrouped  n -> m   items reorganised (only from curated decisions so far)
========== ======== =========================================================

For 1 -> 1 changes ``detail`` says how the label changed: ``minor``
(wording only), ``label_broadened``, ``label_narrowed``, ``label_reworded``,
or empty when the label is the same (a recode).

A series is one code with one label, so every change ends the series on its
"from" side and starts those on its "to" side; a series on both sides of a
merge or split goes on through it.

Suggestions and results are kept apart.  ``output/3_items/suggested/changes.csv``
holds every change the code found, as it found it, and nothing else: no
decision, no note and no id; a suggestion is named by its series, as a
curated row is.  ``output/3_items/changes.csv`` holds the results: only the
changes ``curated/3_items/changes.csv`` states, numbered ``C0001``... in
order.  The code decides none on its own: a suggestion that no curated row
settles is reported as undecided (a test fails on it).

They are found together, since a merge is found by extending a 1 -> 1
change.  A series has at most one 1 -> 1 change each way, and a series that
goes into a merge, split or regrouping has no 1 -> 1 change onward from it.

A change breaks every series it names: the series before it end before its
year and the series after it start in it, and none is on both sides.  An item
that takes in what another drops, with its label unchanged, is cut by a
break (``curated/3_items/breaks.csv``, :mod:`.series`) and the change names
the series after the break.  The code may still suggest a change with a
series on both sides (a merge into an item that goes on); it is settled as
``unrelated`` or by a break and a stated change.  ``conflicts`` reports any
breach.

How changes are found, year by year
-----------------------------------
1. consecutive series of the same code whose labels are related: ``relabeled``;
2. a series that ends and a series that starts the next year, in the same
   section and with similar labels, or in another section with the same
   label, is ``recoded`` (best matches first);
3. an item for all providers that is now asked as a public / private pair
   (دولتی / خصوصی, G / NG) is ``split`` into the pair;
4. a series that ends while its label is contained in a series that goes on
   from another one is ``merged`` into it; so are the items of a code group
   that vanish when its "سایر X" (other X) item becomes "X" (1390: 21-inch TVs +
   other TVs -> all TVs);
5. a series that starts with a label that was part of a series of the year
   before is ``split`` from it.

When the new label of a code is unrelated, the code was reused for another
item: that is *no* change.  These pairs are listed in
``reports/code_reuse.csv`` for review.  Series more than ``MAX_GAP``
questionnaires apart are not related.

Decisions
---------
``curated/3_items/changes.csv`` states what happened, one row per change:

============ ================================================================
from_series  the earlier series, ids separated by spaces
to_series    the later series
type         what happened (a type above), or ``unrelated``: the code
             suggested a change between these series, and there is none
detail       for a 1 -> 1 change: how the label changed (may be empty)
note         why
agent        who decided (the person or the AI model and its effort)
confidence   how sure the agent is of its judgment, 0 to 1
checked      true once a person has checked the row; false: an AI model's
             row nobody has checked yet (the build does not read it)
============ ================================================================

Each suggestion is settled one of four ways, and the results say which in
``decision``:

* ``confirm``: a row states it as found (same series, type and detail);
* ``amend``: a row states it with the same series but another type or detail;
* ``add``: a row states a change the code did not find;
* a suggestion no row states is *replaced* when all its series are in one
  change a row states in the same year (the relabels a regrouping
  replaces); a row of type ``unrelated`` dismisses one that nothing
  replaces.  Neither is in the results.

A row whose suggestion is not found (``unrelated``) or that names unknown
series is reported as stale.  The rows follow the series ids
(:func:`decision_order`), so the rows of one item are together.
"""

from __future__ import annotations

import difflib
import itertools
from collections import Counter
from dataclasses import dataclass, field, replace
from functools import cache
from pathlib import Path

from .. import CURATED_ITEMS, ITEMS, REPORTS, read_table, write_rows
from ..classifications import same_scheme
from ..usage import CODE_USAGE, Occurrence, load_occurrence
from ..utils import loose_key, words
from .compare import MAX_GAP, YEARS, compare, contained, definite, is_etc, relate, split_qualifier
from .series import Series, read_series

DECISIONS = CURATED_ITEMS / "changes.csv"
ONE_TO_ONE = ("relabeled", "recoded", "recall_changed")  # one series to one
# the recall periods of the sections, and how many more households a longer
# one catches at most: an item bought every month gains nothing, one bought
# once a year up to twelvefold
RECALL_FACTOR = {("month", "12_months"): 12.0, ("12_months", "month"): 1 / 12}
MANY = ("merged", "split", "regrouped")  # between sets of series
TYPES = ONE_TO_ONE + MANY
UNRELATED = "unrelated"  # a curated row's type: the code suggested a change, there is none
# how the build settled a suggestion (or an added change): kept in the
# results, or not (replaced by a stated change, or dismissed as unrelated)
KEPT = ("confirm", "amend", "add")
DROPPED = ("replaced", UNRELATED)


def check_confidence(value: str, where: str) -> str:
    """A decision's ``confidence``: how sure the agent that decided it is of
    its judgment, a number from 0 to 1 (``0.9``); empty only in a file that
    has no such column."""
    try:
        c = float(value)
    except ValueError:
        raise ValueError(f"{where}: confidence {value!r} is not a number from 0 to 1") from None
    if not 0 <= c <= 1:
        raise ValueError(f"{where}: confidence {value!r} is not between 0 and 1")
    return value


DETAILS = {
    "same": "",
    "minor": "minor",
    "broadened": "label_broadened",
    "narrowed": "label_narrowed",
    "reworded": "label_reworded",
}
RELATED = ("same", "minor", "broadened", "narrowed", "reworded")


def decision_order(rows: list[dict[str, str]], key: tuple[str, ...]) -> list[dict[str, str]]:
    """Curated rows in their order: by the ``key`` columns (the ids they
    state a change between), so the rows of one item are together."""
    return sorted(rows, key=lambda r: tuple(r[k] for k in key))


# --- changes ------------------------------------------------------------------


@dataclass
class Change:
    sources: list[Series]
    targets: list[Series]
    type: str
    detail: str = ""
    score: float | None = None
    decision: str = ""  # how it was settled: confirm, amend, add, replaced, unrelated; "" undecided
    note: str = ""
    confidence: str = ""  # how sure the deciding agent is, 0 to 1
    id: str = ""
    at: int | None = None  # the year of the change, when not the targets' first year
    found: Change | None = None  # as the code found it, before any decision (None: added)
    replaced_by: list[Change] = field(default_factory=list)  # the stated changes that replace it

    @property
    def key(self) -> tuple[frozenset[str], frozenset[str]]:
        return frozenset(c.id for c in self.sources), frozenset(c.id for c in self.targets)

    @property
    def year(self) -> int:
        return self.at if self.at is not None else min(c.years[0] for c in self.targets)

    @property
    def section(self) -> int:
        return self.sources[0].section

    @property
    def recall(self) -> str:
        """The recall periods of the two sides, ``month -> 12_months``, when
        they differ; "" when they do not (or a side prints none)."""
        a = sorted({c.recall for c in self.sources if c.recall})
        b = sorted({c.recall for c in self.targets if c.recall})
        return "" if not a or not b or a == b else f"{'+'.join(a)} -> {'+'.join(b)}"

    @property
    def recall_factor(self) -> float | None:
        """How many times longer the recall period after the change is than
        before (12, or 1/12), when each side has one; None otherwise."""
        a = {c.recall for c in self.sources if c.recall}
        b = {c.recall for c in self.targets if c.recall}
        if len(a) == len(b) == 1:
            return RECALL_FACTOR.get((a.pop(), b.pop()))
        return None

    @property
    def is_one_to_one(self) -> bool:
        """Relabeled or recoded, as opposed to a merge, split or regrouping."""
        return self.type in ONE_TO_ONE

    @property
    def rejected(self) -> bool:
        """Not in the results: replaced by a stated change, or unrelated."""
        return self.decision in DROPPED

    @property
    def final(self) -> bool:
        """In the results: a row of ``curated/`` states it."""
        return self.decision in KEPT

    def reshape(self) -> None:
        """Name the change after its shape once series were added to it."""
        n, m = len(self.sources), len(self.targets)
        if n > 1 or m > 1:
            self.type = "regrouped" if n > 1 and m > 1 else ("merged" if n > 1 else "split")
            self.detail = ""


def _one_to_one(a: Series, b: Series, type_: str, rel) -> Change:
    """A 1 -> 1 change; ``minor`` when the labels carry the same content
    words.  The same code with the same label is a series that ends only
    because the recall period of its section changed: ``recall_changed``."""
    if a.code == b.code and rel.kind == "same":
        return Change([a], [b], "recall_changed", "", rel.score)
    if rel.kind != "same" and definite(a.text, b.text):
        return Change([a], [b], type_, "minor", rel.score)
    return Change([a], [b], type_, DETAILS[rel.kind], rel.score)


def _consecutive(series: list[Series], years: list[int], max_gap: int):
    """(earlier series, next series of the same code, comparison of their labels)."""
    by_code: dict[str, list[Series]] = {}
    for c in series:
        by_code.setdefault(c.code, []).append(c)
    for cs in by_code.values():
        cs.sort(key=lambda c: c.years[0])
        for a, b in itertools.pairwise(cs):
            if not same_scheme(a.years[-1], b.years[0]):
                continue
            if years.index(b.years[0]) - years.index(a.years[-1]) <= max_gap + 1:  # not too far apart
                yield a, b, relate(a.text, b.text)


def code_reuse(
    series: list[Series], years: list[int] = YEARS, max_gap: int = MAX_GAP
) -> list[tuple[Series, Series, float]]:
    """Consecutive series of one code whose labels are unrelated: the code was
    reused for another item, so the series are *not* related."""
    return [
        (a, b, rel.score) for a, b, rel in _consecutive(series, years, max_gap) if rel.kind == "different"
    ]


@dataclass
class _Year:
    """The series that end before and start in one questionnaire year."""

    prev: int  # the questionnaire before this one
    ending: list[Series]  # last asked within MAX_GAP questionnaires, not related yet
    starting: list[Series]  # first asked this year, not related yet
    continuing: list[Series]  # asked, with the same label, the year before and this year
    one_to_one: list[Change] = field(default_factory=list)

    def just_ended(self) -> list[Series]:
        """Merges and splits only involve series last asked the year before."""
        return [c for c in self.ending if c.years[-1] == self.prev]

    @property
    def index(self) -> dict[str, list[Series]]:
        """Continuing series by their content words, to find candidates fast."""
        if not hasattr(self, "_index"):
            self._index: dict[str, list[Series]] = {}
            for c in self.continuing:
                for w in _keywords(c.text):
                    self._index.setdefault(w, []).append(c)
        return self._index

    def continuing_like(self, c: Series) -> list[Series]:
        """Continuing series of ``c``'s section that share a content word with it."""
        found = {x.id: x for w in _keywords(c.text) for x in self.index.get(w, ())}
        found.update({x.id: x for x in self.by_section.get(c.section, ()) if _share_words(c.text, x.text)})
        return [x for x in found.values() if x.id != c.id]

    @property
    def by_section(self) -> dict[int, list[Series]]:
        if not hasattr(self, "_by_section"):
            self._by_section: dict[int, list[Series]] = {}
            for c in self.continuing:
                self._by_section.setdefault(c.section, []).append(c)
        return self._by_section


# generic words that say little about which item a label names
_GENERIC = frozenset(["سایر", "کلیه", "هزینه", "هزینههای", "خرید", "اجرت", "تهیه", "انواع", "شامل", "مربوط"])


@cache
def _keywords(text: str) -> frozenset[str]:
    return frozenset(w for w in words(text) if not is_etc(w) and w not in _GENERIC and len(w) > 1)


@cache
def _share_words(a: str, b: str) -> bool:
    """A cheap test before a full comparison: do the labels share a content
    word, also inside a glued token ("چاقوجیبی" / "چاقو جیبی")?"""
    ka, kb = _keywords(a), _keywords(b)
    if ka & kb:
        return True
    ja, jb = loose_key(a), loose_key(b)
    return any(w in jb for w in ka if len(w) > 3) or any(w in ja for w in kb if len(w) > 3)


def find_changes(series: list[Series], years: list[int] = YEARS, max_gap: int = MAX_GAP) -> list[Change]:
    series = sorted(series, key=lambda c: c.id)  # the result must not depend on the input order
    changes = [
        _one_to_one(a, b, "relabeled", rel)
        for a, b, rel in _consecutive(series, years, max_gap)
        if rel.kind != "different"
    ]
    has_out = {c.id for r in changes for c in r.sources}
    has_in = {c.id for r in changes for c in r.targets}
    for yi in range(1, len(years)):
        year = years[yi]
        window = {y for y in years[max(0, yi - max_gap - 1) : yi] if same_scheme(y, year)}
        if not window:
            continue
        prev = years[yi - 1]
        y = _Year(
            prev,
            [c for c in series if c.years[-1] in window and c.id not in has_out],
            [c for c in series if c.years[0] == year and c.id not in has_in],
            [c for c in series if prev in c.years and year in c.years],
        )
        new = _provider_splits(y) + _recodes(y)
        y.one_to_one = [r for r in changes if r.year == year and len(r.sources) == len(r.targets) == 1]
        y.one_to_one += [r for r in new if len(r.targets) == 1]
        new += _merges(y)
        new += _splits(y)
        for r in new:
            r.at = year
        changes += new
        for r in new + y.one_to_one:
            has_out.update(c.id for c in r.sources)
            has_in.update(c.id for c in r.targets)
    return changes


def _best_first(cands):
    """Greedy assignment: highest score first, each series used once."""
    used: set[str] = set()
    for score, a, b, *rest in sorted(cands, key=lambda c: (-c[0], c[1].id, c[2].id)):
        if a.id in used or b.id in used:
            continue
        used.update((a.id, b.id))
        yield (score, a, b, *rest)


def _provider_splits(y: _Year) -> list[Change]:
    """An item for all providers now asked as a public / private pair."""
    pairs: dict[tuple[int, str], dict[str, Series]] = {}
    for c in y.starting:
        base, provider = split_qualifier(c.text)
        if provider:
            pairs.setdefault((c.section, loose_key(base)), {})[provider] = c
    cands = []
    for (section, _), pair in pairs.items():
        if set(pair) != {"public", "private"}:
            continue
        base = split_qualifier(pair["public"].text)[0]
        for e in y.ending:
            if e.section == section and not split_qualifier(e.text)[1]:
                rel = compare(e.text, base)
                if rel.kind in RELATED and rel.score >= 0.5:
                    cands.append((rel.score, e, pair["public"], pair["private"]))
    out = []
    for score, e, pub, priv in _best_first(cands):
        if priv in y.starting:
            out.append(Change([e], [pub, priv], "split", "", score))
            y.ending.remove(e)
            y.starting.remove(pub)
            y.starting.remove(priv)
    return out


def _recodes(y: _Year) -> list[Change]:
    """A series that ends and one that starts with a similar label, new code."""
    cands = []
    keys = {c.id: loose_key(c.text) for c in y.ending + y.starting}
    for e in y.ending:
        for s in y.starting:
            if e.code == s.code:
                continue
            # another section only with the same label (رفتگر: 056215 in 5 -> 044418 in 4)
            if e.section != s.section and keys[e.id] != keys[s.id]:
                continue
            # cheap upper bound on the similarity before the full comparison
            if difflib.SequenceMatcher(None, keys[e.id], keys[s.id]).quick_ratio() < 0.5:
                continue
            rel = relate(e.text, s.text)
            if rel.kind in ("same", "minor", "broadened", "narrowed") and rel.score >= 0.5:
                cands.append((rel.score, e, s, rel))
    out = []
    for _, e, s, rel in _best_first(cands):
        out.append(_one_to_one(e, s, "recoded", rel))
        y.ending.remove(e)
        y.starting.remove(s)
    return out


def _absorbs(r: Change, t: Series):
    """Does change ``r``'s target absorb the ending series ``t``?  Returns a
    score or None."""
    src, tgt = r.sources[0], r.targets[0]
    # the target may have moved to another section (061214: 6 -> 13 in 1395)
    if t.section not in (src.section, tgt.section) or not _share_words(t.text, tgt.text):
        return None
    rel = contained(t.text, tgt.text)
    if rel is not None:
        return rel.score
    # a collapsed group: "سایر X" -> "X" while related items of the group vanish
    if "سایر" in words(src.text) and "سایر" not in words(tgt.text) and t.code[:-1] == src.code[:-1]:
        rel = relate(t.text, tgt.text)
        if rel.kind != "different" and rel.old_kept >= 0.5:
            return rel.score
    return None


def _merges(y: _Year) -> list[Change]:
    """Ending series whose label lives on in the target of a 1 -> 1 change,
    or in a series that goes on with its label unchanged (which then appears
    on both sides: it continues and took in the ending series)."""
    best: dict[str, tuple[float, Change | Series]] = {}
    for t in y.just_ended():
        for r in y.one_to_one:
            score = _absorbs(r, t)
            if score is not None and (t.id not in best or score > best[t.id][0]):
                best[t.id] = (score, r)
        for c in y.continuing_like(t):
            rel = contained(t.text, c.text) if c.section == t.section else None
            if rel is not None and (t.id not in best or rel.score > best[t.id][0]):
                best[t.id] = (rel.score, c)
    out: dict[str, Change] = {}
    for t in list(y.ending):
        if t.id not in best:
            continue
        score, into = best[t.id]
        if isinstance(into, Series):
            into = out.setdefault(into.id, Change([into], [into], "merged", "", score))
        into.sources.append(t)
        into.reshape()
        y.ending.remove(t)
    return list(out.values())


def _splits(y: _Year) -> list[Change]:
    """Starting series whose label was part of a series of the year before."""
    sources: list[tuple[Series, Change | None]] = [(r.sources[0], r) for r in y.one_to_one]
    sources += [(e, None) for e in y.just_ended()]
    going_on = {c.id for c in y.continuing}
    best: dict[str, tuple[float, Series, Change | None]] = {}
    for s in y.starting:
        for src, r in sources + [(c, None) for c in y.continuing_like(s)]:
            if src.section != s.section or not _share_words(s.text, src.text):
                continue
            rel = contained(s.text, src.text)
            if rel is not None and (s.id not in best or rel.score > best[s.id][0]):
                best[s.id] = (rel.score, src, r)
    out: dict[str, Change] = {}
    for s in list(y.starting):
        if s.id not in best:
            continue
        score, src, r = best[s.id]
        if r is None:  # a split of its own; a source that goes on is also a target
            targets = [src] if src.id in going_on else []
            r = out.setdefault(src.id, Change([src], targets, "split", "", score))
        r.targets.append(s)
        r.reshape()
        y.starting.remove(s)
    return [r for r in out.values() if r.targets]


# --- curated decisions --------------------------------------------------------


@dataclass
class Decision:
    """A row of ``curated/3_items/changes.csv``: a change between these
    series (``type`` one of :data:`TYPES`), or none (:data:`UNRELATED`)."""

    from_series: frozenset[str]
    to_series: frozenset[str]
    type: str
    detail: str
    note: str
    confidence: str = ""

    @property
    def unrelated(self) -> bool:
        return self.type == UNRELATED

    def __str__(self) -> str:
        return f"{' '.join(sorted(self.from_series))} -> {' '.join(sorted(self.to_series))} {self.type}"


def load_decisions(path: Path = DECISIONS) -> list[Decision]:
    """The rows of ``curated/3_items/changes.csv``."""
    if not path.exists():
        return []
    table = read_table(path)
    out = [
        Decision(
            frozenset(r["from_series"].split()),
            frozenset(r["to_series"].split()),
            r["type"],
            r["detail"],
            r["note"],
            r.get("confidence", ""),
        )
        for r in table.iter_rows(named=True)
    ]
    has_confidence = "confidence" in table.columns
    kinds = (*TYPES, UNRELATED)
    for d in out:
        if d.type not in kinds:
            raise ValueError(f"{path}: type {d.type!r} is none of {', '.join(kinds)} ({d})")
        if d.unrelated and d.detail:
            raise ValueError(f"{path}: an unrelated row has no detail ({d})")
        if d.detail and d.detail not in DETAILS.values():
            raise ValueError(f"{path}: unknown detail {d.detail!r} ({d})")
        if not d.from_series or not d.to_series:
            raise ValueError(f"{path}: from_series and to_series are required ({d})")
        if d.type in ONE_TO_ONE and not len(d.from_series) == len(d.to_series) == 1:
            raise ValueError(f"{path}: {d.type} joins one series to one series ({d})")
        if not d.unrelated and d.from_series & d.to_series:
            raise ValueError(
                f"{path}: a change breaks its series, so none is on both sides; "
                f"break {' '.join(sorted(d.from_series & d.to_series))} in curated/3_items/breaks.csv ({d})"
            )
        if d.confidence or has_confidence:
            check_confidence(d.confidence, f"{path} ({d})")
    return out


def conflicts(changes: list[Change]) -> list[str]:
    """Breaches of the rules that keep the changes consistent: a stated
    change breaks its series (those before end before its year, those after
    start in it), a series has at most one 1 -> 1 change each way, and none
    goes on from (or into) a series that a merge, split or regrouping ends (or
    starts)."""
    live = [r for r in changes if not r.rejected]
    onward: dict[str, list[Change]] = {}
    into: dict[str, list[Change]] = {}
    for r in live:
        if r.is_one_to_one:
            onward.setdefault(r.sources[0].id, []).append(r)
            into.setdefault(r.targets[0].id, []).append(r)
    problems = [
        f"{c} has {len(rs)} 1 -> 1 changes onward: {', '.join(r.id for r in rs)}"
        for c, rs in onward.items()
        if len(rs) > 1
    ]
    problems += [
        f"{c} has {len(rs)} 1 -> 1 changes into it: {', '.join(r.id for r in rs)}"
        for c, rs in into.items()
        if len(rs) > 1
    ]
    for r in changes:
        if not r.final:
            continue
        y = r.year
        name = r.id or " ".join(sorted(r.key[0]))
        for c in r.sources:
            if c.years[-1] >= y:
                problems.append(f"{c.id} goes on into {y}, so {name} ({r.type}) does not break it")
        for c in r.targets:
            if c.years[0] != y:
                problems.append(f"{c.id} does not start in {y}, so {name} ({r.type}) does not break it")
    for r in live:
        if r.is_one_to_one:
            continue
        for c in r.sources:
            if c.id in onward:
                problems.append(f"{c.id} ends in {r.id} ({r.type}) but also goes on in {onward[c.id][0].id}")
        for c in r.targets:
            if c.id in into:
                problems.append(
                    f"{c.id} starts in {r.id} ({r.type}) but also goes on from {into[c.id][0].id}"
                )
    return problems


def apply_decisions(
    changes: list[Change], decisions: list[Decision], series: list[Series]
) -> tuple[list[Change], list[Decision]]:
    """Apply the curated rows; return the changes and the stale rows.  Each
    change the code found keeps a copy of itself as found in ``found``; a
    suggestion no row states is replaced when all its series are in one
    stated change of the same year (see the module's docstring)."""
    for r in changes:
        r.found = replace(r)
    by_key = {r.key: r for r in changes}
    by_id = {c.id: c for c in series}
    stale = []
    for d in decisions:
        key = (d.from_series, d.to_series)
        r = by_key.get(key)
        if d.unrelated:
            if r is None:
                stale.append(d)
                continue
            r.decision = UNRELATED
        elif r is None:
            if not (d.from_series | d.to_series) <= by_id.keys():
                stale.append(d)
                continue
            r = Change(
                [by_id[i] for i in sorted(d.from_series)], [by_id[i] for i in sorted(d.to_series)], d.type
            )
            r.detail = d.detail
            changes.append(r)
            by_key[key] = r
            r.decision = "add"
        elif (r.type, r.detail) == (d.type, d.detail):
            r.decision = "confirm"
        else:
            r.type, r.detail, r.decision = d.type, d.detail, "amend"
        r.note, r.confidence = d.note, d.confidence

    def ids(r: Change) -> set[str]:
        return {c.id for c in r.sources} | {c.id for c in r.targets}

    stated = [r for r in changes if r.final]
    for r in changes:
        if r.decision:
            continue
        r.replaced_by = [k for k in stated if k.year == r.year and ids(r) <= ids(k)]
        if r.replaced_by:
            r.decision = "replaced"
    return changes, stale


def build_changes(
    series: list[Series], decisions: list[Decision], years: list[int] = YEARS, max_gap: int = MAX_GAP
) -> tuple[list[Change], list[Decision]]:
    """Every change the code finds, with the curated decisions applied, in
    order; the final ones are numbered."""
    changes, stale = apply_decisions(find_changes(series, years, max_gap), decisions, series)
    for r in changes:
        r.sources.sort(key=lambda c: (c.code, c.years[0]))
        r.targets.sort(key=lambda c: (c.code, c.years[0]))
    changes.sort(key=lambda r: (r.section, r.sources[0].code, r.sources[0].years[0], r.year))
    for i, r in enumerate([r for r in changes if r.final], 1):
        r.id = f"C{i:04d}"
    return changes, stale


def undecided(changes: list[Change]) -> list[Change]:
    """The suggestions no row of ``curated/`` settles: none states them,
    none replaces them and none calls them unrelated."""
    return [r for r in changes if not r.decision]


# --- household evidence -------------------------------------------------------


# the household ratio a scope change allows, relative to the code's group
EXPECTED = {"label_broadened": (0.67, None), "label_narrowed": (None, 1.5)}
STEADY = (0.6, 1.67)
FEW_HOUSEHOLDS = 100


@dataclass
class Evidence:
    year: int  # the year of the change
    before_year: int
    before: int  # households reporting the source codes in before_year
    after: int  # households reporting the target codes in the year of the change
    group: float | None  # the same ratio for the other codes of the group, when there are enough
    ratio: float  # after / before, relative to the group
    verdict: str  # "fits", "does not fit" or "too few"
    expected: tuple[float | None, float | None] | None = None  # the ratio allowed, when it is spelt out
    recall: str = ""  # the recall periods, when the change crosses from one to the other

    def __str__(self) -> str:
        g = f" relative to the group (x{self.group})" if self.group is not None else ""
        x = ""
        if self.expected:
            lo, hi = self.expected
            span = (
                f"x{lo}-{hi}"
                if lo is not None and hi is not None
                else f"x{lo}+"
                if lo is not None
                else f"up to x{hi}"
            )
            x = f" (expected {span}" + (f", recall {self.recall}" if self.recall else "") + ")"
        return (
            f"households {self.before_year}: {self.before} -> {self.year}: {self.after}, "
            f"x{self.ratio}{g}{x}; {self.verdict}"
        )


def evidence(
    r: Change,
    occ: Occurrence,
    series: list[Series] | None = None,
    min_siblings: int = 2,
    min_households: int = 20,
) -> Evidence | None:
    """Households reporting the source codes in the questionnaire year before
    the change against the target codes in the year of the change.  The ratio
    is taken relative to the other codes of the same groups (code without its
    last two digits), so survey-wide swings cancel out; the verdict says
    whether it fits the change's scope.  None when the table lacks
    either year.

    The table counts households, so one reporting two codes that are merged
    counts once afterwards: after a merge the count lies between the largest
    source and the sum of the sources, and before a split the source lies
    between the largest target and the sum of the targets.

    With ``series``, a sibling counts only when one series asks it in both
    years, so a code reused for another item in a redesign (1395 health) does
    not distort the comparison."""
    y = r.year
    before_year = max((v for v in occ if v < y), default=None)
    if y not in occ or before_year is None:
        return None
    src = {int(c.code) for c in r.sources}
    tgt = {int(c.code) for c in r.targets}
    before = sum(occ[before_year].get(c, 0) for c in src)
    after = sum(occ[y].get(c, 0) for c in tgt)
    if not before:
        return None
    groups = {c // 100 for c in src | tgt}
    siblings = [
        c
        for c in occ[y]
        if c // 100 in groups
        and c not in src | tgt
        and occ[y][c] >= min_households
        and occ[before_year].get(c, 0) >= min_households
    ]
    if series is not None:
        stable = {int(ch.code) for ch in series if before_year in ch.years and y in ch.years}
        siblings = [c for c in siblings if c in stable]
    g = 1.0
    if len(siblings) >= min_siblings:
        g = sum(occ[y][c] for c in siblings) / sum(occ[before_year][c] for c in siblings)
    group = round(g, 2) if len(siblings) >= min_siblings else None
    ratio = round(after / before / g, 2)
    lo, hi = EXPECTED.get(r.detail, STEADY)
    expected = None
    if len(src) > 1 or len(tgt) > 1:
        largest_src = max(occ[before_year].get(c, 0) for c in src)
        largest_tgt = max(occ[y].get(c, 0) for c in tgt)
        lo = round(STEADY[0] * largest_src / before, 2)
        hi = round(STEADY[1] * after / largest_tgt, 2) if largest_tgt else STEADY[1]
        expected = (lo, hi)
    # a longer recall period catches more households: from x1 (an item bought
    # every month) up to its factor (bought once a year); a shorter one fewer
    f = r.recall_factor
    if f is not None:
        lo = None if lo is None else round(lo * min(1.0, f), 2)
        hi = None if hi is None else round(hi * max(1.0, f), 2)
        expected = (lo, hi)
    if max(before, after) < FEW_HOUSEHOLDS:
        verdict = "too few"
    else:
        verdict = "fits" if (lo is None or ratio >= lo) and (hi is None or ratio <= hi) else "does not fit"
    return Evidence(y, before_year, before, after, group, ratio, verdict, expected, r.recall if f else "")


# --- output -------------------------------------------------------------------


def write_changes(changes: list[Change], path: Path) -> None:
    """The results: the changes ``curated/`` states, with how they relate to
    the suggestions (``decision``: confirm, amend, add), how sure the agent
    is and the note."""
    header = [
        "change_id",
        "from_series",
        "to_series",
        "type",
        "detail",
        "recall",
        "year",
        "score",
        "decision",
    ]
    records = []
    for r in changes:
        if r.final:
            records.append([r.id, *_sides(r), r.decision, r.confidence, r.note, *_texts(r)])
    write_rows(records, [*header, "confidence", "note", "from_text", "to_text"], path)


def write_suggested(changes: list[Change], folder: Path) -> None:
    """What the code found, as it found it, in ``folder/changes.csv``: no id,
    no decision, no note."""
    header = ["from_series", "to_series", "type", "detail", "recall", "year", "score", "from_text", "to_text"]
    records = []
    for r in changes:
        if r.found is not None:
            records.append([*_sides(r.found, r), *_texts(r)])
    write_rows(records, header, folder / "changes.csv")


def _sides(r: Change, at: Change | None = None) -> list:
    """The series of each side, the type, detail, recall periods and score of
    ``r``, and the year of ``at`` (default ``r``)."""
    return [
        " ".join(c.id for c in r.sources),
        " ".join(c.id for c in r.targets),
        r.type,
        r.detail,
        r.recall,
        (at or r).year,
        "" if r.score is None else str(r.score),
    ]


def _texts(r: Change) -> list[str]:
    return [" | ".join(c.text for c in r.sources), " | ".join(c.text for c in r.targets)]


def write_code_reuse(pairs: list[tuple[Series, Series, float]], path: Path) -> None:
    header = ["expenditure_code", "from_series", "to_series", "score", "from_text", "to_text"]
    records = []
    for a, b, score in sorted(pairs, key=lambda p: (p[0].code, p[0].years[0])):
        records.append([a.code, a.id, b.id, str(score), a.text, b.text])
    write_rows(records, header, path)


def write_evidence(changes: list[Change], series: list[Series], occ: Occurrence, path: Path) -> Counter:
    """One row per change with its household evidence and its decision;
    return the verdicts of the undecided ones."""
    todo: Counter = Counter()
    records = []
    for r in changes:
        e = evidence(r, occ, series)
        if not r.decision:
            todo[e.verdict if e else "no data"] += 1
        records.append(
            [*_sides(r)[:6], r.decision]
            + (
                [
                    e.before_year,
                    e.before,
                    e.after,
                    "" if e.group is None else e.group,
                    str(e.ratio),
                    e.verdict,
                ]
                if e
                else ["", "", "", "", "", "no data"]
            )
            + [" | ".join(c.text for c in r.sources), " | ".join(c.text for c in r.targets)]
        )
    write_rows(
        records,
        [
            "from_series",
            "to_series",
            "type",
            "detail",
            "recall",
            "year",
            "decision",
            "before_year",
            "before",
            "after",
            "group",
            "ratio",
            "verdict",
            "from_text",
            "to_text",
        ],
        path,
    )
    return todo


def main(
    *,
    series: Path = ITEMS / "series.csv",
    out: Path = ITEMS / "changes.csv",
    suggested: Path = ITEMS / "suggested",
    decisions: Path = DECISIONS,
    reuse_report: Path = REPORTS / "code_reuse.csv",
    evidence_report: Path = REPORTS / "change_evidence.csv",
    usage: Path = CODE_USAGE,
    max_gap: int = MAX_GAP,
) -> None:
    """Matching stage 2: series.csv -> output/3_items/changes.csv.

    Parameters
    ----------
    series
        The series of stage 1.
    out
        Where the changes go.
    suggested
        Where the code's suggestions go, before the decisions.
    decisions
        The curated decisions on changes.
    reuse_report
        Codes reused for an unrelated item.
    evidence_report
        Household evidence for every change, with its decision.
    usage
        The code usage table (skipped when missing).
    max_gap
        Questionnaires a change may skip.
    """
    series_list = read_series(series)
    changes, stale = build_changes(series_list, load_decisions(decisions), YEARS, max_gap)
    write_changes(changes, out)
    write_suggested(changes, suggested)
    linked = {(a.id, b.id) for r in changes for a in r.sources for b in r.targets}
    reused = [p for p in code_reuse(series_list, YEARS, max_gap) if (p[0].id, p[1].id) not in linked]
    write_code_reuse(reused, reuse_report)
    for name, rs in (
        ("1 -> 1 changes (relabeled, recoded, recall_changed)", [r for r in changes if r.is_one_to_one]),
        ("merges, splits and regroupings", [r for r in changes if not r.is_one_to_one]),
    ):
        kinds = Counter(r.type for r in rs if r.final)
        how = Counter(r.decision for r in rs if r.decision)
        print(
            f"{name}: {sum(r.found is not None for r in rs)} suggested; in {decisions.as_posix()}: "
            + (", ".join(f"{k} {v}" for k, v in how.most_common()) or "none")
            + f", undecided {sum(not r.decision for r in rs)}; final {sum(r.final for r in rs)} ("
            + ", ".join(f"{k} {v}" for k, v in kinds.most_common())
            + ")"
        )
    print(f"the code's suggestions -> {suggested.as_posix()}/changes.csv")
    print(f"code reused for an unrelated item (no change): {len(reused)} -> {reuse_report.as_posix()}")
    if usage.exists():
        # only the years compared: 1382 is no year before 1383 (other codes)
        occ = {y: v for y, v in load_occurrence(usage).items() if y in YEARS and same_scheme(y, YEARS[-1])}
        todo_ev = write_evidence(changes, series_list, occ, evidence_report)
        print(
            "household evidence for the undecided: "
            + (", ".join(f"{k} {v}" for k, v in todo_ev.most_common()) or "none")
            + f" -> {evidence_report.as_posix()}"
        )
    for r in undecided(changes):
        print(
            f"undecided: {' '.join(c.id for c in r.sources)} -> {' '.join(c.id for c in r.targets)} {r.type}"
        )
    for d in stale:
        print(f"stale decision: {d}")
    for problem in conflicts(changes):
        print(f"changes disagree: {problem}")
