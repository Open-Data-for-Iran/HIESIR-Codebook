"""Changing detail affects the view, never the historical query."""

import json
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from hiesir_codebook import Codebook, package
from hiesir_codebook.classifications import Assignment, Category, Classification

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "output" / "5_results"


@pytest.fixture(scope="module")
def cb():
    return Codebook(RESULTS)


def test_spacing_is_visible_only_in_annual_evidence(cb):
    summary = cb.item(1385, "011113").history([1385, 1386])
    full = summary.with_detail("all")
    assert summary.detail == "summary"
    assert summary.items is full.items and summary.changes is full.changes
    assert len(summary.periods) == 1 and summary.periods[0].span == "1385–1386"
    assert len(full.periods) == 2
    for short in (summary, summary.with_detail("standard")):
        assert "Spacing changed" not in str(short) + short._repr_html_()
    for text in (str(full), full._repr_html_()):
        assert "Spacing changed" in text and "برنج بی نام" in text and "برنج بی‌نام" in text
        assert "U+0020" in text and "U+200C" in text
    assert "questionnaire_1386.pdf#page=9" in full._repr_html_()
    with pytest.raises(ValueError, match="detail"):
        summary.with_detail("everything")


@pytest.mark.parametrize("year", [1383, 1384])
@pytest.mark.parametrize(("code", "direction"), [("011241", "broadened"), ("011224", "narrowed")])
def test_label_change_does_not_assert_scope_change(cb, year, code, direction):
    history = cb.item(year, code).history([1383, 1384])
    assert [item.code for item in history.items] == [code, code]
    for text in (str(history), history._repr_html_(), history.plot().svg):
        assert f"label {direction}" in text
        assert f"scope {direction}" not in text


def test_rewording_minor_changes_and_merge(cb):
    for code, level in [("011125", "standard"), ("126211", "all")]:
        h = cb.item(1383, code).history([1383, 1384])
        assert len(h.changes) == 1 and not h.visible_changes
        assert bool(h.with_detail("standard").visible_changes) == (level == "standard")
        assert h.with_detail("all").visible_changes == h.changes
    for detail in ("summary", "standard", "all"):
        h = cb.item(1395, "011241").history(detail=detail)
        assert h.changes == h.visible_changes
        for text in (str(h), h._repr_html_(), h.plot().svg):
            assert "label broadened" in text and "merged" in text
        alert = cb.item(1396, "063147").history([1396, 1398], detail=detail)
        for text in (str(alert), alert._repr_html_(), alert.plot().svg):
            assert "1397" in text and "Surgeon fees" in text
    h = cb.item(1395, 11241).history()
    assert [p.span for p in h.periods] == ["1383", "1384–1388", "1389–1403"]
    assert h.periods[1].codes == ("011241", "011242", "011243")
    for code, text in [("105112", "recall changed"), ("011932", "recoded"), ("082115", "split")]:
        assert text in str(cb.item(1383, code).history([1383, 1384]))


def test_gaps_and_omissions_are_not_interpolated(cb, tmp_path):
    h = cb.item(1383, "011111").history([1383, 1385])
    assert [p.span for p in h.periods] == ["1383", "1385"]
    timeline = h.plot()
    path = tmp_path / "history.svg"
    timeline.save(path)
    assert path.read_text(encoding="utf8") == timeline._repr_svg_()
    assert "1384" in timeline.svg
    assert len(ET.parse(path).findall(".//{*}rect[@fill='#127c73']")) == 2
    missing = cb.item(1383, "011247").history([1383, 1384])
    assert missing.periods[-1].codes == ()
    assert "discontinued" in missing._repr_html_()


def test_html_and_svg_escape_user_labels(cb):
    label = "<script>bad()</script> & rice"
    cb.register(
        Classification(
            "html",
            1403,
            universe=["011111"],
            categories=[Category("x", label, "")],
            assignments=[Assignment("011111", "x")],
        )
    )
    cat = cb.category(1403, "x", classification="html")
    h = cat.history([1403], detail="all")
    for view in (cat._repr_html_(), h._repr_html_(), h.plot().svg, h.categories._repr_html_()):
        assert "<script>" not in view and "&lt;script&gt;" in view
    ET.fromstring(h.plot().svg)
    assert "Before" in cb.changes(kind="item", type="merged")[0]._repr_html_()
    assert "Printed" in cb.item(1403, 11111)._repr_html_()


def test_correction_evidence_and_missing_pdf(cb, tmp_path):
    item = cb.item(1386, "041113")
    (fix,) = item.source.corrections
    assert (fix.action, fix.original, fix.replacement) == ("recode", "014413", "041113")
    h = item.history([1386], detail="all")
    assert fix.reason in str(h) and fix.reason in h._repr_html_()
    assert "Missing local PDF" in item.source.show(tmp_path)
    blank = cb.item(1383, "021111").source
    assert blank.show(tmp_path) == blank.note_en
    assert blank.corrections[0].action == "add_section"
    assert cb.category(1386, "0622").source.corrections[0].action == "retext_header"


def test_local_pdf_crop_when_available(cb):
    folder = ROOT / "data" / "pdf"
    if not (folder / "questionnaire_1386.pdf").is_file():
        pytest.skip("Optional local questionnaire PDF absent")
    pytest.importorskip("pypdfium2")
    pytest.importorskip("PIL")
    image = cb.item(1386, "041113").source.show(folder)
    assert image.width > image.height > 0


def test_corrections_in_release_and_legacy_fallback(tmp_path, legacy_release):
    folder = package.write(RESULTS, tmp_path, "test", "")
    assert Codebook(folder).item(1386, "041113").source.corrections
    manifest = folder / "datapackage.json"
    data = json.loads(manifest.read_text(encoding="utf8"))
    data["resources"] = [r for r in data["resources"] if r["name"] != "questionnaire_corrections"]
    manifest.write_text(json.dumps(data), encoding="utf8")
    with pytest.raises(ValueError, match="questionnaire_corrections"):
        Codebook(folder)
    old = Codebook(legacy_release("0.4.0"))
    assert not old.item(1386, "041113").source.corrections
    assert "Spacing changed" in str(old.item(1385, 11113).history([1385, 1386], detail="all"))


def views(h):
    svg = ET.fromstring(h.plot().svg)
    return str(h), h._repr_html_(), " ".join(svg.itertext())


def test_reuse_explains_the_other_item_in_each_direction(cb):
    for year in (1383, 1384):
        h = cb.item(year, "011247").history([1383, 1384])
        assert len(h.items) == 1 and not h.related_items
        for view in views(h):
            assert "reused" in view and "Ready-made soup" in view and "Other ready-to-cook meat" in view


def test_unchanged_code_does_not_hide_merge(cb):
    h = cb.item(1388, "011241").history()
    assert "cutlets" not in h.periods[-2].label and "cutlets" in h.periods[-1].label
    for view in views(h):
        assert "awaiting human review" in view and "changed coverage" in view
        assert "Ready-to-cook cutlets" in view and "Ready-to-cook steaks" in view


def test_calculated_links_explain_partial_overlap_and_member_loss(cb):
    h = cb.category(1383, "044 M").history([1383, 1384])
    assert len(h.periods[1].codes) == 59
    for view in views(h):
        assert "calculated" in view and "0.6%" in view and "1.1%" in view
        assert "whole categories" in view and "upper bounds" in view
    for view in views(cb.category(1385, "0811").history([1385, 1386])):
        assert "removed 081114" in view


def test_local_membership_and_definition_deltas(cb):
    for year, name, status in [(1402, "Old", "partial"), (1403, "New", "unknown")]:
        cb.register(
            Classification(
                "demo",
                year,
                universe=["011111"],
                categories=[Category("r", name, "برنج")],
                assignments=[Assignment("011111", "r", status)],
            )
        )
    h = cb.category(1403, "r", classification="demo").history([1402, 1403], detail="all")
    assert not h.items and not h.missing_years
    assert h._annual_items() == {1402: {}, 1403: {}}
    for view in views(h):
        assert "Old → New" in view and "011111 partial → unknown" in view
    for code in ("011111", "011112"):
        with pytest.raises(ValueError, match="unknown assignment status"):
            cb.item(1403, code).categories_in("demo", status="part")
    assert not cb.item(1403, "011112").categories_in("demo")
