# Comparability

## Compare two annual selections

`Codebook.compatibility` evaluates the selections you supply. Each side
accepts an item, a category or an iterable of either from the same codebook.
Each side must resolve to at least one item in one year. Overlapping inputs
count once. The two years may be the same.

```python
from hiesir_codebook import Codebook

cb = Codebook("output/5_results")
before = cb.item(1388, "011241")
after = cb.item(1389, "011241")
result = cb.compatibility(before, after, weight_year=1388)
print(result.exact)  # False
print(result.source_coverage)  # Bounds(lower=1.0, upper=1.0)
print(result.similarity.lower)  # about 0.94394

whole = [before, cb.item(1388, "011242"), cb.item(1388, "011243")]
assert cb.compatibility(whole, after).exact
```

- `exact` means the complete scopes are established as equivalent.
  False includes insufficient evidence. Inspect `reason`, `changes` and
  `alerts` for limitations, review decisions and reporting changes.
- `source_coverage` and `target_coverage` divide common expenditure by the
  source and target expenditures respectively. `similarity` divides it by
  union expenditure. All three report fractions with inclusive `lower`
  and `upper` bounds. An unavailable measure is `None`.
- Weights default to the source year. Specify either selection's year to
  hold weights fixed when reversing the comparison. Only then should you
  expect identical similarity and exchanged coverage measures.

## Scope relationships

`result.relationship` describes the target relative to the source. Classification
uses the recorded scope links before looking up expenditure. A weight of
zero cannot make a broader selection equivalent.

| Source | Target | Relationship | Reverse |
|---|---|---|---|
| A + B | A + B | `equivalent` | `equivalent` |
| A | A + B | `broadened` | `narrowed` |
| A + B | B + C | `overlapping` | `overlapping` |
| A | B, a separate item | `disjoint` | `disjoint` |
| A | A possible successor with insufficient evidence | `unknown` | `unknown` |

The evaluator follows complete recorded links to the weighting year.
It tracks items definitely included and those possibly included. A partial
regrouping makes all participants on the other side possible. The lower
similarity uses only certain matches and all possible extras. The upper
similarity uses all possible matches and only certain extras. These bounds
can be loose. They describe scope under the selected weights. They do
not bound the effect of questionnaire design on reported expenditure.

For example, comparing `011115` alone across 1386–1387 gives a similarity
range of 0–1. Comparing `011114` and `011115` together gives exact coverage.
The evaluator does not infer a transfer from the note about Champa rice.
For the partial link from `044 M` to `056 M` in 1384, the category flow
shares describe participants. They cannot establish a Jaccard bound.

## Introductions and discontinuations

A separate question can disappear even if another question still elicits
the expenditure. The reverse can happen when a question first appears.
Both leave the relationship unknown. Under the assumption that continuing
items retain their scope and only the unlinked portion is uncertain, the
evaluator allows that portion to be entirely lost or entirely retained.
This requires a confirmed common part and expenditure weights on the side
where the unlinked items appear.

| Source → target | Weight year | Unlinked item | Similarity |
|---|---|---|---|
| Postal services `0811`, 1385 → 1386 | 1385 | Stamped postcards `081114` | 99.89–100% |
| Flour and related items `01116`, 1388 → 1389 | 1389 | Bread dough `011166` | 99.79–100% |

Reverse either comparison with the same weights and the coverage measures
exchange places. With the other year's weights the unlinked portion has
no observed allocation. The evaluator leaves the comparison unscored.
The same applies when neither endpoint can weight all unlinked items,
or when the unlinked item is the entire request.

Classification boundaries, gaps in annual evidence and missing required
weights also block scoring. Check `reason` for the explanation. A zero or
possibly zero denominator leaves that measure unavailable. An established
scope relationship survives a missing weight.

## Inspect the questionnaire changes

```python
full = cb.compatibility(whole, after)
info = full.diagnostics()
print(info["source_count"], info["target_count"])  # 3 1
print(info["by_type"]["merged"])  # all three codes, share 1
print(info["unchanged_share"])  # 0
print(info["pending_review"])

annual = cb.compatibility_series(whole, [after, cb.item(1395, "011241")])
print(annual[1395])
```

`compatibility_series` accepts one supplied selection per target year. It
compares each directly to the same reference using reference-year weights.
Intervening changes still count, even when their years are omitted.

Diagnostics track the selected items in the weighting year that participate
in recorded events, including possible participation through earlier
regroupings. A code can appear under several change types. The affected
share counts its expenditure once. The unchanged share is the remainder
with no recorded event. A change without linked weighting-year participants
has no attributable share. Inspect `changes` for the actual participants on
both sides. `recall_changed` and `alerts` flag reporting issues separately.

The 1389 merger preserves scope while changing how all three items are
elicited. Neither a high similarity nor an exact relationship establishes
stable reporting behavior. The review notebook lists unlinked endpoints
separately from decisions awaiting human review.

## Find comparable bundles

Use an item or category history to find selections covering every requested
year. For a custom selection, pass items from one reference year directly
to the codebook.

```python
history = cb.item(1395, "011241").history(years=[1388, 1389])
(bundle,) = history.bundles
bundle.codes(1388)  # ('011241', '011242', '011243')
bundle.codes(1389)  # ('011241',)
bundle[1388].to_frame()
bundle.mapping()

request = [cb.item(1388, code) for code in ("011111", "011242")]
for option in cb.bundles(request, years=[1388, 1389]):
    print(option.rank, option.similarity, option.added, option.dropped)
```

Inspect additions and drops in the reference year before choosing a bundle.
An unchanged request has neither. Ties share a rank. Unscored options come
last with `rank` and `similarity` set to `None`. An empty tuple means no
bundle can retain any requested item over the whole period. Search supports
up to 12 independent groups that each require a choice to expand or drop.

For registered categories, specify the period explicitly, for example
`category.history(years=[1388, 1389]).bundles`. Their default history spans
all covered years, including the 1382–1383 classification boundary. No
bundle can cross that boundary without a crosswalk.

`bundle.items` and `bundle.mapping()` cover only requested years. The mapping
is a Polars table with one row per `year` and canonical string `code`.
Raw household codes may require corrections before joining. Inspect
`bundle.changes` and `bundle.alerts` for evidence across the intervening
years, including the path back to the reference.

The acceptance rules discussed below are planned. Choose among the returned
options explicitly in the current API.

## Wording changes

Keep the reference selection's intended expenditure coverage fixed. For a
recorded one-to-one relabeling, broader or narrower wording alone preserves
comparability in both directions. Keep the change visible. A reporting alert
can flag a possible effect on respondents even when coverage stays the same.
A pure recode changes the identifier and carries no wording alert by itself.

This rule relies on a recorded connection. Matching codes or similar labels
alone cannot establish one. If separate evidence shows that coverage changed,
the original item alone is no longer an exact match. If coverage is disputed,
leave it unresolved until review.

| Reference | Target | Expected selection if only wording changed |
|---|---|---|
| 1383 hamburgers, `011241` | 1384 | `011241`, retaining the addition of kebab loghmeh to the label |
| 1384 hamburgers and kebab loghmeh, `011241` | 1383 | `011241`, retaining the same recorded change |
| A before a label loses an example | After | A alone |
| A after a label loses an example | Before | A alone |

## Evidence for equivalent coverage

Use a recorded item decision as evidence of equivalent coverage by default.
For a recode, follow the replacement code. For a merge, split or regrouping,
compare the sum of **all** participants before the change with the sum of
**all** participants after it. This works in either direction. Count each
annual item once.

| Change | Earlier selection | Later selection | What the link alone cannot recover |
|---|---|---|---|
| Merge | 1388 `011241 + 011242 + 011243` | 1389 `011241` | Cutlets alone in 1389 |
| Split | 1394 `061111` | 1395 `061119 + 061121` | Either prescription group alone in 1394 |
| Regrouping | 1386 `011114 + 011115` | 1387 `011114 + 011115` | Either rice code individually across the change |

Preserve the reference selection. If it includes only part of a group,
report that the link cannot reconstruct it exactly. Show the complete group
as a separate option.

An explicit coverage exception overrides the default. Unknown coverage
cannot support an exact comparison. Keep human review status, recall changes
and reporting alerts visible separately. For example, the 1384 relabeling
and 1389 merge both await human review. That status alone does not block
reconstruction of the 1389 total back to 1383 using all three earlier codes.

## Annual reconstruction and gaps

Evaluate each requested year against the same reference scope. Keep every
supported annual selection and give a reason for each unavailable year.
An unavailable selection is not zero expenditure. A strict comparison
succeeds only if every requested year is covered. On failure, preserve the
annual results in the explanation so the researcher can see the gaps.

Suppose A and B merge into C in 1389 and split back into codes A and B in
1390. Both decisions establish aggregate equivalence. Recovering A across
the gap requires separate evidence that the two A items cover the same
expenditure. The same rule applies looking backward from 1390.

| Reference in 1388 | Evidence | 1388 | 1389 | 1390 | All three years | Endpoints only |
|---|---|---|---|---|---|---|
| A | Identity confirmed | A | Inseparable | A | Unavailable | Exact |
| A | Repeated code only | A | Inseparable | Unconfirmed | Unavailable | Unavailable |
| A + B | Aggregate links | A + B | C | A + B | Exact | Exact |

Omitting 1389 removes the need for a selection in that year. It does not
remove the need to account for the intervening changes. Offer A + B
separately when the researcher requests A alone.

## When the original selection is unavailable

Lead with the exact result for the requested set. Identify the affected
items, the change and the year that prevents separate selection. Show the
closest comparable bundles with selectable codes for both years, what each
drops or adds, and how much of the reference it retains. Keep the original
request unchanged until the researcher chooses an alternative.

For example, a researcher selects A + B in 1388. In 1389 B merges with
unselected C into BC. A is unchanged. The exact selection is unavailable
because selecting B now requires including C. Suppose A, B and C account
for 60, 40 and 1 expenditure units respectively in 1388.

| 1388 bundle | 1389 bundle | Reference retained | Missing | Added |
|---|---|---:|---|---|
| A | A | 60% | B (40 units) | None |
| A + B + C | A + BC | 100% | None | C (1 unit) |

Both bundles are internally comparable. Full retention does not make the
expanded bundle an exact match to the request. If a difference cannot be
measured, name it and mark its size unknown.

### Ranking and acceptance

Rank comparable bundles by decreasing expenditure-weighted Jaccard
similarity. Express the requested scope and each alternative in the same
reference-year items. Sum reference-year expenditure once per item.

- Similarity = expenditure in the intersection / expenditure in the union.
- Difference = (missing expenditure + added expenditure) / union expenditure.
- Coverage = expenditure in the intersection / requested expenditure.

Discover comparable bundles independently of tolerance. Show every tied
option, including ties outside the limit. Changing tolerance changes only
acceptance. It leaves the candidates, scores and ranking intact.

In the B + C merge above, change the weights of A, B and C to 50, 50
and 100. Both A and A + B + C score 50% against A + B. Show both at
40% tolerance (neither passes) and 50% tolerance (both pass).

Researchers can set a maximum acceptable difference. Compare the unrounded
difference with that limit for each requested year. A difference equal to
the limit passes. Acceptance does not turn a changed selection into an
exact match. If required weights are unknown or the union has zero
expenditure, report the score as unavailable and do not infer acceptance.

In the example above, adding C ranks first with similarity 100/101 and
difference 1/101 (about 0.9901%). It passes a 1% limit but fails a 0.99%
limit. Dropping B has similarity 60% and passes at a 40% limit.

Behavior when the researcher supplies no threshold remains open. Evaluate
real cases in Step 9 before choosing a default.

## Categories

Resolve a category to its complete set of items in the reference year.
Comparing that category must give the same selections, gaps, alternatives,
scores and acceptance decisions as requesting those items directly. Search
across target category boundaries. Category links explain movements but
cannot establish item equivalence or override the recorded item decisions.

For example, postal category `0811` in 1385 means `081111`, `081112`,
`081113` and `081114`. In 1386 only the first three remain in the
category. Stamped postcards (`081114`) accounted for about 0.11% of its
1385 expenditure. That measures the size of the discontinued item. It
does not establish whether another item absorbed its coverage. If omission
is confirmed, the three-item subset has about 99.89% similarity to the
1385 request. Do not infer the same score for a 1386 reference.
