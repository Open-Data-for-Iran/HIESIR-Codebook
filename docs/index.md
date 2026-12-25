# HIESIR Codebook

The expenditure items of the Household Income and Expenditure Survey of Iran (HIES)
questionnaires, 1382–1404, extracted from the PDF forms and corrected.
From 1383 onward you can follow an item as its code or wording changes.
The 655 items from 1382 use the earlier 3+2 digit classification. You can
search and browse them separately. No crosswalk to 1383 has been established.

<!-- changes-heatmap -->

[Open the explorer :material-magnify:](explorer.md){ .md-button .md-button--primary }

## What do you want to do?

<div class="grid cards" markdown>

-   :material-magnify: **Look up an item**

    ---

    Search a code (`011114`, or the raw data's `11114`) or Persian text and see
    the years it was asked, its code and label changes, and whether it is
    comparable across years. Or browse a section or group and its items.

    [Explorer](explorer.md)

-   :material-calendar-range: **See what a year changed**

    ---

    New, dropped, recoded, merged and split items for each questionnaire, with
    the big redesigns of 1386, 1390 and 1395 at a glance.

    [Changes by year](explorer.md#year=1386)

-   :material-table: **Use the data**

    ---

    The corrected questionnaires and the matched tables as CSV, the columns,
    and how to join them with the raw data without losing leading zeros.

    [Data files](data.md)

-   :material-microscope: **Check the method**

    ---

    How printing errors were corrected, how items are linked across years,
    and how each change was verified against household counts.

    [Methods](methods/index.md)

</div>

## At a glance

| | |
|---|---|
| Questionnaires | {{ questionnaires.years }} years: 1382–1404 (1363–1381 are scans) |
| Items | {{ series.total }} series: one code with one label and one recall period, followed while all stay the same |
| Changes between them | {{ changes.one_to_one.kept }} relabels and recodes and {{ changes.many.kept }} merges, splits and regroupings; every one an explicit decision |
| Alerts | {{ alerts.total }}: what to know before comparing series across a year, though the questionnaire's text does not show it; read them first ([data files](data.md#results)) |
| Corrections | {{ corrections.total }} fixes to the printed questionnaires, plus spelling and punctuation across all years |

## How it is made

<!-- diagram: pipeline -->

Every deviation from the print, and every matching decision a person made, is
one row in `curated/` with its reason (the dashed inputs above); everything
else is generated. See [Contributing](contributing.md) to rebuild it or
propose a fix.
