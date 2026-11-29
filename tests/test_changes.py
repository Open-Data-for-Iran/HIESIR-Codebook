from hiesir_codebook.linking.changes import Decision, apply_decisions, code_reuse, definite, find_changes
from hiesir_codebook.linking.compare import Item
from hiesir_codebook.linking.series import build_series

YEARS = [1, 2, 3]


def _items(year, *rows, section=1):
    return [Item(year, section, code, text) for code, text in rows]


def _find(data, years=YEARS):
    series = build_series(data)
    rels = find_changes(series, years)
    shape = {
        (" ".join(sorted(c.id for c in r.sources)), " ".join(sorted(c.id for c in r.targets))): r
        for r in rels
    }
    return series, rels, shape


def test_definite_changes():
    assert definite("جگر، دل، قلوه", "جگر، دل و قلوه")  # comma / و
    assert definite("کنسرو مرغ و نظایر آن", "کنسرو مرغ و ...")  # "etc." written two ways
    assert definite("شیر پاستوریزه", "انواع شیر پاستوریزه")  # generic word
    assert definite("کفش (غیر ماشینی)", "کفش (غیرماشینی)")  # spacing
    assert not definite("گردو، بادام", "آن")  # content changed
    assert not definite("ماست مخلوط و ماست کیسه‌ای", "ماست مخلوط")  # scope narrowed
    assert not definite("ویزیت روانپزشک G", "ویزیت روانپزشک NG")  # another provider


def test_same_code_and_code_reuse():
    data = {
        1: _items(1, ("011", "هلو، شلیل، شفتالو"), ("012", "پاکت نامه"), ("013", "آبگرمکن گازی")),
        2: _items(
            2, ("011", "هلو، شلیل و شفتالو"), ("012", "پاکت‌نامه و هزینه بسته‌بندی"), ("013", "کولرگازی")
        ),
    }
    series, _, shape = _find(data, [1, 2])
    r = shape[("I-011-1", "I-011-2")]
    assert (r.type, r.detail) == ("relabeled", "minor")  # the same content words
    r = shape[("I-012-1", "I-012-2")]
    assert (r.type, r.detail) == ("relabeled", "label_broadened")
    assert all(not r.decision and not r.final for r in shape.values())  # the code decides none
    assert ("I-013-1", "I-013-2") not in shape  # a reused code is no change
    assert [(a.id, b.id) for a, b, _ in code_reuse(series, [1, 2])] == [("I-013-1", "I-013-2")]


def test_recoded():
    data = {1: _items(1, ("021", "میز و صندلی")), 2: _items(2, ("022", "میز و صندلی"))}
    _, _, shape = _find(data, [1, 2])
    r = shape[("I-021-1", "I-022-2")]
    assert (r.type, r.detail, r.decision) == ("recoded", "", "")


def test_merged_and_split():
    data = {
        1: _items(
            1,
            ("031", "هزینه باغبانی"),
            ("032", "هزینه سرایداری"),
            ("041", "جوش شیرین، وانیل و مایه خمیر نان"),
            ("051", "خدمات آمبولانس"),
        ),
        2: _items(
            2,
            ("031", "هزینه باغبانی، سرایداری و میراب"),
            ("041", "جوش شیرین، وانیل و مایه خمیر نان"),
            ("042", "خمیر نان"),
            ("052", "خدمات آمبولانس G"),
            ("053", "خدمات آمبولانس NG"),
        ),
    }
    _, _, shape = _find(data, [1, 2])
    assert shape[("I-031-1 I-032-1", "I-031-2")].type == "merged"
    # the source goes on with its label unchanged, so it is also a target
    assert shape[("I-041-1", "I-041-1 I-042-2")].type == "split"
    assert shape[("I-041-1", "I-041-1 I-042-2")].year == 2
    assert shape[("I-051-1", "I-052-2 I-053-2")].type == "split"  # public / private pair
    assert all(not r.decision for r in shape.values())


def test_collapsed_group():
    # 1390: 21-inch TVs + other TVs -> all TVs
    data = {
        1: _items(
            1,
            ("01112", "انواع تلویزیون 21 اینچ رنگی تولید داخل"),
            ("01114", "سایر انواع تلویزیون رنگی داخلی"),
        ),
        2: _items(2, ("01128", "انواع تلویزیون رنگی داخلی")),
    }
    _, _, shape = _find(data, [1, 2])
    assert shape[("I-01112-1 I-01114-1", "I-01128-2")].type == "merged"


def test_decisions():
    data = {
        1: _items(
            1,
            ("012", "پاکت نامه"),
            ("013", "آبگرمکن گازی"),
            ("014", "ویزیت دندانپزشک"),
            ("015", "کشیدن دندان"),
        ),
        2: _items(
            2,
            ("012", "پاکت‌نامه و هزینه بسته‌بندی"),
            ("013", "کولرگازی"),
            ("016", "ویزیت و کشیدن دندان G"),
            ("017", "ویزیت و کشیدن دندان NG"),
        ),
    }
    series = build_series(data)
    rels = find_changes(series, [1, 2])
    f = frozenset
    # a row states what happened; how it relates to the suggestions is derived
    decisions = [
        Decision(f({"I-012-1"}), f({"I-012-2"}), "relabeled", "label_broadened", "checked"),
        Decision(f({"I-013-1"}), f({"I-013-2"}), "relabeled", "label_reworded", "code reuse misjudged"),
        Decision(f({"I-014-1", "I-015-1"}), f({"I-016-2", "I-017-2"}), "regrouped", "", "1395 dental"),
        Decision(f({"I-012-1"}), f({"I-999-1"}), "unrelated", "", "no such suggestion"),
    ]
    rels, stale = apply_decisions(rels, decisions, series)
    got = {r.key: (r.type, r.detail, r.decision, r.final) for r in rels}
    assert got[(f({"I-012-1"}), f({"I-012-2"}))] == ("relabeled", "label_broadened", "confirm", True)
    assert got[(f({"I-013-1"}), f({"I-013-2"}))] == ("relabeled", "label_reworded", "add", True)
    assert got[(f({"I-014-1", "I-015-1"}), f({"I-016-2", "I-017-2"}))] == ("regrouped", "", "add", True)
    assert [str(d) for d in stale] == ["I-012-1 -> I-999-1 unrelated"]


def test_a_stated_change_replaces_the_suggestions_inside_it():
    """083115 / 083116 in 1399: two relabels found, one regrouping stated;
    the relabels need no rows of their own.  A suggestion with a series
    outside the stated change is not replaced: it needs its own row."""
    from hiesir_codebook.linking.series import Series

    series = [
        Series("A-1", 1, "011", "اینترنت داخل منزل", [1]),
        Series("A-2", 1, "011", "اینترنت و بسته‌های اینترنت", [2]),
        Series("B-1", 1, "012", "اینترنت خارج از منزل", [1]),
        Series("B-2", 1, "012", "اینترنت خارج از منزل مانند کافی نت", [2]),
    ]
    f = frozenset
    stated = Decision(f({"A-1", "B-1"}), f({"A-2", "B-2"}), "regrouped", "", "mobile packages moved")
    rels, stale = apply_decisions(find_changes(series, [1, 2]), [stated], series)
    by = {r.key: r for r in rels}
    regroup = by[(f({"A-1", "B-1"}), f({"A-2", "B-2"}))]
    assert (regroup.decision, stale) == ("add", [])
    for k in ((f({"A-1"}), f({"A-2"})), (f({"B-1"}), f({"B-2"}))):
        assert (by[k].decision, by[k].replaced_by, by[k].final) == ("replaced", [regroup], False)
    # only A is stated: B's relabel is not inside it and stays undecided
    only_a = Decision(f({"A-1"}), f({"A-2"}), "relabeled", "label_broadened", "x")
    rels, _ = apply_decisions(find_changes(series, [1, 2]), [only_a], series)
    assert [r.key for r in rels if not r.decision] == [(f({"B-1"}), f({"B-2"}))]


def test_change_decision():
    data = {1: _items(1, ("012", "پاکت نامه")), 2: _items(2, ("012", "پاکت‌نامه و هزینه بسته‌بندی"))}
    series = build_series(data)
    f = frozenset
    rels, stale = apply_decisions(
        find_changes(series, [1, 2]),
        [Decision(f({"I-012-1"}), f({"I-012-2"}), "relabeled", "minor", "only packaging added")],
        series,
    )
    (r,) = rels
    assert (r.type, r.detail, r.decision, r.final, stale) == ("relabeled", "minor", "amend", True, [])


def _rel(src_codes, tgt_codes, detail, year=3):
    from hiesir_codebook.linking.series import Series

    sources = [Series(f"{c}-1", 1, c, "x", [1, 2]) for c in src_codes]
    targets = [Series(f"{c}-3", 1, c, "y", [3]) for c in tgt_codes]
    from hiesir_codebook.linking.changes import Change

    return Change(sources, targets, "relabeled", detail, at=year)


# {year: {code: households}}: siblings 011112/011113 double from year 2 to 3
OCC = {
    2: {11111: 400, 11112: 100, 11113: 100, 21111: 500},
    3: {11111: 410, 11112: 200, 11113: 200, 21111: 1000, 21112: 900},
}


def test_evidence_relative_to_group():
    from hiesir_codebook.linking.changes import evidence

    e = evidence(_rel(["011111"], ["011111"], "label_broadened"), OCC)
    assert (e.before_year, e.before, e.after, e.group) == (2, 400, 410, 2.0)
    assert str(e) == "households 2: 400 -> 3: 410, x0.51 relative to the group (x2.0); does not fit"
    # flat while the group doubled: half its share, too little for a broadening
    assert e.ratio == 0.51 and e.verdict == "does not fit"
    assert evidence(_rel(["011111"], ["011111"], "label_narrowed"), OCC).verdict == "fits"


def test_evidence_merge_and_missing_year():
    from hiesir_codebook.linking.changes import evidence

    # group 0211 has no other code: plain ratio of the sums
    e = evidence(_rel(["021111"], ["021111", "021112"], ""), OCC)
    assert (e.before, e.after, e.group, e.ratio) == (500, 1900, None, 3.8)
    assert e.verdict == "does not fit"
    assert evidence(_rel(["011111"], ["011111"], "", year=5), OCC) is None
    small = {2: {11111: 10}, 3: {11111: 40}}
    assert evidence(_rel(["011111"], ["011111"], "minor"), small).verdict == "too few"


def test_curated_notes_match_evidence():
    """The household evidence quoted in the curated decision notes is what
    the code computes now."""
    from pathlib import Path

    import pytest

    from hiesir_codebook.linking.changes import build_changes, evidence, load_decisions
    from hiesir_codebook.linking.series import read_series
    from hiesir_codebook.usage import load_occurrence

    root = Path(__file__).resolve().parents[1]
    path = root / "data" / "code_usage.csv"
    if not path.exists():
        pytest.skip(f"no {path.name} in data/ (not in git)")
    from hiesir_codebook.linking.compare import YEARS as SURVEY_YEARS

    occ = {y: v for y, v in load_occurrence(path).items() if y in SURVEY_YEARS}  # as changes reads it
    series = read_series(root / "output" / "3_items" / "series.csv")
    curated = root / "curated" / "3_items"
    decisions = load_decisions(curated / "changes.csv")
    changes, _ = build_changes(series, decisions)
    checked = 0
    for r in changes:
        if r.decision and "households" in r.note:
            e = evidence(r, occ, series)
            assert e is not None and str(e) in r.note, r.id
            checked += 1
    assert checked > 200


def test_evidence_merge_counts_households_once():
    from hiesir_codebook.linking.changes import evidence

    # tyres: the same households buy outer and inner tyres, so the merged code
    # has far fewer households than the sum of the two
    occ = {2: {21111: 3500, 21112: 3900}, 3: {21111: 4700}}
    e = evidence(_rel(["021111", "021112"], ["021111"], ""), occ)
    assert e.expected == (0.32, 1.67) and e.ratio == 0.64 and e.verdict == "fits"
    assert str(e).endswith("x0.64 (expected x0.32-1.67); fits")
    # a split: the targets may add up to more than the source, but neither may outgrow it
    occ = {2: {21111: 1000}, 3: {21112: 700, 21113: 600}}
    e = evidence(_rel(["021111"], ["021112", "021113"], ""), occ)
    assert e.expected == (0.6, 3.1) and e.verdict == "fits"


def test_evidence_ignores_reused_sibling_codes():
    from hiesir_codebook.linking.changes import evidence
    from hiesir_codebook.linking.series import Series

    # 011112 and 011113 tripled because their codes were reused for other items in year 3
    occ = {2: {11111: 400, 11112: 100, 11113: 100}, 3: {11111: 400, 11112: 300, 11113: 300}}
    r = _rel(["011111"], ["011111"], "minor")
    assert evidence(r, occ).verdict == "does not fit"
    series = [Series("011112-1", 1, "011112", "a", [1, 2]), Series("011112-3", 1, "011112", "b", [3])]
    e = evidence(r, occ, series)
    assert e.group is None and e.ratio == 1.0 and e.verdict == "fits"


def test_decisions_of_every_kind_in_one_file(tmp_path):
    import pytest

    from hiesir_codebook.linking.changes import load_decisions

    head = "from_series,to_series,type,detail,note\n"
    decisions_csv = tmp_path / "changes.csv"
    decisions_csv.write_text(
        head + "011-1,011-3,relabeled,minor,x\n011-1 012-1,011-3,merged,,x\n011-1,014-3,unrelated,,x\n",
        encoding="utf-8",
    )
    one, merge, none = load_decisions(decisions_csv)
    assert (one.from_series, one.to_series, one.detail) == ({"011-1"}, {"011-3"}, "minor")
    assert (merge.from_series, merge.type) == ({"011-1", "012-1"}, "merged")
    assert none.unrelated
    decisions_csv.write_text(head + "011-1 012-1,011-3,relabeled,,x\n", encoding="utf-8")
    with pytest.raises(ValueError, match="one series to one series"):
        load_decisions(decisions_csv)
    decisions_csv.write_text(head + "011-1,011-3,moved,,x\n", encoding="utf-8")
    with pytest.raises(ValueError, match="is none of"):
        load_decisions(decisions_csv)
    decisions_csv.write_text(head + "011-1,011-3,unrelated,minor,x\n", encoding="utf-8")
    with pytest.raises(ValueError, match="no detail"):
        load_decisions(decisions_csv)


def test_curated_decisions_in_order():
    """In curated/, the rows follow the ids they state a change between, so
    the rows of one item are together."""
    from pathlib import Path

    from hiesir_codebook import csv_io
    from hiesir_codebook.linking.changes import decision_order

    root = Path(__file__).resolve().parents[1] / "curated"
    for path, key in (
        (root / "3_items" / "changes.csv", ("from_series", "to_series")),
        (root / "4_groups" / "changes.csv", ("from_group", "to_group")),
    ):
        rows = csv_io.read(path)
        assert rows == decision_order(rows, key), f"{path}: rows out of order"


def test_suggestions_apart_from_results(tmp_path):
    from hiesir_codebook import csv_io
    from hiesir_codebook.linking.changes import (
        Decision,
        build_changes,
        undecided,
        write_changes,
        write_suggested,
    )
    from hiesir_codebook.linking.series import Series

    series = [
        Series("011-1", 1, "011", "برنج طارم", [1]),
        Series("011-2", 1, "011", "برنج طارم و هاشمی", [2]),
        Series("012-1", 1, "012", "نان لواش", [1]),
        Series("012-2", 1, "012", "نان لواش و تافتون", [2]),
        Series("013-1", 1, "013", "پنیر", [1]),
        Series("013-2", 1, "013", "پنیر محلی و پاستوریزه", [2]),
    ]
    # 011: another detail than found (amend); 012: none (unrelated); 013 undecided
    decisions = [
        Decision(frozenset({"011-1"}), frozenset({"011-2"}), "relabeled", "", "why"),
        Decision(frozenset({"012-1"}), frozenset({"012-2"}), "unrelated", "", "why"),
    ]
    changes, stale = build_changes(series, decisions, [1, 2])
    assert not stale
    write_changes(changes, tmp_path / "changes.csv")
    write_suggested(changes, tmp_path / "suggested")
    final = csv_io.read(tmp_path / "changes.csv")
    found = csv_io.read(tmp_path / "suggested" / "changes.csv")
    # the results: only what curated/ states, numbered, with its detail and how it relates to the suggestion
    assert [(r["change_id"], r["from_series"], r["decision"], r["detail"]) for r in final] == [
        ("L0001", "011-1", "amend", "")
    ]
    # the suggestions: everything the code found, as found, and nothing of the decisions
    assert [(r["from_series"], r["detail"]) for r in found] == [
        ("011-1", "label_broadened"),
        ("012-1", "label_broadened"),
        ("013-1", "label_broadened"),
    ]
    assert not {"change_id", "decision", "note", "decided_by", "verified"} & set(found[0])
    assert [" ".join(c.id for c in r.sources) for r in undecided(changes)] == ["013-1"]


def test_conflicts_between_one_to_one_changes():
    from hiesir_codebook.linking.changes import Change, conflicts
    from hiesir_codebook.linking.series import Series

    a, b, c = (Series(i, 1, i[:3], "x", [y]) for i, y in (("011-1", 1), ("012-1", 1), ("011-2", 2)))
    relabel = Change([a], [c], "relabeled", id="L0001")
    merge = Change([a, b], [c], "merged", id="L0002")
    assert relabel.is_one_to_one and not merge.is_one_to_one
    # a ends in the merge yet continues; c starts in it yet continues a
    assert len(conflicts([relabel, merge])) == 2
    relabel.decision = "replaced"
    assert conflicts([relabel, merge]) == []
    # a series that goes on with its label on both sides of a merge keeps its 1 -> 1 change
    keep = Change([a, b], [a], "merged", id="L0003")
    assert conflicts([Change([a], [c], "relabeled", id="L0004"), keep]) == []


def test_recall_change_breaks_the_series():
    month = [Item(1, 1, "061", "دیالیز", "", "month")]
    year = [Item(2, 2, "061", "دیالیز", "", "12_months")]
    _, _, shape = _find({1: month, 2: year}, [1, 2])
    r = shape[("I-061-1", "I-061-2")]
    assert (r.type, r.recall, r.recall_factor) == ("recall_changed", "month -> 12_months", 12.0)


def test_evidence_widened_by_recall():
    from hiesir_codebook.linking.changes import evidence
    from hiesir_codebook.linking.series import Series

    a = Series("a", 1, "011111", "x", [2], recall="month")
    b = Series("b", 2, "011111", "x", [3], recall="12_months")
    occ = {2: {11111: 100}, 3: {11111: 600}}
    from hiesir_codebook.linking.changes import Change

    e = evidence(Change([a], [b], "recall_changed", "", at=3), occ)
    # x6 is far outside a steady item, but a longer recall catches up to x12
    assert e.verdict == "fits" and e.expected[1] >= 12 and "month -> 12_months" in str(e)
