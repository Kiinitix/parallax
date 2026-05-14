"""
ConfidenceAgent — last node. Scores certainty of the final recommendation.
Now uses robust output validation to handle phi3 formatting quirks.
Model: phi3 (low temperature)
"""

from src.agents.base import BaseAgent
from src.graph.state import GraphState
from src.graph.validator import validate_confidence_score, validate_non_empty


class ConfidenceAgent(BaseAgent):
    AGENT_NAME = "confidence"

    @property
    def system_prompt(self) -> str:
        return (
            "You are a calibrated confidence assessor. Score the recommendation "
            "on a scale from 0.0 to 1.0:\n"
            "  1.0 = near-certain, strong evidence\n"
            "  0.7 = reasonably confident, minor caveats\n"
            "  0.5 = uncertain, significant trade-offs\n"
            "  0.3 = low confidence, major unknowns\n"
            "You MUST respond with a number on the CONFIDENCE_SCORE line. "
            "Do not write words there — only a decimal like 0.72."
        )

    def build_prompt(self, state: GraphState) -> str:
        weaknesses = "\n".join(f"- {w}" for w in state.get("weaknesses", []))
        return f"""Rate the confidence of this recommendation.

RECOMMENDATION:
{state["recommendation"]}

KEY WEAKNESSES:
{weaknesses or "None identified"}

CRITIQUE: {state.get("critique_summary", "None")}

YOU MUST USE THIS EXACT FORMAT:

CONFIDENCE_SCORE:
0.72

CONFIDENCE_EXPLANATION:
<2 sentences explaining the score>
"""

    def parse_response(self, response: str, state: GraphState) -> dict:
        score_raw   = self._safe_extract(response, "CONFIDENCE_SCORE:")
        explanation = self._safe_extract(response, "CONFIDENCE_EXPLANATION:")

        score = validate_confidence_score(score_raw or self._first_line(response))
        explanation = validate_non_empty(
            explanation,
            "confidence_explanation",
            f"Confidence assessed at {score:.0%} based on available evidence.",
        )

        return {
            "confidence_score":       score,
            "confidence_explanation": explanation,
        }
