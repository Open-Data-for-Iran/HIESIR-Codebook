# Groups across years

The questionnaire prints up to three levels of headers between a section and
its items. In 1403, the hamburger item sits under its section and three headers:

<!-- diagram: header-levels -->

`groups.py` follows the group headers (levels 2–4, above the items) the
way the series follow items:

- A **group** is one header, its section and its code as printed (`0111`,
  `01121, 01122`, `0314 M`), for as long as it is printed, skipping at most
  two questionnaires. A changed label keeps the group; `groups.csv` shows
  the latest. Only a header printed again for something else starts a new
  group: its label changes beyond a minor, broader or narrower wording, and
  none of its items goes on under it, by code or through an item change
  (none does so today; 0631 A, «خدمات پزشکی» → «خدمات بیمارستانی» in
  1395, keeps its group because its surgery items go on through a regrouping). A group is identified by `G-`, its code and first year:
  `G-0111-1383`, `G-01121+01122-1383`, `G-0314M-1389`; a group change by `GL0001`….
- Every item of every year sits under one group per level.
  `4_groups/members.csv` (`year`, `expenditure_code`, `level_2`, `level_3`,
  `level_4`) is the crosswalk for summing items into groups.
- Where the items go tells how groups relate. When an item continues to the
  next year (in its series, or through a change that is not rejected: a
  relabel, a recode, a merge, a split or a regrouping) under another group at the same
  level, the two groups get a group change in `4_groups/changes.csv`:

| Type | Meaning |
|---|---|
| `continued` | the old group ends, the new one starts and takes its items: the same group under another code (`112` → `112 M` in 1397, `01192, 01193` → `01192, 01193, 01194`) |
| `split` | the old group ends and its items go to several new ones (`0314` → `0314 M` and `0314 A` in 1389) |
| `merged` | several old groups end in one new group (`05111`, `05112`, `05113` → `05117` in 1386) |
| `regrouped` | both at once |
| `moved` | items moved between groups printed before and after: a reorganisation, or a wrong item change |

For example, in 1389 the semi-durable clothing group `0313` is printed in two
parts, and the items say which went where (see the `M` and `A` suffixes below):

<!-- diagram: clothing-split -->

The code decides a group change (`decided_by` `code`) when three things hold:
it is not `moved`; the codes are related (one shares a code with the other,
or starts it: `0313` → `0313 M`, `096` → `0961`); and the labels match the
way item changes must: identical, or differing only in spacing, ZWNJ,
punctuation, the conjunction (`،` / `و`), word order, generic words or
"etc." markers (`روغن‌ها و چربی‌ها و کره` → `روغن‌ها، چربی‌ها و کره`). The
others are `open` until a row in `curated/4_groups/changes.csv` decides
them (`from_group`, `to_group`, `decision`, `type`, `note`, `agent`, `checked`; the
decisions of `curated/3_items/changes.csv`). The 1384 split of `هزینه آموزش` into
`هزینه آموزش ابتدایی و پیش دبستانی` and the other levels is one of them:
the codes are related but the labels narrowed. All {{ groups.changes.curated }} such changes are
decided ({{ groups.changes.confirmed }} confirmed; one `split` amended to `continued`, as only one of
its items left for another group; {{ groups.changes.rejected }} rejected: a regrouping joins every
source with every target, so the 1384 baby gear and 16-inch bicycle seemed
to swap groups). Two more `moved` changes came from the
1388–1390 questionnaires, which print the level-2 header `124 M` as
`1241 M`; `curated/2_corrected/corrections.csv` restores the code.
A `moved` change that comes from a wrong item change is fixed in
`curated/3_items/changes.csv`, not here. `items` counts the item series that moved,
`from_items` and `to_items` the items under each group that year, and
`item_series` lists the series.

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
appear. When `M` and `A` groups are first printed, the old group shows up as
a `split` (`0313` → `0313 M` and `0313 A` in 1389).
