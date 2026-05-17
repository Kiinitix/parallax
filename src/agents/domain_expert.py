"""
DomainExpertAgent — analyses from multiple domain perspectives.
In deliberation mode, also emits a structured AgentPerspective.
Model: mistral
"""

from src.agents.base import BaseAgent
from src.graph.state import GraphState
from src.graph.validator import validate_confidence_score

DOMAIN_MAP = {
    "strategic":    ["business strategy", "risk management", "competitive dynamics"],
    "technical":    ["systems design", "engineering trade-offs", "implementation feasibility"],
    "financial":    ["cost-benefit", "ROI", "budget constraints"],
    "ethical":      ["stakeholder impact", "fairness", "long-term consequences"],
    "operational":  ["process efficiency", "resource allocation", "execution risk"],
    "general":      ["practical feasibility", "resource requirements", "stakeholder impact"],
}


class DomainExpertAgent(BaseAgent):
    AGENT_NAME = "domain_expert"

    @property
    def system_prompt(self) -> str:
        return (
            "You are a multi-domain expert analyst. Provide deep, structured analysis "
            "from specific domain perspectives. Be concrete and specific. "
            "Avoid vague generalisations — ground your analysis in the problem details."
        )

    def build_prompt(self, state: GraphState) -> str:
        problem_type = state.get("problem_type", "general")
        domains = DOMAIN_MAP.get(problem_type, DOMAIN_MAP["general"])
        domains_str = "\n".join(f"- {d}" for d in domains)

        deliberation_block = ""
        if state.get("deliberation_mode"):
            perspectives = state.get("agent_perspectives", [])
            if perspectives:
                views = "\n".join(
                    f"  {p['agent'].upper()}: {p['position'][:120]}"
                    for p in perspectives
                )
                deliberation_block = f"\nEXISTING PERSPECTIVES TO CONSIDER:\n{views}\n"

        return f"""Analyse the following problem from multiple domain perspectives.

PROBLEM STATEMENT:
{state["problem_statement"]}

RESEARCH CONTEXT:
{state["research_summary"]}

GOALS: {", ".join(state["goals"])}
CONSTRAINTS: {", ".join(state["constraints"])}
{deliberation_block}
Provide analysis from EACH of these perspectives:
{domains_str}

For each perspective write:
PERSPECTIVE: <name>
ANALYSIS: <3-5 sentences of concrete analysis>
IMPLICATIONS: <what this means for the final decision>

Separate each perspective with ---

After all perspectives, write your own structured position:

POSITION:
<your overall stance in 2-3 sentences>

CONFIDENCE:
<decimal 0.0-1.0>

RECOMMENDATION:
<one clear actionable sentence>
"""

    def parse_response(self, response: str, state: GraphState) -> dict:
        blocks = [b.strip() for b in response.split("---") if b.strip()]
        analyses = [b for b in blocks if "PERSPECTIVE:" in b.upper() or "ANALYSIS:" in b.upper()]
        if not analyses:
            analyses = [response.strip()]

        result = {"domain_analyses": analyses}

        # In deliberation mode also emit a structured perspective
        if state.get("deliberation_mode"):
            from src.agents.deliberation import _parse_perspective, _compute_disagreement
            perspective = _parse_perspective(response, "domain_expert")
            all_persp = list(state.get("agent_perspectives", [])) + [perspective]
            score, conflicts = _compute_disagreement(all_persp)
            result["agent_perspectives"] = [perspective]
            result["disagreement_score"] = score
            result["conflict_map"] = conflicts

        return result
