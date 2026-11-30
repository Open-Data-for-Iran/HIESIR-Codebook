"""The decision card of ``notebooks/review_changes.py``: an anywidget.

:class:`DecisionCards` draws, for each decision in ``cards`` (as
:meth:`hiesir_codebook.review.Context.detail` gives them), the two sides
with the words a label gained or lost, the usage of each side year by year
(households first, or share of expenditure: switchable; a group change shows
shares only), the neighbours before and after the change, the printed rows
and the note.  The drawing is plain
JavaScript and CSS in ``web/review/`` (no build step); this class only
carries the data.
"""

from __future__ import annotations

from pathlib import Path

import anywidget
import traitlets

WEB = Path(__file__).resolve().parents[2] / "web" / "review"


class DecisionCards(anywidget.AnyWidget):
    _esm = WEB / "card.js"
    _css = WEB / "card.css"
    cards = traitlets.List([]).tag(sync=True)
    # set by a card's Approve or Take back: {"key", "checked", "at"}; the
    # notebook observes it, writes the curated file and updates ``cards``
    decision = traitlets.Dict({}).tag(sync=True)
