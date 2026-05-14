"""
ResearchAgent — retrieves context from ChromaDB and summarises it.
RAG-enabled: queries MemoryStore before calling the LLM.
Model: mistral
"""

from src.agents.base import BaseAgent
from src.graph.state import GraphState


class ResearchAgent(BaseAgent):
    AGENT_NAME = "research"

    def __init__(self):
        super().__init__()
        self._memory = None

    @property
    def memory(self):
        if self._memory is None:
            try:
                from src.memory.store import MemoryStore
                self._memory = MemoryStore()
            except Exception as e:
                self.logger.warning(f"MemoryStore unavailable: {e} — running without RAG")
                self._memory = None
        return self._memory

    @property
    def system_prompt(self) -> str:
        return (
            "You are a thorough research analyst. Given a structured problem, you summarise "
            "all relevant context, background knowledge, and prior information that would help "
            "a decision-maker. Be factual, cite reasoning, and flag any uncertainty clearly."
        )

    def build_prompt(self, state: GraphState) -> str:
        # RAG: pull relevant context from memory
        retrieved = []
        if self.memory:
            try:
                retrieved = self.memory.retrieve(state["problem_statement"])
                if retrieved:
                    self.logger.info(f"RAG: retrieved {len(retrieved)} docs from memory")
            except Exception as e:
                self.logger.warning(f"RAG retrieval failed: {e}")

        context_block = ""
        if retrieved:
            context_block = "\n\nRELEVANT CONTEXT FROM PAST DECISIONS:\n" + "\n---\n".join(retrieved)

        return f"""Research the following problem and provide a comprehensive summary.

PROBLEM STATEMENT:
{state["problem_statement"]}

PROBLEM TYPE: {state["problem_type"]}

GOALS:
{chr(10).join(f"- {g}" for g in state["goals"])}

CONSTRAINTS:
{chr(10).join(f"- {c}" for c in state["constraints"])}
{context_block}

Provide a thorough RESEARCH_SUMMARY covering:
1. Key background knowledge relevant to this problem
2. Common approaches or frameworks that apply
3. Known risks or pitfalls
4. Any important facts, data, or precedents

RESEARCH_SUMMARY:
"""

    def parse_response(self, response: str, state: GraphState) -> dict:
        summary = self._safe_extract(response, "RESEARCH_SUMMARY:")
        if not summary:
            summary = response.strip()

        retrieved = []
        if self.memory:
            try:
                retrieved = self.memory.retrieve(state["problem_statement"])
            except Exception:
                pass

        return {
            "research_summary": summary,
            "retrieved_context": retrieved,
        }
