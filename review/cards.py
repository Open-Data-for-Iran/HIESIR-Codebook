"""What the decision card shows: all a supervisor needs to judge one decision."""

from __future__ import annotations

from hiesir_codebook.linking.changes import RECALL_FACTOR
from hiesir_codebook.linking.compare import YEARS
from hiesir_codebook.utils import _STOPWORDS, loose_key

from .context import Context, span
from .evidence import group_evidence, recall_peers
from .pages import crop_row

# words that only join the others: never marked as gained or lost
CONNECTIVES = _STOPWORDS | {"بابت", "جهت", "برای", "مانند", "نظیر", "شامل"}
_CONNECTIVE_KEYS = frozenset(loose_key(w) for w in CONNECTIVES)
# they join items of a list: one stays when an item goes, so never marked
_CONJUNCTION_KEYS = frozenset(loose_key(w) for w in ("و", "یا"))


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


def detail(context: Context, kind: str, row: dict) -> dict:
    """Everything the decision card shows for ``row`` (a row of
    :func:`review.decisions.review_rows`, as a dict)."""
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
            for r in context.alerts.get(x, []):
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
        out |= _item_detail(context, a, b, year, before)
        out["evidence_text"] = f"x{row['ratio']}" if row.get("ratio") is not None else ""
    else:
        before = context.group_before(a, year)
        out |= {"before": before} | _group_detail(context, a, b, year, before)
        out["evidence_text"] = out["evidence"]["text"]
    labels_a = [s["label"] for s in out["from"]]
    labels_b = [s["label"] for s in out["to"]]
    for s, words in zip(out["from"], marked_words(labels_a, labels_b), strict=True):
        s["words"] = words
    for s, words in zip(out["to"], marked_words(labels_b, labels_a), strict=True):
        s["words"] = words
    return out


def _item_detail(context: Context, a: list[str], b: list[str], year: int, before: int) -> dict:
    def side(sid: str, at: int) -> dict:
        r, ys = context.series[sid], context.years_of(sid)
        # the year it is printed next to the change: the last one before, or the first one from it
        near = [y for y in ys if y <= at] or ys if at == before else [y for y in ys if y >= at] or ys
        y = near[-1] if at == before else near[0]
        return {
            "id": sid,
            "code": r["expenditure_code"],
            "years": span(r),
            "label": r["text"],
            "recall": r.get("recall_period", ""),
            "crop_year": y,
            "crop": crop_row(context, y, context.items.get((y, r["expenditure_code"]))),
        }

    lines = []
    for role, ids in (("from", a), ("to", b)):
        for sid in ids:
            code, ys = int(context.series[sid]["expenditure_code"]), set(context.years_of(sid))
            lines.append(
                {
                    "name": f"{context.series[sid]['expenditure_code']} {context.series[sid]['first_year']}",
                    "role": role,
                    "households": [
                        context.usage.get(y, {}).get(code, (None, None))[0] if y in ys else None
                        for y in YEARS
                    ],
                    "share": [
                        context.usage.get(y, {}).get(code, (None, None))[1] if y in ys else None
                        for y in YEARS
                    ],
                }
            )
    # the rest of the code groups (code without its last two digits)
    mine = {int(context.series[s]["expenditure_code"]) for s in a + b}
    prefixes = {c // 100 for c in mine}
    group = {"households": [], "share": []}
    for y in YEARS:
        rest = [v for c, v in context.usage.get(y, {}).items() if c // 100 in prefixes and c not in mine]
        group["households"].append(sum(v[0] or 0 for v in rest) or None)
        group["share"].append(sum(v[1] or 0 for v in rest) or None)
    sides = {context.series[s]["expenditure_code"]: "from" for s in a} | {
        context.series[s]["expenditure_code"]: "to" for s in b
    }
    both = {context.series[s]["expenditure_code"] for s in a} & {
        context.series[s]["expenditure_code"] for s in b
    }

    # the headers printed above the sides (level 4, or 3 where there is none),
    # in the year before and the year of the change
    heads = set()
    for sid, y in [(s, before) for s in a] + [(s, year) for s in b]:
        r = context.items.get((y, context.series[sid]["expenditure_code"]))
        if r:
            heads.add(r["group_l4"] or r["group_l3"])

    def around(y: int) -> list[dict]:
        rows = [
            r for (yy, _), r in context.items.items() if yy == y and (r["group_l4"] or r["group_l3"]) in heads
        ]

        def entry(r: dict[str, str]) -> dict:
            s = context.series[r["series_id"]]
            status = "ends" if y == before and int(s["last_year"]) == before else ""
            status = "starts" if y == year and int(s["first_year"]) == year else status
            c = r["expenditure_code"]
            side = "both" if c in both else sides.get(c, "")
            return {"code": c, "label": r["label_fa"], "side": side, "status": status}

        return _blocks(context, y, rows, entry)

    # another recall period after the change: a longer one catches more
    # households (up to its factor, for an item bought once a year)
    ra = {context.series[s].get("recall_period", "") for s in a} - {""}
    rb = {context.series[s].get("recall_period", "") for s in b} - {""}
    factor = RECALL_FACTOR.get((ra.pop(), rb.pop())) if len(ra) == len(rb) == 1 else None
    return {
        "from": [side(s, before) for s in a],
        "to": [side(s, year) for s in b],
        "recall_factor": factor,
        "recall_peers": recall_peers(context, mine, year, before) if factor else [],
        "usage": {"years": YEARS, "lines": lines, "group": group},
        "neighbours": {"before": around(before), "after": around(year)},
    }


def _group_detail(context: Context, a: list[str], b: list[str], year: int, before: int) -> dict:
    def side(gid: str, at: int) -> dict:
        g, ys = context.groups[gid], context.group_years(gid)
        near = [y for y in ys if y <= at] if at == before else [y for y in ys if y >= at]
        y = (near[-1] if at == before else near[0]) if near else (ys[0] if ys else at)
        return {
            "id": gid,
            "code": g["code"],
            "years": span(g),
            "label": g["label"],
            "printed": g.get("printed", "true"),
            "crop_year": y,
            "crop": crop_row(context, y, context.headers.get((y, gid))),
        }

    ev = group_evidence(context, a, b, year, before)
    level = context.level(a[0]) if a else 2
    n = len(YEARS)

    # each side as its items, a line per series in the years it is under
    # the side's groups: the chart sums them, and parts stacks them; the
    # smallest beyond seven go together, so the stack stays readable
    MAX_PARTS = 7

    def parts(gids: list[str], role: str) -> list[dict]:
        by: dict[str, list[float | None]] = {}
        for g in gids:
            for y, codes in context.members.get(g, {}).items():
                for c in codes:
                    s = context.items[(y, c)]["series_id"]
                    by.setdefault(s, [None] * n)[YEARS.index(y)] = context.share(y, c)
        ranked = sorted(by, key=lambda s: -sum(v or 0 for v in by[s]))
        out = [
            {
                "name": context.series[s]["expenditure_code"] if s in context.series else s,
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
            gids = [g for g in a + b if y in context.members.get(g, {})]
            mine = {c for g in gids for c in context.members[g][y]}
            ups = {context.items[(y, c)].get(f"group_l{level - 1}") for c in mine} - {None, ""}
            around = {c for u in ups for c in context.members.get(u, {}).get(y, [])} - mine
            rest.append(sum(context.share(y, c) for c in around) or None if gids else None)

    # its items, under the headers printed above them, with what became of each
    def under(gids: list[str], y: int, role: str) -> list[dict]:
        codes = {c for g in gids for c in context.members.get(g, {}).get(y, [])}
        rows = [context.items[(y, c)] for c in codes if (y, c) in context.items]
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

        blocks = _blocks(context, y, rows, entry)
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
            for g in sorted(
                gids, key=lambda g: (int(context.groups[g]["section"]), context.groups[g]["code"])
            ):
                hue.setdefault(context.groups[g]["code"], len(hue))

    # the headers next to it: the others of its level under the same
    # header one level up, in printed order, the sides marked (no ends or
    # starts: a group is new whenever one of its series is)
    def siblings(gids: list[str], y: int, role: str) -> list[dict]:
        mine = {c for g in gids for c in context.members.get(g, {}).get(y, [])}
        ups = (
            {context.items[(y, c)].get(f"group_l{level - 1}") for c in mine} - {None, ""}
            if level > 2
            else set()
        )
        rows = []
        for (yy, gid), h in context.headers.items():
            if yy != y or int(h["level"]) != level:
                continue
            if level > 2:
                codes = context.members.get(gid, {}).get(y, [])
                if not codes or context.items[(y, codes[0])].get(f"group_l{level - 1}") not in ups:
                    continue
            elif h["section"] != context.headers.get((y, gids[0]), {}).get("section", h["section"]):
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
        (flow(r) for r in context.flows.get(key, [])),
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


def _blocks(context: Context, y: int, rows: list[dict[str, str]], entry) -> list[dict]:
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
                h = context.headers.get((y, gid))
                path.append(
                    [h["code"], h["label_fa"]]
                    if h
                    else [context.groups[gid]["code"], context.groups[gid]["label"]]
                )
            out.append({"head": ids[-1:], "path": path, "items": []})
        out[-1]["items"].append(entry(r))
    for blk in out:
        del blk["head"]
    return out
