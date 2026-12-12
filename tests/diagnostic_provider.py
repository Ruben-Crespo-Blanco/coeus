"""Synthetic diagnostic output shared by API and rendered-browser fixtures."""

import json

from tests.conftest import FakeProvider


class DiagnosticProvider(FakeProvider):
    diagnostic_turn_count = 2
    diagnostic_fail = False
    diagnostic_bad_reference = False
    connection_supported = True
    connection_bad_endpoint = False
    connection_defect = False

    async def _generate(self, system, prompt, output):
        if output.__name__ == "ContentCheck":
            data = json.loads(prompt)
            self.calls.append((system, data, output))
            cited = {
                "text": "The evidence connects force and changes in motion.",
                "citations": [
                    {
                        "source_id": data["sources"][0]["source_id"],
                        "page": 1,
                        "quote": "Forces change the motion of objects.",
                    }
                ],
            }
            defective = self.connection_defect and "Independently verify" not in system
            return output.model_validate(
                {
                    "verdict": "defective" if defective else "supported",
                    "rationale": cited,
                    "replacement": cited if defective else None,
                }
            )
        if output.__name__ in {"ConnectionProposal", "ConnectionAudit"}:
            data = json.loads(prompt)
            self.calls.append((system, data, output))
            citation = {
                "source_id": data["sources"][0]["source_id"],
                "page": 1,
                "quote": "Forces change the motion of objects.",
            }
            cited = {
                "text": "Both lessons connect net force to changes in motion.",
                "citations": [citation],
            }
            if output.__name__ == "ConnectionProposal":
                left, right = list(data["nodes"])[:2]
                return output.model_validate(
                    {
                        "relations": [
                            {
                                **cited,
                                "left_id": left,
                                "right_id": "foreign" if self.connection_bad_endpoint else right,
                                "kind": "contrasts",
                                "uncertainty": "This comparison applies to the supplied introductory explanation.",
                            }
                        ]
                    }
                )
            return output.model_validate(
                {
                    "checks": [
                        {**cited, "index": index, "supported": self.connection_supported}
                        for index, _ in enumerate(data["relations"])
                    ]
                }
            )
        if output.__name__ not in {"DiagnosticStep", "DiagnosticSummary"}:
            return await super()._generate(system, prompt, output)
        from backend.errors import DomainError

        if self.diagnostic_fail:
            raise DomainError("Synthetic diagnostic outage", 502)
        data = json.loads(prompt)
        self.calls.append((system, data, output))
        citation = {
            "source_id": data["sources"][0]["source_id"],
            "page": 1,
            "quote": "Forces change the motion of objects.",
        }
        cited = {"text": "Explain how a net force changes motion.", "citations": [citation]}
        if len(data["turns"]) < self.diagnostic_turn_count and output.__name__ == "DiagnosticStep":
            return output.model_validate(
                {
                    "prompt": {
                        **cited,
                        "options": [
                            {"id": "A", "text": "Velocity changes"},
                            {"id": "B", "text": "Nothing changes"},
                        ],
                        "clarification": len(data["turns"]) == 4,
                    },
                    "summary": None,
                }
            )
        answered = [t for t in data["turns"] if t["response"]]
        references = (
            ["foreign-response"] if self.diagnostic_bad_reference else [t["id"] for t in answered]
        )
        summary = {
            "text": "Focus on connecting force and changes in velocity.",
            "citations": [citation],
            "findings": [{**cited, "status": "uncertain", "response_turn_ids": references}],
            "focus": "Use a worked example before checking the learner's own explanation.",
            "style": "example",
        }
        return output.model_validate(
            summary
            if output.__name__ == "DiagnosticSummary"
            else {"prompt": None, "summary": summary}
        )
