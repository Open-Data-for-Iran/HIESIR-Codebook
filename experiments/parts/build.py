"""Compile the hand-authored sample into an offline inspector and exact references."""

import itertools
import json
import re
from collections import Counter, defaultdict
from html import escape
from pathlib import Path

import polars as pl

from hiesir_codebook import read_table, write_table

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def rows(table):
    return read_table(ROOT / "output/5_results" / f"{table}.csv").to_dicts()


def entries(value):
    return [entry.strip() for entry in value.split("|")] if value else []


def load_readings(curated=ROOT / "curated"):
    readings = {}
    for row in read_table(curated / "2_corrected/parts.csv").iter_rows(named=True):
        label = row["label_fa"]
        if not label or label in readings or not row["members"]:
            raise ValueError(f"Missing or duplicate reading for {label}")
        if row["example_residual"] and not row["examples"]:
            raise ValueError(f"Example residual without examples for {label}")
        members = entries(row["members"])
        if not all(members):
            raise ValueError(f"Empty member for {label}")
        qualifier, scope = row["qualifiers"], row["qualifier_scope"]
        if (
            bool(qualifier) != bool(scope)
            or "|" in qualifier
            or (scope and scope != "all" and members.count(scope) != 1)
        ):
            raise ValueError(f"Invalid qualifier or scope for {label}")
        expressions = ["|".join(filter(None, [row["prefix"], member, row["suffix"]])) for member in members]
        qualified = {
            expr for expr, member in zip(expressions, members, strict=True) if scope in ("all", member)
        }
        readings[label] = {
            "label": label,
            "case": row["case"],
            "parts": expressions,
            "qualified": qualified,
            "qualifier": qualifier,
            "items": [],
            "note": row["note"],
            "examples": [
                "|".join(filter(None, [row["example_prefix"], example]))
                for example in entries(row["examples"])
            ],
            "exclusions": entries(row["exclusions"]),
            "residual": row["residual"],
            "example_residual": row["example_residual"],
            "unresolved": row["unresolved"],
        }
    rules = read_table(curated / "3_items/composition_rules.csv").to_dicts()
    index = {}
    for number, rule in enumerate(rules, 1):
        key = rule["case"], rule["level"], rule["heading"]
        if key in index:
            raise ValueError(f"Invalid or duplicate rule {key}")
        if rule["reference_role"] and (
            rule["reference_role"] not in {"referenced", "possible_reference"}
            or not rule["phrase"]
            or rule["members"]
            or rule["connector"]
        ):
            raise ValueError(f"Invalid reference rule {key}")
        if (rule["prefix"] and not rule["members"]) or any(not m for m in entries(rule["members"])):
            raise ValueError(f"Missing heading member for {key}")
        if not rule["phrase"] and (any(rule[k] for k in ("connector", "prefix", "members"))):
            raise ValueError(f"Missing composition phrase for {key}")
        index[key] = number, rule
    bindings = {}
    used = set()
    headers = {(r["year"], r["group_id"]): r["label_fa"] for r in rows("headers")}
    for row in rows("items"):
        reading = readings.get(row["label_fa"])
        if not reading:
            continue
        matches = []
        for level in ("2", "3", "4"):
            title = headers.get((row["year"], row["group_l" + level]))
            match = index.get((reading["case"], level, title))
            if match:
                matches.append(match)
        key = int(row["year"]), row["expenditure_code"]
        if len(matches) > 1:
            raise ValueError(f"Ambiguous composition rules for {key}")
        if matches:
            used.add(matches[0][0])
        reading["items"].append((*key, matches[0] if matches else None))
        bindings[key] = reading
    if len(used) != len(rules):
        raise ValueError(f"Unused composition rules: {sorted(set(range(1, len(rules) + 1)) - used)}")
    for row in read_table(curated / "3_items/part_inferences.csv").iter_rows(named=True):
        key = int(row["year"]), row["code"]
        reading = bindings[key]
        if not row["residual"] or reading["residual"] != row["residual"]:
            raise ValueError(f"Stale inference for {key}")
        source = int(row["source_year"]), row["source_code"]
        name = row["fragment"]
        matches = [
            expr for expr in bindings.get(source, {}).get("examples", []) if expr.split("|")[-1] == name
        ]
        reading.setdefault("candidates", {}).setdefault(key, []).append(
            (*source, matches[0] if matches else name)
        )
    if any(not reading["items"] for reading in readings.values()):
        raise ValueError("Every sample reading needs an annual example")
    return list(readings.values())


def span(source, expression):
    """Resolve an exact fragment, requiring a one-based @occurrence for repeated strings."""
    fragment, _, occurrence = expression.partition("@")
    matches = list(re.finditer(re.escape(fragment), source["text"]))
    if not fragment or (not occurrence and len(matches) != 1):
        raise ValueError(f"{expression!r} has {len(matches)} matches in {source}")
    n = int(occurrence or 1)
    if not 1 <= n <= len(matches):
        raise ValueError(f"Missing occurrence {expression!r} in {source}")
    start, end = matches[n - 1].span()
    return {"source": source["id"], "start": start, "end": end, "quote": fragment}


def compose(parts, heading, rule):
    """Build alternative readings. Connector words have no questionnaire offsets."""
    if not rule["phrase"]:
        return []
    whole = span(heading, rule["phrase"])
    if rule["reference_role"]:
        return compose_reference(parts, whole, rule["reference_role"])
    variants = [("combined", [whole])]
    for member in entries(rule["members"]):
        refs = [span(heading, term) for term in (rule["prefix"], member) if term]
        if not refs or any(r["start"] < whole["start"] or r["end"] > whole["end"] for r in refs):
            raise ValueError(f"Member outside inherited phrase: {member}")
        variants.append(("expanded", refs))
    out = []
    for part in parts:
        if part["role"] != "explicit":
            continue
        for role, inherited in variants:
            refs = part["spans"] + inherited
            if any(a["source"] == b["source"] and a["end"] > b["start"] for a, b in itertools.pairwise(refs)):
                raise ValueError(f"Invalid composition order for {part['text']}")
            connector = rule["connector"]
            text = " ".join(filter(None, [part["text"], connector, *(r["quote"] for r in inherited)]))
            out.append({"role": role, "text": text, "connector": connector, "spans": refs})
    return out


def compose_reference(parts, phrase, role):
    """Replace the shared reference once per action, keeping the whole heading phrase."""
    pointers = [p for p in parts if p["role"] == "unresolved"]
    actions = [p for p in parts if p["role"] == "explicit"]
    if len(pointers) != 1 or not actions:
        raise ValueError("Expected one shared reference")
    pointer = pointers[0]["spans"][0]
    out = []
    for action in actions:
        if action["spans"][-1] != pointer:
            raise ValueError(f"Expected a shared reference suffix for {action['text']}")
        refs = [*action["spans"][:-1], phrase]
        out.append(
            {"role": role, "text": " ".join(r["quote"] for r in refs), "spans": refs, "reference": pointer}
        )
    pointers[0]["role"] = "reference"
    return out


def compile_sample(readings):
    headers = {(int(r["year"]), r["group_id"]): r for r in rows("headers")}
    items = {(int(r["year"]), r["expenditure_code"]): r for r in rows("items")}
    sources = {}
    records = []
    seen = set()

    def item_source(year, code):
        row = items[year, code]
        key = f"{year}/item/{code}"
        return sources.setdefault(key, {"id": key, "text": row["label_fa"], "page": row["page"]})

    for reading in readings:
        for year, code, match in reading["items"]:
            row = items[year, code]
            src = item_source(year, code)
            if src["text"] != reading["label"] or (year, code) in seen:
                raise ValueError(f"Stale or repeated annotation for {year}/{code}")
            seen.add((year, code))
            record = {
                "case": reading["case"],
                "year": year,
                "code": code,
                "item": src["id"],
                "printed": row["printed"],
                "headings": [
                    header["label_fa"]
                    for n in (2, 3, 4)
                    if (header := headers.get((year, row[f"group_l{n}"])))
                ],
                "note": reading.get("note", ""),
                "parts": [],
            }
            for field, role in (
                ("parts", "explicit"),
                ("examples", "example"),
                ("example_residual", "example_residual"),
                ("exclusions", "exclusion"),
                ("residual", "residual"),
                ("unresolved", "unresolved"),
            ):
                expressions = reading.get(field)
                if not expressions:
                    continue
                for expr in [expressions] if isinstance(expressions, str) else expressions:
                    refs = [span(src, term) for term in expr.split("|")]
                    if any(a["end"] > b["start"] for a, b in itertools.pairwise(refs)):
                        raise ValueError(f"Out-of-order fragments for {expr}")
                    if role == "explicit" and expr in reading["qualified"]:
                        refs.append(span(src, reading["qualifier"]) | {"role": "qualifier"})
                        refs.sort(key=lambda ref: ref["start"])
                        if any(a["end"] > b["start"] for a, b in itertools.pairwise(refs)):
                            raise ValueError(f"Overlapping qualifier for {expr}")
                    text = " ".join(ref["quote"] for ref in refs)
                    record["parts"].append({"text": text, "role": role, "spans": refs})
            for later, other, name in reading.get("candidates", {}).get((year, code), []):
                # Only the residual is present here. The name belongs to a later item.
                cited = [span(item_source(later, other), term) for term in name.split("|")]
                refs = [span(src, reading["residual"]), *cited]
                text = " ".join(ref["quote"] for ref in cited)
                record["parts"].append({"text": text, "role": "hypothesis", "spans": refs})
            record["compositions"] = []
            if match:
                number, rule = match
                level = rule["level"]
                group = row[f"group_l{level}"]
                header = headers[year, group]
                key = f"{year}/L{level}/{group}"
                sources[key] = {
                    "id": key,
                    "text": header["label_fa"],
                    "page": header["page"],
                    "code": header["code"],
                }
                record["context"] = span(sources[key], rule["heading"])
                record["rule"] = number
                record["rule_note"] = rule["note"]
                record["compositions"] = compose(record["parts"], sources[key], rule)
            records.append(record)
    return {"sources": sources, "records": records}


def evidence(data, refs, heading=None):
    html = []
    for key in dict.fromkeys(ref["source"] for ref in refs):
        src = data["sources"][key]
        text = src["text"]
        ranges = [ref for ref in refs if ref["source"] == key]
        pos = 0
        highlighted = ""
        for ref in sorted(ranges, key=lambda ref: ref["start"]):
            start, end = ref["start"], ref["end"]
            mark = '<mark class="qualifier">' if ref.get("role") == "qualifier" else "<mark>"
            highlighted += escape(text[pos:start]) + mark + escape(text[start:end]) + "</mark>"
            pos = end
        tag = "aside" if key == heading else "div"
        offsets = " + ".join(f"[{r['start']}, {r['end']})" for r in ranges)
        html.append(
            f"<{tag}><small>{escape(key)} · p. {src['page']} · {offsets}</small>"
            f'<div lang="fa" dir="rtl">{highlighted}{escape(text[pos:])}</div></{tag}>'
        )
    return "".join(html)


def fallback(data):
    """Native disclosure controls keep all the evidence usable in script-restricted previews."""
    html = ['<section id="reader"><p>Expand an item, then a part to see its highlighted sources.</p>']
    for row in data["records"]:
        label = data["sources"][row["item"]]["text"]
        html.append(
            f"<details><summary>{escape(row['case'])} · {row['year']} / {row['code']} "
            f'<bdi lang="fa">{escape(label)}</bdi></summary>'
        )
        html.append(f"<p>{escape(row['note'])}</p>")
        if row.get("rule_note"):
            html.append(f"<p>{escape(row['rule_note'])}</p>")
        for part in row["parts"] + row["compositions"]:
            html.append(
                f"<details><summary>{escape(part['role'].replace('_', ' '))} · "
                f'<bdi lang="fa">{escape(part["text"])}</bdi></summary>'
            )
            refs = part["spans"]
            if "reference" in part:
                refs = [*refs, part["reference"]]
            if "context" in row and not any(r["source"] == row["context"]["source"] for r in refs):
                refs = [*refs, row["context"]]
            html.append(evidence(data, refs, row.get("context", {}).get("source")))
            html.append("</details>")
        html.append(f'<p>Printed wording <bdi lang="fa">{escape(row["printed"])}</bdi></p></details>')
    return "".join(html) + "</section>"


def survey(readings, out):
    """Flag visible wording patterns for triage. Multiple flags can apply to one label."""
    patterns = {
        "list": r"،| و ",
        "parentheses": r"\(",
        "examples": r"شامل|از قبیل|مانند|نظیر|مثل ",
        "residual": r"سایر|نظایر|غیره|امثال",
        "exclusion": r"به استثنا|ب(?:ه[ ‌]?)?جز",
        "reference": r"\b(?:فوق|مذکور|یادشده)\b|بالا[ی ]",
    }
    annotated = {reading["label"] for reading in readings}
    grouped = defaultdict(list)
    for row in rows("items"):
        grouped[row["label_fa"]].append(row)
    counts = Counter()
    inventory = []
    for label, group in grouped.items():
        flags = [name for name, pattern in patterns.items() if re.search(pattern, label)]
        counts.update(flags or ["unflagged"])
        inventory.append(
            {
                "label_fa": label,
                "annual_items": len(group),
                "first_year": group[0]["year"],
                "example_code": group[0]["expenditure_code"],
                "flags": "|".join(flags),
                "annotated": str(label in annotated).lower(),
            }
        )
    write_table(pl.DataFrame(inventory, schema=list(inventory[0])), out / "inventory.csv")
    print(len(inventory), "labels", dict(counts))


def main():
    readings = load_readings()
    data = compile_sample(readings)
    out = ROOT / "dist/parts"
    out.mkdir(parents=True, exist_ok=True)
    survey(readings, out)
    payload = json.dumps(data, ensure_ascii=False, indent=2)
    (out / "parts.json").write_text(payload, encoding="utf8")
    template = (HERE / "preview.html").read_text(encoding="utf8")
    template = template.replace("<!--READER-->", fallback(data))
    html = template.replace("/*DATA*/", payload.replace("<", r"\u003c"))
    (out / "index.html").write_text(html, encoding="utf8")
    # Serve only the page, without exposing other local build artifacts.
    (out / "public").mkdir(exist_ok=True)
    (out / "public/index.html").write_text(html, encoding="utf8")
    print(f"{len(readings)} readings, {len(data['records'])} annual items in {out}")


if __name__ == "__main__":
    main()
