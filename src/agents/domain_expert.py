"""
DomainExpertAgent — analyses the problem from multiple domain perspectives.
Produces one analysis per relevant domain, accumulated into domain_analyses.
Model: mistral
"""

from src.agents.base import BaseAgent
from src.graph.state import GraphState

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
            "You are a multi-domain expert analyst. You provide deep, structured analysis "
            "from specific domain perspectives. Be concrete, specific, and actionable. "
            "Avoid vague generalisations — ground your analysis in the problem details."
        )

    def build_prompt(self, state: GraphState) -> str:
        problem_type = state.get("problem_type", "general")
        domains = DOMAIN_MAP.get(problem_type, DOMAIN_MAP["general"])
        domains_str = "\n".join(f"- {d}" for d in domains)

        return f"""Analyse the following problem from multiple domain perspectives.

PROBLEM STATEMENT:
{state["problem_statement"]}

RESEARCH CONTEXT:
{state["research_summary"]}

GOALS: {", ".join(state["goals"])}
CONSTRAINTS: {", ".join(state["constraints"])}

Provide analysis from EACH of these perspectives:
{domains_str}

For each perspective write:
PERSPECTIVE: <name>
ANALYSIS: <3-5 sentences of concrete analysis>
IMPLICATIONS: <what this means for the final decision>

Separate each perspective with ---
"""

    def parse_response(self, response: str, state: GraphState) -> dict:
        # Split on --- to get individual perspective blocks
        blocks = [b.strip() for b in response.split("---") if b.strip()]
        analyses = []
        for block in blocks:
            if "PERSPECTIVE:" in block.upper() or "ANALYSIS:" in block.upper():
                analyses.append(block)

        if not analyses:
            analyses = [response.strip()]

        return {"domain_analyses": analyses}
