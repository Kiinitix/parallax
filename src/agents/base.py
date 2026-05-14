"""
BaseAgent — foundation class for all agents in the framework.

Every specialist agent inherits this and only needs to implement:
  - AGENT_NAME: str
  - system_prompt: str (property)
  - build_prompt(state): str
  - parse_response(response, state): dict  ← returns state updates only
"""

from __future__ import annotations

import time
from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any

from langchain_ollama import ChatOllama
from langchain_core.messages import HumanMessage, SystemMessage
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
)

from src.config import cfg
from src.logger import get_logger
from src.graph.state import GraphState


class AgentError(Exception):
    """Raised when an agent fails after all retries."""


class BaseAgent(ABC):
    """
    Base class for all decision-support agents.

    Subclasses must define:
        AGENT_NAME = "my_agent"

    And implement:
        system_prompt  (property → str)
        build_prompt   (state → str)
        parse_response (response: str, state → dict)
    """

    AGENT_NAME: str = "base"

    def __init__(self):
        self.logger = get_logger(f"agent.{self.AGENT_NAME}")
        agent_cfg = cfg.get_agent_config(self.AGENT_NAME)

        self.model_name: str = agent_cfg.get("model", "llama3")
        self.temperature: float = agent_cfg.get("temperature", 0.7)
        self.timeout: int = agent_cfg.get("timeout_seconds", 120)
        self.max_retries: int = agent_cfg.get("max_retries", 3)

        self._llm: ChatOllama | None = None  # lazy init

    # ── LLM (lazy, so import errors surface at call time) ─────────────────

    @property
    def llm(self) -> ChatOllama:
        if self._llm is None:
            self._llm = ChatOllama(
                model=self.model_name,
                base_url=cfg.ollama_base_url,
                temperature=self.temperature,
                timeout=self.timeout,
            )
        return self._llm

    # ── Abstract interface ─────────────────────────────────────────────────

    @property
    @abstractmethod
    def system_prompt(self) -> str:
        """Return the system prompt for this agent."""

    @abstractmethod
    def build_prompt(self, state: GraphState) -> str:
        """Build the user-turn prompt from current graph state."""

    @abstractmethod
    def parse_response(self, response: str, state: GraphState) -> dict:
        """
        Parse the raw LLM response and return a dict of state updates.
        Only return the keys you want to update — not the full state.
        """

    # ── Core run logic ─────────────────────────────────────────────────────

    def run(self, state: GraphState) -> GraphState:
        """
        Entry point called by LangGraph for each node.
        Handles logging, timing, retries, and error capture.
        """
        start = time.perf_counter()
        self.logger.info(f"[bold]{self.AGENT_NAME}[/bold] starting")

        try:
            updates = self._run_with_retry(state)
        except Exception as exc:
            elapsed = time.perf_counter() - start
            self.logger.error(f"{self.AGENT_NAME} failed after {elapsed:.1f}s: {exc}")
            return {
                **state,
                "errors": [f"{self.AGENT_NAME}: {exc}"],
                "agent_trace": [f"{self.AGENT_NAME}:ERROR:{datetime.utcnow().isoformat()}"],
            }

        elapsed = time.perf_counter() - start
        self.logger.info(f"{self.AGENT_NAME} done in {elapsed:.1f}s")

        return {
            **state,
            **updates,
            "agent_trace": [f"{self.AGENT_NAME}:OK:{datetime.utcnow().isoformat()}"],
        }

    def _run_with_retry(self, state: GraphState) -> dict:
        """Call the LLM with exponential backoff retry."""

        @retry(
            stop=stop_after_attempt(self.max_retries),
            wait=wait_exponential(multiplier=1, min=2, max=30),
            retry=retry_if_exception_type(Exception),
            reraise=True,
        )
        def _call() -> dict:
            prompt = self.build_prompt(state)

            # Inject active persona context into system prompt
            try:
                from src.personas import persona_manager
                persona_ctx = persona_manager.get_context()
                system = self.system_prompt
                if persona_ctx:
                    system = f"{system}\n\nPERSONA CONTEXT:\n{persona_ctx}"
            except Exception:
                system = self.system_prompt

            messages = [
                SystemMessage(content=system),
                HumanMessage(content=prompt),
            ]
            self.logger.debug(f"Calling {self.model_name} | temp={self.temperature}")
            response = self.llm.invoke(messages)
            raw = response.content
            self.logger.debug(f"Response ({len(raw)} chars): {raw[:120]}...")
            return self.parse_response(raw, state)

        return _call()

    # ── Helpers available to subclasses ───────────────────────────────────

    def _safe_extract(self, text: str, marker: str) -> str:
        """
        Extract a section from the response that starts with `marker`.
        Returns empty string if not found.

        Example:
            self._safe_extract(response, "RECOMMENDATION:")
        """
        lower = text.lower()
        marker_lower = marker.lower()
        idx = lower.find(marker_lower)
        if idx == -1:
            return ""
        after = text[idx + len(marker):].strip()
        # Stop at the next all-caps marker or end of string
        lines = after.split("\n")
        result_lines = []
        for line in lines:
            stripped = line.strip()
            if stripped and stripped.endswith(":") and stripped == stripped.upper():
                break
            result_lines.append(line)
        return "\n".join(result_lines).strip()

    def _first_line(self, text: str) -> str:
        """Return the first non-empty line of text."""
        for line in text.split("\n"):
            if line.strip():
                return line.strip()
        return text.strip()
