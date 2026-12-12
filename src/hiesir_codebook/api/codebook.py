"""The offline research interface to one local data snapshot."""

from __future__ import annotations

from pathlib import Path

from ..classifications import Classification
from ..storage.index import Index
from ..storage.loader import Tables, load


class Codebook:
    """Open a results directory or an unpacked release without building or downloading."""

    def __init__(self, path: str | Path):
        self._version, self._tables = load(Path(path))
        self._index = Index(self._tables)

    @property
    def version(self) -> str | None:
        """Data release version, or None for a local build without a descriptor."""
        return self._version

    @property
    def years(self) -> tuple[int, ...]:
        """Covered years only. The full inventory is in tables.years."""
        return self._index.years

    @property
    def tables(self) -> Tables:
        """Typed Polars tables by name, for example cb.tables.items."""
        return self._tables

    @property
    def classifications(self) -> tuple[str, ...]:
        return tuple(sorted({name for name, _ in self._index.classifications}))

    def classification(self, name: str = "questionnaire", *, year: int) -> Classification:
        """Get one annual membership view by name and year."""
        self._index.check_year(year)
        return self._index.classifications[name, year]

    def register(self, classification: Classification) -> None:
        """Add a local annual scheme to this instance without replacing existing data."""
        self._index.register(classification)
