"""
Graph builder — constructs and compiles the LangGraph StateGraph.

Usage:
    from src.graph.builder import build_graph
    graph = build_graph()
    result = graph.invoke(initial_state)
"""

from __future__ import annotations

from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver

from src.graph.state import GraphState
from src.config import cfg
from src.logger import get_logger

logger = get_logger("graph.builder")

# Mode definitions — which nodes run in each mode
MODES = {
    "full":     ["intake", "research", "domain_expert", "critic", "synthesis", "confidence"],
    "quick":    ["intake", "synthesis", "confidence"],
    "research": ["intake", "research"],
    "critical": ["intake", "research", "critic", "synthesis"],
}


def build_graph(checkpointing: bool = True, mode: str = "full"):
    """
    Build and compile the multi-agent decision graph.

    Args:
        checkpointing: Attach in-memory checkpointer for state inspection.
        mode: One of 'full', 'quick', 'research', 'critical'.

    Returns:
        A compiled LangGraph runnable.
    """
    from src.agents.intake import IntakeAgent
    from src.agents.research import ResearchAgent
    from src.agents.domain_expert import DomainExpertAgent
    from src.agents.critic import CriticAgent
    from src.agents.synthesis import SynthesisAgent
    from src.agents.confidence import ConfidenceAgent

    all_agents = {
        "intake":        IntakeAgent(),
        "research":      ResearchAgent(),
        "domain_expert": DomainExpertAgent(),
        "critic":        CriticAgent(),
        "synthesis":     SynthesisAgent(),
        "confidence":    ConfidenceAgent(),
    }

    nodes = MODES.get(mode, MODES["full"])
    logger.info(f"Building graph — mode={mode} nodes={nodes}")

    graph = StateGraph(GraphState)

    # Register only the nodes for this mode
    for node_name in nodes:
        graph.add_node(node_name, all_agents[node_name].run)

    # Wire edges sequentially
    graph.set_entry_point(nodes[0])
    for i in range(len(nodes) - 1):
        graph.add_edge(nodes[i], nodes[i + 1])
    graph.add_edge(nodes[-1], END)

    if checkpointing:
        compiled = graph.compile(checkpointer=MemorySaver())
    else:
        compiled = graph.compile()

    logger.info("Graph compiled successfully")
    return compiled


def make_initial_state(question: str, session_id: str) -> GraphState:
    """Build a blank GraphState for a new run."""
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
