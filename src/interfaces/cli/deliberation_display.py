"""
deliberation_display.py — renders the deliberation panel in the CLI.

Called after a deliberate mode run completes. Shows:
  1. Each agent's structured perspective side-by-side
  2. The conflict map with disagreement score
  3. The synthesis resolution
  4. Final recommendation and confidence
"""

from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.columns import Columns
from rich.rule import Rule
from rich.text import Text
from rich import box

console = Console()


def render_perspectives(perspectives: list[dict]) -> None:
    """Render all agent perspectives as side-by-side panels."""
    if not perspectives:
        return

    console.print(Rule("[bold cyan]AGENT PERSPECTIVES[/bold cyan]"))

    panels = []
    for p in perspectives:
        agent    = p.get("agent", "unknown").upper()
        conf     = p.get("confidence", 0.5)
        position = p.get("position", "")[:300]
        rec      = p.get("recommendation", "")[:150]
        risks    = p.get("risks", [])[:3]
        assumes  = p.get("assumptions", [])[:2]

        conf_color = "green" if conf >= 0.7 else "yellow" if conf >= 0.5 else "red"

        content = Text()
        content.append(f"Confidence: ", style="dim")
        content.append(f"{conf:.0%}\n\n", style=f"bold {conf_color}")
        content.append("Position\n", style="bold")
        content.append(position + "\n\n", style="default")
        content.append("Recommendation\n", style="bold")
        content.append(rec + "\n\n", style="italic")

        if assumes:
            content.append("Assuming\n", style="bold dim")
            for a in assumes:
                content.append(f"• {a[:80]}\n", style="dim")
            content.append("\n")

        if risks:
            content.append("Risks flagged\n", style="bold yellow")
            for r in risks:
                content.append(f"• {r[:80]}\n", style="yellow dim")

        border = "green" if conf >= 0.7 else "yellow" if conf >= 0.5 else "red"
        panels.append(Panel(content, title=f"[bold]{agent}[/bold]", border_style=border, width=60))

    # Render up to 2 panels per row
    for i in range(0, len(panels), 2):
        row = panels[i:i+2]
        if len(row) == 2:
            console.print(Columns(row, equal=True))
        else:
            console.print(row[0])


def render_conflict_map(conflicts: list[str], disagreement_score: float) -> None:
    """Render the conflict map with a disagreement score bar."""
    console.print(Rule("[bold red]CONFLICT MAP[/bold red]"))

    score_color = "red" if disagreement_score >= 0.6 else "yellow" if disagreement_score >= 0.3 else "green"
    bar_filled  = int(disagreement_score * 20)
    bar         = "█" * bar_filled + "░" * (20 - bar_filled)

    console.print(
        f"Disagreement score: [{score_color}]{disagreement_score:.0%}[/{score_color}]  "
        f"[{score_color}]{bar}[/{score_color}]"
    )

    if disagreement_score < 0.2:
        console.print("[dim]Agents largely converged — low genuine disagreement[/dim]")
    elif disagreement_score < 0.5:
        console.print("[yellow]Moderate disagreement — synthesis will need to make trade-offs[/yellow]")
    else:
        console.print("[red]High disagreement — synthesis must explicitly resolve conflict[/red]")

    console.print()

    if conflicts:
        for c in conflicts:
            icon = "⚡" if "Directional" in c else "⚠" if "gap" in c else "↔"
            console.print(f"  {icon} {c}")
    else:
        console.print("  [dim]No explicit conflicts detected[/dim]")

    console.print()


def render_conflict_resolution(reasoning_trace: str) -> None:
    """Extract and render the conflict resolution section from reasoning trace."""
    if not reasoning_trace:
        return

    sections = {
        "CENTRAL CONFLICT":          ("Central conflict named", "red"),
        "CONFLICT RESOLUTION":       ("How synthesis resolved it", "yellow"),
        "WHAT THE OTHER SIDE GOT RIGHT": ("What the losing side got right", "cyan"),
    }

    console.print(Rule("[bold yellow]SYNTHESIS RESOLUTION[/bold yellow]"))

    for marker, (label, color) in sections.items():
        idx = reasoning_trace.upper().find(marker)
        if idx == -1:
            continue
        after = reasoning_trace[idx + len(marker):].strip().lstrip(":\n").strip()
        # Stop at next section
        next_section = min(
            (reasoning_trace.upper().find(m, idx + 1) for m in sections if m != marker
             and reasoning_trace.upper().find(m, idx + 1) != -1),
            default=len(reasoning_trace)
        )
        excerpt = after[:next_section - idx][:400].strip()
        if excerpt:
            console.print(Panel(excerpt, title=f"[bold {color}]{label}[/bold {color}]",
                                border_style=color))


def render_deliberation_result(final_state: dict) -> None:
    """
    Full deliberation render — call this instead of the standard result renderer
    when deliberation_mode is True.
    """
    perspectives      = final_state.get("agent_perspectives", [])
    conflict_map      = final_state.get("conflict_map", [])
    disagreement      = final_state.get("disagreement_score", 0.0)
    recommendation    = final_state.get("recommendation", "No recommendation.")
    reasoning_trace   = final_state.get("reasoning_trace", "")
    confidence        = final_state.get("confidence_score", 0.0)
    conf_explanation  = final_state.get("confidence_explanation", "")
    weaknesses        = final_state.get("weaknesses", [])
    errors            = final_state.get("errors", [])
    agent_trace       = final_state.get("agent_trace", [])

    # 1. Perspectives
    if perspectives:
        render_perspectives(perspectives)
        console.print()

    # 2. Conflict map
    render_conflict_map(conflict_map, disagreement)

    # 3. Conflict resolution from synthesis
    render_conflict_resolution(reasoning_trace)
    console.print()

    # 4. Final recommendation
    console.print(Rule("[bold green]FINAL RECOMMENDATION[/bold green]"))
    console.print(Panel(recommendation, title="[bold]Recommendation[/bold]", border_style="green"))

    conf_color = "green" if confidence >= 0.7 else "yellow" if confidence >= 0.5 else "red"
    console.print(
        f"\n[bold]Confidence:[/bold] [{conf_color}]{confidence:.0%}[/{conf_color}]"
        + (f" — {conf_explanation}" if conf_explanation else "")
    )

    # 5. Residual weaknesses
    real_weaknesses = [w for w in weaknesses if w.strip() and len(w.strip()) > 10]
    if real_weaknesses:
        console.print("\n[bold yellow]Residual weaknesses after deliberation:[/bold yellow]")
        for w in real_weaknesses[:4]:
            console.print(f"  • {w[:120]}")

    # 6. Errors
    if errors:
        console.print("\n[bold red]Errors:[/bold red]")
        for e in errors:
            console.print(f"  ✗ {e}")

    # 7. Agent trace
    agents_run = " → ".join(t.split(":")[0] for t in agent_trace)
    console.print(f"\n[dim]Agents: {agents_run}[/dim]")
    console.print(Rule())
