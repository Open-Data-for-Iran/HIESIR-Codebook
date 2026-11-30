# Groups across years

The questionnaire prints up to three levels of headers between a section and
its items. In 1403, the hamburger item sits under its section and three headers:

<!-- diagram: header-levels -->

`groups.py` follows the group headers (levels 2–4, above the items) the
way the series follow items, as nodes and edges:

- A **group** is one header, with its section, its code as printed (`0111`,
  `01121, 01122`, `0314 M`) and its label, for as long as the series under it
  (at any depth) stay the same. Any change starts a new group: a series that
  joins or leaves, a series that ends and goes on as another (a relabeled
  item), or a new label. A header is followed by its code, skipping at most two
  questionnaires, so one printed header is several groups in a row: `0313` is
  `G-0313-1383` and `G-0313-1384`. A group is identified by `G-`, its code and
  first year: `G-0111-1383`, `G-01121+01122-1383`, `G-0314M-1389`. There are
  {{ groups.total }}.
- Every item of every year sits under one group per level.
  `4_groups/members.csv` (`year`, `expenditure_code`, `level_2`, `level_3`,
  `level_4`) is the crosswalk for summing items into groups.
- **Made headers.** The questionnaire prints a level-4 header only where it
  divides a level-3 group. A header's code lists the five-digit (level 4) or
  four-digit (level 3) prefixes of its items, as all but a handful of the
  printed ones do (those are misprints, corrected in [stage 2](corrections.md)). So where a header has items right under it and no
  header below, the levels below are made by that rule: under `0721`
  (spare parts and accessories), level 4 is `07211, 07212, 07213, 07214`, with
  the label of `0721`; there are {{ groups.made }} made groups. A made group has `printed` false in `groups.csv` (or the years it is
  printed, where it is printed in some years only), and every item with a
  six-digit code has a group at every level, whose code says its level. The
  investments of section 14, five-digit items in a scheme one digit shorter,
  print no level 4 in any year and get none. `2_corrected` and the results'
  `headers.csv` stay as printed.

Two kinds of change join the groups.

## Content changes

Where an item goes on to the next year (in its series, or through a stated
item change: a relabel, a recode, a merge, a split or a regrouping) under
another group at the same level, the two groups are joined by a content
change in `4_groups/changes.csv` (`GC0001`…). The code finds them all; no one
decides them. The shape gives the type:

| Type | Meaning |
|---|---|
| `continued` | one group goes on as one group |
| `split` | one group goes on in several (`0314` → `0314 M` and `0314 A` in 1389) |
| `merged` | several groups go on in one (`05111`, `05112`, `05113` → `05117` in 1386) |
| `regrouped` | both at once |

Each has a `score`, how compatible the two groups are: the expenditure share
of the series carried from one to the other, over the share of every series of
both, each side in its own year (`data/code_usage.csv`). A series is carried
when it is on both sides, or goes on through an item change that starts in the
one group and ends in the other: a relabel or recode, or a merge, split or
regrouping all of whose series are in the two groups. 1 means every series is
carried (a score is at most 0.999 otherwise). Of the {{ groups.changes.total }}
content changes, {{ groups.changes.score_1 }} have score 1,
{{ groups.changes.score_95 }} at least 0.95, {{ groups.changes.score_50 }}
at least 0.5 and {{ groups.changes.score_low }} less: mostly the small part of a
split, such as the one item of `0313` that went to section 13 in 1389:

<!-- diagram: clothing-split -->

`items` counts the item series that went from one group to the other,
`from_items` and `to_items` the items under each group that year, and
`item_series` lists the series.

## Header changes

The header itself changes too: its label, its code, or how many headers there
are. These are stated in `curated/4_groups/header_changes.csv`, as item changes
are, one row per change (`from_group`, `to_group`: the groups of each side,
space-separated, as an item merge lists its series; `type`, `detail`, `note`, `agent`, `confidence`,
`checked`), or with type `unrelated` that a suggestion is none. The code
suggests them (`4_groups/suggested/header_changes.csv`):

| Type | Meaning |
|---|---|
| `relabeled` | the same code goes on under a new label; `detail` says how: `label_broadened`, `label_narrowed`, `label_reworded`, `minor` |
| `recoded` | one header ends, another starts the same year and takes its items (`112` → `112 M` in 1397) |
| `split` | one header ends and several start the same year, its items divided among them (`0313` → `0313 M` and `0313 A` in 1389; the one education header `101, 102, 103, 104` of 1383 → `101`, `102`, `103` and `104` in 1384) |
| `merged` | several headers end and one starts the same year with their items (`05111`, `05112`, `05113` → `05117` in 1386) |
| `regrouped` | several end and several start, items going across (`1251 M`, `1251 A`, `1253`, `1255 M`, `1255 A` → `1251`, `1253`, `1255` in 1384) |

A split, merge or regrouping is one change with all its headers, so its card
sums each side: the education header of 1383 goes on whole as the four of
1384. Only a relabel or a recode says how the label changed (`detail`).

A label that differs only in how it is written is no change: it is settled in
`curated/2_corrected/` (`writing.csv`, `labels.csv`), as item labels are. All
{{ groups.header_changes.suggested }} suggested header changes are settled
({{ groups.header_changes.confirm }} confirmed,
{{ groups.header_changes.amend }} amended): {{ groups.header_changes.split }}
split, {{ groups.header_changes.merged }} merged, {{ groups.header_changes.regrouped }}
regrouped, {{ groups.header_changes.recoded }} recoded and
{{ groups.header_changes.relabeled }} relabeled; six of the
relabels only drop a marker, «(خدمت)» (services) or «(کم دوام)» (semi-durable),
in 1384 or 1387. The results are in `4_groups/header_changes.csv` (`GH0001`…).

## The `M` and `A` suffixes

The suffixes mark a COICOP group whose items are divided
between the two recall periods: `M` in sections 1–12 (expenditure "in the
past month") and `A` in section 13 (purchases "in the past 12 months"). In
every year from 1383 to 1403, a group code printed in both parts carries `M`
in the first and `A` in the second, and a group asked in only one part has no
suffix. A few suffixed groups have no partner in the other part: `044 M`
(1384), `063 A` / `0631 A` (1395) and `112 M` /
`1120 M` (1397 on).
The suffix does not mark durability. Both `0313 M` and `0313 A` are labelled
کم‌دوام (semi-durable), and the `A` side also holds services such as
driving lessons (`072414`) and nursery fees (`124113`). It holds the
expenses households make rarely and remember over a year. The questionnaires
print no legend for the letters, so this reading comes from where the codes
appear. When `M` and `A` groups are first printed, the old header is
`split` into both, and so is its content (`0313` → `0313 M` and `0313 A` in
1389).
