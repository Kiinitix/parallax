"""
GraphState — the single source of truth flowing through every agent node.
Every agent reads from this and writes back to it.
"""

from typing import Annotated, Any
from typing_extensions import TypedDict
import operator


class GraphState(TypedDict):
    # ── Input ──────────────────────────────────────────────────────────────
    raw_input: str                          # Original user question/problem
    session_id: str                         # Unique ID for this run

    # ── Structured problem (set by IntakeAgent) ────────────────────────────
    problem_statement: str                  # Cleaned, structured version
    problem_type: str                       # e.g. "strategic", "technical", "ethical"
    constraints: list[str]                  # Extracted constraints
    goals: list[str]                        # Extracted goals

    # ── Research context (set by ResearchAgent) ────────────────────────────
    retrieved_context: list[str]            # Docs pulled from ChromaDB
    research_summary: str                   # Synthesised research findings

    # ── Domain analysis (set by DomainExpertAgent) ────────────────────────
    domain_analyses: Annotated[list[str], operator.add]  # Accumulates per domain

    # ── Critique (set by CriticAgent) ─────────────────────────────────────
    assumptions: list[str]                  # Identified assumptions
    weaknesses: list[str]                   # Identified weaknesses
    critique_summary: str

    # ── Final outputs (set by SynthesisAgent + ConfidenceAgent) ───────────
    recommendation: str                     # Final recommendation
    reasoning_trace: str                    # Full chain of reasoning
    confidence_score: float                 # 0.0 – 1.0
    confidence_explanation: str

    # ── Metadata ───────────────────────────────────────────────────────────
    errors: Annotated[list[str], operator.add]   # Accumulates any errors
    agent_trace: Annotated[list[str], operator.add]  # Which agents ran + when
