"""Keep the reviewer and its callbacks alive across browser interactions."""

import anywidget
import traitlets

from .build import HERE
from .review import set_checked


class PartCards(anywidget.AnyWidget):
    _esm = HERE / "cards.js"
    _css = HERE / "cards.css"
    cards = traitlets.List([]).tag(sync=True)
    decision = traitlets.Dict({}).tag(sync=True)
    response = traitlets.Dict({}).tag(sync=True)

    def __init__(self, review, numbers, announce):
        self._review = review
        self._announce = announce
        self._rows = {n: review.rows[n - 1] for n in numbers}
        super().__init__(cards=[review.card(n - 1) for n in numbers])
        self.observe(self._decide, names="decision")

    def _decide(self, change):
        request = change["new"]
        number = request.get("number")
        checked = request.get("checked")
        if number not in self._rows or not isinstance(checked, bool):
            return
        try:
            set_checked(self._review.path, self._rows[number], checked)
        except (ValueError, OSError) as error:
            self.response = {**request, "error": str(error)}
            return
        self.cards = [c | {"checked": checked} if c["number"] == number else c for c in self.cards]
        self.response = {**request, "error": ""}
        action = "Approved" if checked else "Reopened"
        self._announce(f"{action} {self._review.kind} #{number}.")
