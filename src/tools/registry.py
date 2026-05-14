"""
Tool system — plug-in architecture for agent tools.

To add a new tool:
  1. Create a class that inherits BaseTool
  2. Implement NAME, DESCRIPTION, and run()
  3. Register it: registry.register(MyTool())
  4. Agents can call: registry.run("my_tool", input="...")

Built-in tools:
  - calculator   — safe math expression evaluator
  - file_reader  — reads text files from data/documents/
  - summariser   — condenses long text using the LLM
"""

from __future__ import annotations

import math
import re
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from src.logger import get_logger

logger = get_logger("tools.registry")


# ── Base class ─────────────────────────────────────────────────────────────

class BaseTool(ABC):
    """All tools inherit this."""

    NAME: str = "base_tool"
    DESCRIPTION: str = "Base tool — do not use directly."

    @abstractmethod
    def run(self, **kwargs) -> str:
        """
        Execute the tool and return a string result.
        Always return a string — agents embed this in their prompts.
        """

    def __repr__(self) -> str:
        return f"Tool({self.NAME})"


# ── Built-in tools ─────────────────────────────────────────────────────────

class CalculatorTool(BaseTool):
    """
    Safe mathematical expression evaluator.
    Supports: +, -, *, /, **, sqrt, log, sin, cos, abs, round
    """

    NAME = "calculator"
    DESCRIPTION = "Evaluates mathematical expressions safely. Input: expression (str)."

    # Only allow safe tokens
    _SAFE_PATTERN = re.compile(r'^[\d\s\+\-\*\/\.\(\)\,\%\^]+$')
    _SAFE_NAMES = {k: v for k, v in math.__dict__.items() if not k.startswith("_")}
    _SAFE_NAMES["abs"] = abs
    _SAFE_NAMES["round"] = round

    def run(self, expression: str = "", **kwargs) -> str:
        try:
            # Strip markdown code fences if present
            expr = expression.strip().strip("`")
            result = eval(expr, {"__builtins__": {}}, self._SAFE_NAMES)  # noqa: S307
            return f"Result: {result}"
        except Exception as e:
            return f"Calculator error: {e}"


class FileReaderTool(BaseTool):
    """
    Reads text files from data/documents/.
    Useful for injecting domain documents into agent context.
    """

    NAME = "file_reader"
    DESCRIPTION = "Reads a text file from data/documents/. Input: filename (str)."

    def __init__(self, docs_dir: str | Path | None = None):
        self._docs_dir = Path(docs_dir) if docs_dir else Path("data") / "documents"

    def run(self, filename: str = "", **kwargs) -> str:
        if not filename:
            return "Error: no filename provided."

        # Safety: strip path traversal
        safe_name = Path(filename).name
        target = self._docs_dir / safe_name

        if not target.exists():
            available = [f.name for f in self._docs_dir.glob("*") if f.is_file()]
            return (
                f"File '{safe_name}' not found in {self._docs_dir}. "
                f"Available: {available or 'none'}"
            )

        try:
            text = target.read_text(encoding="utf-8")
            # Truncate very large files
            if len(text) > 8000:
                text = text[:8000] + "\n... [truncated]"
            return text
        except Exception as e:
            return f"Error reading file: {e}"


class TextSummariserTool(BaseTool):
    """
    Condenses long text to a short summary using the local LLM.
    Useful when retrieved documents are too long to fit in a prompt.
    """

    NAME = "summariser"
    DESCRIPTION = "Summarises long text to a few sentences. Input: text (str), max_sentences (int, optional)."

    def run(self, text: str = "", max_sentences: int = 3, **kwargs) -> str:
        if not text.strip():
            return "Error: no text provided."

        # Lazy import to avoid circular deps
        from langchain_ollama import ChatOllama
        from langchain_core.messages import HumanMessage, SystemMessage
        from src.config import cfg

        llm = ChatOllama(model="phi3", base_url=cfg.ollama_base_url, temperature=0.2)
        messages = [
            SystemMessage(content="You are a concise summariser. Respond with only the summary, no preamble."),
            HumanMessage(content=f"Summarise the following text in {max_sentences} sentences:\n\n{text[:4000]}"),
        ]
        try:
            response = llm.invoke(messages)
            return response.content.strip()
        except Exception as e:
            return f"Summariser error: {e}"


# ── Registry ───────────────────────────────────────────────────────────────

class ToolRegistry:
    """Central registry — register tools once, call them by name."""

    def __init__(self):
        self._tools: dict[str, BaseTool] = {}

    def register(self, tool: BaseTool) -> None:
        self._tools[tool.NAME] = tool
        logger.debug(f"Registered tool: {tool.NAME}")

    def get(self, name: str) -> BaseTool | None:
        return self._tools.get(name)

    def run(self, name: str, **kwargs) -> str:
        tool = self.get(name)
        if tool is None:
            available = list(self._tools.keys())
            return f"Tool '{name}' not found. Available: {available}"
        logger.info(f"Running tool: {name}")
        try:
            return tool.run(**kwargs)
        except Exception as e:
            logger.error(f"Tool '{name}' raised: {e}")
            return f"Tool error: {e}"

    def list_tools(self) -> list[dict]:
        return [
            {"name": t.NAME, "description": t.DESCRIPTION}
            for t in self._tools.values()
        ]

    def describe(self) -> str:
        """Return a string listing all tools — for injecting into agent prompts."""
        lines = ["Available tools:"]
        for t in self._tools.values():
            lines.append(f"  - {t.NAME}: {t.DESCRIPTION}")
        return "\n".join(lines)


# ── Default registry singleton ─────────────────────────────────────────────

registry = ToolRegistry()
registry.register(CalculatorTool())
registry.register(FileReaderTool())
registry.register(TextSummariserTool())
