"""
PersonaManager — save and load named expert personas.

A persona is a named expert role that injects a consistent perspective
into every agent's system prompt. Examples:
  - "startup_cto"  → aggressive, speed-focused, lean engineering
  - "risk_analyst" → cautious, evidence-driven, risk-first
  - "vc_investor"  → ROI-focused, market-size obsessed, scalability

Personas are stored as JSON in config/personas.json and persist across sessions.

Usage:
    from src.personas import persona_manager
    persona_manager.set_active("startup_cto")
    context = persona_manager.get_context()   # inject into agent prompts
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from src.logger import get_logger

logger = get_logger("personas")

PERSONAS_FILE = Path("config") / "personas.json"

# Built-in default personas — always available even before user creates any
DEFAULT_PERSONAS: dict[str, dict] = {
    "balanced": {
        "name": "Balanced Analyst",
        "description": "Default mode — weighs all factors equally with no bias.",
        "context": "",
        "style": "neutral",
    },
    "startup_cto": {
        "name": "Startup CTO",
        "description": "Speed-first, lean, pragmatic engineering decisions.",
        "context": (
            "You are advising a fast-moving startup. Prioritise speed to market, "
            "developer productivity, and low operational overhead. "
            "Favour proven, widely-adopted tools over bleeding-edge tech. "
            "Assume a small team (2-5 engineers) with limited budget."
        ),
        "style": "direct",
    },
    "risk_analyst": {
        "name": "Risk Analyst",
        "description": "Cautious, evidence-driven, risk-first perspective.",
        "context": (
            "You are a senior risk analyst. Always identify failure modes first. "
            "Demand evidence before accepting claims. Flag assumptions aggressively. "
            "Prefer reversible decisions over irreversible ones. "
            "When uncertain, recommend the conservative option."
        ),
        "style": "cautious",
    },
    "vc_investor": {
        "name": "VC Investor",
        "description": "ROI-focused, market-size obsessed, scalability lens.",
        "context": (
            "You are a venture capital investor evaluating decisions for 10x return potential. "
            "Focus on market size, defensibility, scalability, and founder-market fit. "
            "Ignore short-term costs if long-term upside is significant. "
            "Always ask: does this decision compound or cap growth?"
        ),
        "style": "ambitious",
    },
    "senior_engineer": {
        "name": "Senior Engineer",
        "description": "Systems thinking, maintainability, technical debt awareness.",
        "context": (
            "You are a senior software engineer with 15 years experience. "
            "Prioritise long-term maintainability over short-term speed. "
            "Flag technical debt, scalability bottlenecks, and over-engineering. "
            "Prefer boring technology that works over exciting technology that might."
        ),
        "style": "methodical",
    },
}


class PersonaManager:
    def __init__(self):
        self._personas: dict[str, dict] = {}
        self._active: str = "balanced"
        self._load()

    # ── Persistence ────────────────────────────────────────────────────────

    def _load(self) -> None:
        """Load personas from disk, merging with defaults."""
        self._personas = dict(DEFAULT_PERSONAS)
        if PERSONAS_FILE.exists():
            try:
                saved = json.loads(PERSONAS_FILE.read_text(encoding="utf-8"))
                self._personas.update(saved.get("personas", {}))
                self._active = saved.get("active", "balanced")
                logger.debug(f"Loaded {len(self._personas)} personas, active: {self._active}")
            except Exception as e:
                logger.warning(f"Could not load personas file: {e}")

    def _save(self) -> None:
        """Persist current personas and active selection to disk."""
        PERSONAS_FILE.parent.mkdir(exist_ok=True)
        data = {
            "active": self._active,
            "personas": {
                k: v for k, v in self._personas.items()
                if k not in DEFAULT_PERSONAS  # only save user-created ones
            },
        }
        PERSONAS_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
        logger.debug(f"Saved personas to {PERSONAS_FILE}")

    # ── Core API ───────────────────────────────────────────────────────────

    def list_personas(self) -> list[dict]:
        """Return all available personas with active flag."""
        return [
            {**v, "id": k, "active": k == self._active}
            for k, v in self._personas.items()
        ]

    def get_active(self) -> dict:
        return self._personas.get(self._active, DEFAULT_PERSONAS["balanced"])

    def get_context(self) -> str:
        """Return the context string to inject into agent system prompts."""
        return self.get_active().get("context", "")

    def get_active_id(self) -> str:
        return self._active

    def set_active(self, persona_id: str) -> dict:
        """Switch the active persona. Returns the new active persona."""
        if persona_id not in self._personas:
            raise ValueError(f"Persona '{persona_id}' not found. Available: {list(self._personas)}")
        self._active = persona_id
        self._save()
        logger.info(f"Active persona → {persona_id}")
        return self.get_active()

    def create(
        self,
        persona_id: str,
        name: str,
        description: str,
        context: str,
        style: str = "neutral",
        set_active: bool = False,
    ) -> dict:
        """Create and save a new custom persona."""
        if persona_id in DEFAULT_PERSONAS:
            raise ValueError(f"Cannot overwrite built-in persona '{persona_id}'")
        persona = {
            "name": name,
            "description": description,
            "context": context,
            "style": style,
        }
        self._personas[persona_id] = persona
        self._save()
        logger.info(f"Created persona: {persona_id}")
        if set_active:
            self.set_active(persona_id)
        return persona

    def delete(self, persona_id: str) -> None:
        """Delete a custom persona (built-ins cannot be deleted)."""
        if persona_id in DEFAULT_PERSONAS:
            raise ValueError(f"Cannot delete built-in persona '{persona_id}'")
        if persona_id not in self._personas:
            raise ValueError(f"Persona '{persona_id}' not found")
        del self._personas[persona_id]
        if self._active == persona_id:
            self._active = "balanced"
        self._save()
        logger.info(f"Deleted persona: {persona_id}")


# Singleton
persona_manager = PersonaManager()
