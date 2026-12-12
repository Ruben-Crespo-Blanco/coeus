"""Explicit model roles, accounted route checks and safe context inspection."""

from fastapi import APIRouter, Request

from backend.api.http import provider_selection
from backend.errors import ContentValidationError, DomainError
from backend.generation import context, routing, usage
from backend.policy import require_study_access

router = APIRouter()


def base_selection(request):
    value = provider_selection(request)
    return {key: getattr(value, key) for key in ("provider", "model", "base_url")}


@router.get("/api/model-roles")
def read(request: Request):
    return routing.read(request.app.state.database, base_selection(request))


@router.put("/api/model-roles/{role}")
def save(request: Request, role: str, value: routing.RoleChoice):
    return routing.save(request.app.state.database, request.app.state.credentials, role, value)


@router.post("/api/model-roles/{role}/check")
async def check(request: Request, role: str):
    if role not in routing.ROLES:
        raise DomainError("Unknown model role.", 404)
    database = request.app.state.database
    with database.connect() as connection:
        require_study_access(connection)
    stage = {
        "planning": "CoursePlan",
        "tutoring": "TutorTurn",
        "authoring": "QuestionBank",
        "checking": "AssessmentAudit",
        "visuals": "VisualPlan",
    }[role]
    provider, route = request.app.state.routed_provider(
        routing.snapshot(database, base_selection(request))
    ).for_stage(stage)
    token = usage.current_meter.set(
        usage.UsageMeter(database, None, "RoleConnectionCheck", route=route)
    )
    reserve = usage.output_budget.set(128)

    def validate(value):
        if value["text"] != "ready":
            raise ContentValidationError(
                [{"type": "role_probe", "message": "Return the exact string ready."}]
            )

    try:
        await provider.generate(
            'Check JSON capability. Return exactly {"text":"ready"}.',
            "Do not access documents or generate teaching.",
            usage.ConnectionProbe,
            validator=validate,
        )
    finally:
        usage.current_meter.reset(token)
        usage.output_budget.reset(reserve)
    return {
        "ok": True,
        "role": role,
        "notice": "One small billable JSON check completed. This does not establish teaching quality or document context capacity.",
    }


@router.get("/api/jobs/{identifier}/context")
def job_context(request: Request, identifier: str):
    request.app.state.jobs.get(identifier)
    return context.for_job(request.app.state.database, identifier)


@router.get("/api/concepts/{concept_id}/request-context")
def teacher_context(request: Request, concept_id: str):
    return context.for_concept(request.app.state.database, concept_id)


@router.get("/api/usage/all-roles")
def aggregate(request: Request):
    return usage.aggregate_summary(request.app.state.database)


@router.put("/api/usage/all-roles")
def save_aggregate(request: Request, value: usage.AggregateAllowance):
    return usage.save_aggregate(request.app.state.database, value)


@router.post("/api/usage/all-roles/reset")
def reset_aggregate(request: Request, value: usage.AggregateAllowance):
    return usage.save_aggregate(request.app.state.database, value, reset=True)
