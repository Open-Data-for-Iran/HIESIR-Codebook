from pathlib import Path

import polars as pl
import pytest

from hiesir_codebook import SUPPORTED_YEARS, read_table, results, write_table

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output" / "5_results"


def test_header_span_excludes_gaps_and_rejects_ambiguous_matches():
    headers = pl.DataFrame({"kind": ["header"], "year": ["1391"], "section": ["01"], "code": ["011"]})
    groups = pl.DataFrame(
        {
            "group_id": ["old", "new"],
            "section": ["01", "01"],
            "code": ["011", "011"],
            "first_year": ["1390", "1391"],
            "last_year": ["1392", "1391"],
            "missing_years": ["1391", ""],
        }
    )
    assert results._headers(headers, groups, [1391])["group_id"].to_list() == ["new"]
    with pytest.raises(ValueError, match="1391 header 01 011: in 0 groups"):
        results._headers(headers, groups.head(1), [1391])
    with pytest.raises(ValueError, match="1391 header 01 011: in 2 groups"):
        results._headers(headers, groups.with_columns(missing_years=pl.lit("")), [1391])


def test_series_continuing_across_change_has_no_start_or_end():
    changes = pl.DataFrame({"change_id": ["C1"], "from_series": ["A B"], "to_series": ["B C"]})
    participants = results._participants(changes, "series")
    assert participants["series_id"].to_list() == ["A", "B", "B", "C"]
    series = pl.DataFrame({"series_id": ["C", "B", "A"]})
    alerts = pl.DataFrame(schema={"series_id": pl.String, "alert_id": pl.String})
    assert results._series_events(series, participants, alerts).rows() == [
        ("C", "C1", "", ""),
        ("B", "", "", ""),
        ("A", "", "C1", ""),
    ]


def test_review_matches_sets_without_changing_the_published_order(tmp_path):
    changes = pl.DataFrame(
        {"change_id": ["C1"], "type": ["merged"], "from_series": ["B A"], "to_series": ["C"]}
    )
    decisions = changes.drop("change_id").with_columns(
        from_series=pl.lit("A  B"), agent=pl.lit("editor"), checked=pl.lit("true")
    )
    path = tmp_path / "decisions.csv"
    write_table(decisions, path)
    reviewed = results._attach_review(changes, path, "series")
    assert reviewed.select("from_series", "agent", "checked").row(0) == ("B A", "editor", "true")
    write_table(pl.concat([decisions, decisions.with_columns(from_series=pl.lit("B A"))]), path)
    with pytest.raises(ValueError, match="duplicate decision"):
        results._attach_review(changes, path, "series")


def _labels(path, key, rows):
    write_table(
        pl.DataFrame([{key: k, "label_en": v} for k, v in rows], schema=[key, "label_en", "note", "source"]),
        path,
    )
    return path


def test_every_id_needs_an_english_label(tmp_path):
    path = _labels(tmp_path / "l.csv", "series_id", [("S-1-1383", "Rice"), ("S-2-1383", "")])
    with pytest.raises(ValueError, match="no English label for 1: S-2-1383"):
        results.read_labels(path, "series_id", ["S-1-1383", "S-2-1383"])


def test_a_label_for_a_series_that_is_gone_is_an_error(tmp_path):
    path = _labels(tmp_path / "l.csv", "series_id", [("S-1-1383", "Rice"), ("S-9-1383", "Old")])
    with pytest.raises(ValueError, match="no longer exist: S-9-1383"):
        results.read_labels(path, "series_id", ["S-1-1383"])


def test_two_labels_for_one_id_is_an_error(tmp_path):
    path = _labels(tmp_path / "l.csv", "group_id", [("G-011-1383", "Food"), ("G-011-1383", "Foods")])
    with pytest.raises(ValueError, match="two English labels"):
        results.read_labels(path, "group_id", ["G-011-1383"])


def test_labels_may_have_a_key_of_several_columns(tmp_path):
    path = tmp_path / "l.csv"
    write_table(
        pl.DataFrame(
            [{"section": "10", "label_fa": "آموزش", "label_en": "Education"}],
            schema=["section", "label_fa", "label_en"],
        ),
        path,
    )
    key = ("section", "label_fa")
    assert results.read_labels(path, key, [("10", "آموزش")]) == {("10", "آموزش"): "Education"}
    with pytest.raises(ValueError, match="no English label for 1: 10/آموزش در ماه گذشته"):
        results.read_labels(path, key, [("10", "آموزش"), ("10", "آموزش در ماه گذشته")])


def _notes(path, *rows):
    header = ["years", "section", "note_en", "note_fa"]
    write_table(pl.DataFrame([dict(zip(header, r, strict=True)) for r in rows], schema=header), path)
    return path


PRINTED = [(str(y), s) for y in (1383, 1384, 1385) for s in ("2", "10")]


def test_a_section_note_covers_a_year_or_a_range(tmp_path):
    path = _notes(tmp_path / "n.csv", ("1383", "2", "blank", "سفید"), ("1384-1385", "10", "moved", "رفته"))
    assert results.read_section_notes(path, PRINTED) == {
        ("1383", "2"): ("blank", "سفید"),
        ("1384", "10"): ("moved", "رفته"),
        ("1385", "10"): ("moved", "رفته"),
    }


@pytest.mark.parametrize(
    ("row", "problem"),
    [
        (("1385-1384", "10", "moved", "رفته"), "the range ends before it starts"),
        (("1384–1385", "10", "moved", "رفته"), "years is not a year or a range"),
        (("", "10", "moved", "رفته"), "years is not a year or a range"),
        (("1384", "10", "moved", ""), "a note in one language only"),
        (("1384", "10", "", ""), "a note in neither language"),
        (("1384", "11", "moved", "رفته"), "1384 has no section 11"),
        (("1383-1386", "10", "moved", "رفته"), "1386 has no section 10"),
    ],
)
def test_a_bad_section_note_is_an_error(tmp_path, row, problem):
    path = _notes(tmp_path / "n.csv", row)
    with pytest.raises(ValueError, match=f"n.csv: .*{problem}"):
        results.read_section_notes(path, PRINTED)


def test_two_notes_for_one_section_and_year_is_an_error(tmp_path):
    path = _notes(tmp_path / "n.csv", ("1383-1384", "10", "a", "آ"), ("1384", "10", "b", "ب"))
    with pytest.raises(ValueError, match="1384 section 10 has two notes"):
        results.read_section_notes(path, PRINTED)


def test_every_section_has_an_english_label():
    assert all(r["label_en"] for r in read_table(OUT / "sections.csv").iter_rows(named=True))


def test_every_item_has_one_series_and_group():
    """items.csv is the crosswalk: one row per year and code, each with a
    series and a group at every level, all of which exist."""
    items = read_table(OUT / "items.csv").to_dicts()
    keys = [(r["year"], r["expenditure_code"]) for r in items]
    assert len(keys) == len(set(keys))
    series = {r["series_id"]: r for r in read_table(OUT / "series.csv").iter_rows(named=True)}
    groups = {r["group_id"] for r in read_table(OUT / "groups.csv").iter_rows(named=True)}
    members = read_table(ROOT / "output" / "4_groups" / "members.csv").to_dicts()
    assert len(items) == len(members)
    for r in items:
        s = series[r["series_id"]]
        assert s["expenditure_code"] == r["expenditure_code"] and s["label_en"] == r["label_en"]
        assert int(s["first_year"]) <= int(r["year"]) <= int(s["last_year"])
        assert all(r[f"group_l{n}"] in groups for n in (2, 3) if r[f"group_l{n}"])
        assert r["label_en"]


def test_a_series_starts_and_ends_with_its_changes():
    """starts and ends name the changes on each side of a series (a change
    breaks every series it names)."""
    changes = read_table(OUT / "changes.csv").to_dicts()
    for s in read_table(OUT / "series.csv").iter_rows(named=True):
        sid = s["series_id"]
        into = [
            c["change_id"]
            for c in changes
            if sid in c["to_series"].split() and sid not in c["from_series"].split()
        ]
        onward = [
            c["change_id"]
            for c in changes
            if sid in c["from_series"].split() and sid not in c["to_series"].split()
        ]
        assert (s["starts"].split(), s["ends"].split()) == (into, onward), sid


def test_change_series_is_the_long_form_of_changes():
    long = {
        (r["change_id"], r["side"], r["series_id"])
        for r in read_table(OUT / "change_series.csv").iter_rows(named=True)
    }
    wide = {
        (c["change_id"], side, x)
        for c in read_table(OUT / "changes.csv").iter_rows(named=True)
        for side in ("from", "to")
        for x in c[f"{side}_series"].split()
    }
    assert long == wide


def test_every_header_has_its_group():
    groups = {r["group_id"]: r for r in read_table(OUT / "groups.csv").iter_rows(named=True)}
    for h in read_table(OUT / "headers.csv").iter_rows(named=True):
        g = groups[h["group_id"]]
        assert (g["section"], g["code"]) == (h["section"], h["code"])
        assert int(g["first_year"]) <= int(h["year"]) <= int(g["last_year"])
        assert h["year"] not in g["missing_years"].split()


def test_recall_period():
    assert results.recall_period("سرمایه‌گذاری خانوار در 12 ماه گذشته") == "12_months"
    assert results.recall_period("هزینه‌های خوراکی خانوار در ماه گذشته") == "month"
    assert results.recall_period("هزینه‌های آموزش و تحصیل خانوار") == ""


def test_years_cover_the_codebook():
    years = {int(r["year"]): r for r in read_table(OUT / "years.csv").iter_rows(named=True)}
    covered = [y for y, r in years.items() if r["status"] == "covered"]
    assert covered == SUPPORTED_YEARS
    items = read_table(OUT / "items.csv").to_dicts()
    assert sum(int(years[y]["items"]) for y in covered) == len(items)


def test_results_are_up_to_date(tmp_path):
    """output/5_results/ must match stages 2 to 4 and the English labels in
    curated/; if this fails, run `uv run hiesir-codebook build --no-extract`."""
    results.main(
        corrected=ROOT / "output" / "2_corrected",
        items=ROOT / "output" / "3_items",
        groups=ROOT / "output" / "4_groups",
        curated_corrected=ROOT / "curated" / "2_corrected",
        curated_items=ROOT / "curated" / "3_items",
        curated_groups=ROOT / "curated" / "4_groups",
        curated_results=ROOT / "curated" / "5_results",
        curated_data=ROOT / "curated" / "data",
        data=ROOT / "data",
        out=tmp_path,
    )
    names = sorted(p.name for p in OUT.glob("*.csv"))
    assert names == sorted(p.name for p in tmp_path.glob("*.csv"))
    for name in names:
        assert (tmp_path / name).read_bytes() == (OUT / name).read_bytes(), name


def test_alerts_are_checked_and_reach_their_series(tmp_path):
    from hiesir_codebook.results import read_alerts

    head = "alert_id,year,series,title_en,title_fa,text_en,text_fa,agent,confidence,checked\n"
    good = "A0001,1397,S-1 S-2,t,ت,x,ا,me,0.9,false\n"
    path = tmp_path / "alerts.csv"
    path.write_text(head + good, encoding="utf-8")
    assert [r["alert_id"] for r in read_alerts(path, ["S-1", "S-2"], [1397])] == ["A0001"]
    for bad, why in (
        (good.replace("S-2", "S-9"), "no series S-9"),
        (good.replace(",ت,", ",,"), "no title_fa"),
        (good.replace("1397", "1300"), "year"),
        (good + good, "used twice"),
    ):
        path.write_text(head + bad, encoding="utf-8")
        with pytest.raises(ValueError, match=why):
            read_alerts(path, ["S-1", "S-2"], [1397])
    assert read_alerts(tmp_path / "none.csv", [], [1397]) == []
    # the surgeon fees of 1397 reach every series they concern, the bills included
    root = Path(__file__).resolve().parents[1]
    series = {
        r["series_id"]: r["alerts"]
        for r in read_table(root / "output/5_results/series.csv").iter_rows(named=True)
    }
    assert series["S-063147-1397"] == series["S-063143-1395"] == "A0001"


def test_publication_preserves_evidence_without_precomputed_comparisons():
    files = {p.name for p in OUT.glob("*.csv")}
    assert {"changes.csv", "change_series.csv", "group_header_change_flows.csv"} <= files
    assert not {"bundles.csv", "bundle_series.csv", "bundle_years.csv"} & files
