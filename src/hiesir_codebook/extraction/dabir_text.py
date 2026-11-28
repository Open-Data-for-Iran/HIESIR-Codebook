"""The questionnaire PDFs' text, read by Dabir.

Dabir (https://github.com/Open-Data-for-Iran/Dabir) reads each glyph by its shape, from a reference
copy of its font, so broken ToUnicode maps need no glyph database here; it finds spaces and half
spaces from the gaps between glyphs, and splits a line at the table's drawn column borders. This
module turns one Dabir reading of a PDF into the lines, segments and rules :mod:`parse` works on.

Text is written the way this project's PyMuPDF reader wrote it (kept on the branch
``pymupdf-extraction``): Dabir's characters, spaces and half spaces, put in the order they are
drawn (right to left), go through :func:`utils.normalize_visual`, so codes, numbers and Latin
letters come out in this project's conventions ("03123 M"). Dabir's own logical text uses
Persian digits, and an ASCII digit can lay out otherwise next to a Latin letter. Positions are
flipped to measure from the top of the page, as PyMuPDF does and as the distances in :mod:`layout`
expect.
"""

from __future__ import annotations

from functools import lru_cache

import polars as pl

from ..utils import ZWNJ, collapse_whitespace, normalize_visual
from .lines import Glyph, Line, Note, Notes, Rule, Segment, VRule

__all__ = [
    "Line",
    "Note",
    "Notes",
    "Rule",
    "Segment",
    "VRule",
    "page_count",
    "page_lines",
    "page_rules",
    "page_turned",
    "page_vrules",
]

# Dabir splits a line at a gap of more than four spaces (about an em); the parser expects two em. Segments
# closer than this (in em) with no drawn border between them are joined again.
COLUMN_GAP = 2.0
UNVERIFIED = "glyph not verified by Dabir, kept as the PDF maps it"
# Digits of one number may be kerned apart, even with a space character between them ("0 31" for
# 031, 1401 p. 43): a gap between two digits is a space only beyond this
# share of the font size (3 x its word gap of 0.15).
DIGIT_GAP = 0.45
# Two glyphs of different words drawn touching are not separated by a space: a bracket around a
# Latin run belongs to the run's far word in logical order ("(Flash" / "memory)") but is drawn beside
# its near end. Half the smallest gap Dabir reads as a space (SPACE_SHARE 0.5 of a 0.24 em space).
TOUCHING = 0.06


@lru_cache(maxsize=2)
def _read(pdf_path: str):
    import dabir

    return dabir.read(pdf_path)


def _drawn_text(
    tokens: list, centre: dict[int, float], drawn: dict[int, str], extent: dict[int, tuple]
) -> str:
    """A segment's text from Dabir's tokens (logical order: glyphs, spaces, half spaces), the way
    the parser expects it: the glyphs right to left as drawn, through normalize_visual. Two glyphs drawn
    side by side are separated by a space when Dabir put them in different words, and by a half
    space when Dabir wrote one between them. Glyphs give the character as drawn (`drawn`, Dabir's
    `char`), not the token's, which Dabir mirrors at right-to-left levels; normalize_visual mirrors
    brackets itself. A space also needs a gap on the page (`_apart`; `extent`: each glyph's left
    and right on the page, and its size)."""
    word, zwnj, glyphs = 0, set(), []
    last = None  # the previous glyph token's seq
    pending_zwnj = False
    for t in tokens:
        if t.kind == "space":
            word += 1
        elif t.kind == "zwnj":
            pending_zwnj = True
        elif t.seq is not None and t.seq in centre:
            if pending_zwnj and last is not None:
                zwnj.add(frozenset((last, t.seq)))
            glyphs.append((-centre[t.seq], t.seq, word))
            last, pending_zwnj = t.seq, False
    glyphs.sort()
    parts = []
    for k, (_, seq, w) in enumerate(glyphs):
        if k:
            prev_seq, prev_w = glyphs[k - 1][1], glyphs[k - 1][2]
            if w != prev_w and _apart(prev_seq, seq, drawn, extent):
                parts.append(" ")
            elif frozenset((prev_seq, seq)) in zwnj:
                parts.append(ZWNJ)
        parts.append(drawn.get(seq, ""))
    return normalize_visual("".join(parts))


def _apart(right: int, left: int, drawn: dict[int, str], extent: dict[int, tuple]) -> bool:
    """Whether two glyphs of different words drawn side by side (`right`, then `left` of it) have a
    space between them: a gap of TOUCHING, or DIGIT_GAP between two digits."""
    (_, l_x1, size), (r_x0, _, _) = extent[left], extent[right]
    digits = drawn.get(right, "").isdigit() and drawn.get(left, "").isdigit()
    return r_x0 - l_x1 > (DIGIT_GAP if digits else TOUCHING) * size


def _height(pdf_path: str, page_no: int) -> float:
    info = _read(pdf_path).doc.page_info
    return info.filter(pl.col("page") == page_no)["height"][0]


def page_count(pdf_path: str) -> int:
    return _read(pdf_path).pages


def page_turned(pdf_path: str, page_no: int) -> bool:
    """Is the page's text turned sideways: a /Rotate on the page, or most glyphs drawn running
    vertically ."""
    r = _read(pdf_path)
    if r.doc.page_info.filter(pl.col("page") == page_no)["rotate"][0]:
        return True
    lines = r.lines.lines.filter(pl.col("page") == page_no)
    sideways = lines.filter(pl.col("angle").is_in([90, 270]))["glyphs"].sum()
    return sideways > lines["glyphs"].sum() - sideways


def _join_columns(segs: list[dict], vrules: list[VRule], top: float, bottom: float) -> list[list[dict]]:
    """Segments right to left, grouped where the parser expects one segment: closer than
    COLUMN_GAP em and no column border between them."""
    groups: list[list[dict]] = []
    for s in segs:
        if groups:
            prev = groups[-1][-1]
            gap = prev["x0"] - s["x1"]
            border = any(s["x1"] < v.x < prev["x0"] and v.y0 <= (top + bottom) / 2 <= v.y1 for v in vrules)
            if gap <= COLUMN_GAP * max(prev["size"], s["size"]) and not border:
                groups[-1].append(s)
                continue
        groups.append([s])
    return groups


def page_lines(pdf_path: str, page_no: int, notes: Notes | None = None) -> list[Line]:
    """The page's lines top to bottom, each with its segments right to left. Glyphs Dabir could not
    verify are counted into ``notes``."""
    r = _read(pdf_path)
    h = _height(pdf_path, page_no)
    vrules = page_vrules(pdf_path, page_no)
    segs = r.lines.segments.filter(pl.col("page") == page_no)
    chars = r.chars.filter(pl.col("page") == page_no)
    centre = dict(zip(chars["seq"], chars["origin_x"] + chars["displacement"].fill_null(0) / 2, strict=True))
    drawn = dict(zip(chars["seq"], chars["char"].fill_null(""), strict=True))
    left, width = chars["origin_x"], chars["displacement"].fill_null(0)
    boxes = zip(left, left + width, chars["size"], strict=True)
    extent = dict(zip(chars["seq"], boxes, strict=True))
    out: list[Line] = []
    for ln in r.lines.lines.filter(pl.col("page") == page_no).sort("line").iter_rows(named=True):
        if not ln["text"]:
            continue
        top, bottom = h - ln["y1"], h - ln["y0"]
        mine = segs.filter(pl.col("line") == ln["line"]).sort("x1", descending=True).to_dicts()
        segments = []
        tokens = r.lines.tokens[(page_no, ln["line"])]
        for group in _join_columns(mine, vrules, top, bottom):
            text = collapse_whitespace(
                " ".join(_drawn_text(tokens[s["segment"]], centre, drawn, extent) for s in group)
            )
            if text:
                segments.append(Segment(text, min(s["x0"] for s in group), max(s["x1"] for s in group)))
        if not segments:
            continue
        # parse uses a line's glyphs only for the extent of its table row
        box = Glyph(ln["text"], ln["x0"], ln["x1"], top, bottom, 0.0)
        out.append(
            Line(" ".join(s.text for s in segments), (top + bottom) / 2, ln["x0"], ln["x1"], [box], segments)
        )
    if notes is not None:
        bad = r.chars.filter(
            (pl.col("page") == page_no) & (pl.col("char_status") == "unverified") & pl.col("visible")
        )
        for char, n in sorted(bad.group_by("char").len().iter_rows(), key=lambda t: t[0] or ""):
            notes.add(None, UNVERIFIED, char or "", n)
    return out


def page_rules(pdf_path: str, page_no: int, min_width: float = 20) -> list[Rule]:
    """Horizontal table rules drawn on the page (with their horizontal extent)."""
    r, h = _read(pdf_path), _height(pdf_path, page_no)
    rules = r.doc.rules.filter((pl.col("page") == page_no) & (pl.col("orientation") == "h"))
    out = [
        Rule(h - (x["y0"] + x["y1"]) / 2, x["x0"], x["x1"])
        for x in rules.iter_rows(named=True)
        if x["x1"] - x["x0"] > min_width
    ]
    return sorted(out, key=lambda x: (round(x.y), x.x0))


def page_vrules(pdf_path: str, page_no: int, min_height: float = 8) -> list[VRule]:
    """Vertical table rules (column borders) with their vertical extent."""
    r, h = _read(pdf_path), _height(pdf_path, page_no)
    rules = r.doc.rules.filter((pl.col("page") == page_no) & (pl.col("orientation") == "v"))
    return [
        VRule((x["x0"] + x["x1"]) / 2, h - x["y1"], h - x["y0"])
        for x in rules.iter_rows(named=True)
        if x["y1"] - x["y0"] > min_height
    ]
