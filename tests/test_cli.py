"""The command line: every command is listed, loads, and parses its options."""

import subprocess
import sys
from pathlib import Path

import pytest

from hiesir_codebook.cli import LAZY, app, main, repository

ROOT = Path(__file__).resolve().parents[1]


def test_help_lists_every_command(capsys):
    assert main(["--help"]) == 0
    out = capsys.readouterr().out
    for name in ["build", "extract", *(name for name, *_ in LAZY)]:
        assert name in out, name


@pytest.mark.parametrize("name", [name for name, *_ in LAZY])
def test_each_lazy_command_loads(name, capsys):
    """A lazy command is imported only when it runs: --help on it catches a bad import path."""
    assert main([name, "--help"]) == 0
    assert "Usage:" in capsys.readouterr().out


def test_options_reach_the_function():
    _, bound, _ = app.parse_args(
        ["correct", "--check", "--usage", "a.csv"], print_error=False, exit_on_error=False
    )
    assert bound.kwargs == {"check": True, "usage": Path("a.csv")}
    _, bound, _ = app.parse_args(["build", "--no-extract"], print_error=False, exit_on_error=False)
    assert bound.kwargs == {"no_extract": True}
    _, bound, _ = app.parse_args(["pdfs", "download", "1386", "1390"], print_error=False, exit_on_error=False)
    assert bound.args == ([1386, 1390],)


def test_the_command_runs_from_the_repository_root(monkeypatch, capsys, tmp_path):
    """The paths are relative to the repository: under it the command moves
    to its root, outside one it stays where it is."""
    assert repository(ROOT / "docs" / "assets") == ROOT
    monkeypatch.chdir(ROOT / "docs")
    assert main(["--help"]) == 0
    assert Path.cwd() == ROOT
    assert "paths are relative to the repository" in capsys.readouterr().err
    assert repository(tmp_path) is None
    monkeypatch.chdir(tmp_path)
    assert main(["--help"]) == 0
    assert Path.cwd() == tmp_path.resolve()


def test_without_the_build_extra_the_command_says_what_is_missing():
    code = "import sys; sys.modules['cyclopts'] = None; import hiesir_codebook; hiesir_codebook.main([])"
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert r.returncode == 1
    assert "build dependencies" in r.stderr and "Traceback" not in r.stderr


@pytest.mark.parametrize("module", ["cli", "results", "package", "explorer", "metrics", "correction.correct"])
def test_only_the_extraction_loads_the_pdf_libraries(module):
    """--help stays quick, and a stage that reads no PDF needs no PDF library."""
    code = (
        f"import sys, hiesir_codebook.{module}; "
        "print([m for m in ('dabir', 'playa', 'fontTools') if m in sys.modules])"
    )
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=ROOT)
    assert (r.returncode, r.stdout.strip()) == (0, "[]"), r.stderr
