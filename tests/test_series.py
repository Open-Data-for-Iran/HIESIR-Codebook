import pytest

from hiesir_codebook.linking.compare import Item
from hiesir_codebook.linking.series import build_series, read_series, write_series

YEARS = [1, 2, 3, 4, 5]


def _items(year, *rows):
    return [Item(year, 1, code, text) for code, text in rows]


DATA = {
    1: _items(1, ("011", "برنج طارم"), ("012", "آبگرمکن گازی"), ("013", "پاکت نامه"), ("014", "سمعک")),
    2: _items(2, ("011", "برنج  طارم،"), ("012", "کولرگازی"), ("013", "پاکت‌نامه و هزینه بسته‌بندی")),
    3: _items(3, ("012", "کولرگازی"), ("013", "پاکت‌نامه و هزینه بسته‌بندی")),
    4: _items(4, ("011", "برنج طارم"), ("012", "کولر گازی")),
    5: _items(5, ("014", "سمعک")),
}


def test_one_code_and_one_label_per_series():
    series = {s.id: s for s in build_series(DATA, max_gap=2)}
    assert series["S-011-1"].years == [1, 2, 4]  # trivial differences, missing in year 3
    assert series["S-012-1"].years == [1]
    assert series["S-012-2"].years == [2, 3, 4]  # "کولرگازی" / "کولر گازی": same label
    assert series["S-013-1"].years == [1]
    assert series["S-013-2"].years == [2, 3]  # broadened label: a new series
    # missing from three questionnaires: more than the gap allows
    assert series["S-014-1"].years == [1]
    assert series["S-014-5"].years == [5]


def test_code_printed_twice_is_refused():
    # the structure check of output/2_corrected/ rules it out; series do not guess
    data = {**DATA, 3: _items(3, ("012", "کولرگازی"), ("012", "کولر آبی"))}
    with pytest.raises(ValueError, match="printed twice"):
        build_series(data)


def test_every_item_in_one_series():
    covered = sorted((y, s.code) for s in build_series(DATA) for y in s.years)
    assert covered == sorted((y, it.code) for y, items in DATA.items() for it in items)


def test_series_round_trip(tmp_path):
    series = build_series(DATA)
    write_series(series, tmp_path / "series.csv", YEARS)
    back = read_series(tmp_path / "series.csv", YEARS)
    assert sorted((s.id, s.code, s.text, s.years) for s in back) == sorted(
        (s.id, s.code, s.text, s.years) for s in series
    )


def test_matched_is_up_to_date(tmp_path):
    """output/3_items/series.csv and changes.csv must match
    output/2_corrected/, and curated/ must decide every change; if this fails,
    run `uv run hiesir-codebook build --no-extract`."""
    from pathlib import Path

    from hiesir_codebook.linking.changes import (
        build_changes,
        conflicts,
        load_decisions,
        undecided,
        write_changes,
        write_suggested,
    )
    from hiesir_codebook.linking.compare import YEARS as ALL_YEARS
    from hiesir_codebook.linking.compare import load_year

    root = Path(__file__).resolve().parents[1]
    matched = root / "output" / "3_items"
    from hiesir_codebook.linking.series import load_breaks

    breaks = load_breaks(root / "curated" / "3_items" / "breaks.csv")
    series = build_series(
        {y: load_year(y, root / "output" / "2_corrected") for y in ALL_YEARS}, breaks=breaks
    )
    write_series(series, tmp_path / "series.csv", ALL_YEARS)
    decisions = load_decisions(root / "curated" / "3_items" / "changes.csv")
    changes, stale = build_changes(series, decisions, ALL_YEARS)
    assert not stale, [str(d) for d in stale]
    assert not conflicts(changes), conflicts(changes)
    # every change is an explicit decision: a suggestion with no row in curated/ fails
    assert not undecided(changes), [f"{r.sources[0].id} -> {r.targets[0].id}" for r in undecided(changes)]
    write_changes(changes, tmp_path / "changes.csv")
    write_suggested(changes, tmp_path / "suggested")
    for name in ("series.csv", "changes.csv", "suggested/changes.csv"):
        assert (tmp_path / name).read_bytes() == (matched / name).read_bytes(), name


def test_recall_period_breaks_a_series():
    data = {
        1: [Item(1, 1, "061", "دیالیز", "month")],
        2: [Item(2, 2, "061", "دیالیز", "12_months")],
        3: [Item(3, 2, "061", "دیالیز", "")],  # no recall printed: never breaks
    }
    series = {s.id: s for s in build_series(data)}
    assert series["S-061-1"].years == [1] and series["S-061-1"].recall == "month"
    assert series["S-061-2"].years == [2, 3] and series["S-061-2"].recall == "12_months"


def test_a_break_cuts_a_series_with_the_same_label():
    from hiesir_codebook.linking.series import build_series

    years = {y: [Item(y, 9, "093233", "سایر لوازم ورزشی", "")] for y in (1, 2, 3)}
    ids = [s.id for s in build_series(years, breaks=[{"series_id": "S-093233-1", "year": "3"}])]
    assert ids == ["S-093233-1", "S-093233-3"]
    with pytest.raises(ValueError, match="cuts no series"):
        build_series(years, breaks=[{"series_id": "S-093233-2", "year": "3"}])


def test_a_change_with_a_series_on_both_sides_is_an_error(tmp_path):
    from hiesir_codebook.linking.changes import load_decisions

    path = tmp_path / "changes.csv"
    path.write_text(
        "from_series,to_series,type,detail,note,agent,confidence,checked\n"
        "S-1 S-2,S-2,merged,,x,me,0.9,true\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match=r"breaks\.csv"):
        load_decisions(path)
