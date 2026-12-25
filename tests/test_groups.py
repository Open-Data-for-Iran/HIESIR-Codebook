from pathlib import Path

import pytest

from hiesir_codebook import read_table
from hiesir_codebook.linking.groups import (
    Decision,
    build_groups,
    build_header_changes,
    find_changes,
    item_steps,
    load_decisions,
)
from hiesir_codebook.linking.series import Series

ROOT = Path(__file__).resolve().parents[1]


def _q(*rows):
    """Questionnaire rows: ('s', section, title), ('h', section, level, code, label), ('i', section, code)."""
    out = []
    for r in rows:
        if r[0] == "s":
            out.append({"kind": "section", "section": str(r[1]), "description": r[2]})
        elif r[0] == "h":
            out.append(
                {
                    "kind": "header",
                    "section": str(r[1]),
                    "level": str(r[2]),
                    "code": r[3],
                    "description": r[4],
                }
            )
        else:
            out.append({"kind": "item", "section": str(r[1]), "expenditure_code": r[2]})
    return out


def _series(code, *years):
    return Series(f"S-{code}-{years[0]}", 1, code, code, list(years))


def _sid(code, year):
    return f"S-{code}-{year}"


def test_a_group_is_its_header_and_its_series():
    """A group ends where its label changes or any of its series does; the
    same label and series over the years are one group."""
    rows = {
        1: _q(("s", 1, "x"), ("h", 1, 3, "0111", "غلات"), ("i", 1, "011111")),
        2: _q(("s", 1, "x"), ("h", 1, 3, "0111", "غلات"), ("i", 1, "011111")),
        3: _q(("s", 1, "x"), ("h", 1, 3, "0111", "غلات و نان"), ("i", 1, "011111")),
        4: _q(("s", 1, "x"), ("h", 1, 3, "0111", "غلات و نان"), ("i", 1, "011111"), ("i", 1, "011112")),
    }
    series = [_series("011111", 1, 2, 3, 4), _series("011112", 4)]
    groups, placement = build_groups(rows, series)
    assert [(g.id, g.years) for g in groups] == [
        ("G-0111-1", [1, 2]),
        ("G-0111-3", [3]),  # a new label
        ("G-0111-4", [4]),  # a new series
    ]
    assert placement[(4, "011112")] == {3: "G-0111-4"}


def test_parents_and_placement():
    rows = {
        1: _q(
            ("s", 1, "x"), ("h", 1, 2, "011", "مواد خوراکی"), ("h", 1, 3, "0111", "غلات"), ("i", 1, "011111")
        ),
    }
    groups, placement = build_groups(rows, [_series("011111", 1)])
    assert [g.id for g in groups] == ["G-011-1", "G-0111-1"]
    assert groups[1].parents == {1: "G-011-1"}
    assert placement[(1, "011111")] == {2: "G-011-1", 3: "G-0111-1"}


def _clothing():
    # year 2: 0313 becomes 0313 M (same item) and 0314 is split into 0314 M and 0314 A
    rows = {
        1: _q(
            ("s", 3, "پوشاک"),
            ("h", 3, 3, "0313", "سایر پوشاک"),
            ("i", 3, "031311"),
            ("h", 3, 3, "0314", "خدمات پوشاک"),
            ("i", 3, "031421"),
            ("i", 3, "031422"),
        ),
        2: _q(
            ("s", 3, "پوشاک"),
            ("h", 3, 3, "0313 M", "سایر پوشاک"),
            ("i", 3, "031311"),
            ("h", 3, 3, "0314 M", "خدمات پوشاک"),
            ("i", 3, "031421"),
            ("s", 13, "دوام"),
            ("h", 13, 3, "0314 A", "خدمات پوشاک"),
            ("i", 13, "031422"),
        ),
    }
    series = [_series(c, 1, 2) for c in ("031311", "031421", "031422")]
    groups, placement = build_groups(rows, series)
    return groups, placement, series


def test_content_changes_are_found_and_scored():
    groups, placement, series = _clothing()
    share = {1: {31421: 3.0, 31422: 1.0}, 2: {31421: 3.0, 31422: 1.0}}  # year -> code -> share
    changes = find_changes(groups, placement, item_steps(series), [], share)
    got = {(ch.source.id, ch.target.id): (ch.type, ch.score) for ch in changes}
    assert got == {
        ("G-0313-1", "G-0313M-2"): ("continued", 1.0),
        # 0314 M keeps the share 3 of 4 in year 1 and all of its own 3 in year 2
        ("G-0314-1", "G-0314M-2"): ("split", round(6 / 7, 3)),
        ("G-0314-1", "G-0314A-2"): ("split", round(2 / 5, 3)),
    }
    # every content change gets an id; none waits for a row in curated/
    assert [ch.id for ch in changes] == ["GC0001", "GC0002", "GC0003"]


def test_header_changes_are_typed_by_their_shape():
    """0313 -> 0313 M is one to one (the same header, only its M came as
    0314 got an A part); 0314 goes on as 0314 M and 0314 A, one split with
    both on its side."""
    groups, placement, series = _clothing()
    changes = find_changes(groups, placement, item_steps(series), [], {})
    hs, _ = build_header_changes(groups, changes, [])
    assert {h.key: h.type for h in hs} == {
        ("G-0313-1", "G-0313M-2"): "continued",
        ("G-0314-1", "G-0314A-2 G-0314M-2"): "split",
    }
    # a curated row names the groups of a side in any order
    hs, stale = build_header_changes(
        groups, changes, [Decision("G-0314-1", "G-0314M-2 G-0314A-2", "split", "", "x")]
    )
    assert not stale and [h.decision for h in hs if h.type == "split"] == ["confirm"]


def test_a_score_below_one_never_rounds_to_one():
    groups, placement, series = _clothing()
    share = {1: {31421: 1e6, 31422: 1.0}, 2: {31421: 1e6}}
    changes = find_changes(groups, placement, item_steps(series), [], share)
    (m,) = [ch for ch in changes if ch.target.id == "G-0314M-2"]
    assert m.score == 0.999


def test_an_item_change_carries_its_items():
    """A 1->1 item change across codes counts as carried: the groups stay
    wholly compatible."""
    rows = {
        1: _q(("s", 5, "x"), ("h", 5, 3, "0562 M", "خدمات خانگی"), ("i", 5, "056211")),
        2: _q(("s", 5, "x"), ("h", 5, 3, "0563 M", "خدمات خانگی"), ("i", 5, "056311")),
    }
    series = [_series("056211", 1), _series("056311", 2)]
    item_changes = [([_sid("056211", 1)], [_sid("056311", 2)], 2)]
    groups, placement = build_groups(rows, series)
    (ch,) = find_changes(groups, placement, item_steps(series, item_changes), item_changes, {})
    assert (ch.key, ch.type, ch.score) == (("G-0562M-1", "G-0563M-2"), "continued", 1.0)
    # and the header change is suggested as recoded, the label the same
    hs, stale = build_header_changes(groups, [ch], [], item_changes)
    assert not stale
    assert [(h.key, h.type, h.detail, h.decision) for h in hs] == [
        (("G-0562M-1", "G-0563M-2"), "recoded", "", "")
    ]


def test_a_series_on_both_sides_flows_only_to_itself():
    """071312 goes on through a merge that also takes 093115: it gives none
    of its own items to the other target."""
    a, b, c = _series("071312", 1, 2), _series("093115", 1), _series("123215", 2)
    steps = item_steps([a, b, c], [([a.id, b.id], [a.id, c.id], 2)])
    assert (a.id, (1, "071312"), (2, "123215")) not in steps
    assert (b.id, (1, "093115"), (2, "071312")) in steps
    assert (b.id, (1, "093115"), (2, "123215")) in steps


def test_header_changes_are_decided_in_curated():
    rows = {
        1: _q(("s", 6, "x"), ("h", 6, 3, "0942", "خدمات فرهنگی (خدمت)"), ("i", 6, "094211")),
        2: _q(("s", 6, "x"), ("h", 6, 3, "0942", "خدمات فرهنگی"), ("i", 6, "094211")),
    }
    series = [_series("094211", 1, 2)]
    groups, placement = build_groups(rows, series)
    content = find_changes(groups, placement, item_steps(series), [], {})
    hs, _ = build_header_changes(groups, content, [])
    (h,) = hs
    assert (h.key, h.type, h.final, h.id) == (("G-0942-1", "G-0942-2"), "relabeled", False, "")
    keep = [Decision("G-0942-1", "G-0942-2", "relabeled", "label_reworded", "the marker is gone")]
    (h,), stale = build_header_changes(groups, content, keep)
    assert not stale and h.final and h.id == "GH0001" and h.decision in ("confirm", "amend")
    (h,), _ = build_header_changes(groups, content, [Decision("G-0942-1", "G-0942-2", "unrelated", "", "no")])
    assert h.rejected and not h.id


def test_curated_decides_every_header_change():
    """Every header change the code suggests has a row in curated/4_groups/."""

    decided = {
        (r["from_group"], r["to_group"])
        for r in read_table(ROOT / "curated" / "4_groups" / "header_changes.csv").iter_rows(named=True)
    }
    suggested = read_table(ROOT / "output" / "4_groups" / "suggested" / "header_changes.csv").to_dicts()
    assert [
        (r["from_group"], r["to_group"]) for r in suggested if (r["from_group"], r["to_group"]) not in decided
    ] == []


def test_decisions_need_a_note(tmp_path):
    path = tmp_path / "header_changes.csv"
    path.write_text("from_group,to_group,type,detail,note\na-1,b-2,recoded,,\n", encoding="utf-8")
    with pytest.raises(ValueError, match="note"):
        load_decisions(path)


def test_decisions_take_header_types_only(tmp_path):
    path = tmp_path / "header_changes.csv"
    path.write_text("from_group,to_group,type,detail,note\na-1,b-2,renamed,,x\n", encoding="utf-8")
    with pytest.raises(ValueError, match="type"):
        load_decisions(path)


def test_groups_are_up_to_date(tmp_path):
    """output/4_groups/ must match output/2_corrected/, the item series and
    changes and curated/4_groups/; if this fails, run
    `uv run hiesir-codebook build --no-extract`."""
    from hiesir_codebook.linking import groups

    groups.main(
        source=ROOT / "output" / "2_corrected",
        items=ROOT / "output" / "3_items",
        out=tmp_path,
        decisions=ROOT / "curated" / "4_groups" / "header_changes.csv",
    )
    names = ("groups.csv", "members.csv", "changes.csv", "header_changes.csv", "suggested/header_changes.csv")
    for name in names:
        assert (tmp_path / name).read_bytes() == (ROOT / "output" / "4_groups" / name).read_bytes(), name


def test_complete_levels_makes_the_headers_the_questionnaire_does_not_print():
    from hiesir_codebook.linking.groups import complete_levels

    rows = complete_levels(
        _q(
            ("s", 13, "section"),
            ("h", 13, 2, "07 A", "transport"),
            ("h", 13, 3, "0721 A", "spare parts"),
            ("i", 13, "072111"),
            ("i", 13, "072131"),
            ("h", 13, 3, "0722 A", "fuel"),
            ("h", 13, 4, "07221 A", "petrol"),
            ("i", 13, "072211"),
        )
    )
    made = [r for r in rows if r.get("made") == "1"]
    assert [(r["level"], r["code"], r["description"]) for r in made] == [
        ("4", "07211 A, 07213 A", "spare parts")
    ]
    assert rows.index(made[0]) == 3  # right below its header, above its items


def test_complete_levels_leaves_five_digit_items_alone():
    from hiesir_codebook.linking.groups import complete_levels

    rows = _q(("s", 14, "investments"), ("h", 14, 2, "33", "x"), ("h", 14, 3, "331", "y"), ("i", 14, "33111"))
    assert complete_levels(rows) == rows


def test_every_six_digit_item_has_a_group_at_every_level_and_made_ones_say_so():

    members = read_table(ROOT / "output/4_groups/members.csv").to_dicts()
    six = [m for m in members if len(m["expenditure_code"]) == 6]
    assert six and all(m["level_2"] and m["level_3"] and m["level_4"] for m in six)
    groups = {g["group_id"]: g for g in read_table(ROOT / "output/4_groups/groups.csv").iter_rows(named=True)}
    assert groups["G-07211+07212+07213+07214-1400"]["printed"] == "false"
    assert groups["G-0721-1400"]["printed"] == "true"
    assert groups["G-0961-1383"]["printed"] == "1399 1400 1401 1402 1403 1404"


def test_flows_say_how_much_of_each_group_went_and_which_leave_the_change():

    flows = {
        (f["change_id"], f["from_code"], f["to_code"]): f
        for f in read_table(ROOT / "output/4_groups/header_change_flows.csv").iter_rows(named=True)
    }
    assert {f["type"] for f in flows.values()} <= {"moved", "split_off", "merged_in", "part"}
    # 124 splits by recall period in 1384: each part is all of the header after
    split = flows["GH0012", "124", "124 A"]
    assert (split["type"], split["to_share"], split["exact"]) == ("split_off", "1.000", "true")
    assert float(split["from_share"]) < 1
    # the 1395 health change: dialysis leaves 0631 M for 0631 A, a header of another change
    out = [f for k, f in flows.items() if k[0] == "GH0073" and f["outside"] == "to"]
    assert [(f["from_code"], f["to_code"]) for f in out] == [("0631 M", "0631 A")]
    # its doctor visits go through a regrouping that reaches several headers
    assert flows["GH0073", "0631 M", "0621 M"]["exact"] == "false"
    # a share is 1 only when it is all of the group
    for f in flows.values():
        for side, whole in (("from_share", ("moved", "merged_in")), ("to_share", ("moved", "split_off"))):
            assert (f[side] == "1.000") == (f["type"] in whole), f


def test_a_header_whose_items_change_goes_on_under_the_code_they_give():
    """0119 condiments keep their label in 1384 while items join under 0119 4x:
    the code follows them, so the header continued, items added; the same
    digits in another section is another recall period; only the M or A
    coming is the same header."""
    from hiesir_codebook.linking.groups import one_to_one

    rows = {
        1: _q(("s", 1, "x"), ("h", 1, 4, "01192, 01193", "چاشنی‌ها"), ("i", 1, "011921"), ("i", 1, "011931")),
        2: _q(
            ("s", 1, "x"),
            ("h", 1, 4, "01192, 01193, 01194", "چاشنی‌ها"),
            ("i", 1, "011921"),
            ("i", 1, "011931"),
            ("i", 1, "011945"),
        ),
    }
    series = [_series("011921", 1, 2), _series("011931", 1, 2), _series("011945", 2)]
    groups, placement = build_groups(rows, series)
    content = find_changes(groups, placement, item_steps(series), [], {})
    (h,), _ = build_header_changes(groups, content, [])
    assert (h.type, h.detail) == ("continued", "items_added")

    def typed(code_a, sec_a, code_b, sec_b):
        rows = {
            1: _q(("s", sec_a, "x"), ("h", sec_a, 3, code_a, "خدمات"), ("i", sec_a, "125411")),
            2: _q(("s", sec_b, "x"), ("h", sec_b, 3, code_b, "خدمات"), ("i", sec_b, "125411")),
        }
        series = [_series("125411", 1, 2)]
        groups, placement = build_groups(rows, series)
        (ch,) = find_changes(groups, placement, item_steps(series), [], {})
        return one_to_one(ch.source, ch.target, 2, [ch])

    assert typed("1254", 12, "1254", 13) == ("recall_changed", "")
    assert typed("1254", 12, "1254 M", 12) == ("continued", "suffix_changed")
