"""Plain Python console display."""

from ..api.item import Item
from .formatting import annual, classification_warning, event_label, event_notes, short_codes, sides, title


def render(h) -> str:
    lines = [title(h)]
    if warning := classification_warning(h):
        lines.append(warning)
    for a in h.alerts:
        lines.append(f"Warning · {a.year} · {a.title_en}")
    for p in h.periods:
        group = f"{short_codes(p.categories)} · " if p.categories else ""
        lines.append(f"{p.span}  {group}{short_codes(p.codes)}  {' / '.join(p.recall)}  {p.label}".rstrip())
    for change in h.visible_changes:
        lines.append(f"{change.year}  {event_label(change)}  {sides(change)}")
        lines.extend(f"  {note}" for note in event_notes(h, change))
        if h.detail == "all" and change.note and change.origin != "observation":
            lines.append(f"  {change.note}")
    if h.detail == "all":
        for entry, source, note in annual(h):
            page = f"p. {source.page}" if source and source.page else "no printed page"
            lines.append(f"{entry.year}  {entry.code}  {entry.label_fa}  {page}")
            if isinstance(entry, Item):
                lines.append(f"  Printed: {entry.printed or '—'}   Intended: {entry.intended}")
            if note:
                lines.append(f"  {note}")
    return "\n".join(lines)
