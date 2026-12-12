# Classifications

Every [category lookup](concepts.md) specifies a classification, year and code.
Search can span years. The definitions below can be reused across annual assignments.

The same expenditure item can belong to several classifications. For example,
the questionnaire separates clothing by recall period. A researcher can combine
both branches under clothing and classify the same items by durability in a
separate scheme. Each item keeps its original code, section and recall period.

## Try the annual model

Run this example from the repository root. The experimental module reads
`output/5_results`. For an unpacked release, pass its directory as a
`pathlib.Path` to `questionnaire(1403, results=...)`.

```python
from hiesir_codebook.classifications import Assignment, CategoryDefinition, Classification, questionnaire

q = questionnaire(1403)
print(q.categories_for("011111"))  # ('011', '0111', '01111, 01112')

clothing = CategoryDefinition("clothing", "Clothing", "پوشاک")
combined = Classification(
    "my_expenditure",
    q.year,
    universe=q.universe,
    categories=[clothing],
    assignments=[Assignment(item, "clothing") for branch in ("031 M", "031 A") for item in q.codes(branch)],
)
print(combined.codes("clothing"))
print(q.categories_for("031231"))  # Still under 031 A
```

Register this local definition on an open codebook to browse both classifications.

```python
from hiesir_codebook import Codebook

cb = Codebook("output/5_results")
cb.register(combined)
print(cb.item(1403, "031231").categories_in("my_expenditure"))
print(cb.category(1403, "clothing", classification="my_expenditure").items.to_frame())
```

Use `category.members(status="partial")` or `item.categories_in(name, status="unknown")`
to inspect incomplete assignments separately.

This example combines **codes**. Convert expenditure amounts to a common time
basis before summing them. Check each year's branches before reusing the rule.
The questionnaire is the default and currently the only maintained scheme.
Combined clothing is a local example. A complete combined classification,
rice definitions and durability assignments still need separate review.

## Definitions and membership

- A category code belongs to a classification. Reuse a definition such as
  `clothing` across years while its meaning holds. Create a separate annual
  `Classification` for each year's assignments. Keep definitions and their
  provenance with the research project. Record a revision when scope changes.
- A questionnaire category needs a year. A reused code alone cannot establish
  continuity. Read the actual paths in `items.csv` and labels in `groups.csv`.
  Combined headers are single categories. Some paths end at level 3.
- Give a category a `parent` code to build a hierarchy. Assign each item at
  the most specific known category. Ancestors inherit it once, even when
  several branches overlap. Inheritance stops at the end of the year.
- The default `exclusive=True` allows one full direct assignment per item.
  Use `exclusive=False` when categories can overlap. Adding overlapping
  category totals can count the same expenditure twice.
- `exhaustive` means every item in the declared `universe` has a full
  assignment somewhere. In the clothing example it is false because the
  universe includes the entire questionnaire. Inspect `unassigned` for
  items without any assignment and `unresolved` for those with only partial
  or unknown assignments.

## Mixed items

For an entry combining durable and non-durable goods with no expenditure
breakdown, use `Assignment(code, "durable", "partial")` and the corresponding
partial assignment to non-durables. Use `"unknown"` when there is insufficient
evidence even to establish overlap. Inspect these items with
`scheme.codes("durable", status="partial")` or `status="unknown"`.
By default `codes()` returns only full membership. Two partial assignments
alone cannot establish full coverage of their parent.

After a merge, split or wording change, verify that the new item still fits
the definition. A shared category name across years does not by itself make
the totals comparable. A bundle answers that separate question.
