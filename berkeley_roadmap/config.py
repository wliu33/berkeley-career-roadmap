"""Project paths and settings."""

from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
COURSES_DIR = DATA_DIR / "courses"
OUTPUT_DIR = Path(os.environ.get("ROADMAP_OUTPUT_DIR", PROJECT_ROOT / "output"))
DB_PATH = Path(os.environ.get("ROADMAP_DB_PATH", PROJECT_ROOT / "output" / "roadmap.sqlite"))

DEFAULT_CATALOG_YEAR = "2025-26"
CATALOG_BASE_URL = "https://undergraduate.catalog.berkeley.edu"
USER_AGENT = "berkeley-career-roadmap/0.1 (educational project; respectful rate limits)"


def load_dotenv(path: Path = PROJECT_ROOT / ".env") -> None:
    """Minimal .env loader (avoids an extra dependency). Existing env vars win."""
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
