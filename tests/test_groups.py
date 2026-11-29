from pathlib import Path

import pytest

from hiesir_codebook.linking.groups import (
    Decision,
    build_changes,
    build_groups,
    item_steps,
    load_decisions,
)
from hiesir_codebook.linking.series import Series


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
    return Series(f"{code}-{years[0]}", 1, code, code, list(years))


def test_a_reused_header_starts_a_new_group():
    """The same header printed for something else: its label changes and
    none of its items goes on under it."""
    rows = {
        1: _q(("s", 6, "x"), ("h", 6, 3, "0631 A", "خدمات پزشکی"), ("i", 6, "063117")),
        2: _q(("s", 6, "x"), ("h", 6, 3, "0631 A", "خدمات بیمارستانی"), ("i", 6, "063141")),
    }
    groups, _ = build_groups(rows)
    assert [g.id for g in groups] == ["G-0631A-1", "G-0631A-2"]
    # an item that goes on under it, here through a change, keeps one group
    steps = item_steps([_series("063117", 1), _series("063141", 2)], [(["063117-1"], ["063141-2"], 2)])
    groups, _ = build_groups(rows, steps=steps)
    assert [g.id for g in groups] == ["G-0631A-1"]
    # and so does a label that changes while the items stay
    rows[2] = _q(("s", 6, "x"), ("h", 6, 3, "0631 A", "خدمات بیمارستانی"), ("i", 6, "063117"))
    groups, _ = build_groups(rows)
    assert [g.id for g in groups] == ["G-0631A-1"]


def test_groups_and_members():
    rows = {
        1: _q(
            ("s", 1, "خوراکی"),
            ("h", 1, 2, "011", "مواد خوراکی"),
            ("h", 1, 3, "0111", "غلات"),
            ("i", 1, "011111"),
        ),
        2: _q(
            ("s", 1, "خوراکی"),
            ("h", 1, 2, "011", "مواد خوراکی"),
            ("h", 1, 3, "0111", "غلات و نان"),
            ("i", 1, "011111"),
        ),
    }
    groups, placement = build_groups(rows)
    assert [(g.id, g.years, g.label) for g in groups] == [
        ("G-011-1", [1, 2], "مواد خوراکی"),
        ("G-0111-1", [1, 2], "غلات و نان"),  # a new label keeps the group; the latest is shown
    ]
    assert groups[1].parents == {1: "G-011-1", 2: "G-011-1"}
    assert placement[(2, "011111")] == {2: "G-011-1", 3: "G-0111-1"}


def test_group_changes_from_item_flows():
    # year 2: 0313 becomes 0313 M (same items) and 0314 is split into 0314 M and 0314 A;
    # item 031411 also moves between two groups printed in both years
    rows = {
        1: _q(
            ("s", 3, "پوشاک"),
            ("h", 3, 3, "0313", "سایر پوشاک"),
            ("i", 3, "031311"),
            ("h", 3, 3, "0314", "خدمات پوشاک"),
            ("i", 3, "031421"),
            ("i", 3, "031422"),
            ("h", 3, 3, "0315", "کفش"),
            ("i", 3, "031511"),
            ("h", 3, 3, "0316", "تعمیر کفش"),
        ),
        2: _q(
            ("s", 3, "پوشاک"),
            ("h", 3, 3, "0313 M", "سایر پوشاک"),
            ("i", 3, "031311"),
            ("h", 3, 3, "0314 M", "خدمات پوشاک"),
            ("i", 3, "031421"),
            ("h", 3, 3, "0315", "کفش"),
            ("h", 3, 3, "0316", "تعمیر کفش"),
            ("i", 3, "031511"),
            ("s", 13, "دوام"),
            ("h", 13, 3, "0314 A", "خدمات پوشاک"),
            ("i", 13, "031422"),
        ),
    }
    groups, placement = build_groups(rows)
    series = [_series(c, 1, 2) for c in ("031311", "031421", "031422", "031511")]
    changes, stale = build_changes(groups, placement, item_steps(series), [])
    assert not stale
    got = {(ch.source.id, ch.target.id): ch.type for ch in changes}
    assert got == {
        ("G-0313-1", "G-0313M-2"): "continued",
        ("G-0314-1", "G-0314M-2"): "split",
        ("G-0314-1", "G-0314A-2"): "split",
        ("G-0315-1", "G-0316-1"): "moved",
    }
    # the code decides none: every one waits for a row in curated/, and only
    # the decided ones get an id
    assert all(not ch.decision and not ch.final and not ch.id for ch in changes)
    keep = [
        Decision("G-0313-1", "G-0313M-2", "confirm", "", "x"),
        Decision("G-0315-1", "G-0316-1", "confirm", "", "x"),
    ]
    changes, _ = build_changes(groups, placement, item_steps(series), keep)
    assert [(ch.key, ch.id) for ch in changes if ch.final] == [
        (("G-0313-1", "G-0313M-2"), "GL0001"),
        (("G-0315-1", "G-0316-1"), "GL0002"),
    ]


def test_item_changes_carry_items_across_codes():
    rows = {
        1: _q(("s", 5, "x"), ("h", 5, 3, "0562 M", "خدمات خانگی"), ("i", 5, "056211")),
        2: _q(("s", 5, "x"), ("h", 5, 3, "0563 M", "خدمات خانگی"), ("i", 5, "056311")),
    }
    groups, placement = build_groups(rows)
    series = [_series("056211", 1), _series("056311", 2)]
    steps = item_steps(series, [(["056211-1"], ["056311-2"])])
    changes, _ = build_changes(groups, placement, steps, [])
    (ch,) = changes
    assert (ch.key, ch.type, ch.decision) == (("G-0562M-1", "G-0563M-2"), "continued", "")
    changes, stale = build_changes(
        groups, placement, steps, [Decision("G-0562M-1", "G-0563M-2", "confirm", "", "same services")]
    )
    assert not stale and (changes[0].decision, changes[0].final) == ("confirm", True)


def test_curated_decides_every_group_change():
    """Every group change the code suggests has a row in curated/4_groups/."""
    from hiesir_codebook import csv_io

    root = Path(__file__).resolve().parents[1]
    decided = {
        (r["from_group"], r["to_group"]) for r in csv_io.read(root / "curated" / "4_groups" / "changes.csv")
    }
    suggested = csv_io.read(root / "output" / "4_groups" / "suggested" / "changes.csv")
    assert [
        (r["from_group"], r["to_group"]) for r in suggested if (r["from_group"], r["to_group"]) not in decided
    ] == []


def test_decisions_need_a_note(tmp_path):
    path = tmp_path / "groups.csv"
    path.write_text("from_group,to_group,decision,type,note\na-1,b-2,confirm,,\n", encoding="utf-8")
    with pytest.raises(ValueError, match="note"):
        load_decisions(path)


def test_groups_are_up_to_date(tmp_path):
    """output/4_groups/groups.csv, members.csv and changes.csv must
    match output/2_corrected/ and the item changes; if this fails, run
    `uv run hiesir-codebook build --no-extract`."""
    from hiesir_codebook.linking import groups

    root = Path(__file__).resolve().parents[1]
    groups.main(
        source=root / "output" / "2_corrected",
        items=root / "output" / "3_items",
        out=tmp_path,
        decisions=root / "curated" / "4_groups" / "changes.csv",
    )
    for name in ("groups.csv", "members.csv", "changes.csv", "suggested/changes.csv"):
        assert (tmp_path / name).read_bytes() == (root / "output" / "4_groups" / name).read_bytes(), name
