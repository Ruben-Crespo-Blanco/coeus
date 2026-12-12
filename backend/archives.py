"""Learning-library export, restore and coordinated course lifecycle operations."""

import base64
import hashlib
import io
import json
import sqlite3
import zipfile
from uuid import uuid4

from backend.assessment import preparation, questions
from backend.assessment.evaluation import EvaluationBank
from backend.database import SCHEMA_VERSION, Database, encode
from backend.errors import DomainError
from backend.generation import context, engine, jobs, routing
from backend.learning import (
    assistance,
    connections,
    diagnostics,
    practice,
    practice_help,
    tutor,
    workspace,
)
from backend.learning.visuals import Visual, VisualAudit
from backend.learning.workspace import CourseNoteEdit
from backend.policy import require_study_access
from backend.runtime import utc_now

TABLES = (
    "courses",
    "course_notebooks",
    "sources",
    "concepts",
    "attempts",
    "messages",
    "generations",
    "generation_responses",
    "drafts",
    "app_state",
    "jobs",
    "assessment_items",
    "content_reports",
    "content_revisions",
    "message_modes",
    "learning_gaps",
    "gap_evidence",
    "review_deferrals",
    "course_policies",
    "source_assets",
    "notebook",
    "visuals",
    "evaluations",
    "evaluation_attempts",
    "study_sessions",
    "diagnostic_sessions",
    "diagnostic_turns",
    "concept_connections",
    "assistance_events",
    "practice_sessions",
    "practice_problems",
    "practice_submissions",
    "practice_help",
    "request_manifests",
)


MAX_ARCHIVE_BYTES = 100 * 1024 * 1024


JSON_FIELDS = {
    "courses": ("plan",),
    "sources": ("pages",),
    "concepts": (
        "source_pages",
        "lesson",
        "remediation",
        "failed_questions",
        "generation_context",
        "tutor_state",
    ),
    "attempts": ("questions", "result"),
    "generations": ("output", "diagnostics"),
    "generation_responses": ("diagnostics",),
    "drafts": ("data",),
    "app_state": ("data",),
    "jobs": ("config", "payload", "result"),
    "assessment_items": ("question", "audit"),
    "content_reports": ("snapshot", "outcome"),
    "content_revisions": ("original", "replacement", "verification"),
    "gap_evidence": ("snapshot",),
    "visuals": ("data", "audit"),
    "evaluations": ("banks", "audit"),
    "notebook": ("citations",),
    "diagnostic_sessions": ("summary",),
    "diagnostic_turns": ("prompt", "response"),
    "concept_connections": ("data", "verification"),
    "assistance_events": ("verification",),
    "practice_sessions": ("draft",),
    "practice_problems": ("data", "verification"),
    "practice_submissions": ("work", "feedback"),
    "practice_help": ("response", "verification"),
    "request_manifests": ("data",),
}


def require_idle(connection):
    require_study_access(connection)
    if connection.execute(
        "SELECT 1 FROM jobs WHERE status IN ('queued','running','cancelling','retrying') LIMIT 1"
    ).fetchone():
        raise DomainError("Finish or cancel generation jobs before changing the library.", 409)


def export_archive(database):
    # SQLite's backup API supplies one consistent snapshot even during ordinary writes.
    snapshot = sqlite3.connect(":memory:")
    snapshot.row_factory = sqlite3.Row
    try:
        with database.connect() as connection:
            require_study_access(connection)
            connection.backup(snapshot)
        data = {
            table: [dict(row) for row in snapshot.execute(f"SELECT * FROM {table}")]
            for table in TABLES
        }
    finally:
        snapshot.close()
    data["app_state"] = [r for r in data["app_state"] if r["key"] != "study-time-consent"]
    content = encode(data).encode("utf-8")
    if len(content) > MAX_ARCHIVE_BYTES:
        raise DomainError("This library exceeds the prototype's 100 MB archive limit.", 413)
    manifest = {
        "format": "coeus-learning-archive",
        "version": 1,
        "schema_version": SCHEMA_VERSION,
        "created_at": utc_now(),
        "sha256": hashlib.sha256(content).hexdigest(),
        "credentials_included": False,
    }
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("manifest.json", encode(manifest))
        archive.writestr("learning.json", content)
    return buffer.getvalue()


def decode_archive(database, raw):
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            if sorted(archive.namelist()) != ["learning.json", "manifest.json"]:
                raise ValueError("Unexpected archive members")
            if sum(item.file_size for item in archive.infolist()) > MAX_ARCHIVE_BYTES:
                raise DomainError("The expanded archive exceeds 100 MB.", 413)
            manifest = json.loads(archive.read("manifest.json"))
            content = archive.read("learning.json")
        if (
            manifest.get("format") != "coeus-learning-archive"
            or manifest.get("version") != 1
            or manifest.get("schema_version") not in range(2, SCHEMA_VERSION + 1)
        ):
            raise ValueError("Unsupported format")
        if manifest.get("sha256") != hashlib.sha256(content).hexdigest():
            raise ValueError("Checksum mismatch")
        data = json.loads(content)
        if manifest["schema_version"] < 11:
            data.setdefault("request_manifests", [])
        if manifest["schema_version"] < 10:
            for table in (
                "practice_sessions",
                "practice_problems",
                "practice_submissions",
                "practice_help",
            ):
                data.setdefault(table, [])
        if manifest["schema_version"] < 9:
            data.setdefault("assistance_events", [])
        if manifest["schema_version"] < 8:
            data.setdefault("concept_connections", [])
        concept_ids = {r["id"] for r in data["concepts"]}
        data["concept_connections"] = [
            r
            for r in data["concept_connections"]
            if r["left_id"] in concept_ids and r["right_id"] in concept_ids
        ]
        if manifest["schema_version"] < 7:
            data.setdefault("diagnostic_sessions", [])
            data.setdefault("diagnostic_turns", [])
        if manifest["schema_version"] < 6:
            data.setdefault("course_notebooks", [])
        if manifest["schema_version"] == 2:
            for table in ("assessment_items", "content_reports", "content_revisions"):
                data.setdefault(table, [])
        if manifest["schema_version"] in {2, 3}:
            for table in (
                "learning_gaps",
                "gap_evidence",
                "review_deferrals",
                "course_policies",
                "source_assets",
                "message_modes",
            ):
                data.setdefault(table, [])
        if manifest["schema_version"] in {2, 3, 4}:
            for table in (
                "notebook",
                "visuals",
                "evaluations",
                "evaluation_attempts",
                "study_sessions",
            ):
                data.setdefault(table, [])
        data["app_state"] = [r for r in data["app_state"] if r.get("key") != "study-time-consent"]
        if set(data) != set(TABLES):
            raise ValueError("Unexpected tables")
        with database.connect() as connection:
            for table, rows in data.items():
                columns = {row[1] for row in connection.execute(f"PRAGMA table_info({table})")}
                if not isinstance(rows, list) or len(rows) > 200_000:
                    raise ValueError("Invalid row count")
                for row in rows:
                    if (
                        not isinstance(row, dict)
                        or set(row) != columns
                        or any(
                            not isinstance(value, (str, int, float, type(None)))
                            for value in row.values()
                        )
                    ):
                        raise ValueError("Invalid columns or values")
                    for field in JSON_FIELDS.get(table, ()):
                        if row[field] is not None:
                            json.loads(row[field])
                    if table == "messages" and row["role"] == "assistant":
                        json.loads(row["body"])
                    if table == "source_assets":
                        raw_pdf = base64.b64decode(row["pdf"], validate=True)
                        if (
                            len(raw_pdf) > 20 * 1024 * 1024
                            or not raw_pdf.startswith(b"%PDF-")
                            or hashlib.sha256(raw_pdf).hexdigest() != row["sha256"]
                        ):
                            raise ValueError("Invalid PDF asset")
                    if table == "course_policies" and row["source_policy"] not in {
                        "supplement",
                        "uploaded_only",
                    }:
                        raise ValueError("Invalid source policy")
                    if table == "jobs":
                        if row["kind"] not in jobs.JOB_KINDS:
                            raise ValueError("Invalid job configuration")
                        routing.validate_snapshot(json.loads(row["config"]))
                    if table == "request_manifests":
                        context.RequestManifest.model_validate_json(row["data"])
                    if table == "visuals":
                        Visual.model_validate_json(row["data"])
                        VisualAudit.model_validate_json(row["audit"])
                    if table == "course_notebooks":
                        CourseNoteEdit.model_validate(
                            {"body": row["body"], "revision": row["revision"]}
                        )
                    if table == "evaluations":
                        EvaluationBank.model_validate_json(row["banks"])
                    if table == "diagnostic_sessions":
                        diagnostics.validate_saved_session(row)
                    if table == "diagnostic_turns":
                        diagnostics.validate_saved_turn(row)
                    if table == "concept_connections":
                        relation = connections.Relation.model_validate_json(row["data"])
                        if (relation.left_id, relation.right_id, relation.kind) != (
                            row["left_id"],
                            row["right_id"],
                            row["kind"],
                        ):
                            raise ValueError("Connection endpoints do not match their content")
        # Stage a fresh database: never attach or execute a user-supplied SQL database.
        stage = Database(database.path.parent / "restores" / f"check-{uuid4().hex}.sqlite3")
        stage.initialize()
        try:
            with stage.connect() as connection:
                insert_data(connection, data)
                diagnostics.validate_library(connection)
                assistance.validate_library(connection)
                practice.validate_library(connection)
                practice_help.validate_library(connection)
                context.validate_library(connection)
                if connection.execute("PRAGMA foreign_key_check").fetchall():
                    raise ValueError("Broken references")
        finally:
            stage.path.unlink(missing_ok=True)
        return data
    except DomainError:
        raise
    except (
        ValueError,
        KeyError,
        TypeError,
        zipfile.BadZipFile,
        sqlite3.Error,
        UnicodeError,
        RecursionError,
        AttributeError,
        RuntimeError,
    ):
        raise DomainError(
            "The archive is corrupt, unsupported, or failed integrity validation. Your current library was not changed."
        ) from None


def insert_data(connection, data):
    for table in TABLES:
        for row in data[table]:
            columns = list(row)
            connection.execute(
                f"INSERT INTO {table} ({','.join(columns)}) VALUES ({','.join('?' for _ in columns)})",
                [row[column] for column in columns],
            )


def preview_restore(database, raw):
    with database.connect() as connection:
        require_idle(connection)
    data = decode_archive(database, raw)
    identifier = uuid4().hex
    directory = database.path.parent / "restores"
    directory.mkdir(exist_ok=True)
    (directory / f"{identifier}.json").write_text(encode(data), encoding="utf-8")
    return {
        "preview_id": identifier,
        "courses": len(data["courses"]),
        "lessons": sum(bool(row["lesson"]) for row in data["concepts"]),
        "messages": len(data["messages"]),
        "attempts": len(data["attempts"]),
        "assessment_versions": len(data["assessment_items"]),
        "reports": len(data["content_reports"]),
        "revisions": len(data["content_revisions"]),
        "credentials_included": False,
        "replaces_library": True,
    }


def restore_archive(database, identifier):
    if len(identifier) != 32 or any(char not in "0123456789abcdef" for char in identifier):
        raise DomainError("Invalid restore preview.")
    path = database.path.parent / "restores" / f"{identifier}.json"
    if not path.is_file():
        raise DomainError("Restore preview not found. Upload and preview the archive again.", 404)
    data = json.loads(path.read_text(encoding="utf-8"))
    # Imported jobs never auto-contact a provider. The learner explicitly resumes them.
    for job in data["jobs"]:
        if job["status"] in {"queued", "running", "cancelling", "retrying"}:
            job["status"] = "interrupted"
    for diagnostic in data["diagnostic_sessions"]:
        if diagnostic["state"] == "preparing":
            diagnostic["state"] = "stopped"
            diagnostic["revision"] += 1
            diagnostic["job_id"] = None
    for event in data["assistance_events"]:
        if event["state"] == "preparing":
            event["state"] = "stopped"
    for session in data["practice_sessions"]:
        if session["state"] in {"preparing", "active"}:
            session["state"] = "stopped"
            session["revision"] += 1
    with database.connect() as connection:
        require_idle(connection)
    backup = export_archive(database)
    directory = database.path.parent / "backups"
    directory.mkdir(exist_ok=True)
    safety_path = directory / f"before-restore-{uuid4().hex}.coeus.zip"
    safety_path.write_bytes(backup)
    with database.connect() as connection:
        connection.execute("BEGIN IMMEDIATE")
        require_idle(connection)
        connection.execute("PRAGMA defer_foreign_keys = ON")
        consent = connection.execute(
            "SELECT * FROM app_state WHERE key='study-time-consent'"
        ).fetchone()
        for table in reversed(TABLES):
            connection.execute(f"DELETE FROM {table}")
        insert_data(connection, data)
        connection.execute("DELETE FROM imports")
        if consent:
            connection.execute("INSERT OR REPLACE INTO app_state VALUES (?,?,?)", tuple(consent))
        if connection.execute("PRAGMA foreign_key_check").fetchall():
            raise DomainError(
                "Restore failed its final integrity check. Your current library was preserved."
            )
    path.unlink(missing_ok=True)
    return {"restored": True, "safety_backup": safety_path.name}


def trash_course(database, course_id):
    with database.connect() as connection:
        connection.execute("BEGIN IMMEDIATE")
        require_idle(connection)
        if not connection.execute(
            "UPDATE courses SET deleted_at = ? WHERE id = ? AND deleted_at IS NULL",
            (utc_now(), course_id),
        ).rowcount:
            raise DomainError("Course not found.", 404)


def restore_course(database, course_id):
    with database.connect() as connection:
        require_idle(connection)
        if not connection.execute(
            "UPDATE courses SET deleted_at = NULL WHERE id = ? AND deleted_at IS NOT NULL",
            (course_id,),
        ).rowcount:
            raise DomainError("Course not found in Trash.", 404)


def purge_course(database, course_id):
    with database.connect() as connection:
        connection.execute("BEGIN IMMEDIATE")
        require_idle(connection)
        if not connection.execute(
            "SELECT 1 FROM courses WHERE id = ? AND deleted_at IS NOT NULL", (course_id,)
        ).fetchone():
            raise DomainError("Only a course already in Trash can be permanently removed.", 409)
        workspace.delete_course_state(connection, course_id)
        engine.delete_course_state(connection, course_id)
        jobs.delete_course_state(connection, course_id)
        questions.delete_course_state(connection, course_id)
        preparation.delete_course_state(connection, course_id)
        tutor.delete_course_state(connection, course_id)
        connection.execute("DELETE FROM courses WHERE id=?", (course_id,))
