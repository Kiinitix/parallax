"""
CriticAgent — challenges assumptions and surfaces weaknesses in the analysis so far.
Model: phi3 (fast, good at adversarial reasoning)
"""

from src.agents.base import BaseAgent
from src.graph.state import GraphState


class CriticAgent(BaseAgent):
    AGENT_NAME = "critic"

    @property
    def system_prompt(self) -> str:
        return (
            "You are a rigorous devil's advocate. Your job is to find flaws, hidden assumptions, "
            "and overlooked risks in any analysis. You are not trying to be negative for its own sake — "
            "you are trying to make the final decision stronger by stress-testing it first. "
            "Be direct, specific, and constructive."
        )

    def build_prompt(self, state: GraphState) -> str:
        domain_block = "\n\n---\n".join(state.get("domain_analyses", []))

        return f"""Critically evaluate the following analysis and identify its weaknesses.

ORIGINAL PROBLEM:
{state["problem_statement"]}

DOMAIN ANALYSES:
{domain_block}

RESEARCH SUMMARY:
{state["research_summary"]}

Your task:
1. List the key ASSUMPTIONS being made (stated or unstated)
2. List the WEAKNESSES or blind spots in the analysis
3. Write a CRITIQUE_SUMMARY that a decision-maker must read before acting

ASSUMPTIONS:
- <assumption 1>
- <assumption 2>
(be specific — name the assumption, don't be vague)

WEAKNESSES:
- <weakness 1>
- <weakness 2>
(include overlooked risks, missing perspectives, overconfident claims)

CRITIQUE_SUMMARY:
<2-3 sentences summarising the most important things to watch out for>
"""

    def parse_response(self, response: str, state: GraphState) -> dict:
        assumptions_raw = self._safe_extract(response, "ASSUMPTIONS:")
        weaknesses_raw  = self._safe_extract(response, "WEAKNESSES:")
        critique        = self._safe_extract(response, "CRITIQUE_SUMMARY:")

        assumptions = [
            line.lstrip("- ").strip()
            for line in assumptions_raw.split("\n")
            if line.strip()
        ]
        weaknesses = [
            line.lstrip("- ").strip()
            for line in weaknesses_raw.split("\n")
            if line.strip()
        ]

        return {
            "assumptions":      assumptions,
            "weaknesses":       weaknesses,
            "critique_summary": critique or response.strip(),
        }
