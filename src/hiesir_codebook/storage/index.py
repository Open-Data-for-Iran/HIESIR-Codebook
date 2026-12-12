"""Lookup indexes over one validated snapshot of the codebook."""

from __future__ import annotations

from collections import defaultdict

from ..classifications import Classification, questionnaire_from_rows
from .loader import Tables

ItemKey = tuple[int, str]


class Index:
    def __init__(self, tables: Tables):
        self.years = tuple(
            sorted(
                year
                for year, status in tables.years.select("year", "status").iter_rows()
                if status == "covered"
            )
        )
        if not self.years:
            raise ValueError("years.csv: no year has status 'covered'")

        groups = {r["group_id"]: r for r in tables.groups.iter_rows(named=True)}
        self.group_ids: dict[ItemKey, str] = {}
        group_observations: dict[str, set[ItemKey]] = defaultdict(set)
        self.pdf_urls = {
            year: url for year, url in tables.pdfs.select("year", "url").iter_rows() if year in self.years
        }
        self.sections = {(r["year"], r["section"]): r for r in tables.sections.iter_rows(named=True)}
        self.headers = {(r["year"], r["code"]): r for r in tables.headers.iter_rows(named=True)}
        self.corrections: dict[tuple[int, str, str], list[dict]] = defaultdict(list)
        if "questionnaire_corrections" in tables:
            for row in tables.questionnaire_corrections.iter_rows(named=True):
                action = row["action"]
                kind = (
                    "section"
                    if action == "add_section"
                    else "category"
                    if action.endswith("_header")
                    else "item"
                )
                self.corrections[row["year"], kind, row["code"]].append(row)
        alerts = {r["alert_id"]: r for r in tables.alerts.iter_rows(named=True)}
        self.alerts: dict[str, list[dict]] = defaultdict(list)
        for aid, sid in tables.alert_series.select("alert_id", "series_id").iter_rows():
            self.alerts[sid].append(alerts[aid])
        self.recall = dict(tables.series.select("series_id", "recall_period").iter_rows())
        series_codes = dict(tables.series.select("series_id", "expenditure_code").iter_rows())
        annual: dict[int, list[dict]] = {year: [] for year in self.years}
        self.annual_offsets: dict[int, list[int]] = {year: [] for year in self.years}
        self.items: dict[ItemKey, int] = {}
        numeric: dict[tuple[int, int], list[str]] = defaultdict(list)
        observations: dict[str, list[ItemKey]] = defaultdict(list)
        for offset, row in enumerate(tables.items.iter_rows(named=True)):
            year, code, sid = row["year"], row["expenditure_code"], row["series_id"]
            if year not in annual:
                raise ValueError(f"items.csv: year {year} is not covered in years.csv")
            if series_codes.get(sid) != code:
                raise ValueError(f"items.csv: {year} {code} disagrees with series_id {sid}")
            annual[year].append(row)
            for level in (2, 3, 4):
                gid = row[f"group_l{level}"]
                if gid:
                    key = year, groups[gid]["code"]
                    if self.group_ids.setdefault(key, gid) != gid:
                        raise ValueError(f"groups.csv: ambiguous annual category {key}")
                    group_observations[gid].add(key)
            self.annual_offsets[year].append(offset)
            self.items[year, code] = offset
            numeric[year, int(code)].append(code)
            observations[sid].append((year, code))
        self.numeric = {key: tuple(sorted(values)) for key, values in numeric.items()}
        self.observations = {sid: tuple(sorted(keys)) for sid, keys in observations.items()}
        self.group_observations = {gid: tuple(sorted(keys)) for gid, keys in group_observations.items()}
        self.classifications = {
            ("questionnaire", year): questionnaire_from_rows(year, rows, groups)
            for year, rows in annual.items()
        }

        self.participants: dict[str, dict[str, tuple[str, ...]]] = {}
        incoming: dict[str, list[str]] = defaultdict(list)
        outgoing: dict[str, list[str]] = defaultdict(list)
        for table, kind, participants in (
            ("changes", "series", "change_series"),
            ("group_header_changes", "group", "group_header_change_groups"),
            ("group_changes", "group", None),
        ):
            links = None
            if participants:
                links = set(tables[participants].select("change_id", "side", f"{kind}_id").iter_rows())
            for row in tables[table].sort("year", "change_id").iter_rows(named=True):
                cid = row["change_id"]
                self.participants[cid] = {}
                for side, direction in (("from", outgoing), ("to", incoming)):
                    column = f"{side}_{kind}"
                    ids = tuple((row[column] or "").split())
                    if not ids:
                        raise ValueError(f"{table}.csv: {cid} has no {column}")
                    self.participants[cid][side] = ids
                    for participant in ids:
                        if links is not None:
                            link = (cid, side, participant)
                            if link not in links:
                                raise ValueError(
                                    f"{table}.csv: {column} {link} missing from {participants}.csv"
                                )
                            links.remove(link)
                        direction[participant].append(cid)
            if links:
                raise ValueError(f"{participants}.csv: unexpected change_id, side, {kind}_id {min(links)}")
        self.incoming = {sid: tuple(ids) for sid, ids in incoming.items()}
        self.outgoing = {sid: tuple(ids) for sid, ids in outgoing.items()}

    def check_year(self, year: int) -> None:
        if not isinstance(year, int) or isinstance(year, bool):
            raise TypeError(f"Expected an integer year, got {year!r}")
        if year not in self.years:
            raise ValueError(f"Unsupported year {year}. Covered years: {self.years}")

    def item_offset(self, year: int, code: str | int) -> int:
        self.check_year(year)
        if isinstance(code, int):
            matches = self.numeric[year, code]
            if len(matches) != 1:
                raise ValueError(f"Ambiguous code {code} in {year}: {matches}")
            code = matches[0]
        return self.items[year, code]

    def register(self, scheme: Classification) -> None:
        self.check_year(scheme.year)
        key = scheme.name, scheme.year
        if key in self.classifications:
            raise ValueError(f"Classification already registered: {key}")
        universe = self.classifications["questionnaire", scheme.year].universe
        if unknown := scheme.universe - universe:
            raise ValueError(f"{key}: unknown expenditure_code {min(unknown)}")
        self.classifications[key] = scheme
