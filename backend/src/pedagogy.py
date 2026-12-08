"""Conservative prototype defaults for lesson size, tone, and retrieval load."""

import math
import re

NATURAL_VOICE = """
Speak naturally to the learner. Never print labels such as 'Socratic question:',
'Socratic prompt:', or internal schema field names. Ask at most one focused question
in a turn, only when it addresses a real gap. An answer can demonstrate explanation,
application and reasoning together; do not make the learner repeat the same idea in
three separate exercises. Mix useful explanations and worked examples with retrieval.
"""


def natural_text(text):
    # Clean old saved responses at presentation time; leave citation quotes alone.
    return re.sub(
        r"(?im)^\s*(?:#{1,6}\s*)?(?:\*\*)?(?:socratic question|socratic prompt)(?:\*\*)?\s*(?::\s*(?:\*\*)?\s*|$)",
        "",
        text,
    ).strip()


def clean_teaching(value):
    if isinstance(value, dict):
        for key, item in value.items():
            if key == "text" and isinstance(item, str):
                value[key] = natural_text(item)
            elif key != "citations":
                clean_teaching(item)
    elif isinstance(value, list):
        for item in value:
            clean_teaching(item)


def assessment_load(lesson):
    if lesson.get("assessment_policy"):
        return lesson["assessment_policy"]
    words = sum(len(re.findall(r"\w+", section["text"])) for section in lesson["sections"])
    return {"word_count": words, "question_count": min(5, max(2, math.ceil(words / 250)))}


def require_study_access(connection):
    if connection.execute(
        "SELECT 1 FROM attempts WHERE submitted_at IS NULL AND cancelled_at IS NULL LIMIT 1"
    ).fetchone():
        from backend.src.errors import DomainError

        raise DomainError(
            "Finish or leave the active test before opening study material or the teacher.", 423
        )
