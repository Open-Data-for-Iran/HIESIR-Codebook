"""Run with python -m pytest experiments/parts."""

import shutil

import polars as pl
import pytest

from hiesir_codebook import read_table, write_table

from .build import ROOT, compile_sample, fallback, load_readings, span
from .review import FILES, Review, set_checked


def test_sample():
    readings = load_readings()
    data = compile_sample(readings)
    records = {r["item"]: r for r in data["records"]}
    assert len(readings) == 50
    assert len(records) == 1098
    reader = fallback(data)
    assert reader.count("<details>") == sum(
        1 + len(r["parts"]) + len(r["compositions"]) for r in records.values()
    )
    assert "<mark>برنج</mark> گرده، <mark>خرده</mark>" in reader
    for record in records.values():
        refs = [ref for part in record["parts"] + record["compositions"] for ref in part["spans"]]
        if "context" in record:
            refs.append(record["context"])
        for ref in refs:
            text = data["sources"][ref["source"]]["text"]
            assert text[ref["start"] : ref["end"]] == ref["quote"]

    rice = records["1382/item/11277"]["parts"]
    assert rice[2]["role"] == "residual"
    assert [(r["start"], r["end"]) for r in rice[1]["spans"]] == [(0, 4), (11, 15)]
    assert rice[3]["role"] == "hypothesis"
    assert rice[3]["spans"][0] == rice[2]["spans"][0]
    assert rice[3]["spans"][1]["source"] == "1383/item/011115"
    examples = [p for p in records["1387/item/011115"]["parts"] if p["role"] == "example"]
    assert [p["text"] for p in examples] == ["برنج کامفیروزی", "برنج چمپای خوزستان", "برنج لنجان اصفهان"]
    assert all([(r["start"], r["end"]) for r in p["spans"][:1]] == [(0, 4)] for p in examples)
    assert rice[4]["spans"][1:] == examples[2]["spans"]
    later = records["1387/item/011115"]["parts"]
    assert [(p["role"], p["text"]) for p in later if "residual" in p["role"]] == [
        ("example_residual", "نظایر آن")
    ]
    fruit = records["1403/item/011621"]["parts"]
    assert [p["text"] for p in fruit] == ["موز تازه", "نارگیل تازه"]
    assert fruit[0]["spans"][-1] == fruit[1]["spans"][-1]
    assert any(p["role"] == "exclusion" for p in records["1382/item/71541"]["parts"])
    for a, b in [("1382/item/21328", "1382/item/21496"), ("1383/item/062311", "1383/item/063311")]:
        assert data["sources"][a]["text"] == data["sources"][b]["text"]
        assert records[a]["context"]["quote"] != records[b]["context"]["quote"]


def test_composition_uses_the_actual_ancestor():
    review = Review("Composition rules")
    records = {r["item"]: r for r in review.data["records"]}
    material = records["1382/item/21328"]
    readings = material["compositions"]
    assert len(readings) == 9
    assert sum(p["role"] == "expanded" for p in readings) == 6
    assert readings[0]["text"] == "چرم طبیعی و مصنوعی برای پوشاک دخترانه و زنانه"
    part = next(p for p in readings if p["text"] == "چرم طبیعی و مصنوعی برای پوشاک دخترانه")
    assert part["connector"] == "برای"
    assert [s["quote"] for s in part["spans"]] == ["چرم", "طبیعی و مصنوعی", "پوشاک", "دخترانه"]
    assert [s["source"] for s in part["spans"]] == [material["item"]] * 2 + [
        material["context"]["source"]
    ] * 2
    assert "جیر طبیعی و مصنوعی برای پوشاک پسرانه" in {
        p["text"] for p in records["1382/item/21496"]["compositions"]
    }
    later = records["1383/item/031119"]
    assert later["context"]["quote"] == "انواع پارچه"
    assert not later["compositions"]
    assert "rule" not in records["1382/item/11277"]
    fees = records["1384/item/101111"]
    assert fees["rule"] == records["1403/item/101112"]["rule"]
    assert not records["1383/item/101111"]["compositions"]
    assert len(review.card(fees["rule"] - 1)["examples"]) == 40


def test_qualifiers_stay_intact_with_and_without_headings():
    review = Review("Descriptions")
    for rec in review.examples[29]:
        assert len(rec["parts"]) == len(rec["compositions"]) == 4
        for part, composed in zip(rec["parts"], rec["compositions"], strict=True):
            assert part["text"].endswith(" لاستیکی و پلاستیکی")
            assert composed["text"].startswith(part["text"] + " ")
            q = composed["spans"][1]
            assert q["role"] == "qualifier"
            assert (q["start"], q["end"], q["quote"]) == (25, 43, "لاستیکی و پلاستیکی")
    for i in (18, 19):
        parts = review.examples[i][0]["parts"]
        assert [p["text"] for p in parts if p["role"] == "explicit"] == ["لوازم چوبی و حصیری آشپزخانه"]
        assert all(len(p["spans"]) == 1 for p in parts if p["role"] == "example")
    milk, colostrum = review.examples[25][0]["parts"]
    assert milk["text"] == "شیر معمولی (غیرپاستوریزه)"
    assert colostrum["text"] == "آغوز"
    assert review.examples[36][0]["parts"][0]["text"] == review.rows[36]["label_fa"]
    for rec in review.examples[46]:
        assert len(rec["compositions"]) == 1
        assert "(اقامتگاه اصلی و اقامتگاه دوم)" in rec["compositions"][0]["text"]
        assert any(p["role"] == "exclusion" for p in rec["parts"])


@pytest.mark.parametrize("scope", ["", "missing"])
def test_bad_qualifier_scope(curated, scope):
    path = curated / FILES["Descriptions"]
    rows = read_table(path).to_dicts()
    rows[29]["qualifier_scope"] = scope
    write_table(pl.DataFrame(rows, schema=list(rows[0])), path)
    with pytest.raises(ValueError, match="Invalid qualifier"):
        load_readings(curated)


def test_referenced_appliances():
    review = Review("Descriptions")
    examples = review.card(10)["examples"]
    assert len(examples) == 43
    for rec in examples:
        readings = rec["compositions"]
        repair, install = readings
        phrase = rec["context"]["quote"]
        if rec["code"] == "053311":
            phrase = "وسایل اصلی برقی و غیر برقی"
            assert repair["role"] == install["role"] == "possible_reference"
        else:
            assert repair["role"] == install["role"] == "referenced"
        assert repair["text"] == f"لوازم جهت تعمیر {phrase}"
        assert install["text"] == f"لوازم جهت نصب {phrase}"
        assert repair["reference"] == install["reference"] == rec["parts"][-1]["spans"][0]
        assert repair["reference"]["quote"] == "وسایل فوق"
        assert repair["spans"][-1] == install["spans"][-1]
        assert repair["spans"][-1]["source"] == rec["context"]["source"]


@pytest.fixture
def curated(tmp_path):
    for file in FILES.values():
        (tmp_path / file).parent.mkdir(exist_ok=True)
        shutil.copyfile(ROOT / "curated" / file, tmp_path / file)
    return tmp_path


def test_residual_scope(curated):
    path = curated / FILES["Descriptions"]
    rows = read_table(path).to_dicts()
    assert sum(bool(r["residual"]) for r in rows) == 6
    assert sum(bool(r["example_residual"]) for r in rows) == 12
    rice = rows[0]
    rice["example_residual"], rice["residual"] = rice["residual"], ""
    write_table(pl.DataFrame(rows, schema=list(rice)), path)
    with pytest.raises(ValueError, match="Example residual without examples"):
        load_readings(curated)
    rice["examples"] = "گرده"
    write_table(pl.DataFrame(rows, schema=list(rice)), path)
    with pytest.raises(ValueError, match="Stale inference"):
        load_readings(curated)


@pytest.mark.parametrize(
    "error", ["duplicate rule", "Unused composition", "Missing composition phrase", "Missing heading member"]
)
def test_invalid_rules(curated, error):
    path = curated / FILES["Composition rules"]
    rules = read_table(path).to_dicts()
    if error == "duplicate rule":
        rules.append(rules[0])
    elif error == "Unused composition":
        rules[0]["heading"] += "?"
    elif error == "Missing composition phrase":
        rules[0]["phrase"] = ""
    else:
        rules[0]["members"] += "|"
    write_table(pl.DataFrame(rules, schema=list(rules[0])), path)
    with pytest.raises(ValueError, match=error):
        load_readings(curated)


def test_exact_reference_checks():
    source = {"id": "test", "text": "برنج گرده و سایر انواع برنج"}
    for fragment in ["برنج", "برنج@3", "کالا"]:
        with pytest.raises(ValueError):
            span(source, fragment)
    assert span(source, "برنج@2")["end"] == len(source["text"])


@pytest.mark.parametrize("kind", FILES)
def test_review_queue_and_reversible_approval(kind, tmp_path):
    review = Review(kind)
    table = list(review.table())
    assert len(table) == len(review.rows)
    for i, item in enumerate(table):
        assert item["checked"] == (review.rows[i]["checked"] == "true")
        assert review.card(i)["examples"][0]["parts"]
    if kind == "Inferences":
        assert [p["text"] for p in review.card(0)["examples"][0]["parts"]] == ["برنج کامفیروزی"]
        assert [p["text"] for p in review.card(1)["examples"][0]["parts"]] == ["برنج لنجان اصفهان"]
    path = tmp_path / review.path.name
    shutil.copyfile(review.path, path)
    before = path.read_bytes()
    selected = review.rows[0].copy()
    checked = selected["checked"] == "true"
    set_checked(path, selected, not checked)
    assert read_table(path).to_dicts() == [
        review.rows[0] | {"checked": str(not checked).lower()},
        *review.rows[1:],
    ]
    with pytest.raises(ValueError, match="Refresh"):
        set_checked(path, review.rows[0], checked)
    set_checked(path, selected, checked)
    assert path.read_bytes() == before


@pytest.mark.parametrize("kind", FILES)
def test_widget_save_confirmation_and_stale_row(kind, tmp_path):
    from .widget import PartCards

    review = Review(kind)
    target = tmp_path / review.path.name
    shutil.copyfile(review.path, target)
    review.path = target
    original = target.read_bytes()
    notices = []
    widget = PartCards(review, [1, 2], notices.append)
    checked = widget.cards[1]["checked"]
    widget.decision = {"number": 2, "checked": not checked, "at": 1}
    assert widget.response["error"] == ""
    assert read_table(target).to_dicts()[1]["checked"] == str(not checked).lower()
    assert len(notices) == 1
    widget.decision = {"number": 2, "checked": checked, "at": 2}
    assert target.read_bytes() == original
    target.write_bytes(original.replace(b"Codex", b"Edited"))
    widget.decision = {"number": 2, "checked": not checked, "at": 3}
    assert widget.response["error"]
    assert len(notices) == 2
    widget.close()
