"""Disposable, offline app fixture for learner-perspective browser regressions.

Run with COEUS_BROWSER_FIXTURE_DIR pointing to a NEW directory named .browser-*.
Never run this module against a learning profile. No external provider is permitted.
"""

import io
import json
import os
from pathlib import Path

from fastapi.testclient import TestClient
from pypdf import PdfReader, PdfWriter

from backend.app import create_app
from backend.config import Settings
from backend.errors import DomainError
from backend.generation.providers import CredentialStore, HTTPProvider, ProviderConfig
from backend.generation.usage import current_meter
from tests.conftest import NoResearch, concept_ids, make_pdf
from tests.test_credentials_and_tutor import TestKeyring
from tests.workbench_provider import WorkbenchProvider


def create_fixture_app(profile):
    profile = Path(profile).resolve()
    if not profile.name.startswith(".browser-"):
        raise RuntimeError("Browser fixtures require a dedicated .browser-* directory.")
    marker = profile / ".coeus-browser-fixture"
    if (profile / "coeus.sqlite3").exists() and not marker.exists():
        raise RuntimeError("Refusing a non-fixture learning profile.")
    profile.mkdir(parents=True, exist_ok=True)
    marker.write_text("Synthetic browser fixture only", encoding="utf-8")
    for key in ("OPENAI_API_KEY", "DEEPSEEK_API_KEY", "ANTHROPIC_API_KEY", "COEUS_API_KEY"):
        os.environ[key] = ""
    os.environ.update(
        COEUS_PROVIDER="compatible",
        COEUS_MODEL="fixture-model",
        COEUS_BASE_URL="http://127.0.0.1:1/v1",
    )

    async def refuse_live_call(*args, **kwargs):
        raise AssertionError("Live provider access is forbidden in browser fixtures")

    # Guard the real transport even if a future route bypasses the injected factory.
    HTTPProvider.generate = refuse_live_call
    HTTPProvider.list_models = refuse_live_call
    provider = WorkbenchProvider()

    class FixtureConnection:
        def __init__(self, headers):
            selected = headers.get("x-ai-provider") or "compatible"
            self.config = ProviderConfig(
                selected,
                headers.get("x-ai-model") or "fixture-model",
                api_key="fixture-only-key",
                base_url=(headers.get("x-ai-base-url") or "http://127.0.0.1:1/v1")
                if selected == "compatible"
                else "",
            )

        async def generate(self, *args, **kwargs):
            if self.config.model == "fixture-blocked":
                raise DomainError("Synthetic route is unavailable.", 409, recovery="credentials")
            meter = current_meter.get()
            ticket = meter.begin(self.config) if meter else None
            try:
                return await provider.generate(*args, **kwargs)
            finally:
                if ticket:
                    meter.finish(ticket, {"input_tokens": 8, "output_tokens": 5})

    settings = Settings(
        data_dir=profile, external_research=False, automatic_generation_recovery=False
    )
    app = create_app(
        settings,
        FixtureConnection,
        NoResearch(),
        CredentialStore(profile, TestKeyring()),
        tutor_research=NoResearch(),
    )
    app.state.fixture_provider = provider
    if not (profile / "seeded.json").exists():
        writer = PdfWriter()
        for text in (
            "Forces change the motion of objects. Acceleration is proportional to the net force.",
            "A second source page for reference navigation.",
        ):
            writer.add_page(PdfReader(io.BytesIO(make_pdf(text))).pages[0])
        pdf = io.BytesIO()
        writer.write(pdf)
        with TestClient(app, base_url="http://localhost") as client:
            response = client.post(
                "/api/courses",
                files={"file": ("mechanics.pdf", pdf.getvalue(), "application/pdf")},
                data={"goal": "Learn mechanics", "retain_pdf": "true"},
            )
            response.raise_for_status()
            course = response.json()
            concept = concept_ids(course)[0]
            client.post(f"/api/concepts/{concept}/lesson").raise_for_status()
            other_response = client.post(
                "/api/courses",
                files={"file": ("dynamics.pdf", pdf.getvalue(), "application/pdf")},
                data={"goal": "Compare dynamics with mechanics", "retain_pdf": "true"},
            )
            other_response.raise_for_status()
            other = other_response.json()
            other_concept = concept_ids(other)[0]
            client.post(f"/api/concepts/{other_concept}/lesson").raise_for_status()
            with app.state.database.connect() as connection:
                plan = other["plan"]
                plan["title"] = "Dynamics"
                connection.execute(
                    "UPDATE courses SET title=?,plan=? WHERE id=?",
                    ("Dynamics", json.dumps(plan), other["id"]),
                )
            client.put(
                f"/api/courses/{course['id']}/notebook",
                json={
                    "body": "# Course notes\nForces change motion.\n## Questions\nWhy does mass matter?",
                    "revision": 0,
                },
            ).raise_for_status()
            with app.state.database.connect() as connection:
                for index in range(90):
                    message = {
                        "text": f"Teacher response {index}: consider how net force changes velocity. "
                        * 4,
                        "citations": [],
                        "issues": [],
                    }
                    connection.execute(
                        "INSERT INTO messages (concept_id,role,body,created_at,status) VALUES (?,'assistant',?,datetime('now'),'answered')",
                        (concept, json.dumps(message)),
                    )
            (profile / "seeded.json").write_text(
                json.dumps(
                    {
                        "course_id": course["id"],
                        "concept_id": concept,
                        "comparison_course_id": other["id"],
                        "comparison_concept_id": other_concept,
                    }
                ),
                encoding="utf-8",
            )
    return app


def fixture_from_environment():
    directory = os.getenv("COEUS_BROWSER_FIXTURE_DIR")
    if not directory:
        raise RuntimeError("Set COEUS_BROWSER_FIXTURE_DIR to a disposable .browser-* directory.")
    return create_fixture_app(directory)
