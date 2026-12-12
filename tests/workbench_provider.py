"""Deterministic teaching assistance for integration and browser verification."""

import json

from backend.errors import DomainError
from tests.diagnostic_provider import DiagnosticProvider


class WorkbenchProvider(DiagnosticProvider):
    hint_fail = False
    hint_wrong_level = False
    hint_unrequested_reveal = False
    hint_audit_reject = False
    practice_bad_audit = False
    practice_feedback_fail = False

    async def _generate(self, system, prompt, output):
        if output.__name__ == "ConnectionProbe":
            self.calls.append((system, {"synthetic_probe": True}, output))
            return output.model_validate({"text": "ready"})
        if output.__name__ in {"PracticeProblem", "PracticeProblemAudit", "PracticeFeedback"}:
            data = json.loads(prompt)
            self.calls.append((system, data, output))
            cited = {
                "text": "Explain why balanced forces do not change an object's velocity, using the supplied evidence.",
                "citations": [
                    {
                        "source_id": data["sources"][0]["source_id"],
                        "page": 1,
                        "quote": "Forces change the motion of objects.",
                    }
                ],
            }
            if output.__name__ == "PracticeProblem":
                task = {
                    "text": "Describe a balanced-force situation and explain its motion.",
                    "proof": "Give a short argument showing why balanced forces do not imply that an object is at rest.",
                    "code": "Write Python that returns the resultant of two opposing forces. Explain the sign convention and two useful examples.",
                    "drawing": "Draw or describe a force diagram with opposing forces. Explain what it predicts about motion.",
                }[data["kind"]]
                return output.model_validate(
                    {
                        **cited,
                        "text": task,
                        "kind": data["kind"],
                        "solution": {
                            **cited,
                            "text": "COMMITTED-PRACTICE-SOLUTION: Balanced forces sum to zero. Velocity stays constant, which can include nonzero motion.",
                        },
                        "intended_reasoning": [
                            "Separate velocity from change in velocity.",
                            "Combine opposing forces.",
                        ],
                        "rubric": [
                            "Explain resultant force.",
                            "Distinguish rest from constant motion.",
                        ],
                    }
                )
            if output.__name__ == "PracticeProblemAudit":
                return output.model_validate(
                    {
                        **cited,
                        "objective_matches": True,
                        "solvable": not self.practice_bad_audit,
                        "rubric_matches": True,
                        "solution_supported": True,
                    }
                )
            if self.practice_feedback_fail:
                raise DomainError("Synthetic practice review outage", 502)
            return output.model_validate(
                {
                    **cited,
                    "text": "Your working identifies opposing forces. Explain whether constant velocity must be zero. Code not run; drawing review uses only the supplied description.",
                    "outcome": "partly_supported",
                    "strengths": ["Identifies opposing forces."],
                    "gaps": ["Distinguish rest from constant velocity."],
                    "contains_solution": False,
                }
            )
        if output.__name__ not in {"Hint", "HintAudit"}:
            return await super()._generate(system, prompt, output)
        if self.hint_fail:
            raise DomainError("Synthetic help outage", 502)
        data = json.loads(prompt)
        self.calls.append((system, data, output))
        cited = {
            "text": "Check how the stated net force relates to the change in motion.",
            "citations": [
                {
                    "source_id": data["sources"][0]["source_id"],
                    "page": 1,
                    "quote": "Forces change the motion of objects.",
                }
            ],
        }
        if output.__name__ == "HintAudit":
            return output.model_validate(
                {
                    **cited,
                    "on_topic": True,
                    "requested_level": not self.hint_audit_reject,
                    "no_unrequested_solution": not self.hint_audit_reject,
                }
            )
        level = data["requested_level"]
        text = {
            0: "The task asks you to explain the situation in your own words, including what you mean by net force.",
            1: "Start by checking whether the individual forces point in the same or opposite directions.",
            2: "Consider the net force: opposing individual forces can cancel each other.",
            3: "First combine the forces by direction, then consider what that resultant predicts about motion.",
            4: "Combine the forces as vectors. Balanced forces have zero resultant, so they do not change velocity; an unbalanced net force changes velocity in its direction. Acceleration describes that change.",
        }[level]
        return output.model_validate(
            {
                **cited,
                "text": text,
                "level": 0 if self.hint_wrong_level else level,
                "solution_revealed": self.hint_unrequested_reveal or level == 4,
            }
        )
