"""Notebook fragments with escaped data, no scripts or external assets."""

from html import escape
from urllib.parse import urlsplit

from ..api.category import Category
from ..api.item import Item
from .formatting import annual, classification_warning, event_label, event_notes, short_codes, sides, title


def _text(value) -> str:
    return f'<bdi dir="auto">{escape(str(value))}</bdi>' if value is not None else "—"


def _box(heading, body):
    return (
        '<div style="font:14px/1.55 system-ui,sans-serif;color:inherit;border:1px solid #859b9b66;'
        'border-radius:10px;overflow:hidden;max-width:100%">'
        '<div style="padding:12px 16px;background:#09776c14;border-inline-start:4px solid #11867a;'
        f'font-size:16px;font-weight:650">{_text(heading)}</div>'
        f'<div style="padding:8px 16px 14px">{body}</div></div>'
    )


def _table(headers, rows):
    head = "".join(f'<th style="text-align:start;padding:6px">{escape(name)}</th>' for name in headers)
    content = "".join(
        "<tr>"
        + "".join(
            '<td style="vertical-align:top;text-align:start;padding:6px;'
            f'border-top:1px solid #87999944">{v}</td>'
            for v in row
        )
        + "</tr>"
        for row in rows
    )
    return (
        '<div style="overflow:auto;max-height:420px;margin:8px 0"><table style="width:100%;'
        f'font-size:inherit;border-collapse:collapse"><thead><tr>{head}</tr></thead>'
        f"<tbody>{content}</tbody></table></div>"
    )


def _page(source):
    if not source or not source.page:
        return "—"
    label = f"p. {source.page}"
    if source.url and urlsplit(source.url).scheme in ("http", "https"):
        return f'<a href="{escape(source.url)}#page={source.page}" target="_blank" rel="noopener">{label}</a>'
    return label


def _alerts(alerts):
    return "".join(
        '<details open style="background:#d994161a;border-inline-start:3px solid #cd8515;padding:8px">'
        f"<summary><strong>{a.year} · {_text(a.title_en)}</strong></summary>{_text(a.text_en)}"
        f"<div dir='rtl'>{_text(a.text_fa)}</div></details>"
        for a in alerts
    )


def entries(values):
    if not values:
        return "<em>No matches</em>"
    rows = (
        (
            str(e.year),
            _text(e.code),
            _text(e.label_fa),
            _text(e.label_en),
            _text(e.classification if isinstance(e, Category) else e.recall_period),
        )
        for e in values[:100]
    )
    return _table(("Year", "Code", "فارسی", "English", "Classification / recall"), rows) + (
        f"First 100 of {len(values):,} · use to_frame() for all rows" if len(values) > 100 else ""
    )


def card(entry):
    if isinstance(entry, Item):
        body = _alerts(entry.alerts)
        body += f"Section {entry.section} · {_text(entry.recall_period)} · {_page(entry.source)}"
        body += "<p>" + " › ".join(_text(c.code) for c in entry.categories) + "</p>"
        body += (
            f"<details><summary>Wording</summary>Printed {_text(entry.printed)}"
            f"<br>Intended {_text(entry.intended)}</details>"
        )
    else:
        count = len(entry._scheme.codes(entry.code))
        body = f"{_text(entry.classification)} · Level {entry.level} · {count} items · {_page(entry.source)}"
        body += "<p>" + " › ".join(_text(c.code) for c in entry.path) + "</p>"
    return _box(f"{entry.code} · {entry.year} · {entry.label}", body)


def _evidence(change):
    values = [change.id, change.decision, change.agent]
    if change.confidence is not None:
        values.append(f"Confidence {change.confidence:g}")
    if change.score is not None:
        values.append(f"Score {change.score:g}")
    return " · ".join(_text(v) for v in values if v) + (f"<p>{_text(change.note)}</p>" if change.note else "")


def change_card(change):
    body = (
        "<strong>Before</strong>" + entries(change.before) + "<strong>After</strong>" + entries(change.after)
    )
    return _box(f"{change.year} · {event_label(change)}", body + _evidence(change))


def _codes(codes):
    if len(codes) <= 8:
        return _text(short_codes(codes))
    return f"<details><summary>{len(codes)} codes</summary>{_text(', '.join(codes))}</details>"


def _annual_rows(h):
    for e, source, note in annual(h):
        yield (
            str(e.year),
            _text(e.code),
            _text(e.printed if isinstance(e, Item) else None),
            _text(e.intended if isinstance(e, Item) else None),
            _text(e.label_fa),
            _page(source),
            _text(note),
        )


def render(h):
    body = _alerts(h.alerts)
    if warning := classification_warning(h):
        body += f"<strong>{_text(warning)}</strong>"
    body += _table(
        ("Years", "Category", "Item codes", "Recall"),
        (
            (
                _text(p.span),
                _codes(p.categories),
                _codes(p.codes) + (" · " + _text(p.label) if p.label else ""),
                _text(" / ".join(p.recall)),
            )
            for p in h.periods
        ),
    )
    events = []
    for c in h.visible_changes:
        description = _text(event_label(c))
        if h.detail == "all" and c.id:
            description = f"<details><summary>{description}</summary>{_evidence(c)}</details>"
        context = "".join(f"<br>{_text(note)}" for note in event_notes(h, c))
        events.append((str(c.year), description, _text(sides(c)) + context))
    if events:
        body += _table(("Year", "Change", "Before → after"), events)
    if h.detail == "all":
        body += _table(
            ("Year", "Code", "Printed", "Intended", "Normalized", "Source", "Evidence"), _annual_rows(h)
        )
    return _box(title(h), body)
