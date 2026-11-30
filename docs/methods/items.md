# Matching items across years

`output/3_items/` follows each item through the 1383–1403 questionnaires as a
*series*: one code with one label and one recall period, year after year,
even when it is missing from a year. Whatever happens to an item between two
years (a new label, a new code, another recall period, a merge, a split) is a *change*, and every change ends the series
on its one side and starts those on its other side.

```bash
uv run hiesir-codebook series      # stage 1: output/2_corrected/ -> output/3_items/series.csv
uv run hiesir-codebook changes     # stage 2: series.csv -> output/3_items/changes.csv
```

Matching runs in two stages.

## Stage 1: series

A *series* is one expenditure code with one label and one recall period
(the last month or the last 12 months, printed over its section), followed
from year to year while all three stay the same. The label compared is the normalized one
(the corrected `description`, see [Corrections](corrections.md)), and labels
that differ only in spacing, ZWNJ, punctuation, hamza or digit style count
as the same. Any other label change, a new code, another recall period, or
the code disappearing for more than two questionnaires starts a new series.
A section printed with no recall period (section 10 from 1384) never breaks
one. So every series has one code, one text and one recall period, and every item of every year belongs to exactly one
series. `series.csv` has one row per series: `series_id` (`S-`, code and
first year, e.g. `S-011114-1387`), `section`, `expenditure_code`,
`first_year`, `last_year`, `missing_years`, `recall_period` (`month`,
`12_months`, or empty), `text`.

A label can keep its words and still mean more, or less. An "other X" item
takes in what its siblings stop asking: polo gear and parachutes end in 1385,
so from 1386 «سایر لوازم ورزشی» (093233) covers them too. And an item takes in
what another stops asking: in 1383 dustpans are asked in the kitchenware
054028 and in 055213, from 1384 only in 055213. The text shows it, in the other
item. Such a series is cut by a **break**, one row of
`curated/3_items/breaks.csv` (`series_id`, the series cut; `year`, the first
year after the break; `reason`, `agent`, `confidence`, `checked`); the series
after it has the same code and label and its own id (`S-093233-1386`). A
break that cuts no series is an error.

Normalization decides what counts as the same label: a fold that is more than
how a word is written is a row of `curated/2_corrected/wordings.csv` or
`writing.csv`, and a fold that would join two different things is corrected
there, so the series breaks.

## Stage 2: changes

A change is what happened to an item between two
years. It joins a *set* of earlier series to a *set* of later series, and
the shape gives its `type`:

| `type` | Shape | Example |
|---|---|---|
| `relabeled` | 1 → 1, same code | برنج چمپا و آشی → برنج آشی |
| `recoded` | 1 → 1, new code | شیرینی خشک: 011837 → 011174 (1386) |
| `recall_changed` | 1 → 1, same code and label, another recall period | دیالیز: the last month → the last 12 months (1395) |
| `merged` | n → 1 | باغبانی + سرایداری + میراب → one item (1386); 21-inch + other TVs → all TVs (1390) |
| `split` | 1 → n | خدمات آمبولانس → G / NG (1395) |
| `regrouped` | n → m | added by hand, e.g. the 1395 dental items |

One example of each shape (codes and labels as printed):

<!-- diagram: change-shapes -->

Every change ends the series on its "from" side and starts the series on
its "to" side. For a relabel or a recode (always 1 → 1) the question to
verify is how the item's scope changed; for a change of recall period, only
that it is the same item; for a merge, split or regrouping
it is which series belong on each side. A change breaks every series it
names: those before end before its year, those after start in it, and none is
on both sides. An item that takes in what another drops, its label unchanged,
is cut by a break, and the change names the series after it.

All changes are in one table, `changes.csv`: `change_id` (`C0001`…),
`from_series` and `to_series` (series ids separated by spaces; one each for
`relabeled`, `recoded` and `recall_changed`), `type`, `detail` (for
`relabeled` and `recoded`: `minor`, `label_broadened`, `label_narrowed`,
`label_reworded`, or empty when the label is the same), `recall` (the
recall periods of the two sides where they differ, e.g. `month ->
12_months`; a merge or split can change it too), `year` (of the change),
`score`, `decision`, `confidence`, `note`, and both texts for reading.

A longer recall period catches more households: an item bought once a
year is reported by up to twelve times as many households over the last 12
months as over the last month, one bought every month by about as many. So
where the recall period changes, the household evidence widens its expected
range by the factor (×12, or ÷12 the other way), and the review notebook
draws the households before the change times the factor next to those after
it. The share of expenditure needs no adjustment: `data/code_usage.csv`
already gives every item's expenditure for a year.

The ready-to-cook hamburger shows both at work. Its first label is printed
only in 1383; in 1384 it adds کباب لقمه, a relabel (broadened) that ends
the first series and starts a second. In 1389 the cutlet and steak items
stop and the hamburger label takes them in: a merge ends three series and
starts one. To follow the hamburger from 1383 to 1403, follow the two
changes: the label broadened once, and from 1389 the hamburger alone has
no match in 1388, while the sum of the three does.

<!-- diagram: hamburger -->

All changes are found in one pass, because a merge is found by extending a
relabel. They must agree: a series has at most one 1 → 1 change onward and
one into it, and a series that a merge, split or regrouping ends (or
starts) has no 1 → 1 change onward from it (or into it). The build reports
any breach, and a test fails on it; a stated change with a series on both
sides is an error.

The code finds the relabels within a code, recodings (a series that
ends and a similar one that starts the next year under a new code, in the same
section, or in another section with the same label: رفتگر 056215 → 044418 in
1384), merges
(an ending series whose label lives on in another; a "سایر X" item that
becomes "X" while the rest of its group vanishes), and splits (a new series
whose label was part of an older one; an item asked for all providers that
becomes a G / NG pair).

When a code's new label is unrelated, the code was reused for another
item. That is no change, so nothing goes into `changes.csv`; the {{ code_reuse }}
pairs (for example 053125: انواع آبگرمکن گازی → کولرگازی) are listed in
`reports/code_reuse.csv` for review.

The results (`output/5_results/series.csv`) name, for every series, the
changes that started and ended it (`starts`, `ends`), so a series that
begins out of a merge is not taken for a new item.

## Suggestions and decisions {#who-decides}

The code only suggests; `curated/` states what happened.
`output/3_items/suggested/changes.csv` and
`output/4_groups/suggested/header_changes.csv` list everything the code found,
as it found it, and nothing else: no id, no decision, no note. A suggestion is
named by its two sides, as a curated row is. `output/3_items/changes.csv` and
`output/4_groups/header_changes.csv` hold the results: only the changes a row
of `curated/` states, numbered in order (`C0001`, `GH0001`), with the `note`.
(What groups hold is not decided: the code finds those changes, with a score;
see [Groups](groups.md).)

A row of `curated/3_items/changes.csv` is a statement, read and approved on
its own: "these series were regrouped in 1399", never "reject this
suggestion". Each suggestion is settled one of four ways, and `decision` in
the results says which:

| How | When |
|---|---|
| `confirm` | a row states it as found: same series, type and detail |
| `amend` | a row states it with the same series and another type or detail |
| `add` | a row states a change the code did not find |
| replaced | no row states it, and all its series are in one stated change of the same year: the two relabels of 083115 and 083116 that the 1399 regrouping stands for. It has no row of its own; the review notebook lists it with the change that replaces it |
| `unrelated` | a row of type `unrelated` says the suggestion is no change (خمیر نان, dough, is not مایه خمیر نان, yeast) |

Replaced and unrelated suggestions are not in the results. The code decides
none on its own: a suggestion that nothing settles is reported by the build
as undecided, and the tests fail on it. A header change is a pair of groups,
so none replaces another: every wrong header suggestion has its `unrelated`
row.

A 1 → 1 change whose labels carry the same content words, so only
punctuation, the conjunction (`،` / `و`), word order, spacing, generic words
(`انواع`) or "etc." markers (`و نظایر آن` / `و ...`) differ, is suggested
with the detail `minor` (`جگر، دل، قلوه` → `جگر، دل و قلوه`), and needs its
decision like any other. All are settled: of {{ changes.one_to_one.suggested }}
suggested 1 → 1 changes, {{ changes.one_to_one.confirm }} are confirmed,
{{ changes.one_to_one.amend }} amended and {{ changes.one_to_one.replaced }}
replaced (by a merge or regrouping), and {{ changes.one_to_one.add }} is
added; of {{ changes.many.suggested }} suggested merges, splits and
regroupings, {{ changes.many.confirm }} are confirmed,
{{ changes.many.replaced }} replaced and {{ changes.many.unrelated }}
unrelated, and {{ changes.many.add }} are added.

`curated/3_items/changes.csv` has one row per change, named by its series:

| Column | Meaning |
|---|---|
| `from_series`, `to_series` | the series of each side, ids separated by spaces (one each for `relabeled`, `recoded` and `recall_changed`) |
| `type` | what happened (`relabeled`, `recoded`, `recall_changed`, `merged`, `split`, `regrouped`), or `unrelated`: the code suggested a change between these series, and there is none |
| `detail` | for a 1 → 1 change: how the label changed (`minor`, `label_broadened`, `label_narrowed`, `label_reworded`, or empty) |
| `note` | why |
| `agent` | who decided: the person, or the AI model and its effort |
| `confidence` | how sure the agent is of its judgment, from 0 to 1: its own estimate, not a probability (the review notebook can list the least confident first) |
| `checked` | `true` once a person has checked the decision; `false`: an AI model's decision nobody has checked yet; the review notebook (`notebooks/review_changes.py`) sets it |

## Verification

The 1 → 1 decisions were checked against the code usage table
(`data/code_usage.csv`). The note gives the
households reporting the old code in the year before the change and the new
code in the year of the change, as a ratio relative to the other codes of the
same group, so that survey-wide swings such as 1387 or the 1399 COVID year
cancel out. It also says whether that ratio fits the scope change: a
broadened label should not lose many households, and a narrowed one should
not gain many. Counts under 100 are too few to tell. Where the
label reading was wrong, the row is an `amend`. Dropping a qualifier or an
exclusion (`در منزل`, `ساخت داخل`, `به جز بهمن`) broadens an item, and
adding one (`ذرت` → `ذرت شیرین`) narrows it. The comparison counts words, so
it reads these the other way round.

`changes` computes this evidence for every change on each build and
writes it to `reports/change_evidence.csv`, with the columns
`before_year`, `before`, `after`, `group`, `ratio` and `verdict` (`fits`,
`does not fit`, `too few`, `no data`). It also prints the verdicts of the
changes still to verify. A test checks that the evidence quoted
in the curated notes is still what the code computes.

Merges and splits need a different yardstick, because the table counts
households, not purchases: a household that reported two codes that are
later merged counts once afterwards. So after a merge the count lies between
the largest source and the sum of the sources. Before a split, the source
lies between the largest target and the sum of the targets. The evidence
gives this range (`expected x0.32-1.67`). A sibling code only enters the
group comparison when one series asks it in both years, so a code reused for
another item does not distort it.

What the verification found:

- **Wrong direction.** Dropping a qualifier broadens an item, adding one
  narrows it, and compare reads both the other way round (22 of the {{ changes.one_to_one.amend }}
  amended changes, see above).
- **"Outside the home" items (1386).** 062315, 062321, 062323, 062328 and
  062331 ended when their "at home" twins dropped `در منزل`. These are
  merges, not broadenings: vaccination at home (233 households) plus
  outside (3,520) became one item (3,909).
- **Hospital services (1386).** Each hospital type's seven cost items
  (admin, bed, food, emergency, ambulance, drugs, equipment, 063411–063447)
  became one item (063418/28/38/48). The code had sent the drug items to
  special-disease drugs and the admin items to the urine test.
- **The 1395 health redesign.** Outpatient and inpatient care were
  regrouped and split by provider (G/NG): visits, dental care, radiology,
  lab tests, paramedical services, dialysis and chemotherapy, medical
  devices and inpatient bills. The visits at hospitals (0631, 0633) joined
  the outpatient items. These are `add`ed regroupings. Medicines split into
  with and without a prescription, and addiction treatment by place.
- **New items mistaken for splits.** When the old item held its households
  and the new one is not carved out of it, the split is rejected: bread
  dough (011166) is not the yeast of 011934; children's sportswear (031262)
  and other non-durables (056154) are new.
- **Narrowings that were transfers.** A label that drops a word another
  item lists is a transfer only when the item lost part of what it is, not
  an example on its list: then it is not comparable across the change, and
  the change is `regrouped`. The receiving item breaks there even when its
  label did not change, since it now covers more (a break in
  `curated/3_items/breaks.csv`). In 1384 the metal and plastic kitchenware (054028, 054032)
  left dustpans to 055213 and 055214, the two glue items became `غیر
  تحریری` and left stationery glue to 095422 (both halved), and the
  household staff item 056211 lost gardeners and caretakers, two of its six
  occupations, to 0444. In 1390 the other soft drinks went from 012218
  (now only `یخ`) to 012211, and non-academic science books from 095121
  (now reference books) to 095122; in 1388 the stationery item 095421 gave
  up the calculators it had listed for two years. Where only an example
  left the list and the item is still the same thing, the change stays a
  narrowing and the note says where the word also stands: `ماست موسیر` in
  plain yogurt (1387), `ماهوت‌پاک‌کن` among sponges and scourers (1387),
  the electric shaver among razors and nail tools (1390), `ذغال` in
  firewood (1384), `سرقت` in the home premium (1388). The new catch-all
  054043 `سایر انواع ظروف` was not carved out of 054028. The two "other
  ready chador" items each joined the black chador of their own group
  (1389), not one of them.
- **Found in the review by hand.** Reading every decision again against the
  share of expenditure (which adds up across codes) found two more
  transfers and a missed regrouping. «برنج چمپا و آشی» became «برنج آشی» in
  1387 as Champa rice went to 011115, which names چمپای خوزستان (011114 fell
  from a share of 0.033 to 0.004 as 011115 rose by about as much); in 1395 the bone-setter item 062322 took the injections of 062319
  (36 -> 408 households) and joins the regrouping of paramedical services.
  The household water heaters of 0531, asked only in 1383, went into the
  building installations 33214 and 33418, the only items that name آبگرمکن
  from 1384; the evidence there is the household count alone.
- **Left out of merges.** The tonsil and appendix surgeries (1386),
  hearing-aid repair (1386) and game meat 011219, which went to 011221 (it
  added `شکار`), not to the game birds.
- **Broadenings that were merges.** An item whose label drops an exclusion
  or a qualifier, or adds words, just as another item that those words name
  stops being asked, has absorbed that item: «انواع سیگار ایرانی به جز بهمن»
  plus «سیگار بهمن» became «انواع سیگار ایرانی» (1390), and in 1386 the
  foreign-made toothbrushes, toothpaste and face cream joined the domestic
  ones, filming joined photography, recorded tapes and CDs joined the blank
  ones, and in 1392 outpatient surgery added «کاشت مو» as the hair-transplant
  item of section 12 ended. 21 changes read as broadenings were such merges
  (18 merges and two regroupings of three items into two: the 1390 bicycles,
  and in 1384 the toy bicycles, tricycles and walkers of 093115, whose
  tricycles went to the 16-inch bicycle and whose walkers to the baby gear
  of section 12). The
  household counts agree in every case, and decide two: read as broadenings,
  recorded CDs and 28-inch bicycles would have tripled. Two narrowings were
  splits the same way round: «کرایه تاکسی و سواری داخل شهری» dropped «سواری»
  as «کرایه سواری داخل شهری (مسافرکش شخصی)» started (1385), and the
  electric-blanket item dropped the thermometer and hot-water bottle as
  «تب‌سنج، کیسه آبجوش، کیسه یخ» started (1389). A search of every broadened
  or narrowed change for an item that ended or started beside it, under words
  the label gained or lost, finds no others in its group; the 1384
  regrouping crosses groups and sections, and was found by reading the labels.

Where the counts still do not fit, the note says why, for example: landline
phones declining as mobiles spread; internet cafés closing under COVID in
1399; reports moving between insurance codes; a survey-wide jump with the
label unchanged (125112 in 1384, 127119 in 1387). Three notes leave the
cause open: 053312 halving in 1390, the 1386 public surgery fees halving, and
dialysis and chemotherapy rising from 36 to 207 households in 1395.

The rows follow the series ids, so the rows of one item are together
(`curated/4_groups/header_changes.csv` is kept the same way, by group ids, and a
test checks both). A `relabeled`, `recoded` or `recall_changed` row joins
one series to one; any other is an error. To correct the series of a change,
state the right one: the suggestion it covers is replaced (the "outside the
home" items, where a merge stands for a relabel); a wrong suggestion that
nothing covers gets an `unrelated` row. A row of type `unrelated` whose
suggestion is not found, or a row that names an unknown series (for example
after a label correction merged two series), is reported as stale, and a
suggestion nothing settles as undecided; the tests fail on both until
`curated/` is updated.

## Bundles: a time series across the changes {#bundles}

A **bundle** is a set of series whose total is comparable across their years.
It answers the user's question directly: which codes to add up, each year, to
follow an item as far as the changes allow. Bundles are built from the series
and the changes; nothing is decided here.

- A change with one series on each side (a label, code or recall period
  changed) carries the item on: both series are in the same bundle, one after
  the other. Such a bundle is **level** 1 and follows one code a year. A series
  that no such change touches is a bundle of its own.
- A merge, split or regroup makes a bundle one level up, holding the bundles on
  its two sides: comparable only as their total. Same-year changes that touch
  a common bundle make one bundle. A later change that touches an earlier
  bundle takes it in whole, so bundles nest.

Every series is in one bundle of level 1. A bundle with no `parent` is as far
as the changes reach. `width` is the most series a bundle holds in one year: 1
means follow one code, more means add the codes up. The largest is inpatient
care: six merges in 1386 under the regroup by provider of 1395, 66 series and
38 codes in 1383. For a time series over some years, start at the series'
level 1 bundle and go up until the bundle covers those years.

`5_results/bundles.csv` has one row per bundle (`parent`, `level`, `width`,
`first_year`, `last_year`, the `year` and `changes` that made it, the number
of `series`); `bundle_series.csv` lists every series in a bundle, those of the
bundles inside it included; `bundle_years.csv` gives each bundle's series and
`codes` in each year, the codes to add up.

## When the data and the text disagree {#alerts}

The changes follow the text only. Household counts can prompt a second look
at a label, but never make a change the label does not state. When the counts
show a shift that no label states, it becomes an alert in
`curated/5_results/alerts.csv` instead: written in English and Persian, with
the labels, the numbers and what to compare instead, and shown on every series
it names. `A0001`: in 1397, 063147 and 063148 drop «حق‌الزحمه پرداختی بابت
عمل جراحی» from their label but still say they are paid outside the hospital
bill, so they are only relabeled. Yet their households fell by about three
quarters while the hospital bills (063143, 063144) rose by about as many, so
surgeon fees were very likely reported with the bill from 1397.

## How labels are compared

`compare.py` is used by both stages. Two
descriptions are compared with spacing, ZWNJ, punctuation, hamza and digit
style ignored, then by character similarity (typos, joined words) and by
overlap of content words (scope changes); two words one description writes
as one in the other count as found, however short (`ظرف شویی` / `ظرفشویی`),
while a short word alone is never found inside a longer one (`شیر` is not in
`شیرینی`). The result is one of `same`,
`minor`, `broadened`, `narrowed`, `reworded` or `different`. A `reworded`
pair must still share its head noun, so آبگرمکن گازی → کولرگازی counts as
`different`.

## Collapsing into the residual item

A group can collapse into its
residual item: in 1390 "سایر انواع تلویزیون رنگی داخلی" (other domestic
colour TVs) became "انواع تلویزیون رنگی داخلی" (all of them) while the
21-inch item disappeared. When a "سایر X" item becomes "X" and related items
of its code group vanish that year, they are all merged into the new series
(six cases: TVs and new cars in 1390, collections and surgery fees in 1386).

## Providers

Many health services are asked once per kind of provider:
"(دولتی)" / "(خصوصی)" in 1383–1394, and "G" / "NG" from 1395. G covers
centres owned by the medical universities and NG all other providers,
including social security, the armed forces, private and charity, so NG
covers more than خصوصی did. The qualifier stays in the text but is left out
of the comparison, and a series only continues as an item for the same provider:
دولتی → G, خصوصی → NG. An item asked for all providers that becomes a G/NG
pair is a split (e.g. خدمات آمبولانس in 1395).
