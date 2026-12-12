"""Model-free assessment slots, versions, duplicate checks and item selection."""

import json
import re
from difflib import SequenceMatcher

from backend.database import encode
from backend.errors import ContentValidationError, DomainError
from backend.runtime import utc_now


def ensure_items(connection, concept):
    """Import existing audited banks without regenerating or changing their keys."""

    if not concept["lesson"]:
        raise DomainError("Open this lesson before preparing assessment material.", 409)
    lesson = json.loads(concept["lesson"])
    audits = {a["question_id"]: a for a in lesson.get("assessment_audit", {}).get("answers", [])}
    for q in lesson["questions"]:
        connection.execute(
            "INSERT OR IGNORE INTO assessment_items VALUES (?, ?, ?, 1, ?, ?, ?, ?, ?, 'eligible', ?)",
            (
                f"{concept['id']}:{q['id']}",
                concept["id"],
                q["id"],
                concept["objective"],
                q.get("skill", "apply"),
                q.get("difficulty", "standard"),
                encode(q),
                encode(audits.get(q["id"], {})),
                utc_now(),
            ),
        )
    return connection.execute(
        "SELECT * FROM assessment_items WHERE concept_id=? ORDER BY slot_id, version",
        (concept["id"],),
    ).fetchall()


def normalized(text):
    return " ".join("".join(c if c.isalpha() else " " for c in text.casefold()).split())


def near_duplicate(left, right):
    # Ignore scenario numbers so a renumbered prompt cannot count as new evidence.
    a, b = normalized(left), normalized(right)
    return a == b or SequenceMatcher(None, a, b).ratio() >= 0.88


def validate_quality(questions):
    issues = []
    if not any(q.get("skill") in {"apply", "transfer"} for q in questions):
        issues.append(
            {
                "type": "skill_coverage",
                "message": "Include application or transfer, not only recall of definitions.",
            }
        )
    for index, q in enumerate(questions):
        if any(near_duplicate(q["prompt"], old["prompt"]) for old in questions[:index]):
            issues.append(
                {
                    "type": "near_duplicate",
                    "message": "Use substantively different reasoning scenarios.",
                }
            )
        if any(re.search(r"\b(all|none) of the above\b", o["text"], re.I) for o in q["options"]):
            issues.append({"type": "distractor", "message": "Avoid all/none of the above."})
    if issues:
        raise ContentValidationError(issues)


def choose_items(connection, concept, count, *, prepared_ids=None):
    rows = ensure_items(connection, concept)
    groups = {}
    for row in rows:
        groups.setdefault(row["slot_id"], []).append(row)
    exposed = set()
    for attempt in connection.execute(
        "SELECT questions FROM attempts WHERE course_id=?", (concept["course_id"],)
    ):
        exposed.update(q.get("item_version_id", q["id"]) for q in json.loads(attempt[0]))
    if prepared_ids is None:
        raise DomainError("Generate a fresh checked test before starting an attempt.", 409)
    # Never substitute an old item if generation or quality checks left a gap.
    rows = [r for r in rows if r["id"] in prepared_ids and r["id"] not in exposed]
    groups = {slot: [r for r in rows if r["slot_id"] == slot] for slot in groups}
    failures = json.loads(concept["failed_questions"])
    failed_slots = {f.get("slot_id", f["question_id"].split(":")[-1]) for f in failures}
    # Every original slot must retain a checked alternative even in cumulative tests.
    if any(not any(r["status"] == "eligible" for r in group) for group in groups.values()):
        raise DomainError(
            "Assessment temporarily unavailable: a required objective needs a verified replacement. Generate another fresh checked test; no requirement has been waived.",
            409,
        )
    import random

    rng = random.SystemRandom()
    slots = list(groups)
    rng.shuffle(slots)
    slots.sort(key=lambda slot: slot not in failed_slots)
    selected = []
    for slot in slots[:count]:
        eligible = [r for r in groups[slot] if r["status"] == "eligible"]
        rng.shuffle(eligible)
        row = eligible[0]
        q = json.loads(row["question"])
        q.update(
            id=row["id"],
            concept_id=concept["id"],
            item_version_id=row["id"],
            slot_id=slot,
            item_version=row["version"],
            objective=row["objective"],
            skill=row["skill"],
            difficulty=row["difficulty"],
        )
        rng.shuffle(q["options"])
        selected.append(q)
    if len(selected) != count or not selected:
        raise DomainError("Assessment coverage is incomplete; no test was issued.", 409)
    return selected
