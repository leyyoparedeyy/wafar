from __future__ import annotations

import json
import os
import re
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
import secrets

from .config import CHECKLIST_ITEMS, DATABASE_PATH


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def connect(path: Path | str = DATABASE_PATH) -> sqlite3.Connection:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, check_same_thread=False)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


@contextmanager
def db_session(path: Path | str = DATABASE_PATH):
    connection = connect(path)
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def init_db(path: Path | str = DATABASE_PATH) -> None:
    # Back up existing databases before replacing the original global unique
    # indexes. Existing task IDs, progress, attachments and import batches stay
    # untouched; failure to back up prevents the migration from running.
    database_path = Path(path)
    if database_path.is_file():
        uri = f"{database_path.resolve().as_uri()}?mode=ro"
        with closing(sqlite3.connect(uri, uri=True)) as probe:
            old_indexes = probe.execute(
                "SELECT sql FROM sqlite_master WHERE type='index' AND name IN (?, ?)",
                ('idx_tasks_hostname_unique', 'idx_tasks_serial_unique'),
            ).fetchall()
        if any(sql and 'engineer' not in sql.lower() for (sql,) in old_indexes):
            backup_database(database_path)
    with db_session(path) as db:
        db.executescript(
            """
            CREATE TABLE IF NOT EXISTS import_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                filename TEXT NOT NULL,
                imported_at TEXT NOT NULL,
                record_count INTEGER NOT NULL DEFAULT 0,
                inserted_count INTEGER NOT NULL,
                updated_count INTEGER NOT NULL,
                skipped_count INTEGER NOT NULL
            );

            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                engineer TEXT NOT NULL DEFAULT '',
                hostname TEXT NOT NULL DEFAULT '',
                client_name TEXT NOT NULL DEFAULT '',
                contact_number TEXT NOT NULL DEFAULT '',
                location TEXT NOT NULL DEFAULT '',
                last_logged_on TEXT NOT NULL DEFAULT '',
                os_name TEXT NOT NULL DEFAULT '',
                serial_number TEXT NOT NULL DEFAULT '',
                hw_model TEXT NOT NULL DEFAULT '',
                appointment_date TEXT,
                remark TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'Pending',
                status_web_modified INTEGER NOT NULL DEFAULT 0,
                remark_web_modified INTEGER NOT NULL DEFAULT 0,
                date_web_modified INTEGER NOT NULL DEFAULT 0,
                import_batch_id INTEGER REFERENCES import_history(id) ON DELETE SET NULL,
                source TEXT NOT NULL DEFAULT 'unknown',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE UNIQUE INDEX IF NOT EXISTS idx_tasks_hostname_unique
                ON tasks(hostname COLLATE NOCASE, engineer COLLATE NOCASE) WHERE hostname <> '';
            CREATE INDEX IF NOT EXISTS idx_tasks_serial ON tasks(serial_number COLLATE NOCASE);
            CREATE INDEX IF NOT EXISTS idx_tasks_engineer_date ON tasks(engineer, appointment_date);

            CREATE TABLE IF NOT EXISTS task_checklist (
                task_id INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
                item_key TEXT NOT NULL,
                label TEXT NOT NULL,
                checked INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL,
                PRIMARY KEY (task_id, item_key)
            );
            -- Store reports in SQLite so task deletion and database backups
            -- include the same attachment data atomically.
            CREATE TABLE IF NOT EXISTS task_attachments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
                filename TEXT NOT NULL,
                size_bytes INTEGER NOT NULL,
                uploaded_at TEXT NOT NULL,
                content BLOB NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_task_attachments_task ON task_attachments(task_id);
            CREATE TABLE IF NOT EXISTS app_settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS auth_attempts (
                attempt_key TEXT PRIMARY KEY,
                failures INTEGER NOT NULL,
                first_failure INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS staff_sessions (
                token_hash TEXT PRIMARY KEY,
                expires_at INTEGER NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS supervisor_sessions (
                token_hash TEXT PRIMARY KEY,
                staff_token_hash TEXT NOT NULL REFERENCES staff_sessions(token_hash) ON DELETE CASCADE,
                expires_at INTEGER NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS audit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                occurred_at TEXT NOT NULL,
                actor TEXT NOT NULL,
                action TEXT NOT NULL,
                entity_type TEXT NOT NULL,
                entity_id TEXT,
                details_json TEXT NOT NULL DEFAULT '{}'
            );
            CREATE INDEX IF NOT EXISTS idx_audit_log_occurred ON audit_log(id DESC);
            """
        )

        # Lightweight migrations keep existing Phase 1 databases usable.
        task_columns = {row["name"] for row in db.execute("PRAGMA table_info(tasks)")}
        legacy_batch_schema = "import_batch_id" not in task_columns
        if "site" not in task_columns:
            db.execute("ALTER TABLE tasks ADD COLUMN site TEXT NOT NULL DEFAULT ''")
        if legacy_batch_schema:
            db.execute("ALTER TABLE tasks ADD COLUMN import_batch_id INTEGER REFERENCES import_history(id) ON DELETE SET NULL")
        if "source" not in task_columns:
            db.execute("ALTER TABLE tasks ADD COLUMN source TEXT NOT NULL DEFAULT 'unknown'")
            db.execute("UPDATE tasks SET source = 'excel' WHERE import_batch_id IS NOT NULL")
        db.execute("CREATE INDEX IF NOT EXISTS idx_tasks_import_batch ON tasks(import_batch_id)")
        try:
            db.execute('SAVEPOINT engineer_identity_migration')
            for name in ('idx_tasks_hostname_unique', 'idx_tasks_serial_unique'):
                row = db.execute("SELECT sql FROM sqlite_master WHERE type='index' AND name=?", (name,)).fetchone()
                if row and 'engineer' not in (row['sql'] or '').lower():
                    db.execute(f'DROP INDEX {name}')
            db.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_tasks_hostname_unique ON tasks(hostname COLLATE NOCASE, engineer COLLATE NOCASE) WHERE hostname <> ''")
            db.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_tasks_serial_unique ON tasks(trim(serial_number) COLLATE NOCASE, engineer COLLATE NOCASE) WHERE serial_number IS NOT NULL AND trim(serial_number) <> ''")
            db.execute('RELEASE SAVEPOINT engineer_identity_migration')
        except sqlite3.IntegrityError as exc:
            db.execute('ROLLBACK TO SAVEPOINT engineer_identity_migration')
            db.execute('RELEASE SAVEPOINT engineer_identity_migration')
            raise RuntimeError("Duplicate device identifiers for the same engineer exist. Please review them; no records were deleted.") from exc

        history_columns = {row["name"] for row in db.execute("PRAGMA table_info(import_history)")}
        if "record_count" not in history_columns:
            db.execute("ALTER TABLE import_history ADD COLUMN record_count INTEGER NOT NULL DEFAULT 0")
            db.execute("UPDATE import_history SET record_count = inserted_count + updated_count + skipped_count")

        # A database created before batch tracking can be linked safely when its
        # single import count exactly matches all currently unlinked tasks.
        batches = db.execute("SELECT id, inserted_count FROM import_history ORDER BY id").fetchall()
        unlinked_count = db.execute("SELECT COUNT(*) FROM tasks WHERE import_batch_id IS NULL").fetchone()[0]
        if legacy_batch_schema and len(batches) == 1 and unlinked_count and batches[0]["inserted_count"] == unlinked_count:
            db.execute(
                "UPDATE tasks SET import_batch_id = ? WHERE import_batch_id IS NULL",
                (batches[0]["id"],),
            )
            db.execute("UPDATE tasks SET source = 'excel' WHERE import_batch_id = ?", (batches[0]["id"],))

        # Complete missing checklist items for older databases during startup,
        # not as a side effect of GET requests.
        now = utc_now()
        for key, label in CHECKLIST_ITEMS:
            db.execute(
                "INSERT OR IGNORE INTO task_checklist(task_id, item_key, label, checked, updated_at) SELECT id, ?, ?, 0, ? FROM tasks",
                (key, label, now),
            )


def backup_database(path: Path | str) -> Path:
    source_path = Path(path)
    backup_dir = backup_directory(source_path)
    backup_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    destination = backup_dir / f"fieldflow_{timestamp}_{secrets.token_hex(3)}.db"
    with closing(sqlite3.connect(source_path)) as source, closing(sqlite3.connect(destination)) as target:
        source.backup(target)
    return destination


def backup_directory(path: Path | str) -> Path:
    return Path(path).parent.parent / "backups"


def resolve_backup_path(path: Path | str, filename: str) -> Path:
    if not re.fullmatch(r"fieldflow_\d{8}T\d{12}Z_[0-9a-f]{6}\.db", filename):
        raise ValueError("Invalid backup filename")
    directory = backup_directory(path).resolve()
    candidate = directory / filename
    if candidate.is_symlink() or candidate.resolve().parent != directory:
        raise ValueError("Backup file is outside the backup directory")
    return candidate


def validate_backup(path: Path | str) -> None:
    backup_path = Path(path)
    if not backup_path.is_file():
        raise ValueError("Backup file does not exist")
    uri = f"{backup_path.resolve().as_uri()}?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        integrity = db.execute("PRAGMA integrity_check").fetchone()
        if not integrity or integrity[0] != "ok":
            raise ValueError("Backup failed SQLite integrity check")
        tables = {
            row[0]
            for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        required = {"tasks", "import_history", "task_checklist", "app_settings"}
        if not required.issubset(tables):
            raise ValueError("Backup is missing required application tables")


def list_database_backups(path: Path | str) -> list[dict]:
    directory = backup_directory(path)
    if not directory.is_dir():
        return []
    filename_pattern = re.compile(r"fieldflow_\d{8}T\d{12}Z_[0-9a-f]{6}\.db")
    backups = []
    for candidate in directory.iterdir():
        if (
            candidate.is_symlink()
            or not candidate.is_file()
            or not filename_pattern.fullmatch(candidate.name)
        ):
            continue
        try:
            validate_backup(candidate)
            valid = True
        except (OSError, sqlite3.Error, ValueError):
            valid = False
        stat = candidate.stat()
        backups.append({
            "filename": candidate.name,
            "size_bytes": stat.st_size,
            "created_at": datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat(),
            "valid": valid,
        })
    return sorted(backups, key=lambda backup: backup["created_at"], reverse=True)


def restore_database(path: Path | str, backup_path: Path | str) -> Path:
    database_path = Path(path)
    requested_source = Path(backup_path)
    source_path = resolve_backup_path(database_path, requested_source.name)
    if source_path.resolve() != requested_source.resolve():
        raise ValueError("Backup file is outside the backup directory")
    validate_backup(source_path)
    if source_path.resolve() == database_path.resolve():
        raise ValueError("Cannot restore the active database as its own backup")

    safety_backup = backup_database(database_path)
    temporary_path = database_path.with_name(
        f"{database_path.name}.restore-{secrets.token_hex(6)}.tmp"
    )
    try:
        with closing(sqlite3.connect(source_path)) as source, closing(sqlite3.connect(temporary_path)) as target:
            source.backup(target)
        init_db(temporary_path)
        with db_session(temporary_path) as db:
            db.execute("DELETE FROM staff_sessions")
            db.execute("DELETE FROM auth_attempts")
        validate_backup(temporary_path)
        os.replace(temporary_path, database_path)
    finally:
        if temporary_path.exists():
            temporary_path.unlink()
    return safety_backup


def write_audit(
    db: sqlite3.Connection,
    actor: str,
    action: str,
    entity_type: str,
    entity_id: str | int | None = None,
    details: dict | None = None,
) -> None:
    db.execute(
        """
        INSERT INTO audit_log(occurred_at, actor, action, entity_type, entity_id, details_json)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            utc_now(),
            actor[:128] or "unknown",
            action[:100],
            entity_type[:100],
            str(entity_id)[:128] if entity_id is not None else None,
            json.dumps(details or {}, ensure_ascii=True, separators=(",", ":")),
        ),
    )


def ensure_checklist(db: sqlite3.Connection, task_id: int) -> None:
    now = utc_now()
    db.executemany(
        "INSERT OR IGNORE INTO task_checklist(task_id, item_key, label, checked, updated_at) VALUES (?, ?, ?, 0, ?)",
        [(task_id, key, label, now) for key, label in CHECKLIST_ITEMS],
    )


def task_to_dict(db: sqlite3.Connection, row: sqlite3.Row) -> dict:
    result = dict(row)
    for key in ("status_web_modified", "remark_web_modified", "date_web_modified"):
        result[key] = bool(result[key])
    checklist = db.execute(
        "SELECT item_key AS key, label, checked FROM task_checklist WHERE task_id = ? ORDER BY rowid",
        (row["id"],),
    ).fetchall()
    result["checklist"] = [
        {"key": item["key"], "label": item["label"], "checked": bool(item["checked"])}
        for item in checklist
    ]
    result["attachment_count"] = db.execute(
        "SELECT COUNT(*) FROM task_attachments WHERE task_id=?", (row["id"],)
    ).fetchone()[0]
    return result

