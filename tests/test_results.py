from pathlib import Path

import pytest

from hiesir_codebook import SUPPORTED_YEARS, csv_io, results

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output" / "5_results"


def _labels(path, key, rows):
    csv_io.write(path, [key, "label_en", "note", "source"], [{key: k, "label_en": v} for k, v in rows])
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
    csv_io.write(
        path,
        ["section", "label_fa", "label_en"],
        [{"section": "10", "label_fa": "آموزش", "label_en": "Education"}],
    )
    key = ("section", "label_fa")
    assert results.read_labels(path, key, [("10", "آموزش")]) == {("10", "آموزش"): "Education"}
    with pytest.raises(ValueError, match="no English label for 1: 10/آموزش در ماه گذشته"):
        results.read_labels(path, key, [("10", "آموزش"), ("10", "آموزش در ماه گذشته")])


def _notes(path, *rows):
    header = ["years", "section", "note_en", "note_fa"]
    csv_io.write(path, header, [dict(zip(header, r, strict=True)) for r in rows])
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
    assert all(r["label_en"] for r in csv_io.read(OUT / "sections.csv"))


def test_every_item_has_one_series_and_group():
    """items.csv is the crosswalk: one row per year and code, each with a
    series and a group at every level, all of which exist."""
    items = csv_io.read(OUT / "items.csv")
    keys = [(r["year"], r["expenditure_code"]) for r in items]
    assert len(keys) == len(set(keys))
    series = {r["series_id"]: r for r in csv_io.read(OUT / "series.csv")}
    groups = {r["group_id"] for r in csv_io.read(OUT / "groups.csv")}
    members = csv_io.read(ROOT / "output" / "4_groups" / "members.csv")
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
    changes = csv_io.read(OUT / "changes.csv")
    for s in csv_io.read(OUT / "series.csv"):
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
    long = {(r["change_id"], r["side"], r["series_id"]) for r in csv_io.read(OUT / "change_series.csv")}
    wide = {
        (c["change_id"], side, x)
        for c in csv_io.read(OUT / "changes.csv")
        for side in ("from", "to")
        for x in c[f"{side}_series"].split()
    }
    assert long == wide


def test_every_header_has_its_group():
    groups = {r["group_id"]: r for r in csv_io.read(OUT / "groups.csv")}
    for h in csv_io.read(OUT / "headers.csv"):
        g = groups[h["group_id"]]
        assert (g["section"], g["code"]) == (h["section"], h["code"])
        assert int(g["first_year"]) <= int(h["year"]) <= int(g["last_year"])
        assert h["year"] not in g["missing_years"].split()


def test_recall_period():
    assert results.recall_period("سرمایه‌گذاری خانوار در 12 ماه گذشته") == "12_months"
    assert results.recall_period("هزینه‌های خوراکی خانوار در ماه گذشته") == "month"
    assert results.recall_period("هزینه‌های آموزش و تحصیل خانوار") == ""


def test_years_cover_the_codebook():
    years = {int(r["year"]): r for r in csv_io.read(OUT / "years.csv")}
    covered = [y for y, r in years.items() if r["status"] == "covered"]
    assert covered == SUPPORTED_YEARS
    items = csv_io.read(OUT / "items.csv")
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
    from hiesir_codebook import csv_io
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
    series = {r["series_id"]: r["alerts"] for r in csv_io.read(root / "output/5_results/series.csv")}
    assert series["S-063147-1397"] == series["S-063143-1395"] == "A0001"


def test_bundles_nest_by_the_changes_that_widen():
    from hiesir_codebook import bundles

    years = {"A": [1], "B": [2, 3], "C": [4], "P": [1, 2], "Q": [1, 2], "M": [3, 4], "X": [3, 4], "Y": [3, 4]}
    code = {k: k.lower() for k in years}
    changes = [
        {"change_id": "C0001", "year": "2", "from_series": "A", "to_series": "B"},
        {"change_id": "C0002", "year": "4", "from_series": "B", "to_series": "C"},
        {"change_id": "C0003", "year": "3", "from_series": "P Q", "to_series": "M"},
    ]
    rows, members, by_year = bundles.build(years, code, changes)
    series = {
        r["bundle_id"]: {m["series_id"] for m in members if m["bundle_id"] == r["bundle_id"]} for r in rows
    }
    got = {frozenset(series[r["bundle_id"]]): (r["level"], r["width"], r["changes"]) for r in rows}
    assert got == {
        # one to one changes carry a bundle on, one code a year
        frozenset("ABC"): ("1", "1", "C0001 C0002"),
        frozenset("P"): ("1", "1", ""),
        frozenset("Q"): ("1", "1", ""),
        frozenset("M"): ("1", "1", ""),
        # a merge adds a level, comparable as a total
        frozenset("PQM"): ("2", "2", "C0003"),
        # an item untouched by any change is a bundle of its own
        frozenset("X"): ("1", "1", ""),
        frozenset("Y"): ("1", "1", ""),
    }
    top = next(r for r in rows if r["level"] == "2")
    assert {r["parent"] for r in rows if series[r["bundle_id"]] <= set("PQM") and r is not top} == {
        top["bundle_id"]
    }
    assert [(r["year"], r["codes"]) for r in by_year if r["bundle_id"] == top["bundle_id"]] == [
        ("1", "p q"),
        ("2", "p q"),
        ("3", "m"),
        ("4", "m"),
    ]
    # a later merge that touches a bundle takes it in whole
    years.update(M=[3], X=[3], Z=[4])
    later = [*changes[2:], {"change_id": "C0004", "year": "4", "from_series": "M X", "to_series": "Z"}]
    rows, members, _ = bundles.build(years, code | {"Z": "z"}, later)
    lv = {r["bundle_id"]: r for r in rows}
    root = next(r for r in rows if not r["parent"] and r["level"] == "3")
    assert {m["series_id"] for m in members if m["bundle_id"] == root["bundle_id"]} == set("PQMXZ")
    assert all(int(lv[r["parent"]]["level"]) > int(r["level"]) for r in rows if r["parent"])


def test_every_series_is_in_one_bundle_of_level_one():
    rows = {r["bundle_id"]: r for r in csv_io.read(OUT / "bundles.csv")}
    members = csv_io.read(OUT / "bundle_series.csv")
    level_one = [m["series_id"] for m in members if rows[m["bundle_id"]]["level"] == "1"]
    series = [s["series_id"] for s in csv_io.read(OUT / "series.csv")]
    assert sorted(level_one) == sorted(series)
    assert all(r["width"] == "1" for r in rows.values() if r["level"] == "1")
    held = {}
    for m in members:
        held.setdefault(m["bundle_id"], set()).add(m["series_id"])
    for bid, r in rows.items():
        assert int(r["series"]) == len(held[bid])
        if r["parent"]:
            assert held[bid] < held[r["parent"]] and int(rows[r["parent"]]["level"]) > int(r["level"])
