"""Legacy release layouts built with a small, real subset of the retired bundle hierarchy."""

import json
import shutil
from pathlib import Path

import pytest

from hiesir_codebook import csv_io, package
from hiesir_codebook.storage.columns import LEGACY_BUNDLES
from hiesir_codebook.storage.schema import table_schema

HERE = Path(__file__).parent


@pytest.fixture
def legacy_release(tmp_path):
    def make(version):
        folder = package.write(HERE.parent / "output/5_results", tmp_path / version, "test", "")
        path = folder / "datapackage.json"
        manifest = json.loads(path.read_text(encoding="utf8"))
        manifest["version"] = version
        resources = manifest["resources"]
        if version.startswith(("0.3.", "0.4.")):
            resources[:] = [r for r in resources if r["name"] != "questionnaire_corrections"]
            (folder / "questionnaire_corrections.csv").unlink()
        if version.startswith("0.3."):
            for r in resources:
                if r["name"] in {"changes", "group_header_changes"}:
                    table = folder / r["path"]
                    columns = [k for k in csv_io.columns(table) if k not in {"agent", "checked"}]
                    rows = [{k: row[k] for k in columns} for row in csv_io.read(table)]
                    csv_io.write(table, columns, rows, bom=False)
                    r["schema"] = table_schema(r["path"], columns)
        for name, columns in LEGACY_BUNDLES.items():
            shutil.copyfile(HERE / "fixtures/legacy_bundles" / name, folder / name)
            resources.append({"name": name[:-4], "path": name, "schema": table_schema(name, columns)})
        path.write_text(json.dumps(manifest), encoding="utf8")
        return folder

    return make
