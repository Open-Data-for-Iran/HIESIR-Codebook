"""Crops of the printed questionnaire pages."""

from __future__ import annotations

import base64
import io
from functools import cache
from pathlib import Path

import pypdfium2 as pdfium
from PIL import ImageDraw

from hiesir_codebook import DATA_DIR

from .context import Context

PDF = DATA_DIR / "pdf"


@cache
def _page_image(pdf: Path, page: int, scale: float):
    doc = pdfium.PdfDocument(str(pdf))
    return doc[page - 1].render(scale=scale).to_pil()


def crop(
    pdf: Path, page: int, box: tuple[float, float, float, float], scale: float = 2.5, pad: float = 48
) -> str:
    """The rows around ``box`` (top, bottom, left, right in PDF points from
    the top left) on ``page`` of ``pdf``, the box marked, as a PNG data URL.
    Only the right part of the row: the forms are right to left, so the code
    and the label are there, and the amount columns on the left are empty."""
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


def crop_row(context: Context, year: int, row: dict[str, str] | None, pad: float = 48) -> str | None:
    """A row of ``items.csv`` or ``headers.csv`` cropped from its page, or None
    without its place on the page or the PDF."""
    pdf = context.root / PDF / f"questionnaire_{year}.pdf"
    if row is None or not row.get("page") or not row.get("top") or not pdf.exists():
        return None
    box = tuple(float(row[k] or 0) for k in ("top", "bottom", "left", "right"))
    return crop(pdf, int(row["page"]), box, pad=pad)


def printed(context: Context, kind: str, year: int, code: str, id_: str, pad: float = 110) -> str | None:
    """A row :func:`review.search.search` found, cropped from its page with the
    rows around it (``pad`` points above and below), as a PNG data URL."""
    row = context.items.get((year, code)) if kind == "item" else context.headers.get((year, id_))
    return crop_row(context, year, row, pad)
