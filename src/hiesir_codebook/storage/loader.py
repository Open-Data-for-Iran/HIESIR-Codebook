"""Read a local results directory or an unpacked 0.3.x through 0.7.x release offline."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from pathlib import Path

import polars as pl

from .columns import BY_FILE, LEGACY_BUNDLES
from .schema import NAME, RESOURCES, field, table_schema

_TYPES = {"integer": pl.Int64, "number": pl.Float64, "string": pl.String, "boolean": pl.Boolean}


class Tables:
    """Named Polars tables. Cloning the handles protects indexed data from edits."""

    def __init__(self, frames: dict[str, pl.DataFrame]):
        self._frames = frames

    def __getitem__(self, name: str) -> pl.DataFrame:
        return self._frames[name].clone()

    def __getattr__(self, name: str) -> pl.DataFrame:
        if name in self._frames:
            return self[name]
        raise AttributeError(name)

    def __iter__(self) -> Iterator[str]:
        return iter(self._frames)

    def __len__(self) -> int:
        return len(self._frames)


def _layout(folder: Path, version: str | None) -> dict[str, list[str]]:
    """Resolve older releases here so the reader and publisher share validation."""
    layout = BY_FILE.copy()
    if version is None:
        legacy = any((folder / file).is_file() for file in LEGACY_BUNDLES)
        corrections = (folder / "questionnaire_corrections.csv").is_file()
    else:
        legacy = version.startswith(("0.3.", "0.4.", "0.5."))
        corrections = not version.startswith(("0.3.", "0.4."))
    if legacy:
        layout.update(LEGACY_BUNDLES)
    if not corrections:
        del layout["questionnaire_corrections.csv"]
    for file in ("changes.csv", "group_header_changes.csv"):
        if (
            version is None
            and "checked" not in pl.scan_csv(folder / file, infer_schema=False).collect_schema().names()
        ) or (version and version.startswith("0.3.")):
            layout[file] = [name for name in layout[file] if name not in ("checked", "agent")]
    return layout


def _manifest(path: Path, strict: bool) -> tuple[str, dict[str, list[str]]]:
    """Validate the descriptor. Only open fixed paths from the installed schema."""
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"{path}: {exc}") from exc
    if not isinstance(data, dict) or data.get("name") != NAME:
        raise ValueError(f"{path}: expected package name {NAME}")
    version = data.get("version")
    if not isinstance(version, str) or not re.fullmatch(r"0\.[34567]\.[0-9]+", version):
        raise ValueError(f"{path}: unsupported version {version!r}, expected 0.3.x through 0.7.x")
    layout = _layout(path.parent, version)
    headers = {}
    try:
        for resource in data["resources"]:
            file = resource["path"]
            if file not in layout or file in headers or resource["name"] != file[:-4]:
                raise ValueError(f"{path}: unexpected or duplicate resource {file!r}")
            fields = resource["schema"]["fields"]
            expected = table_schema(file, layout[file])
            for key in ("primaryKey", "foreignKeys"):
                if resource["schema"].get(key, []) != expected.get(key, []):
                    raise ValueError(f"{path}: {file} incompatible {key}")
            if strict and resource["schema"] != expected:
                raise ValueError(f"{path}: {file} incompatible schema")
            headers[file] = [f["name"] for f in fields]
            if sorted(headers[file]) != sorted(layout[file]):
                raise ValueError(f"{path}: {file} incompatible columns")
            for f in fields:
                name = f["name"]
                if name not in layout[file] or f["type"] != field(file, name)["type"]:
                    raise ValueError(f"{path}: {file} incompatible field {name!r}")
    except (KeyError, TypeError) as exc:
        raise ValueError(f"{path}: malformed resource or field: {exc}") from exc
    missing = layout.keys() - headers.keys()
    if missing:
        raise ValueError(f"{path}: missing resources {sorted(missing)}")
    return version, headers


def _read(path: Path, expected: list[str], problems: list[str], *, packaged: bool) -> pl.DataFrame:
    header = pl.scan_csv(path, infer_schema=False).collect_schema().names()
    if sorted(header) != sorted(expected) or (packaged and header != expected):
        raise ValueError(f"{path}: expected columns {expected}, found {header}")
    fields = [field(path.name, col) for col in header]
    schema = {f["name"]: _TYPES[f["type"]] for f in fields}
    try:
        frame = pl.read_csv(path, schema=schema, null_values="")
    except pl.exceptions.PolarsError as exc:
        raise ValueError(f"{path}: {exc}") from exc
    _, key, _ = RESOURCES[path.name]
    checks = {}
    for f in fields:
        name = f["name"]
        rules = f.get("constraints", {})
        col = pl.col(name)
        invalid = []
        if name in key or rules.get("required"):
            invalid.append(col.is_null())
        if "pattern" in rules:
            invalid.append(~col.str.contains(rules["pattern"]))
        if "enum" in rules:
            invalid.append(~col.is_in(rules["enum"]))
        if "minimum" in rules:
            invalid.append(col < rules["minimum"])
        if "maximum" in rules:
            invalid.append(col > rules["maximum"])
        if invalid:
            checks[name] = pl.any_horizontal(invalid).any()
    for name, bad in frame.select(**checks).row(0, named=True).items():
        if bad:
            problems.append(f"{path.name}: {name} does not match its schema (missing or invalid value)")
    if frame.select(key).is_duplicated().any():
        problems.append(f"{path.name}: duplicate key {key}")
    return frame


def load(folder: Path, *, strict: bool = False) -> tuple[str | None, Tables]:
    if not folder.is_dir():
        raise NotADirectoryError(f"Expected a results directory or unpacked release: {folder}")
    descriptor = folder / "datapackage.json"
    if strict or descriptor.exists():
        version, headers = _manifest(descriptor, strict)
    else:
        version, headers = None, _layout(folder, None)
    problems = []
    frames = {}
    for file, expected in headers.items():
        path = folder / file
        if strict:
            with path.open("rb") as stream:
                if stream.read(3) == b"\xef\xbb\xbf":
                    problems.append(f"{file}: has a BOM")
        frames[file[:-4]] = _read(path, expected, problems, packaged=version is not None)
    for file, (_, _, relationships) in RESOURCES.items():
        if file[:-4] not in frames:
            continue
        for columns, target, keys in relationships:
            values = frames[file[:-4]].select(columns).drop_nulls()
            missing = values.join(frames[target].select(keys), left_on=columns, right_on=keys, how="anti")
            if not missing.is_empty():
                problems.append(f"{file}: {columns}={missing.row(0)} is not in {target}.csv {keys}")
    if problems:
        raise ValueError(f"{folder}: {len(problems)} problems:\n" + "\n".join(problems[:30]))
    return version, Tables(frames)
