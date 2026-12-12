# Item parts pilot

**Status — paused.** This standalone experiment covers 50 normalized
descriptions across 1,098 annual items. The production build and public API
do not depend on it. The curated files include draft interpretations.
Resume with the [roadmap](../../rodemap.md#paused-pilot--item-parts-and-evidence)
and the reviewer below.

Run `python experiments/parts/build.py` in the project environment. Open
`dist/parts/index.html` in a browser. The build also writes `parts.json` with
source references and `inventory.csv` with one row per normalized Persian
description. The pilot reads the published tables and leaves them unchanged.
Run `python -m pytest experiments/parts` to check the sample.

## Reviewer notebook

Run `uv run marimo run notebooks/review_parts.py` from the repository root.
The [review notebook](../../notebooks/review_parts.py) reads the curated files
directly, so the HTML inspector does not need to be built first. Select a queue,
then up to four rows. The cards show the normalized source, ranges, printed
wording, heading path and any inherited evidence. Local PDFs enable page crops.
Use the search below the cards to check related items and headings.

Select a part to highlight its source fragments. Blue marks an intact qualifier.
Teal marks other shared fragments
and gold marks the remaining words. Ranges are local to each displayed source.

**Approve** writes the selected decision immediately. Wait for **Saved to CSV**.
**Take back** reopens the same card. Progress updates as you work. The table
keeps its selection and shows the status at load until you refresh or change filters.
An approval applies only to its own CSV row. Check the other queues
independently. Leave doubtful decisions open, edit the source CSV and refresh.

## Try the material example

Choose **Descriptions**, set **Show** to **All** and select row **7**.
Switch annual examples using the menu on the card.

- For 1382 / 21328, **Item parts** keeps طبیعی و مصنوعی with each material.
  **Combined** shows چرم طبیعی و مصنوعی برای پوشاک دخترانه و زنانه.
  **Expanded** separates the populations while keeping the qualifier intact.
  Select a phrase such as چرم طبیعی و مصنوعی برای پوشاک دخترانه to see
  the item and heading highlighted separately. The rule supplies برای.
- For 1382 / 21496 the same item wording inherits پسرانه و مردانه.
- For 1383 / 031119 the heading انواع پارچه supplies no population.
  Only the original parts are available.

In **Composition rules**, compare rows **1–3** to review those decisions.
Row **23** illustrates one rule covering 40 school fee items across 20 years.
Approving it accepts the rule for its matches. Each reading describes the same
reported amount. The data cannot tell us how much was spent on each part.

## Try the appliance reference

Select **Descriptions → All → 11** and choose an annual item. The rule
replaces وسایل فوق with a single phrase from the heading. For 1383 / 053139,
the result is لوازم جهت تعمیر وسایل اصلی برقی و غیر برقی (بادوام) and
لوازم جهت نصب وسایل اصلی برقی و غیر برقی (بادوام). Purple marks the replaced
words. Select **Item parts** to see the original text.

Rules 17–19 set `reference_role` to replace the shared unresolved suffix
with the exact heading fragment in `phrase`. For 053311, `possible_reference`
flags the conflict between the heading and the preceding small appliances.

## Editing a reading

1. Copy the exact normalized `label_fa` into
   [parts.csv](../../curated/2_corrected/parts.csv) once. Separate members
   with `|`. The compiler adds a shared prefix and suffix to each member.
   In `برنج@1`, the number selects the first occurrence of a repeated fragment.
   The compiler rejects ambiguous matches. A single good can use its full label
   as its sole member.
2. Use `example_prefix` for a shared word in named examples. For instance,
   `برنج` from `برنج‌های محلی غیر شمالی` combines with `کامفیروزی` to form
   `برنج کامفیروزی`. Both fragments retain their own offsets. The examples
   remain illustrations of the broader term.
   Keep a qualifier intact in `qualifiers`. Set `qualifier_scope` to `all`
   or the exact member expression it modifies. Row 30 applies لاستیکی و پلاستیکی
   to all four footwear types. Row 26 applies (غیرپاستوریزه) only to شیر معمولی.
   Leave both fields empty otherwise. The compiler inserts this span in source
   order before applying heading rules. Only split a modifier when an analytical
   need warrants revisiting the description.
   Put examples, exclusions, residual text and unresolved
   references in their own columns. These describe the reading as a whole.
   Each fragment points into the label. For example, the phrase excluding
   religious celebrations and weddings limits the scope of 1382 item 71541.
   The examples of event expenses do not create additional amounts to sum.
   Use `residual` for unnamed members of the main list, such as سایر انواع برنج
   in row 1. Use `example_residual` for the open end of an illustrative list,
   such as نظایر آن in rows 5 and 6. Both fields can occur in one description.
   Only the main residual can support an inference in this pilot.
3. Assign a `case` in parts.csv to group labels that use the same rules.
   In [composition_rules.csv](../../curated/3_items/composition_rules.csv),
   match that case, the heading level and the exact normalized heading.
   The compiler finds the actual ancestor by group ID in each year. It rejects
   unused rules and multiple matches. Without a match the item stands alone.
   Leave `phrase` blank to cite a heading without adding words. Otherwise
   select the heading fragment in `phrase` and optionally split it with
   `prefix` and pipe-separated `members`. Use `connector` for inserted words
   with no source span. Examples, exclusions and hypotheses
   never generate combinations.
4. Record possible inclusions in
   [part_inferences.csv](../../curated/3_items/part_inferences.csv) only when
   there is a specific source to cite. The two rice hypotheses refer to an
   earlier residual and a later named variety. Neither establishes a historical
   assignment. Mark AI drafts with their agent and `checked=false`.

Offsets are zero-based, end-exclusive Unicode code point indices in each
normalized source, including zero-width non-joiners. Reconstructed spaces
between fragments carry no source span. Printed text is shown separately.

## Reading the survey

The flags in `inventory.csv` are overlapping text searches. For example,
`list` detects a comma or a standalone و, including compounds like کت و شلوار.
Only a curator decides where to split. `annotated` means a textual reading
exists. Composition rules have their own review status.
