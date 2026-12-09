"""Adaptive teaching support, review, evidence, and transparent usage endpoints."""

import base64
from dataclasses import replace

from fastapi import APIRouter, File, Query, Request, UploadFile
from fastapi.responses import Response

from backend.src import evidence, learning_support, usage
from backend.src.credentials import saved_preferences
from backend.src.errors import ContentValidationError, DomainError
from backend.src.pedagogy import require_study_access
from backend.src.providers import ProviderConfig


def router(database, settings, provider_factory):
    api = APIRouter(prefix="/api")

    def selected(request):
        config = ProviderConfig.from_headers(request.headers)
        saved = saved_preferences(database, config.provider)
        return replace(
            config,
            model=request.headers.get("x-ai-model") or saved.get("model") or config.model,
            base_url=(
                request.headers.get("x-ai-base-url") or saved.get("base_url") or config.base_url
            )
            if config.provider == "compatible"
            else "",
            api_key="",
        )

    @api.get("/concepts/{concept_id}/gaps")
    def gaps(concept_id: str):
        return learning_support.list_gaps(database, concept_id)

    @api.put("/gaps/{gap_id}")
    def annotate(gap_id: str, value: learning_support.GapAnnotation):
        return learning_support.annotate(database, gap_id, value)

    @api.get("/courses/{course_id}/review-queue")
    def reviews(course_id: str, limit: int = Query(3, ge=1, le=10)):
        return learning_support.review_queue(database, settings, course_id, limit)

    @api.put("/concepts/{concept_id}/review-deferral")
    def defer(concept_id: str, value: learning_support.ReviewDeferral):
        return learning_support.defer_review(database, concept_id, value)

    @api.put("/courses/{course_id}/review-deferrals")
    def defer_remaining(course_id: str, value: learning_support.ReviewDeferral):
        queue = learning_support.review_queue(database, settings, course_id, 10)
        if value.deferred:
            # Use the same due/error eligibility as the queue, not graded state.
            with database.connect() as connection:
                require_study_access(connection)
                connection.execute(
                    "INSERT INTO review_deferrals SELECT id, 1, ? FROM concepts WHERE course_id=? AND (json_array_length(failed_questions)>0 OR (mastered=1 AND next_review_at<=?)) ON CONFLICT(concept_id) DO UPDATE SET deferred=1, updated_at=excluded.updated_at",
                    (learning_support.now(), course_id, learning_support.now()),
                )
        else:
            with database.connect() as connection:
                require_study_access(connection)
                connection.execute(
                    "UPDATE review_deferrals SET deferred=0, updated_at=? WHERE concept_id IN (SELECT id FROM concepts WHERE course_id=?)",
                    (learning_support.now(), course_id),
                )
        return {"progress_unchanged": True, "deferred": value.deferred, "topics": queue["total"]}

    @api.get("/usage")
    def usage_summary(request: Request, course_id: str | None = None):
        return usage.summary(database, selected(request), course_id)

    @api.put("/usage/settings")
    def usage_settings(value: usage.UsageSettings, request: Request):
        return usage.save_settings(database, selected(request), value)

    @api.post("/usage/reset-period")
    def reset_period(value: usage.UsageSettings, request: Request):
        return usage.save_settings(database, selected(request), value, reset=True)

    @api.post("/provider-check")
    async def probe(request: Request):
        with database.connect() as connection:
            require_study_access(connection)
        provider = provider_factory(request)
        token = usage.current_meter.set(usage.UsageMeter(database, None, "ConnectionCheck"))
        budget_token = usage.output_budget.set(128)

        def validate(value):
            if value["text"] != "ready":
                raise ContentValidationError(
                    [
                        {
                            "type": "capability",
                            "message": "Return the exact string ready in the text field.",
                        }
                    ]
                )

        try:
            await provider.generate(
                'Check JSON output capability. Return exactly {"text":"ready"} and nothing else.',
                "Do not access documents or generate a lesson.",
                usage.ConnectionProbe,
                validator=validate,
            )
        except DomainError as error:
            raise DomainError(
                f"Connection/JSON capability check failed: {error}", error.status
            ) from None
        finally:
            usage.current_meter.reset(token)
            usage.output_budget.reset(budget_token)
        return {
            "ok": True,
            "capabilities": [
                "credentials accepted",
                "selected endpoint/model",
                "validated JSON output",
            ],
            "notice": "This small API request may be billed. It does not establish lesson quality or guarantee document context capacity.",
        }

    @api.get("/sources/{source_id}/evidence")
    def source_context(
        source_id: str, page: int = Query(1, ge=1), quote: str = Query("", max_length=500)
    ):
        return evidence.context(database, source_id, page, quote)

    @api.get("/sources/{source_id}/pdf")
    def pdf(source_id: str):
        with database.connect() as connection:
            evidence.source(connection, source_id)
            asset = connection.execute(
                "SELECT pdf FROM source_assets WHERE source_id=?", (source_id,)
            ).fetchone()
            if not asset:
                raise DomainError(
                    "The original PDF was not retained. Attach the matching source to enable page viewing.",
                    404,
                )
        return Response(
            base64.b64decode(asset[0]),
            media_type="application/pdf",
            headers={
                "Content-Disposition": 'inline; filename="source.pdf"',
                "Content-Security-Policy": "sandbox",
                "Cache-Control": "no-store",
            },
        )

    @api.get("/sources/{source_id}/pages/{page}/image")
    def page_image(source_id: str, page: int):
        if page < 1:
            raise DomainError("Choose a positive page number.")
        return Response(
            evidence.page_image(database, source_id, page),
            media_type="image/png",
            headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
        )

    @api.put("/sources/{source_id}/pdf")
    async def attach(source_id: str, file: UploadFile = File(...)):
        data = await file.read(settings.max_upload_bytes + 1)
        await file.close()
        if len(data) > settings.max_upload_bytes:
            raise DomainError("PDF size limit is 20 MB.", 413)
        return evidence.attach_pdf(database, settings, source_id, data)

    return api
