"""Large inputs remain one ordered course with bounded, recoverable model work."""

import asyncio
import json

import pytest

import backend.learning.courses as learning_courses
from backend.errors import ContentValidationError, DomainError
from backend.generation.engine import GenerationEngine
from backend.learning.courses import (
    BATCH_CHARACTERS,
    PlanningOrder,
    batches,
    create_course,
    plan_course,
)
from backend.materials import concept_sources, extract_pdf
from backend.schemas import CoursePlan
from tests.conftest import TEXT, make_pdf


class Planner:
    def __init__(self):
        self.calls = []
        self.fail_order = False
        self.drop_group = False

    async def generate(self, system, prompt, output, *, validator=None, on_attempt=None):
        data = json.loads(prompt)
        self.calls.append((output, data))
        if output is PlanningOrder:
            if self.fail_order:
                raise DomainError("Interrupted ordering", 502)
            ids = [g["id"] for g in reversed(data["groups"])]
            if self.drop_group:
                ids = ids[:1]
            value = {
                "title": "One integrated course",
                "summary": "A unified progression",
                "order": ids,
            }
        else:
            pages = sorted({p["page"] for p in data["pages"]})
            assert sum(len(p["text"]) for p in data["pages"]) <= BATCH_CHARACTERS
            value = {
                "title": f"Material {data['batch']}",
                "summary": "Learn this material",
                "chapters": [
                    {
                        "title": f"Chapter {data['batch']}",
                        "units": [
                            {
                                "title": "Related concepts",
                                "concepts": [
                                    {
                                        "title": "Explain",
                                        "objective": "Explain the source",
                                        "source_pages": pages,
                                    },
                                    {
                                        "title": "Apply",
                                        "objective": "Apply the source",
                                        "source_pages": pages,
                                    },
                                ],
                            }
                        ],
                    }
                ],
            }
        if validator:
            validator(value)
        return output.model_validate(value)


def test_dense_pages_are_partitioned_losslessly_without_empty_pages():
    text = "dense " * 20_001
    result = batches({"1": "", "2": text})
    assert len(result) > 1
    assert "".join(p["text"] for group in result for p in group) == text
    assert all(sum(len(p["text"]) for p in group) <= BATCH_CHARACTERS for group in result)
    assert all(text[p["start"] : p["end"]] == p["text"] for group in result for p in group)


def test_hierarchical_ordering_preserves_all_leaves_beyond_old_course_caps():
    # More than 64 leaves forces three bounded summary levels, not one huge prompt.
    pages = {str(i + 1): TEXT for i in range(12 * 65)}
    planner = Planner()
    plan, spans = asyncio.run(plan_course(planner, pages, "Learn the complete source"))
    assert len(plan.chapters) == 65
    assert len(spans) == 130
    assert {p["page"] for refs in spans for p in refs} == set(range(1, len(pages) + 1))
    assert plan.title == "One integrated course"
    assert all(
        len(data["groups"]) <= 8 for output, data in planner.calls if output is PlanningOrder
    )
    # The validated order is actually applied, while keeping each local sequence intact.
    assert plan.chapters[0].title != "Chapter 1"


def test_failed_order_reuses_saved_leaf_plans_and_rejects_omitted_groups(harness):
    _, app, _ = harness
    planner = Planner()
    provider = GenerationEngine(app.state.database, planner, "large-retry")
    pages = {"1": TEXT * 400, "2": TEXT * 400}
    planner.fail_order = True
    with pytest.raises(DomainError, match="Interrupted ordering"):
        asyncio.run(plan_course(provider, pages, "Complete course"))
    leaf_calls = sum(output is CoursePlan for output, _ in planner.calls)
    planner.fail_order = False
    asyncio.run(plan_course(provider, pages, "Complete course"))
    assert sum(output is CoursePlan for output, _ in planner.calls) == leaf_calls
    planner.drop_group = True
    with pytest.raises(ContentValidationError, match="Order every"):
        asyncio.run(plan_course(planner, pages, "Other ordering"))


def test_large_import_persists_one_course_and_bounded_source_spans(harness):
    client, app, _ = harness
    raw = make_pdf(TEXT * 2000)
    preview = client.post("/api/imports/preview", files={"files": ("dense.pdf", raw)}).json()
    assert preview["valid"] and preview["characters"] > 120_000
    planner = Planner()
    identifier = asyncio.run(
        create_course(
            app.state.database,
            app.state.settings,
            lambda: planner,
            raw,
            "dense.pdf",
            "Complete dense course",
            True,
        )
    )
    with app.state.database.connect() as connection:
        assert connection.execute("SELECT COUNT(*) FROM courses").fetchone()[0] == 1
        rows = connection.execute(
            "SELECT * FROM concepts WHERE course_id=? ORDER BY position", (identifier,)
        ).fetchall()
        assert len(rows) > 2
        extracted = extract_pdf(raw, app.state.settings)["1"]
        for row in rows:
            refs = json.loads(row["source_pages"])
            source = concept_sources(connection, row)[0]
            text = json.loads(source["pages"])["1"]
            assert len(text) <= BATCH_CHARACTERS
            assert text == extracted[refs[0]["start"] : refs[0]["end"]]
        assert [row["position"] for row in rows] == list(range(len(rows)))
    calls = len(planner.calls)
    repeated = asyncio.run(
        create_course(
            app.state.database,
            app.state.settings,
            lambda: planner,
            raw,
            "renamed.pdf",
            "Complete dense course",
            True,
        )
    )
    assert repeated == identifier and len(planner.calls) == calls


def test_large_multi_document_reordering_keeps_original_pages_and_spans(harness):

    _, app, _ = harness
    files = [
        ("one.pdf", make_pdf(TEXT * 400)),
        ("two.pdf", make_pdf((TEXT + " More material.") * 400)),
    ]
    prepared = learning_courses.preview_import(app.state.database, app.state.settings, files)
    with app.state.database.connect() as connection:
        stored = json.loads(
            connection.execute(
                "SELECT data FROM imports WHERE id=?", (prepared["import_id"],)
            ).fetchone()[0]
        )
    identifier = asyncio.run(
        learning_courses.create_from_import(
            app.state.database, app.state.settings, lambda: Planner(), stored, "One complete course"
        )
    )
    with app.state.database.connect() as connection:
        plan = json.loads(
            connection.execute("SELECT plan FROM courses WHERE id=?", (identifier,)).fetchone()[0]
        )
        assert plan["planning"]["mode"] == "batched"
        rows = connection.execute(
            "SELECT * FROM concepts WHERE course_id=? ORDER BY position", (identifier,)
        ).fetchall()
        assigned_sources = set()
        for row in rows:
            refs = json.loads(row["source_pages"])
            assert all(ref["page"] == 1 for ref in refs)
            assigned_sources.update(ref["source_id"] for ref in refs)
            source = concept_sources(connection, row)[0]
            original = json.loads(
                connection.execute(
                    "SELECT pages FROM sources WHERE id=?", (source["id"],)
                ).fetchone()[0]
            )["1"]
            assert json.loads(source["pages"])["1"] == original[refs[0]["start"] : refs[0]["end"]]
        assert assigned_sources == set(plan["source_ids"])
