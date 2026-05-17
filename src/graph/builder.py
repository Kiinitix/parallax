"""
Graph builder — builds and compiles the LangGraph StateGraph.
Supports standard, deliberate, and all security pipeline modes.
"""

from __future__ import annotations
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver
from src.graph.state import GraphState
from src.logger import get_logger

logger = get_logger("graph.builder")

MODES = {
    "full":        ["intake", "research", "domain_expert", "critic", "synthesis", "confidence"],
    "quick":       ["intake", "synthesis", "confidence"],
    "research":    ["intake", "research"],
    "critical":    ["intake", "research", "critic", "synthesis"],
    "deliberate":  ["intake", "research", "optimist", "pessimist", "domain_expert", "critic", "synthesis", "confidence"],
    # ── Security modes ────────────────────────────────────────────────────
    "triage":      ["intake", "research", "red_teamer", "compliance", "domain_expert", "critic", "synthesis", "confidence"],
    "vuln":        ["intake", "research", "red_teamer", "compliance", "critic", "synthesis", "confidence"],
    "threat_model":["intake", "research", "red_teamer", "domain_expert", "critic", "synthesis", "confidence"],
    "policy":      ["intake", "research", "compliance", "domain_expert", "critic", "synthesis", "confidence"],
}

SECURITY_MODES = {"triage", "vuln", "threat_model", "policy"}


def build_graph(checkpointing: bool = True, mode: str = "full"):
    from src.agents.intake        import IntakeAgent
    from src.agents.research      import ResearchAgent
    from src.agents.domain_expert import DomainExpertAgent
    from src.agents.critic        import CriticAgent
    from src.agents.synthesis     import SynthesisAgent
    from src.agents.confidence    import ConfidenceAgent

    all_agents = {
        "intake":        IntakeAgent(),
        "research":      ResearchAgent(),
        "domain_expert": DomainExpertAgent(),
        "critic":        CriticAgent(),
        "synthesis":     SynthesisAgent(),
        "confidence":    ConfidenceAgent(),
    }

    if mode == "deliberate":
        from src.agents.deliberation import OptimistAgent, PessimistAgent
        all_agents["optimist"]  = OptimistAgent()
        all_agents["pessimist"] = PessimistAgent()

    if mode in SECURITY_MODES:
        from src.agents.security import RedTeamerAgent, ComplianceAgent
        all_agents["red_teamer"]  = RedTeamerAgent()
        all_agents["compliance"]  = ComplianceAgent()

    nodes = MODES.get(mode, MODES["full"])
    logger.info(f"Building graph — mode={mode} nodes={nodes}")

    graph = StateGraph(GraphState)
    for name in nodes:
        graph.add_node(name, all_agents[name].run)

    graph.set_entry_point(nodes[0])
    for i in range(len(nodes) - 1):
        graph.add_edge(nodes[i], nodes[i + 1])
    graph.add_edge(nodes[-1], END)

    compiled = graph.compile(checkpointer=MemorySaver()) if checkpointing else graph.compile()
    logger.info("Graph compiled successfully")
    return compiled


def make_initial_state(
    question: str,
    session_id: str,
    deliberation: bool = False,
    security: bool = False,
) -> GraphState:
    empty_sec_ctx = {
        "mode": "", "severity": "unknown", "affected_assets": [],
        "indicators": [], "mitre_tactics": [], "business_impact": "",
        "time_sensitivity": "unknown",
    }
    return GraphState(
        raw_input=question,
        session_id=session_id,
        problem_statement="",
        problem_type="",
        constraints=[],
        goals=[],
        retrieved_context=[],
        research_summary="",
        domain_analyses=[],
        deliberation_mode=deliberation,
        agent_perspectives=[],
        conflict_map=[],
        disagreement_score=0.0,
        security_mode=security,
        security_context=empty_sec_ctx,
        red_team_analysis="",
        compliance_analysis="",
        recommended_actions=[],
        escalation_required=False,
        assumptions=[],
        weaknesses=[],
        critique_summary="",
        recommendation="",
        reasoning_trace="",
        confidence_score=0.0,
        confidence_explanation="",
        errors=[],
        agent_trace=[],
    )
