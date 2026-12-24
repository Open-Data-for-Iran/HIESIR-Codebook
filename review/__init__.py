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
:func:`detail` gathers what a supervisor needs to judge it
from the tables of :class:`Context`:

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

This folder is a tool of the repository, not part of the installed package: it
needs the checkout and the ``dev`` dependencies.
"""

from .cards import detail, marked_words
from .context import KINDS, Context, key_of
from .decisions import review_rows, set_checked
from .pages import printed
from .search import collapse, search

__all__ = [
    "KINDS",
    "Context",
    "collapse",
    "detail",
    "key_of",
    "marked_words",
    "printed",
    "review_rows",
    "search",
    "set_checked",
]
