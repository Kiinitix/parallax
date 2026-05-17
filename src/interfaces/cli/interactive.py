"""
Interactive CLI — the main way to use the Decision Support Framework.

Commands:
  ask <question>     Run the full decision pipeline
  persona            Show and switch personas interactively
  persona new        Create a custom persona
  memory             Show what's in the memory store
  history            Show past session results
  mode               Switch between full / quick / research-only modes
  help               Show all commands
  exit               Quit
"""

import uuid
import json
from pathlib import Path
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.rule import Rule
from rich.prompt import Prompt, Confirm

console = Console()

HISTORY_FILE = Path("data") / "history.jsonl"
HISTORY_FILE.parent.mkdir(exist_ok=True)


# ── Modes ──────────────────────────────────────────────────────────────────

MODES = {
    "full": {
        "label": "Full Pipeline",
        "description": "All 6 agents — intake → research → expert → critic → synthesis → confidence",
        "nodes": ["intake", "research", "domain_expert", "critic", "synthesis", "confidence"],
    },
    "quick": {
        "label": "Quick Decision",
        "description": "3 agents — intake → synthesis → confidence (fastest, ~60s)",
        "nodes": ["intake", "synthesis", "confidence"],
    },
    "research": {
        "label": "Research Only",
        "description": "2 agents — intake → research (just get context and facts)",
        "nodes": ["intake", "research"],
    },
    "critical": {
        "label": "Critical Review",
        "description": "4 agents — intake → research → critic → synthesis (focus on weaknesses)",
        "nodes": ["intake", "research", "critic", "synthesis"],
    },
    "deliberate": {
        "label": "Deliberation Mode",
        "description": "8 agents — adds optimist + pessimist for explicit conflict before synthesis",
        "nodes": ["intake", "research", "optimist", "pessimist", "domain_expert", "critic", "synthesis", "confidence"],
    },
}

_active_mode = "full"


# ── Helpers ────────────────────────────────────────────────────────────────

def _save_history(session_id: str, question: str, state: dict) -> None:
    record = {
        "session_id": session_id,
        "question": question,
        "recommendation": state.get("recommendation", "")[:300],
        "confidence": state.get("confidence_score", 0.0),
        "mode": _active_mode,
        "agents": [t.split(":")[0] for t in state.get("agent_trace", [])],
    }
    with open(HISTORY_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(record) + "\n")


def _load_history() -> list[dict]:
    if not HISTORY_FILE.exists():
        return []
    records = []
    with open(HISTORY_FILE, encoding="utf-8") as f:
        for line in f:
            try:
                records.append(json.loads(line.strip()))
            except Exception:
                pass
    return records


# ── Commands ───────────────────────────────────────────────────────────────

def cmd_ask(question: str) -> None:
    global _active_mode
    from src.graph.builder import build_graph, make_initial_state
    from src.personas import persona_manager

    session_id = str(uuid.uuid4())[:8]
    persona = persona_manager.get_active()

    console.print(f"\n[dim]Mode: [bold]{MODES[_active_mode]['label']}[/bold]  "
                  f"Persona: [bold]{persona['name']}[/bold]  "
                  f"Session: {session_id}[/dim]\n")

    graph = build_graph(checkpointing=True, mode=_active_mode)
    config = {"configurable": {"thread_id": session_id}}
    initial_state = make_initial_state(question, session_id, deliberation=(_active_mode == "deliberate"))

    with console.status("[bold green]Agents thinking...[/bold green]", spinner="dots"):
        final_state = graph.invoke(initial_state, config=config)

    # Save to memory
    try:
        from src.memory.store import MemoryStore
        MemoryStore().store_decision(session_id, final_state)
    except Exception:
        pass

    # Save to history
    _save_history(session_id, question, final_state)

    # Print result
    console.print(Rule("[bold green]RESULT[/bold green]"))
    console.print(Panel(
        final_state.get("recommendation", "No recommendation."),
        title="[bold]Recommendation[/bold]",
        border_style="green",
    ))

    score = final_state.get("confidence_score", 0.0)
    color = "green" if score >= 0.7 else "yellow" if score >= 0.5 else "red"
    console.print(f"\n[bold]Confidence:[/bold] [{color}]{score:.0%}[/{color}] — "
                  f"{final_state.get('confidence_explanation', '')}")

    if final_state.get("weaknesses"):
        console.print("\n[bold yellow]Key weaknesses:[/bold yellow]")
        for w in final_state["weaknesses"][:3]:
            if w.strip():
                console.print(f"  • {w}")

    if final_state.get("errors"):
        console.print("\n[bold red]Errors:[/bold red]")
        for e in final_state["errors"]:
            console.print(f"  ✗ {e}")

    agents_run = " → ".join(t.split(":")[0] for t in final_state.get("agent_trace", []))
    console.print(f"\n[dim]Agents: {agents_run}[/dim]")
    console.print(Rule())


def cmd_persona() -> None:
    from src.personas import persona_manager

    personas = persona_manager.list_personas()

    table = Table(title="Available Personas", show_header=True, header_style="bold cyan")
    table.add_column("ID", style="dim", width=18)
    table.add_column("Name", width=20)
    table.add_column("Description", width=45)
    table.add_column("Active", width=8)

    for p in personas:
        active_mark = "[bold green]✓[/bold green]" if p["active"] else ""
        table.add_row(p["id"], p["name"], p["description"], active_mark)

    console.print(table)

    choices = [p["id"] for p in personas] + ["new", "cancel"]
    choice = Prompt.ask(
        "\nSwitch to persona (or 'new' to create, 'cancel' to skip)",
        choices=choices,
        default="cancel",
    )

    if choice == "cancel":
        return
    if choice == "new":
        cmd_persona_new()
        return

    p = persona_manager.set_active(choice)
    console.print(f"\n[green]✓ Active persona → [bold]{p['name']}[/bold][/green]")
    if p.get("context"):
        console.print(Panel(p["context"], title="Persona Context", border_style="dim"))


def cmd_persona_new() -> None:
    from src.personas import persona_manager

    console.print("\n[bold]Create a new persona[/bold]\n")
    persona_id = Prompt.ask("Persona ID (no spaces, e.g. 'legal_advisor')")
    persona_id = persona_id.strip().replace(" ", "_").lower()
    name       = Prompt.ask("Display name (e.g. 'Legal Advisor')")
    description = Prompt.ask("Short description (1 sentence)")
    console.print("[dim]Now write the context — this shapes how all agents reason.[/dim]")
    console.print("[dim]Example: 'You are advising a regulated industry. Always flag compliance risks...'[/dim]")
    context = Prompt.ask("Persona context")
    activate = Confirm.ask(f"Set '{persona_id}' as active persona now?", default=True)

    try:
        persona_manager.create(
            persona_id=persona_id,
            name=name,
            description=description,
            context=context,
            set_active=activate,
        )
        console.print(f"\n[green]✓ Persona '[bold]{persona_id}[/bold]' saved to config/personas.json[/green]")
        if activate:
            console.print(f"[green]✓ Now active[/green]")
    except ValueError as e:
        console.print(f"[red]Error: {e}[/red]")


def cmd_mode() -> None:
    global _active_mode

    table = Table(title="Pipeline Modes", show_header=True, header_style="bold cyan")
    table.add_column("ID", style="dim", width=12)
    table.add_column("Label", width=18)
    table.add_column("Description", width=55)
    table.add_column("Active", width=8)

    for mode_id, m in MODES.items():
        active_mark = "[bold green]✓[/bold green]" if mode_id == _active_mode else ""
        table.add_row(mode_id, m["label"], m["description"], active_mark)

    console.print(table)

    choice = Prompt.ask(
        "\nSwitch to mode",
        choices=list(MODES.keys()) + ["cancel"],
        default="cancel",
    )
    if choice != "cancel":
        _active_mode = choice
        console.print(f"\n[green]✓ Mode → [bold]{MODES[_active_mode]['label']}[/bold][/green]")


def cmd_memory() -> None:
    try:
        from src.memory.store import MemoryStore
        mem = MemoryStore()
        count = mem.count()
        console.print(f"\n[bold]Memory store:[/bold] {count} documents in ChromaDB\n")

        if count == 0:
            console.print("[dim]No documents yet. Run some decisions first.[/dim]")
            return

        query = Prompt.ask("Search memory (or press Enter to skip)")
        if query.strip():
            results = mem.retrieve_with_scores(query, top_k=5)
            if results:
                for i, r in enumerate(results, 1):
                    console.print(Panel(
                        r["text"][:300],
                        title=f"[dim]{i}. score={r['score']:.2f}  source={r['source']}[/dim]",
                        border_style="dim",
                    ))
            else:
                console.print("[dim]No relevant results found.[/dim]")
    except Exception as e:
        console.print(f"[red]Memory error: {e}[/red]")


def cmd_history() -> None:
    records = _load_history()
    if not records:
        console.print("\n[dim]No history yet. Run some decisions first.[/dim]")
        return

    table = Table(title=f"Decision History ({len(records)} runs)", show_header=True)
    table.add_column("Session", style="dim", width=10)
    table.add_column("Question", width=45)
    table.add_column("Mode", width=10)
    table.add_column("Confidence", width=12)

    for r in reversed(records[-10:]):
        score = r.get("confidence", 0.0)
        color = "green" if score >= 0.7 else "yellow" if score >= 0.5 else "red"
        table.add_row(
            r.get("session_id", "?"),
            r.get("question", "")[:43],
            r.get("mode", "full"),
            f"[{color}]{score:.0%}[/{color}]",
        )
    console.print(table)


def cmd_help() -> None:
    console.print(Panel(
        """[bold cyan]ask[/bold cyan] <question>   Run the decision pipeline
[bold cyan]persona[/bold cyan]           View and switch expert personas
[bold cyan]mode[/bold cyan]              Switch pipeline mode (full / quick / research / critical)
[bold cyan]memory[/bold cyan]            Browse and search the memory store
[bold cyan]history[/bold cyan]           View recent decision history
[bold cyan]help[/bold cyan]              Show this message
[bold cyan]exit[/bold cyan]              Quit""",
        title="Commands",
        border_style="cyan",
    ))


# ── Main loop ──────────────────────────────────────────────────────────────

def main() -> None:
    from src.personas import persona_manager

    console.print(Rule("[bold]Decision Support Framework[/bold]"))
    console.print(f"[dim]Persona: {persona_manager.get_active()['name']}  "
                  f"Mode: {MODES[_active_mode]['label']}[/dim]")
    console.print("[dim]Type 'help' for commands or just type your question.[/dim]\n")

    while True:
        try:
            raw = console.input("[bold cyan]>[/bold cyan] ").strip()
        except (KeyboardInterrupt, EOFError):
            console.print("\n[dim]Bye.[/dim]")
            break

        if not raw:
            continue

        if raw.lower() in ("exit", "quit", "q"):
            console.print("[dim]Bye.[/dim]")
            break
        elif raw.lower() == "help":
            cmd_help()
        elif raw.lower().startswith("persona new"):
            cmd_persona_new()
        elif raw.lower().startswith("persona"):
            cmd_persona()
        elif raw.lower() == "mode":
            cmd_mode()
        elif raw.lower() == "memory":
            cmd_memory()
        elif raw.lower() == "history":
            cmd_history()
        elif raw.lower().startswith("ask "):
            cmd_ask(raw[4:].strip())
        else:
            # Treat any non-command input as a question
            cmd_ask(raw)


if __name__ == "__main__":
    main()
