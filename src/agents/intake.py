"""
IntakeAgent — first node in the graph.
Parses the raw user input into a clean, structured problem definition.
Model: phi3 (fast, good at structured extraction)
"""

from src.agents.base import BaseAgent
from src.graph.state import GraphState


class IntakeAgent(BaseAgent):
    AGENT_NAME = "intake"

    @property
    def system_prompt(self) -> str:
        return (
            "You are a precise problem analyst. Your job is to take a raw user question "
            "or problem and extract its essential components. Always respond in the exact "
            "structured format requested. Be concise and factual."
        )

    def build_prompt(self, state: GraphState) -> str:
        return f"""Analyse the following problem and extract its components.

PROBLEM:
{state["raw_input"]}

Respond in this EXACT format (keep the labels):

PROBLEM_STATEMENT:
<one clear, well-formed sentence describing the core problem>

PROBLEM_TYPE:
<one of: strategic / technical / ethical / operational / financial / general>

CONSTRAINTS:
- <constraint 1>
- <constraint 2>
(list all constraints, or "None identified" if none)

GOALS:
- <goal 1>
- <goal 2>
(list all goals the decision-maker is trying to achieve)
"""

    def parse_response(self, response: str, state: GraphState) -> dict:
        problem_statement = self._safe_extract(response, "PROBLEM_STATEMENT:")
        problem_type      = self._first_line(self._safe_extract(response, "PROBLEM_TYPE:"))
        constraints_raw   = self._safe_extract(response, "CONSTRAINTS:")
        goals_raw         = self._safe_extract(response, "GOALS:")

        constraints = [
            line.lstrip("- ").strip()
            for line in constraints_raw.split("\n")
            if line.strip() and line.strip() != "None identified"
        ]
        goals = [
            line.lstrip("- ").strip()
            for line in goals_raw.split("\n")
            if line.strip() and line.strip() != "None identified"
        ]

        return {
            "problem_statement": problem_statement or state["raw_input"],
            "problem_type":      problem_type or "general",
            "constraints":       constraints,
            "goals":             goals,
        }
