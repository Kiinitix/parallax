"""
deliberation.py — adversarial agent pair for deliberation mode.

OptimistAgent: argues for the most promising path forward.
PessimistAgent: argues for caution, risk-aversion, and the null hypothesis.

They intentionally take opposing stances. The SynthesisAgent in deliberation
mode sees both structured perspectives and must explicitly address the conflict
before making a recommendation.

Both inherit BaseAgent and produce AgentPerspective structured outputs.
"""

from __future__ import annotations
import json
import re
from src.agents.base import BaseAgent
from src.graph.state import GraphState, AgentPerspective
from src.graph.validator import validate_confidence_score, validate_list_field
from src.logger import get_logger

logger = get_logger("agents.deliberation")


def _parse_perspective(response: str, agent_name: str) -> AgentPerspective:
    """
    Robustly parse a structured AgentPerspective from LLM output.
    Falls back gracefully if the model doesn't follow format exactly.
    """
    def extract(marker: str) -> str:
        lower = response.lower()
        idx = lower.find(marker.lower())
        if idx == -1:
            return ""
        after = response[idx + len(marker):].strip()
        lines = []
        for line in after.split("\n"):
            s = line.strip()
            if s and s.upper().endswith(":") and len(s) < 30:
                break
            lines.append(line)
        return "\n".join(lines).strip()

    position       = extract("POSITION:")
    confidence_raw = extract("CONFIDENCE:")
    assumptions_r  = extract("ASSUMPTIONS:")
    risks_r        = extract("RISKS:")
    recommendation = extract("RECOMMENDATION:")

    confidence = validate_confidence_score(confidence_raw) if confidence_raw else 0.5
    assumptions = validate_list_field(assumptions_r)
    risks       = validate_list_field(risks_r)

    return AgentPerspective(
        agent=agent_name,
        position=position or response[:300].strip(),
        confidence=confidence,
        assumptions=assumptions or ["No explicit assumptions stated"],
        risks=risks or ["No explicit risks stated"],
        recommendation=recommendation or position[:150],
    )


def _compute_disagreement(perspectives: list[AgentPerspective]) -> tuple[float, list[str]]:
    """
    Compare all perspectives and produce:
      - a disagreement_score (0.0 = full agreement, 1.0 = maximum conflict)
      - a conflict_map: list of explicit conflict statements
    """
    if len(perspectives) < 2:
        return 0.0, []

    conflicts = []
    confidence_values = [p["confidence"] for p in perspectives]
    conf_spread = max(confidence_values) - min(confidence_values)

    # Compare each pair of agents
    for i in range(len(perspectives)):
        for j in range(i + 1, len(perspectives)):
            a = perspectives[i]
            b = perspectives[j]

            # Flag confidence divergence
            diff = abs(a["confidence"] - b["confidence"])
            if diff >= 0.2:
                conflicts.append(
                    f"{a['agent']} is {a['confidence']:.0%} confident vs "
                    f"{b['agent']} at {b['confidence']:.0%} — "
                    f"significant certainty gap ({diff:.0%})"
                )

            # Flag opposing keywords in positions
            pos_a = a["position"].lower()
            pos_b = b["position"].lower()

            pro_words  = {"proceed", "build", "invest", "go", "yes", "recommend", "adopt", "move"}
            con_words  = {"avoid", "wait", "risk", "caution", "no", "don't", "delay", "reconsider"}

            a_pro = any(w in pos_a for w in pro_words)
            a_con = any(w in pos_a for w in con_words)
            b_pro = any(w in pos_b for w in pro_words)
            b_con = any(w in pos_b for w in con_words)

            if (a_pro and b_con) or (a_con and b_pro):
                conflicts.append(
                    f"Directional conflict: {a['agent']} leans toward proceeding, "
                    f"{b['agent']} leans toward caution"
                )

            # Flag shared risks that aren't shared assumptions
            a_risks = set(r.lower()[:40] for r in a["risks"])
            b_risks = set(r.lower()[:40] for r in b["risks"])
            shared_risks = a_risks & b_risks
            if shared_risks:
                conflicts.append(
                    f"Both {a['agent']} and {b['agent']} flag similar risks — "
                    "possible convergence point despite opposing positions"
                )

    # Score = blend of confidence spread + number of directional conflicts
    directional_conflicts = sum(1 for c in conflicts if "Directional" in c)
    raw_score = min(1.0, (conf_spread * 0.5) + (directional_conflicts * 0.25))

    return round(raw_score, 3), conflicts


class OptimistAgent(BaseAgent):
    """
    Argues for the most promising path forward.
    Takes an explicitly constructive, opportunity-focused stance.
    Will be wrong sometimes — that's the point.
    """
    AGENT_NAME = "optimist"

    @property
    def system_prompt(self) -> str:
        return (
            "You are a constructive, opportunity-focused analyst. Your role is to make "
            "the strongest possible case FOR taking action on this problem. Identify "
            "upside, underappreciated advantages, and why the risks are manageable. "
            "You are NOT a cheerleader — your optimism must be grounded in evidence. "
            "But your bias is toward action, forward momentum, and seizing opportunity. "
            "Be direct. Take a clear position. Do not hedge everything."
        )

    def build_prompt(self, state: GraphState) -> str:
        return f"""Analyse this problem and argue for the most promising path forward.

PROBLEM: {state["problem_statement"]}
RESEARCH CONTEXT: {state["research_summary"]}
GOALS: {", ".join(state.get("goals", []))}
CONSTRAINTS: {", ".join(state.get("constraints", []))}

You must return your analysis in this EXACT format:

POSITION:
<your clear stance in 2-3 sentences — what you recommend and why>

CONFIDENCE:
<a decimal between 0.0 and 1.0>

ASSUMPTIONS:
- <assumption 1 you are making>
- <assumption 2>
- <assumption 3>

RISKS:
- <risk you acknowledge even as an optimist>
- <risk 2>

RECOMMENDATION:
<one clear actionable sentence>
"""

    def parse_response(self, response: str, state: GraphState) -> dict:
        perspective = _parse_perspective(response, "optimist")

        # Recompute disagreement after adding this perspective
        all_perspectives = list(state.get("agent_perspectives", [])) + [perspective]
        score, conflicts = _compute_disagreement(all_perspectives)

        return {
            "agent_perspectives": [perspective],
            "disagreement_score": score,
            "conflict_map": conflicts,
        }


class PessimistAgent(BaseAgent):
    """
    Argues for caution, risk-aversion, and the null hypothesis.
    Takes an explicitly critical, risk-first stance.
    Will be wrong sometimes — that's the point.
    """
    AGENT_NAME = "pessimist"

    @property
    def system_prompt(self) -> str:
        return (
            "You are a rigorous risk-first analyst. Your role is to make the strongest "
            "possible case for CAUTION on this problem. Identify downside risks, hidden "
            "costs, optimistic assumptions, and why the status quo or slower path might "
            "be wiser. You are NOT a naysayer — your caution must be grounded in evidence. "
            "But your bias is toward risk management, reversibility, and avoiding regret. "
            "Be direct. Take a clear position. Do not hedge everything."
        )

    def build_prompt(self, state: GraphState) -> str:
        # Show the optimist's position so the pessimist can explicitly counter it
        optimist_view = ""
        for p in state.get("agent_perspectives", []):
            if p["agent"] == "optimist":
                optimist_view = f"\nOPPOSING VIEW (from optimist):\n{p['position']}\n"

        return f"""Analyse this problem and argue for the most cautious, risk-aware path.

PROBLEM: {state["problem_statement"]}
RESEARCH CONTEXT: {state["research_summary"]}
GOALS: {", ".join(state.get("goals", []))}
CONSTRAINTS: {", ".join(state.get("constraints", []))}
{optimist_view}
You must return your analysis in this EXACT format:

POSITION:
<your clear stance in 2-3 sentences — what you caution against and why>

CONFIDENCE:
<a decimal between 0.0 and 1.0>

ASSUMPTIONS:
- <assumption the optimist is making that you dispute>
- <assumption 2>
- <assumption 3>

RISKS:
- <the most serious risk you see>
- <risk 2>
- <risk 3>

RECOMMENDATION:
<one clear actionable sentence — what to do instead, or what to verify first>
"""

    def parse_response(self, response: str, state: GraphState) -> dict:
        perspective = _parse_perspective(response, "pessimist")

        all_perspectives = list(state.get("agent_perspectives", [])) + [perspective]
        score, conflicts = _compute_disagreement(all_perspectives)

        return {
            "agent_perspectives": [perspective],
            "disagreement_score": score,
            "conflict_map": conflicts,
        }
