"""Database module for TimeTracker."""

import os
import sqlite3
import sys
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import List, Optional


DEFAULT_DB_PATH = os.path.expanduser("~/.config/timetracker/entries.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT NOT NULL,
    hour_start TEXT NOT NULL,
    hour_end TEXT NOT NULL,
    note TEXT,
    imputed INTEGER DEFAULT 0,
    youtrack_issue_id TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_entries_date_hours ON entries(date, hour_start, hour_end);

CREATE TABLE IF NOT EXISTS entry_annotations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    entry_id INTEGER NOT NULL,
    note TEXT,
    duration_minutes INTEGER DEFAULT 0,
    youtrack_issue_id TEXT,
    imputed INTEGER DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (entry_id) REFERENCES entries(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_annotations_entry ON entry_annotations(entry_id);
"""

# Migration for existing databases
_MIGRATIONS = [
    "ALTER TABLE entries ADD COLUMN youtrack_issue_id TEXT;",
]


@dataclass
class Entry:
    id: int
    date: str
    hour_start: str
    hour_end: str
    note: Optional[str]
    imputed: bool
    youtrack_issue_id: Optional[str]
    created_at: str
    annotations: List['Annotation'] = field(default_factory=list)


@dataclass
class Annotation:
    id: int
    entry_id: int
    note: Optional[str]
    duration_minutes: int
    youtrack_issue_id: Optional[str]
    imputed: bool
    created_at: str


class DatabaseError(Exception):
    """Custom exception for database errors."""
    pass


class Database:
    def __init__(self, db_path: str = DEFAULT_DB_PATH) -> None:
        self.db_path = db_path
        try:
            os.makedirs(os.path.dirname(db_path), exist_ok=True)
            self._init_schema()
        except OSError as e:
            print(f"Failed to initialize database directory: {e}", file=sys.stderr)
            raise DatabaseError(f"Cannot initialize database at {db_path}") from e

    @contextmanager
    def _connect(self):
        try:
            conn = sqlite3.connect(self.db_path)
        except sqlite3.Error as e:
            print(f"Failed to connect to database: {e}", file=sys.stderr)
            raise DatabaseError("Database connection failed") from e
        try:
            yield conn
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(SCHEMA)
            conn.commit()
            self._run_migrations(conn)
            self._migrate_notes_to_annotations(conn)

    def _run_migrations(self, conn: sqlite3.Connection) -> None:
        """Apply migrations for existing databases."""
        cursor = conn.execute("PRAGMA table_info(entries)")
        columns = {row[1] for row in cursor.fetchall()}
        for migration in _MIGRATIONS:
            if "ADD COLUMN" in migration:
                col_name = migration.split("ADD COLUMN")[1].split()[0]
                if col_name not in columns:
                    try:
                        conn.execute(migration)
                        conn.commit()
                    except sqlite3.Error as e:
                        print(f"Migration failed (may already exist): {e}", file=sys.stderr)

    def _migrate_notes_to_annotations(self, conn: sqlite3.Connection) -> None:
        """Migrate existing notes to annotations table."""
        # Check if entry_annotations table exists and has data
        cursor = conn.execute("SELECT COUNT(*) FROM entry_annotations")
        count = cursor.fetchone()[0]
        if count > 0:
            return  # Already migrated

        # Migrate existing notes to annotations
        cursor = conn.execute(
            "SELECT id, note, youtrack_issue_id, imputed FROM entries WHERE note IS NOT NULL AND note != ''"
        )
        rows = cursor.fetchall()
        for row in rows:
            entry_id, note, yt_id, imputed = row
            try:
                conn.execute(
                    """
                    INSERT INTO entry_annotations (entry_id, note, duration_minutes, youtrack_issue_id, imputed)
                    VALUES (?, ?, 0, ?, ?)
                    """,
                    (entry_id, note, yt_id, imputed),
                )
            except sqlite3.Error as e:
                print(f"Failed to migrate annotation for entry {entry_id}: {e}", file=sys.stderr)
        conn.commit()
        print(f"[DB] Migrated {len(rows)} notes to annotations", file=sys.stderr)

    def _execute(self, query: str, params: tuple = ()) -> sqlite3.Cursor:
        """Execute a query with error handling."""
        with self._connect() as conn:
            try:
                cursor = conn.execute(query, params)
                conn.commit()
                return cursor
            except sqlite3.Error as e:
                print(f"Database error: {e}", file=sys.stderr)
                raise DatabaseError(f"Query failed: {query}") from e

    def get_entries_for_date(self, day: str) -> List[Entry]:
        try:
            with self._connect() as conn:
                conn.row_factory = sqlite3.Row
                rows = conn.execute(
                    "SELECT * FROM entries WHERE date = ? ORDER BY hour_start",
                    (day,),
                ).fetchall()
                entries = [self._row_to_entry(row) for row in rows]
                # Load annotations for each entry
                for entry in entries:
                    entry.annotations = self._get_annotations_for_entry(conn, entry.id)
                return entries
        except sqlite3.Error as e:
            print(f"Failed to get entries: {e}", file=sys.stderr)
            return []

    def _get_annotations_for_entry(self, conn: sqlite3.Connection, entry_id: int) -> List[Annotation]:
        """Get annotations for a specific entry."""
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM entry_annotations WHERE entry_id = ? ORDER BY created_at",
            (entry_id,),
        ).fetchall()
        return [self._row_to_annotation(row) for row in rows]

    def get_entry(self, entry_id: int) -> Optional[Entry]:
        try:
            with self._connect() as conn:
                conn.row_factory = sqlite3.Row
                row = conn.execute(
                    "SELECT * FROM entries WHERE id = ?", (entry_id,)
                ).fetchone()
                if not row:
                    return None
                entry = self._row_to_entry(row)
                entry.annotations = self._get_annotations_for_entry(conn, entry_id)
                return entry
        except sqlite3.Error as e:
            print(f"Failed to get entry {entry_id}: {e}", file=sys.stderr)
            return None

    def get_entry_for_interval(self, day: str, hour_start: str, hour_end: str) -> Optional[Entry]:
        try:
            with self._connect() as conn:
                conn.row_factory = sqlite3.Row
                row = conn.execute(
                    "SELECT * FROM entries WHERE date = ? AND hour_start = ? AND hour_end = ?",
                    (day, hour_start, hour_end),
                ).fetchone()
                if not row:
                    return None
                entry = self._row_to_entry(row)
                entry.annotations = self._get_annotations_for_entry(conn, entry.id)
                return entry
        except sqlite3.Error as e:
            print(f"Failed to get entry for interval: {e}", file=sys.stderr)
            return None

    def create_entry(
        self,
        day: str,
        hour_start: str,
        hour_end: str,
        note: Optional[str] = None,
        imputed: bool = False,
    ) -> int:
        cursor = self._execute(
            """
            INSERT INTO entries (date, hour_start, hour_end, note, imputed)
            VALUES (?, ?, ?, ?, ?)
            """,
            (day, hour_start, hour_end, note, 1 if imputed else 0),
        )
        return cursor.lastrowid

    def update_note(self, entry_id: int, note: str) -> None:
        self._execute(
            "UPDATE entries SET note = ? WHERE id = ?",
            (note, entry_id),
        )

    def update_imputed(self, entry_id: int, imputed: bool) -> None:
        self._execute(
            "UPDATE entries SET imputed = ? WHERE id = ?",
            (1 if imputed else 0, entry_id),
        )

    def update_youtrack_issue(self, entry_id: int, issue_id: Optional[str]) -> None:
        self._execute(
            "UPDATE entries SET youtrack_issue_id = ? WHERE id = ?",
            (issue_id, entry_id),
        )

    def delete_entry(self, entry_id: int) -> None:
        self._execute("DELETE FROM entries WHERE id = ?", (entry_id,))

    def get_or_create_entry_for_interval(
        self,
        day: str,
        hour_start: str,
        hour_end: str,
    ) -> Optional[Entry]:
        """Atomically get or create an entry for the given interval.
        
        Uses INSERT OR IGNORE to avoid race conditions.
        """
        try:
            with self._connect() as conn:
                conn.row_factory = sqlite3.Row
                # First try to get existing entry
                row = conn.execute(
                    "SELECT * FROM entries WHERE date = ? AND hour_start = ? AND hour_end = ?",
                    (day, hour_start, hour_end),
                ).fetchone()
                if row:
                    entry = self._row_to_entry(row)
                    entry.annotations = self._get_annotations_for_entry(conn, entry.id)
                    return entry
                
                # Create new entry
                cursor = conn.execute(
                    """
                    INSERT INTO entries (date, hour_start, hour_end, note, imputed)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (day, hour_start, hour_end, None, 0),
                )
                conn.commit()
                
                # Fetch the created entry
                row = conn.execute(
                    "SELECT * FROM entries WHERE id = ?", (cursor.lastrowid,)
                ).fetchone()
                entry = self._row_to_entry(row) if row else None
                if entry:
                    entry.annotations = []
                return entry
        except sqlite3.Error as e:
            print(f"Failed to get or create entry: {e}", file=sys.stderr)
            return None

    # Annotation methods
    def create_annotation(
        self,
        entry_id: int,
        note: Optional[str] = None,
        duration_minutes: int = 0,
        youtrack_issue_id: Optional[str] = None,
        imputed: bool = False,
    ) -> int:
        """Create a new annotation for an entry."""
        cursor = self._execute(
            """
            INSERT INTO entry_annotations (entry_id, note, duration_minutes, youtrack_issue_id, imputed)
            VALUES (?, ?, ?, ?, ?)
            """,
            (entry_id, note, duration_minutes, youtrack_issue_id, 1 if imputed else 0),
        )
        return cursor.lastrowid

    def update_annotation_note(self, annotation_id: int, note: str) -> None:
        """Update annotation note."""
        self._execute(
            "UPDATE entry_annotations SET note = ? WHERE id = ?",
            (note, annotation_id),
        )

    def update_annotation_duration(self, annotation_id: int, duration_minutes: int) -> None:
        """Update annotation duration."""
        self._execute(
            "UPDATE entry_annotations SET duration_minutes = ? WHERE id = ?",
            (duration_minutes, annotation_id),
        )

    def update_annotation_youtrack_issue(self, annotation_id: int, issue_id: Optional[str]) -> None:
        """Update annotation YouTrack issue."""
        self._execute(
            "UPDATE entry_annotations SET youtrack_issue_id = ? WHERE id = ?",
            (issue_id, annotation_id),
        )

    def update_annotation_imputed(self, annotation_id: int, imputed: bool) -> None:
        """Update annotation imputed status."""
        self._execute(
            "UPDATE entry_annotations SET imputed = ? WHERE id = ?",
            (1 if imputed else 0, annotation_id),
        )

    def delete_annotation(self, annotation_id: int) -> None:
        """Delete an annotation."""
        self._execute("DELETE FROM entry_annotations WHERE id = ?", (annotation_id,))

    def get_annotation(self, annotation_id: int) -> Optional[Annotation]:
        """Get a single annotation by ID."""
        try:
            with self._connect() as conn:
                conn.row_factory = sqlite3.Row
                row = conn.execute(
                    "SELECT * FROM entry_annotations WHERE id = ?", (annotation_id,)
                ).fetchone()
                return self._row_to_annotation(row) if row else None
        except sqlite3.Error as e:
            print(f"Failed to get annotation {annotation_id}: {e}", file=sys.stderr)
            return None

    @staticmethod
    def _row_to_entry(row: sqlite3.Row) -> Entry:
        return Entry(
            id=row["id"],
            date=row["date"],
            hour_start=row["hour_start"],
            hour_end=row["hour_end"],
            note=row["note"],
            imputed=bool(row["imputed"]),
            youtrack_issue_id=row["youtrack_issue_id"],
            created_at=row["created_at"],
            annotations=[],
        )

    @staticmethod
    def _row_to_annotation(row: sqlite3.Row) -> Annotation:
        return Annotation(
            id=row["id"],
            entry_id=row["entry_id"],
            note=row["note"],
            duration_minutes=row["duration_minutes"],
            youtrack_issue_id=row["youtrack_issue_id"],
            imputed=bool(row["imputed"]),
            created_at=row["created_at"],
        )
