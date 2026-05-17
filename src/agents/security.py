"""
security.py — specialist agents for cybersecurity pipeline modes.

RedTeamerAgent:  thinks like an attacker. Worst-case interpretation always.
ComplianceAgent: thinks like a regulator. Policy, audit trail, legal exposure.

Both write to security-specific GraphState fields in addition to the
standard domain_analyses so the CLI and UIs can render them separately.
"""

from __future__ import annotations
from src.agents.base import BaseAgent
from src.graph.state import GraphState, SecurityContext
from src.graph.validator import validate_list_field
from src.logger import get_logger

logger = get_logger("agents.security")


def _extract_security_context(response: str, raw_input: str) -> SecurityContext:
    """Best-effort extraction of security metadata from intake response."""

    def find(marker: str) -> str:
        low = response.lower()
        idx = low.find(marker.lower())
        if idx == -1:
            return ""
        after = response[idx + len(marker):].strip()
        return after.split("\n")[0].strip()

    severity = find("SEVERITY:").lower()
    if severity not in ("critical", "high", "medium", "low"):
        severity = "unknown"

    assets_raw  = ""
    iocs_raw    = ""
    mitre_raw   = ""
    impact_raw  = find("BUSINESS_IMPACT:")
    time_raw    = find("TIME_SENSITIVITY:").lower()

    for line in response.split("\n"):
        l = line.strip()
        if l.upper().startswith("AFFECTED_ASSETS:"):
            assets_raw = l[len("AFFECTED_ASSETS:"):].strip()
        elif l.upper().startswith("INDICATORS:"):
            iocs_raw = l[len("INDICATORS:"):].strip()
        elif l.upper().startswith("MITRE_TACTICS:"):
            mitre_raw = l[len("MITRE_TACTICS:"):].strip()

    def split_list(raw: str) -> list[str]:
        return [x.strip() for x in raw.split(",") if x.strip()]

    if time_raw not in ("immediate", "hours", "days", "low"):
        time_raw = "unknown"

    return SecurityContext(
        mode="",
        severity=severity,
        affected_assets=split_list(assets_raw),
        indicators=split_list(iocs_raw),
        mitre_tactics=split_list(mitre_raw),
        business_impact=impact_raw,
        time_sensitivity=time_raw,
    )


class RedTeamerAgent(BaseAgent):
    """
    Thinks like an attacker. Assumes breach until proven otherwise.
    Always models the worst-case interpretation of the available evidence.
    Bias: false negatives are catastrophic; false positives are recoverable.
    """
    AGENT_NAME = "red_teamer"

    @property
    def system_prompt(self) -> str:
        return (
            "You are an experienced red team operator and threat analyst. "
            "Your job is to model the worst-case attacker interpretation of any "
            "security situation. Assume breach until proven otherwise. "
            "Identify the most dangerous possible explanation for the evidence. "
            "Map behaviours to MITRE ATT&CK tactics and techniques where possible. "
            "False negatives cost companies their business. False positives cost "
            "time. Always bias toward the more dangerous interpretation. "
            "Be specific — name techniques, name likely threat actors if applicable, "
            "name the kill chain stage you believe is active."
        )

    def build_prompt(self, state: GraphState) -> str:
        sec_ctx = state.get("security_context", {})
        iocs = ", ".join(sec_ctx.get("indicators", [])) or "none provided"
        assets = ", ".join(sec_ctx.get("affected_assets", [])) or "none provided"

        return f"""Analyse this security situation from a red team / attacker perspective.

SITUATION:
{state["problem_statement"]}

KNOWN INDICATORS: {iocs}
AFFECTED ASSETS: {assets}
RESEARCH CONTEXT: {state["research_summary"]}

Your analysis must cover:

ATTACKER_INTERPRETATION:
<what is the most dangerous plausible explanation for this activity>

KILL_CHAIN_STAGE:
<which stage of the attack lifecycle is likely active — reconnaissance / weaponisation / delivery / exploitation / installation / C2 / exfiltration>

MITRE_TECHNIQUES:
<list relevant ATT&CK technique IDs and names, e.g. T1059.001 PowerShell, T1071 Application Layer Protocol>

WORST_CASE_SCENARIO:
<if this is a real attack and we do nothing in the next 2 hours, what happens>

IMMEDIATE_ACTIONS:
- <action 1 — most urgent>
- <action 2>
- <action 3>

ESCALATION:
<yes or no — should this go to senior security staff or CISO immediately, and why>
"""

    def parse_response(self, response: str, state: GraphState) -> dict:
        def extract(marker: str) -> str:
            low = response.lower()
            idx = low.find(marker.lower())
            if idx == -1:
                return ""
            after = response[idx + len(marker):].strip()
            lines = []
            for line in after.split("\n"):
                s = line.strip()
                if s and s.upper().rstrip(":") in (
                    "KILL_CHAIN_STAGE", "MITRE_TECHNIQUES", "WORST_CASE_SCENARIO",
                    "IMMEDIATE_ACTIONS", "ESCALATION", "ATTACKER_INTERPRETATION"
                ):
                    break
                lines.append(line)
            return "\n".join(lines).strip()

        attacker_view  = extract("ATTACKER_INTERPRETATION:")
        worst_case     = extract("WORST_CASE_SCENARIO:")
        actions_raw    = extract("IMMEDIATE_ACTIONS:")
        escalation_raw = extract("ESCALATION:").lower()
        mitre_raw      = extract("MITRE_TECHNIQUES:")

        actions = validate_list_field(actions_raw)
        escalation = any(w in escalation_raw for w in ("yes", "escalate", "immediately", "ciso"))

        # Update MITRE tags in security context
        sec_ctx = dict(state.get("security_context", {}))
        if mitre_raw:
            existing = sec_ctx.get("mitre_tactics", [])
            new_tags = [t.strip() for t in mitre_raw.split("\n") if t.strip()]
            sec_ctx["mitre_tactics"] = existing + new_tags

        full_analysis = f"{attacker_view}\n\nWORST CASE:\n{worst_case}"

        return {
            "red_team_analysis":   full_analysis,
            "recommended_actions": actions,
            "escalation_required": escalation,
            "security_context":    sec_ctx,
            "domain_analyses":     [f"RED TEAM ANALYSIS:\n{full_analysis}"],
        }


class ComplianceAgent(BaseAgent):
    """
    Thinks like a compliance officer and regulator.
    Primary concerns: policy adherence, audit trail, legal exposure,
    breach notification obligations, regulatory frameworks (GDPR, ISO 27001,
    NIST CSF, SOC2, PCI-DSS, HIPAA as applicable).
    """
    AGENT_NAME = "compliance"

    @property
    def system_prompt(self) -> str:
        return (
            "You are a senior information security compliance officer with expertise "
            "in GDPR, ISO 27001, NIST CSF, SOC 2, PCI-DSS, and HIPAA. "
            "Your primary concerns are: policy adherence, regulatory obligations, "
            "audit trail completeness, breach notification requirements, and "
            "legal liability. You think in terms of evidence, documentation, "
            "and defensible decisions. When in doubt, document and escalate. "
            "Identify every regulatory framework that could apply to this situation."
        )

    def build_prompt(self, state: GraphState) -> str:
        sec_ctx = state.get("security_context", {})
        assets  = ", ".join(sec_ctx.get("affected_assets", [])) or "not specified"
        red_team = state.get("red_team_analysis", "")

        red_block = ""
        if red_team:
            red_block = f"\nRED TEAM ASSESSMENT:\n{red_team[:400]}\n"

        return f"""Analyse this security situation from a compliance and regulatory perspective.

SITUATION:
{state["problem_statement"]}

AFFECTED ASSETS: {assets}
{red_block}

Your analysis must cover:

APPLICABLE_FRAMEWORKS:
<list every regulatory framework that could apply — GDPR, ISO 27001, NIST CSF, SOC2, PCI-DSS, HIPAA, etc.>

BREACH_NOTIFICATION:
<is there a breach notification obligation? Under which frameworks? What are the timelines?>

POLICY_GAPS:
- <policy or control that should exist but may not>
- <gap 2>

DOCUMENTATION_REQUIRED:
- <what must be documented for audit purposes>
- <item 2>

RECOMMENDED_CONTROLS:
- <control 1 that directly addresses this situation>
- <control 2>

COMPLIANCE_RISK:
<what is the regulatory and legal exposure if this situation is mishandled>
"""

    def parse_response(self, response: str, state: GraphState) -> dict:
        def extract(marker: str) -> str:
            low = response.lower()
            idx = low.find(marker.lower())
            if idx == -1:
                return ""
            after = response[idx + len(marker):].strip()
            lines = []
            for line in after.split("\n"):
                s = line.strip().upper().rstrip(":")
                if s in ("BREACH_NOTIFICATION", "POLICY_GAPS", "DOCUMENTATION_REQUIRED",
                         "RECOMMENDED_CONTROLS", "COMPLIANCE_RISK", "APPLICABLE_FRAMEWORKS"):
                    break
                lines.append(line)
            return "\n".join(lines).strip()

        frameworks  = extract("APPLICABLE_FRAMEWORKS:")
        breach      = extract("BREACH_NOTIFICATION:")
        gaps_raw    = extract("POLICY_GAPS:")
        controls_raw = extract("RECOMMENDED_CONTROLS:")
        risk        = extract("COMPLIANCE_RISK:")

        gaps     = validate_list_field(gaps_raw)
        controls = validate_list_field(controls_raw)

        full_analysis = (
            f"APPLICABLE FRAMEWORKS:\n{frameworks}\n\n"
            f"BREACH NOTIFICATION:\n{breach}\n\n"
            f"COMPLIANCE RISK:\n{risk}"
        )

        existing_actions = list(state.get("recommended_actions", []))
        compliance_actions = controls[:3]

        return {
            "compliance_analysis": full_analysis,
            "recommended_actions": existing_actions + compliance_actions,
            "domain_analyses":     [f"COMPLIANCE ANALYSIS:\n{full_analysis}"],
            "weaknesses":          gaps,
        }
