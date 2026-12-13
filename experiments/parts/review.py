"""Review individual curated rows without changing generated evidence."""

from collections import defaultdict
from pathlib import Path
from tempfile import NamedTemporaryFile

import polars as pl

from hiesir_codebook import read_table, write_table

from .build import ROOT, compile_sample, load_readings

FILES = {
    "Descriptions": "2_corrected/parts.csv",
    "Composition rules": "3_items/composition_rules.csv",
    "Inferences": "3_items/part_inferences.csv",
}


def set_checked(path: Path, expected: dict, checked: bool):
    """Refuse a stale or ambiguous selection. Preserve other reviewers' edits."""
    rows = read_table(path).to_dicts()
    matches = [r for r in rows if r == expected]
    if len(matches) != 1:
        raise ValueError("The selected row changed or is duplicated. Refresh before reviewing again.")
    matches[0]["checked"] = str(checked).lower()
    with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        temporary = Path(tmp.name)
    try:
        write_table(pl.DataFrame(rows, schema=list(rows[0])), temporary)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
    expected["checked"] = matches[0]["checked"]


class Review:
    def __init__(self, kind, curated=ROOT / "curated"):
        self.kind = kind
        self.path = curated / FILES[kind]
        self.rows = read_table(self.path).to_dicts()
        self.data = compile_sample(load_readings(curated))
        by_label = defaultdict(list)
        by_rule = defaultdict(list)
        by_item = {}
        for record in self.data["records"]:
            by_rule[record.get("rule")].append(record)
            by_label[self.data["sources"][record["item"]]["text"]].append(record)
            by_item[str(record["year"]), record["code"]] = record
        self.examples = []
        for number, row in enumerate(self.rows, 1):
            if row["checked"] not in {"true", "false"}:
                raise ValueError(f"Invalid checked value in {self.path}")
            if kind == "Descriptions":
                self.examples.append(by_label[row["label_fa"]])
            elif kind == "Composition rules":
                self.examples.append(by_rule[number])
            else:
                self.examples.append([by_item[row["year"], row["code"]]])

    def table(self):
        for i, (row, examples) in enumerate(zip(self.rows, self.examples, strict=True)):
            first = examples[0]
            years = [r["year"] for r in examples]
            yield {
                "row": i + 1,
                "checked": row["checked"] == "true",
                "case": first["case"],
                "annual items": len(examples),
                "years": f"{min(years)}–{max(years)}" if min(years) != max(years) else str(min(years)),
                "codes": ", ".join(sorted({r["code"] for r in examples})),
                "label": row.get("heading") or self.data["sources"][first["item"]]["text"],
                "decision": (" ".join([row["connector"], row["phrase"]]).strip() or "Cite heading only")
                if self.kind == "Composition rules"
                else row.get("members") or row.get("fragment") or row.get("residual"),
                **(
                    {"qualifier": row["qualifiers"], "applies to": row["qualifier_scope"]}
                    if self.kind == "Descriptions"
                    else {}
                ),
                "agent": row["agent"],
                "note": row.get("note", first["note"]),
            }

    def card(self, i):
        row = self.rows[i]
        examples = self.examples[i]
        first = examples[0]
        sources = self.data["sources"]
        parts = [p for p in first["parts"] if p["role"] != "hypothesis"]
        if self.kind == "Inferences":
            other = f"{row['source_year']}/item/{row['source_code']}"
            parts = [
                p
                for p in first["parts"]
                if p["role"] == "hypothesis"
                and p["spans"][-1]["quote"] == row["fragment"]
                and p["spans"][-1]["source"] == other
            ]
            if len(parts) != 1:
                raise ValueError("Expected one inference per source and fragment")
        views = []
        keys = set()
        for rec in examples:
            visible = (
                parts if self.kind == "Inferences" else [p for p in rec["parts"] if p["role"] != "hypothesis"]
            )
            composed = [] if self.kind == "Inferences" else rec["compositions"]
            keys.update(ref["source"] for p in visible + composed for ref in p["spans"])
            views.append({**rec, "parts": visible, "compositions": composed})
        return {
            "number": i + 1,
            "kind": self.kind,
            "agent": row["agent"],
            "checked": row["checked"] == "true",
            "rule": row if self.kind == "Composition rules" else None,
            "sources": {key: sources[key] for key in keys},
            "examples": views,
        }
