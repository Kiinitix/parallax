"""
SynthesisAgent — aggregates all prior agent outputs into a final recommendation.
In deliberation mode, explicitly addresses conflicts between agent perspectives.
Model: llama3
"""

from src.agents.base import BaseAgent
from src.graph.state import GraphState


class SynthesisAgent(BaseAgent):
    AGENT_NAME = "synthesis"

    @property
    def system_prompt(self) -> str:
        return (
            "You are a senior decision support analyst. Your job is to synthesise "
            "all available evidence — including conflicting perspectives — into a clear, "
            "actionable recommendation. Be decisive. Do not average out disagreements "
            "or pretend they don't exist. Name the conflict, take a position on it, "
            "and explain why you weight one side more than the other."
        )

    def build_prompt(self, state: GraphState) -> str:
        deliberation_mode = state.get("deliberation_mode", False)

        if deliberation_mode:
            return self._deliberation_prompt(state)
        return self._standard_prompt(state)

    def _standard_prompt(self, state: GraphState) -> str:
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
Key assumptions: {assumptions}
Key weaknesses: {weaknesses}
Critical notes: {state.get("critique_summary", "")}

━━━ YOUR TASK ━━━
RECOMMENDATION:
<your clear recommendation>

REASONING_TRACE:
<step-by-step reasoning>

DISSENTING_VIEW:
<strongest argument against your recommendation>
"""

    def _deliberation_prompt(self, state: GraphState) -> str:
        perspectives = state.get("agent_perspectives", [])
        conflict_map = state.get("conflict_map", [])
        disagreement_score = state.get("disagreement_score", 0.0)

        # Format each agent's structured perspective
        persp_block = ""
        for p in perspectives:
            persp_block += f"""
┌─ {p['agent'].upper()} (confidence: {p['confidence']:.0%}) ─────────────────
│ POSITION: {p['position']}
│ RECOMMENDATION: {p['recommendation']}
│ ASSUMPTIONS: {'; '.join(p['assumptions'][:2])}
│ RISKS: {'; '.join(p['risks'][:2])}
└──────────────────────────────────────────────────────────────
"""

        conflict_block = "\n".join(f"  ⚡ {c}" for c in conflict_map) if conflict_map else "  None detected"
        domain_block   = "\n\n".join(state.get("domain_analyses", []))
        weaknesses     = "\n".join(f"- {w}" for w in state.get("weaknesses", []))

        return f"""You are synthesising a DELIBERATION where agents have taken opposing positions.
Your job is NOT to average them out. You must:
1. Name the central conflict explicitly
2. State which side you find more compelling and exactly why
3. Acknowledge what the losing side got right
4. Give a final recommendation that is decisive, not a compromise

━━━ PROBLEM ━━━
{state["problem_statement"]}
Goals: {", ".join(state.get("goals", []))}

━━━ AGENT PERSPECTIVES (disagreement score: {disagreement_score:.0%}) ━━━
{persp_block}

━━━ DETECTED CONFLICTS ━━━
{conflict_block}

━━━ DOMAIN ANALYSIS ━━━
{domain_block}

━━━ CRITIQUE ━━━
{weaknesses}

━━━ YOUR TASK ━━━
First, name the conflict. Then resolve it.

CENTRAL_CONFLICT:
<describe the core disagreement between the agents in 1-2 sentences>

CONFLICT_RESOLUTION:
<explain which side you find more compelling and exactly why — cite specific evidence>

WHAT_THE_OTHER_SIDE_GOT_RIGHT:
<acknowledge the strongest valid point from the side you didn't choose>

RECOMMENDATION:
<your final decisive recommendation — not a compromise>

REASONING_TRACE:
<step-by-step of how you weighed the conflict and reached this conclusion>

DISSENTING_VIEW:
<the strongest remaining argument against your recommendation>
"""

    def parse_response(self, response: str, state: GraphState) -> dict:
        deliberation_mode = state.get("deliberation_mode", False)

        recommendation  = self._safe_extract(response, "RECOMMENDATION:")
        reasoning_trace = self._safe_extract(response, "REASONING_TRACE:")
        dissenting      = self._safe_extract(response, "DISSENTING_VIEW:")

        full_trace = reasoning_trace

        if deliberation_mode:
            conflict        = self._safe_extract(response, "CENTRAL_CONFLICT:")
            resolution      = self._safe_extract(response, "CONFLICT_RESOLUTION:")
            other_side      = self._safe_extract(response, "WHAT_THE_OTHER_SIDE_GOT_RIGHT:")

            deliberation_summary = ""
            if conflict:
                deliberation_summary += f"\nCENTRAL CONFLICT:\n{conflict}"
            if resolution:
                deliberation_summary += f"\n\nCONFLICT RESOLUTION:\n{resolution}"
            if other_side:
                deliberation_summary += f"\n\nWHAT THE OTHER SIDE GOT RIGHT:\n{other_side}"

            full_trace = deliberation_summary + "\n\n" + reasoning_trace

        if dissenting:
            full_trace += f"\n\nDISSENTING VIEW:\n{dissenting}"

        return {
            "recommendation":  recommendation or response.strip(),
            "reasoning_trace": full_trace,
        }
