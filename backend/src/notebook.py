"""Personal reference material; notes never become assessment or tutor authority."""

import json
from typing import Literal
from urllib.parse import urlencode
from uuid import uuid4

from pydantic import Field

from backend.src.curriculum import get_concept, now, require_unlocked
from backend.src.database import encode
from backend.src.errors import DomainError
from backend.src.models import StrictModel
from backend.src.pedagogy import require_study_access
from backend.src.sources import cited_source_ids, concept_sources, normalize


class Note(StrictModel):
    kind: Literal["note", "bookmark"] = "note"
    anchor_kind: Literal["lesson", "message", "source"] = "lesson"
    anchor_id: str = Field(default="", max_length=200)
    source_id: str | None = Field(default=None, max_length=150)
    page: int | None = Field(default=None, ge=1)
    quote: str = Field(default="", max_length=500)
    body: str = Field(default="", max_length=10000)


class NoteEdit(StrictModel):
    body: str = Field(max_length=10000)


class CourseNoteEdit(StrictModel):
    body: str = Field(max_length=100000)
    revision: int = Field(ge=0)


def require_course(connection, course_id):
    require_study_access(connection)
    row = connection.execute(
        "SELECT title FROM courses WHERE id=? AND deleted_at IS NULL", (course_id,)
    ).fetchone()
    if not row:
        raise DomainError("Course not found.", 404)
    return row[0]


def course_document(database, course_id, value=None):
    """One learner-authored document across the course, with lost-update protection."""
    with database.connect() as c:
        if value is not None:
            c.execute("BEGIN IMMEDIATE")
        title = require_course(c, course_id)
        row = c.execute("SELECT * FROM course_notebooks WHERE course_id=?", (course_id,)).fetchone()
        revision = row["revision"] if row else 0
        if value is not None:
            if value.revision != revision:
                raise DomainError(
                    "This course notebook changed in another tab. Your unsaved text has not replaced the saved version. Copy or merge your notes before reloading it.",
                    409,
                )
            c.execute(
                "INSERT INTO course_notebooks VALUES (?,?,?,?) ON CONFLICT(course_id) DO UPDATE SET body=excluded.body,revision=excluded.revision,updated_at=excluded.updated_at",
                (course_id, value.body, revision + 1, now()),
            )
            row = c.execute(
                "SELECT * FROM course_notebooks WHERE course_id=?", (course_id,)
            ).fetchone()
        return {
            "course_id": course_id,
            "title": title,
            "body": row["body"] if row else "",
            "revision": row["revision"] if row else 0,
            "updated_at": row["updated_at"] if row else None,
        }


def unlocked(connection, course_id=None):
    require_study_access(connection)
    rows = connection.execute(
        "SELECT concepts.* FROM concepts JOIN courses ON courses.id=concepts.course_id WHERE courses.deleted_at IS NULL AND (? IS NULL OR courses.id=?) ORDER BY courses.created_at, concepts.position",
        (course_id, course_id),
    ).fetchall()
    result = []
    for row in rows:
        try:
            require_unlocked(connection, row)
        except DomainError:
            continue
        result.append(row)
    return result


def create(database, concept_id, value):
    with database.connect() as c:
        require_study_access(c)
        concept = get_concept(c, concept_id)
        require_unlocked(c, concept)
        if not concept["lesson"]:
            raise DomainError("Open this lesson before saving notebook entries.", 409)
        quote = value.quote
        citations = []
        if value.anchor_kind == "lesson" and value.anchor_id:
            try:
                passage = json.loads(concept["lesson"])["sections"][int(value.anchor_id)]
            except (ValueError, IndexError):
                raise DomainError("Lesson passage not found.", 404) from None
            if int(value.anchor_id) < 0:
                raise DomainError("Lesson passage not found.", 404)
            quote = passage["text"][:500]
            citations = passage["citations"]
        if value.anchor_kind == "message":
            row = c.execute(
                "SELECT * FROM messages WHERE id=? AND concept_id=?", (value.anchor_id, concept_id)
            ).fetchone()
            if not row:
                raise DomainError("Discussion message not found.", 404)
            quote = (
                json.loads(row["body"])["text"] if row["role"] == "assistant" else row["body"]
            )[:500]
            if row["role"] == "assistant":
                citations = json.loads(row["body"]).get("citations", [])
        if value.anchor_kind == "source":
            if not value.source_id or not value.page or len(quote) < 8:
                raise DomainError("Select a source page and an exact quotation.")
            sources = concept_sources(c, concept, {value.source_id})
            text = next((json.loads(s["pages"]).get(str(value.page), "") for s in sources), "")
            if normalize(quote) not in normalize(text):
                raise DomainError("This quote is not in the lesson's assigned source pages.")
            citations = [{"source_id": value.source_id, "page": value.page, "quote": quote}]
        elif value.source_id is not None or value.page is not None:
            raise DomainError("Source anchors require a source notebook entry.")
        if value.kind == "note" and not value.body.strip():
            raise DomainError("Write a personal note first.")
        if value.kind == "bookmark":
            previous = c.execute(
                "SELECT id FROM notebook WHERE concept_id=? AND kind='bookmark' AND anchor_kind=? AND anchor_id=? AND quote=? AND source_id IS ? AND page IS ?",
                (
                    concept_id,
                    value.anchor_kind,
                    value.anchor_id,
                    quote,
                    value.source_id,
                    value.page,
                ),
            ).fetchone()
            if previous:
                return {"id": previous[0], "personal": True}
        identifier = uuid4().hex
        c.execute(
            "INSERT INTO notebook VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                identifier,
                concept_id,
                value.kind,
                value.anchor_kind,
                value.anchor_id,
                value.source_id,
                value.page,
                quote,
                value.body,
                now(),
                now(),
                encode(citations),
            ),
        )
    return {"id": identifier, "personal": True}


def entries(database, concept_id=None, course_id=None):
    with database.connect() as c:
        if course_id:
            require_course(c, course_id)
        allowed = {r["id"]: r for r in unlocked(c, course_id)}
        result = []
        for r in c.execute(
            "SELECT * FROM notebook WHERE (? IS NULL OR concept_id=?) ORDER BY updated_at DESC",
            (concept_id, concept_id),
        ):
            if r["concept_id"] not in allowed:
                continue
            concept = allowed[r["concept_id"]]
            base = f"/courses/{concept['course_id']}/lessons/{concept['id']}"
            target = (
                ("#passage-" + r["anchor_id"])
                if r["anchor_kind"] == "lesson" and r["anchor_id"]
                else ("#message-" + r["anchor_id"])
                if r["anchor_kind"] == "message"
                else "?"
                + urlencode({"source": r["source_id"], "page": r["page"], "quote": r["quote"]})
                if r["anchor_kind"] == "source"
                else ""
            )
            result.append({**dict(r), "concept_title": concept["title"], "url": base + target})
        return result


def change(database, identifier, value=None):
    with database.connect() as c:
        require_study_access(c)
        row = c.execute("SELECT * FROM notebook WHERE id=?", (identifier,)).fetchone()
        if not row:
            raise DomainError("Notebook entry not found.", 404)
        require_unlocked(c, get_concept(c, row["concept_id"]))
        if value is None:
            c.execute("DELETE FROM notebook WHERE id=?", (identifier,))
        else:
            c.execute(
                "UPDATE notebook SET body=?, updated_at=? WHERE id=?",
                (value.body, now(), identifier),
            )


def search(database, query, course_id=None):
    query = query.strip().casefold()
    if not query:
        return []
    results = []
    with database.connect() as c:
        require_study_access(c)
        for row in c.execute(
            "SELECT n.body,c.id,c.title FROM course_notebooks n JOIN courses c ON c.id=n.course_id WHERE c.deleted_at IS NULL AND (? IS NULL OR c.id=?)",
            (course_id, course_id),
        ):
            position = row["body"].casefold().find(query)
            if position >= 0:
                results.append(
                    {
                        "kind": "course note",
                        "title": row["title"],
                        "snippet": row["body"][max(0, position - 80) : position + 200],
                        "url": f"/courses/{row['id']}?notebook=1",
                    }
                )
                if len(results) >= 50:
                    return results
        for concept in unlocked(c, course_id):
            base = f"/courses/{concept['course_id']}/lessons/{concept['id']}"
            candidates = []
            if concept["lesson"]:
                for i, section in enumerate(json.loads(concept["lesson"])["sections"]):
                    candidates.append(("lesson", section["text"], base + f"#passage-{i}"))
                for source in concept_sources(
                    c, concept, cited_source_ids(json.loads(concept["lesson"]))
                ):
                    for page, text in json.loads(source["pages"]).items():
                        position = text.casefold().find(query)
                        if position >= 0:
                            quote = text[max(0, position - 80) : position + max(120, len(query))][
                                :500
                            ]
                            candidates.append(
                                (
                                    "source",
                                    text,
                                    base
                                    + "?"
                                    + urlencode(
                                        {"source": source["id"], "page": page, "quote": quote}
                                    ),
                                )
                            )
            for row in c.execute(
                "SELECT * FROM messages WHERE concept_id=? ORDER BY id", (concept["id"],)
            ):
                text = (
                    json.loads(row["body"])["text"] if row["role"] == "assistant" else row["body"]
                )
                candidates.append(("discussion", text, base + f"#message-{row['id']}"))
            for row in c.execute("SELECT * FROM notebook WHERE concept_id=?", (concept["id"],)):
                candidates.append(
                    ("personal note", row["body"] + "\n" + row["quote"], base + "?notebook=1")
                )
            for kind, text, url in candidates:
                position = text.casefold().find(query)
                if position >= 0:
                    results.append(
                        {
                            "kind": kind,
                            "title": concept["title"],
                            "snippet": text[max(0, position - 80) : position + 200],
                            "url": url,
                        }
                    )
                    if len(results) >= 50:
                        return results
    return results


def export(database, course_id=None):
    rows = entries(database, course_id=course_id)
    lines = [
        "# Personal learning notebook",
        "",
        "These are learner-authored notes and selected bookmarks, not authoritative teaching.",
        "",
    ]
    with database.connect() as c:
        for row in c.execute(
            "SELECT n.body,c.title FROM course_notebooks n JOIN courses c ON c.id=n.course_id WHERE c.deleted_at IS NULL AND (? IS NULL OR c.id=?) ORDER BY c.created_at",
            (course_id, course_id),
        ):
            lines += [f"## Course notes: {row['title']}", "", row["body"], ""]
        for row in rows:
            concept = get_concept(c, row["concept_id"])
            lines += [
                f"## {concept['title']}",
                "",
                f"Personal {row['kind']} · {row['updated_at']}",
                "",
                row["body"],
                "",
            ]
            if row["quote"]:
                lines += ["> " + row["quote"].replace("\n", "\n> "), ""]
            for citation in json.loads(row["citations"]):
                source = c.execute(
                    "SELECT title,url FROM sources WHERE id=?", (citation["source_id"],)
                ).fetchone()
                if source:
                    lines += [
                        f"Source: {source[0]}, original page {citation['page']}."
                        + (f" {source[1]}" if source[1] else ""),
                        "",
                    ]
            lines += [f"Lesson: /courses/{concept['course_id']}/lessons/{concept['id']}", ""]
    return "\n".join(lines)
