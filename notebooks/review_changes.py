import marimo

__generated_with = "0.25.2"
app = marimo.App(width="full", app_title="Review changes")


@app.cell
def _():
    import html
    from pathlib import Path

    import marimo as mo
    import polars as pl

    from hiesir_codebook.review import VERDICTS, Context, review_rows, set_checked
    from hiesir_codebook.review_widget import DecisionCards

    # the repository: this notebook lives in notebooks/
    ROOT = Path(__file__).resolve().parents[1]
    # the tables a decision is judged against: read once, kept while the notebook runs
    context = Context(ROOT)
    return (
        DecisionCards,
        ROOT,
        VERDICTS,
        context,
        html,
        mo,
        pl,
        review_rows,
        set_checked,
    )


@app.cell
def _(mo):
    mo.md("""
    # Review the changes

    Every change in the codebook is a decision in `curated/`, most of them
    made by an AI model: a change that happened (`confirm` as the code found
    it, `amend`ed, or `add`ed where the code missed it), or `unrelated`, a
    suggestion that is none. A suggestion a change replaces has no row: it is
    listed under *replaces* with that change. Select decisions in the table
    to judge them below:
    the usage of each side year by year, the items around them before and
    after the change, and the rows as printed. Approve the ones you agree
    with: their `checked` becomes `true` in `curated/3_items/changes.csv` or
    `curated/4_groups/header_changes.csv`, and nothing else in the file changes.
    *Take back* sets it to `false` again. A decision you disagree with stays
    unapproved; change it in the curated file (or ask Claude) and rebuild.
    """)
    return


@app.cell
def _(mo):
    # bumped after every write, so the data below is read again
    get_version, set_version = mo.state(0)
    get_message, set_message = mo.state("")
    return get_message, get_version, set_message, set_version


@app.cell
def _(mo):
    kind = mo.ui.radio(
        options={"Item changes": "items", "Group header changes": "groups"},
        value="Item changes",
        inline=True,
        label="Decisions on",
    )
    return (kind,)


@app.cell
def _(ROOT, get_version, kind, review_rows):
    get_version()
    data = review_rows(kind.value, ROOT)
    return (data,)


@app.cell
def _(VERDICTS, data, kind, mo):
    show = mo.ui.dropdown(options=["To review", "Approved", "All"], value="To review", label="Show")
    decisions = mo.ui.multiselect(options=sorted(data["decision"].unique().to_list()), label="Decision")
    types = mo.ui.multiselect(options=sorted(data["type"].unique().to_list()), label="Type")
    present = [v for v in VERDICTS if v and v in set(data["verdict"].to_list())]
    verdicts = mo.ui.multiselect(options=present, label="Evidence")
    order = mo.ui.dropdown(
        options=(["Riskiest first"] if kind.value == "items" else [])
        + ["Least confident first", "As in the file"],
        value="Riskiest first" if kind.value == "items" else "Least confident first",
        label="Order",
    )
    return decisions, order, show, types, verdicts


@app.cell
def _(data, html, mo):
    done, total = int(data["checked"].sum()), data.height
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
def _(decisions, kind, mo, order, show, types, verdicts):
    _controls = [kind, show, decisions, types] + ([verdicts] if kind.value == "items" else []) + [order]
    mo.hstack(_controls, justify="start", gap=1.5, align="end", wrap=True)
    return


@app.cell
def _(data, decisions, order, pl, show, types, verdicts):
    view = data
    if show.value == "To review":
        view = view.filter(~pl.col("checked"))
    elif show.value == "Approved":
        view = view.filter(pl.col("checked"))
    if decisions.value:
        view = view.filter(pl.col("decision").is_in(decisions.value))
    if types.value:
        view = view.filter(pl.col("type").is_in(types.value))
    if verdicts.value:
        view = view.filter(pl.col("verdict").is_in(verdicts.value))
    if order.value == "Riskiest first":
        # first the decisions the household evidence disagrees with: a change
        # kept although it does not fit, or called unrelated although it
        # fits; then the kept ones with too few households to tell; inside
        # each, the furthest from x1 first
        kept = pl.col("decision") != "unrelated"
        rank = (
            pl.when(kept & (pl.col("verdict") == "does not fit"))
            .then(0)
            .when(~kept & (pl.col("verdict") == "fits"))
            .then(1)
            .when(kept & pl.col("verdict").is_in(["too few", "no data"]))
            .then(2)
            .otherwise(3)
        )
        off = pl.col("ratio").log().abs().fill_null(0)
        view = (
            view.with_columns(_rank=rank, _off=off)
            .sort(["_rank", "_off"], descending=[False, True])
            .drop("_rank", "_off")
        )
    elif order.value == "Least confident first":
        view = view.sort("confidence", nulls_last=True, maintain_order=True)
    return (view,)


@app.cell
def _(kind, mo, pl, view):
    _evidence = (
        [
            pl.concat_str(
                [pl.col("verdict"), pl.col("ratio").round(2).cast(pl.String)],
                separator=" x",
                ignore_nulls=True,
            ).alias("evidence")
        ]
        if kind.value == "items"
        else []
    )
    table = mo.ui.table(
        view.select(
            "decision",
            "type",
            "detail",
            "year",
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
        selection="multi",
        page_size=15,
        show_column_summaries=False,
        label=(
            f"{view.height:,} decisions: tick the ones to judge, approve or take back "
            "(the search box finds codes, labels and notes)"
        ),
    )
    table
    return (table,)


@app.cell
def _(mo):
    approve = mo.ui.run_button(label="Approve selected", kind="success")
    take_back = mo.ui.run_button(label="Take back", kind="neutral")
    return approve, take_back


@app.cell
def _(approve, get_message, mo, table, take_back):
    picked = table.value.height if table.value is not None else 0
    mo.vstack(
        [
            mo.hstack(
                [approve, take_back, mo.md(f"{picked} selected")], justify="start", gap=1, align="center"
            ),
            mo.callout(mo.md(get_message()), kind="success") if get_message() else mo.md(""),
        ]
    )
    return


@app.cell
def _(
    ROOT,
    approve,
    kind,
    set_checked,
    set_message,
    set_version,
    table,
    take_back,
):
    if (approve.value or take_back.value) and table.value is not None and table.value.height:
        _keys = table.value["key"].to_list()
        _n = set_checked(kind.value, _keys, bool(approve.value), ROOT)
        _what = "approved" if approve.value else "taken back"
        set_message(f"{_n} of {len(_keys)} decisions {_what} in `curated/` ({len(_keys) - _n} already were).")
        set_version(lambda v: v + 1)
    return


@app.cell
def _(DecisionCards, context, data, kind, mo, table):
    # the decision cards of the rows selected: at most six at a time, they carry images
    MAX_CARDS = 6
    _picked = table.value["key"].to_list() if table.value is not None and table.value.height else []
    _rows = data.filter(data["key"].is_in(_picked[:MAX_CARDS])).to_dicts()
    _rows.sort(key=lambda r: _picked.index(r["key"]))
    cards = mo.ui.anywidget(DecisionCards(cards=[context.detail(kind.value, r) for r in _rows]))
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


if __name__ == "__main__":
    app.run()
