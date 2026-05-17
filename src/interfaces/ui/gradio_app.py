"""
Gradio UI for Parallax — Security Decision Support Framework
Run: python -m src.interfaces.ui.gradio_app
Access: http://localhost:7860
"""

import uuid
import gradio as gr
from src.graph.builder import build_graph, make_initial_state, SECURITY_MODES
from src.personas import persona_manager

# ── Mode metadata ──────────────────────────────────────────────────────────
SECURITY_MODE_META = {
    "triage": {
        "label": "Incident Triage",
        "placeholder": "e.g. Unusual outbound traffic to 3 unknown IPs from a dev box at 2am. No user logged in. Process: svchost.exe. Should we isolate now?",
        "persona": "soc_analyst",
    },
    "vuln": {
        "label": "Vulnerability Prioritisation",
        "placeholder": "e.g. CVE-2024-1234 CVSS 9.1 on our public auth service, no patch yet. CVE-2024-5678 CVSS 7.8 on internal Jenkins, patch available. Which first?",
        "persona": "red_teamer",
    },
    "threat_model": {
        "label": "Threat Modelling",
        "placeholder": "e.g. We're building a payment microservice storing card tokens, communicating with fraud engine over internal gRPC. What are the critical threat vectors?",
        "persona": "red_teamer",
    },
    "policy": {
        "label": "Policy & Controls",
        "placeholder": "e.g. Should we enforce MFA on all internal developer tools including local environments, or scope it to production access only?",
        "persona": "compliance_officer",
    },
}

GENERAL_MODES = {
    "full":       "Full Pipeline (6 agents, ~3 min)",
    "quick":      "Quick Decision (3 agents, ~60s)",
    "deliberate": "Deliberation Mode (8 agents, ~5 min)",
    "critical":   "Critical Review (4 agents, ~2 min)",
}


def run_security(question: str, sec_mode: str, persona_id: str, progress=gr.Progress()):
    if not question.strip():
        return "Please enter a question.", "", "", "", 0.0, []

    try:
        persona_manager.set_active(persona_id)
    except Exception:
        pass

    session_id = str(uuid.uuid4())[:8]
    progress(0.1, desc="Building graph...")

    graph = build_graph(checkpointing=False, mode=sec_mode)
    state = make_initial_state(question, session_id, security=True)
    config = {"configurable": {"thread_id": session_id}}

    progress(0.3, desc="Running security agents...")
    try:
        result = graph.invoke(state, config=config)
    except Exception as e:
        return f"Error: {e}", "", "", "", 0.0, []

    progress(0.9, desc="Formatting results...")

    recommendation  = result.get("recommendation", "No recommendation generated.")
    red_team        = result.get("red_team_analysis", "Not available in this mode.")
    compliance      = result.get("compliance_analysis", "Not available in this mode.")
    actions         = result.get("recommended_actions", [])
    confidence      = result.get("confidence_score", 0.0)
    sec_ctx         = result.get("security_context", {})

    # Build severity badge
    severity = sec_ctx.get("severity", "unknown").upper()
    sev_map  = {"CRITICAL": "🔴", "HIGH": "🟠", "MEDIUM": "🟡", "LOW": "🟢"}
    sev_icon = sev_map.get(severity, "⚪")

    escalation = result.get("escalation_required", False)
    esc_badge  = "ESCALATION REQUIRED" if escalation else "✓ No immediate escalation"

    # Format recommendation with metadata
    rec_formatted = f"""{sev_icon} Severity: {severity}  |  {esc_badge}  |  Confidence: {confidence:.0%}

{recommendation}"""

    # Format actions as numbered list
    actions_text = "\n".join(f"{i+1}. {a}" for i, a in enumerate(actions)) if actions else "No specific actions extracted."

    # Format MITRE tags
    mitre = sec_ctx.get("mitre_tactics", [])
    mitre_text = ", ".join(mitre) if mitre else "None identified"
    assets = ", ".join(sec_ctx.get("affected_assets", [])) or "Not specified"
    meta_text = f"**Affected assets:** {assets}\n**MITRE tactics:** {mitre_text}\n**Time sensitivity:** {sec_ctx.get('time_sensitivity', 'unknown')}"

    progress(1.0, desc="Done")
    return rec_formatted, red_team, compliance, actions_text, confidence, [meta_text]


def run_general(question: str, mode: str, persona_id: str, progress=gr.Progress()):
    if not question.strip():
        return "Please enter a question.", "", 0.0

    try:
        persona_manager.set_active(persona_id)
    except Exception:
        pass

    session_id = str(uuid.uuid4())[:8]
    progress(0.1, desc="Building graph...")

    graph = build_graph(checkpointing=False, mode=mode)
    state = make_initial_state(question, session_id)
    config = {"configurable": {"thread_id": session_id}}

    progress(0.3, desc="Agents thinking...")
    try:
        result = graph.invoke(state, config=config)
    except Exception as e:
        return f"Error: {e}", "", 0.0

    progress(0.9, desc="Formatting...")

    recommendation = result.get("recommendation", "No recommendation generated.")
    weaknesses     = result.get("weaknesses", [])
    confidence     = result.get("confidence_score", 0.0)

    weak_text = "\n".join(f"• {w}" for w in weaknesses[:5] if w.strip() and len(w.strip()) > 10)
    agents_run = " → ".join(t.split(":")[0] for t in result.get("agent_trace", []))

    full_output = f"**Confidence: {confidence:.0%}**\n\n{recommendation}"
    if weak_text:
        full_output += f"\n\n---\n**Key weaknesses:**\n{weak_text}"
    full_output += f"\n\n---\n*Agents: {agents_run}*"

    progress(1.0)
    return full_output, result.get("reasoning_trace", ""), confidence


def build_ui():
    personas      = persona_manager.list_personas()
    persona_choices = [(p["name"], p["id"]) for p in personas]
    sec_persona_choices = [(p["name"], p["id"]) for p in personas
                           if p["id"] in ("red_teamer", "compliance_officer", "soc_analyst", "ciso", "balanced")]

    with gr.Blocks(
        title="Parallax — Security Decision Support",
        theme=gr.themes.Base(
            primary_hue="slate",
            secondary_hue="blue",
            neutral_hue="slate",
        ),
        css="""
        .tab-nav button { font-size: 14px; font-weight: 500; }
        .severity-critical { color: #ef4444; font-weight: bold; }
        footer { display: none !important; }
        """
    ) as app:

        gr.Markdown("""
# Parallax
### Local Multi-Agent Decision Support · Security Edition
*Five AI agents deliberate on your question. Everything runs locally via Ollama (no data leaves your machine)*
        """)

        with gr.Tabs():

            # ── Incident Triage ──────────────────────────────────────────
            with gr.Tab("Incident Triage"):
                gr.Markdown("*Should we isolate, escalate, or monitor? Feed in the alert details.*")
                with gr.Row():
                    with gr.Column(scale=2):
                        triage_input = gr.Textbox(
                            label="Incident description",
                            placeholder=SECURITY_MODE_META["triage"]["placeholder"],
                            lines=6,
                        )
                        triage_persona = gr.Dropdown(
                            label="Analyst persona",
                            choices=sec_persona_choices,
                            value="soc_analyst",
                        )
                        triage_btn = gr.Button("Run Triage Analysis", variant="primary")
                    with gr.Column(scale=3):
                        triage_rec      = gr.Textbox(label="Recommendation", lines=8, interactive=False)
                        triage_actions  = gr.Textbox(label="Immediate actions", lines=6, interactive=False)
                        triage_conf     = gr.Slider(label="Confidence", minimum=0, maximum=1, interactive=False)
                with gr.Row():
                    triage_red    = gr.Textbox(label="Red team analysis", lines=6, interactive=False)
                    triage_comp   = gr.Textbox(label="Compliance notes", lines=6, interactive=False)
                triage_meta = gr.Dataframe(label="Security context", interactive=False)

                triage_btn.click(
                    fn=lambda q, p: run_security(q, "triage", p),
                    inputs=[triage_input, triage_persona],
                    outputs=[triage_rec, triage_red, triage_comp, triage_actions, triage_conf, triage_meta],
                )

            # ── Vulnerability Prioritisation ─────────────────────────────
            with gr.Tab("Vulnerability Prioritisation"):
                gr.Markdown("*Given multiple CVEs or findings, which gets patched first?*")
                with gr.Row():
                    with gr.Column(scale=2):
                        vuln_input = gr.Textbox(
                            label="Vulnerability details",
                            placeholder=SECURITY_MODE_META["vuln"]["placeholder"],
                            lines=8,
                        )
                        vuln_persona = gr.Dropdown(
                            label="Analyst persona",
                            choices=sec_persona_choices,
                            value="red_teamer",
                        )
                        vuln_btn = gr.Button("Run Prioritisation", variant="primary")
                    with gr.Column(scale=3):
                        vuln_rec     = gr.Textbox(label="Recommendation", lines=8, interactive=False)
                        vuln_actions = gr.Textbox(label="Remediation steps", lines=6, interactive=False)
                        vuln_conf    = gr.Slider(label="Confidence", minimum=0, maximum=1, interactive=False)
                with gr.Row():
                    vuln_red  = gr.Textbox(label="Attacker perspective", lines=6, interactive=False)
                    vuln_comp = gr.Textbox(label="Compliance impact", lines=6, interactive=False)
                vuln_meta = gr.Dataframe(label="Security context", interactive=False)

                vuln_btn.click(
                    fn=lambda q, p: run_security(q, "vuln", p),
                    inputs=[vuln_input, vuln_persona],
                    outputs=[vuln_rec, vuln_red, vuln_comp, vuln_actions, vuln_conf, vuln_meta],
                )

            # ── Threat Modelling ─────────────────────────────────────────
            with gr.Tab("Threat Modelling"):
                gr.Markdown("*Describe a system or architecture. Get a structured threat analysis.*")
                with gr.Row():
                    with gr.Column(scale=2):
                        tm_input = gr.Textbox(
                            label="System description",
                            placeholder=SECURITY_MODE_META["threat_model"]["placeholder"],
                            lines=8,
                        )
                        tm_persona = gr.Dropdown(
                            label="Analyst persona",
                            choices=sec_persona_choices,
                            value="red_teamer",
                        )
                        tm_btn = gr.Button("Run Threat Model", variant="primary")
                    with gr.Column(scale=3):
                        tm_rec     = gr.Textbox(label="Key threats and recommendations", lines=10, interactive=False)
                        tm_actions = gr.Textbox(label="Priority controls", lines=6, interactive=False)
                        tm_conf    = gr.Slider(label="Coverage confidence", minimum=0, maximum=1, interactive=False)
                with gr.Row():
                    tm_red  = gr.Textbox(label="Attack surface analysis", lines=8, interactive=False)
                    tm_comp = gr.Textbox(label="Compliance requirements", lines=8, interactive=False)
                tm_meta = gr.Dataframe(label="Security context", interactive=False)

                tm_btn.click(
                    fn=lambda q, p: run_security(q, "threat_model", p),
                    inputs=[tm_input, tm_persona],
                    outputs=[tm_rec, tm_red, tm_comp, tm_actions, tm_conf, tm_meta],
                )

            # ── Policy & Controls ────────────────────────────────────────
            with gr.Tab("Policy & Controls"):
                gr.Markdown("*Security policy decisions, control selection, risk acceptance.*")
                with gr.Row():
                    with gr.Column(scale=2):
                        pol_input = gr.Textbox(
                            label="Policy question",
                            placeholder=SECURITY_MODE_META["policy"]["placeholder"],
                            lines=6,
                        )
                        pol_persona = gr.Dropdown(
                            label="Analyst persona",
                            choices=sec_persona_choices,
                            value="compliance_officer",
                        )
                        pol_btn = gr.Button("Run Policy Analysis", variant="primary")
                    with gr.Column(scale=3):
                        pol_rec     = gr.Textbox(label="Policy recommendation", lines=8, interactive=False)
                        pol_actions = gr.Textbox(label="Required controls", lines=6, interactive=False)
                        pol_conf    = gr.Slider(label="Confidence", minimum=0, maximum=1, interactive=False)
                with gr.Row():
                    pol_red  = gr.Textbox(label="Security risk view", lines=6, interactive=False)
                    pol_comp = gr.Textbox(label="Regulatory requirements", lines=6, interactive=False)
                pol_meta = gr.Dataframe(label="Security context", interactive=False)

                pol_btn.click(
                    fn=lambda q, p: run_security(q, "policy", p),
                    inputs=[pol_input, pol_persona],
                    outputs=[pol_rec, pol_red, pol_comp, pol_actions, pol_conf, pol_meta],
                )

            # ── General Decision Support ─────────────────────────────────
            with gr.Tab("General Decisions"):
                gr.Markdown("*Non-security decisions — strategy, architecture, hiring, trade-offs.*")
                with gr.Row():
                    with gr.Column(scale=2):
                        gen_input = gr.Textbox(
                            label="Question",
                            placeholder="e.g. Should we build this feature in-house or buy a third-party solution?",
                            lines=5,
                        )
                        gen_mode = gr.Dropdown(
                            label="Pipeline mode",
                            choices=list(GENERAL_MODES.items()),
                            value="full",
                        )
                        gen_persona = gr.Dropdown(
                            label="Persona",
                            choices=persona_choices,
                            value="balanced",
                        )
                        gen_btn = gr.Button("Run Analysis", variant="primary")
                    with gr.Column(scale=3):
                        gen_output  = gr.Textbox(label="Recommendation", lines=12, interactive=False)
                        gen_trace   = gr.Textbox(label="Reasoning trace", lines=8, interactive=False)
                        gen_conf    = gr.Slider(label="Confidence", minimum=0, maximum=1, interactive=False)

                gen_btn.click(
                    fn=run_general,
                    inputs=[gen_input, gen_mode, gen_persona],
                    outputs=[gen_output, gen_trace, gen_conf],
                )

        gr.Markdown("""
---
*Parallax runs entirely locally via Ollama. No data leaves your machine.*
*[GitHub](https://github.com/kiinitix/parallax)*
        """)

    return app


if __name__ == "__main__":
    app = build_ui()
    app.launch(
        server_name="0.0.0.0",
        server_port=7860,
        share=True,
        show_error=True,
    )
