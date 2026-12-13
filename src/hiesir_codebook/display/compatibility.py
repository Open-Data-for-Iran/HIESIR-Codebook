"""Compact Python and notebook summaries of fixed comparisons."""

from html import escape

from .formatting import event_label, short_codes


def _share(value):
    return "unavailable" if value is None else f"{value:.2%}"


def _bounds(value):
    if value is None:
        return "unavailable"
    if value.lower == value.upper:
        return _share(value.lower)
    return f"{_share(value.lower)}–{_share(value.upper)}"


def render(result, *, html=False):
    info = result.diagnostics()
    years = f"{result.source[0].year} → {result.target[0].year}"
    title = f"{years} · {result.relationship} · {result.weight_year} weights"
    rows = [
        ("Source", f"{len(result.source)} · {short_codes(i.code for i in result.source)}"),
        ("Target", f"{len(result.target)} · {short_codes(i.code for i in result.target)}"),
        ("Source coverage", _bounds(result.source_coverage)),
        ("Target coverage", _bounds(result.target_coverage)),
        ("Similarity", _bounds(result.similarity)),
        ("Affected", _share(info["affected_share"])),
        ("Unchanged", _share(info["unchanged_share"])),
    ]
    for kind, part in info["by_type"].items():
        rows.append(
            (kind.replace("_", " ").capitalize(), f"{_share(part['share'])} · {short_codes(part['codes'])}")
        )
    if result.reason:
        rows.append(("Qualification", result.reason))
    for e in result.changes:
        old = short_codes(i.code for i in e.before)
        new = short_codes(i.code for i in e.after)
        rows.append((f"{e.year} {e.id or ''}".strip(), f"{event_label(e)} · {old} → {new}"))
    for alert in result.alerts:
        rows.append((f"{alert.year} alert", alert.title_en or alert.title_fa))
    if html:
        body = "".join(f"<tr><th>{escape(key)}</th><td>{escape(value)}</td></tr>" for key, value in rows)
        return f"<table><caption>{escape(title)}</caption><tbody>{body}</tbody></table>"
    return "\n".join([title, *(f"{key}  {value}" for key, value in rows)])
