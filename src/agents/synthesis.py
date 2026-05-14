"""
SynthesisAgent — aggregates all prior agent outputs into a final recommendation.
Model: llama3 (strongest reasoning, used here where it matters most)
"""

from src.agents.base import BaseAgent
from src.graph.state import GraphState


class SynthesisAgent(BaseAgent):
    AGENT_NAME = "synthesis"

    @property
    def system_prompt(self) -> str:
        return (
            "You are a senior decision support analyst. You have access to research, "
            "multi-domain expert analysis, and a critical review. Your job is to synthesise "
            "all of this into a clear, actionable recommendation. Be decisive. Acknowledge "
            "uncertainty where it exists, but do not hide behind it."
        )

    def build_prompt(self, state: GraphState) -> str:
        domain_block = "\n\n".join(state.get("domain_analyses", []))
        weaknesses   = "\n".join(f"- {w}" for w in state.get("weaknesses", []))
        assumptions  = "\n".join(f"- {a}" for a in state.get("assumptions", []))

        return f"""Synthesise all available analysis into a final recommendation.

━━━ PROBLEM ━━━
{state["problem_statement"]}

Goals: {", ".join(state.get("goals", []))}
Constraints: {", ".join(state.get("constraints", []))}

━━━ RESEARCH ━━━
{state["research_summary"]}

━━━ DOMAIN ANALYSES ━━━
{domain_block}

━━━ CRITIQUE ━━━
Key assumptions:
{assumptions}

Key weaknesses:
{weaknesses}

Critical notes: {state["critique_summary"]}

━━━ YOUR TASK ━━━
Write a final synthesis. Be direct and decisive.

RECOMMENDATION:
<your clear recommendation — what should be done and why>

REASONING_TRACE:
<step-by-step explanation of how you weighed the evidence and arrived at this recommendation>

DISSENTING_VIEW:
<the strongest argument against your recommendation — acknowledge it honestly>
"""

    def parse_response(self, response: str, state: GraphState) -> dict:
        recommendation   = self._safe_extract(response, "RECOMMENDATION:")
        reasoning_trace  = self._safe_extract(response, "REASONING_TRACE:")
        dissenting       = self._safe_extract(response, "DISSENTING_VIEW:")

        # Append dissenting view to reasoning trace for full transparency
        full_trace = reasoning_trace
        if dissenting:
            full_trace += f"\n\nDISSENTING VIEW:\n{dissenting}"

        return {
            "recommendation":  recommendation or response.strip(),
            "reasoning_trace": full_trace,
        }
