"""Optional local source inspection. PDF and image imports stay out of normal queries."""

from __future__ import annotations

import os
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

if TYPE_CHECKING:
    from PIL.Image import Image

    from ..api.source import Source


def crop(source: Source, pdf_dir: str | Path | None) -> Image | str:
    if not source.page or source.bbox is None:
        return source.note_en or "This entry has no recorded page location."
    if not source.url:
        return "No questionnaire PDF is recorded for this entry."
    name = Path(urlsplit(source.url).path).name
    folder = Path(pdf_dir or os.environ.get("HIESIR_PDF_DIR", "data/pdf"))
    path = folder / name
    if not path.is_file():
        return (
            f"Missing local PDF {path}. Pass its directory to show() or open {source.url}#page={source.page}"
        )
    try:
        import pypdfium2 as pdfium
        from PIL import ImageDraw
    except ImportError:
        return "Install pypdfium2 and Pillow for local previews, or open " + source.url

    scale = 2
    try:
        with pdfium.PdfDocument(str(path)) as doc:
            page = doc[source.page - 1]
            bitmap = page.render(scale=scale)
            image = bitmap.to_pil().convert("RGB")
            bitmap.close()
    except (OSError, IndexError, pdfium.PdfiumError) as exc:
        return f"Cannot preview {name}, page {source.page}: {exc}"
    x0, y0, x1, y1 = (round(value * scale) for value in source.bbox)
    ImageDraw.Draw(image).rectangle((x0, y0, x1, y1), outline="#087f75", width=3)
    return image.crop(
        (max(0, x0 - 14), max(0, y0 - 64), min(image.width, x1 + 14), min(image.height, y1 + 64))
    )
