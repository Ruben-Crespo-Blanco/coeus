"""Begin test, saved forms, atomic issuance and bounded preparation ahead."""

import json
from uuid import uuid4

import backend.assessment.attempts as attempts
from backend.assessment.questions import generate_question_bank, save_checked_bank
from backend.database import encode
from backend.errors import DomainError
from backend.generation.jobs import read_recovery, remember_error
from backend.learning.progress import course_detail
from backend.policy import (
    get_concept,
    preparation_scope,
    require_study_access,
    require_unlocked,
    select_scope,
)
from backend.runtime import utc_now
from backend.schemas import ExamRequest


def read_preparation(connection, identifier):
    row = connection.execute(
        "SELECT data FROM app_state WHERE key=?", (f"test-preparation:{identifier}",)
    ).fetchone()
    if not row:
        raise DomainError("Fresh test preparation not found. Generate a new test.", 409)
    return json.loads(row[0])


def save_preparation(connection, identifier, data):
    connection.execute(
        "INSERT OR REPLACE INTO app_state VALUES (?,?,?)",
        (f"test-preparation:{identifier}", encode(data), utc_now()),
    )


def exposed_items(connection, course_id):
    return {
        q.get("item_version_id", q["id"])
        for row in connection.execute(
            "SELECT questions FROM attempts WHERE course_id=?", (course_id,)
        )
        for q in json.loads(row[0])
    }


def preparation_valid(connection, saved, *, exposed=None):
    if not saved.get("ready") or saved.get("attempt_id") or not saved.get("items"):
        return False
    if exposed is None:
        exposed = exposed_items(connection, saved["course_id"])
    for concept_id, identifiers in saved["items"].items():
        if not identifiers:
            return False
        for identifier in identifiers:
            row = connection.execute(
                "SELECT concept_id,status FROM assessment_items WHERE id=?", (identifier,)
            ).fetchone()
            if (
                not row
                or row["concept_id"] != concept_id
                or row["status"] != "eligible"
                or identifier in exposed
            ):
                return False
    return True


def find_ready_preparation(connection, course_id, request):
    exposed = exposed_items(connection, course_id)
    for row in connection.execute(
        "SELECT key,data FROM app_state WHERE key LIKE 'test-preparation:%' AND json_extract(data,'$.course_id')=? AND json_extract(data,'$.ready')=1 AND json_extract(data,'$.attempt_id') IS NULL ORDER BY updated_at",
        (course_id,),
    ):
        saved = json.loads(row["data"])
        if all(
            saved.get(key) == value
            for key, value in {
                "scope": request.scope,
                "scope_id": request.scope_id,
                "purpose": request.purpose,
            }.items()
        ) and preparation_valid(connection, saved, exposed=exposed):
            return row["key"].split(":", 1)[1]
    return None


def inventory(database, course_id):

    detail = course_detail(database, course_id)
    tests = []
    with database.connect() as connection:
        exposed = exposed_items(connection, course_id)
        concepts = connection.execute(
            "SELECT id,title,lesson,introduced,chapter_index,unit_index FROM concepts WHERE course_id=? ORDER BY position",
            (course_id,),
        ).fetchall()
        titles = {c["id"]: c["title"] for c in concepts}
        titles[course_id] = detail["plan"]["title"]
        for chapter in detail["plan"]["chapters"]:
            titles[chapter["id"]] = chapter["title"]
            for unit in chapter["units"]:
                titles[unit["id"]] = unit["title"]
        for row in connection.execute(
            "SELECT key,data,updated_at FROM app_state WHERE key LIKE 'test-preparation:%' AND json_extract(data,'$.course_id')=? ORDER BY updated_at DESC",
            (course_id,),
        ):
            saved = json.loads(row["data"])
            attempt = connection.execute(
                "SELECT submitted_at,cancelled_at FROM attempts WHERE id=?",
                (saved.get("attempt_id"),),
            ).fetchone()
            state = (
                "submitted"
                if attempt and attempt["submitted_at"]
                else "left"
                if attempt and attempt["cancelled_at"]
                else "active"
                if attempt
                else "ready"
                if preparation_valid(connection, saved, exposed=exposed)
                else "needs_preparation"
            )
            allowed = False
            try:
                select_scope(connection, course_id, saved["scope"], saved["scope_id"])
                allowed = True
            except DomainError:
                pass
            tests.append(
                {
                    "preparation_id": row["key"].split(":", 1)[1],
                    "scope": saved["scope"],
                    "scope_id": saved["scope_id"],
                    "purpose": saved["purpose"],
                    "title": titles.get(saved["scope_id"], "Saved test"),
                    "state": state,
                    "start_allowed": allowed,
                    "updated_at": row["updated_at"],
                }
            )
        pending = [
            {
                "id": row["id"],
                "status": row["status"],
                "stage": row["stage"],
                "retry_at": read_recovery(connection, row["id"]).get("retry_at"),
                "scope": json.loads(row["payload"]).get("request", {}).get("scope"),
                "scope_id": json.loads(row["payload"]).get("request", {}).get("scope_id"),
            }
            for row in connection.execute(
                "SELECT id,status,stage,payload FROM jobs WHERE kind='exam' AND owner_id=? AND status IN ('queued','running','retrying','blocked') ORDER BY created_at",
                (course_id,),
            )
        ]
        lesson_jobs = {
            r["owner_id"]: r["status"]
            for r in connection.execute(
                "SELECT j.owner_id,j.status FROM jobs j JOIN concepts c ON c.id=j.owner_id WHERE c.course_id=? AND j.kind IN ('lesson','lesson_prefetch') AND j.status IN ('queued','running','retrying','blocked') ORDER BY j.created_at",
                (course_id,),
            )
        }
        preparing = {j["id"]: j["status"] for j in pending}
        for test in tests:
            if test["state"] == "needs_preparation" and test["preparation_id"] in preparing:
                test["state"] = preparing[test["preparation_id"]]
    return {
        "tests": tests,
        "preparing": pending,
        "lessons": [
            {
                "concept_id": c["id"],
                "title": c["title"],
                "state": "prepared" if c["lesson"] else lesson_jobs.get(c["id"], "not_generated"),
                "chapter": titles.get(
                    f"{course_id}:chapter:{c['chapter_index']}", f"Chapter {c['chapter_index'] + 1}"
                ),
                "introduced": bool(c["introduced"]),
                "unlocked": detail["progress"][c["id"]]["unlocked"],
            }
            for c in concepts
        ],
    }


def check_request(connection, course_id, request):

    require_study_access(connection)
    concepts = select_scope(connection, course_id, request.scope, request.scope_id)
    if request.purpose == "recall":
        concept = concepts[0]
        if request.scope != "concept" or not concept["mastered"]:
            raise DomainError("Recall tests target one previously mastered concept.")
        if not concept["next_review_at"] or concept["next_review_at"] > utc_now():
            raise DomainError("This concept is not due for recall yet.", 409)
    return concepts


async def prepare_test(database, factory, course_id, request, identifier):
    with database.connect() as connection:
        concepts = check_request(connection, course_id, request)
    return await _prepare_test(database, factory, course_id, request, identifier, concepts)


async def prepare_chapter_test(database, factory, course_id, request, identifier, anchor):
    """Prepare only the chapter allowed by the saved prefetch horizon."""
    with database.connect() as connection:
        validate_preload(
            connection, "exam", course_id, {"anchor": anchor, "request": request.model_dump()}
        )
        concepts = preparation_scope(connection, course_id, request.scope, request.scope_id)
    return await _prepare_test(database, factory, course_id, request, identifier, concepts)


async def _prepare_test(database, factory, course_id, request, identifier, concepts):

    with database.connect() as connection:
        connection.execute("BEGIN IMMEDIATE")
        require_study_access(connection)
        try:
            saved = read_preparation(connection, identifier)
        except DomainError:
            saved = {
                "course_id": course_id,
                "scope": request.scope,
                "scope_id": request.scope_id,
                "purpose": request.purpose,
                "items": {},
                "ready": False,
                "attempt_id": None,
            }
            save_preparation(connection, identifier, saved)
        if request.purpose == "bank_practice":
            raise DomainError("Practice uses previously seen questions without generation.")
    for concept in concepts:
        with database.connect() as connection:
            saved = read_preparation(connection, identifier)
            if concept["id"] in saved["items"]:
                continue
        checked = await generate_question_bank(
            database, factory, concept, preparation_id=identifier
        )
        with database.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            saved = read_preparation(connection, identifier)
            if concept["id"] not in saved["items"]:
                saved["items"][concept["id"]] = save_checked_bank(connection, checked)
                save_preparation(connection, identifier, saved)
        checked.recovery.clear()
    with database.connect() as connection:
        saved = read_preparation(connection, identifier)
        saved["ready"] = True
        save_preparation(connection, identifier, saved)
    # Only metadata crosses the job boundary, never questions or answer keys.
    return {
        "course_id": course_id,
        "preparation_id": identifier,
        "scope": request.scope,
        "scope_id": request.scope_id,
        "purpose": request.purpose,
    }


def seen_questions(connection, course_id, concept_id=None):

    require_study_access(connection)
    if not connection.execute(
        "SELECT 1 FROM courses WHERE id=? AND deleted_at IS NULL", (course_id,)
    ).fetchone():
        raise DomainError("Course not found.", 404)
    questions = {}
    for row in connection.execute(
        "SELECT questions FROM attempts WHERE course_id=? AND purpose IN ('practice','recall') ORDER BY issued_at",
        (course_id,),
    ):
        for question in json.loads(row[0]):
            if concept_id and question["concept_id"] != concept_id:
                continue
            concept = get_concept(connection, question["concept_id"])
            require_unlocked(connection, concept)
            item_id = question.get("item_version_id", question["id"])
            item = connection.execute(
                "SELECT status FROM assessment_items WHERE id=?", (item_id,)
            ).fetchone()
            if item and item[0] != "eligible":
                continue
            questions[item_id] = question
    return list(questions.values())


def practice_bank(database, course_id):
    with database.connect() as connection:
        questions = seen_questions(connection, course_id)
        concepts = []
        for row in connection.execute(
            "SELECT id,title FROM concepts WHERE course_id=? ORDER BY position", (course_id,)
        ):
            subset = [q for q in questions if q["concept_id"] == row["id"]]
            if subset:
                concepts.append(
                    {"concept_id": row["id"], "title": row["title"], "count": len(subset)}
                )
        return {"count": len(questions), "concepts": concepts}


def preload_horizon(connection, anchor_id):
    require_study_access(connection)
    anchor = get_concept(connection, anchor_id)
    require_unlocked(connection, anchor)
    chapters = [
        r[0]
        for r in connection.execute(
            "SELECT DISTINCT chapter_index FROM concepts WHERE course_id=? AND chapter_index>=? ORDER BY chapter_index LIMIT 2",
            (anchor["course_id"], anchor["chapter_index"]),
        )
    ]
    rows = connection.execute(
        "SELECT * FROM concepts WHERE course_id=? AND chapter_index BETWEEN ? AND ? ORDER BY position",
        (anchor["course_id"], chapters[0], chapters[-1]),
    ).fetchall()
    return anchor, rows


def validate_preload(connection, kind, owner, payload):
    anchor, rows = preload_horizon(connection, payload["anchor"])
    if kind == "lesson_prefetch":
        if owner not in {r["id"] for r in rows}:
            raise DomainError("This lesson is outside the preparation window.", 403)
    elif (
        owner != anchor["course_id"]
        or payload["request"]["scope"] != "chapter"
        or payload["request"]["scope_id"] != f"{owner}:chapter:{anchor['chapter_index']}"
    ):
        raise DomainError("Only the current chapter test can be prepared ahead.", 403)


def schedule_preload(manager, anchor_id, config):
    with manager.database.connect() as connection:
        anchor, rows = preload_horizon(connection, anchor_id)
        if not anchor["lesson"] or not anchor["introduced"]:
            return {"scheduled": [], "message": "Preparation follows the opened lesson."}
        connection.execute(
            "INSERT OR REPLACE INTO app_state VALUES (?,?,?)",
            (
                f"preload:{anchor['course_id']}",
                encode({"anchor": anchor_id, "course_id": anchor["course_id"]}),
                utc_now(),
            ),
        )
    scheduled = []

    def prepare_test(request, *, anchor_id=None):

        with manager.database.connect() as connection:
            latest = connection.execute(
                "SELECT status FROM jobs WHERE kind='exam' AND owner_id=? AND COALESCE(json_extract(payload,'$.request.scope_id'),json_extract(result,'$.scope_id'))=? AND COALESCE(json_extract(payload,'$.request.purpose'),json_extract(result,'$.purpose'))=? ORDER BY created_at DESC LIMIT 1",
                (anchor["course_id"], request.scope_id, request.purpose),
            ).fetchone()
            if (
                latest
                and latest[0] == "cancelled"
                and not find_ready_preparation(connection, anchor["course_id"], request)
            ):
                return
        scheduled.append(
            request_test(
                manager, anchor["course_id"], request, config, background=True, anchor=anchor_id
            )["id"]
        )

    # One unseen test for the current lesson, reused until it is actually issued.
    request = ExamRequest(scope_id=anchor_id)
    prepare_test(request)
    for row in rows:
        if row["lesson"]:
            continue
        payload = {
            "anchor": anchor_id,
            "background": True,
            "ahead": row["chapter_index"] > anchor["chapter_index"],
        }
        with manager.database.connect() as connection:
            stopped = connection.execute(
                "SELECT status FROM jobs WHERE kind='lesson_prefetch' AND owner_id=? ORDER BY created_at DESC LIMIT 1",
                (row["id"],),
            ).fetchone()
        if stopped and stopped[0] == "cancelled":
            continue
        scheduled.append(manager.enqueue("lesson_prefetch", row["id"], config, payload)["id"])
    current = [r for r in rows if r["chapter_index"] == anchor["chapter_index"]]
    if all(r["lesson"] for r in current):
        request = ExamRequest(
            scope="chapter", scope_id=f"{anchor['course_id']}:chapter:{anchor['chapter_index']}"
        )
        prepare_test(request, anchor_id=anchor_id)
    return {"scheduled": scheduled}


def request_test(manager, course_id, request, config, *, background=False, anchor=None):
    with manager.database.connect() as connection:
        require_study_access(connection)
        if anchor:
            validate_preload(
                connection, "exam", course_id, {"anchor": anchor, "request": request.model_dump()}
            )
            preparation_scope(connection, course_id, request.scope, request.scope_id)
        else:
            check_request(connection, course_id, request)
        identifier = find_ready_preparation(connection, course_id, request)
        if identifier:
            saved = read_preparation(connection, identifier)
            return {
                "id": identifier,
                "kind": "exam",
                "owner_id": course_id,
                "status": "succeeded",
                "stage": "Ready",
                "result": {
                    "course_id": course_id,
                    "preparation_id": identifier,
                    "scope": saved["scope"],
                    "scope_id": saved["scope_id"],
                    "purpose": saved["purpose"],
                    "consumed": False,
                },
            }
    return manager.enqueue(
        "exam",
        course_id,
        config,
        {
            "request": request.model_dump(exclude={"preparation_id"}),
            "nonce": uuid4().hex,
            "background": background,
            **({"preload": True, "anchor": anchor} if anchor else {}),
        },
    )


async def begin_test(manager, course_id, request, config):

    active = attempts.active_exam(manager.database)
    if active:
        return {
            "attempt": start_exam(
                manager.database, manager.settings, course_id, request, generation_paused=True
            )
        }
    if request.purpose == "bank_practice":
        return {"attempt": await issue_test(manager, course_id, request)}
    if request.preparation_id:
        return {"attempt": await issue_test(manager, course_id, request)}
    with manager.database.connect() as connection:
        check_request(connection, course_id, request)
        identifier = find_ready_preparation(connection, course_id, request)
    if identifier:
        return {
            "attempt": await issue_test(
                manager, course_id, request.model_copy(update={"preparation_id": identifier})
            )
        }
    if callable(config):
        config = config()
    job = request_test(manager, course_id, request, config)
    if job["status"] == "succeeded":
        prepared = request.model_copy(update={"preparation_id": job["result"]["preparation_id"]})
        return {"attempt": await issue_test(manager, course_id, prepared)}
    return {"job": job}


async def issue_test(manager, course_id, request):

    # Generation pauses at checkpoints; in-flight calls finish without being discarded.
    manager.issuing_exam = True
    try:
        return start_exam(
            manager.database, manager.settings, course_id, request, generation_paused=True
        )
    finally:
        manager.issuing_exam = False


def continue_preload(manager, job, payload, config, result):
    schedule_preload(manager, payload["anchor"], config)


async def run_exam_job(job, payload, factory, *, database):
    request = ExamRequest.model_validate(payload["request"])
    if payload.get("preload"):
        return await prepare_chapter_test(
            database, factory, job["owner_id"], request, job["id"], payload["anchor"]
        )
    return await prepare_test(database, factory, job["owner_id"], request, job["id"])


def authorize_job(connection, kind, owner, payload):
    if kind == "lesson_prefetch" or (kind == "exam" and payload.get("preload")):
        validate_preload(connection, kind, owner, payload)
    if kind == "exam":
        request = ExamRequest.model_validate(payload["request"])
        if payload.get("preload"):
            preparation_scope(connection, owner, request.scope, request.scope_id)
        else:
            check_request(connection, owner, request)


def find_pending_job(connection, kind, owner, payload):
    if kind != "exam":
        return None
    pending = connection.execute(
        "SELECT id FROM jobs WHERE kind='exam' AND owner_id=? AND status IN ('queued','running','cancelling','retrying','blocked') AND json_extract(payload,'$.request.scope')=? AND json_extract(payload,'$.request.scope_id')=? AND json_extract(payload,'$.request.purpose')=? ORDER BY created_at LIMIT 1",
        (
            owner,
            payload["request"]["scope"],
            payload["request"]["scope_id"],
            payload["request"]["purpose"],
        ),
    ).fetchone()
    return pending[0] if pending else None


def describe_job(connection, job, view):
    if job["kind"] == "exam" and view["result"]:
        saved = read_preparation(connection, job["id"])
        view["result"]["consumed"] = bool(saved["attempt_id"])


def start_exam(database, settings, course_id, request, *, generation_paused=False):
    """Issue a checked form and consume its manifest in the same transaction."""
    with database.connect() as connection:
        connection.execute("BEGIN IMMEDIATE")
        if (
            not generation_paused
            and connection.execute(
                "SELECT 1 FROM jobs WHERE status IN ('queued','running','cancelling') LIMIT 1"
            ).fetchone()
        ):
            raise DomainError(
                "Finish or cancel the current generation jobs before starting a test.", 409
            )
        pending = connection.execute(
            "SELECT * FROM attempts WHERE submitted_at IS NULL AND cancelled_at IS NULL ORDER BY issued_at LIMIT 1"
        ).fetchone()
        if pending:
            if (
                pending["course_id"] == course_id
                and pending["scope"] == request.scope
                and pending["scope_id"] == request.scope_id
                and pending["purpose"] == request.purpose
            ):
                return attempts.public_attempt(pending, connection)
            raise DomainError("Finish or leave the active test before starting another.", 409)
        concepts = select_scope(connection, course_id, request.scope, request.scope_id)
        if request.purpose == "recall":
            if request.scope != "concept" or not concepts[0]["mastered"]:
                raise DomainError("Recall tests target one previously mastered concept.")
            if not concepts[0]["next_review_at"] or concepts[0]["next_review_at"] > utc_now():
                raise DomainError("This concept is not due for recall yet.", 409)
        pending = connection.execute(
            "SELECT * FROM attempts WHERE course_id = ? AND scope = ? AND scope_id = ? AND submitted_at IS NULL AND cancelled_at IS NULL",
            (course_id, request.scope, request.scope_id),
        ).fetchone()
        if pending:
            return attempts.public_attempt(pending, connection)

        preparation = None
        if request.purpose != "bank_practice":
            if not request.preparation_id:
                raise DomainError("Generate a fresh checked test first.", 409)
            preparation = read_preparation(connection, request.preparation_id)
            if (
                not preparation["ready"]
                or preparation["attempt_id"]
                or any(
                    preparation[k] != value
                    for k, value in {
                        "course_id": course_id,
                        "scope": request.scope,
                        "scope_id": request.scope_id,
                        "purpose": request.purpose,
                    }.items()
                )
            ):
                raise DomainError(
                    "This preparation is unavailable or belongs to another test. Generate a new test.",
                    409,
                )
        practice_questions = (
            {c["id"]: seen_questions(connection, course_id, c["id"]) for c in concepts}
            if request.purpose == "bank_practice"
            else {}
        )
        result = attempts.create_attempt(
            connection, settings, course_id, request, concepts, preparation, practice_questions
        )
        if preparation:
            preparation["attempt_id"] = result["id"]
            save_preparation(connection, request.preparation_id, preparation)
        return result


def recover_abandoned_test(connection, settings):
    """Resume the latest legacy content-check failure; never replay older attempts."""
    if not settings.automatic_generation_recovery:
        return
    # Adopt only the latest abandoned test request, never replay old history.
    latest = connection.execute(
        "SELECT id,status,error FROM jobs WHERE kind='exam' ORDER BY created_at DESC LIMIT 1"
    ).fetchone()
    if (
        latest
        and latest["status"] == "failed"
        and any(
            term in (latest["error"] or "")
            for term in (
                "Independent assessment",
                "content checks",
                "content failed validation",
            )
        )
    ):
        remember_error(connection, latest)
        connection.execute(
            "UPDATE jobs SET status='queued',stage='Continuing saved test preparation automatically',error=NULL,updated_at=? WHERE id=?",
            (utc_now(), latest["id"]),
        )


def delete_course_state(connection, course_id):
    """Remove this module's saved state before the course is deleted, in the same transaction."""
    connection.execute(
        "DELETE FROM app_state WHERE key LIKE 'test-preparation:%' AND json_extract(data, '$.course_id')=?",
        (course_id,),
    )
    connection.execute("DELETE FROM app_state WHERE key=?", (f"preload:{course_id}",))


async def start_test_synchronously(database, settings, provider_factory, course_id, exam_request):
    """Compatibility endpoint: await the same preparation used by durable tasks."""
    active = attempts.active_exam(database)
    if active or exam_request.preparation_id or exam_request.purpose == "bank_practice":
        return start_exam(database, settings, course_id, exam_request)
    # Compatibility for API clients; the UI uses durable background jobs instead.
    with database.connect() as connection:
        if connection.execute(
            "SELECT 1 FROM jobs WHERE status IN ('queued','running','cancelling')"
        ).fetchone():
            raise DomainError("Finish or cancel generation jobs before starting a test.", 409)
    identifier = uuid4().hex
    await prepare_test(
        database,
        provider_factory,
        course_id,
        exam_request,
        identifier,
    )
    return start_exam(
        database,
        settings,
        course_id,
        exam_request.model_copy(update={"preparation_id": identifier}),
    )
