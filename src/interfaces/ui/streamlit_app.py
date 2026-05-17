"""
Streamlit UI for Parallax — Security Decision Support Dashboard
Run: streamlit run src/interfaces/ui/streamlit_app.py
Access: http://localhost:8501
"""

import uuid
import streamlit as st
import sys
from pathlib import Path

# Ensure project root is on path
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

from src.graph.builder import build_graph, make_initial_state
from src.personas import persona_manager

# ── Page config ───────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Parallax: Security Decision Support",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Styles ─────────────────────────────────────────────────────────────────
st.markdown("""
<style>
.metric-box {
    background: #1e1e2e;
    border: 1px solid #313244;
    border-radius: 8px;
    padding: 16px;
    margin: 4px 0;
}
.severity-critical { color: #f38ba8; font-weight: bold; font-size: 1.1em; }
.severity-high     { color: #fab387; font-weight: bold; }
.severity-medium   { color: #f9e2af; font-weight: bold; }
.severity-low      { color: #a6e3a1; font-weight: bold; }
.agent-badge {
    display: inline-block;
    background: #313244;
    border-radius: 12px;
    padding: 2px 10px;
    margin: 2px;
    font-size: 0.8em;
    color: #cdd6f4;
}
.stTabs [data-baseweb="tab"] { font-size: 15px; }
footer { visibility: hidden; }
</style>
""", unsafe_allow_html=True)


# ── Sidebar ────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("## Parallax")
    st.markdown("*Local AI Security Decision Support*")
    st.divider()

    personas    = persona_manager.list_personas()
    persona_map = {p["name"]: p["id"] for p in personas}
    sec_personas = {p["name"]: p["id"] for p in personas
                    if p["id"] in ("red_teamer", "compliance_officer", "soc_analyst", "ciso", "balanced")}

    selected_persona_name = st.selectbox(
        "Active persona",
        options=list(sec_personas.keys()),
        index=2,  # soc_analyst
        help="Changes the reasoning lens for all agents",
    )
    selected_persona = sec_personas[selected_persona_name]

    active_persona = next((p for p in personas if p["id"] == selected_persona), None)
    if active_persona and active_persona.get("description"):
        st.caption(active_persona["description"])

    st.divider()
    st.markdown("**System status**")
    st.markdown("🟢 Ollama running")
    st.markdown("🟢 ChromaDB ready")
    st.markdown("Models: llama3 · mistral · phi3")
    st.divider()
    st.markdown("*All inference runs locally.*\n*No data leaves your machine.*")


# ── Helper ─────────────────────────────────────────────────────────────────
def run_analysis(question: str, mode: str, persona_id: str, security: bool = True) -> dict:
    try:
        persona_manager.set_active(persona_id)
    except Exception:
        pass

    session_id = str(uuid.uuid4())[:8]
    graph  = build_graph(checkpointing=False, mode=mode)
    state  = make_initial_state(question, session_id, security=security)
    config = {"configurable": {"thread_id": session_id}}
    return graph.invoke(state, config=config)


def severity_badge(severity: str) -> str:
    icons = {"critical": "🔴", "high": "🟠", "medium": "🟡", "low": "🟢", "unknown": "⚪"}
    return f"{icons.get(severity.lower(), '⚪')} {severity.upper()}"


def render_result(result: dict, security: bool = True) -> None:
    """Render the analysis result — shared by all security tabs."""
    sec_ctx    = result.get("security_context", {})
    rec        = result.get("recommendation", "No recommendation generated.")
    red_team   = result.get("red_team_analysis", "")
    compliance = result.get("compliance_analysis", "")
    actions    = result.get("recommended_actions", [])
    confidence = result.get("confidence_score", 0.0)
    conf_expl  = result.get("confidence_explanation", "")
    weaknesses = result.get("weaknesses", [])
    escalation = result.get("escalation_required", False)
    trace      = result.get("agent_trace", [])

    # ── Top metrics row ────────────────────────────────────────────────────
    m1, m2, m3, m4 = st.columns(4)

    severity = sec_ctx.get("severity", "unknown")
    with m1:
        st.metric("Severity", severity_badge(severity))
    with m2:
        st.metric("Confidence", f"{confidence:.0%}")
    with m3:
        st.metric("Escalation", "⚡ Required" if escalation else "✓ Not required")
    with m4:
        assets = sec_ctx.get("affected_assets", [])
        st.metric("Affected assets", len(assets) if assets else "—")

    st.divider()

    # ── Recommendation ─────────────────────────────────────────────────────
    st.subheader("Recommendation")
    rec_color = {"critical": "#f38ba8", "high": "#fab387", "medium": "#f9e2af", "low": "#a6e3a1"}.get(severity.lower(), "#cdd6f4")
    st.markdown(f"<div style='border-left: 4px solid {rec_color}; padding-left: 16px'>{rec}</div>", unsafe_allow_html=True)

    # ── Confidence bar ─────────────────────────────────────────────────────
    st.progress(confidence, text=f"Confidence: {confidence:.0%} — {conf_expl}")

    # ── Immediate actions ──────────────────────────────────────────────────
    if actions:
        st.subheader("Immediate actions")
        for i, action in enumerate(actions[:6], 1):
            if action.strip():
                st.markdown(f"**{i}.** {action}")

    st.divider()

    # ── Two-column analysis ────────────────────────────────────────────────
    col1, col2 = st.columns(2)

    with col1:
        if red_team:
            with st.expander("Red team analysis", expanded=True):
                st.markdown(red_team)

        mitre = sec_ctx.get("mitre_tactics", [])
        if mitre:
            with st.expander("MITRE ATT&CK techniques"):
                for t in mitre:
                    st.code(t, language=None)

    with col2:
        if compliance:
            with st.expander("Compliance analysis", expanded=True):
                st.markdown(compliance)

        if weaknesses:
            real = [w for w in weaknesses if w.strip() and len(w.strip()) > 10 and not w.startswith("<")]
            if real:
                with st.expander("Identified weaknesses"):
                    for w in real[:5]:
                        st.markdown(f"• {w}")

    # ── Security context ───────────────────────────────────────────────────
    with st.expander("Security context details"):
        c1, c2 = st.columns(2)
        with c1:
            st.markdown("**Affected assets**")
            assets = sec_ctx.get("affected_assets", [])
            st.markdown(", ".join(assets) if assets else "*None extracted*")
            st.markdown("**Indicators**")
            iocs = sec_ctx.get("indicators", [])
            st.markdown(", ".join(iocs) if iocs else "*None extracted*")
        with c2:
            st.markdown("**Time sensitivity**")
            st.markdown(sec_ctx.get("time_sensitivity", "unknown"))
            st.markdown("**Business impact**")
            st.markdown(sec_ctx.get("business_impact", "*Not specified*"))

    # ── Reasoning trace ────────────────────────────────────────────────────
    reasoning = result.get("reasoning_trace", "")
    if reasoning:
        with st.expander("Full reasoning trace"):
            st.markdown(reasoning)

    # ── Agent trace ────────────────────────────────────────────────────────
    if trace:
        st.divider()
        agents_run = [t.split(":")[0] for t in trace]
        badges = "".join(f'<span class="agent-badge">{a}</span>' for a in agents_run)
        st.markdown(f"**Agents:** {badges}", unsafe_allow_html=True)


# ── Main tabs ──────────────────────────────────────────────────────────────
st.title("Parallax — Security Decision Support")
st.caption("Local multi-agent AI. No API keys. No data leaving your network.")

tab1, tab2, tab3, tab4, tab5 = st.tabs([
    "Incident Triage",
    "Vuln Prioritisation",
    "Threat Modelling",
    "Policy & Controls",
    "General Decisions",
])


# ── Tab 1: Incident Triage ─────────────────────────────────────────────────
with tab1:
    st.markdown("*Structured analysis for active alerts — isolate, escalate, or monitor?*")

    with st.form("triage_form"):
        triage_q = st.text_area(
            "Incident description",
            placeholder="e.g. Unusual outbound traffic to 3 unknown IPs from a dev box at 2am. No user logged in. Process: svchost.exe.",
            height=150,
        )
        submitted = st.form_submit_button("Run Triage Analysis", type="primary", use_container_width=True)

    if submitted and triage_q.strip():
        with st.spinner("Running triage pipeline — intake → research → red team → compliance → critic → synthesis..."):
            try:
                result = run_analysis(triage_q, "triage", selected_persona, security=True)
                render_result(result, security=True)
            except Exception as e:
                st.error(f"Error: {e}")


# ── Tab 2: Vulnerability Prioritisation ───────────────────────────────────
with tab2:
    st.markdown("*Which CVEs or findings need immediate attention? CVSS alone isn't enough.*")

    with st.form("vuln_form"):
        vuln_q = st.text_area(
            "Vulnerability details",
            placeholder="e.g. CVE-2024-1234 CVSS 9.1 on public auth service, no patch. CVE-2024-5678 CVSS 7.8 on internal Jenkins, patch available.",
            height=150,
        )
        submitted2 = st.form_submit_button("Run Prioritisation", type="primary", use_container_width=True)

    if submitted2 and vuln_q.strip():
        with st.spinner("Analysing vulnerabilities..."):
            try:
                result = run_analysis(vuln_q, "vuln", selected_persona, security=True)
                render_result(result, security=True)
            except Exception as e:
                st.error(f"Error: {e}")


# ── Tab 3: Threat Modelling ────────────────────────────────────────────────
with tab3:
    st.markdown("*Describe a system or architecture and get a structured threat analysis with MITRE mapping.*")

    with st.form("tm_form"):
        tm_q = st.text_area(
            "System description",
            placeholder="e.g. Payment microservice storing card tokens, communicating with fraud engine over internal gRPC. Deployed on AWS ECS, behind ALB.",
            height=180,
        )
        submitted3 = st.form_submit_button("Run Threat Model", type="primary", use_container_width=True)

    if submitted3 and tm_q.strip():
        with st.spinner("Building threat model..."):
            try:
                result = run_analysis(tm_q, "threat_model", selected_persona, security=True)
                render_result(result, security=True)
            except Exception as e:
                st.error(f"Error: {e}")


# ── Tab 4: Policy & Controls ───────────────────────────────────────────────
with tab4:
    st.markdown("*Security policy decisions, control selection, compliance gap analysis.*")

    with st.form("policy_form"):
        pol_q = st.text_area(
            "Policy question",
            placeholder="e.g. Should we enforce MFA on all internal developer tools including local environments, or scope it to production access only?",
            height=130,
        )
        submitted4 = st.form_submit_button("Run Policy Analysis", type="primary", use_container_width=True)

    if submitted4 and pol_q.strip():
        with st.spinner("Running policy analysis..."):
            try:
                result = run_analysis(pol_q, "policy", selected_persona, security=True)
                render_result(result, security=True)
            except Exception as e:
                st.error(f"Error: {e}")


# ── Tab 5: General Decisions ───────────────────────────────────────────────
with tab5:
    st.markdown("*Non-security decisions — architecture, strategy, hiring, trade-offs.*")

    gen_modes = {
        "Full Pipeline (~3 min)":    "full",
        "Quick Decision (~60s)":     "quick",
        "Deliberation Mode (~5 min)":"deliberate",
        "Critical Review (~2 min)":  "critical",
    }

    with st.form("gen_form"):
        gen_q = st.text_area(
            "Question",
            placeholder="e.g. Should we rewrite our legacy codebase from scratch or keep patching it?",
            height=120,
        )
        gen_mode_label = st.selectbox("Pipeline mode", options=list(gen_modes.keys()))
        submitted5 = st.form_submit_button("Run Analysis", type="primary", use_container_width=True)

    if submitted5 and gen_q.strip():
        mode = gen_modes[gen_mode_label]
        with st.spinner(f"Running {gen_mode_label}..."):
            try:
                all_personas  = persona_manager.list_personas()
                gen_persona_map = {p["name"]: p["id"] for p in all_personas}
                result = run_analysis(gen_q, mode, selected_persona, security=False)

                conf = result.get("confidence_score", 0.0)
                st.metric("Confidence", f"{conf:.0%}")
                st.progress(conf)

                st.subheader("Recommendation")
                st.markdown(result.get("recommendation", ""))

                weaknesses = result.get("weaknesses", [])
                real = [w for w in weaknesses if w.strip() and len(w.strip()) > 10 and not w.startswith("<")]
                if real:
                    with st.expander("Key weaknesses"):
                        for w in real[:5]:
                            st.markdown(f"• {w}")

                with st.expander("Reasoning trace"):
                    st.markdown(result.get("reasoning_trace", ""))

                trace = result.get("agent_trace", [])
                if trace:
                    st.caption("Agents: " + " → ".join(t.split(":")[0] for t in trace))

            except Exception as e:
                st.error(f"Error: {e}")
