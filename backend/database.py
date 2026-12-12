"""Database."""

import hashlib
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

SCHEMA_VERSION = 11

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
CREATE TABLE IF NOT EXISTS learning_gaps (
    id TEXT PRIMARY KEY, course_id TEXT NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    concept_id TEXT NOT NULL REFERENCES concepts(id) ON DELETE CASCADE,
    label TEXT NOT NULL, explanation TEXT NOT NULL, kind TEXT NOT NULL,
    status TEXT NOT NULL, annotation TEXT NOT NULL DEFAULT '', disputed INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS message_modes (
    message_id INTEGER PRIMARY KEY REFERENCES messages(id) ON DELETE CASCADE,
    mode TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS gap_evidence (
    id TEXT PRIMARY KEY, gap_id TEXT NOT NULL REFERENCES learning_gaps(id) ON DELETE CASCADE,
    concept_id TEXT NOT NULL REFERENCES concepts(id) ON DELETE CASCADE,
    kind TEXT NOT NULL, reference TEXT NOT NULL, snapshot TEXT NOT NULL, created_at TEXT NOT NULL,
    UNIQUE(gap_id, kind, reference)
);
CREATE TABLE IF NOT EXISTS review_deferrals (
    concept_id TEXT PRIMARY KEY REFERENCES concepts(id) ON DELETE CASCADE,
    deferred INTEGER NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS course_policies (
    course_id TEXT PRIMARY KEY REFERENCES courses(id) ON DELETE CASCADE,
    source_policy TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS source_assets (
    source_id TEXT PRIMARY KEY REFERENCES sources(id) ON DELETE CASCADE,
    pdf TEXT NOT NULL, sha256 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS usage_settings (
    scope TEXT PRIMARY KEY, data TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS usage_events (
    id TEXT PRIMARY KEY, scope TEXT NOT NULL, provider TEXT NOT NULL, model TEXT NOT NULL,
    owner_id TEXT, course_id TEXT, operation TEXT NOT NULL, generation_id TEXT,
    status TEXT NOT NULL, input_tokens INTEGER, output_tokens INTEGER, cost REAL,
    currency TEXT NOT NULL DEFAULT 'USD',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS usage_scope ON usage_events(scope, created_at);
CREATE TABLE IF NOT EXISTS model_role_settings (
    role TEXT PRIMARY KEY, revision INTEGER NOT NULL, data TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS request_manifests (
    id TEXT PRIMARY KEY, generation_id TEXT NOT NULL REFERENCES generations(id) ON DELETE CASCADE,
    job_id TEXT, data TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS manifest_job ON request_manifests(job_id,created_at);
CREATE TABLE IF NOT EXISTS imports (
    id TEXT PRIMARY KEY, data TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS notebook (
    id TEXT PRIMARY KEY, concept_id TEXT NOT NULL REFERENCES concepts(id) ON DELETE CASCADE,
    kind TEXT NOT NULL, anchor_kind TEXT NOT NULL, anchor_id TEXT NOT NULL,
    source_id TEXT REFERENCES sources(id) ON DELETE CASCADE, page INTEGER,
    quote TEXT NOT NULL, body TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
    citations TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS course_notebooks (
    course_id TEXT PRIMARY KEY REFERENCES courses(id) ON DELETE CASCADE,
    body TEXT NOT NULL, revision INTEGER NOT NULL CHECK(revision>=1), updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS visuals (
    id TEXT PRIMARY KEY, concept_id TEXT NOT NULL REFERENCES concepts(id) ON DELETE CASCADE,
    data TEXT NOT NULL, audit TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS evaluations (
    id TEXT PRIMARY KEY, concept_id TEXT NOT NULL REFERENCES concepts(id) ON DELETE CASCADE,
    delay_days INTEGER NOT NULL, banks TEXT NOT NULL, audit TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS evaluation_attempts (
    attempt_id TEXT PRIMARY KEY REFERENCES attempts(id) ON DELETE CASCADE,
    evaluation_id TEXT NOT NULL REFERENCES evaluations(id) ON DELETE CASCADE,
    phase TEXT NOT NULL, UNIQUE(evaluation_id, phase)
);
CREATE TABLE IF NOT EXISTS study_sessions (
    id TEXT PRIMARY KEY, concept_id TEXT NOT NULL REFERENCES concepts(id) ON DELETE CASCADE,
    last_seen TEXT NOT NULL, seconds INTEGER NOT NULL, sequence INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS diagnostic_sessions (
    id TEXT PRIMARY KEY, course_id TEXT NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    concept_id TEXT NOT NULL REFERENCES concepts(id) ON DELETE CASCADE,
    client_id TEXT NOT NULL, state TEXT NOT NULL, revision INTEGER NOT NULL,
    fingerprint TEXT NOT NULL, summary TEXT, applied INTEGER NOT NULL DEFAULT 0,
    job_id TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
    UNIQUE(concept_id,client_id)
);
CREATE TABLE IF NOT EXISTS diagnostic_turns (
    id TEXT PRIMARY KEY, session_id TEXT NOT NULL REFERENCES diagnostic_sessions(id) ON DELETE CASCADE,
    ordinal INTEGER NOT NULL CHECK(ordinal>=0 AND ordinal<5), prompt TEXT NOT NULL,
    response TEXT, request_id TEXT, answered_at TEXT,
    UNIQUE(session_id,ordinal), UNIQUE(session_id,request_id)
);
CREATE TABLE IF NOT EXISTS concept_connections (
    id TEXT PRIMARY KEY,
    left_id TEXT NOT NULL REFERENCES concepts(id) ON DELETE CASCADE,
    right_id TEXT NOT NULL REFERENCES concepts(id) ON DELETE CASCADE,
    kind TEXT NOT NULL, data TEXT NOT NULL,
    left_fingerprint TEXT NOT NULL, right_fingerprint TEXT NOT NULL,
    hidden INTEGER NOT NULL DEFAULT 0 CHECK(hidden IN (0,1)),
    verification TEXT NOT NULL, created_at TEXT NOT NULL,
    UNIQUE(left_id,right_id,kind), CHECK(left_id != right_id)
);
CREATE TABLE IF NOT EXISTS assistance_events (
    id TEXT PRIMARY KEY,
    concept_id TEXT NOT NULL REFERENCES concepts(id) ON DELETE CASCADE,
    message_id INTEGER NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
    client_id TEXT NOT NULL, revision INTEGER NOT NULL CHECK(revision>0),
    requested_level INTEGER NOT NULL CHECK(requested_level BETWEEN 0 AND 4),
    delivered_level INTEGER CHECK(delivered_level BETWEEN 0 AND 4),
    revealed INTEGER NOT NULL DEFAULT 0 CHECK(revealed IN (0,1)),
    state TEXT NOT NULL, fingerprint TEXT NOT NULL,
    response_message_id INTEGER REFERENCES messages(id) ON DELETE CASCADE,
    job_id TEXT, verification TEXT, created_at TEXT NOT NULL,
    UNIQUE(message_id,client_id), UNIQUE(message_id,revision)
);
CREATE TABLE IF NOT EXISTS practice_sessions (
    id TEXT PRIMARY KEY, concept_id TEXT NOT NULL REFERENCES concepts(id) ON DELETE CASCADE,
    client_id TEXT NOT NULL, kind TEXT NOT NULL, state TEXT NOT NULL,
    revision INTEGER NOT NULL, draft TEXT NOT NULL, fingerprint TEXT NOT NULL,
    job_id TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
    UNIQUE(concept_id,client_id)
);
CREATE TABLE IF NOT EXISTS practice_problems (
    id TEXT PRIMARY KEY, session_id TEXT NOT NULL UNIQUE REFERENCES practice_sessions(id) ON DELETE CASCADE,
    data TEXT NOT NULL, verification TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS practice_submissions (
    id TEXT PRIMARY KEY, session_id TEXT NOT NULL REFERENCES practice_sessions(id) ON DELETE CASCADE,
    problem_id TEXT NOT NULL REFERENCES practice_problems(id) ON DELETE CASCADE,
    client_id TEXT NOT NULL, revision INTEGER NOT NULL,
    work TEXT NOT NULL, state TEXT NOT NULL, feedback TEXT, job_id TEXT, created_at TEXT NOT NULL,
    UNIQUE(session_id,client_id), UNIQUE(session_id,revision)
);
CREATE TABLE IF NOT EXISTS practice_help (
    id TEXT PRIMARY KEY, submission_id TEXT NOT NULL REFERENCES practice_submissions(id) ON DELETE CASCADE,
    client_id TEXT NOT NULL, revision INTEGER NOT NULL, requested_level INTEGER NOT NULL CHECK(requested_level BETWEEN 0 AND 4),
    state TEXT NOT NULL, response TEXT, verification TEXT, job_id TEXT, created_at TEXT NOT NULL,
    UNIQUE(submission_id,client_id), UNIQUE(submission_id,revision)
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
                if version > SCHEMA_VERSION:
                    raise RuntimeError("This learning profile requires a newer Coeus version.")
                if (
                    version < SCHEMA_VERSION
                    and source.execute(
                        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='courses'"
                    ).fetchone()
                ):
                    directory = self.path.parent / "backups"
                    directory.mkdir(exist_ok=True)
                    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
                    prefix = (
                        "before-round-03"
                        if version >= 6
                        else (
                            "before-course-notebook"
                            if version == 5
                            else f"before-section-{1 if version < 2 else 2 if version < 3 else 3 if version < 4 else 4}"
                        )
                    )
                    with sqlite3.connect(directory / f"{prefix}-{stamp}.sqlite3") as destination:
                        source.backup(destination)
        with self.connect() as connection:
            connection.executescript(SCHEMA)
            if "citations" not in {r[1] for r in connection.execute("PRAGMA table_info(notebook)")}:
                connection.execute(
                    "ALTER TABLE notebook ADD COLUMN citations TEXT NOT NULL DEFAULT '[]'"
                )
            if "currency" not in {
                r[1] for r in connection.execute("PRAGMA table_info(usage_events)")
            }:
                connection.execute(
                    "ALTER TABLE usage_events ADD COLUMN currency TEXT NOT NULL DEFAULT 'USD'"
                )
            attempt_columns = {row[1] for row in connection.execute("PRAGMA table_info(attempts)")}
            usage_columns = {
                row[1] for row in connection.execute("PRAGMA table_info(usage_events)")
            }
            for name, declaration in {
                "role": "TEXT NOT NULL DEFAULT ''",
                "route_revision": "INTEGER NOT NULL DEFAULT 0",
                "role_revision": "INTEGER NOT NULL DEFAULT 0",
                "endpoint": "TEXT NOT NULL DEFAULT ''",
            }.items():
                if name not in usage_columns:
                    connection.execute(f"ALTER TABLE usage_events ADD COLUMN {name} {declaration}")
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
            connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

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


def digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()


def course_fingerprint(pages, goal):
    return digest({"pages": pages, "goal": goal.strip()})
