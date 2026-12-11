"""SQLite persistence layer for VoiceNotes AI lecture history."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from config import load_config


class DatabaseError(Exception):
    """Raised when a local database operation fails."""


@dataclass
class LectureRecord:
    """Represents a saved lecture row in SQLite."""

    id: int
    lecture_title: str
    uploaded_filename: str
    transcript: str
    notes_json: Optional[str]
    keywords_json: Optional[str]
    quiz_json: Optional[str]
    detected_language: str
    created_at: str
    updated_at: str


@dataclass
class DashboardStats:
    """Aggregate counts for the dashboard overview."""

    total_transcriptions: int
    total_notes: int
    total_quizzes: int


def _connect(db_path: Optional[Path] = None) -> sqlite3.Connection:
    path = db_path or load_config().database_path
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn
    except sqlite3.Error as exc:
        raise DatabaseError(f"Unable to connect to local history database: {exc}") from exc


def init_db(db_path: Optional[Path] = None) -> None:
    """Create the lectures table if it does not already exist."""
    try:
        with _connect(db_path) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS lectures (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    lecture_title TEXT NOT NULL,
                    uploaded_filename TEXT NOT NULL,
                    transcript TEXT NOT NULL,
                    notes_json TEXT,
                    keywords_json TEXT,
                    quiz_json TEXT,
                    detected_language TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.commit()
    except sqlite3.Error as exc:
        raise DatabaseError(f"Failed to initialize database schema: {exc}") from exc


def _row_to_record(row: sqlite3.Row) -> LectureRecord:
    return LectureRecord(
        id=int(row["id"]),
        lecture_title=str(row["lecture_title"]),
        uploaded_filename=str(row["uploaded_filename"]),
        transcript=str(row["transcript"]),
        notes_json=row["notes_json"],
        keywords_json=row["keywords_json"],
        quiz_json=row["quiz_json"],
        detected_language=str(row["detected_language"]),
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


def save_lecture(
    *,
    lecture_title: str,
    uploaded_filename: str,
    transcript: str,
    detected_language: str,
    notes_json: Optional[str] = None,
    keywords_json: Optional[str] = None,
    quiz_json: Optional[str] = None,
    db_path: Optional[Path] = None,
) -> int:
    """Insert a new lecture record and return its integer ID."""
    init_db(db_path)
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        with _connect(db_path) as conn:
            cur = conn.execute(
                """
                INSERT INTO lectures (
                    lecture_title,
                    uploaded_filename,
                    transcript,
                    notes_json,
                    keywords_json,
                    quiz_json,
                    detected_language,
                    created_at,
                    updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    lecture_title.strip() or "Untitled Lecture",
                    uploaded_filename.strip() or "audio_recording",
                    transcript,
                    notes_json,
                    keywords_json,
                    quiz_json,
                    detected_language.strip() or "Unknown",
                    now,
                    now,
                ),
            )
            conn.commit()
            return int(cur.lastrowid)
    except sqlite3.Error as exc:
        raise DatabaseError(f"Failed to save lecture to history: {exc}") from exc


def update_lecture(
    lecture_id: int,
    *,
    lecture_title: Optional[str] = None,
    transcript: Optional[str] = None,
    notes_json: Optional[str] = None,
    keywords_json: Optional[str] = None,
    quiz_json: Optional[str] = None,
    detected_language: Optional[str] = None,
    db_path: Optional[Path] = None,
) -> None:
    """Update non-None fields of an existing lecture record."""
    init_db(db_path)
    fields = []
    values: list = []

    mapping = {
        "lecture_title": lecture_title,
        "transcript": transcript,
        "notes_json": notes_json,
        "keywords_json": keywords_json,
        "quiz_json": quiz_json,
        "detected_language": detected_language,
    }
    for col, val in mapping.items():
        if val is not None:
            fields.append(f"{col} = ?")
            values.append(val)

    if not fields:
        return

    fields.append("updated_at = ?")
    values.append(datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    values.append(lecture_id)

    try:
        with _connect(db_path) as conn:
            conn.execute(f"UPDATE lectures SET {', '.join(fields)} WHERE id = ?", values)
            conn.commit()
    except sqlite3.Error as exc:
        raise DatabaseError(f"Failed to update lecture #{lecture_id}: {exc}") from exc


def get_lecture(lecture_id: int, db_path: Optional[Path] = None) -> Optional[LectureRecord]:
    """Fetch a single lecture record by ID."""
    init_db(db_path)
    try:
        with _connect(db_path) as conn:
            row = conn.execute("SELECT * FROM lectures WHERE id = ?", (lecture_id,)).fetchone()
            return _row_to_record(row) if row else None
    except sqlite3.Error as exc:
        raise DatabaseError(f"Failed to load lecture #{lecture_id}: {exc}") from exc


def list_lectures(
    search_query: str = "",
    limit: int = 100,
    db_path: Optional[Path] = None,
) -> List[LectureRecord]:
    """List saved lectures ordered newest-first, optionally filtered by search query."""
    init_db(db_path)
    q = (search_query or "").strip()
    try:
        with _connect(db_path) as conn:
            if q:
                like = f"%{q}%"
                rows = conn.execute(
                    """
                    SELECT * FROM lectures
                    WHERE lecture_title LIKE ? OR uploaded_filename LIKE ? OR transcript LIKE ?
                          OR detected_language LIKE ?
                    ORDER BY id DESC
                    LIMIT ?
                    """,
                    (like, like, like, like, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM lectures ORDER BY id DESC LIMIT ?",
                    (limit,),
                ).fetchall()
            return [_row_to_record(r) for r in rows]
    except sqlite3.Error as exc:
        raise DatabaseError(f"Failed to query lecture history: {exc}") from exc


def delete_lecture(lecture_id: int, db_path: Optional[Path] = None) -> bool:
    """Delete a lecture record by ID. Returns True if a row was deleted."""
    init_db(db_path)
    try:
        with _connect(db_path) as conn:
            cur = conn.execute("DELETE FROM lectures WHERE id = ?", (lecture_id,))
            conn.commit()
            return cur.rowcount > 0
    except sqlite3.Error as exc:
        raise DatabaseError(f"Failed to delete lecture #{lecture_id}: {exc}") from exc


def get_dashboard_stats(db_path: Optional[Path] = None) -> DashboardStats:
    """Return aggregate counts for transcriptions, notes, and quizzes."""
    init_db(db_path)
    try:
        with _connect(db_path) as conn:
            row = conn.execute(
                """
                SELECT
                    COUNT(*) AS total_transcriptions,
                    SUM(CASE WHEN notes_json IS NOT NULL AND notes_json != '' THEN 1 ELSE 0 END) AS total_notes,
                    SUM(CASE WHEN quiz_json IS NOT NULL AND quiz_json != '' THEN 1 ELSE 0 END) AS total_quizzes
                FROM lectures
                """
            ).fetchone()
            return DashboardStats(
                total_transcriptions=int(row["total_transcriptions"] or 0),
                total_notes=int(row["total_notes"] or 0),
                total_quizzes=int(row["total_quizzes"] or 0),
            )
    except sqlite3.Error as exc:
        raise DatabaseError(f"Failed to compute dashboard stats: {exc}") from exc
