"""Seed or clean up only the marked Hands-on 7 demo alerts."""

import argparse
from contextlib import closing
from dataclasses import dataclass
import os
from pathlib import Path
import sqlite3
from tempfile import mkstemp


DEFAULT_DATABASE = Path(__file__).resolve().parents[1] / "netpulse.db"
DEFAULT_BACKUP_DIR = Path.home() / ".local" / "state" / "netpulse" / "backups"
DEMO_ALERTS = (
    ("[DEMO:netpulse-ho7-v1] Simulated device outage", "2026-01-01 12:00:00.000000"),
    ("[DEMO:netpulse-ho7-v1] Simulated repeat outage", "2026-01-01 12:05:00.000000"),
)
_DEMO_MATCH = "(message, timestamp) IN ((?, ?), (?, ?))"
_DEMO_PARAMS = tuple(value for alert in DEMO_ALERTS for value in alert)


@dataclass(frozen=True)
class DemoResult:
    backup_path: Path
    inserted_ids: tuple[int, ...] = ()
    existing_ids: tuple[int, ...] = ()
    removed_ids: tuple[int, ...] = ()
    no_devices: bool = False


def _check_schema(db: sqlite3.Connection) -> None:
    required = {
        "devices": {"device_id"},
        "alerts": {"id", "device_id", "message", "timestamp"},
    }
    for table, columns in required.items():
        actual = {row[1] for row in db.execute(f"PRAGMA table_info({table})")}
        if missing := columns - actual:
            raise ValueError(f"{table} is missing required columns: {', '.join(sorted(missing))}")


def _backup_database(db_path: Path, backup_dir: Path) -> Path:
    backup_dir.mkdir(parents=True, exist_ok=True)
    fd, filename = mkstemp(prefix=f"{db_path.stem}-before-demo-", suffix=".db", dir=backup_dir)
    os.close(fd)
    backup_path = Path(filename)
    try:
        with (
            closing(sqlite3.connect(f"{db_path.as_uri()}?mode=ro", uri=True)) as source,
            closing(sqlite3.connect(backup_path)) as backup,
        ):
            source.backup(backup)
            if backup.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise ValueError("SQLite backup failed its integrity check")
    except (OSError, sqlite3.Error, ValueError):
        backup_path.unlink(missing_ok=True)
        raise
    return backup_path


def manage_demo_alerts(db_path: Path, backup_dir: Path, *, cleanup: bool = False) -> DemoResult:
    db_path = db_path.resolve()
    with closing(sqlite3.connect(f"{db_path.as_uri()}?mode=rw", uri=True)) as db, db:
        # Hold a write reservation so the backup and check-then-insert see the same state.
        db.execute("BEGIN IMMEDIATE")
        _check_schema(db)
        backup_path = _backup_database(db_path, backup_dir)
        demo_rows = db.execute(
            f"SELECT id, device_id, message FROM alerts WHERE {_DEMO_MATCH} ORDER BY id",
            _DEMO_PARAMS,
        ).fetchall()
        existing_ids = tuple(row[0] for row in demo_rows)

        if cleanup:
            if existing_ids:
                db.execute(f"DELETE FROM alerts WHERE {_DEMO_MATCH}", _DEMO_PARAMS)
            return DemoResult(backup_path, removed_ids=existing_ids)

        existing_messages = {row[2] for row in demo_rows}
        pending = [
            (message, timestamp)
            for message, timestamp in DEMO_ALERTS
            if message not in existing_messages
        ]
        if not pending:
            return DemoResult(backup_path, existing_ids=existing_ids)

        if demo_rows:
            device = db.execute(
                "SELECT device_id FROM devices WHERE device_id = ?", (demo_rows[0][1],)
            ).fetchone()
            if device is None:
                raise ValueError("The earlier demo device is gone. Run --cleanup before reseeding.")
        else:
            device = db.execute("SELECT device_id FROM devices ORDER BY device_id LIMIT 1").fetchone()
            if device is None:
                return DemoResult(backup_path, no_devices=True)

        inserted = []
        for message, timestamp in pending:
            (alert_id,) = db.execute(
                "INSERT INTO alerts (device_id, message, timestamp) VALUES (?, ?, ?) RETURNING id",
                (device[0], message, timestamp),
            ).fetchone()
            inserted.append(alert_id)
        return DemoResult(backup_path, inserted_ids=tuple(inserted), existing_ids=existing_ids)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=DEFAULT_DATABASE)
    parser.add_argument("--backup-dir", type=Path, default=DEFAULT_BACKUP_DIR)
    parser.add_argument("--cleanup", action="store_true", help="Remove only this script's marked demo alerts")
    args = parser.parse_args()
    try:
        result = manage_demo_alerts(args.db, args.backup_dir, cleanup=args.cleanup)
    except (OSError, sqlite3.Error, ValueError) as error:
        parser.exit(1, f"Demo alert operation stopped: {error}\n")
    print(f"Verified SQLite backup: {result.backup_path}")
    if result.no_devices:
        print("No existing devices; no demo alerts inserted.")
    elif args.cleanup:
        print(f"Removed demo alert IDs: {list(result.removed_ids)}")
    else:
        print(f"Inserted demo alert IDs: {list(result.inserted_ids)}")
        print(f"Already present demo alert IDs: {list(result.existing_ids)}")


if __name__ == "__main__":
    main()
