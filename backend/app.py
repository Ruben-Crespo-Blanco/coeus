"""Coeus application assembly. Run with uvicorn backend.app:app."""

from contextlib import asynccontextmanager, nullcontext
from functools import partial

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

import backend.assessment.evaluation as assessment_evaluation
import backend.assessment.preparation as assessment_preparation
import backend.assessment.questions as assessment_questions
import backend.assessment.reviews as assessment_reviews
import backend.learning.connections as learning_connections
import backend.learning.courses as learning_courses
import backend.learning.diagnostics as learning_diagnostics
import backend.learning.lessons as learning_lessons
import backend.learning.tutor as learning_tutor
import backend.learning.visuals as learning_visuals
from backend.api import assessments, connections, courses, library, study
from backend.api import settings as settings_api
from backend.api.http import STATIC, register_http
from backend.config import Settings
from backend.database import Database
from backend.generation.engine import recover_interrupted_generations
from backend.generation.jobs import JobHandler, JobScheduler
from backend.generation.providers import CredentialStore, HTTPProvider, resolve_provider
from backend.generation.usage import recover_unknown_usage
from backend.materials import ExternalResearch, WikipediaResearch
from backend.policy import authorize_job as authorize_study_job
from backend.runtime import configure_logging, event, exclusive_profile


def create_app(
    settings=None,
    provider_factory=None,
    research=None,
    credential_store=None,
    *,
    exclusive=True,
    tutor_research=None,
):
    settings = settings or Settings()
    database = Database(settings.data_dir / "coeus.sqlite3")
    credentials = credential_store or CredentialStore(settings.data_dir)

    @asynccontextmanager
    async def lifespan(app):
        with exclusive_profile(settings.data_dir) if exclusive else nullcontext():
            configure_logging(settings.data_dir, settings.log_level)
            database.initialize()
            with database.connect() as connection:
                assessment_preparation.recover_abandoned_test(connection, settings)
                learning_tutor.recover_pending_turns(connection)
                recover_interrupted_generations(connection)
                recover_unknown_usage(connection)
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
    app.state.tutor_research = tutor_research or research or ExternalResearch()
    app.state.provider_factory = provider_factory or (
        lambda headers: HTTPProvider(resolve_provider(database, credentials, headers))
    )

    def job_provider(config):
        headers = {
            "x-ai-provider": config.get("provider", ""),
            "x-ai-model": config.get("model", ""),
            "x-ai-base-url": config.get("base_url", ""),
        }
        return app.state.provider_factory(headers)

    handlers = {
        "connections": JobHandler(
            partial(learning_connections.run_job, database=database), needs_input=True
        ),
        "diagnostic": JobHandler(
            partial(learning_diagnostics.run_job, database=database), needs_input=True
        ),
        "course": JobHandler(
            partial(learning_courses.run_course_job, database=database, settings=settings),
            needs_input=True,
            protect_result=False,
            validate_reuse=learning_courses.validate_reused_job,
        ),
        "lesson": JobHandler(
            partial(
                learning_lessons.run_lesson_job,
                database=database,
                research=app.state.research,
                settings=settings,
            ),
            repeat_completed=True,
            protect_result=False,
        ),
        "lesson_prefetch": JobHandler(
            partial(
                learning_lessons.run_lesson_job,
                database=database,
                research=app.state.research,
                settings=settings,
            )
        ),
        "tutor": JobHandler(
            partial(
                learning_tutor.run_tutor_job,
                database=database,
                settings=settings,
                research_factory=lambda: app.state.tutor_research,
            ),
            needs_input=True,
            preview=True,
            on_cancel=learning_tutor.cancel_tutor_job,
        ),
        "exam": JobHandler(partial(assessment_preparation.run_exam_job, database=database)),
        "quality": JobHandler(partial(assessment_questions.run_quality_job, database=database)),
        "visuals": JobHandler(partial(learning_visuals.run_visuals_job, database=database)),
        "evaluation": JobHandler(
            partial(assessment_evaluation.run_evaluation_job, database=database)
        ),
        "review": JobHandler(partial(assessment_reviews.run_review_job, database=database)),
    }

    def authorize_job(connection, kind, owner, payload):
        if kind == "connections":
            learning_connections.job_scope(connection, owner, payload)
        authorize_study_job(connection, kind, owner, payload)
        assessment_preparation.authorize_job(connection, kind, owner, payload)

    manager = JobScheduler(
        database,
        settings,
        job_provider,
        handlers=handlers,
        authorize=authorize_job,
        find_pending=assessment_preparation.find_pending_job,
        describe=assessment_preparation.describe_job,
    )
    manager.on_success["lesson_prefetch"] = partial(
        assessment_preparation.continue_preload, manager
    )
    app.state.jobs = manager
    for api in (courses, study, assessments, settings_api, library, connections):
        app.include_router(api.router)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "[::1]"])
    register_http(app)
    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app


app = create_app()
