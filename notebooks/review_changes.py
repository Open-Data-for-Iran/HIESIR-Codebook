import marimo

__generated_with = "0.25.2"
app = marimo.App(width="full", app_title="Review changes")


@app.cell
def _():
    import html
    import sys
    from pathlib import Path

    import marimo as mo
    import polars as pl

    # the repository: this notebook lives in notebooks/
    ROOT = Path(__file__).resolve().parents[1]
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    import review
    from review.widget import DecisionCards

    # the tables a decision is judged against: read once, kept while the notebook runs
    context = review.Context(ROOT)
    return DecisionCards, ROOT, context, html, mo, pl, review


@app.cell
def _(mo):
    mo.md("""
    # Review the changes

    Every change in the codebook is a decision in `curated/`, most of them
    made by an AI model: a change that happened (`confirm` as the code found
    it, `amend`ed, or `add`ed where the code missed it), or `unrelated`, a
    suggestion that is none. A suggestion a change replaces has no row: it is
    listed under *replaces* with that change. Select decisions in the table
    to judge them below, one card each:
    the usage of each side year by year, the items around them before and
    after the change, and the rows as printed. Approve on its card each one
    you agree with, one at a time: its `checked` becomes `true` in
    `curated/3_items/changes.csv` or `curated/4_groups/header_changes.csv`,
    and nothing else in the file changes. *Take back* sets it to `false`
    again. A decision you disagree with stays unapproved; change it in the
    curated file (or ask Claude) and rebuild.
    """)
    return


@app.cell
def _(mo, pl):
    # the approvals made on the cards since the data was read, per kind:
    # key -> checked. Applied over the data where it is shown, so the table
    # is not rebuilt (and its selection kept) after each approval
    decided = {"items": {}, "groups": {}}
    # bumped after every approval, so the progress bar counts again
    get_tally, set_tally = mo.state(0)

    def patched(df, kind):
        d = decided[kind]
        if not d:
            return df
        return df.with_columns(
            checked=pl.when(pl.col("key").is_in(list(d)))
            .then(pl.col("key").replace_strict(d, default=None, return_dtype=pl.Boolean))
            .otherwise(pl.col("checked"))
        )

    return decided, get_tally, patched, set_tally


@app.cell
def _(mo):
    kind = mo.ui.radio(
        options={"Item changes": "items", "Group header changes": "groups"},
        value="Item changes",
        inline=True,
        label="Decisions on",
    )
    # one decision at a time, or several cards side by side
    pick = mo.ui.radio(
        options={"one": "single", "several": "multi"},
        value="one",
        inline=True,
        label="Select",
    )
    # reads the curated file again: the approvals on the cards, and any
    # edit made outside the notebook, show in the table
    refresh = mo.ui.run_button(
        label="Refresh", kind="neutral", tooltip="read curated/ again and rebuild the table"
    )
    return kind, pick, refresh


@app.cell
def _(ROOT, decided, kind, refresh, review):
    refresh.value
    data = review.review_rows(kind.value, ROOT)
    # read again: the approvals made so far are in it
    decided[kind.value].clear()
    return (data,)


@app.cell
def _(mo):
    # decision, type and evidence are filtered in the table itself (the
    # filter on each column); what to review and the order are kept here
    show = mo.ui.dropdown(options=["To review", "Approved", "All"], value="To review", label="Show")
    order = mo.ui.dropdown(
        options=["Riskiest first", "Least confident first", "As in the file"],
        value="Riskiest first",
        label="Order",
    )
    return order, show


@app.cell
def _(data, get_tally, html, kind, mo, patched):
    get_tally()
    _now = patched(data, kind.value)
    done, total = int(_now["checked"].sum()), _now.height
    share = 100 * done / total if total else 0
    mo.Html(
        f"""
        <div class="rv-progress">
          <div class="rv-bar"><span style="width:{share:.1f}%"></span></div>
          <div class="rv-count"><b>{done:,}</b> of {total:,} approved
          <span>· {total - done:,} to review</span></div>
        </div>
        <style>
          .rv-progress {{ color-scheme: light dark; display: flex; align-items: center;
                          gap: 14px; margin: 4px 0 2px; }}
          .rv-bar {{ flex: 1; height: 8px; border-radius: 99px; overflow: hidden;
                     background: light-dark(#E9EEF1, #2A3F54); }}
          .rv-bar span {{ display: block; height: 100%; border-radius: 99px;
                          background: light-dark(#12A19A, #2CC2B7); }}
          .rv-count {{ font-size: .95rem; white-space: nowrap; }}
          .rv-count span {{ color: light-dark(#51606E, #A9B8C4); }}
        </style>
        """
    ) if total else mo.md(html.escape("No decisions."))
    return


@app.cell
def _(kind, mo, order, pick, refresh, show):
    mo.hstack([kind, show, order, pick, refresh], justify="start", gap=1.5, align="end", wrap=True)
    return


@app.cell
def _(data, kind, order, patched, pl, show):
    # the approvals on the cards count when a filter changes, not at once
    view = patched(data, kind.value)
    if show.value == "To review":
        view = view.filter(~pl.col("checked"))
    elif show.value == "Approved":
        view = view.filter(pl.col("checked"))
    if order.value == "Riskiest first":
        # first the decisions the evidence disagrees with: a change kept
        # although it does not fit, or called unrelated although it fits;
        # then the kept ones it cannot tell (too few households, no data) or
        # only partly backs; inside each, the furthest off first (items: from
        # x1; groups: the least of the one header carried by the other)
        kept = pl.col("decision") != "unrelated"
        rank = (
            pl.when(kept & (pl.col("verdict") == "does not fit"))
            .then(0)
            .when(~kept & (pl.col("verdict") == "fits"))
            .then(1)
            .when(kept & pl.col("verdict").is_in(["too few", "no data", "partly"]))
            .then(2)
            .otherwise(3)
        )
        off = (pl.col("ratio").log().abs() if kind.value == "items" else 1 - pl.col("ratio")).fill_null(0)
        view = (
            view.with_columns(_rank=rank, _off=off)
            .sort(["_rank", "_off"], descending=[False, True])
            .drop("_rank", "_off")
        )
    elif order.value == "Least confident first":
        view = view.sort("confidence", nulls_last=True, maintain_order=True)
    return (view,)


@app.cell
def _(kind, mo, pick, pl, view):
    # the evidence: item changes, the households after / before; group header
    # changes, the larger share of the one header carried by the other
    _evidence = [
        pl.concat_str(
            [
                pl.col("verdict"),
                pl.col("ratio").round(2).cast(pl.String)
                if kind.value == "items"
                else ((pl.col("ratio") * 100).round(0).cast(pl.Int64).cast(pl.String) + "%"),
            ],
            separator=" x" if kind.value == "items" else " ",
            ignore_nulls=True,
        ).alias("evidence")
    ]
    table = mo.ui.table(
        view.select(
            "decision",
            "type",
            "detail",
            "year",
            *(["level"] if kind.value == "groups" else []),
            *_evidence,
            pl.col("from_codes").alias("from"),
            "from_label",
            pl.col("to_codes").alias("to"),
            "to_label",
            "replaces",
            "confidence",
            "checked",
            "note",
            "key",
        ),
        selection=pick.value,
        page_size=15,
        show_column_summaries=False,
        label=(
            f"{view.height:,} decisions: "
            + (
                "pick one to judge on its card below "
                if pick.value == "single"
                else "tick the ones to judge, each on its card below "
            )
            + "(the search box finds codes, labels and notes)"
        ),
    )
    table
    return (table,)


@app.cell
def _(
    DecisionCards,
    ROOT,
    context,
    data,
    decided,
    kind,
    mo,
    patched,
    review,
    set_tally,
    table,
):
    # the decision cards of the rows selected: at most six at a time, they carry images
    MAX_CARDS = 6
    _picked = table.value["key"].to_list() if table.value is not None and table.value.height else []
    _now = patched(data, kind.value)
    _rows = _now.filter(_now["key"].is_in(_picked[:MAX_CARDS])).to_dicts()
    _rows.sort(key=lambda r: _picked.index(r["key"]))
    _widget = DecisionCards(cards=[review.detail(context, kind.value, r) for r in _rows])
    _kind = kind.value

    # a card's Approve or Take back: one decision, written at once
    def _decide(change):
        d = change["new"]
        if not d or "key" not in d:
            return
        key, checked = d["key"], bool(d["checked"])
        review.set_checked(_kind, [key], checked, ROOT)
        decided[_kind][key] = checked
        _widget.cards = [c | {"checked": checked} if c["key"] == key else c for c in _widget.cards]
        set_tally(lambda v: v + 1)

    _widget.observe(_decide, names="decision")
    cards = mo.ui.anywidget(_widget)
    _more = len(_picked) - len(_rows)
    mo.vstack(
        [
            cards,
            mo.md(f"*and {_more} more selected: the cards show the first {MAX_CARDS}*")
            if _more > 0
            else mo.md(""),
        ]
    )
    return


@app.cell
def _(mo):
    from hiesir_codebook.linking.compare import YEARS

    search_intro = mo.md("""
    ## Search the questionnaires

    To learn more about a subject while judging: every row printed in the
    questionnaires, items and group headers. Type a code or its start
    (`0631`), Persian words (`جراحی`) or the start of English ones
    (`surg`); every word must match. A row printed alike over several years
    is one row, with its years; select rows to see them as printed, with the
    rows around them, in their first and last year.
    """)
    query = mo.ui.text(placeholder="0631, جراحی, surg …", label="Search", full_width=True)
    _years = [str(y) for y in YEARS]
    year_from = mo.ui.dropdown(options=_years, value=_years[0], label="Years from")
    year_to = mo.ui.dropdown(options=_years, value=_years[-1], label="to")
    with_headers = mo.ui.checkbox(value=True, label="group headers too")
    by_year = mo.ui.checkbox(value=False, label="a row per year")
    return by_year, query, search_intro, with_headers, year_from, year_to


@app.cell
def _(by_year, mo, query, search_intro, with_headers, year_from, year_to):
    mo.vstack(
        [
            search_intro,
            query,
            mo.hstack([year_from, year_to, with_headers, by_year], justify="start", gap=1.5, align="center"),
        ],
        gap=0.75,
    )
    return


@app.cell
def _(by_year, context, mo, pl, query, review, with_headers, year_from, year_to):
    PERIODS = {"month": "last month", "12_months": "last 12 months"}
    _lo, _hi = sorted((int(year_from.value), int(year_to.value)))
    _found = review.search(context, query.value, (_lo, _hi), with_headers.value)
    if _found.height:
        _found = (
            _found.with_columns(
                years=pl.col("year").cast(pl.String), first=pl.col("year"), last=pl.col("year")
            )
            if by_year.value
            else review.collapse(_found)
        ).with_columns(recall=pl.col("recall").replace(PERIODS))
    found_table = (
        mo.ui.table(
            _found.select(
                "years", "code", "label", "under", "recall", "label_en", "kind", "id", "first", "last"
            ),
            selection="multi",
            page_size=15,
            show_column_summaries=False,
            label=f"{_found.height:,} rows printed: select some to see them on the page",
        )
        if _found.height
        else None
    )
    (
        found_table
        if found_table is not None
        else mo.md("*Nothing printed matches.*" if query.value.strip() else "")
    )
    return (found_table,)


@app.cell
def _(context, found_table, html, mo, review):
    # the rows selected as printed, in their first and last year: at most
    # eight images, each a page
    MAX_PRINTED = 8
    _sel = found_table.value.to_dicts() if found_table is not None and found_table.value is not None else []
    _shots = [(r, y) for r in _sel for y in sorted({r["first"], r["last"]})]

    def _shot(r, y):
        img = review.printed(context, r["kind"], y, r["code"], r["id"])
        cap = f"<b><code>{html.escape(r['code'])}</code> · {y}</b>"
        return (
            f'<figure><img src="{img}" alt="{html.escape(r["code"])} as printed in {y}">'
            f'<figcaption>{cap}<span dir="rtl">{html.escape(r["label"])}</span></figcaption></figure>'
            if img
            else f'<div class="qs-none">{cap}: no printed page (data/pdf/)</div>'
        )

    _more = len(_shots) - MAX_PRINTED
    (
        mo.Html(
            '<div class="qs-grid">'
            + "".join(_shot(r, y) for r, y in _shots[:MAX_PRINTED])
            + "</div>"
            + (
                f'<p class="qs-more">and {_more} more pages: the first {MAX_PRINTED} are shown</p>'
                if _more > 0
                else ""
            )
            + """<style>
              .qs-grid { color-scheme: light dark; display: grid; gap: 14px;
                         grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); }
              .qs-grid figure { margin: 0; border: 1px solid light-dark(#E2E8EC, #2A3F54);
                                border-radius: 10px; overflow: hidden; background: #fff; }
              .qs-grid img { display: block; width: 100%; height: auto; }
              .qs-grid figcaption { display: flex; justify-content: space-between; gap: 10px;
                                    font-size: .8rem; padding: 6px 10px;
                                    color: light-dark(#51606E, #A9B8C4);
                                    background: light-dark(#F4F7F8, #1B2E40); }
              .qs-grid figcaption b { font-weight: 600; white-space: nowrap; }
              .qs-grid figcaption span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
              .qs-none, .qs-more { font-size: .85rem; color: light-dark(#51606E, #A9B8C4); }
            </style>"""
        )
        if _shots
        else mo.md("")
    )
    return


@app.cell
def _(ROOT, mo, pl):
    from hiesir_codebook import Codebook

    _cb = Codebook(ROOT / "output" / "5_results")
    _rows = [
        {
            "transition": f"{_event.year - 1} → {_event.year}",
            "status": _event.type,
            "year": _item.year,
            "code": _item.code,
            "label": _item.label_fa,
            "series": _item._row["series_id"],
            "note": _event.note or "",
        }
        for _event in _cb.changes(kind="item", origin="observation")
        for _item in (*_event.before, *_event.after)
    ]
    mo.accordion(
        {
            f"Unlinked item endpoints in the latest build ({len(_rows)})": mo.vstack(
                [
                    mo.md(
                        "These entries have no recorded successor or predecessor. Their coverage "
                        "remains unresolved. If the questionnaires establish a link, add the decision "
                        "to `curated/3_items/changes.csv`, rebuild and review the decision above."
                    ),
                    mo.ui.table(pl.DataFrame(_rows), selection=None),
                ]
            )
        }
    )
    return


if __name__ == "__main__":
    app.run()
