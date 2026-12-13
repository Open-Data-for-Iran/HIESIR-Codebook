"""Supervising the decisions on changes: the data of ``notebooks/review_changes.py``.

Every row of ``curated/3_items/changes.csv`` and ``curated/4_groups/header_changes.csv``
is a decision, most of them made by an AI model (``agent``): a change that
happened, or (``unrelated``) a suggestion that is none.  ``checked`` says
whether a person has looked at it: ``false`` until then.  A suggestion that
a stated change replaces has no row of its own: it is listed with that
change (``replaces``), so it is judged with it.  The review
notebook lists the decisions (:func:`review_rows`), riskiest first if asked:
an item change carries the verdict of its household evidence
(:func:`hiesir_codebook.linking.changes.evidence`).  For a decision picked,
:class:`Context` gathers what a supervisor needs to judge it
(:meth:`Context.detail`):

- the two sides: codes, years and labels, with the words the label gained
  or lost marked;
- the usage of each side, year by year: households and share of expenditure
  (``data/code_usage.csv``), each series only in its own years, with the sum
  of each side and the trend of the rest of its code group.  Shares add up
  across codes, households do not (one household reports several codes), so
  after a merge the target's share should come near the sum of its sources';
- its neighbours: the other items under the headers printed above its sides,
  in the year before the change and in the year of it, with those that end or
  start;
- the printed page: a crop of each side on the questionnaire PDF
  (``data/pdf/``, when there), the row marked.

The notebook's buttons approve a decision (``checked`` true) or take the
approval back; :func:`set_checked` writes that into the curated file and
changes nothing else in it.

    uv run marimo run notebooks/review_changes.py
"""

from __future__ import annotations

import base64
import hashlib
import io
import re
from functools import cache, cached_property, lru_cache
from pathlib import Path

import polars as pl

from . import CURATED_GROUPS, CURATED_ITEMS, DATA_DIR, GROUPS, ITEMS, RESULTS, read_table, write_table
from .linking.changes import RECALL_FACTOR
from .linking.compare import YEARS
from .utils import _STOPWORDS, loose_key

# words that only join the others: never marked as gained or lost
CONNECTIVES = _STOPWORDS | {"بابت", "جهت", "برای", "مانند", "نظیر", "شامل"}
_CONNECTIVE_KEYS = frozenset(loose_key(w) for w in CONNECTIVES)
# they join items of a list: one stays when an item goes, so never marked
_CONJUNCTION_KEYS = frozenset(loose_key(w) for w in ("و", "یا"))

# kind -> (curated file, output folder, the two key columns); the build's
# results and suggestions have the curated file's name
KINDS = {
    "items": (CURATED_ITEMS / "changes.csv", ITEMS, ("from_series", "to_series")),
    "groups": (CURATED_GROUPS / "header_changes.csv", GROUPS, ("from_group", "to_group")),
}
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
# the verdicts in the order a supervisor should look at them
VERDICTS = ("does not fit", "too few", "no data", "fits", "")
PDF = DATA_DIR / "pdf"


def _years(r: dict[str, str]) -> str:
    a, b = r["first_year"], r["last_year"]
    return a if a == b else f"{a}–{b}"


def _sides(kind: str, root: Path) -> dict[str, tuple[str, str, str, str]]:
    """Each series or group id -> (code, years, label, level: a group's 2-4,
    empty for a series)."""
    if kind == "items":
        rows = read_table(root / ITEMS / "series.csv").to_dicts()
        return {r["series_id"]: (r["expenditure_code"], _years(r), r["text"], "") for r in rows}
    rows = read_table(root / GROUPS / "groups.csv").to_dicts()
    return {r["group_id"]: (r["code"], _years(r), r["label"], r["level"]) for r in rows}


def key_of(row: dict[str, str], kind: str) -> str:
    """A decision's key as one string: the two sides, ``from -> to``, each
    side's ids sorted, so the order a file lists them in does not matter."""
    a, b = KINDS[kind][2]
    return f"{' '.join(sorted(row[a].split()))} -> {' '.join(sorted(row[b].split()))}"


def _key(r) -> str:
    return f"{' '.join(sorted(c.id for c in r.sources))} -> {' '.join(sorted(c.id for c in r.targets))}"


def _verdicts(root: Path) -> tuple[dict[str, tuple[str, float | None]], dict[str, str]]:
    """The household evidence of every item change the build knows (stated
    or not), by key: (verdict, ratio); and for each stated change that
    replaces suggestions, what they were (``relabeled A -> B; ...``)."""
    from .linking.changes import build_changes, evidence, load_decisions
    from .linking.series import read_series
    from .usage import load_occurrence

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
        # how much of the one header goes on under the other (Context.group_evidence)
        ctx = Context(root)
        for k, r in found.items():
            if not r.get("year"):
                continue
            a, b = (x.split() for x in k.split(" -> "))
            if all(g in ctx.groups for g in a + b):
                y = int(r["year"])
                e = ctx.group_evidence(a, b, y, ctx._group_before(a, y))
                verdicts[k] = (e["verdict"], e["ratio"])
    return sides, verdicts, replaces, found


def review_rows(kind: str, root: Path = Path()) -> pl.DataFrame:
    """One row per decision of ``kind`` (``items`` or ``groups``), in the
    order of the curated file: the decision with its type, detail and year as
    the build has them (from the results, or for an unrelated row from the
    suggestions), its evidence (item changes: the household verdict and
    ratio; group header changes: how much of the one header goes on under
    the other, :meth:`Context.group_evidence`), the two sides, the note, who decided and ``checked``.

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


# --- what a supervisor needs to judge one decision ----------------------------


def marked_words(labels: list[str], others: list[str]) -> list[list[list[str]]]:
    """Each of ``labels`` as words, each word with a mark: ``""``, or
    ``"gone"`` when none of ``others`` has it, so the words a label gained or
    lost stand out.  [[word, mark], ...] per label.  A word counts as there
    when its loose key is in another label's, spaces and ZWNJs ignored: one
    word written apart or joined (نمک سود / نمک‌سود) is no change.  A word
    that only joins the others (آن، برای، بابت ...) is marked with the
    phrase it belongs to: when a content word next to it is marked
    («نظایر آن» dropped, «در بالا» added).  «و» and «یا» never are: they join the items of a list, and
    one stays when an item goes."""
    there = [loose_key(o) for o in others]

    def marks(t: str) -> list[list[str]]:
        ws = t.split()
        ks = [loose_key(w) for w in ws]
        joins = [not k or k in _CONNECTIVE_KEYS for k in ks]
        out = ["" if j or any(k in o for o in there) else "gone" for k, j in zip(ks, joins, strict=True)]
        # a joining word takes the mark of a marked content word next to it
        # (one step: in «که در بالا» only «در» goes with «بالا»)
        content = list(out)
        for i, k in enumerate(ks):
            beside = (i and content[i - 1]) or (i + 1 < len(ws) and content[i + 1])
            if joins[i] and k and k not in _CONJUNCTION_KEYS and beside:
                out[i] = "gone"
        return [[w, m] for w, m in zip(ws, out, strict=True)]

    return [marks(t) for t in labels]


@cache
def _page_image(pdf: Path, page: int, scale: float):
    import pypdfium2 as pdfium

    doc = pdfium.PdfDocument(str(pdf))
    return doc[page - 1].render(scale=scale).to_pil()


def crop(
    pdf: Path, page: int, box: tuple[float, float, float, float], scale: float = 2.5, pad: float = 48
) -> str:
    """The rows around ``box`` (top, bottom, left, right in PDF points from
    the top left) on ``page`` of ``pdf``, the box marked, as a PNG data URL.
    Only the right part of the row: the forms are right to left, so the code
    and the label are there, and the amount columns on the left are empty."""
    from PIL import ImageDraw

    im = _page_image(pdf, page, scale).copy()
    top, bottom, left, right = box
    ImageDraw.Draw(im, "RGBA").rectangle(
        [left * scale, top * scale, right * scale, bottom * scale],
        outline=(18, 161, 154, 255),
        width=3,
        fill=(18, 161, 154, 46),
    )
    im = im.crop(
        (
            max(0, (left + 0.42 * (right - left)) * scale),
            max(0, (top - pad) * scale),
            min(im.width, (right + 8) * scale),
            min(im.height, (bottom + pad) * scale),
        )
    )
    buf = io.BytesIO()
    im.save(buf, "PNG", optimize=True)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


class Context:
    """The tables a decision is judged against, read once from ``root``."""

    def __init__(self, root: Path = Path()) -> None:
        self.root = root

    @cached_property
    def usage(self) -> dict[int, dict[int, tuple[int | None, float | None]]]:
        """{year: {code: (households, share)}} for the codebook's years."""
        path = self.root / DATA_DIR / "code_usage.csv"
        out: dict[int, dict[int, tuple[int | None, float | None]]] = {}
        if not path.exists():
            return out
        from .usage import read_usage

        for y, c, n, s in read_usage(path).iter_rows():
            if y in YEARS:
                out.setdefault(y, {})[c] = (n, s)
        return out

    @cached_property
    def series(self) -> dict[str, dict[str, str]]:
        return {r["series_id"]: r for r in read_table(self.root / ITEMS / "series.csv").iter_rows(named=True)}

    @cached_property
    def groups(self) -> dict[str, dict[str, str]]:
        return {r["group_id"]: r for r in read_table(self.root / GROUPS / "groups.csv").iter_rows(named=True)}

    @cached_property
    def alerts(self) -> dict[str, list[dict[str, str]]]:
        """series id -> the alerts of ``5_results/alerts.csv`` that name it."""
        path = self.root / RESULTS / "alerts.csv"
        out: dict[str, list[dict[str, str]]] = {}
        for r in read_table(path).iter_rows(named=True) if path.exists() else []:
            for x in r["series"].split():
                out.setdefault(x, []).append(r)
        return out

    @cached_property
    def flows(self) -> dict[str, list[dict[str, str]]]:
        """A header change's sides (``from -> to``, ids sorted) -> its flows
        in ``4_groups/header_change_flows.csv``."""
        path = self.root / GROUPS / "header_change_flows.csv"
        if not path.exists():
            return {}
        sides = {
            r["change_id"]: key_of(r, "groups")
            for r in read_table(self.root / GROUPS / "header_changes.csv").iter_rows(named=True)
        }
        out: dict[str, list[dict[str, str]]] = {}
        for r in read_table(path).iter_rows(named=True):
            out.setdefault(sides[r["change_id"]], []).append(r)
        return out

    @cached_property
    def items(self) -> dict[tuple[int, str], dict[str, str]]:
        """(year, expenditure code) -> its row in ``5_results/items.csv``."""
        return {
            (int(r["year"]), r["expenditure_code"]): r
            for r in read_table(self.root / RESULTS / "items.csv").iter_rows(named=True)
        }

    @cached_property
    def headers(self) -> dict[tuple[int, str], dict[str, str]]:
        """(year, group id) -> its row in ``5_results/headers.csv``."""
        return {
            (int(r["year"]), r["group_id"]): r
            for r in read_table(self.root / RESULTS / "headers.csv").iter_rows(named=True)
        }

    @cached_property
    def members(self) -> dict[str, dict[int, list[str]]]:
        """group id -> {year: the codes of the items under it}."""
        out: dict[str, dict[int, list[str]]] = {}
        for r in read_table(self.root / GROUPS / "members.csv").iter_rows(named=True):
            for lv in ("level_2", "level_3", "level_4"):
                if r[lv]:
                    out.setdefault(r[lv], {}).setdefault(int(r["year"]), []).append(r["expenditure_code"])
        return out

    def _blocks(self, y: int, rows: list[dict[str, str]], entry) -> list[dict]:
        """``rows`` of ``5_results/items.csv`` (year ``y``) in printed order,
        in blocks by the header printed right above them: each block with
        the path of headers above it (levels 2, 3, 4: [code, label] as
        printed that year) and its items, ``entry(row)`` each."""

        def where(r: dict[str, str]) -> tuple:
            page, top = r.get("page") or "", r.get("top") or ""
            return (int(page) if page else 10**6, float(top) if top else 0.0, r["expenditure_code"])

        out: list[dict] = []
        for r in sorted(rows, key=where):
            ids = [r[k] for k in ("group_l2", "group_l3", "group_l4") if r.get(k)]
            if not out or out[-1]["head"] != ids[-1:]:
                path = []
                for gid in ids:
                    h = self.headers.get((y, gid))
                    path.append(
                        [h["code"], h["label_fa"]]
                        if h
                        else [self.groups[gid]["code"], self.groups[gid]["label"]]
                    )
                out.append({"head": ids[-1:], "path": path, "items": []})
            out[-1]["items"].append(entry(r))
        for blk in out:
            del blk["head"]
        return out

    def _years_of(self, sid: str) -> list[int]:
        r = self.series[sid]
        missing = {int(y) for y in r["missing_years"].split()}
        return [y for y in YEARS if int(r["first_year"]) <= y <= int(r["last_year"]) and y not in missing]

    def _group_years(self, gid: str) -> list[int]:
        return sorted(self.members.get(gid, {}))

    def _crop(self, year: int, row: dict[str, str] | None) -> str | None:
        pdf = self.root / PDF / f"questionnaire_{year}.pdf"
        if row is None or not row.get("page") or not row.get("top") or not pdf.exists():
            return None
        box = tuple(float(row[k] or 0) for k in ("top", "bottom", "left", "right"))
        return crop(pdf, int(row["page"]), box)

    # --- searching the questionnaires -------------------------------------

    def search(self, query: str, years: tuple[int, int] | None = None, headers: bool = True) -> pl.DataFrame:
        """The rows of the questionnaires that match ``query``, items and
        (with ``headers``) the group headers, one row per year as printed,
        by code and year.  Each word of ``query`` must match: a number the
        start of the code (``0631``), any other word a part of the Persian
        label (spaces, ZWNJ and letter forms ignored, as :func:`loose_key`)
        or the start of a word of the English one.  ``years``: first and last year kept."""
        words = query.split()
        if not words:
            return pl.DataFrame()
        nums = [w for w in words if w.isdigit()]
        keys = [loose_key(w) for w in words if not w.isdigit()]
        # an English word matches the start of a word: "car" not in "macaroni"
        starts = [re.compile(rf"\b{re.escape(w)}", re.IGNORECASE) for w in words if not w.isdigit()]

        def hit(code: str, fa: str, en: str) -> bool:
            if any(not code.startswith(n) for n in nums):
                return False
            kf = loose_key(fa)
            return all((k and k in kf) or e.search(en) for k, e in zip(keys, starts, strict=True))

        def label(gid: str, y: int) -> str:
            r = self.headers.get((y, gid))
            return r["label_fa"] if r else ""

        lo, hi = years or (min(YEARS), max(YEARS))
        out = []
        for (y, code), r in self.items.items():
            if lo <= y <= hi and hit(code, r["label_fa"], r.get("label_en", "")):
                s = self.series.get(r["series_id"], {})
                out.append(
                    {
                        "kind": "item",
                        "year": y,
                        "code": code,
                        "label": r["label_fa"],
                        "label_en": r.get("label_en", ""),
                        "under": label(r["group_l4"] or r["group_l3"], y),
                        "recall": s.get("recall_period", ""),
                        "id": r["series_id"],
                    }
                )
        if headers:
            for (y, gid), r in self.headers.items():
                if lo <= y <= hi and hit(r["code"], r["label_fa"], ""):
                    out.append(
                        {
                            "kind": f"header (level {r['level']})",
                            "year": y,
                            "code": r["code"],
                            "label": r["label_fa"],
                            "label_en": "",
                            "under": "",
                            "recall": "",
                            "id": gid,
                        }
                    )
        if not out:
            return pl.DataFrame()
        return pl.DataFrame(out).sort(["code", "year", "kind"])

    @staticmethod
    def collapse(found: pl.DataFrame) -> pl.DataFrame:
        """The rows of :meth:`search` that are printed alike (same code,
        label, header above and recall period) as one, with the years they
        are printed in (``1384–1395, 1397``), the first and the last."""
        if not found.height:
            return found
        keys = ["kind", "code", "label", "under", "recall", "label_en", "id"]

        def spans(ys: list[int]) -> str:
            ys, out, start = sorted(ys), [], None
            for i, y in enumerate(ys):
                start = y if start is None else start
                nxt = ys[i + 1] if i + 1 < len(ys) else None
                # the codebook's years: consecutive when no year of it lies between
                if nxt is None or any(start <= v and y < v < nxt for v in YEARS):
                    out.append(str(start) if start == y else f"{start}–{y}")
                    start = None
            return ", ".join(out)

        return (
            found.group_by(keys, maintain_order=True)
            .agg(pl.col("year").alias("years_list"), first=pl.col("year").min(), last=pl.col("year").max())
            .with_columns(years=pl.col("years_list").map_elements(spans, return_dtype=pl.String))
            .drop("years_list")
            .sort(["code", "first", "kind"])
        )

    def printed(self, kind: str, year: int, code: str, id_: str, pad: float = 110) -> str | None:
        """A row :meth:`search` found, cropped from its page with the rows
        around it (``pad`` points above and below), as a PNG data URL."""
        row = self.items.get((year, code)) if kind == "item" else self.headers.get((year, id_))
        pdf = self.root / PDF / f"questionnaire_{year}.pdf"
        if row is None or not row.get("page") or not row.get("top") or not pdf.exists():
            return None
        box = tuple(float(row[k] or 0) for k in ("top", "bottom", "left", "right"))
        return crop(pdf, int(row["page"]), box, pad=pad)

    def detail(self, kind: str, row: dict) -> dict:
        """Everything the decision card shows for ``row`` (a row of
        :func:`review_rows`, as a dict)."""
        a, b = (x.split() for x in row["key"].split(" -> "))
        year = int(row["year"])
        before = max((y for y in YEARS if y < year), default=year)
        out = {
            k: row[k]
            for k in (
                "key",
                "decision",
                "type",
                "detail",
                "note",
                "agent",
                "confidence",
                "checked",
                "verdict",
                "replaces",
            )
        }
        out |= {"year": year, "before": before, "ratio": row.get("ratio")}
        if kind == "items":
            # what a data user must know about these series, though the text does not show it
            seen = {}
            for x in a + b:
                for r in self.alerts.get(x, []):
                    seen[r["alert_id"]] = {
                        k: r[k]
                        for k in (
                            "alert_id",
                            "year",
                            "title_en",
                            "title_fa",
                            "text_en",
                            "text_fa",
                            "agent",
                            "confidence",
                            "checked",
                        )
                    }
            out["alerts"] = list(seen.values())
            out |= self._item_detail(a, b, year, before)
            out["evidence_text"] = f"x{row['ratio']}" if row.get("ratio") is not None else ""
        else:
            before = self._group_before(a, year)
            out |= {"before": before} | self._group_detail(a, b, year, before)
            out["evidence_text"] = out["evidence"]["text"]
        labels_a = [s["label"] for s in out["from"]]
        labels_b = [s["label"] for s in out["to"]]
        for s, words in zip(out["from"], marked_words(labels_a, labels_b), strict=True):
            s["words"] = words
        for s, words in zip(out["to"], marked_words(labels_b, labels_a), strict=True):
            s["words"] = words
        return out

    def _item_detail(self, a: list[str], b: list[str], year: int, before: int) -> dict:
        def side(sid: str, at: int) -> dict:
            r, ys = self.series[sid], self._years_of(sid)
            # the year it is printed next to the change: the last one before, or the first one from it
            near = [y for y in ys if y <= at] or ys if at == before else [y for y in ys if y >= at] or ys
            y = near[-1] if at == before else near[0]
            return {
                "id": sid,
                "code": r["expenditure_code"],
                "years": _years(r),
                "label": r["text"],
                "recall": r.get("recall_period", ""),
                "crop_year": y,
                "crop": self._crop(y, self.items.get((y, r["expenditure_code"]))),
            }

        lines = []
        for role, ids in (("from", a), ("to", b)):
            for sid in ids:
                code, ys = int(self.series[sid]["expenditure_code"]), set(self._years_of(sid))
                lines.append(
                    {
                        "name": f"{self.series[sid]['expenditure_code']} {self.series[sid]['first_year']}",
                        "role": role,
                        "households": [
                            self.usage.get(y, {}).get(code, (None, None))[0] if y in ys else None
                            for y in YEARS
                        ],
                        "share": [
                            self.usage.get(y, {}).get(code, (None, None))[1] if y in ys else None
                            for y in YEARS
                        ],
                    }
                )
        # the rest of the code groups (code without its last two digits)
        mine = {int(self.series[s]["expenditure_code"]) for s in a + b}
        prefixes = {c // 100 for c in mine}
        group = {"households": [], "share": []}
        for y in YEARS:
            rest = [v for c, v in self.usage.get(y, {}).items() if c // 100 in prefixes and c not in mine]
            group["households"].append(sum(v[0] or 0 for v in rest) or None)
            group["share"].append(sum(v[1] or 0 for v in rest) or None)
        sides = {self.series[s]["expenditure_code"]: "from" for s in a} | {
            self.series[s]["expenditure_code"]: "to" for s in b
        }
        both = {self.series[s]["expenditure_code"] for s in a} & {
            self.series[s]["expenditure_code"] for s in b
        }

        # the headers printed above the sides (level 4, or 3 where there is none),
        # in the year before and the year of the change
        heads = set()
        for sid, y in [(s, before) for s in a] + [(s, year) for s in b]:
            r = self.items.get((y, self.series[sid]["expenditure_code"]))
            if r:
                heads.add(r["group_l4"] or r["group_l3"])

        def around(y: int) -> list[dict]:
            rows = [
                r
                for (yy, _), r in self.items.items()
                if yy == y and (r["group_l4"] or r["group_l3"]) in heads
            ]

            def entry(r: dict[str, str]) -> dict:
                s = self.series[r["series_id"]]
                status = "ends" if y == before and int(s["last_year"]) == before else ""
                status = "starts" if y == year and int(s["first_year"]) == year else status
                c = r["expenditure_code"]
                side = "both" if c in both else sides.get(c, "")
                return {"code": c, "label": r["label_fa"], "side": side, "status": status}

            return self._blocks(y, rows, entry)

        # another recall period after the change: a longer one catches more
        # households (up to its factor, for an item bought once a year)
        ra = {self.series[s].get("recall_period", "") for s in a} - {""}
        rb = {self.series[s].get("recall_period", "") for s in b} - {""}
        factor = RECALL_FACTOR.get((ra.pop(), rb.pop())) if len(ra) == len(rb) == 1 else None
        return {
            "from": [side(s, before) for s in a],
            "to": [side(s, year) for s in b],
            "recall_factor": factor,
            "recall_peers": self._recall_peers(mine, year, before) if factor else [],
            "usage": {"years": YEARS, "lines": lines, "group": group},
            "neighbours": {"before": around(before), "after": around(year)},
        }

    def _recall_peers(self, mine: set[int], year: int, before: int) -> list[dict]:
        """The other codes of the code groups of ``mine`` (code without its
        last two digits) whose recall period changed in ``year`` too, each
        with its households and share in ``year`` over ``before``: how the
        items next to it took the new period. Households move with how often
        an item is bought (x1 every month, up to x12 once a year); shares are
        yearly, so they hold where the item stayed the same."""
        prefixes = {c // 100 for c in mine}

        def ratio(c: int, i: int) -> float | None:
            a = self.usage.get(before, {}).get(c, (None, None))[i]
            b = self.usage.get(year, {}).get(c, (None, None))[i]
            return round(b / a, 2) if a and b is not None else None

        out = []
        for (y, code), r in sorted(self.items.items()):
            c = int(code)
            if y != year or c // 100 not in prefixes or c in mine:
                continue
            prev = self.items.get((before, code))
            if not prev:
                continue
            ra = self.series[prev["series_id"]].get("recall_period", "")
            rb = self.series[r["series_id"]].get("recall_period", "")
            if ra and rb and ra != rb:
                out.append(
                    {"code": code, "label": r["label_fa"], "households": ratio(c, 0), "share": ratio(c, 1)}
                )
        return out

    # --- group header changes -------------------------------------------

    @cached_property
    def item_links(self) -> tuple[dict[str, set[tuple[str, int]]], dict[str, set[tuple[str, int]]]]:
        """The item changes the build keeps, as links between series: each
        series -> {(series it goes on as, year)}, and each series ->
        {(series it comes from, year)}."""
        succ: dict[str, set[tuple[str, int]]] = {}
        pred: dict[str, set[tuple[str, int]]] = {}
        for r in read_table(self.root / ITEMS / "changes.csv").iter_rows(named=True):
            y = int(r["year"])
            for s in r["from_series"].split():
                for t in r["to_series"].split():
                    succ.setdefault(s, set()).add((t, y))
                    pred.setdefault(t, set()).add((s, y))
        return succ, pred

    def _group_before(self, a: list[str], year: int) -> int:
        """The last year the groups ``a`` are printed before ``year``."""
        ys = [y for g in a for y in self._group_years(g) if y < year]
        return max(ys) if ys else max((y for y in YEARS if y < year), default=year)

    def _level(self, gid: str) -> int:
        return int(self.groups[gid]["level"])

    def _share(self, y: int, code: str) -> float:
        return self.usage.get(y, {}).get(int(code), (None, None))[1] or 0.0

    def group_evidence(self, a: list[str], b: list[str], year: int, before: int) -> dict:
        """How much of the groups ``a`` (in ``before``) goes on under the
        groups ``b`` (in ``year``), and how much of ``b`` comes from ``a``:
        the expenditure share of the items carried, each side in its own
        year (by the number of items when no share is known).  An item is
        carried when its series is on both sides, or goes on through an item
        change from the one to the other.  A header change is one line going
        on, so one side at least should be mostly the other: a part split
        off is all of the after side, a part merged in all of the before
        side.  The verdict is on the larger of the two: fits from 0.8,
        partly from 0.4, else does not fit.

        Also, per item, where it goes (an item of ``a``) or comes from (of
        ``b``): ``carried``, the header code it moved to or from, ``ends`` or
        ``new``; and for an item carried, the header(s) of the other side it
        goes to or comes from (``part_from``, ``part_to``)."""
        succ, pred = self.item_links
        level = self._level(a[0]) if a else 2
        src = {
            c: self.items[(before, c)]["series_id"]
            for g in a
            for c in self.members.get(g, {}).get(before, [])
        }
        dst = {
            c: self.items[(year, c)]["series_id"] for g in b for c in self.members.get(g, {}).get(year, [])
        }
        src_s, dst_s = set(src.values()), set(dst.values())
        code_at = {(y, r["series_id"]): c for (y, c), r in self.items.items() if y in (before, year)}

        def forward(s: str) -> set[str]:
            out = {s} if (year, s) in code_at else set()
            return out | {t for t, y in succ.get(s, ()) if before < y <= year}

        def backward(t: str) -> set[str]:
            out = {t} if (before, t) in code_at else set()
            return out | {s for s, y in pred.get(t, ()) if before < y <= year}

        def header(y: int, s: str) -> str:
            r = self.items.get((y, code_at.get((y, s), "")))
            gid = r.get(f"group_l{level}") if r else None
            return self.groups[gid]["code"] if gid in self.groups else ""

        fate_src, fate_dst = {}, {}
        part_src: dict[str, list[str]] = {}
        part_dst: dict[str, list[str]] = {}
        for c, s in src.items():
            nxt = forward(s)
            if nxt & dst_s:
                fate_src[c] = "carried"
                part_src[c] = sorted({header(year, t) for t in nxt & dst_s} - {""})
            else:
                where = sorted({header(year, t) for t in nxt} - {""})
                fate_src[c] = ("→ " + ", ".join(where)) if where else "ends"
        for c, t in dst.items():
            prv = backward(t)
            if prv & src_s:
                fate_dst[c] = "carried"
                part_dst[c] = sorted({header(before, s) for s in prv & src_s} - {""})
            else:
                where = sorted({header(before, s) for s in prv} - {""})
                fate_dst[c] = ("← " + ", ".join(where)) if where else "new"

        def cover(codes: dict[str, str], fate: dict[str, str], y: int) -> float | None:
            if not codes:
                return None
            total = sum(self._share(y, c) for c in codes)
            if total > 0:
                return sum(self._share(y, c) for c in codes if fate[c] == "carried") / total
            return sum(fate[c] == "carried" for c in codes) / len(codes)

        cf, ct = cover(src, fate_src, before), cover(dst, fate_dst, year)
        if cf is None or ct is None:
            verdict, best = "no data", None
        else:
            best = max(cf, ct)
            verdict = "fits" if best >= 0.8 else "partly" if best >= 0.4 else "does not fit"
        pct = lambda v: "–" if v is None else f"{round(100 * v)}%"  # noqa: E731
        return {
            "verdict": verdict,
            "ratio": None if best is None else round(best, 2),
            "from_cover": None if cf is None else round(cf, 3),
            "to_cover": None if ct is None else round(ct, 3),
            "text": f"{pct(cf)} goes on · {pct(ct)} came from it",
            "fate_from": fate_src,
            "fate_to": fate_dst,
            "part_from": part_src,
            "part_to": part_dst,
        }

    def _group_detail(self, a: list[str], b: list[str], year: int, before: int) -> dict:
        def side(gid: str, at: int) -> dict:
            g, ys = self.groups[gid], self._group_years(gid)
            near = [y for y in ys if y <= at] if at == before else [y for y in ys if y >= at]
            y = (near[-1] if at == before else near[0]) if near else (ys[0] if ys else at)
            return {
                "id": gid,
                "code": g["code"],
                "years": _years(g),
                "label": g["label"],
                "printed": g.get("printed", "true"),
                "crop_year": y,
                "crop": self._crop(y, self.headers.get((y, gid))),
            }

        ev = self.group_evidence(a, b, year, before)
        level = self._level(a[0]) if a else 2
        n = len(YEARS)

        # each side as its items, a line per series in the years it is under
        # the side's groups: the chart sums them, and parts stacks them; the
        # smallest beyond seven go together, so the stack stays readable
        MAX_PARTS = 7

        def parts(gids: list[str], role: str) -> list[dict]:
            by: dict[str, list[float | None]] = {}
            for g in gids:
                for y, codes in self.members.get(g, {}).items():
                    for c in codes:
                        s = self.items[(y, c)]["series_id"]
                        by.setdefault(s, [None] * n)[YEARS.index(y)] = self._share(y, c)
            ranked = sorted(by, key=lambda s: -sum(v or 0 for v in by[s]))
            out = [
                {
                    "name": self.series[s]["expenditure_code"] if s in self.series else s,
                    "role": role,
                    "households": [None] * n,
                    "share": by[s],
                }
                for s in ranked[:MAX_PARTS]
            ]
            rest = ranked[MAX_PARTS:]
            if rest:
                vals = [
                    (sum(by[s][i] or 0 for s in rest) if any(by[s][i] is not None for s in rest) else None)
                    for i in range(n)
                ]
                out.append(
                    {
                        "name": f"{len(rest)} other items",
                        "role": role,
                        "households": [None] * n,
                        "share": vals,
                    }
                )
            return out

        lines = parts(a, "from") + parts(b, "to")

        # the rest of the group one level up: the header the side is printed
        # under, without the side, scaled on the chart like the code group
        rest = None
        if level > 2:
            rest = []
            for y in YEARS:
                gids = [g for g in a + b if y in self.members.get(g, {})]
                mine = {c for g in gids for c in self.members[g][y]}
                ups = {self.items[(y, c)].get(f"group_l{level - 1}") for c in mine} - {None, ""}
                around = {c for u in ups for c in self.members.get(u, {}).get(y, [])} - mine
                rest.append(sum(self._share(y, c) for c in around) or None if gids else None)

        # its items, under the headers printed above them, with what became of each
        def under(gids: list[str], y: int, role: str) -> list[dict]:
            codes = {c for g in gids for c in self.members.get(g, {}).get(y, [])}
            rows = [self.items[(y, c)] for c in codes if (y, c) in self.items]
            fate = ev["fate_from"] if role == "from" else ev["fate_to"]
            # where a carried item goes or comes from, when the other side
            # has several headers (a split, merge or regrouping): a one to
            # one change says nothing new by it
            part = ev["part_from"] if role == "from" else ev["part_to"]
            several = len(b if role == "from" else a) > 1
            arrow = "→ " if role == "from" else "← "

            def entry(r: dict[str, str]) -> dict:
                c = r["expenditure_code"]
                f = fate.get(c, "")
                carried = f == "carried"
                status = "" if carried else "ends" if f == "ends" else "starts" if f == "new" else "moved"
                tag = "" if carried else f
                hues = []
                if carried and several and part.get(c):
                    status, tag = "part", arrow + " | ".join(part[c])
                    hues = [hue[h] for h in part[c] if h in hue]
                return {
                    "code": c,
                    "label": r["label_fa"],
                    "side": role if carried else "",
                    "status": status,
                    "tag": tag,
                    "hues": hues,
                }

            blocks = self._blocks(y, rows, entry)
            # a header of a side with several takes its colour, as the
            # badges that point to it do
            for blk in blocks:
                ks = [hue[code] for code, _ in blk["path"] if code in hue]
                blk["hue"] = ks[-1] if ks and len(gids) > 1 else None
            return blocks

        # one colour for each header of a side that has several, so an item's
        # badge, its row and the header it goes to or comes from match at a
        # glance; a header on both sides of a regrouping keeps one colour
        hue: dict[str, int] = {}
        for gids in (b, a):
            if len(gids) > 1:
                for g in sorted(gids, key=lambda g: (int(self.groups[g]["section"]), self.groups[g]["code"])):
                    hue.setdefault(self.groups[g]["code"], len(hue))

        # the headers next to it: the others of its level under the same
        # header one level up, in printed order, the sides marked (no ends or
        # starts: a group is new whenever one of its series is)
        def siblings(gids: list[str], y: int, role: str) -> list[dict]:
            mine = {c for g in gids for c in self.members.get(g, {}).get(y, [])}
            ups = (
                {self.items[(y, c)].get(f"group_l{level - 1}") for c in mine} - {None, ""}
                if level > 2
                else set()
            )
            rows = []
            for (yy, gid), h in self.headers.items():
                if yy != y or int(h["level"]) != level:
                    continue
                if level > 2:
                    codes = self.members.get(gid, {}).get(y, [])
                    if not codes or self.items[(y, codes[0])].get(f"group_l{level - 1}") not in ups:
                        continue
                elif h["section"] != self.headers.get((y, gids[0]), {}).get("section", h["section"]):
                    continue
                page, top = h.get("page") or "", h.get("top") or ""
                rows.append(
                    (
                        (int(page) if page else 10**6, float(top) if top else 0.0),
                        {
                            "code": h["code"],
                            "label": h["label_fa"],
                            "side": role if gid in gids else "",
                            "status": "",
                        },
                    )
                )
            return [r for _, r in sorted(rows, key=lambda t: t[0])]

        # what went where: the flows, the biggest part of the side before
        # first, each group with its colour (none outside the change)
        def flow(r: dict[str, str]) -> dict:
            return {
                "from": r["from_code"],
                "to": r["to_code"],
                "from_hue": hue.get(r["from_code"]) if r["outside"] != "from" else None,
                "to_hue": hue.get(r["to_code"]) if r["outside"] != "to" else None,
                "type": r["type"],
                "from_share": float(r["from_share"]),
                "to_share": float(r["to_share"]),
                "exact": r["exact"] == "true",
                "outside": r["outside"],
                "items": int(r["items"]),
            }

        key = f"{' '.join(sorted(a))} -> {' '.join(sorted(b))}"
        flows = sorted(
            (flow(r) for r in self.flows.get(key, [])),
            key=lambda f: (f["outside"] == "from", f["outside"] == "to", f["from"], -f["from_share"]),
        )

        return {
            "flows": flows,
            "from": [side(g, before) for g in a],
            "to": [side(g, year) for g in b],
            "evidence": {k: ev[k] for k in ("verdict", "ratio", "from_cover", "to_cover", "text")},
            "verdict": ev["verdict"],
            "ratio": ev["ratio"],
            "usage": {
                "years": YEARS,
                "lines": lines,
                "group": {"share": rest, "households": None} if rest else None,
            },
            "neighbours": {"before": under(a, before, "from"), "after": under(b, year, "to")},
            "siblings": {"before": siblings(a, before, "from"), "after": siblings(b, year, "to")},
        }
