# Phase II review · Exploring HIES expenditure histories

Can a researcher follow an item across questionnaires and explain what changed
using only the public API? A history follows recorded links. A merge can bring
other items into the result, so summing everything shown may change the scope.
Recommending comparable selections for a new query belongs to Phase III.

## Try it

From the repository root with Python 3.11+ and uv, run `uv sync --locked --inexact`,
then `uv run --no-sync python -X utf8`. The tracked results need no rebuild or PDFs.

```python
from hiesir_codebook import Codebook

cb = Codebook(path="output/5_results")
h = cb.item(1395, "011241").history()
print(h)
h.plot().save("history.svg")
```

## For HIES researchers

Start with the [English guide](docs/concepts.md) or [راهنمای فارسی](docs/concepts.fa.md).
Try finding an item by name, then check these cases.

- Explain the 1384 scope change and the 1389 three-item merge in the printed history.
  Start again from `1388`, code `011242`. Which items are related only through the merge?
- Follow `1383`, code `011247`. Does the result make clear why a later use of the same code is separate?
- Compare `011113` in 1385 and 1386. Can you find the spacing difference and its source with `with_detail("all")`?

## For Python developers

Try the [classification examples](docs/classifications.md). Check names, return
types, errors and the effort to add a classification. Start with the
[API](src/hiesir_codebook/api), [history queries](src/hiesir_codebook/query)
and [display rules](src/hiesir_codebook/display/formatting.py).
Run `uv run pytest tests/test_history.py tests/test_history_display.py`.

For each finding, include your query, expected result, actual result and
any point where you needed implementation knowledge or outside help.
