"""Normalize only for discovery. Exact lookup preserves the printed code."""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import TYPE_CHECKING

from ..api.category import Category
from ..api.change import Kind
from ..api.collections import Collection
from ..api.item import Item

if TYPE_CHECKING:
    from ..api.codebook import Codebook

_FORMS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩يىكةۀأإٱؤ", "01234567890123456789ییکههاااو")
_IGNORED = re.compile(r"[\W_ـ]+")


def _normalize(text: str) -> str:
    return _IGNORED.sub("", text.translate(_FORMS).casefold())


def search(
    cb: Codebook, query: str | int, year: int | None, kind: Kind | None, classification: str | None
) -> Collection[Item | Category]:
    if kind not in (None, "item", "category"):
        raise ValueError("kind must be 'item' or 'category'")
    name = classification if classification is not None else "questionnaire"
    years = cb._years(year, name)

    def candidates():
        for y in years:
            scheme = cb.classification(name, year=y)
            if kind == "item" or (kind is None and classification is None):
                for item in cb.items(y):
                    if classification is None or (
                        item.code in scheme.universe and scheme.categories_for(item.code)
                    ):
                        yield item
            if kind != "item":
                names = cb.classifications if classification is None else (name,)
                for scheme_name in names:
                    if (scheme_name, y) in cb._index.classifications:
                        yield from cb.categories(y, classification=scheme_name)

    return _rank(query, candidates())


def _rank(query: str | int, candidates: Iterable[Item | Category]) -> Collection[Item | Category]:
    """Rank exact codes, code prefixes and label matches while retaining all years."""
    text = str(query)
    key = _normalize(text)
    if not key:
        return Collection(())
    tokens = [word for token in text.split() if (word := _normalize(token))]
    english = [re.compile(r"\b" + re.escape(word)) for word in re.findall(r"\w+", text.casefold())]
    ranked: list[list[Item | Category]] = [[], [], [], []]
    for entry in candidates:
        code = _normalize(entry.code)
        if key == code or (isinstance(entry, Item) and key == str(entry.numeric_code)):
            ranked[0].append(entry)
        elif code.startswith(key) or (
            isinstance(entry, Category) and any(_normalize(c).startswith(key) for c in entry.code.split(","))
        ):
            ranked[1].append(entry)
        elif not key.isdecimal():
            fa = _normalize(entry.label_fa or "")
            en = (entry.label_en or "").casefold()
            if key in (fa, _normalize(en)):
                ranked[2].append(entry)
            elif all(word in fa for word in tokens) or (english and all(word.search(en) for word in english)):
                ranked[3].append(entry)
    return Collection(entry for bucket in ranked for entry in bucket)
