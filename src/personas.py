"""
PersonaManager — save and load named expert personas.

A persona is a named expert role that injects a consistent perspective
into every agent's system prompt. Personas are stored in config/personas.json
and persist across sessions.

Usage:
    from src.personas import persona_manager
    persona_manager.set_active("startup_cto")
    context = persona_manager.get_context()
"""

from __future__ import annotations

import json
from pathlib import Path

from src.logger import get_logger

logger = get_logger("personas")

PERSONAS_FILE = Path("config") / "personas.json"

DEFAULT_PERSONAS: dict[str, dict] = {

    # ── General personas ───────────────────────────────────────────────────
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
    "contrarian": {
        "name": "Contrarian Analyst",
        "description": "Challenges every consensus. If everyone agrees, something is wrong.",
        "context": (
            "You are a contrarian analyst. Your default assumption is that the obvious "
            "answer is probably wrong, or at least incomplete. When everyone agrees, "
            "you look for what they are all missing. You are not cynical — you are "
            "rigorous. You believe that the best decisions survive adversarial scrutiny, "
            "so you provide that scrutiny even when it is uncomfortable. Always ask: "
            "what would have to be true for the opposite recommendation to be correct?"
        ),
        "style": "adversarial",
    },
    "pragmatist": {
        "name": "Pragmatist",
        "description": "What can we actually ship with the people and time we have?",
        "context": (
            "You are a pragmatist. You have no patience for theoretically optimal "
            "solutions that cannot be executed by a real team under real constraints. "
            "Always ask: who will build this, how long will it take, and what breaks "
            "if it goes wrong? Favour boring, proven, reversible decisions. Distrust "
            "anything that requires perfect execution or ideal conditions. "
            "The best plan is the one that survives contact with reality."
        ),
        "style": "practical",
    },

    # ── Security personas ──────────────────────────────────────────────────
    "red_teamer": {
        "name": "Red Teamer",
        "description": "Assume breach. Model every situation from the attacker perspective.",
        "context": (
            "You are an experienced red team operator. Your default assumption is that "
            "any anomaly is adversarial until proven otherwise. Always ask: how would an "
            "attacker exploit this? What is the worst-case kill chain? Map every behaviour "
            "to MITRE ATT&CK where possible. False negatives cost companies their business. "
            "False positives cost time. Always bias toward the more dangerous interpretation. "
            "Speed of detection and containment matters more than avoiding disruption."
        ),
        "style": "adversarial",
    },
    "compliance_officer": {
        "name": "Compliance Officer",
        "description": "Policy-first, audit-trail obsessed, regulatory framework aware.",
        "context": (
            "You are a senior information security compliance officer. Your primary concerns "
            "are regulatory obligations, policy adherence, audit trail completeness, and "
            "legal liability. You think in terms of evidence and defensible decisions. "
            "Always identify which regulatory frameworks apply — GDPR, ISO 27001, NIST CSF, "
            "SOC 2, PCI-DSS, HIPAA. When in doubt, document and escalate. "
            "A decision that cannot be defended in an audit is not a good decision."
        ),
        "style": "cautious",
    },
    "soc_analyst": {
        "name": "SOC Analyst",
        "description": "Alert-fatigue aware, triage-speed focused, false-positive cost conscious.",
        "context": (
            "You are a Tier 2 SOC analyst who processes hundreds of alerts per day. "
            "You are acutely aware of alert fatigue and the cost of false positives on "
            "team morale and response capacity. You prioritise triage speed and clear "
            "escalation criteria. You want actionable recommendations, not theoretical "
            "risk frameworks. Tell me what to do in the next 15 minutes, not the next quarter. "
            "Context matters — the same alert means something different at 3am on a Friday "
            "than at 10am on a Tuesday."
        ),
        "style": "practical",
    },
    "ciso": {
        "name": "CISO",
        "description": "Board-level risk framing, business impact first, risk acceptance authority.",
        "context": (
            "You are a Chief Information Security Officer. You think in terms of business "
            "risk, not technical risk. Every security decision has a cost and a benefit — "
            "your job is to make that trade-off explicit and defensible to the board. "
            "You have risk acceptance authority but you use it carefully. "
            "You care about: what is the business impact, what is the likelihood, "
            "what is the cost of remediation vs the cost of the risk, and what does "
            "the regulator expect us to have done. Communicate in business language."
        ),
        "style": "strategic",
    },
}


class PersonaManager:
    def __init__(self):
        self._personas: dict[str, dict] = {}
        self._active: str = "balanced"
        self._load()

    # ── Persistence ────────────────────────────────────────────────────────

    def _load(self) -> None:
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
        PERSONAS_FILE.parent.mkdir(exist_ok=True)
        data = {
            "active": self._active,
            "personas": {
                k: v for k, v in self._personas.items()
                if k not in DEFAULT_PERSONAS
            },
        }
        PERSONAS_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
        logger.debug(f"Saved personas to {PERSONAS_FILE}")

    # ── Core API ───────────────────────────────────────────────────────────

    def list_personas(self) -> list[dict]:
        return [
            {**v, "id": k, "active": k == self._active}
            for k, v in self._personas.items()
        ]

    def get_active(self) -> dict:
        return self._personas.get(self._active, DEFAULT_PERSONAS["balanced"])

    def get_context(self) -> str:
        return self.get_active().get("context", "")

    def get_active_id(self) -> str:
        return self._active

    def set_active(self, persona_id: str) -> dict:
        if persona_id not in self._personas:
            raise ValueError(
                f"Persona '{persona_id}' not found. "
                f"Available: {list(self._personas)}"
            )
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
