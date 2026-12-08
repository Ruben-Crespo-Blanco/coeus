"""Private learning drafts and the last safe resume location, never graded state."""

import json

from pydantic import Field

from backend.src.curriculum import get_concept, now, require_unlocked
from backend.src.database import encode
from backend.src.errors import DomainError
from backend.src.models import StrictModel
from backend.src.pedagogy import require_study_access


class ChatDraft(StrictModel):
    text: str = Field(default="", max_length=6000)
    client_id: str | None = Field(default=None, max_length=100)


class DraftAnswer(StrictModel):
    question_id: str
    selected_option_ids: list[str] = Field(default_factory=list, max_length=6)
    reasoning: str = Field(default="", max_length=6000)


class TestDraft(StrictModel):
    answers: list[DraftAnswer] = Field(default_factory=list, max_length=1000)


class ReadingPosition(StrictModel):
    course_id: str
    concept_id: str | None = None
    scroll: int = Field(default=0, ge=0, le=1_000_000)


def store(connection, kind, target, data):
    connection.execute(
        "INSERT INTO drafts VALUES (?, ?, ?, ?) ON CONFLICT(kind, target_id) DO UPDATE SET data=excluded.data, updated_at=excluded.updated_at",
        (kind, target, encode(data), now()),
    )


def read(connection, kind, target):
    row = connection.execute(
        "SELECT data FROM drafts WHERE kind = ? AND target_id = ?", (kind, target)
    ).fetchone()
    return json.loads(row["data"]) if row else None


def chat_draft(database, concept_id, draft=None):
    with database.connect() as connection:
        require_study_access(connection)
        concept = get_concept(connection, concept_id)
        require_unlocked(connection, concept)
        if draft is not None:
            store(connection, "chat", concept_id, draft.model_dump())
        return read(connection, "chat", concept_id) or {"text": "", "client_id": None}


def test_draft(database, attempt_id, draft=None):
    with database.connect() as connection:
        attempt = connection.execute(
            "SELECT * FROM attempts WHERE id = ?", (attempt_id,)
        ).fetchone()
        if not attempt:
            raise DomainError("Test not found.", 404)
        if attempt["submitted_at"] or attempt["cancelled_at"]:
            raise DomainError("This test is closed; its drafts can no longer be changed.", 409)
        if draft is not None:
            questions = {q["id"]: q for q in json.loads(attempt["questions"])}
            seen = set()
            for answer in draft.answers:
                if answer.question_id not in questions or answer.question_id in seen:
                    raise DomainError(
                        "Draft answers must reference distinct questions from this attempt."
                    )
                seen.add(answer.question_id)
                choices = answer.selected_option_ids
                if len(set(choices)) != len(choices) or not set(choices) <= {
                    o["id"] for o in questions[answer.question_id]["options"]
                }:
                    raise DomainError("Draft choices must belong to their issued question.")
            store(connection, "test", attempt_id, draft.model_dump())
        return read(connection, "test", attempt_id) or {"answers": []}


def position(database, value=None):
    with database.connect() as connection:
        require_study_access(connection)
        if value is not None:
            course = connection.execute(
                "SELECT 1 FROM courses WHERE id = ? AND deleted_at IS NULL", (value.course_id,)
            ).fetchone()
            if not course:
                raise DomainError("Course not found.", 404)
            if value.concept_id:
                concept = get_concept(connection, value.concept_id)
                if concept["course_id"] != value.course_id:
                    raise DomainError("Lesson does not belong to this course.", 404)
                require_unlocked(connection, concept)
            store(connection, "position", value.concept_id or value.course_id, value.model_dump())
            connection.execute(
                "INSERT INTO app_state VALUES ('resume', ?, ?) ON CONFLICT(key) DO UPDATE SET data=excluded.data, updated_at=excluded.updated_at",
                (value.model_dump_json(), now()),
            )
        row = connection.execute("SELECT data FROM app_state WHERE key = 'resume'").fetchone()
        if not row:
            return None
        data = json.loads(row["data"])
        course = connection.execute(
            "SELECT title FROM courses WHERE id = ? AND deleted_at IS NULL", (data["course_id"],)
        ).fetchone()
        if not course:
            return None
        return {
            **data,
            "course_title": course["title"],
            "url": f"/courses/{data['course_id']}"
            + (f"/lessons/{data['concept_id']}" if data.get("concept_id") else ""),
        }
