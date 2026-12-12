"""Cited visual aids and their independent checks."""

import ast
import json
import math
from typing import Literal
from uuid import uuid4

from pydantic import Field, model_validator

from backend.database import encode
from backend.errors import ContentValidationError, DomainError
from backend.generation.engine import GenerationEngine
from backend.materials import (
    CITATION_RULES,
    cited_source_ids,
    concept_sources,
    source_context,
    validate_citations,
)
from backend.policy import get_concept, require_study_access, require_unlocked
from backend.runtime import utc_now
from backend.schemas import CitedText, StrictModel


class Node(StrictModel):
    id: str = Field(min_length=1, max_length=40)
    label: str = Field(min_length=1, max_length=150)


class Edge(StrictModel):
    source: str
    target: str
    label: str = Field(default="", max_length=150)


class Point(StrictModel):
    x: float = Field(allow_inf_nan=False, ge=-1e12, le=1e12)
    y: float = Field(allow_inf_nan=False, ge=-1e12, le=1e12)
    label: str = Field(default="", max_length=100)


class Visual(StrictModel):
    kind: Literal["diagram", "chart", "simulation", "source_page"]
    section_index: int = Field(default=0, ge=0)
    title: str = Field(min_length=1, max_length=200)
    caption: CitedText
    alternative: str = Field(min_length=1, max_length=2000)
    purpose: str = Field(default="", max_length=800)
    reading_guide: str = Field(default="", max_length=1500)
    nodes: list[Node] = Field(default_factory=list, max_length=12)
    edges: list[Edge] = Field(default_factory=list, max_length=24)
    points: list[Point] = Field(default_factory=list, max_length=40)
    expression: str = Field(default="", max_length=160)
    minimum: float = Field(default=0, ge=-1e6, le=1e6, allow_inf_nan=False)
    maximum: float = Field(default=10, ge=-1e6, le=1e6, allow_inf_nan=False)
    x_label: str = Field(default="x", max_length=100)
    y_label: str = Field(default="y", max_length=100)

    @model_validator(mode="after")
    def bounded(self):
        if self.kind == "diagram":
            ids = {n.id for n in self.nodes}
            if (
                len(ids) != len(self.nodes)
                or not 2 <= len(ids) <= 12
                or any(e.source not in ids or e.target not in ids for e in self.edges)
            ):
                raise ValueError("Diagrams need distinct node IDs and valid edge references.")
        if self.kind == "chart" and len(self.points) < 2:
            raise ValueError("Charts need at least two source-supported data points.")
        if self.kind == "simulation":
            if self.minimum >= self.maximum:
                raise ValueError("Simulation domain must increase.")
            formula(self.expression)
            interval(self.expression, self.minimum, self.maximum)
            for i in range(21):
                calculate(self.expression, self.minimum + (self.maximum - self.minimum) * i / 20)
        return self


class VisualPlan(StrictModel):
    visuals: list[Visual] = Field(min_length=1, max_length=3)


class VisualAudit(StrictModel):
    supported: bool
    numerically_correct: bool
    appropriate_level: bool
    rationale: CitedText


def formula(expression):
    try:
        tree = ast.parse(expression, mode="eval")
    except SyntaxError:
        raise ValueError("Use a bounded arithmetic expression in x.") from None
    if len(list(ast.walk(tree))) > 60:
        raise ValueError("Formula is too complex.")
    allowed = (
        ast.Expression,
        ast.BinOp,
        ast.UnaryOp,
        ast.Add,
        ast.Sub,
        ast.Mult,
        ast.Div,
        ast.Pow,
        ast.UAdd,
        ast.USub,
        ast.Constant,
        ast.Name,
        ast.Load,
    )
    for node in ast.walk(tree):
        if not isinstance(node, allowed):
            raise ValueError(
                "Only arithmetic in x is allowed; no calls, attributes, or executable code."
            )
        if isinstance(node, ast.Name) and node.id != "x":
            raise ValueError("Only x is a variable.")
        if isinstance(node, ast.Constant) and (
            type(node.value) not in {int, float}
            or not math.isfinite(node.value)
            or abs(node.value) > 1e12
        ):
            raise ValueError("Use bounded finite numbers.")
    return tree.body


def calculate(expression, x):
    def visit(n):
        if isinstance(n, ast.Constant):
            return n.value
        if isinstance(n, ast.Name):
            return x
        if isinstance(n, ast.UnaryOp):
            return -visit(n.operand) if isinstance(n.op, ast.USub) else visit(n.operand)
        a, b = visit(n.left), visit(n.right)
        if isinstance(n.op, ast.Add):
            return a + b
        if isinstance(n.op, ast.Sub):
            return a - b
        if isinstance(n.op, ast.Mult):
            return a * b
        if isinstance(n.op, ast.Div):
            return a / b
        if abs(b) > 8 or abs(a) > 1e12:
            raise ValueError("Exponent or base out of range.")
        return a**b

    try:
        value = visit(formula(expression))
        if isinstance(value, complex) or not math.isfinite(value) or abs(value) > 1e12:
            raise ValueError()
        return float(value)
    except (ArithmeticError, ValueError, TypeError):
        raise ValueError("The formula must be finite throughout the displayed domain.") from None


def interval(expression, minimum, maximum):
    """Conservative interval bounds reject hidden poles between displayed samples."""

    def visit(n):
        if isinstance(n, ast.Constant):
            return (n.value, n.value)
        if isinstance(n, ast.Name):
            return (minimum, maximum)
        if isinstance(n, ast.UnaryOp):
            lo, hi = visit(n.operand)
            return (-hi, -lo) if isinstance(n.op, ast.USub) else (lo, hi)
        a, b = visit(n.left), visit(n.right)
        if isinstance(n.op, ast.Add):
            return (a[0] + b[0], a[1] + b[1])
        if isinstance(n.op, ast.Sub):
            return (a[0] - b[1], a[1] - b[0])
        if isinstance(n.op, ast.Div) and b[0] <= 0 <= b[1]:
            raise ValueError("The displayed domain may contain division by zero.")
        if isinstance(n.op, ast.Pow):
            if b[0] != b[1] or int(b[0]) != b[0] or abs(b[0]) > 8:
                raise ValueError("Use a constant integer exponent between -8 and 8.")
            if b[0] < 0 and a[0] <= 0 <= a[1]:
                raise ValueError("A negative exponent may divide by zero in this domain.")
            values = [a[0] ** int(b[0]), a[1] ** int(b[0])]
            if a[0] <= 0 <= a[1] and b[0] > 0:
                values.append(0)
        else:
            values = [x * y if isinstance(n.op, ast.Mult) else x / y for x in a for y in b]
        if any(not math.isfinite(v) or abs(v) > 1e12 for v in values):
            raise ValueError("The formula exceeds the numerical display range.")
        return min(values), max(values)

    return visit(formula(expression))


def formula_data(expression):
    def visit(n):
        if isinstance(n, ast.Constant):
            return {"number": n.value}
        if isinstance(n, ast.Name):
            return {"variable": "x"}
        if isinstance(n, ast.UnaryOp):
            return {"op": "neg" if isinstance(n.op, ast.USub) else "pos", "value": visit(n.operand)}
        return {
            "op": {ast.Add: "add", ast.Sub: "sub", ast.Mult: "mul", ast.Div: "div", ast.Pow: "pow"}[
                type(n.op)
            ],
            "left": visit(n.left),
            "right": visit(n.right),
        }

    return visit(formula(expression))


def list_visuals(database, concept_id):
    with database.connect() as c:
        require_study_access(c)
        require_unlocked(c, get_concept(c, concept_id))
        rows = c.execute(
            "SELECT * FROM visuals WHERE concept_id=? ORDER BY created_at", (concept_id,)
        ).fetchall()
        return [
            {
                "id": r["id"],
                "spec": json.loads(r["data"]),
                "formula": formula_data(json.loads(r["data"])["expression"])
                if json.loads(r["data"])["kind"] == "simulation"
                else None,
                "audit": json.loads(r["audit"]),
            }
            for r in rows
        ]


async def generate(database, factory, concept_id, replace=False):
    with database.connect() as c:
        require_study_access(c)
        concept = get_concept(c, concept_id)
        require_unlocked(c, concept)
        previous = [
            dict(r)
            for r in c.execute("SELECT id,data FROM visuals WHERE concept_id=?", (concept_id,))
        ]
        if previous and not replace:
            return {"concept_id": concept_id}
        if not concept["lesson"]:
            raise DomainError("Open this lesson first.", 409)
        lesson = json.loads(concept["lesson"])
        sources = concept_sources(c, concept, cited_source_ids(lesson))
        retained = {r[0] for r in c.execute("SELECT source_id FROM source_assets")}
    provider = GenerationEngine(database, factory(), concept_id)

    def validate(value):
        validate_citations(value, sources)
        for spec in value["visuals"]:
            if not spec.get("purpose", "").strip() or not spec.get("reading_guide", "").strip():
                raise ContentValidationError(
                    [
                        {
                            "type": "visual_guidance",
                            "message": "Explain what the visual teaches and how to read or use it.",
                        }
                    ]
                )
            if spec["kind"] == "diagram" and any(not e["label"].strip() for e in spec["edges"]):
                raise ContentValidationError(
                    [
                        {
                            "type": "visual_relationship",
                            "message": "Name every diagram relationship, rather than drawing unexplained connections.",
                        }
                    ]
                )
            if spec["section_index"] >= len(lesson["sections"]):
                raise ContentValidationError(
                    [
                        {
                            "type": "visual_placement",
                            "message": "Choose an existing zero-based lesson section_index for each visual.",
                        }
                    ]
                )
            if (
                spec["kind"] == "source_page"
                and spec["caption"]["citations"][0]["source_id"] not in retained
            ):
                raise ContentValidationError(
                    [
                        {
                            "type": "missing_asset",
                            "message": "Source-page illustrations require a retained original PDF; choose a supported diagram/chart instead.",
                        }
                    ]
                )

    plan = await provider.generate(
        "Choose 1–3 visuals that improve understanding of this objective, not decorative graphics. When replacing prior illustrations, make a clearer alternative rather than merely repeating them. Include a short purpose and reading_guide. Prefer one simple explanation over a dense graph. Name every relationship. Use a chart for static measurements, with units in axis labels. A simulation must express a meaningful evidence-supported input/output relationship; never invent an identity slider to display a list of measurements. Set section_index to the zero-based lesson passage each visual directly explains. Use a diagram for relationships, a chart for sourced quantitative data, a safe arithmetic simulation in x only for a sourced relationship, or a retained original PDF page when its existing figure is best. No invented measurements, executable code, external image URLs, OCR, or claims to interpret unseen figures. Explain assumptions and provide an accessible alternative. All numerical relationships must follow from supplied evidence. Return JSON.\n"
        + CITATION_RULES,
        encode(
            {
                "objective": concept["objective"],
                "visual_policy": "readable-v2",
                "previous_visuals": previous if replace else [],
                "lesson": [
                    {"section_index": i, **section} for i, section in enumerate(lesson["sections"])
                ],
                "sources": source_context(sources),
                "retained_pdf_ids": sorted(retained.intersection(s["id"] for s in sources)),
            }
        ),
        VisualPlan,
        validator=validate,
    )

    def audit_check(value):
        validate_citations(value, sources)
        if not all(value[k] for k in ("supported", "numerically_correct", "appropriate_level")):
            provider.reject_stage("VisualPlan")
            raise ContentValidationError(
                [
                    {
                        "type": "visual_audit",
                        "message": "The proposed visual is unsupported, numerically wrong, or unsuitable for this objective.",
                    }
                ]
            )

    samples = [
        {
            "expression": v.expression,
            "values": [
                {
                    "x": v.minimum + (v.maximum - v.minimum) * i / 4,
                    "y": calculate(v.expression, v.minimum + (v.maximum - v.minimum) * i / 4),
                }
                for i in range(5)
            ],
        }
        for v in plan.visuals
        if v.kind == "simulation"
    ]
    audit = await provider.generate(
        "Independently verify these visual specifications against evidence. Check numbers, formulas, sample calculations, units, relationships, captions, difficulty, and whether each visual explains the passage at its section_index. Do not approve unsupported measurements or trust the author's assertions. Return JSON.\n"
        + CITATION_RULES,
        encode(
            {
                "objective": concept["objective"],
                "visuals": plan.model_dump(),
                "lesson": [
                    {"section_index": i, **section} for i, section in enumerate(lesson["sections"])
                ],
                "computed_samples": samples,
                "sources": source_context(sources),
            }
        ),
        VisualAudit,
        validator=audit_check,
    )
    with database.connect() as c:
        require_study_access(c)
        if (
            replace
            or not c.execute("SELECT 1 FROM visuals WHERE concept_id=?", (concept_id,)).fetchone()
        ):
            if replace:
                c.execute("DELETE FROM visuals WHERE concept_id=?", (concept_id,))
            for spec in plan.visuals:
                c.execute(
                    "INSERT INTO visuals VALUES (?, ?, ?, ?, ?)",
                    (
                        uuid4().hex,
                        concept_id,
                        encode(spec.model_dump()),
                        audit.model_dump_json(),
                        utc_now(),
                    ),
                )
    return {"concept_id": concept_id}


async def run_visuals_job(job, payload, factory, *, database):
    result = await generate(database, factory, job["owner_id"], payload.get("replace", False))

    return result
