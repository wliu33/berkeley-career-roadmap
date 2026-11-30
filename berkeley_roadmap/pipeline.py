"""ETL orchestration: seed YAML -> validation -> SQLite, plus catalog loading for the app."""

from __future__ import annotations

from pathlib import Path

from .config import DATA_DIR, DB_PATH
from .data_collection.seed_loader import ValidationReport, load_seed
from .database import repository
from .models import Catalog


def ingest(data_dir: Path = DATA_DIR, db_path: Path = DB_PATH) -> tuple[ValidationReport, dict[str, int]]:
    catalog, report = load_seed(data_dir)
    if not report.ok:
        return report, {}
    return report, repository.write_catalog(catalog, db_path)


def _seed_mtime(data_dir: Path) -> float:
    return max(p.stat().st_mtime for p in data_dir.rglob("*.yaml"))


def get_catalog(catalog_year: str | None = None, data_dir: Path = DATA_DIR, db_path: Path = DB_PATH) -> Catalog:
    """Read from SQLite, re-running the ETL first if the seed files changed."""
    if not db_path.exists() or _seed_mtime(data_dir) > db_path.stat().st_mtime:
        report, _ = ingest(data_dir, db_path)
        if not report.ok:
            raise ValueError("Seed data failed validation:\n" + "\n".join(report.errors))
    return repository.read_catalog(db_path, catalog_year)
