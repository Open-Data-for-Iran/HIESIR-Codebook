"""Read a local results directory or an unpacked 0.3.x through 0.5.x release offline."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from pathlib import Path

import polars as pl

from .. import csv_io
from .columns import BY_FILE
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


def _manifest(path: Path) -> tuple[str, dict[str, list[str]]]:
    """Validate the descriptor. Only open fixed paths from the installed schema."""
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"{path}: {exc}") from exc
    if not isinstance(data, dict) or data.get("name") != NAME:
        raise ValueError(f"{path}: expected package name {NAME}")
    version = data.get("version")
    if not isinstance(version, str) or not re.fullmatch(r"0\.[345]\.[0-9]+", version):
        raise ValueError(f"{path}: unsupported version {version!r}, expected 0.3.x through 0.5.x")
    headers = {}
    try:
        for resource in data["resources"]:
            file = resource["path"]
            if file not in BY_FILE or file in headers or resource["name"] != file[:-4]:
                raise ValueError(f"{path}: unexpected or duplicate resource {file!r}")
            fields = resource["schema"]["fields"]
            expected = table_schema(file, BY_FILE[file])
            for key in ("primaryKey", "foreignKeys"):
                if resource["schema"].get(key, []) != expected.get(key, []):
                    raise ValueError(f"{path}: {file} incompatible {key}")
            headers[file] = [f["name"] for f in fields]
            for f in fields:
                name = f["name"]
                if name not in BY_FILE[file] or f["type"] != field(file, name)["type"]:
                    raise ValueError(f"{path}: {file} incompatible field {name!r}")
    except (KeyError, TypeError) as exc:
        raise ValueError(f"{path}: malformed resource or field: {exc}") from exc
    missing = BY_FILE.keys() - headers.keys()
    if not version.startswith("0.5."):
        missing.discard("questionnaire_corrections.csv")
    if missing:
        raise ValueError(f"{path}: missing resources {sorted(missing)}")
    return version, headers


def _read(path: Path, declared: list[str] | None, version: str | None) -> pl.DataFrame:
    header = csv_io.columns(path)
    expected = BY_FILE[path.name]
    if path.name in ("changes.csv", "group_header_changes.csv") and (
        (version and version.startswith("0.3.")) or (version is None and "checked" not in header)
    ):
        expected = [column for column in expected if column not in ("checked", "agent")]
    if sorted(header) != sorted(expected):
        raise ValueError(f"{path}: expected columns {expected}, found {header}")
    if declared is not None and header != declared:
        raise ValueError(f"{path}: columns {header} differ from datapackage.json {declared}")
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
            raise ValueError(f"{path}: missing or invalid {name}")
    if frame.select(key).is_duplicated().any():
        raise ValueError(f"{path}: duplicate key {key}")
    return frame


def load(folder: Path) -> tuple[str | None, Tables]:
    if not folder.is_dir():
        raise NotADirectoryError(f"Expected a results directory or unpacked release: {folder}")
    descriptor = folder / "datapackage.json"
    version, headers = _manifest(descriptor) if descriptor.exists() else (None, {})
    frames = {}
    for file in BY_FILE:
        if file == "questionnaire_corrections.csv" and (
            (version and file not in headers) or (not version and not (folder / file).exists())
        ):
            continue
        frames[file[:-4]] = _read(folder / file, headers.get(file), version)
    for file, (_, _, relationships) in RESOURCES.items():
        if file[:-4] not in frames:
            continue
        for columns, target, keys in relationships:
            values = frames[file[:-4]].select(columns).drop_nulls()
            missing = values.join(frames[target].select(keys), left_on=columns, right_on=keys, how="anti")
            if not missing.is_empty():
                raise ValueError(f"{file}: {columns}={missing.row(0)} missing from {target}.csv {keys}")
    return version, Tables(frames)
