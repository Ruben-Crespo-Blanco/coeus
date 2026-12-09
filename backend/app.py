"""Local API and minimal frontend. Run: python -m uvicorn backend.app:app."""

import json
import os
import time
from contextlib import asynccontextmanager, nullcontext
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from backend.config import Settings
from backend.src import (
    archives,
    curriculum,
    learning,
    library_api,
    quality_api,
    section_one,
    study_api,
    tutor,
)
from backend.src.credentials import CredentialStore, public_preferences, resolve_provider
from backend.src.database import Database
from backend.src.errors import DomainError
from backend.src.jobs import JobManager
from backend.src.models import ExamRequest, ExamSubmission, ProviderPreferences, TutorMessage
from backend.src.observability import configure_logging, event, request_id
from backend.src.pedagogy import require_study_access
from backend.src.providers import MODEL_SUGGESTIONS, HTTPProvider
from backend.src.runtime_lock import exclusive_profile, profile_id
from backend.src.sources import WikipediaResearch

STATIC = Path(__file__).parent / "static"


def create_app(
    settings=None, provider_factory=None, research=None, credential_store=None, *, exclusive=True
):
    settings = settings or Settings()
    database = Database(settings.data_dir / "coeus.sqlite3")
    credentials = credential_store or CredentialStore(settings.data_dir)

    @asynccontextmanager
    async def lifespan(app):
        # Tests may opt out to simulate restarts in one process. Production holds
        # the profile before migration or job recovery can modify saved data.
        with exclusive_profile(settings.data_dir) if exclusive else nullcontext():
            configure_logging(settings.data_dir, settings.log_level)
            database.initialize()
            await manager.start()
            event("application.started")
            try:
                yield
            finally:
                await manager.close()

    app = FastAPI(
        title="Coeus",
        version="0.1.0",
        lifespan=lifespan,
        description="Local, single-learner prototype. No authentication; bind to loopback only.",
    )
    app.state.database = database
    app.state.settings = settings
    app.state.credentials = credentials
    app.state.research = research or WikipediaResearch()
    app.state.provider_factory = provider_factory or (
        lambda request: HTTPProvider(resolve_provider(database, credentials, request.headers))
    )

    def job_provider(config):
        headers = {
            "x-ai-provider": config.get("provider", ""),
            "x-ai-model": config.get("model", ""),
            "x-ai-base-url": config.get("base_url", ""),
        }
        return app.state.provider_factory(SimpleNamespace(headers=headers))

    manager = JobManager(database, settings, job_provider, app.state.research)
    app.state.jobs = manager
    app.include_router(
        library_api.router(
            database, settings, manager, lambda request: app.state.provider_factory(request)
        )
    )
    app.include_router(
        study_api.router(database, settings, lambda request: app.state.provider_factory(request))
    )
    app.include_router(
        quality_api.router(
            database, manager, lambda request: app.state.provider_factory(request), settings
        )
    )
    app.include_router(
        section_one.router(
            database, manager, lambda request: app.state.provider_factory(request), settings
        )
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "[::1]"])

    @app.middleware("http")
    async def local_origin(request: Request, call_next):
        origin = request.headers.get("origin")
        if origin and origin != str(request.base_url).rstrip("/"):
            return JSONResponse(
                {"detail": "Only same-origin browser requests are allowed."}, status_code=403
            )
        identifier = uuid4().hex
        token = request_id.set(identifier)
        started = time.monotonic()
        try:
            response = await call_next(request)
            event(
                "http.request",
                method=request.method,
                route=getattr(request.scope.get("route"), "path", "unmatched"),
                status=response.status_code,
                duration_ms=round((time.monotonic() - started) * 1000),
            )
        except Exception as error:
            event("http.unhandled_error", error_type=type(error).__name__)
            raise
        finally:
            request_id.reset(token)
        response.headers["X-Request-ID"] = identifier
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            "img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        )
        if request.url.path in {"/docs", "/redoc", "/docs/oauth2-redirect"}:
            # FastAPI's built-in documentation uses CDN assets and inline bootstrap code.
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
                "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
                "img-src 'self' data: https://fastapi.tiangolo.com; "
                "connect-src 'self'; frame-ancestors 'none'"
            )
        if response.headers.get("content-type", "").startswith("application/pdf"):
            response.headers["Content-Security-Policy"] = (
                "sandbox; default-src 'none'; frame-ancestors 'self'"
            )
        return response

    @app.exception_handler(DomainError)
    async def domain_error(request, error):
        event("application.error", error_type=type(error).__name__, status=error.status)
        return JSONResponse(
            {"detail": str(error), "request_id": request_id.get()}, status_code=error.status
        )

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request, error):
        # Validation reports must never echo an API key from a settings request.
        return JSONResponse(
            {
                "detail": [{"loc": item["loc"], "type": item["type"]} for item in error.errors()],
                "request_id": request_id.get(),
            },
            status_code=422,
        )

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(STATIC / "index.html")

    @app.get("/courses/{course_id}", include_in_schema=False)
    def course_page(course_id: str):
        with database.connect() as connection:
            if not connection.execute(
                "SELECT 1 FROM courses WHERE id = ? AND deleted_at IS NULL", (course_id,)
            ).fetchone():
                raise DomainError("Course not found.", 404)
        return FileResponse(STATIC / "index.html")

    @app.get("/courses/{course_id}/lessons/{concept_id}", include_in_schema=False)
    def lesson_page(course_id: str, concept_id: str):
        with database.connect() as connection:
            concept = curriculum.get_concept(connection, concept_id)
            if concept["course_id"] != course_id:
                raise DomainError("Lesson not found in this course.", 404)
            curriculum.require_unlocked(connection, concept)
        return FileResponse(STATIC / "index.html")

    @app.get("/api/providers/{provider}/settings")
    def provider_settings(provider: str):
        return public_preferences(database, credentials, provider)

    @app.put("/api/providers/{provider}/settings")
    def save_provider(provider: str, preferences: ProviderPreferences):
        headers = {
            "x-ai-provider": provider,
            "x-ai-model": preferences.model,
            "x-ai-base-url": preferences.base_url,
        }
        if preferences.api_key:
            headers["x-ai-key"] = preferences.api_key
        resolve_provider(database, credentials, headers)
        return public_preferences(database, credentials, provider)

    @app.delete("/api/providers/{provider}/key", status_code=204)
    def remove_provider_key(provider: str):
        preferences = public_preferences(database, credentials, provider)
        credentials.delete(provider, preferences["base_url"])

    @app.get("/api/health")
    def health():
        return {
            "status": "ok",
            "mode": "local-single-learner",
            "application": "coeus",
            "profile": profile_id(settings.data_dir),
        }

    @app.get("/api/config")
    def config():
        with database.connect() as connection:
            latest = connection.execute(
                "SELECT provider, model FROM provider_settings ORDER BY updated_at DESC LIMIT 1"
            ).fetchone()
        return {
            "provider": latest["provider"] if latest else os.getenv("COEUS_PROVIDER", "openai"),
            "model": latest["model"] if latest else os.getenv("COEUS_MODEL", ""),
            "model_suggestions": MODEL_SUGGESTIONS,
            "mastery_threshold": settings.mastery_threshold,
            "review_days": settings.review_days,
            "external_research": settings.external_research,
        }

    @app.get("/api/providers/models")
    async def provider_models(request: Request):
        config = resolve_provider(database, credentials, request.headers)
        provider = HTTPProvider(replace(config, model=config.model or "model-discovery"))
        return {"models": await provider.list_models()}

    @app.get("/api/memory")
    def memory():
        with database.connect() as connection:
            result = {
                "courses": connection.execute("SELECT COUNT(*) FROM courses").fetchone()[0],
                "lessons": connection.execute(
                    "SELECT COUNT(*) FROM concepts WHERE lesson IS NOT NULL"
                ).fetchone()[0],
                "concepts": connection.execute("SELECT COUNT(*) FROM concepts").fetchone()[0],
                "chapters": 0,
                "units": 0,
                "questions": 0,
            }
            for row in connection.execute("SELECT plan FROM courses"):
                chapters = json.loads(row["plan"])["chapters"]
                result["chapters"] += len(chapters)
                result["units"] += sum(len(chapter["units"]) for chapter in chapters)
            for row in connection.execute("SELECT lesson FROM concepts WHERE lesson IS NOT NULL"):
                result["questions"] += len(json.loads(row["lesson"])["questions"])
            result["generations"] = [
                dict(row)
                for row in connection.execute(
                    "SELECT status, COUNT(*) AS count FROM generations GROUP BY status"
                )
            ]
            return result

    @app.get("/api/courses/{course_id}/generations")
    def generations(course_id: str):
        learning.course_detail(database, course_id)
        with database.connect() as connection:
            rows = connection.execute(
                """SELECT id, stage, provider, model, status, created_at, updated_at, diagnostics
                FROM generations WHERE owner_id = ? OR owner_id IN (SELECT id FROM concepts WHERE course_id = ?)
                ORDER BY created_at DESC""",
                (course_id, course_id),
            ).fetchall()
            return [
                {
                    **dict(row),
                    "diagnostics": json.loads(row["diagnostics"]),
                    "attempts": [
                        {
                            "attempt": item["attempt"],
                            "status": item["status"],
                            "diagnostics": json.loads(item["diagnostics"]),
                        }
                        for item in connection.execute(
                            "SELECT attempt, status, diagnostics FROM generation_responses WHERE generation_id = ? ORDER BY id",
                            (row["id"],),
                        )
                    ],
                }
                for row in rows
            ]

    @app.get("/api/generations/{generation_id}")
    def generation(generation_id: str):
        # Metadata only: drafts can contain test answer keys and remain private in SQLite.
        with database.connect() as connection:
            row = connection.execute(
                "SELECT id, stage, provider, model, status, created_at, updated_at, diagnostics FROM generations WHERE id = ?",
                (generation_id,),
            ).fetchone()
            if not row:
                raise DomainError("Generation not found.", 404)
            attempts = connection.execute(
                "SELECT attempt, status, diagnostics FROM generation_responses WHERE generation_id = ? ORDER BY id",
                (generation_id,),
            ).fetchall()
            return {
                **dict(row),
                "diagnostics": json.loads(row["diagnostics"]),
                "attempts": [
                    {**dict(attempt), "diagnostics": json.loads(attempt["diagnostics"])}
                    for attempt in attempts
                ],
            }

    @app.get("/api/courses")
    def courses():
        with database.connect() as connection:
            return [
                dict(row)
                for row in connection.execute(
                    "SELECT id, title, goal, created_at FROM courses WHERE deleted_at IS NULL ORDER BY created_at DESC"
                )
            ]

    @app.post("/api/courses", status_code=201)
    async def upload_course(
        request: Request,
        file: UploadFile = File(...),
        goal: str = Form("Learn this material thoroughly"),
        retain_pdf: bool = Form(False),
        source_policy: str = Form("supplement"),
    ):
        if len(goal) > 2000 or not goal.strip():
            raise DomainError("Provide a learning goal of 1–2000 characters.")
        if not (file.filename or "").lower().endswith(".pdf"):
            raise DomainError("Only PDF uploads are supported.")
        try:
            data = await file.read(settings.max_upload_bytes + 1)
        finally:
            await file.close()
        if len(data) > settings.max_upload_bytes:
            raise DomainError("PDF size limit is 20 MB.", 413)
        filename = (file.filename or "source.pdf").replace("\\", "/").split("/")[-1][:200]
        course_id = await curriculum.create_course(
            database,
            settings,
            lambda: app.state.provider_factory(request),
            data,
            filename,
            goal.strip(),
            retain_pdf,
            source_policy,
        )
        return learning.course_detail(database, course_id)

    @app.get("/api/courses/{course_id}")
    def course(course_id: str):
        return learning.course_detail(database, course_id)

    @app.delete("/api/courses/{course_id}", status_code=204)
    def delete_course(course_id: str):
        archives.trash_course(database, course_id)

    @app.get("/api/courses/{course_id}/next")
    def next_activity(course_id: str):
        return learning.next_activity(database, course_id)

    @app.get("/api/courses/{course_id}/history")
    def history(course_id: str):
        learning.course_detail(database, course_id)
        with database.connect() as connection:
            require_study_access(connection)
            return [
                {
                    "id": row["id"],
                    "scope": row["scope"],
                    "purpose": row["purpose"],
                    "result": json.loads(row["result"]),
                }
                for row in connection.execute(
                    "SELECT * FROM attempts WHERE course_id = ? AND submitted_at IS NOT NULL ORDER BY submitted_at DESC",
                    (course_id,),
                )
            ]

    @app.post("/api/concepts/{concept_id}/lesson")
    async def lesson(concept_id: str, request: Request):
        return await curriculum.open_lesson(
            database,
            settings,
            lambda: app.state.provider_factory(request),
            app.state.research,
            concept_id,
        )

    @app.get("/api/concepts/{concept_id}/messages")
    def messages(concept_id: str):
        return tutor.conversation(database, concept_id)["messages"]

    @app.get("/api/concepts/{concept_id}/conversation")
    def conversation(concept_id: str):
        return tutor.conversation(database, concept_id)

    @app.post("/api/concepts/{concept_id}/messages")
    async def send_message(concept_id: str, message: TutorMessage, request: Request):
        if not message.text.strip():
            raise DomainError("Enter a message for the tutor.")
        return await tutor.reply(
            database,
            lambda: app.state.provider_factory(request),
            concept_id,
            message.text,
            message.client_id,
            message.mode,
        )

    @app.post("/api/courses/{course_id}/exams", status_code=201)
    def exam(course_id: str, payload: ExamRequest):
        return learning.start_exam(database, settings, course_id, payload)

    @app.post("/api/exams/{attempt_id}/submit")
    def submit(attempt_id: str, payload: ExamSubmission):
        return learning.submit_exam(database, settings, attempt_id, payload)

    @app.get("/api/active-exam")
    def active_exam():
        return learning.active_exam(database)

    @app.post("/api/exams/{attempt_id}/leave", status_code=204)
    def leave_exam(attempt_id: str):
        learning.leave_exam(database, attempt_id)

    @app.get("/api/sources/{source_id}")
    def source(source_id: str):
        with database.connect() as connection:
            require_study_access(connection)
            row = connection.execute(
                "SELECT sources.* FROM sources JOIN courses ON courses.id=sources.course_id WHERE sources.id=? AND courses.deleted_at IS NULL",
                (source_id,),
            ).fetchone()
            if not row:
                raise DomainError("Source not found.", 404)
            return {**dict(row), "pages": json.loads(row["pages"])}

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app


app = create_app()
