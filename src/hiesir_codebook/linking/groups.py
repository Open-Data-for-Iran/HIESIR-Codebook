"""Matching, groups: the group headers of the questionnaires across years.

A *group* is one printed group header (its section, code and label) over the
years its items stay the same, as a series is one item over the years its
code and label stay the same.  A header is followed through
``output/2_corrected/`` by its section and code as printed (``0111``,
``01121, 01122``, ``0314 M``), skipping at most ``MAX_GAP`` questionnaires:
that is its *line*.  The line is cut into groups wherever its label changes
(beyond how it is written) or the series under it (at any depth) are not the
same as the year before.  Every item of every year sits under one group per
level (2-4).

Two kinds of change join the groups, as nodes and edges:

* **Content changes** (automatic): where an item goes on from one year to
  the next (inside its series, or through a change in
  ``output/3_items/changes.csv``) from one group to another at the same
  level, the two groups are joined.  The shape gives the type:

  =========== ===============================================================
  type        meaning
  =========== ===============================================================
  continued   one group goes on as one group
  split       one group goes on in several
  merged      several groups go on in one
  regrouped   both at once
  =========== ===============================================================

  Each has a ``score``, how compatible the two groups are: the expenditure
  share of the series carried from one to the other, over the share of
  every series of both, each side measured in its own year (from
  ``data/code_usage.csv``).  A series is carried when it is on both sides,
  or goes on through an item change that starts in the one group and ends
  in the other (a relabel, a recode, or a merge, split or regrouping all of
  whose series are in the two groups).  1 means every series is carried
  (at most 0.999 otherwise).  No one decides them.

* **Header changes** (curated, as item changes are): where the header
  itself changed.  The code suggests ``relabeled`` where a line goes on
  under a new label, with how it changed (``detail``: ``label_broadened``,
  ``label_narrowed``, ``label_reworded``, ``minor``).  Where lines end,
  others start the same year and items go from the ones to the others, it
  suggests one change for all the headers so joined, its sides lists of
  groups (as an item merge lists its series), typed by its shape.  One to
  one, a header's code lists the prefixes of its items, so a new code is
  news only as what happened to them: ``relabeled`` under a new label;
  ``recall_changed`` the same digits in another section, over another
  recall period (1254 from section 12 to 13 in 1384); ``recoded`` every item
  carried, under new codes (06111 -> 06111, 06112 in 1395); ``continued``
  the same header, items joined or left and its code follows them
  (``detail``: ``items_added``, ``items_dropped``, ``items_added_dropped``:
  0119 condiments in 1384), or only its M or A came or went as its other
  part in another section did (``suffix_changed``: 112 -> 112 M in 1397).
  Several: ``split`` one to several (``0313`` -> ``0313 M`` and ``0313 A``
  in 1389; the one education header of 1383 -> 101, 102,
  103 and 104 in 1384), ``merged`` several to one (05111, 05112, 05113 ->
  05117 in 1386), ``regrouped`` several to several.
  ``curated/4_groups/header_changes.csv`` states what happened, one row per
  header change (``from_group``, ``to_group``: ids, space-separated, ``type``, ``detail``,
  ``note``, ``agent``, ``confidence``, ``checked``), or with type
  ``unrelated`` that a suggestion is none.  The results say how each stated
  change relates to the suggestions (``decision``: confirm, amend, add).  A
  suggestion no row settles is reported as undecided.

* **Flows** (automatic): a header change says only its shape; what went
  where inside it is in its *flows*, the content changes between a group
  of its one side and a group of its other.  Each flow says how much of
  the group before went (``from_share``) and how much of the group after
  came from it (``to_share``), by expenditure share, and is typed by the
  two:

  =========== ================= ================= =========================
  type        of the one before of the one after  example
  =========== ================= ================= =========================
  moved       all               all               a relabel
  split_off   part              all               0631 M -> 0631 A in 1395
  merged_in   all               part              05111 -> 05117 in 1386
  part        part              part              0631 M -> 0621 M in 1395
  =========== ================= ================= =========================

  A flow is ``exact`` when every item change it goes through starts in its
  one group and ends in its other; where an item change also reaches other
  groups (15 doctor visits regrouped into 9 in 1395), it cannot say which
  item went where, so its series count on every flow and the shares are at
  most that.  A flow may leave the change for a group in none of its sides
  (``outside`` ``to``: 0631 M gives dialysis to 0631 A in 1395, whose
  header is another change) or come into it from one (``from``).  No one
  decides them: they follow the item changes.

* **Made headers**: the questionnaire prints a level-4 header only where it
  divides a level-3 group (and one level-2 group, 096, has no level 3).  A
  header's code lists the 5-digit (level 4) or 4-digit (level 3) prefixes
  of its items, as 1,020 of the 1,027 level-4 headers printed do; so where a
  header has items right under it and no header below, the levels below it
  are made by that rule: the code of its items' prefixes (its M or A on
  each), its own label, ``printed`` false (or the years a header is
  printed, when it is made in others: 0961 is printed in 1399-1401 only).
  The investments of section 14, five-digit items in a scheme one digit
  shorter, print no level 4 in any year and get none.  Every item then has a group at
  every level, and a group's code says its level.  ``output/2_corrected/``
  and the results' ``headers.csv`` stay as printed.

A group's id is ``G-``, its code and its first year (``G-0111-1383``,
``G-01121+01122-1383``, ``G-0314M-1389``); a content change's is
``GC0001``, a header change's ``GH0001``.

Output (``output/4_groups/``):

* ``groups.csv``: one row per group;
* ``members.csv``: for every year and item, its group at each level,
  the crosswalk for summing items into groups;
* ``changes.csv``: the content changes, with their type and score;
* ``header_changes.csv``: the header changes
  ``curated/4_groups/header_changes.csv`` states, numbered in order;
* ``header_change_flows.csv``: the flows of each header change;
* ``suggested/header_changes.csv``: every header change the code found, as
  found: no id, no decision, no note.
"""

from __future__ import annotations

import itertools
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field, replace
from pathlib import Path

from .. import CORRECTED, CURATED_GROUPS, GROUPS, ITEMS, read_table, write_rows, write_table
from ..classifications import LAST_OLD_SCHEME_YEAR, same_scheme
from ..usage import CODE_USAGE, Share, correct_codes, load_code_corrections, load_share
from .changes import DETAILS, DROPPED, KEPT, UNRELATED, check_confidence
from .compare import MAX_GAP, YEARS, compare, relate
from .series import Series, read_series

DECISIONS = CURATED_GROUPS / "header_changes.csv"
CONTENT_TYPES = ("continued", "split", "merged", "regrouped")
HEADER_TYPES = ("relabeled", "continued", "recall_changed", "recoded", "split", "merged", "regrouped")
# how a continued header's code came to change: its items (the code follows
# them), or its M or A mark (its other part, in another section, came or went)
ITEM_DETAILS = ("items_added", "items_dropped", "items_added_dropped", "suffix_changed")
FLOW_TYPES = ("moved", "split_off", "merged_in", "part")
LEVELS = (2, 3, 4)

# (year, expenditure code) -> {level: group id}
Placement = dict[tuple[int, str], dict[int, str]]
# (item series id, (year, code) before, (year, code) after)
Step = tuple[str, tuple[int, str], tuple[int, str]]
# an item change: (from series, to series, year)
ItemChange = tuple[list[str], list[str], int]


@dataclass(eq=False)
class Line:
    """A printed header followed by its section and code."""

    section: int
    code: str
    level: int
    labels: dict[int, str] = field(default_factory=dict)  # year -> label
    parents: dict[int, Line] = field(default_factory=dict)  # year -> the line above
    items: dict[int, set[str]] = field(default_factory=dict)  # year -> item codes under it, at any depth
    printed: set[int] = field(default_factory=set)  # the years it is printed (others: made, complete_levels)

    @property
    def years(self) -> list[int]:
        return sorted(self.labels)


@dataclass(eq=False)
class Group:
    """A stretch of a line with one label and the same series every year."""

    id: str
    line: Line
    labels: dict[int, str] = field(default_factory=dict)  # year -> label
    items: dict[int, set[str]] = field(default_factory=dict)  # year -> item codes
    series: dict[int, frozenset[str]] = field(default_factory=dict)  # year -> item series
    parents: dict[int, str] = field(default_factory=dict)  # year -> id of the group above

    @property
    def section(self) -> int:
        return self.line.section

    @property
    def code(self) -> str:
        return self.line.code

    @property
    def level(self) -> int:
        return self.line.level

    @property
    def printed(self) -> str:
        """``true`` printed every year, ``false`` made every year, or the
        years it is printed."""
        ys = [y for y in self.years if y in self.line.printed]
        return "true" if len(ys) == len(self.years) else "false" if not ys else " ".join(map(str, ys))

    @property
    def years(self) -> list[int]:
        return sorted(self.labels)

    @property
    def label(self) -> str:
        return self.labels[self.years[-1]]


def codes_of(code: str) -> set[str]:
    """'01121, 01122' -> {'01121', '01122'}; '0314 M' -> {'0314'}."""
    return {re.sub(r"\D", "", c) for c in code.split(",")}


def _slug(code: str) -> str:
    """'01121, 01122' -> '01121+01122'; '0314 M' -> '0314M'."""
    return "+".join(c.replace(" ", "") for c in code.split(", "))


def complete_levels(rows: list[dict[str, str]], *, year: int | None = None) -> list[dict[str, str]]:
    """One questionnaire with the headers it does not print made: below a
    header of level 2 or 3 with items right under it and no header below,
    a header of each level down to 4, its code the prefixes of its items
    (4 digits at level 3, 5 at level 4, with the header's M or A on each),
    its label the header's, ``made`` set."""
    # In 1382 the annual section resumes categories printed under monthly sections.
    # Reuse the original parent for membership without inventing a printed row.
    parents = {
        r["code"]: r
        for r in rows
        if year == LAST_OLD_SCHEME_YEAR
        and r["kind"] == "header"
        and r["level"] == "2"
        and re.fullmatch(r"\d{2}", r["code"])
    }
    active = None
    out: list[dict[str, str]] = []
    i = 0
    while i < len(rows):
        r = rows[i]
        if r["kind"] == "section":
            active = None
        elif r["kind"] == "header" and r["level"] == "2":
            active = r["code"]
        elif parents and r["kind"] == "header" and r["level"] == "3":
            prefixes = {code[:2] for code in codes_of(r["code"])}
            if len(prefixes) != 1 or not prefixes <= parents.keys():
                raise ValueError(f"Missing or ambiguous parent for {r['code']}")
            parent = next(iter(prefixes))
            if parent != active:
                out.append({**parents[parent], "made": "1"})
                active = parent
        out.append(r)
        i += 1
        if r["kind"] != "header" or int(r["level"]) >= max(LEVELS):
            continue
        level = int(r["level"])
        j = i
        while j < len(rows) and rows[j]["kind"] == "item":
            j += 1
        under = [x["expenditure_code"] for x in rows[i:j] if x["expenditure_code"]]
        deeper = j < len(rows) and rows[j]["kind"] == "header" and int(rows[j]["level"]) > level
        if not under or deeper or any(len(c) != 6 for c in under):
            continue
        suffix = re.sub(r"[\d,\s]", "", r["code"].split(",")[-1])
        for lv in range(level + 1, max(LEVELS) + 1):
            prefixes = sorted({c[: lv + 1] for c in under})
            code = ", ".join(f"{p} {suffix}" if suffix else p for p in prefixes)
            out.append({**r, "level": str(lv), "code": code, "made": "1"})
    return out


def build_lines(rows_by_year: dict[int, list[dict[str, str]]], max_gap: int = MAX_GAP) -> list[Line]:
    """The header lines of the questionnaires (rows as in
    ``output/2_corrected/``), in the order they are first printed."""
    years = sorted(rows_by_year)
    lines: list[Line] = []
    current: dict[tuple[int, str], Line] = {}
    for yi, year in enumerate(years):
        if yi and not same_scheme(years[yi - 1], year):
            current.clear()
        window = set(years[max(0, yi - max_gap - 1) : yi + 1])
        stack: dict[int, Line] = {}
        for r in rows_by_year[year]:
            if r["kind"] == "section":
                stack = {}
            elif r["kind"] == "header":
                key, level = (int(r["section"]), r["code"]), int(r["level"])
                ln = current.get(key)
                if ln is None or ln.years[-1] not in window:
                    ln = current[key] = Line(key[0], r["code"], level)
                    lines.append(ln)
                if r.get("made") != "1":
                    ln.printed.add(year)
                ln.labels.setdefault(year, r["description"])
                ln.level = level
                stack = {k: v for k, v in stack.items() if k < level}
                if stack:
                    ln.parents.setdefault(year, stack[max(stack)])
                stack[level] = ln
            elif r["kind"] == "item" and r["expenditure_code"]:
                for ln in stack.values():
                    ln.items.setdefault(year, set()).add(r["expenditure_code"])
    return lines


def build_groups(
    rows_by_year: dict[int, list[dict[str, str]]], series: list[Series], max_gap: int = MAX_GAP
) -> tuple[list[Group], Placement]:
    """The groups (each line cut where its label or its series change) and
    the group of every item at each level."""
    series_of = {(y, s.code): s.id for s in series for y in s.years}
    lines = build_lines(rows_by_year, max_gap)
    groups: list[Group] = []
    ids: set[str] = set()
    at: dict[tuple[int, int], Group] = {}  # (id of a line, year) -> its group then
    for ln in lines:
        g: Group | None = None
        for y in ln.years:
            codes = ln.items.get(y, set())
            members = frozenset(series_of[(y, c)] for c in codes if (y, c) in series_of)
            if g is None or relate(g.label, ln.labels[y]).kind != "same" or g.series[g.years[-1]] != members:
                gid, n = f"G-{_slug(ln.code)}-{y}", 2
                while gid in ids:  # the same code in another section
                    gid, n = f"G-{_slug(ln.code)}-{y}-{n}", n + 1
                ids.add(gid)
                g = Group(gid, ln)
                groups.append(g)
            g.labels[y], g.items[y], g.series[y] = ln.labels[y], set(codes), members
            at[id(ln), y] = g
    placement: Placement = {}
    for g in groups:
        for y in g.years:
            parent = g.line.parents.get(y)
            if parent is not None:
                g.parents[y] = at[id(parent), y].id
            for c in g.items[y]:
                placement.setdefault((y, c), {})[g.level] = g.id
    return groups, placement


def item_steps(
    series: list[Series], changes: list[tuple[list[str], list[str]] | ItemChange] = ()
) -> list[Step]:
    """Every step from one year to the next where an item goes on: inside
    its series, or from each series a change ends to each it starts.  A
    series on both sides of a change goes on in itself only: it gives nothing
    to the other targets (071312 and 123215 only receive the tricycles and
    walkers of 093115 in 1384).  A change may give its year: a series on both
    sides goes on, so its own first or last year is not the change."""
    by_id = {c.id: c for c in series}
    steps: list[Step] = []
    for c in series:
        steps += [(c.id, (a, c.code), (b, c.code)) for a, b in zip(c.years, c.years[1:], strict=False)]
    pairs = []
    for srcs, dsts, *year in changes:
        pairs += [(a, b, year[0] if year else None) for a in srcs if a not in dsts for b in dsts if a != b]
    for a, b, year in pairs:
        ca, cb = by_id[a], by_id[b]
        if year is None:
            before, after = ca.years[-1], cb.years[0]
        else:
            before = max((y for y in ca.years if y < year), default=ca.years[-1])
            after = min((y for y in cb.years if y >= year), default=cb.years[0])
        steps.append((a, (before, ca.code), (after, cb.code)))
    return steps


# --- content changes ------------------------------------------------------------


@dataclass
class GroupChange:
    """A content change: items went on from ``source`` to ``target``."""

    source: Group
    target: Group
    year: int
    items: set[str]  # item series that went from source to target
    type: str = ""
    score: float | None = None
    id: str = ""

    @property
    def key(self) -> tuple[str, str]:
        return self.source.id, self.target.id

    @property
    def before(self) -> int:
        """The last year the source is printed before the change."""
        return max(y for y in self.source.years if y < self.year)

    @property
    def after(self) -> int:
        """The first year the target is printed from the change on."""
        return min(y for y in self.target.years if y >= self.year)


def _share(share: Share, year: int, code: str) -> float:
    return share.get(year, {}).get(int(code), 0.0)


def score(ch: GroupChange, item_changes: list[ItemChange], share: Share) -> float:
    """How compatible the two groups of ``ch`` are: the expenditure share of
    the series carried from the one to the other, over that of every series
    of both, each side in its own year; by the number of series when no
    share is known."""
    a, b = ch.before, ch.after
    src, dst = ch.source.series[a], ch.target.series[b]
    carried_src, carried_dst = src & dst, src & dst
    for before, after, year in item_changes:
        if a < year <= b and set(before) <= src and set(after) <= dst:
            carried_src |= set(before)
            carried_dst |= set(after)

    def weight(ids, year: int) -> float:
        return sum(_share(share, year, _code_of(x)) for x in ids)

    if carried_src == src and carried_dst == dst:
        return 1.0
    total = weight(src, a) + weight(dst, b)
    if total > 0:
        raw = (weight(carried_src, a) + weight(carried_dst, b)) / total
    else:
        raw = (len(carried_src) + len(carried_dst)) / max(1, len(src) + len(dst))
    return min(round(raw, 3), 0.999)  # 1 only when every series is carried


def _code_of(series_id: str) -> str:
    """'S-011111-1383' -> '011111'."""
    return series_id.split("-")[1]


def find_changes(
    groups: list[Group],
    placement: Placement,
    steps: list[Step],
    item_changes: list[ItemChange] = (),
    share: Share | None = None,
) -> list[GroupChange]:
    """The content changes from the item flows, with their type and score,
    in order and numbered."""
    by_id = {g.id: g for g in groups}
    flows: dict[tuple[str, str, int], set[str]] = defaultdict(set)
    for item, before, after in steps:
        pa, pb = placement.get(before), placement.get(after)
        if not pa or not pb:
            continue
        for lv in LEVELS:
            if lv in pa and lv in pb and pa[lv] != pb[lv]:
                flows[(pa[lv], pb[lv], after[0])].add(item)
    out_of: dict[tuple[str, int], set[str]] = defaultdict(set)
    into: dict[tuple[str, int], set[str]] = defaultdict(set)
    for a, b, y in flows:
        out_of[(a, y)].add(b)
        into[(b, y)].add(a)
    changes = []
    for (a, b, y), items in flows.items():
        many_out, many_in = len(out_of[(a, y)]) > 1, len(into[(b, y)]) > 1
        kind = {
            (False, False): "continued",
            (True, False): "split",
            (False, True): "merged",
            (True, True): "regrouped",
        }[(many_out, many_in)]
        ch = GroupChange(by_id[a], by_id[b], y, items, kind)
        ch.score = score(ch, list(item_changes), share or {})
        changes.append(ch)
    changes.sort(key=lambda ch: (ch.year, ch.source.section, ch.source.code, ch.target.code, ch.target.id))
    for i, ch in enumerate(changes, 1):
        ch.id = f"GC{i:04d}"
    return changes


# --- header changes -------------------------------------------------------------


@dataclass
class HeaderChange:
    """A header change: the headers of ``sources`` go on as ``targets``
    (one each for a relabel or a recode)."""

    sources: list[Group]
    targets: list[Group]
    year: int
    type: str
    detail: str = ""
    decision: str = ""  # how it was settled: confirm, amend, add, unrelated; "" undecided
    note: str = ""
    confidence: str = ""
    id: str = ""
    found: HeaderChange | None = None  # as the code found it (None: added)

    def __post_init__(self) -> None:
        self.sources = sorted(self.sources, key=lambda g: (g.section, g.code, g.id))
        self.targets = sorted(self.targets, key=lambda g: (g.section, g.code, g.id))

    @property
    def source(self) -> Group:
        return self.sources[0]

    @property
    def target(self) -> Group:
        return self.targets[0]

    @property
    def key(self) -> tuple[str, str]:
        return _ids(self.sources), _ids(self.targets)

    @property
    def from_code(self) -> str:
        return " | ".join(g.code for g in self.sources)

    @property
    def to_code(self) -> str:
        return " | ".join(g.code for g in self.targets)

    @property
    def from_label(self) -> str:
        return " | ".join(g.label for g in self.sources)

    @property
    def to_label(self) -> str:
        return " | ".join(g.labels[g.years[0]] for g in self.targets)

    @property
    def final(self) -> bool:
        return self.decision in KEPT

    @property
    def rejected(self) -> bool:
        return self.decision in DROPPED


def _ids(gs) -> str:
    return " ".join(sorted(g if isinstance(g, str) else g.id for g in gs))


def _detail(a: str, b: str) -> str:
    kind = compare(a, b).kind
    return DETAILS.get(kind, "label_reworded")


def _digits(code: str) -> str:
    """'06312, 06313 M' -> '06312, 06313': the code without its M or A."""
    return ", ".join(re.sub(r"[^\d]", "", c) for c in code.split(","))


def one_to_one(
    a: Group, b: Group, year: int, content: list[GroupChange], item_changes: list[ItemChange] = ()
) -> tuple[str, str]:
    """The type and detail of a header that ends as another starts: a header's
    code lists the prefixes of its items, so a new code is news only as what
    happened to its items.  ``relabeled``: under a new label (how it changed);
    ``recall_changed``: the same digits in another section, asked over
    another recall period; ``recoded``: every item carried, under new codes;
    ``continued``: the same header, items joined or left and its code follows
    them (``items_added``, ``items_dropped``, ``items_added_dropped``), or
    only its M or A came or went, as its other part in another section did
    (``suffix_changed``)."""
    to = b.labels[b.years[0]]
    if relate(a.label, to).kind != "same":
        return "relabeled", _detail(a.label, to)
    if _digits(a.code) == _digits(b.code):
        if a.section != b.section:
            return "recall_changed", ""
        return "continued", "suffix_changed"
    flows = [gc for gc in content if gc.source is a and gc.target is b and gc.year == year]
    went: set[str] = set()
    came: set[str] = set()
    src, dst = set(), set()
    for gc in flows:
        s, d, w, c, _ = _carried(gc, item_changes)
        src, dst, went, came = src | s, dst | d, went | w, came | c
    added, dropped = came != dst, went != src
    if not (added or dropped):
        return "recoded", ""
    return "continued", ITEM_DETAILS[0 if not dropped else 1 if not added else 2]


def suggest_header_changes(
    groups: list[Group], content: list[GroupChange], item_changes: list[ItemChange] = ()
) -> list[HeaderChange]:
    """``relabeled`` where a line goes on under a new label; where lines
    end, others start the same year and items go from the ones to the
    others, one change for all the headers so joined: one to one, typed by
    :func:`one_to_one`; ``split`` one to several, ``merged`` several to one,
    ``regrouped`` several to several."""
    out: list[HeaderChange] = []
    by_line: dict[int, list[Group]] = defaultdict(list)
    for g in groups:
        by_line[id(g.line)].append(g)
    for gs in by_line.values():
        for a, b in itertools.pairwise(gs):
            if relate(a.label, b.labels[b.years[0]]).kind != "same":
                out.append(
                    HeaderChange([a], [b], b.years[0], "relabeled", _detail(a.label, b.labels[b.years[0]]))
                )
    pairs: list[tuple[Group, Group, int]] = []
    for ch in content:
        a, b = ch.source, ch.target
        la, lb = by_line[id(a.line)], by_line[id(b.line)]
        if (
            a.line is not b.line
            and a is la[-1]
            and b is lb[0]
            and a.line.years[-1] < ch.year == b.line.years[0]
        ):
            pairs.append((a, b, ch.year))
    # the pairs of a year joined through a shared header are one change
    up: dict[tuple[str, int], tuple[str, int]] = {}

    def root(k: tuple[str, int]) -> tuple[str, int]:
        while up.setdefault(k, k) != k:
            k = up[k]
        return k

    for a, b, y in pairs:
        up[root(("from " + a.id, y))] = root(("to " + b.id, y))
    joined: dict[tuple[str, int], tuple[dict[str, Group], dict[str, Group]]] = {}
    for a, b, y in pairs:
        src, dst = joined.setdefault(root(("from " + a.id, y)), ({}, {}))
        src[a.id], dst[b.id] = a, b
    shapes = {
        (False, False): "one",
        (False, True): "split",
        (True, False): "merged",
        (True, True): "regrouped",
    }
    for (_, y), (src, dst) in joined.items():
        kind = shapes[(len(src) > 1, len(dst) > 1)]
        detail = ""
        if kind == "one":
            (a,), (b,) = src.values(), dst.values()
            kind, detail = one_to_one(a, b, y, content, item_changes)
        out.append(HeaderChange(list(src.values()), list(dst.values()), y, kind, detail))
    return out


@dataclass
class Decision:
    """A row of ``curated/4_groups/header_changes.csv``: a header change
    between the two groups, or none (``unrelated``)."""

    from_group: str
    to_group: str
    type: str
    detail: str
    note: str
    confidence: str = ""

    def __str__(self) -> str:
        return f"{self.from_group} -> {self.to_group} {self.type}"


def load_decisions(path: Path = DECISIONS) -> list[Decision]:
    if not path.exists():
        return []
    table = read_table(path)
    out = [
        Decision(
            r["from_group"], r["to_group"], r["type"], r.get("detail", ""), r["note"], r.get("confidence", "")
        )
        for r in table.iter_rows(named=True)
    ]
    has_confidence = "confidence" in table.columns
    kinds = (*HEADER_TYPES, UNRELATED)
    for d in out:
        if d.type not in kinds:
            raise ValueError(f"{path}: type {d.type!r} is none of {', '.join(kinds)} ({d})")
        if d.type == UNRELATED and d.detail:
            raise ValueError(f"{path}: an unrelated row has no detail ({d})")
        if d.detail and d.detail not in (*DETAILS.values(), *ITEM_DETAILS):
            raise ValueError(f"{path}: unknown detail {d.detail!r} ({d})")
        if not d.note.strip():
            raise ValueError(f"{path}: every decision needs a note ({d})")
        if d.confidence or has_confidence:
            check_confidence(d.confidence, f"{path} ({d})")
    return out


def apply_decisions(
    changes: list[HeaderChange], decisions: list[Decision], groups: list[Group]
) -> tuple[list[HeaderChange], list[Decision]]:
    """Apply the curated rows; return the changes and the stale rows.  Each
    change the code found keeps a copy of itself as found in ``found``."""
    for ch in changes:
        ch.found = replace(ch)
    by_key = {ch.key: ch for ch in changes}
    by_id = {g.id: g for g in groups}
    stale = []
    for d in decisions:
        a, b = d.from_group.split(), d.to_group.split()
        ch = by_key.get((_ids(a), _ids(b)))
        if d.type == UNRELATED:
            if ch is None:
                stale.append(d)
                continue
            ch.decision = UNRELATED
        elif ch is None:
            if not a or not b or any(g not in by_id for g in a + b):
                stale.append(d)
                continue
            dst = [by_id[g] for g in b]
            year = min(g.years[0] for g in dst)
            ch = HeaderChange([by_id[g] for g in a], dst, year, d.type, d.detail, "add")
            changes.append(ch)
        elif (ch.type, ch.detail) == (d.type, d.detail):
            ch.decision = "confirm"
        else:
            ch.type, ch.detail, ch.decision = d.type, d.detail, "amend"
        ch.note, ch.confidence = d.note, d.confidence
    return changes, stale


def build_header_changes(
    groups: list[Group],
    content: list[GroupChange],
    decisions: list[Decision],
    item_changes: list[ItemChange] = (),
) -> tuple[list[HeaderChange], list[Decision]]:
    """Every header change, with the decisions applied, in order; the final
    ones are numbered."""
    changes, stale = apply_decisions(suggest_header_changes(groups, content, item_changes), decisions, groups)
    changes.sort(key=lambda ch: (ch.year, ch.source.section, ch.source.code, ch.target.code))
    for i, ch in enumerate([ch for ch in changes if ch.final], 1):
        ch.id = f"GH{i:04d}"
    return changes, stale


# --- flows ---------------------------------------------------------------------


@dataclass
class Flow:
    """What went from one group of a header change to one of its other side:
    a content change, with how much of each group it is."""

    change: HeaderChange
    content: GroupChange
    from_share: float
    to_share: float
    whole_from: bool
    whole_to: bool
    exact: bool
    outside: str = ""  # "to": the group after is in no side of the change; "from": the group before

    @property
    def type(self) -> str:
        return {
            (True, True): "moved",
            (False, True): "split_off",
            (True, False): "merged_in",
            (False, False): "part",
        }[(self.whole_from, self.whole_to)]


def _fraction(part: set[str], whole: set[str], year: int, share: Share, is_whole: bool) -> float:
    """The expenditure share of ``part`` in ``whole`` (by count without
    shares): 1 only when it is all of it, at most 0.999 otherwise."""
    if is_whole:
        return 1.0
    total = sum(_share(share, year, _code_of(x)) for x in whole)
    if total > 0:
        raw = sum(_share(share, year, _code_of(x)) for x in part & whole) / total
    else:
        raw = len(part & whole) / max(1, len(whole))
    return min(round(raw, 3), 0.999)


def _carried(
    gc: GroupChange, item_changes: list[ItemChange]
) -> tuple[set[str], set[str], set[str], set[str], bool]:
    """(the series of the group before, of the group after, those of the one
    before that went to the one after, those of the one after that came from
    it, whether every item change it goes through stays in the two)."""
    a, b = gc.before, gc.after
    src, dst = gc.source.series[a], gc.target.series[b]
    went = gc.items & src
    came = dst & went
    exact = True
    for before, after, year in item_changes:
        if a < year <= b and went & set(before) and dst & set(after):
            came |= dst & set(after)
            exact = exact and set(before) <= src and set(after) <= dst
    return src, dst, went, came, exact


def flow(ch: HeaderChange, gc: GroupChange, item_changes: list[ItemChange], share: Share) -> Flow:
    """One flow of ``ch``: of the series of the group before (in its last
    year before the change), those that went on to the group after; of the
    series of the group after (in its first year), those that came from it:
    the same series, or one an item change starts from a series that went."""
    a, b = gc.before, gc.after
    src, dst, went, came, exact = _carried(gc, item_changes)
    return Flow(
        ch,
        gc,
        _fraction(went, src, a, share, went == src),
        _fraction(came, dst, b, share, came == dst),
        went == src,
        came == dst,
        exact,
    )


def build_flows(
    headers: list[HeaderChange], content: list[GroupChange], item_changes: list[ItemChange], share: Share
) -> list[Flow]:
    """The flows of every final header change: its content changes that
    year from a group of its one side, to one of its other or to a group
    outside it (``outside`` "to": 0631 M gives dialysis to 0631 A in 1395,
    a header of another change), and into a group of its other side from
    outside it ("from")."""
    out = []
    for ch in headers:
        if not ch.final:
            continue
        src, dst = {g.id for g in ch.sources}, {g.id for g in ch.targets}
        for gc in content:
            if gc.year != ch.year or not (gc.source.id in src or gc.target.id in dst):
                continue
            f = flow(ch, gc, item_changes, share)
            f.outside = (
                "" if gc.source.id in src and gc.target.id in dst else "to" if gc.source.id in src else "from"
            )
            out.append(f)
    return out


def write_flows(flows: list[Flow], path: Path) -> None:
    columns = ["change_id", "group_change_id", "from_group", "to_group", "year", "type",
               "from_share", "to_share", "exact", "outside", "items", "from_code", "to_code"]  # fmt: skip
    records = []
    for f in flows:
        gc = f.content
        records.append(
            [f.change.id, gc.id, gc.source.id, gc.target.id, gc.year, f.type,
             f"{f.from_share:.3f}", f"{f.to_share:.3f}", str(f.exact).lower(), f.outside, len(gc.items),
             gc.source.code, gc.target.code]
        )  # fmt: skip
    write_rows(records, columns, path)


# --- files ---------------------------------------------------------------------


def read_changes(path: Path) -> list[ItemChange]:
    """The final item changes of ``output/3_items/changes.csv``: (from
    series, to series, year)."""
    return [
        (r["from_series"].split(), r["to_series"].split(), int(r["year"]))
        for r in read_table(path).iter_rows(named=True)
    ]


def read_share(path: Path = CODE_USAGE) -> Share:
    """The expenditure share of every code by year, wrong codes put right;
    none without the table."""
    if not path.exists():
        return {}
    return correct_codes(load_share(path), load_code_corrections())  # type: ignore[arg-type]


def write_groups(groups: list[Group], path: Path, years: list[int] = YEARS) -> None:
    columns = [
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
        "label",
    ]
    records = []
    for g in groups:
        ys = g.years
        missing = " ".join(str(y) for y in years if ys[0] <= y <= ys[-1] and y not in g.labels)
        records.append(
            [g.id, g.section, g.level, g.code, g.parents.get(ys[-1], ""), ys[0], ys[-1], missing,
             len(g.items[ys[-1]]), g.printed, g.label]
        )  # fmt: skip
    write_rows(records, columns, path)


def write_members(placement: Placement, path: Path) -> None:
    records = []
    for (year, code), by_level in sorted(placement.items()):
        records.append([year, code, *(by_level.get(lv, "") for lv in LEVELS)])
    write_rows(records, ["year", "expenditure_code", *(f"level_{lv}" for lv in LEVELS)], path)


def write_changes(changes: list[GroupChange], path: Path) -> None:
    """The content changes."""
    columns = [
        "change_id",
        "from_group",
        "to_group",
        "type",
        "year",
        "score",
        "items",
        "from_items",
        "to_items",
    ]
    records = []
    for ch in changes:
        records.append(
            [ch.id, ch.source.id, ch.target.id, ch.type, ch.year, f"{ch.score:.3f}", len(ch.items),
             len(ch.source.items[ch.before]), len(ch.target.items[ch.after]),
             ch.source.labels[ch.before], ch.target.labels[ch.after], " ".join(sorted(ch.items))]
        )  # fmt: skip
    write_rows(records, [*columns, "from_label", "to_label", "item_series"], path)


def write_header_changes(changes: list[HeaderChange], path: Path, suggested: bool = False) -> None:
    """The header changes ``curated/`` states, with how they relate to the
    suggestions (``decision``) and the note; with ``suggested``, every one
    the code found, as found: no id, no decision, no note."""
    head = [] if suggested else ["change_id"]
    decision = [] if suggested else ["decision", "confidence", "note"]
    columns = ["from_group", "to_group", "type", "detail", "year"]
    records = []
    for ch in changes:
        if not (ch.found is not None if suggested else ch.final):
            continue
        shown = ch.found if suggested and ch.found is not None else ch
        records.append(
            [*([] if suggested else [ch.id]), *ch.key,
             shown.type, shown.detail, ch.year,
             *([] if suggested else [ch.decision, ch.confidence, ch.note]),
             ch.from_code, ch.to_code, ch.from_label, ch.to_label]
        )  # fmt: skip
    write_rows(records, [*head, *columns, *decision, "from_code", "to_code", "from_label", "to_label"], path)


def order_decisions(path: Path) -> None:
    """Keep the curated rows in the order of their ids."""
    write_table(read_table(path).sort("from_group", "to_group", maintain_order=True), path)


def main(
    *,
    source: Path = CORRECTED,
    items: Path = ITEMS,
    out: Path = GROUPS,
    decisions: Path = DECISIONS,
    usage: Path = CODE_USAGE,
    max_gap: int = MAX_GAP,
) -> None:
    """Group headers across years -> output/4_groups/.

    Parameters
    ----------
    source
        The yearly CSVs.
    items
        The folder with series.csv and changes.csv.
    out
        Where groups.csv, members.csv, changes.csv and header_changes.csv go
        (the code's header suggestions in suggested/header_changes.csv).
    decisions
        The curated header changes.
    usage
        The code usage table, for the scores.
    max_gap
        Questionnaires a group may skip.
    """
    rows = {
        y: complete_levels(read_table(source / f"questionnaire_{y}.csv").to_dicts(), year=y) for y in YEARS
    }
    series = read_series(items / "series.csv")
    item_changes = read_changes(items / "changes.csv")
    steps = item_steps(series, item_changes)
    groups, placement = build_groups(rows, series, max_gap)
    content = find_changes(groups, placement, steps, item_changes, read_share(usage))
    share = read_share(usage)
    headers, stale = build_header_changes(groups, content, load_decisions(decisions), item_changes)
    flows = build_flows(headers, content, item_changes, share)
    write_groups(groups, out / "groups.csv")
    write_members(placement, out / "members.csv")
    write_changes(content, out / "changes.csv")
    write_header_changes(headers, out / "header_changes.csv")
    write_header_changes(headers, out / "suggested" / "header_changes.csv", suggested=True)
    write_flows(flows, out / "header_change_flows.csv")
    kinds = Counter(ch.type for ch in content)
    whole = sum(ch.score == 1 for ch in content)
    print(
        f"{len(groups)} groups; {len(content)} content changes ("
        + ", ".join(f"{k} {v}" for k, v in kinds.most_common())
        + f"; {whole} with score 1) -> {(out / 'changes.csv').as_posix()}"
    )
    how = Counter(ch.decision for ch in headers if ch.decision)
    final = Counter(ch.type for ch in headers if ch.final)
    print(
        f"header changes: {sum(ch.found is not None for ch in headers)} suggested; "
        f"in {decisions.as_posix()}: "
        + (", ".join(f"{k} {v}" for k, v in how.most_common()) or "none")
        + f", undecided {sum(not ch.decision for ch in headers)}; final {sum(final.values())} ("
        + ", ".join(f"{k} {v}" for k, v in final.most_common())
        + ")"
    )
    print(
        f"{len(flows)} flows ("
        + ", ".join(f"{k} {v}" for k, v in Counter(f.type for f in flows).most_common())
        + f"; {sum(not f.exact for f in flows)} not exact) -> {(out / 'header_change_flows.csv').as_posix()}"
    )
    for ch in headers:
        if not ch.decision:
            print(f"undecided header change: {ch.key[0]} -> {ch.key[1]} {ch.type} {ch.detail}")
    for d in stale:
        print(f"stale header decision: {d}")
