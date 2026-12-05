from datetime import date
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).parent
DB_PATH = BASE_DIR / "flock.db"
SCHEMA_PATH = BASE_DIR / "schema.sql"
BACKUP_DIR = BASE_DIR / "backups"


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA busy_timeout = 5000;")
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db() -> None:
    if not SCHEMA_PATH.exists():
        raise FileNotFoundError(f"Missing schema file: {SCHEMA_PATH}")
    with get_db() as conn:
        conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
    auto_backup_db()


def auto_backup_db(keep_days: int = 14) -> Path | None:
    """Create one safe SQLite hot-backup per day and prune backups older than keep_days."""
    if not DB_PATH.exists() or DB_PATH.stat().st_size == 0:
        return None

    BACKUP_DIR.mkdir(exist_ok=True)
    today_file = BACKUP_DIR / f"flock_{date.today().isoformat()}.db"
    if not today_file.exists():
        with sqlite3.connect(DB_PATH) as src, sqlite3.connect(today_file) as dst:
            src.backup(dst)
        print(f"[BACKUP] Saved daily database snapshot -> {today_file}")

    existing = sorted(BACKUP_DIR.glob("flock_*.db"))
    for old_file in existing[:-keep_days]:
        old_file.unlink(missing_ok=True)

    return today_file
