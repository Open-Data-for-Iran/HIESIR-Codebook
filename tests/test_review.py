from pathlib import Path

import pytest

from hiesir_codebook import read_table, write_rows
from hiesir_codebook.review import KINDS, key_of, review_rows, set_checked

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("kind", ["items", "groups"])
def test_every_decision_is_shown_with_its_change(kind):
    """One row per curated decision, in its order, each with the change it
    decides on (a type and a year from the results or the suggestions)."""
    rows = review_rows(kind, ROOT)
    curated = read_table(ROOT / KINDS[kind][0]).to_dicts()
    assert rows["key"].to_list() == [key_of(r, kind) for r in curated]
    assert rows.filter((rows["type"] == "") | (rows["year"] == "")).height == 0
    assert rows["checked"].to_list() == [r["checked"] == "true" for r in curated]


@pytest.fixture
def item_decisions(tmp_path):
    path = tmp_path / KINDS["items"][0]
    records = []
    records.append(["S-011122-1383", "S-011122-1384", "new, pending", "false"])
    records.append(["S-011125-1383", "S-011125-1384", "reviewed", "true"])
    records.append(["S-011154-1383", "S-011154-1384", "unselected", "false"])
    write_rows(records, ["from_series", "to_series", "note", "checked"], path)
    return path


def test_set_checked_changes_only_that_cell(tmp_path, item_decisions):
    path = item_decisions
    before = path.read_bytes()
    rows = read_table(path).to_dicts()
    keys = [key_of(r, "items") for r in rows[:2]]
    assert set_checked("items", keys, True, tmp_path) == 1
    after = read_table(path).to_dicts()
    assert [r["checked"] for r in after] == ["true", "true", "false"]
    assert [{k: v for k, v in r.items() if k != "checked"} for r in after] == [
        {k: v for k, v in r.items() if k != "checked"} for r in rows
    ]
    assert set_checked("items", keys, True, tmp_path) == 0  # already approved
    assert set_checked("items", keys[:1], False, tmp_path) == 1
    assert path.read_bytes() == before  # taken back: the file as it was
    with pytest.raises(ValueError, match="no decision"):
        set_checked("items", ["S-1-1383 -> S-2-1384"], True, tmp_path)


def test_marked_words_ignore_spacing_and_mark_what_changed():
    from hiesir_codebook.review import marked_words

    before = ["گوشت قورمه، نمک سود و نظایر آن"]
    after = ["گوشت قورمه، شکار، نمک‌سود"]
    (b,) = marked_words(before, after)
    (a,) = marked_words(after, before)
    # «نمک سود» / «نمک‌سود» is one word written two ways; «و نظایر آن» was
    # dropped: «نظایر آن» is marked, «و» joins the list and is not
    assert [w for w, m in b if m] == ["نظایر", "آن"]
    assert [w for w, m in a if m] == ["شکار،"]
    # the 1386 game-meat merge: «نظایر آن» goes, «و سایر» stays
    (b,) = marked_words(
        ["گوشت قورمه، نمک سود و نظایر آن و سایر انواع گوشت دام"],
        ["گوشت قورمه، شکار، نمک‌سود و سایر انواع گوشت دام که در بالا اشاره نشده است"],
    )
    assert [w for w, m in b if m] == ["نظایر", "آن"]
    (a,) = marked_words(
        ["گوشت قورمه، شکار، نمک‌سود و سایر انواع گوشت دام که در بالا اشاره نشده است"],
        ["گوشت قورمه، نمک سود و نظایر آن و سایر انواع گوشت دام که اشاره نشده است"],
    )
    assert [w for w, m in a if m] == ["شکار،", "در", "بالا"]  # «که» was there before


def test_detail_of_a_merge():
    """The card of the 1389 hamburger merge: three series before, one after,
    usage only in each series' own years, its neighbours and the printed rows
    when the PDFs are there."""
    from hiesir_codebook.linking.compare import YEARS
    from hiesir_codebook.review import Context

    key = "S-011241-1384 S-011242-1383 S-011243-1383 -> S-011241-1389"
    rows = review_rows("items", ROOT)
    row = rows.filter(rows["key"] == key).to_dicts()[0]
    d = Context(ROOT).detail("items", row)
    assert (d["year"], d["before"]) == (1389, 1388)
    assert [s["code"] for s in d["from"]] == ["011241", "011242", "011243"]
    assert [s["crop_year"] for s in d["from"] + d["to"]] == [1388, 1388, 1388, 1389]
    lines = {line["name"]: line for line in d["usage"]["lines"]}
    after = lines["011241 1389"]["share"]
    if (ROOT / "data" / "code_usage.csv").exists():
        assert after[YEARS.index(1389)] is not None and after[YEARS.index(1388)] is None
    (block,) = d["neighbours"]["before"]  # all under one header: ready-to-cook meat
    assert [code for code, _ in block["path"]] == ["011", "0112, 0113", "01124"]
    near = {(n["code"], n["side"], n["status"]) for n in block["items"]}
    assert ("011242", "from", "ends") in near and ("011241", "both", "ends") in near
    if (ROOT / "data" / "pdf" / "questionnaire_1389.pdf").exists():
        assert d["to"][0]["crop"].startswith("data:image/png;base64,")


@pytest.mark.parametrize("kind", ["items", "groups"])
def test_every_decision_says_how_sure_its_agent_is(kind):
    """Each curated decision has a confidence from 0 to 1."""
    rows = read_table(ROOT / KINDS[kind][0]).to_dicts()
    assert all(0 <= float(r["confidence"]) <= 1 for r in rows)


def test_a_confidence_out_of_range_is_refused(tmp_path):
    from hiesir_codebook.linking.changes import load_decisions

    path = tmp_path / "changes.csv"
    head = "from_series,to_series,type,detail,note,agent,confidence,checked\n"
    path.write_text(head + "a-1,b-2,recoded,,why,x,1.5,false\n", encoding="utf-8")
    with pytest.raises(ValueError, match="between 0 and 1"):
        load_decisions(path)
    path.write_text(head + "a-1,b-2,recoded,,why,x,,false\n", encoding="utf-8")
    with pytest.raises(ValueError, match="not a number"):
        load_decisions(path)


def test_approval_keeps_the_build_cached():
    """The evidence is found once: an approval (``checked``) keeps the stamp,
    an edited decision changes it."""
    from hiesir_codebook.review import _stamp

    rows = [{"from_series": "a", "to_series": "b", "note": "x", "checked": "false"}]
    first = _stamp("items", ROOT, rows)
    assert _stamp("items", ROOT, [rows[0] | {"checked": "true"}]) == first
    assert _stamp("items", ROOT, [rows[0] | {"note": "y"}]) != first


def test_group_evidence_reads_each_direction():
    """A header change is judged on how much of each side the other
    carries: the one education header of 1383 split into 101, 102, 103 and
    104 in 1384, one change, nearly all of either side; every curated header
    change has a verdict, and every item of its two sides what became of it."""
    from hiesir_codebook.review import Context

    rows = review_rows("groups", ROOT)
    assert rows.filter(rows["verdict"] == "").height == 0
    ctx = Context(ROOT)
    row = rows.filter(rows["key"].str.starts_with("G-101+102+103+104-1383 -> ")).row(0, named=True)
    assert row["key"].split(" -> ")[1].split() == ["G-101-1384", "G-102-1384", "G-103-1384", "G-104-1384"]
    card = ctx.detail("groups", row)
    e = card["evidence"]
    assert e["from_cover"] >= 0.9 and e["to_cover"] >= 0.9
    assert card["verdict"] == "fits"
    tags = {i["tag"] for side in ("before", "after") for b in card["neighbours"][side] for i in b["items"]}
    assert tags <= {"", "ends", "new"} | {t for t in tags if t[:2] in ("→ ", "← ")}
    # the chart: a side as its items, the sum the header's share
    assert {line["role"] for line in card["usage"]["lines"]} == {"from", "to"}


def test_search_the_questionnaires():
    from hiesir_codebook.review import Context

    ctx = Context(ROOT)
    found = ctx.collapse(ctx.search("0631 surg"))
    assert found.height and all(c.startswith("0631") for c in found["code"])
    assert ctx.search("car").filter(ctx.search("car")["label_en"].str.contains("(?i)macaroni")).height == 0
    life = ctx.collapse(ctx.search("بیمه عمر", headers=False))
    assert life.filter(life["code"] == "125111")["years"].to_list() == ["1383", "1384–1403"]


def test_carried_items_say_where_they_go_only_when_it_tells():
    """In the 1384 education split each item of the one header before says
    which header after it goes to; the items after, all from that one
    header, say nothing, and neither does a one to one change."""
    from hiesir_codebook.review import Context

    rows = review_rows("groups", ROOT)
    ctx = Context(ROOT)

    def tags(prefix: str) -> dict[str, dict[str, str]]:
        row = rows.filter(rows["key"].str.starts_with(prefix)).row(0, named=True)
        card = ctx.detail("groups", row)
        return {
            side: {
                i["code"]: i["tag"]
                for b in card["neighbours"][side]
                for i in b["items"]
                if i["status"] == "part"
            }
            for side in ("before", "after")
        }

    split = tags("G-101+102+103+104-1383 -> ")
    assert split["before"]["101111"] == "→ 101" and split["before"]["104111"] == "→ 104"
    assert split["after"] == {}
    recoded = rows.filter(rows["type"] == "recoded").row(0, named=True)["key"]
    assert tags(recoded) == {"before": {}, "after": {}}
