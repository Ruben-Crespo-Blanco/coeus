"""SQLite persistence. New tables are separate from the legacy coeus.db file."""

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS courses (
    id TEXT PRIMARY KEY, title TEXT NOT NULL, goal TEXT NOT NULL,
    plan TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sources (
    id TEXT PRIMARY KEY, course_id TEXT NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    title TEXT NOT NULL, kind TEXT NOT NULL, url TEXT, pages TEXT NOT NULL,
    warning TEXT
);
CREATE TABLE IF NOT EXISTS concepts (
    id TEXT PRIMARY KEY, course_id TEXT NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    chapter_index INTEGER NOT NULL, unit_index INTEGER NOT NULL, position INTEGER NOT NULL,
    title TEXT NOT NULL, objective TEXT NOT NULL, source_pages TEXT NOT NULL,
    lesson TEXT, mastered INTEGER NOT NULL DEFAULT 0,
    remediation TEXT,
    introduced INTEGER NOT NULL DEFAULT 0, review_step INTEGER NOT NULL DEFAULT 0,
    next_review_at TEXT, failed_questions TEXT NOT NULL DEFAULT '[]',
    UNIQUE(course_id, position)
);
CREATE TABLE IF NOT EXISTS attempts (
    id TEXT PRIMARY KEY, course_id TEXT NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    scope TEXT NOT NULL, scope_id TEXT NOT NULL, purpose TEXT NOT NULL,
    questions TEXT NOT NULL, threshold REAL NOT NULL, issued_at TEXT NOT NULL,
    submitted_at TEXT, result TEXT
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    concept_id TEXT NOT NULL REFERENCES concepts(id) ON DELETE CASCADE,
    role TEXT NOT NULL, body TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS generations (
    id TEXT PRIMARY KEY, cache_key TEXT NOT NULL, owner_id TEXT NOT NULL,
    stage TEXT NOT NULL, provider TEXT NOT NULL, model TEXT NOT NULL,
    status TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
    output TEXT, diagnostics TEXT NOT NULL DEFAULT '[]'
);
CREATE INDEX IF NOT EXISTS generation_cache ON generations(cache_key, status);
CREATE TABLE IF NOT EXISTS generation_responses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    generation_id TEXT NOT NULL REFERENCES generations(id) ON DELETE CASCADE,
    attempt INTEGER NOT NULL, status TEXT NOT NULL, output TEXT,
    diagnostics TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS provider_settings (
    provider TEXT PRIMARY KEY, model TEXT NOT NULL, base_url TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS drafts (
    kind TEXT NOT NULL, target_id TEXT NOT NULL, data TEXT NOT NULL,
    updated_at TEXT NOT NULL, PRIMARY KEY(kind, target_id)
);
CREATE TABLE IF NOT EXISTS app_state (
    key TEXT PRIMARY KEY, data TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY, dedup_key TEXT NOT NULL, kind TEXT NOT NULL,
    owner_id TEXT, config TEXT NOT NULL, payload TEXT NOT NULL,
    status TEXT NOT NULL, stage TEXT NOT NULL, result TEXT, error TEXT,
    created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS job_in_flight ON jobs(dedup_key)
WHERE status IN ('queued', 'running', 'cancelling');
CREATE TABLE IF NOT EXISTS assessment_items (
    id TEXT PRIMARY KEY, concept_id TEXT NOT NULL REFERENCES concepts(id) ON DELETE CASCADE,
    slot_id TEXT NOT NULL, version INTEGER NOT NULL, objective TEXT NOT NULL,
    skill TEXT NOT NULL, difficulty TEXT NOT NULL, question TEXT NOT NULL,
    audit TEXT NOT NULL, status TEXT NOT NULL, created_at TEXT NOT NULL,
    UNIQUE(concept_id, slot_id, version)
);
CREATE TABLE IF NOT EXISTS content_reports (
    id TEXT PRIMARY KEY, concept_id TEXT NOT NULL REFERENCES concepts(id) ON DELETE CASCADE,
    target_kind TEXT NOT NULL, target_id TEXT NOT NULL, version TEXT NOT NULL,
    category TEXT NOT NULL, description TEXT NOT NULL, snapshot TEXT NOT NULL,
    status TEXT NOT NULL, outcome TEXT, created_at TEXT NOT NULL,
    UNIQUE(concept_id, target_kind, target_id, version)
);
CREATE TABLE IF NOT EXISTS content_revisions (
    id TEXT PRIMARY KEY, report_id TEXT NOT NULL REFERENCES content_reports(id) ON DELETE CASCADE,
    original TEXT NOT NULL, replacement TEXT NOT NULL, verification TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


def encode(value):
    return json.dumps(value, ensure_ascii=False)


class Database:
    def __init__(self, path: Path):
        self.path = path

    def initialize(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.exists():
            with sqlite3.connect(self.path) as source:
                version = source.execute("PRAGMA user_version").fetchone()[0]
                if (
                    version < 3
                    and source.execute(
                        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='courses'"
                    ).fetchone()
                ):
                    directory = self.path.parent / "backups"
                    directory.mkdir(exist_ok=True)
                    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
                    with sqlite3.connect(
                        directory / f"before-section-{1 if version < 2 else 2}-{stamp}.sqlite3"
                    ) as destination:
                        source.backup(destination)
        with self.connect() as connection:
            connection.executescript(SCHEMA)
            attempt_columns = {row[1] for row in connection.execute("PRAGMA table_info(attempts)")}
            if "cancelled_at" not in attempt_columns:
                connection.execute("ALTER TABLE attempts ADD COLUMN cancelled_at TEXT")
            columns = {row[1] for row in connection.execute("PRAGMA table_info(concepts)")}
            if "remediation" not in columns:
                connection.execute("ALTER TABLE concepts ADD COLUMN remediation TEXT")
            if "generation_context" not in columns:
                connection.execute("ALTER TABLE concepts ADD COLUMN generation_context TEXT")
            if "tutor_state" not in columns:
                connection.execute(
                    "ALTER TABLE concepts ADD COLUMN tutor_state TEXT NOT NULL DEFAULT '{}'"
                )
            message_columns = {row[1] for row in connection.execute("PRAGMA table_info(messages)")}
            for name, declaration in {
                "client_id": "TEXT",
                "reply_to": "INTEGER",
                "status": "TEXT NOT NULL DEFAULT 'saved'",
            }.items():
                if name not in message_columns:
                    connection.execute(f"ALTER TABLE messages ADD COLUMN {name} {declaration}")
            connection.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS message_client_id ON messages(concept_id, client_id) WHERE client_id IS NOT NULL"
            )
            connection.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS message_reply_to ON messages(reply_to) WHERE reply_to IS NOT NULL"
            )
            course_columns = {row[1] for row in connection.execute("PRAGMA table_info(courses)")}
            if "input_hash" not in course_columns:
                connection.execute("ALTER TABLE courses ADD COLUMN input_hash TEXT")
            if "deleted_at" not in course_columns:
                connection.execute("ALTER TABLE courses ADD COLUMN deleted_at TEXT")
            from backend.src.memory import course_fingerprint

            for course in connection.execute(
                "SELECT id, goal FROM courses WHERE input_hash IS NULL"
            ).fetchall():
                source = connection.execute(
                    "SELECT pages FROM sources WHERE course_id = ? AND kind = 'pdf' LIMIT 1",
                    (course["id"],),
                ).fetchone()
                if source:
                    connection.execute(
                        "UPDATE courses SET input_hash = ? WHERE id = ?",
                        (
                            course_fingerprint(json.loads(source["pages"]), course["goal"]),
                            course["id"],
                        ),
                    )
            connection.execute("PRAGMA user_version = 3")

    @contextmanager
    def connect(self):
        connection = sqlite3.connect(self.path, timeout=30)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()
