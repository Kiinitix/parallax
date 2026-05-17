"""
GraphState — shared state flowing through every agent node.
v3 adds security-specific fields for triage, vuln, threat model, and policy modes.
"""

from typing import Annotated
from typing_extensions import TypedDict
import operator


class AgentPerspective(TypedDict):
    agent:          str
    position:       str
    confidence:     float
    assumptions:    list[str]
    risks:          list[str]
    recommendation: str


class SecurityContext(TypedDict):
    """Structured security metadata extracted by IntakeAgent in security modes."""
    mode:             str        # triage | vuln | threat_model | policy
    severity:         str        # critical | high | medium | low | unknown
    affected_assets:  list[str]  # hostnames, services, IPs, components
    indicators:       list[str]  # IOCs, CVE IDs, suspicious behaviours
    mitre_tactics:    list[str]  # ATT&CK tactic tags if applicable
    business_impact:  str        # what breaks if this is a real incident
    time_sensitivity: str        # immediate | hours | days | low


class GraphState(TypedDict):
    # ── Input ──────────────────────────────────────────────────────────────
    raw_input:         str
    session_id:        str

    # ── Structured problem ─────────────────────────────────────────────────
    problem_statement: str
    problem_type:      str
    constraints:       list[str]
    goals:             list[str]

    # ── Research context ───────────────────────────────────────────────────
    retrieved_context: list[str]
    research_summary:  str

    # ── Domain analysis ────────────────────────────────────────────────────
    domain_analyses:   Annotated[list[str], operator.add]

    # ── Deliberation ───────────────────────────────────────────────────────
    deliberation_mode:  bool
    agent_perspectives: Annotated[list[AgentPerspective], operator.add]
    conflict_map:       list[str]
    disagreement_score: float

    # ── Security context (populated in security modes) ─────────────────────
    security_mode:      bool
    security_context:   SecurityContext
    red_team_analysis:  str        # attacker perspective
    compliance_analysis: str       # regulatory/policy perspective
    recommended_actions: list[str] # ordered, actionable steps
    escalation_required: bool      # should this go to senior staff / CISO

    # ── Critique ───────────────────────────────────────────────────────────
    assumptions:       list[str]
    weaknesses:        list[str]
    critique_summary:  str

    # ── Final outputs ──────────────────────────────────────────────────────
    recommendation:         str
    reasoning_trace:        str
    confidence_score:       float
    confidence_explanation: str

    # ── Metadata ───────────────────────────────────────────────────────────
    errors:      Annotated[list[str], operator.add]
    agent_trace: Annotated[list[str], operator.add]
